import hashlib
from datetime import datetime, timezone

from django.test import SimpleTestCase

from .audit_hash import SQL_NULL, audit_event_hash, build_audit_preimage, frame_bytes


class AuditHashR14Tests(SimpleTestCase):
    def fixture(self):
        return {
            "event_id": "00112233-4455-6677-8899-aabbccddeeff",
            "stream_id": "crash:0001",
            "sequence_number": 7,
            "previous_hash": "0" * 64,
            "actor_id": "11111111-2222-3333-4444-555555555555",
            "executing_service": None,
            "action": "report.verified",
            "object_type": "crash_report",
            "object_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
            "changes": {"status": "verified"},
            "created_at": datetime(2026, 12, 22, 12, 34, 56, 789000, tzinfo=timezone.utc),
        }

    def test_r14_reference_preimage_and_sha256_vector(self):
        expected_preimage = (
            "0000001000112233445566778899aabbccddeeff"
            "0000000a63726173683a30303031"
            "000000080000000000000007"
            "000000200000000000000000000000000000000000000000000000000000000000000000"
            "0000001011111111222233334444555555555555"
            "ffffffff"
            "0000000f7265706f72742e7665726966696564"
            "0000000c63726173685f7265706f7274"
            "00000010aaaaaaaabbbbccccddddeeeeeeeeeeee"
            "000000157b22737461747573223a227665726966696564227d"
            "00000018323032362d31322d32325431323a33343a35362e3738395a"
        )
        preimage = build_audit_preimage(**self.fixture())
        self.assertEqual(preimage.hex(), expected_preimage)
        expected_hash = "e61a9f72aef253f7bda7f2fa94f8a17b3b6d798d5d17e0a3b7db07d1135ebcd5"
        self.assertEqual(hashlib.sha256(preimage).hexdigest(), expected_hash)
        self.assertEqual(audit_event_hash(**self.fixture()), expected_hash)

    def test_sql_null_is_distinct_from_empty(self):
        self.assertEqual(frame_bytes(None).hex(), "ffffffff")
        self.assertEqual(frame_bytes(b"").hex(), "00000000")
        self.assertNotEqual(frame_bytes(None), frame_bytes(b""))

    def test_json_null_is_not_sql_null(self):
        fields = self.fixture()
        fields["changes"] = None
        json_null_preimage = build_audit_preimage(**fields)
        self.assertIn(bytes.fromhex("000000046e756c6c"), json_null_preimage)
        fields["changes"] = SQL_NULL
        sql_null_preimage = build_audit_preimage(**fields)
        self.assertNotEqual(json_null_preimage, sql_null_preimage)

    def test_naive_timestamp_is_rejected(self):
        fields = self.fixture()
        fields["created_at"] = datetime(2026, 12, 22, 12, 34, 56, 789000)
        with self.assertRaises(ValueError):
            build_audit_preimage(**fields)

    def test_sequence_must_be_positive_unsigned_64_bit(self):
        fields = self.fixture()
        fields["sequence_number"] = 0
        with self.assertRaises(ValueError):
            build_audit_preimage(**fields)
        fields["sequence_number"] = 2**64
        with self.assertRaises(ValueError):
            build_audit_preimage(**fields)
