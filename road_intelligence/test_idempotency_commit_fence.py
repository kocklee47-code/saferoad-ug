import uuid
from datetime import timedelta

from django.db import DatabaseError, transaction
from django.test import TransactionTestCase
from django.utils import timezone

from .models import IdempotencyKey


class IdempotencyCommitFenceTests(TransactionTestCase):
    reset_sequences = True

    def make_reservation(self):
        now = timezone.now()
        return IdempotencyKey.objects.create(
            key=str(uuid.uuid4()),
            scope_type="organisation",
            scope_id=str(uuid.uuid4()),
            endpoint="POST:/api/v1/reports",
            request_hash="a" * 64,
            state="in_progress",
            owner_token=uuid.uuid4(),
            fencing_generation=1,
            lease_expires_at=now + timedelta(minutes=2),
            expires_at=now + timedelta(hours=24),
        )

    def test_valid_live_lease_passes_deferred_commit_check(self):
        with transaction.atomic():
            row = self.make_reservation()
            row.state = "completed"
            row.response_status = 201
            row.response_body = {"ok": True}
            row.save()
            row_id = row.pk
        self.assertTrue(IdempotencyKey.objects.filter(pk=row_id, state="completed").exists())

    def test_lease_expiry_before_commit_is_rejected(self):
        row_id = None
        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                row = self.make_reservation()
                row_id = row.pk
                row.state = "completed"
                row.response_status = 201
                row.response_body = {"ok": True}
                row.save()
                row.lease_expires_at = timezone.now() - timedelta(seconds=1)
                row.save(update_fields=["lease_expires_at"])
        self.assertFalse(IdempotencyKey.objects.filter(pk=row_id).exists())

    def test_owner_change_after_completion_is_rejected(self):
        row_id = None
        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                row = self.make_reservation()
                row_id = row.pk
                row.state = "completed"
                row.response_status = 201
                row.response_body = {"ok": True}
                row.save()
                row.owner_token = uuid.uuid4()
                row.save(update_fields=["owner_token"])
        self.assertFalse(IdempotencyKey.objects.filter(pk=row_id).exists())
