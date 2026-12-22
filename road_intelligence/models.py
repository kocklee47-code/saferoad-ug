import uuid

from django.contrib.gis.db import models as gis_models
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.crypto import salted_hmac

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
BLACK_SPOT_STATES = [("running", "Running"), ("completed", "Completed"), ("failed", "Failed")]
IMPORT_STATES = [("staged", "Staged"), ("validated", "Validated"), ("rejected", "Rejected"), ("committed", "Committed"), ("rolled_back", "Rolled back")]
SUBJECT_REQUEST_TYPES = [("access", "Access"), ("correction", "Correction"), ("erasure", "Erasure"), ("objection", "Objection"), ("other", "Other")]
SUBJECT_REQUEST_STATES = [("received", "Received"), ("under_review", "Under review"), ("completed", "Completed"), ("rejected", "Rejected")]
EXPORT_STATES = [("requested", "Requested"), ("approved", "Approved"), ("rejected", "Rejected"), ("generated", "Generated"), ("expired", "Expired")]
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

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False

    @property
    def is_staff(self):
        return False

    @property
    def is_superuser(self):
        return False

    def get_username(self):
        return self.email or self.phone or str(self.pk)

    def get_full_name(self):
        return self.full_name or self.get_username()

    def get_short_name(self):
        return self.get_full_name()

    def get_session_auth_hash(self):
        return salted_hmac(
            "django.contrib.auth.models.AbstractBaseUser.get_session_auth_hash",
            self.password_hash or "",
            secret=settings.SECRET_KEY,
            algorithm="sha256",
        ).hexdigest()

    def has_perm(self, perm, obj=None):
        return False

    def has_module_perms(self, app_label):
        return False

    def __str__(self):
        return self.get_full_name()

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
    capabilities = models.JSONField(default=list)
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
    import_batch = models.ForeignKey("ImportBatch", db_column="import_batch_id", null=True, blank=True, on_delete=models.PROTECT, related_name="reports")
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
    commit_txid = models.BigIntegerField(null=True, blank=True)
    commit_owner_token = models.UUIDField(null=True, blank=True)
    commit_fencing_generation = models.PositiveBigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()

    class Meta:
        db_table = "idempotency_keys"
        constraints = [
            models.UniqueConstraint(fields=["scope_type", "scope_id", "endpoint", "key"], name="uq_idempotency_scope_endpoint_key"),
            models.CheckConstraint(condition=Q(scope_type__in=[x[0] for x in IDEMPOTENCY_SCOPE_TYPES]), name="ck_idempotency_scope_type"),
            models.CheckConstraint(condition=Q(state__in=[x[0] for x in IDEMPOTENCY_STATES]), name="ck_idempotency_state"),
            models.CheckConstraint(condition=Q(request_hash__regex=r"^[0-9a-f]{64}$"), name="ck_idempotency_hash_format"),
            models.CheckConstraint(
                condition=(
                    Q(commit_txid__isnull=True, commit_owner_token__isnull=True, commit_fencing_generation__isnull=True)
                    | Q(commit_txid__isnull=False, commit_owner_token__isnull=False, commit_fencing_generation__isnull=False)
                ),
                name="ck_idempotency_commit_fence_consistent",
            ),
        ]


class AuditStreamAllocator(models.Model):
    stream_id = models.CharField(max_length=64, primary_key=True)
    next_sequence = models.PositiveBigIntegerField(default=1)
    updated_at = models.DateTimeField(default=timezone.now)
    reserved_txid = models.BigIntegerField(null=True, blank=True)
    reserved_sequence = models.PositiveBigIntegerField(null=True, blank=True)
    reserved_previous_hash = models.CharField(max_length=64, null=True, blank=True)
    reserved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "audit_stream_allocator"
        constraints = [
            models.CheckConstraint(condition=Q(next_sequence__gte=1), name="ck_audit_allocator_next_positive"),
            models.CheckConstraint(
                condition=(
                    Q(reserved_txid__isnull=True, reserved_sequence__isnull=True, reserved_previous_hash__isnull=True, reserved_at__isnull=True)
                    | Q(reserved_txid__isnull=False, reserved_sequence__isnull=False, reserved_previous_hash__isnull=False, reserved_at__isnull=False)
                ),
                name="ck_audit_allocator_reservation_consistent",
            ),
        ]


class ActorAssertionJti(models.Model):
    jti = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(UserIdentity, on_delete=models.PROTECT, related_name="assertion_jtis")
    issued_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "actor_assertion_jti"
        constraints = [
            models.CheckConstraint(condition=Q(expires_at__gt=models.F("issued_at")), name="ck_assertion_jti_expiry_after_issue"),
            models.CheckConstraint(condition=Q(revoked_at__isnull=True) | Q(revoked_at__gte=models.F("issued_at")), name="ck_assertion_jti_revoked_after_issue"),
        ]


class SessionIdentity(models.Model):
    session_token = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(UserIdentity, on_delete=models.PROTECT, related_name="sessions")
    assertion_jti = models.ForeignKey(ActorAssertionJti, db_column="assertion_jti", on_delete=models.PROTECT, related_name="sessions")
    established_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "session_identity"
        constraints = [
            models.CheckConstraint(condition=Q(expires_at__gt=models.F("established_at")), name="ck_session_expiry_after_established"),
            models.CheckConstraint(condition=Q(revoked_at__isnull=True) | Q(revoked_at__gte=models.F("established_at")), name="ck_session_revoked_after_established"),
        ]


class ImportBatch(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organisation = models.ForeignKey(Organisation, on_delete=models.PROTECT, related_name="import_batches")
    imported_by = models.ForeignKey(UserIdentity, on_delete=models.PROTECT, related_name="import_batches")
    source_filename = models.CharField(max_length=255, null=True, blank=True)
    source_checksum_sha256 = models.CharField(max_length=64, null=True, blank=True)
    status = models.CharField(max_length=16, choices=IMPORT_STATES, default="staged")
    record_count = models.PositiveIntegerField(null=True, blank=True)
    accepted_count = models.PositiveIntegerField(null=True, blank=True)
    rejected_count = models.PositiveIntegerField(null=True, blank=True)
    validation_report = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    validated_at = models.DateTimeField(null=True, blank=True)
    committed_at = models.DateTimeField(null=True, blank=True)
    rolled_back_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "import_batches"
        constraints = [
            models.CheckConstraint(condition=Q(status__in=[x[0] for x in IMPORT_STATES]), name="ck_import_batch_status"),
            models.CheckConstraint(condition=Q(record_count__isnull=True) | Q(record_count__gte=0), name="ck_import_record_count_nonnegative"),
            models.CheckConstraint(condition=Q(accepted_count__isnull=True) | Q(accepted_count__gte=0), name="ck_import_accepted_nonnegative"),
            models.CheckConstraint(condition=Q(rejected_count__isnull=True) | Q(rejected_count__gte=0), name="ck_import_rejected_nonnegative"),
            models.CheckConstraint(condition=Q(source_checksum_sha256__isnull=True) | Q(source_checksum_sha256__regex=r"^[0-9a-f]{64}$"), name="ck_import_checksum_format"),
        ]


class BlackSpotRun(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    algorithm_version = models.CharField(max_length=64, null=True, blank=True)
    algorithm_implementation = models.CharField(max_length=128, null=True, blank=True)
    build_digest = models.CharField(max_length=128, null=True, blank=True)
    cutoff_time = models.DateTimeField(null=True, blank=True)
    parameters = models.JSONField(default=dict)
    input_set_hash = models.CharField(max_length=64, null=True, blank=True)
    output_summary = models.JSONField(null=True, blank=True)
    random_seeds = models.JSONField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=BLACK_SPOT_STATES, default="running")
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(UserIdentity, on_delete=models.PROTECT, related_name="black_spot_runs")

    class Meta:
        db_table = "black_spot_runs"
        constraints = [
            models.CheckConstraint(condition=Q(status__in=[x[0] for x in BLACK_SPOT_STATES]), name="ck_black_spot_status"),
            models.CheckConstraint(condition=Q(input_set_hash__isnull=True) | Q(input_set_hash__regex=r"^[0-9a-f]{64}$"), name="ck_black_spot_input_hash"),
            models.CheckConstraint(
                condition=~Q(status="completed") | (
                    Q(algorithm_version__isnull=False) &
                    Q(algorithm_implementation__isnull=False) &
                    Q(build_digest__isnull=False) &
                    Q(cutoff_time__isnull=False) &
                    Q(input_set_hash__isnull=False) &
                    Q(output_summary__isnull=False) &
                    Q(random_seeds__isnull=False) &
                    Q(completed_at__isnull=False)
                ),
                name="ck_black_spot_completed_metadata",
            ),
        ]


class BlackSpotRunInput(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.ForeignKey(BlackSpotRun, on_delete=models.PROTECT, related_name="inputs")
    crash_report = models.ForeignKey(CrashReport, on_delete=models.PROTECT, related_name="black_spot_inputs")
    report_version = models.PositiveIntegerField()
    input_snapshot_hash = models.CharField(max_length=64)

    class Meta:
        db_table = "black_spot_run_inputs"
        constraints = [
            models.UniqueConstraint(fields=["run", "crash_report"], name="uq_black_spot_run_report"),
            models.CheckConstraint(condition=Q(report_version__gte=1), name="ck_black_spot_input_version_positive"),
            models.CheckConstraint(condition=Q(input_snapshot_hash__regex=r"^[0-9a-f]{64}$"), name="ck_black_spot_snapshot_hash"),
        ]


class BlackSpotRunOrganisation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.ForeignKey(BlackSpotRun, on_delete=models.PROTECT, related_name="organisations")
    organisation = models.ForeignKey(Organisation, on_delete=models.PROTECT, related_name="black_spot_runs")

    class Meta:
        db_table = "black_spot_run_organisations"
        constraints = [
            models.UniqueConstraint(fields=["run", "organisation"], name="uq_black_spot_run_organisation"),
        ]


class DataSubjectRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subject_ref = models.CharField(max_length=160)
    request_type = models.CharField(max_length=32, choices=SUBJECT_REQUEST_TYPES)
    status = models.CharField(max_length=32, choices=SUBJECT_REQUEST_STATES, default="received")
    organisation = models.ForeignKey(Organisation, null=True, blank=True, on_delete=models.PROTECT, related_name="data_subject_requests")
    requested_by = models.ForeignKey(UserIdentity, null=True, blank=True, on_delete=models.PROTECT, related_name="data_subject_requests")
    requested_at = models.DateTimeField(default=timezone.now)
    due_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    handled_by = models.ForeignKey(UserIdentity, null=True, blank=True, on_delete=models.PROTECT, related_name="handled_subject_requests")
    outcome_notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "data_subject_requests"
        constraints = [
            models.CheckConstraint(condition=Q(request_type__in=[x[0] for x in SUBJECT_REQUEST_TYPES]), name="ck_subject_request_type"),
            models.CheckConstraint(condition=Q(status__in=[x[0] for x in SUBJECT_REQUEST_STATES]), name="ck_subject_request_status"),
        ]


class SensitiveExportRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    requested_by = models.ForeignKey(UserIdentity, on_delete=models.PROTECT, related_name="sensitive_export_requests")
    organisation = models.ForeignKey(Organisation, null=True, blank=True, on_delete=models.PROTECT, related_name="sensitive_export_requests")
    export_type = models.CharField(max_length=64)
    purpose = models.TextField()
    filters = models.JSONField(default=dict)
    status = models.CharField(max_length=16, choices=EXPORT_STATES, default="requested")
    approved_by = models.ForeignKey(UserIdentity, null=True, blank=True, on_delete=models.PROTECT, related_name="approved_exports")
    approved_at = models.DateTimeField(null=True, blank=True)
    executed_at = models.DateTimeField(null=True, blank=True)
    download_count = models.PositiveIntegerField(default=0)
    artifact_key = models.CharField(max_length=512, null=True, blank=True)
    artifact_checksum_sha256 = models.CharField(max_length=64, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "sensitive_export_requests"
        constraints = [
            models.CheckConstraint(condition=Q(status__in=[x[0] for x in EXPORT_STATES]), name="ck_export_request_status"),
            models.CheckConstraint(condition=Q(download_count__gte=0), name="ck_export_download_count_nonnegative"),
            models.CheckConstraint(condition=Q(artifact_checksum_sha256__isnull=True) | Q(artifact_checksum_sha256__regex=r"^[0-9a-f]{64}$"), name="ck_export_checksum_format"),
        ]
