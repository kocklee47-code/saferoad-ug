import uuid
from datetime import timedelta

from django.db import IntegrityError, connection, transaction
from django.test import TransactionTestCase
from django.utils import timezone

from .models import AuditLog, Organisation, Role, UserIdentity, UserRole


class AuditPairConstraintTests(TransactionTestCase):
    reset_sequences = True

    def test_orphan_audit_log_is_rejected_at_deferred_constraint_check(self):
        event_id = uuid.uuid4()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AuditLog.objects.create(
                    event_id=event_id,
                    stream_id="org:11111111-2222-3333-4444-555555555555",
                    sequence_number=1,
                    actor_id=None,
                    executing_service="test",
                    action="test.orphan",
                    object_type="test",
                    object_id=uuid.uuid4(),
                    changes={"test": True},
                    created_at=timezone.now(),
                )
                with connection.cursor() as cursor:
                    cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")


class AuditSequenceReservationTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.organisation = Organisation.objects.create(name="Audit Reservation Org", org_type="other")
        self.user = UserIdentity.objects.create(email="audit-reservation@example.invalid", full_name="Audit Reservation")
        self.role = Role.objects.create(
            code="audit_reservation_reporter",
            name="Audit Reservation Reporter",
            capabilities=["report.create"],
        )
        UserRole.objects.create(user=self.user, role=self.role, organisation=self.organisation)

    def _reserve(self):
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL ROLE saferoad_app")
                cursor.execute(
                    "SELECT app_private.establish_trusted_actor(%s, %s, %s)",
                    [str(self.user.id), str(uuid.uuid4()), timezone.now() + timedelta(minutes=2)],
                )
                key = str(uuid.uuid4())
                owner = uuid.uuid4()
                cursor.execute(
                    "SELECT result_state, owner_token, fencing_generation "
                    "FROM app_private.reserve_idempotency_key(%s, %s, %s, %s, %s, %s)",
                    [
                        "organisation", str(self.organisation.id), "POST:/api/v1/reports",
                        key, "a" * 64, str(owner),
                    ],
                )
                reservation = cursor.fetchone()
                self.assertEqual(reservation[0], "reserved")
                cursor.execute(
                    "SELECT sequence_number, previous_hash "
                    "FROM app_private.reserve_audit_sequence(%s, %s, %s)",
                    ["org:" + str(self.organisation.id), key, str(owner)],
                )
                return cursor.fetchone()

    def test_abandoned_reservation_is_reclaimed_without_sequence_gap(self):
        first = self._reserve()
        second = self._reserve()
        self.assertEqual(first[0], 1)
        self.assertEqual(second[0], 1)
        self.assertEqual(first[1], "0" * 64)
        self.assertEqual(second[1], "0" * 64)
