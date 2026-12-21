from django.contrib.auth.hashers import make_password
from django.db import connection
from django.test import TestCase

from .auth_backend import UserIdentityBackend
from .models import UserIdentity


class AuthLookupTests(TestCase):
    def setUp(self):
        self.user = UserIdentity.objects.create(
            email="auth-test@example.invalid",
            full_name="Auth Test",
            password_hash=make_password("CorrectHorseBatteryStaple-2026"),
        )
        self.inactive = UserIdentity.objects.create(
            email="inactive@example.invalid",
            full_name="Inactive",
            is_active=False,
            password_hash=make_password("Another-Correct-Password-2026"),
        )

    def test_app_role_uses_auth_function_without_general_user_table_access(self):
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE saferoad_app")
            cursor.execute("SELECT COUNT(*) FROM public.users")
            self.assertEqual(cursor.fetchone()[0], 0)
            cursor.execute(
                "SELECT id::text FROM app_private.auth_lookup_user(%s)",
                ["auth-test@example.invalid"],
            )
            self.assertEqual(cursor.fetchone()[0], str(self.user.id))
            cursor.execute(
                "SELECT id::text FROM app_private.auth_lookup_user_by_id(%s)",
                [str(self.user.id)],
            )
            self.assertEqual(cursor.fetchone()[0], str(self.user.id))
            cursor.execute(
                "SELECT id FROM app_private.auth_lookup_user(%s)",
                ["inactive@example.invalid"],
            )
            self.assertIsNone(cursor.fetchone())

    def test_backend_authenticates_correct_password_only(self):
        backend = UserIdentityBackend()
        authenticated = backend.authenticate(
            None, username="auth-test@example.invalid", password="CorrectHorseBatteryStaple-2026"
        )
        self.assertEqual(authenticated.id, self.user.id)
        self.assertIsNone(
            backend.authenticate(None, username="auth-test@example.invalid", password="wrong-password")
        )
        self.assertIsNone(
            backend.authenticate(None, username="missing@example.invalid", password="wrong-password")
        )

    def test_auth_owner_is_nonlogin_nobypass_and_not_table_owner(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT rolcanlogin, rolbypassrls FROM pg_roles WHERE rolname='saferoad_auth_owner'"
            )
            self.assertEqual(cursor.fetchone(), (False, False))
            cursor.execute(
                "SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid='public.users'::regclass"
            )
            self.assertNotEqual(cursor.fetchone()[0], "saferoad_auth_owner")
