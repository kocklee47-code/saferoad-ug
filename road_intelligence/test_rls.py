from datetime import timedelta
import uuid

from django.db import DatabaseError, IntegrityError, connection, transaction
from django.test import TestCase
from django.utils import timezone

from .models import Organisation, UserIdentity, Role, UserRole, CrashReport


class RLSIsolationTests(TestCase):
    def setUp(self):
        self.org_a = Organisation.objects.create(name="Synthetic Org A", org_type="other")
        self.org_b = Organisation.objects.create(name="Synthetic Org B", org_type="other")
        self.user_a = UserIdentity.objects.create(email="actor-a@example.invalid", full_name="Actor A")
        self.user_b = UserIdentity.objects.create(email="actor-b@example.invalid", full_name="Actor B")
        self.role = Role.objects.create(code="reporter", name="Reporter", capabilities=["report.read"])
        UserRole.objects.create(user=self.user_a, role=self.role, organisation=self.org_a)
        UserRole.objects.create(user=self.user_b, role=self.role, organisation=self.org_b)
        self.report_a = CrashReport.objects.create(
            occurred_at=timezone.now(), severity="serious", data_class="test",
            source_channel="test", organisation=self.org_a, reporter=self.user_a
        )
        self.report_b = CrashReport.objects.create(
            occurred_at=timezone.now(), severity="serious", data_class="test",
            source_channel="test", organisation=self.org_b, reporter=self.user_b
        )

    def establish_as_app(self, actor_id, jti=None):
        token_jti = jti or uuid.uuid4()
        expires = timezone.now() + timedelta(minutes=2)
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE saferoad_app")
            cursor.execute(
                "SELECT app_private.establish_trusted_actor(%s, %s, %s)",
                [str(actor_id), str(token_jti), expires],
            )
            token = cursor.fetchone()[0]
            return token if isinstance(token, uuid.UUID) else uuid.UUID(str(token))

    def test_actor_sees_only_own_organisation_reports(self):
        self.establish_as_app(self.user_a.id)
        with connection.cursor() as cursor:
            cursor.execute("SELECT id::text FROM public.crash_reports ORDER BY id")
            visible = {uuid.UUID(row[0]) for row in cursor.fetchall()}
            cursor.execute("SELECT app_private.current_trusted_actor_id()::text")
            actor = uuid.UUID(cursor.fetchone()[0])
            cursor.execute("SELECT id::text FROM public.organisations ORDER BY id")
            organisations = {uuid.UUID(row[0]) for row in cursor.fetchall()}
        self.assertEqual(actor, self.user_a.id)
        self.assertEqual(visible, {self.report_a.id})
        self.assertEqual(organisations, {self.org_a.id})

    def test_actor_cannot_read_another_users_identity_or_role_grants(self):
        self.establish_as_app(self.user_a.id)
        with connection.cursor() as cursor:
            cursor.execute("SELECT id::text FROM public.users ORDER BY id")
            users = {uuid.UUID(row[0]) for row in cursor.fetchall()}
            cursor.execute("SELECT user_id::text FROM public.user_roles")
            grants = {uuid.UUID(row[0]) for row in cursor.fetchall()}
        self.assertEqual(users, {self.user_a.id})
        self.assertEqual(grants, {self.user_a.id})

    def test_app_role_cannot_directly_insert_crash_reports(self):
        self.establish_as_app(self.user_a.id)
        with self.assertRaises(DatabaseError), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO public.crash_reports "
                    "(id, occurred_at, reported_at, severity, data_class, casualty_assessment_status, "
                    "verification_status, source_channel, version, created_at, updated_at, organisation_id) "
                    "VALUES (%s, %s, %s, 'serious', 'test', 'not_assessed', 'unverified', 'test', 1, %s, %s, %s)",
                    [str(uuid.uuid4()), timezone.now(), timezone.now(), timezone.now(), timezone.now(), str(self.org_a.id)],
                )

    def test_expired_or_malformed_session_context_fails_closed(self):
        token = self.establish_as_app(self.user_a.id)
        with connection.cursor() as cursor:
            cursor.execute("RESET ROLE")
            cursor.execute(
                "UPDATE public.session_identity SET revoked_at = %s WHERE session_token = %s",
                [timezone.now(), str(token)],
            )
            cursor.execute("SET LOCAL ROLE saferoad_app")
            cursor.execute("SELECT app_private.current_trusted_actor_id()")
            self.assertIsNone(cursor.fetchone()[0])
            cursor.execute("SELECT set_config('app.session_token', 'not-a-uuid', true)")
            cursor.execute("SELECT app_private.current_trusted_actor_id()")
            self.assertIsNone(cursor.fetchone()[0])
            cursor.execute("SELECT COUNT(*) FROM public.crash_reports")
            self.assertEqual(cursor.fetchone()[0], 0)

    def test_replayed_assertion_jti_is_rejected(self):
        jti = uuid.uuid4()
        self.establish_as_app(self.user_a.id, jti=jti)
        with self.assertRaises(DatabaseError), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT app_private.establish_trusted_actor(%s, %s, %s)",
                    [str(self.user_a.id), str(jti), timezone.now() + timedelta(minutes=2)],
                )

    def test_helper_role_is_nonlogin_nobypass_and_not_table_owner(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT rolcanlogin, rolbypassrls FROM pg_roles WHERE rolname = 'security_helpers_owner'"
            )
            self.assertEqual(cursor.fetchone(), (False, False))
            cursor.execute(
                "SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid = 'public.session_identity'::regclass"
            )
            self.assertNotEqual(cursor.fetchone()[0], "security_helpers_owner")

    def test_all_protected_tables_have_forced_rls(self):
        names = [
            "organisations", "users", "roles", "user_roles", "crash_reports",
            "crash_location_originals", "crash_location_corrections", "crash_report_versions",
            "verification_events", "crash_parties", "crash_casualties", "evidence",
            "audit_log", "audit_outbox", "idempotency_keys", "audit_stream_allocator",
            "actor_assertion_jti", "session_identity", "import_batches", "black_spot_runs",
            "black_spot_run_inputs", "black_spot_run_organisations",
            "data_subject_requests", "sensitive_export_requests",
        ]
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity "
                "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='public' AND c.relname = ANY(%s)",
                [names],
            )
            rows = cursor.fetchall()
        self.assertEqual(len(rows), len(names))
        self.assertTrue(all(row[1] and row[2] for row in rows))

    def test_current_trusted_session_can_be_revoked_by_controlled_function(self):
        self.establish_as_app(self.user_a.id)
        with connection.cursor() as cursor:
            cursor.execute("SELECT app_private.revoke_current_trusted_actor_session()")
            self.assertTrue(cursor.fetchone()[0])
            cursor.execute("SELECT app_private.current_trusted_actor_id()")
            self.assertIsNone(cursor.fetchone()[0])
            cursor.execute("SELECT COUNT(*) FROM public.crash_reports")
            self.assertEqual(cursor.fetchone()[0], 0)
