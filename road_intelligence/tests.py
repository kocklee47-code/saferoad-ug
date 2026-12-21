from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from .models import Organisation, UserIdentity, Role, UserRole, CrashReport


class CoreDomainModelTests(TestCase):
    def setUp(self):
        self.org = Organisation.objects.create(name="Synthetic Test Org", org_type="other")
        self.user = UserIdentity.objects.create(email="test@example.invalid", full_name="Synthetic Test User")
        self.role = Role.objects.create(code="test_role", name="Test Role")

    def test_user_requires_email_or_phone(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            UserIdentity.objects.create(full_name="No Contact")

    def test_active_org_role_grant_is_unique(self):
        UserRole.objects.create(user=self.user, role=self.role, organisation=self.org)
        with self.assertRaises(IntegrityError), transaction.atomic():
            UserRole.objects.create(user=self.user, role=self.role, organisation=self.org)

    def test_revoked_org_role_can_be_regranted(self):
        grant = UserRole.objects.create(user=self.user, role=self.role, organisation=self.org)
        grant.revoked_at = timezone.now()
        grant.save(update_fields=["revoked_at"])
        replacement = UserRole.objects.create(user=self.user, role=self.role, organisation=self.org)
        self.assertNotEqual(grant.id, replacement.id)

    def test_crash_defaults_do_not_treat_unknown_as_zero(self):
        report = CrashReport.objects.create(
            occurred_at=timezone.now(),
            severity="serious",
            data_class="test",
            source_channel="test",
        )
        self.assertEqual(report.casualty_assessment_status, "not_assessed")
        self.assertEqual(report.verification_status, "unverified")
        self.assertEqual(report.version, 1)
