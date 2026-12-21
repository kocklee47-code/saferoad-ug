from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.test import Client, TestCase
from django.utils import timezone

from .models import CrashReport, Organisation, Role, UserIdentity, UserRole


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
