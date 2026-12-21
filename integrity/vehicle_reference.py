"""Privacy-preserving vehicle registration references.

Raw registration strings are accepted only in memory, normalised and HMACed.
Callers must never persist or log the raw value.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import unicodedata
from collections.abc import Mapping


_REFERENCE_RE = re.compile(r"^(?P<version>[1-9][0-9]{0,8}):(?P<digest>[0-9a-f]{64})$")


def normalise_registration(value: str) -> bytes:
    if not isinstance(value, str):
        raise TypeError("registration must be a string")
    normalised = unicodedata.normalize("NFKC", value).upper()
    compact = "".join(ch for ch in normalised if ("A" <= ch <= "Z") or ("0" <= ch <= "9"))
    if not compact:
        raise ValueError("registration normalises to an empty value")
    return compact.encode("utf-8")


def vehicle_reference(value: str, *, key_version: int, key: bytes) -> str:
    if isinstance(key_version, bool) or not isinstance(key_version, int) or key_version < 1:
        raise ValueError("key_version must be a positive integer")
    if not isinstance(key, bytes) or len(key) < 32:
        raise ValueError("HMAC key must contain at least 32 bytes")
    digest = hmac.new(key, normalise_registration(value), hashlib.sha256).hexdigest()
    return f"{key_version}:{digest}"


def verify_vehicle_reference(value: str, reference: str, *, keys: Mapping[int, bytes]) -> bool:
    if not isinstance(reference, str):
        return False
    match = _REFERENCE_RE.fullmatch(reference)
    if not match:
        return False
    version = int(match.group("version"))
    key = keys.get(version)
    if key is None:
        return False
    try:
        expected = vehicle_reference(value, key_version=version, key=key)
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(expected, reference)
