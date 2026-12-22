import json
import uuid
from unittest.mock import patch

from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.db import connection
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from integrity.audit_hash import audit_event_hash
from .models import (
    AuditLog,
    AuditOutbox,
    CrashLocationOriginal,
    CrashReport,
    CrashReportVersion,
    IdempotencyKey,
    Organisation,
    Role,
    UserIdentity,
    UserRole,
)


class AuthenticatedApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.org_a = Organisation.objects.create(name="API Org A", org_type="other")
        self.org_b = Organisation.objects.create(name="API Org B", org_type="other")
        self.user = UserIdentity.objects.create(
            email="api-user@example.invalid",
            full_name="API User",
            organisation=self.org_a,
            password_hash=make_password("Strong-Test-Password-2026"),
        )
        self.role = Role.objects.create(
            code="api_reporter",
            name="API Reporter",
            capabilities=["report.read", "report.create"],
        )
        UserRole.objects.create(user=self.user, role=self.role, organisation=self.org_a)
        self.report_a = CrashReport.objects.create(
            occurred_at=timezone.now(),
            severity="serious",
            data_class="test",
            source_channel="test",
            organisation=self.org_a,
            reporter=self.user,
        )
        self.report_b = CrashReport.objects.create(
            occurred_at=timezone.now(),
            severity="serious",
            data_class="test",
            source_channel="test",
            organisation=self.org_b,
        )
        self.client = Client(enforce_csrf_checks=True)

    def csrf_token(self):
        response = self.client.get("/api/v1/auth/csrf/")
        self.assertEqual(response.status_code, 200)
        return response.json()["csrfToken"]

    def login(self):
        token = self.csrf_token()
        response = self.client.post(
            "/api/v1/auth/login/",
            {"identifier": "api-user@example.invalid", "password": "Strong-Test-Password-2026"},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response

    def report_payload(self):
        occurred = timezone.now().replace(microsecond=0).isoformat()
        return {
            "organisation_id": str(self.org_a.id),
            "occurred_at": occurred,
            "severity": "serious",
            "location": {"type": "Point", "coordinates": [32.5825, 0.3476]},
            "location_accuracy_m": 12.34,
            "location_source": "gps",
            "road_name": "Synthetic Test Road",
            "casualty_assessment_status": "unknown",
        }

    def post_report(self, payload, key):
        token = self.csrf_token()
        return self.client.post(
            "/api/v1/reports/",
            payload,
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
            HTTP_IDEMPOTENCY_KEY=key,
        )

    def reset_db_role(self):
        with connection.cursor() as cursor:
            cursor.execute("RESET ROLE")

    def test_login_me_report_list_detail_and_logout(self):
        self.login()
        me = self.client.get("/api/v1/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["id"], str(self.user.id))

        listing = self.client.get("/api/v1/reports/")
        self.assertEqual(listing.status_code, 200)
        visible = {row["id"] for row in listing.json()["results"]}
        self.assertEqual(visible, {str(self.report_a.id)})

        hidden = self.client.get(f"/api/v1/reports/{self.report_b.id}/")
        self.assertEqual(hidden.status_code, 404)

        token = self.csrf_token()
        logout_response = self.client.post(
            "/api/v1/auth/logout/",
            {},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(logout_response.status_code, 204)
        self.assertEqual(self.client.get("/api/v1/auth/me/").status_code, 403)

    def test_report_create_persists_version_original_location_and_paired_audit(self):
        self.login()
        key = str(uuid.uuid4())
        response = self.post_report(self.report_payload(), key)
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.reset_db_role()

        report = CrashReport.objects.get(pk=body["id"])
        self.assertEqual(report.organisation_id, self.org_a.id)
        self.assertEqual(report.reporter_id, self.user.id)
        self.assertEqual(report.data_class, "test")
        self.assertEqual(report.verification_status, "unverified")
        self.assertIsNone(report.verified_by_id)
        self.assertEqual(report.source_channel, "web")
        self.assertEqual(CrashReport.objects.filter(pk=report.id).count(), 1)
        self.assertEqual(CrashReportVersion.objects.filter(crash_report=report).count(), 1)
        self.assertEqual(CrashLocationOriginal.objects.filter(crash_report=report).count(), 1)

        audit = AuditLog.objects.get(object_id=report.id, action="report.created")
        outbox = AuditOutbox.objects.get(event_id=audit.event_id)
        self.assertEqual(audit.stream_id, outbox.stream_id)
        self.assertEqual(audit.sequence_number, outbox.sequence_number)
        self.assertEqual(audit.changes, outbox.payload["changes"])
        self.assertEqual(outbox.previous_hash, "0" * 64)
        self.assertEqual(outbox.payload["event_hash"], outbox.event_hash)
        self.assertEqual(
            audit_event_hash(
                event_id=audit.event_id,
                stream_id=audit.stream_id,
                sequence_number=audit.sequence_number,
                previous_hash=outbox.previous_hash,
                actor_id=audit.actor_id,
                executing_service=audit.executing_service,
                action=audit.action,
                object_type=audit.object_type,
                object_id=audit.object_id,
                changes=audit.changes,
                created_at=audit.created_at,
            ),
            outbox.event_hash,
        )
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        self.assertEqual(IdempotencyKey.objects.get(key=key).state, "completed")

    def test_report_create_idempotency_replay_and_payload_conflict(self):
        self.login()
        key = str(uuid.uuid4())
        payload = self.report_payload()
        first = self.post_report(payload, key)
        self.assertEqual(first.status_code, 201, first.content)
        first_id = first.json()["id"]

        replay = self.post_report(payload, key)
        self.assertEqual(replay.status_code, 201, replay.content)
        self.assertEqual(replay.json()["id"], first_id)
        self.reset_db_role()
        self.assertEqual(AuditOutbox.objects.count(), 1)

        changed = dict(payload)
        changed["severity"] = "slight"
        conflict = self.post_report(changed, key)
        self.assertEqual(conflict.status_code, 409)
        self.reset_db_role()
        self.assertEqual(AuditOutbox.objects.count(), 1)

    def test_report_create_rejects_client_controlled_fields(self):
        self.login()
        payload = self.report_payload()
        payload["data_class"] = "real"
        response = self.post_report(payload, str(uuid.uuid4()))
        self.assertEqual(response.status_code, 400)
        self.reset_db_role()
        self.assertEqual(AuditOutbox.objects.count(), 0)

    def test_report_create_requires_idempotency_key(self):
        self.login()
        token = self.csrf_token()
        response = self.client.post(
            "/api/v1/reports/",
            self.report_payload(),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 400)

    def test_report_create_requires_report_create_capability(self):
        viewer = UserIdentity.objects.create(
            email="api-viewer@example.invalid",
            full_name="API Viewer",
            organisation=self.org_a,
            password_hash=make_password("Strong-Viewer-Password-2026"),
        )
        viewer_role = Role.objects.create(
            code="api_viewer_only",
            name="API Viewer Only",
            capabilities=["report.read"],
        )
        UserRole.objects.create(user=viewer, role=viewer_role, organisation=self.org_a)
        client = Client(enforce_csrf_checks=True)
        csrf = client.get("/api/v1/auth/csrf/").json()["csrfToken"]
        login = client.post(
            "/api/v1/auth/login/",
            {"identifier": viewer.email, "password": "Strong-Viewer-Password-2026"},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(login.status_code, 200, login.content)
        csrf = client.get("/api/v1/auth/csrf/").json()["csrfToken"]
        response = client.post(
            "/api/v1/reports/",
            self.report_payload(),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(response.status_code, 403)
        self.reset_db_role()
        self.assertEqual(AuditOutbox.objects.count(), 0)

    def test_login_requires_csrf(self):
        response = self.client.post(
            "/api/v1/auth/login/",
            {"identifier": "api-user@example.invalid", "password": "Strong-Test-Password-2026"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

    def test_login_rate_limit_applies(self):
        token = self.csrf_token()
        payload = {"identifier": "api-user@example.invalid", "password": "incorrect"}
        for _ in range(5):
            response = self.client.post(
                "/api/v1/auth/login/",
                payload,
                content_type="application/json",
                HTTP_X_CSRFTOKEN=token,
            )
            self.assertEqual(response.status_code, 401)
        blocked = self.client.post(
            "/api/v1/auth/login/",
            payload,
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(blocked.status_code, 429)


class MayaGatewayTests(TestCase):
    def setUp(self):
        cache.clear()
        self.org = Organisation.objects.create(name="MAYA Test Org", org_type="other")
        self.user = UserIdentity.objects.create(
            email="maya-user@example.invalid",
            full_name="MAYA User",
            organisation=self.org,
            password_hash=make_password("Strong-Maya-Password-2026"),
        )
        role = Role.objects.create(
            code="maya_reporter",
            name="MAYA Reporter",
            capabilities=["report.read"],
        )
        UserRole.objects.create(user=self.user, role=role, organisation=self.org)
        self.client = Client(enforce_csrf_checks=True)

    def login(self):
        csrf = self.client.get("/api/v1/auth/csrf/").json()["csrfToken"]
        response = self.client.post(
            "/api/v1/auth/login/",
            {"identifier": self.user.email, "password": "Strong-Maya-Password-2026"},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(response.status_code, 200, response.content)

    def post_maya(self, payload):
        csrf = self.client.get("/api/v1/auth/csrf/").json()["csrfToken"]
        return self.client.post(
            "/api/v1/maya/chat/",
            payload,
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )

    def test_maya_gateway_requires_authentication(self):
        response = self.client.post(
            "/api/v1/maya/chat/", {"message": "Hello"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 403)

    @override_settings(MAYA_BACKEND_URL="")
    def test_maya_gateway_is_disabled_without_backend_configuration(self):
        self.login()
        response = self.post_maya({"message": "Hello"})
        self.assertEqual(response.status_code, 503)

    @override_settings(MAYA_BACKEND_URL="https://maya.example.invalid", MAYA_SERVICE_TOKEN="test-service-token")
    @patch("road_intelligence.api_views.urlopen")
    def test_maya_gateway_proxies_only_chat_payload_server_side(self, mock_urlopen):
        self.login()
        mock_urlopen.return_value.__enter__.return_value.read.return_value = json.dumps({
            "reply": "Hello from MAYA.", "source": "deterministic", "version": "2.2"
        }).encode("utf-8")
        response = self.post_maya(
            {"message": "Hello MAYA", "history": [{"role": "user", "content": "Hi"}]}
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["reply"], "Hello from MAYA.")
        self.assertEqual(response["Cache-Control"], "no-store")
        outbound = mock_urlopen.call_args.args[0]
        self.assertEqual(outbound.full_url, "https://maya.example.invalid/chat")
        self.assertEqual(outbound.get_header("Authorization"), "Bearer test-service-token")
        payload = json.loads(outbound.data.decode("utf-8"))
        self.assertEqual(payload["app"], "saferoad")
        self.assertNotIn("user_id", payload)
        self.assertNotIn("organisation_id", payload)

    @override_settings(MAYA_BACKEND_URL="https://maya.example.invalid")
    def test_maya_gateway_rejects_oversized_history(self):
        self.login()
        response = self.post_maya(
            {"message": "Hello", "history": [{"role": "user", "content": "x" * 2001}]}
        )
        self.assertEqual(response.status_code, 400)


class FrontendShellTests(TestCase):
    def test_home_page_renders_safe_road_and_maya_shell(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "SafeRoad UG")
        self.assertContains(response, "MAYA")
