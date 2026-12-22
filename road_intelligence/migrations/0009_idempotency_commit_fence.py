from django.db import migrations, models
from django.db.models import Q


SQL = r"""
GRANT CREATE ON SCHEMA app_private TO saferoad_writer_owner;

CREATE OR REPLACE FUNCTION app_private.capture_idempotency_commit_fence()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
BEGIN
    IF NEW.state = 'completed' AND OLD.state = 'in_progress' THEN
        IF OLD.owner_token IS NULL
           OR OLD.fencing_generation < 1
           OR OLD.lease_expires_at IS NULL
           OR OLD.lease_expires_at <= clock_timestamp()
           OR NEW.owner_token IS DISTINCT FROM OLD.owner_token
           OR NEW.fencing_generation IS DISTINCT FROM OLD.fencing_generation
           OR NEW.response_status IS NULL
           OR NEW.response_body IS NULL THEN
            RAISE EXCEPTION 'idempotency completion requires a live lease and unchanged fencing owner'
                USING ERRCODE = '40001';
        END IF;
        NEW.commit_txid := txid_current();
        NEW.commit_owner_token := OLD.owner_token;
        NEW.commit_fencing_generation := OLD.fencing_generation;
        -- Preserve the lease deadline so the deferred commit check can validate it.
        NEW.lease_expires_at := OLD.lease_expires_at;
    ELSIF NEW.state = 'in_progress' AND OLD.state = 'completed' THEN
        NEW.commit_txid := NULL;
        NEW.commit_owner_token := NULL;
        NEW.commit_fencing_generation := NULL;
    END IF;
    RETURN NEW;
END
$fn$;

CREATE OR REPLACE FUNCTION app_private.enforce_idempotency_commit_fence()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_row public.idempotency_keys%ROWTYPE;
BEGIN
    IF NEW.state = 'completed' AND NEW.commit_txid = txid_current() THEN
        SELECT * INTO v_row
        FROM public.idempotency_keys
        WHERE id = NEW.id
        FOR UPDATE;

        IF NOT FOUND
           OR v_row.state IS DISTINCT FROM 'completed'
           OR v_row.commit_txid IS DISTINCT FROM txid_current()
           OR v_row.commit_owner_token IS DISTINCT FROM NEW.owner_token
           OR v_row.commit_fencing_generation IS DISTINCT FROM NEW.fencing_generation
           OR v_row.owner_token IS DISTINCT FROM NEW.owner_token
           OR v_row.fencing_generation IS DISTINCT FROM NEW.fencing_generation
           OR v_row.lease_expires_at IS NULL
           OR v_row.lease_expires_at <= clock_timestamp()
           OR v_row.response_status IS NULL
           OR v_row.response_body IS NULL THEN
            RAISE EXCEPTION 'idempotency owner, fencing generation or lease invalid at transaction commit'
                USING ERRCODE = '40001';
        END IF;
    END IF;
    RETURN NULL;
END
$fn$;

ALTER FUNCTION app_private.capture_idempotency_commit_fence() OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.enforce_idempotency_commit_fence() OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;
REVOKE ALL ON FUNCTION app_private.capture_idempotency_commit_fence() FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.enforce_idempotency_commit_fence() FROM PUBLIC;

CREATE TRIGGER idempotency_capture_commit_fence
BEFORE UPDATE ON public.idempotency_keys
FOR EACH ROW
EXECUTE FUNCTION app_private.capture_idempotency_commit_fence();

CREATE CONSTRAINT TRIGGER idempotency_commit_fence_deferred
AFTER UPDATE ON public.idempotency_keys
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW
EXECUTE FUNCTION app_private.enforce_idempotency_commit_fence();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS idempotency_commit_fence_deferred ON public.idempotency_keys;
DROP TRIGGER IF EXISTS idempotency_capture_commit_fence ON public.idempotency_keys;
DROP FUNCTION IF EXISTS app_private.enforce_idempotency_commit_fence();
DROP FUNCTION IF EXISTS app_private.capture_idempotency_commit_fence();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0008_remove_audit_transaction_gucs"),
    ]

    operations = [
        migrations.AddField(
            model_name="idempotencykey",
            name="commit_txid",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="idempotencykey",
            name="commit_owner_token",
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="idempotencykey",
            name="commit_fencing_generation",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="idempotencykey",
            constraint=models.CheckConstraint(
                condition=(
                    Q(commit_txid__isnull=True, commit_owner_token__isnull=True, commit_fencing_generation__isnull=True)
                    | Q(commit_txid__isnull=False, commit_owner_token__isnull=False, commit_fencing_generation__isnull=False)
                ),
                name="ck_idempotency_commit_fence_consistent",
            ),
        ),
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]
