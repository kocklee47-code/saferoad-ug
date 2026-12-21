import hashlib

from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY, authenticate, logout
from django.core.cache import cache
from django.db import connection
from django.middleware.csrf import get_token, rotate_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import CrashReport, CRASH_SEVERITIES, VERIFICATION_STATES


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
        })


class ReportListView(APIView):
    permission_classes = [IsAuthenticated]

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
