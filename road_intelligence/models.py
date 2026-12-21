import uuid

from django.contrib.gis.db import models as gis_models
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from .fields import CITextField

ORG_TYPES = [
    ("police", "Police"), ("unra", "UNRA"), ("mowt", "MoWT"),
    ("kcca", "KCCA"), ("district", "District"), ("fleet", "Fleet"),
    ("ngo", "NGO"), ("hospital", "Hospital"), ("other", "Other"),
]
CRASH_SEVERITIES = [("fatal", "Fatal"), ("serious", "Serious"), ("slight", "Slight"), ("damage", "Damage")]
DATA_CLASSES = [("real", "Real"), ("simulated", "Simulated"), ("test", "Test")]
CASUALTY_STATES = [
    ("confirmed_none", "Confirmed none"), ("recorded", "Recorded"),
    ("unknown", "Unknown"), ("not_assessed", "Not assessed"),
]
VERIFICATION_STATES = [
    ("unverified", "Unverified"), ("under_review", "Under review"),
    ("verified", "Verified"), ("rejected", "Rejected"), ("duplicate", "Duplicate"),
]
CASUALTY_SEVERITIES = [("killed", "Killed"), ("injured_serious", "Serious injury"), ("injured_slight", "Slight injury")]
EVIDENCE_SCAN_STATES = [("pending", "Pending"), ("clean", "Clean"), ("quarantined", "Quarantined"), ("error", "Error")]
IDEMPOTENCY_SCOPE_TYPES = [("user", "User"), ("anonymous", "Anonymous"), ("organisation", "Organisation")]
IDEMPOTENCY_STATES = [("in_progress", "In progress"), ("completed", "Completed")]
OUTBOX_DELIVERY_STATES = [("pending", "Pending"), ("delivered", "Delivered"), ("dead_letter", "Dead letter")]


class Organisation(models.Model):
    ORG_TYPES = ORG_TYPES
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    short_code = models.CharField(max_length=32, null=True, blank=True)
    org_type = models.CharField(max_length=32, choices=ORG_TYPES)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "organisations"
        constraints = [
            models.UniqueConstraint(fields=["short_code"], condition=Q(short_code__isnull=False), name="uq_org_short_code_present"),
            models.CheckConstraint(condition=Q(org_type__in=[x[0] for x in ORG_TYPES]), name="ck_org_type_valid"),
        ]


class UserIdentity(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = CITextField(max_length=254, null=True, blank=True)
    phone = models.CharField(max_length=20, null=True, blank=True)
    password_hash = models.CharField(max_length=255, null=True, blank=True)
    full_name = models.CharField(max_length=255, null=True, blank=True)
    organisation = models.ForeignKey(Organisation, null=True, blank=True, on_delete=models.PROTECT, related_name="home_users")
    is_active = models.BooleanField(default=True)
    last_login_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "users"
        constraints = [
            models.CheckConstraint(condition=Q(email__isnull=False) | Q(phone__isnull=False), name="ck_user_email_or_phone"),
            models.UniqueConstraint(fields=["email"], condition=Q(email__isnull=False), name="uq_user_email_present"),
            models.UniqueConstraint(fields=["phone"], condition=Q(phone__isnull=False), name="uq_user_phone_present"),
        ]


class Role(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=128)
    description = models.TextField(null=True, blank=True)
    is_system = models.BooleanField(default=False)

    class Meta:
        db_table = "roles"


class UserRole(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(UserIdentity, on_delete=models.PROTECT, related_name="role_grants")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="user_grants")
    organisation = models.ForeignKey(Organisation, null=True, blank=True, on_delete=models.PROTECT, related_name="role_grants")
    geographic_scope_ref = models.UUIDField(null=True, blank=True)
    granted_by = models.ForeignKey(UserIdentity, null=True, blank=True, on_delete=models.PROTECT, related_name="grants_made")
    granted_at = models.DateTimeField(default=timezone.now)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "user_roles"
        constraints = [
            models.UniqueConstraint(fields=["user", "role", "organisation"], condition=Q(revoked_at__isnull=True, organisation__isnull=False), name="uq_active_user_role_org"),
            models.UniqueConstraint(fields=["user", "role"], condition=Q(revoked_at__isnull=True, organisation__isnull=True), name="uq_active_user_role_global"),
        ]


class CrashReport(models.Model):
    SEVERITIES = CRASH_SEVERITIES
    DATA_CLASSES = DATA_CLASSES
    CASUALTY_STATES = CASUALTY_STATES
    VERIFICATION_STATES = VERIFICATION_STATES
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    external_ref = models.CharField(max_length=64, null=True, blank=True)
    occurred_at = models.DateTimeField()
    reported_at = models.DateTimeField(default=timezone.now)
    severity = models.CharField(max_length=16, choices=SEVERITIES)
    data_class = models.CharField(max_length=16, choices=DATA_CLASSES)
    location = gis_models.PointField(srid=4326, geography=True, null=True, blank=True)
    location_accuracy_m = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    location_source = models.CharField(max_length=32, null=True, blank=True)
    road_name = models.CharField(max_length=255, null=True, blank=True)
    casualty_assessment_status = models.CharField(max_length=32, choices=CASUALTY_STATES, default="not_assessed")
    verification_status = models.CharField(max_length=16, choices=VERIFICATION_STATES, default="unverified")
    verified_by = models.ForeignKey(UserIdentity, null=True, blank=True, on_delete=models.PROTECT, related_name="verified_reports")
    verified_at = models.DateTimeField(null=True, blank=True)
    verification_notes = models.TextField(null=True, blank=True)
    source_channel = models.CharField(max_length=16)
    reporter = models.ForeignKey(UserIdentity, null=True, blank=True, on_delete=models.PROTECT, related_name="submitted_reports")
    organisation = models.ForeignKey(Organisation, null=True, blank=True, on_delete=models.PROTECT, related_name="crash_reports")
    import_batch_id = models.UUIDField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "crash_reports"
        constraints = [
            models.CheckConstraint(condition=Q(severity__in=[x[0] for x in CRASH_SEVERITIES]), name="ck_crash_severity"),
            models.CheckConstraint(condition=Q(data_class__in=[x[0] for x in DATA_CLASSES]), name="ck_crash_data_class"),
            models.CheckConstraint(condition=Q(casualty_assessment_status__in=[x[0] for x in CASUALTY_STATES]), name="ck_crash_casualty_state"),
            models.CheckConstraint(condition=Q(verification_status__in=[x[0] for x in VERIFICATION_STATES]), name="ck_crash_verification_state"),
            models.CheckConstraint(condition=Q(location_accuracy_m__isnull=True) | Q(location_accuracy_m__gte=0), name="ck_crash_location_accuracy_nonnegative"),
            models.CheckConstraint(condition=Q(version__gte=1), name="ck_crash_version_positive"),
            models.UniqueConstraint(fields=["organisation", "external_ref"], condition=Q(organisation__isnull=False, external_ref__isnull=False), name="uq_crash_org_external_ref"),
        ]
        indexes = [
            models.Index(fields=["organisation", "occurred_at"], name="ix_crash_org_occurred"),
            models.Index(fields=["verification_status", "occurred_at"], name="ix_crash_verification_time"),
        ]


class CrashLocationOriginal(models.Model):
    crash_report = models.OneToOneField(CrashReport, primary_key=True, on_delete=models.PROTECT, related_name="original_location")
    location = gis_models.PointField(srid=4326, geography=True, null=True, blank=True)
    accuracy_m = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    source = models.CharField(max_length=32, null=True, blank=True)
    captured_at = models.DateTimeField()
    raw_payload = models.JSONField(null=True, blank=True)

    class Meta:
        db_table = "crash_location_originals"
        constraints = [
            models.CheckConstraint(condition=Q(accuracy_m__isnull=True) | Q(accuracy_m__gte=0), name="ck_original_accuracy_nonnegative"),
        ]


class CrashLocationCorrection(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    crash_report = models.ForeignKey(CrashReport, on_delete=models.PROTECT, related_name="location_corrections")
    previous_location = gis_models.PointField(srid=4326, geography=True, null=True, blank=True)
    new_location = gis_models.PointField(srid=4326, geography=True)
    previous_accuracy_m = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    new_accuracy_m = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    reason = models.TextField()
    corrected_by = models.ForeignKey(UserIdentity, on_delete=models.PROTECT, related_name="location_corrections_made")
    corrected_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "crash_location_corrections"
        constraints = [
            models.CheckConstraint(condition=Q(previous_accuracy_m__isnull=True) | Q(previous_accuracy_m__gte=0), name="ck_corr_prev_accuracy_nonnegative"),
            models.CheckConstraint(condition=Q(new_accuracy_m__isnull=True) | Q(new_accuracy_m__gte=0), name="ck_corr_new_accuracy_nonnegative"),
        ]


class CrashReportVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    crash_report = models.ForeignKey(CrashReport, on_delete=models.PROTECT, related_name="versions")
    version = models.PositiveIntegerField()
    recorded_at = models.DateTimeField()
    snapshot = models.JSONField()

    class Meta:
        db_table = "crash_report_versions"
        constraints = [
            models.UniqueConstraint(fields=["crash_report", "version"], name="uq_crash_report_version"),
            models.CheckConstraint(condition=Q(version__gte=1), name="ck_crash_report_version_positive"),
        ]


class VerificationEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    crash_report = models.ForeignKey(CrashReport, on_delete=models.PROTECT, related_name="verification_events")
    report_version = models.PositiveIntegerField(null=True, blank=True)
    from_status = models.CharField(max_length=16, null=True, blank=True)
    to_status = models.CharField(max_length=16)
    actor = models.ForeignKey(UserIdentity, on_delete=models.PROTECT, related_name="verification_actions")
    authorising_role = models.ForeignKey(Role, null=True, blank=True, on_delete=models.PROTECT)
    authorising_org = models.ForeignKey(Organisation, null=True, blank=True, on_delete=models.PROTECT)
    notes = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "verification_events"
        constraints = [
            models.CheckConstraint(condition=Q(report_version__isnull=True) | Q(report_version__gte=1), name="ck_verification_version_positive"),
            models.CheckConstraint(condition=Q(to_status__in=[x[0] for x in CrashReport.VERIFICATION_STATES]), name="ck_verification_to_status"),
            models.CheckConstraint(condition=Q(from_status__isnull=True) | Q(from_status__in=[x[0] for x in CrashReport.VERIFICATION_STATES]), name="ck_verification_from_status"),
        ]


class CrashParty(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    crash_report = models.ForeignKey(CrashReport, on_delete=models.PROTECT, related_name="parties")
    party_sequence = models.PositiveSmallIntegerField()
    party_type = models.CharField(max_length=32)
    vehicle_type = models.CharField(max_length=64, null=True, blank=True)
    registration_ref = models.CharField(max_length=160, null=True, blank=True)
    protection_used = models.CharField(max_length=32, null=True, blank=True)

    class Meta:
        db_table = "crash_parties"
        constraints = [
            models.UniqueConstraint(fields=["crash_report", "id"], name="uq_party_report_id"),
            models.UniqueConstraint(fields=["crash_report", "party_sequence"], name="uq_party_report_sequence"),
        ]


class CrashCasualty(models.Model):
    SEVERITIES = CASUALTY_SEVERITIES
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    crash_report = models.ForeignKey(CrashReport, on_delete=models.PROTECT, related_name="casualties")
    party = models.ForeignKey(CrashParty, null=True, blank=True, on_delete=models.PROTECT, related_name="casualties")
    severity = models.CharField(max_length=32, choices=SEVERITIES)
    age_band = models.CharField(max_length=32, null=True, blank=True)
    sex = models.CharField(max_length=16, null=True, blank=True)
    protection_used = models.CharField(max_length=32, null=True, blank=True)

    class Meta:
        db_table = "crash_casualties"
        constraints = [
            models.CheckConstraint(condition=Q(severity__in=[x[0] for x in CASUALTY_SEVERITIES]), name="ck_casualty_severity"),
        ]


class Evidence(models.Model):
    SCAN_STATES = EVIDENCE_SCAN_STATES
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    crash_report = models.ForeignKey(CrashReport, on_delete=models.PROTECT, related_name="evidence")
    file_key = models.CharField(max_length=512)
    original_filename = models.CharField(max_length=255, null=True, blank=True)
    content_type = models.CharField(max_length=128)
    size_bytes = models.BigIntegerField()
    checksum_sha256 = models.CharField(max_length=64)
    malware_scan_status = models.CharField(max_length=32, choices=SCAN_STATES, default="pending")
    uploaded_by = models.ForeignKey(UserIdentity, null=True, blank=True, on_delete=models.PROTECT)
    uploaded_at = models.DateTimeField(default=timezone.now)
    is_sensitive = models.BooleanField(default=True)

    class Meta:
        db_table = "evidence"
        constraints = [
            models.CheckConstraint(condition=Q(size_bytes__gte=0), name="ck_evidence_size_nonnegative"),
            models.CheckConstraint(condition=Q(checksum_sha256__regex=r"^[0-9a-f]{64}$"), name="ck_evidence_sha256_format"),
            models.CheckConstraint(condition=Q(malware_scan_status__in=[x[0] for x in EVIDENCE_SCAN_STATES]), name="ck_evidence_scan_state"),
        ]


class AuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_id = models.UUIDField(unique=True)
    stream_id = models.CharField(max_length=64)
    sequence_number = models.PositiveBigIntegerField()
    actor_id = models.UUIDField(null=True, blank=True)
    executing_service = models.CharField(max_length=64, null=True, blank=True)
    action = models.CharField(max_length=64)
    object_type = models.CharField(max_length=64, null=True, blank=True)
    object_id = models.UUIDField(null=True, blank=True)
    changes = models.JSONField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "audit_log"
        constraints = [
            models.UniqueConstraint(fields=["stream_id", "sequence_number"], name="uq_audit_log_stream_seq"),
            models.CheckConstraint(condition=Q(sequence_number__gte=1), name="ck_audit_log_sequence_positive"),
        ]


class AuditOutbox(models.Model):
    DELIVERY_STATES = [("pending", "Pending"), ("delivered", "Delivered"), ("dead_letter", "Dead letter")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_id = models.UUIDField(unique=True)
    stream_id = models.CharField(max_length=64)
    sequence_number = models.PositiveBigIntegerField()
    previous_hash = models.CharField(max_length=64)
    event_hash = models.CharField(max_length=64)
    payload = models.JSONField()
    delivery_status = models.CharField(max_length=32, choices=DELIVERY_STATES, default="pending")
    created_at = models.DateTimeField(default=timezone.now)
    delivered_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "audit_outbox"
        constraints = [
            models.UniqueConstraint(fields=["stream_id", "sequence_number"], name="uq_audit_outbox_stream_seq"),
            models.CheckConstraint(condition=Q(sequence_number__gte=1), name="ck_audit_outbox_sequence_positive"),
            models.CheckConstraint(condition=Q(previous_hash__regex=r"^[0-9a-f]{64}$"), name="ck_outbox_prev_hash_format"),
            models.CheckConstraint(condition=Q(event_hash__regex=r"^[0-9a-f]{64}$"), name="ck_outbox_event_hash_format"),
            models.CheckConstraint(condition=Q(delivery_status__in=[x[0] for x in OUTBOX_DELIVERY_STATES]), name="ck_outbox_delivery_state"),
        ]


class IdempotencyKey(models.Model):
    SCOPE_TYPES = IDEMPOTENCY_SCOPE_TYPES
    STATES = IDEMPOTENCY_STATES
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    key = models.CharField(max_length=255)
    scope_type = models.CharField(max_length=32, choices=SCOPE_TYPES)
    scope_id = models.CharField(max_length=128)
    endpoint = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)
    response_status = models.PositiveSmallIntegerField(null=True, blank=True)
    response_body = models.JSONField(null=True, blank=True)
    state = models.CharField(max_length=16, choices=STATES, default="in_progress")
    owner_token = models.UUIDField(null=True, blank=True)
    fencing_generation = models.PositiveBigIntegerField(default=0)
    lease_expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()

    class Meta:
        db_table = "idempotency_keys"
        constraints = [
            models.UniqueConstraint(fields=["scope_type", "scope_id", "endpoint", "key"], name="uq_idempotency_scope_endpoint_key"),
            models.CheckConstraint(condition=Q(scope_type__in=[x[0] for x in IDEMPOTENCY_SCOPE_TYPES]), name="ck_idempotency_scope_type"),
            models.CheckConstraint(condition=Q(state__in=[x[0] for x in IDEMPOTENCY_STATES]), name="ck_idempotency_state"),
            models.CheckConstraint(condition=Q(request_hash__regex=r"^[0-9a-f]{64}$"), name="ck_idempotency_hash_format"),
        ]
