"""R14-01 canonical audit event framing.

This module encodes the event projection only. It does not persist audit events
or replace the database transaction/outbox controls required by D1.
"""
from __future__ import annotations

import hashlib
import re
import struct
import uuid
from datetime import datetime, timezone
from typing import Any

import rfc8785


class _SqlNull:
    pass


SQL_NULL = _SqlNull()
_NULL_LENGTH = b"\xff\xff\xff\xff"
_MAX_FIELD_LENGTH = 0xFFFFFFFE
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def frame_bytes(value: bytes | None) -> bytes:
    """Encode a non-NULL byte value with U32BE length; None is SQL NULL."""
    if value is None:
        return _NULL_LENGTH
    if len(value) > _MAX_FIELD_LENGTH:
        raise ValueError("audit field exceeds the R14 maximum byte length")
    return struct.pack(">I", len(value)) + value


def _uuid_bytes(value: uuid.UUID | str | None) -> bytes | None:
    if value is None:
        return None
    return (value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))).bytes


def _utc_millis(value: datetime) -> bytes:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("created_at must be timezone-aware")
    if value.microsecond % 1000:
        raise ValueError("created_at must be stored at millisecond precision")
    utc_value = value.astimezone(timezone.utc)
    return utc_value.isoformat(timespec="milliseconds").replace("+00:00", "Z").encode("utf-8")


def build_audit_preimage(
    *,
    event_id: uuid.UUID | str,
    stream_id: str,
    sequence_number: int,
    previous_hash: str,
    actor_id: uuid.UUID | str | None,
    executing_service: str | None,
    action: str,
    object_type: str | None,
    object_id: uuid.UUID | str | None,
    changes: Any = SQL_NULL,
    created_at: datetime,
) -> bytes:
    if event_id is None:
        raise ValueError("event_id is required")
    if not isinstance(stream_id, str) or not stream_id:
        raise ValueError("stream_id must be a non-empty string")
    if not isinstance(action, str) or not action:
        raise ValueError("action must be a non-empty string")
    if created_at is None:
        raise ValueError("created_at is required")
    if isinstance(sequence_number, bool) or not isinstance(sequence_number, int):
        raise TypeError("sequence_number must be an integer")
    if not 1 <= sequence_number <= 0xFFFFFFFFFFFFFFFF:
        raise ValueError("sequence_number must be a positive unsigned 64-bit integer")
    if not _HASH_RE.fullmatch(previous_hash):
        raise ValueError("previous_hash must be 64 lowercase hexadecimal characters")

    previous_hash_bytes = bytes.fromhex(previous_hash)
    changes_bytes = None if changes is SQL_NULL else rfc8785.dumps(changes)

    fields = (
        _uuid_bytes(event_id),
        stream_id.encode("utf-8"),
        struct.pack(">Q", sequence_number),
        previous_hash_bytes,
        _uuid_bytes(actor_id),
        None if executing_service is None else executing_service.encode("utf-8"),
        action.encode("utf-8"),
        None if object_type is None else object_type.encode("utf-8"),
        _uuid_bytes(object_id),
        changes_bytes,
        _utc_millis(created_at),
    )
    return b"".join(frame_bytes(field) for field in fields)


def audit_event_hash(**event_fields: Any) -> str:
    return hashlib.sha256(build_audit_preimage(**event_fields)).hexdigest()
