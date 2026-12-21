from django.test import SimpleTestCase

from .vehicle_reference import normalise_registration, vehicle_reference, verify_vehicle_reference


class VehicleReferenceTests(SimpleTestCase):
    def setUp(self):
        self.key = b"synthetic-test-key-material-at-least-32-bytes!!"
        self.keyring = {1: self.key}

    def test_case_and_punctuation_normalise_to_same_reference(self):
        first = vehicle_reference("UAX 123A", key_version=1, key=self.key)
        second = vehicle_reference("uax-123a", key_version=1, key=self.key)
        self.assertEqual(first, second)
        self.assertTrue(verify_vehicle_reference("UAX 123A", first, keys=self.keyring))

    def test_nfkc_normalises_full_width_ascii(self):
        self.assertEqual(normalise_registration("ＵＡＸ１２３Ａ"), b"UAX123A")

    def test_non_ascii_and_punctuation_are_removed_after_uppercase(self):
        self.assertEqual(normalise_registration("uax-é_123"), b"UAX123")

    def test_empty_normalised_value_is_rejected(self):
        with self.assertRaises(ValueError):
            normalise_registration(" — / ")

    def test_tampering_and_unknown_key_version_fail(self):
        reference = vehicle_reference("UAX123A", key_version=1, key=self.key)
        self.assertFalse(verify_vehicle_reference("UAX123B", reference, keys=self.keyring))
        self.assertFalse(verify_vehicle_reference("UAX123A", "2:" + reference.split(":", 1)[1], keys=self.keyring))
