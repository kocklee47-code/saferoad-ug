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

    def test_casualty_cannot_reference_party_from_another_report(self):
        from .models import CrashParty, CrashCasualty
        report_a = CrashReport.objects.create(
            occurred_at=timezone.now(), severity="serious", data_class="test", source_channel="test"
        )
        report_b = CrashReport.objects.create(
            occurred_at=timezone.now(), severity="serious", data_class="test", source_channel="test"
        )
        party_b = CrashParty.objects.create(
            crash_report=report_b, party_sequence=1, party_type="vehicle"
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            CrashCasualty.objects.create(
                crash_report=report_a, party=party_b, severity="injured_slight"
            )

    def test_verification_event_version_must_belong_to_same_report(self):
        from .models import CrashReportVersion, VerificationEvent
        report_a = CrashReport.objects.create(
            occurred_at=timezone.now(), severity="serious", data_class="test", source_channel="test"
        )
        report_b = CrashReport.objects.create(
            occurred_at=timezone.now(), severity="serious", data_class="test", source_channel="test"
        )
        CrashReportVersion.objects.create(
            crash_report=report_b, version=1, recorded_at=timezone.now(), snapshot={"synthetic": True}
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            VerificationEvent.objects.create(
                crash_report=report_a, report_version=1, to_status="under_review", actor=self.user
            )

    def test_black_spot_completed_run_requires_reproducibility_metadata(self):
        from .models import BlackSpotRun
        with self.assertRaises(IntegrityError), transaction.atomic():
            BlackSpotRun.objects.create(created_by=self.user, status="completed")

    def test_session_expiry_must_follow_establishment(self):
        from .models import ActorAssertionJti, SessionIdentity
        now = timezone.now()
        jti = ActorAssertionJti.objects.create(actor=self.user, issued_at=now, expires_at=now + timezone.timedelta(minutes=5))
        with self.assertRaises(IntegrityError), transaction.atomic():
            SessionIdentity.objects.create(
                actor=self.user, assertion_jti=jti, established_at=now,
                expires_at=now, revoked_at=None
            )

    def test_black_spot_input_version_must_belong_to_report(self):
        from .models import BlackSpotRun, BlackSpotRunInput, CrashReportVersion
        report_a = CrashReport.objects.create(
            occurred_at=timezone.now(), severity="serious", data_class="test", source_channel="test"
        )
        report_b = CrashReport.objects.create(
            occurred_at=timezone.now(), severity="serious", data_class="test", source_channel="test"
        )
        CrashReportVersion.objects.create(
            crash_report=report_b, version=1, recorded_at=timezone.now(), snapshot={"synthetic": True}
        )
        run = BlackSpotRun.objects.create(created_by=self.user, parameters={})
        with self.assertRaises(IntegrityError), transaction.atomic():
            BlackSpotRunInput.objects.create(
                run=run, crash_report=report_a, report_version=1, input_snapshot_hash="0" * 64
            )
