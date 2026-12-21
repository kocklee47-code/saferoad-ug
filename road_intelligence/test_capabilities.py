import uuid
from datetime import timedelta

from django.db import connection
from django.test import TestCase
from django.utils import timezone

from .models import CrashReport, Organisation, Role, UserIdentity, UserRole


class CapabilityPolicyTests(TestCase):
    def setUp(self):
        self.org = Organisation.objects.create(name="Capability Org", org_type="other")
        self.user = UserIdentity.objects.create(email="capability@example.invalid", full_name="Capability User")
        self.reporter = Role.objects.create(
            code="capability_reporter", name="Capability Reporter", capabilities=["report.read"]
        )
        UserRole.objects.create(user=self.user, role=self.reporter, organisation=self.org)
        self.report = CrashReport.objects.create(
            occurred_at=timezone.now(), severity="serious", data_class="test",
            source_channel="test", organisation=self.org, reporter=self.user
        )
        self.unassigned = CrashReport.objects.create(
            occurred_at=timezone.now(), severity="slight", data_class="test",
            source_channel="public", organisation=None
        )
        self.viewer = UserIdentity.objects.create(email="viewer@example.invalid", full_name="Viewer")
        self.viewer_role = Role.objects.create(code="capability_viewer", name="Viewer", capabilities=[])
        UserRole.objects.create(user=self.viewer, role=self.viewer_role, organisation=self.org)

    def establish(self, actor_id):
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE saferoad_app")
            cursor.execute(
                "SELECT app_private.establish_trusted_actor(%s, %s, %s)",
                [str(actor_id), str(uuid.uuid4()), timezone.now() + timedelta(minutes=2)],
            )

    def test_org_capability_is_derived_from_role_capability_bundle(self):
        self.establish(self.user.id)
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT app_private.actor_has_org_capability(%s, 'report.read')",
                [str(self.org.id)],
            )
            self.assertTrue(cursor.fetchone()[0])
            cursor.execute("SELECT app_private.actor_has_global_capability('report.read')")
            self.assertFalse(cursor.fetchone()[0])
            cursor.execute("SELECT id::text FROM public.crash_reports")
            visible = {row[0] for row in cursor.fetchall()}
        self.assertEqual(visible, {str(self.report.id)})

    def test_membership_without_report_read_capability_cannot_read_reports(self):
        self.establish(self.viewer.id)
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM public.crash_reports")
            self.assertEqual(cursor.fetchone()[0], 0)

    def test_global_unassigned_capability_is_separate(self):
        global_role = Role.objects.create(
            code="unassigned_reader", name="Unassigned Reader",
            capabilities=["report.read_unassigned"]
        )
        UserRole.objects.create(user=self.user, role=global_role, organisation=None)
        self.establish(self.user.id)
        with connection.cursor() as cursor:
            cursor.execute("SELECT id::text FROM public.crash_reports")
            visible = {row[0] for row in cursor.fetchall()}
        self.assertEqual(visible, {str(self.report.id), str(self.unassigned.id)})
