import hashlib
import json
import math
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from datetime import timedelta, timezone as datetime_timezone
from decimal import Decimal, InvalidOperation

import rfc8785
from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY, authenticate, logout
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.db import connection, transaction
from django.middleware.csrf import get_token, rotate_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from integrity.audit_hash import build_audit_preimage

from .models import CrashReport, Organisation, CRASH_SEVERITIES, VERIFICATION_STATES


_RATE_WINDOW_SECONDS = 300


def _establish_login_session(request, user):
    user_key = user._meta.pk.value_to_string(user)
    existing_user_key = request.session.get(SESSION_KEY)
    if existing_user_key and existing_user_key != user_key:
        request.session.flush()
    else:
        request.session.cycle_key()
    request.session[SESSION_KEY] = user_key
    request.session[BACKEND_SESSION_KEY] = user.backend
    request.session[HASH_SESSION_KEY] = user.get_session_auth_hash()
    request.user = user
    rotate_token(request)


def _rate_keys(request, identifier):
    ip = request.META.get("REMOTE_ADDR") or "unknown"
    normalized = identifier.strip().casefold()
    ip_hash = hashlib.sha256(ip.encode("utf-8")).hexdigest()
    account_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    pair_hash = hashlib.sha256((ip + "\0" + normalized).encode("utf-8")).hexdigest()
    return {
        "ip": f"saferoad:login:ip:{ip_hash}",
        "account": f"saferoad:login:account:{account_hash}",
        "pair": f"saferoad:login:pair:{pair_hash}",
    }


def _increment_rate_key(key):
    if not cache.add(key, 1, timeout=_RATE_WINDOW_SECONDS):
        try:
            cache.incr(key)
        except ValueError:
            cache.add(key, 1, timeout=_RATE_WINDOW_SECONDS)


def _serialize_report(report):
    point = None
    if report.location is not None:
        point = {
            "type": "Point",
            "coordinates": [float(report.location.x), float(report.location.y)],
        }
    return {
        "id": str(report.id),
        "occurred_at": report.occurred_at.isoformat(),
        "reported_at": report.reported_at.isoformat(),
        "severity": report.severity,
        "data_class": report.data_class,
        "casualty_assessment_status": report.casualty_assessment_status,
        "verification_status": report.verification_status,
        "organisation_id": str(report.organisation_id) if report.organisation_id else None,
        "location": point,
        "location_accuracy_m": float(report.location_accuracy_m) if report.location_accuracy_m is not None else None,
        "location_source": report.location_source,
        "road_name": report.road_name,
        "version": report.version,
        "created_at": report.created_at.isoformat(),
        "updated_at": report.updated_at.isoformat(),
    }


class CsrfTokenView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        identifier = request.data.get("identifier")
        password = request.data.get("password")
        if not isinstance(identifier, str) or not identifier.strip() or not isinstance(password, str) or not password:
            return Response({"detail": "Identifier and password are required."}, status=400)
        if len(identifier) > 254 or len(password) > 1024:
            return Response({"detail": "Invalid credentials."}, status=401)

        keys = _rate_keys(request, identifier)
        if (
            cache.get(keys["pair"], 0) >= 5
            or cache.get(keys["account"], 0) >= 10
            or cache.get(keys["ip"], 0) >= 30
        ):
            response = Response({"detail": "Too many attempts. Try again later."}, status=429)
            response["Retry-After"] = str(_RATE_WINDOW_SECONDS)
            return response

        user = authenticate(request, username=identifier.strip(), password=password)
        if user is None:
            for key in keys.values():
                _increment_rate_key(key)
            return Response({"detail": "Invalid credentials."}, status=401)

        cache.delete(keys["pair"])
        cache.delete(keys["account"])
        _establish_login_session(request, user)
        return Response({
            "user": {
                "id": str(user.id),
                "full_name": user.full_name,
                "email": user.email,
                "phone": user.phone,
                "organisation_id": str(user.organisation_id) if user.organisation_id else None,
            }
        })


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        with connection.cursor() as cursor:
            cursor.execute("SELECT app_private.revoke_current_trusted_actor_session()")
        logout(request)
        return Response(status=204)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        return Response({
            "id": str(user.id),
            "full_name": user.full_name,
            "email": user.email,
            "phone": user.phone,
            "organisation_id": str(user.organisation_id) if user.organisation_id else None,
        })



def _create_report(request):
    data = request.data
    if not isinstance(data, dict):
        return Response({"detail": "A JSON object is required."}, status=400)

    allowed = {
        "organisation_id", "occurred_at", "severity", "location",
        "location_accuracy_m", "location_source", "road_name",
        "casualty_assessment_status",
    }
    unknown = set(data) - allowed
    if unknown:
        return Response({"detail": "Unsupported fields: " + ", ".join(sorted(unknown))}, status=400)
    missing = {"organisation_id", "occurred_at", "severity"} - set(data)
    if missing:
        return Response({"detail": "Missing required fields: " + ", ".join(sorted(missing))}, status=400)

    try:
        organisation_id = uuid.UUID(str(data["organisation_id"]))
    except (AttributeError, TypeError, ValueError):
        return Response({"detail": "organisation_id must be a UUID."}, status=400)
    if not Organisation.objects.filter(pk=organisation_id, is_active=True).exists():
        return Response({"detail": "Active organisation not found or not accessible."}, status=403)

    occurred_raw = data.get("occurred_at")
    try:
        occurred_at = parse_datetime(occurred_raw) if isinstance(occurred_raw, str) else None
    except ValueError:
        occurred_at = None
    if occurred_at is None or timezone.is_naive(occurred_at):
        return Response({"detail": "occurred_at must be an ISO-8601 datetime with timezone."}, status=400)
    occurred_at = occurred_at.astimezone(datetime_timezone.utc)
    occurred_at = occurred_at.replace(microsecond=(occurred_at.microsecond // 1000) * 1000)
    if occurred_at > timezone.now() + timedelta(minutes=5):
        return Response({"detail": "occurred_at cannot be in the future."}, status=400)
    occurred_iso = occurred_at.isoformat(timespec="milliseconds").replace("+00:00", "Z")

    severity = data.get("severity")
    if not isinstance(severity, str) or severity not in {choice[0] for choice in CRASH_SEVERITIES}:
        return Response({"detail": "Invalid severity."}, status=400)
    casualty_status = data.get("casualty_assessment_status", "not_assessed")
    if not isinstance(casualty_status, str) or casualty_status not in {"confirmed_none", "recorded", "unknown", "not_assessed"}:
        return Response({"detail": "Invalid casualty_assessment_status."}, status=400)

    location_json = None
    location_wkt = None
    location_value = data.get("location")
    if location_value is not None:
        if (
            not isinstance(location_value, dict)
            or set(location_value) != {"type", "coordinates"}
            or location_value.get("type") != "Point"
        ):
            return Response({"detail": "location must be a GeoJSON Point with coordinates [longitude, latitude]."}, status=400)
        coordinates = location_value.get("coordinates")
        if not isinstance(coordinates, (list, tuple)) or len(coordinates) != 2:
            return Response({"detail": "location coordinates must contain longitude and latitude."}, status=400)
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in coordinates):
            return Response({"detail": "location coordinates must be numeric."}, status=400)
        longitude, latitude = float(coordinates[0]), float(coordinates[1])
        if (
            not math.isfinite(longitude) or not math.isfinite(latitude)
            or not -180 <= longitude <= 180 or not -90 <= latitude <= 90
        ):
            return Response({"detail": "location coordinates are outside WGS84 bounds."}, status=400)
        longitude, latitude = round(longitude, 8), round(latitude, 8)
        location_json = {"type": "Point", "coordinates": [longitude, latitude]}
        location_wkt = f"POINT({longitude:.8f} {latitude:.8f})"

    accuracy_raw = data.get("location_accuracy_m")
    accuracy_text = None
    if accuracy_raw is not None:
        if isinstance(accuracy_raw, bool):
            return Response({"detail": "location_accuracy_m must be a non-negative number."}, status=400)
        try:
            accuracy = Decimal(str(accuracy_raw))
            if not accuracy.is_finite() or accuracy < 0 or accuracy > Decimal("999999.99"):
                raise InvalidOperation
            accuracy_text = format(accuracy.quantize(Decimal("0.01")), ".2f")
        except (InvalidOperation, TypeError, ValueError):
            return Response({"detail": "location_accuracy_m is outside the supported range."}, status=400)

    source_raw = data.get("location_source")
    location_source = None
    if source_raw is not None:
        if not isinstance(source_raw, str):
            return Response({"detail": "location_source must be text."}, status=400)
        location_source = source_raw.strip()
        if not location_source or len(location_source) > 32:
            return Response({"detail": "location_source must contain 1–32 characters."}, status=400)
    if location_json is None and (accuracy_text is not None or location_source is not None):
        return Response({"detail": "Location accuracy/source require a location point."}, status=400)
    if location_json is not None and location_source is None:
        return Response({"detail": "location_source is required when a location point is supplied."}, status=400)

    road_raw = data.get("road_name")
    road_name = None
    if road_raw is not None:
        if not isinstance(road_raw, str):
            return Response({"detail": "road_name must be text."}, status=400)
        road_name = road_raw.strip() or None
        if road_name is not None and len(road_name) > 255:
            return Response({"detail": "road_name must not exceed 255 characters."}, status=400)

    data_class = getattr(settings, "SAFEROAD_DATA_CLASS", "test")
    if data_class not in {"test", "simulated"}:
        raise ImproperlyConfigured("Real-data intake is disabled in this build.")

    normalized = {
        "organisation_id": str(organisation_id),
        "occurred_at": occurred_iso,
        "severity": severity,
        "location": location_json,
        "location_accuracy_m": accuracy_text,
        "location_source": location_source,
        "road_name": road_name,
        "casualty_assessment_status": casualty_status,
        "data_class": data_class,
        "source_channel": "web",
    }
    request_hash = hashlib.sha256(rfc8785.dumps(normalized)).hexdigest()

    idempotency_key = request.headers.get("Idempotency-Key", "").strip()
    if not idempotency_key or len(idempotency_key) > 255:
        return Response({"detail": "A valid Idempotency-Key header is required."}, status=400)

    owner_token = uuid.uuid4()
    report_id = uuid.uuid4()
    event_id = uuid.uuid4()
    created_at = timezone.now().astimezone(datetime_timezone.utc)
    created_at = created_at.replace(microsecond=(created_at.microsecond // 1000) * 1000)
    created_iso = created_at.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    stream_id = "org:" + str(organisation_id)

    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT result_state, response_status, response_body, owner_token, fencing_generation "
                "FROM app_private.reserve_idempotency_key(%s, %s, %s, %s, %s, %s)",
                [
                    "organisation", str(organisation_id), "POST:/api/v1/reports",
                    idempotency_key, request_hash, str(owner_token),
                ],
            )
            state, cached_status, cached_body, owner_token_db, generation = cursor.fetchone()

        if state == "completed":
            if isinstance(cached_body, str):
                cached_body = json.loads(cached_body)
            return Response(cached_body, status=cached_status or 201)
        if state == "denied":
            return Response({"detail": "report.create capability is required for this organisation."}, status=403)
        if state == "conflict":
            return Response({"detail": "This Idempotency-Key was already used for a different request."}, status=409)
        if state == "in_progress":
            return Response({"detail": "A request with this Idempotency-Key is still processing. Retry shortly."}, status=409)
        if state != "reserved":
            return Response({"detail": "Unable to reserve this request safely."}, status=503)

        owner_token = owner_token_db
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT sequence_number, previous_hash "
                "FROM app_private.reserve_audit_sequence(%s, %s, %s)",
                [stream_id, idempotency_key, str(owner_token)],
            )
            sequence_number, previous_hash = cursor.fetchone()

        changes = {
            "organisation_id": str(organisation_id),
            "occurred_at": occurred_iso,
            "severity": severity,
            "data_class": data_class,
            "casualty_assessment_status": casualty_status,
            "location_present": location_json is not None,
        }
        preimage = build_audit_preimage(
            event_id=event_id,
            stream_id=stream_id,
            sequence_number=sequence_number,
            previous_hash=previous_hash,
            actor_id=request.user.id,
            executing_service="saferoad-api",
            action="report.created",
            object_type="crash_report",
            object_id=report_id,
            changes=changes,
            created_at=created_at,
        )
        event_hash = hashlib.sha256(preimage).hexdigest()
        audit_payload = {
            "schema_version": 1,
            "event_id": str(event_id),
            "stream_id": stream_id,
            "sequence_number": sequence_number,
            "previous_hash": previous_hash,
            "actor_id": str(request.user.id),
            "executing_service": "saferoad-api",
            "action": "report.created",
            "object_type": "crash_report",
            "object_id": str(report_id),
            "changes": changes,
            "created_at": created_iso,
            "event_hash": event_hash,
        }
        report_payload = {
            "id": str(report_id),
            "organisation_id": str(organisation_id),
            "occurred_at": occurred_iso,
            "severity": severity,
            "data_class": data_class,
            "casualty_assessment_status": casualty_status,
            "location_wkt": location_wkt,
            "location_accuracy_m": accuracy_text,
            "location_source": location_source,
            "road_name": road_name,
            "original_payload": {
                "location": location_json,
                "location_accuracy_m": accuracy_text,
                "location_source": location_source,
            },
        }
        idempotency_payload = {
            "key": idempotency_key,
            "request_hash": request_hash,
            "owner_token": str(owner_token),
            "fencing_generation": int(generation),
        }
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT app_private.commit_crash_report(%s::jsonb, %s::jsonb, %s::jsonb, %s)",
                [
                    json.dumps(report_payload),
                    json.dumps(idempotency_payload),
                    json.dumps(audit_payload),
                    preimage,
                ],
            )
            response_body = cursor.fetchone()[0]

    if isinstance(response_body, str):
        response_body = json.loads(response_body)
    return Response(response_body, status=201)



class MayaChatView(APIView):
    """Authenticated, rate-limited server-side gateway to the MAYA service."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not settings.MAYA_BACKEND_URL:
            return Response({"detail": "MAYA is not configured for this environment."}, status=503)

        data = request.data
        if not isinstance(data, dict) or set(data) - {"message", "history"}:
            return Response({"detail": "Only message and history are accepted."}, status=400)
        message = data.get("message")
        history = data.get("history", [])
        if not isinstance(message, str) or not message.strip() or len(message) > 4000:
            return Response({"detail": "message must contain 1–4000 characters."}, status=400)
        if not isinstance(history, list) or len(history) > 10:
            return Response({"detail": "history must contain no more than 10 messages."}, status=400)

        safe_history = []
        total_chars = len(message)
        for item in history:
            if (
                not isinstance(item, dict)
                or set(item) != {"role", "content"}
                or item.get("role") not in {"user", "assistant"}
                or not isinstance(item.get("content"), str)
                or not item["content"].strip()
                or len(item["content"]) > 2000
            ):
                return Response({"detail": "Each history item must contain a valid role and text content."}, status=400)
            total_chars += len(item["content"])
            safe_history.append({"role": item["role"], "content": item["content"]})
        if total_chars > 12000:
            return Response({"detail": "Conversation context is too large."}, status=400)

        rate_key = f"saferoad:maya:user:{request.user.pk}"
        if not cache.add(rate_key, 1, timeout=300):
            try:
                count = cache.incr(rate_key)
            except ValueError:
                cache.add(rate_key, 1, timeout=300)
                count = 1
            if count > 30:
                response = Response({"detail": "MAYA usage limit reached. Try again later."}, status=429)
                response["Retry-After"] = "300"
                return response

        payload = json.dumps({
            "app": "saferoad",
            "message": message.strip(),
            "history": safe_history,
        }).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if settings.MAYA_SERVICE_TOKEN:
            headers["Authorization"] = f"Bearer {settings.MAYA_SERVICE_TOKEN}"
        outbound = Request(
            f"{settings.MAYA_BACKEND_URL.rstrip('/')}/chat",
            data=payload,
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(outbound, timeout=25) as upstream:
                result = json.loads(upstream.read().decode("utf-8"))
        except HTTPError:
            return Response({"detail": "MAYA service rejected the request."}, status=502)
        except (URLError, TimeoutError, OSError, ValueError, UnicodeDecodeError):
            return Response({"detail": "MAYA service is temporarily unavailable."}, status=502)

        if not isinstance(result, dict) or not isinstance(result.get("reply"), str):
            return Response({"detail": "MAYA returned an invalid response."}, status=502)
        source = result.get("source")
        if source not in {"deterministic", "ai", "offline"}:
            source = "unknown"
        response = Response({
            "reply": result["reply"][:6000],
            "source": source,
            "version": str(result.get("version", ""))[:32],
        })
        response["Cache-Control"] = "no-store"
        return response


class ReportListView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        return _create_report(request)

    def get(self, request):
        queryset = CrashReport.objects.all()
        severity = request.query_params.get("severity")
        verification = request.query_params.get("verification_status")
        after = request.query_params.get("occurred_after")
        before = request.query_params.get("occurred_before")

        if severity:
            if severity not in {choice[0] for choice in CRASH_SEVERITIES}:
                return Response({"detail": "Invalid severity filter."}, status=400)
            queryset = queryset.filter(severity=severity)
        if verification:
            if verification not in {choice[0] for choice in VERIFICATION_STATES}:
                return Response({"detail": "Invalid verification_status filter."}, status=400)
            queryset = queryset.filter(verification_status=verification)
        if after:
            value = parse_datetime(after)
            if value is None or timezone.is_naive(value):
                return Response({"detail": "occurred_after must be an ISO-8601 datetime with timezone."}, status=400)
            queryset = queryset.filter(occurred_at__gte=value)
        if before:
            value = parse_datetime(before)
            if value is None or timezone.is_naive(value):
                return Response({"detail": "occurred_before must be an ISO-8601 datetime with timezone."}, status=400)
            queryset = queryset.filter(occurred_at__lte=value)

        try:
            limit = min(max(int(request.query_params.get("limit", "50")), 1), 100)
            offset = min(max(int(request.query_params.get("offset", "0")), 0), 10000)
        except ValueError:
            return Response({"detail": "limit and offset must be integers."}, status=400)

        total = queryset.count()
        records = queryset.order_by("-occurred_at", "id")[offset:offset + limit]
        return Response({
            "total": total,
            "limit": limit,
            "offset": offset,
            "results": [_serialize_report(report) for report in records],
        })


class ReportDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, report_id):
        report = get_object_or_404(CrashReport.objects.all(), pk=report_id)
        return Response(_serialize_report(report))
