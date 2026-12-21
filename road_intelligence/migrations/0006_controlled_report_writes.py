from django.db import migrations, models
from django.db.models import Q


SQL = r"""
CREATE EXTENSION IF NOT EXISTS pgcrypto;

GRANT USAGE ON SCHEMA public, app_private TO saferoad_writer_owner;
GRANT CREATE ON SCHEMA app_private TO saferoad_writer_owner;
GRANT SELECT ON public.organisations, public.crash_reports, public.audit_log,
    public.audit_outbox, public.idempotency_keys, public.audit_stream_allocator
    TO saferoad_writer_owner;
GRANT INSERT ON public.crash_reports, public.crash_report_versions,
    public.crash_location_originals, public.audit_log, public.audit_outbox,
    public.idempotency_keys TO saferoad_writer_owner;
GRANT UPDATE ON public.audit_stream_allocator, public.idempotency_keys TO saferoad_writer_owner;

CREATE POLICY organisations_writer_select ON public.organisations
    FOR SELECT TO saferoad_writer_owner
    USING (is_active = true AND id = ANY(app_private.current_actor_org_ids()));

CREATE POLICY crash_reports_writer_select ON public.crash_reports
    FOR SELECT TO saferoad_writer_owner
    USING (
        reporter_id = app_private.current_trusted_actor_id()
        AND organisation_id IS NOT NULL
        AND app_private.actor_has_org_capability(organisation_id, 'report.create')
    );

CREATE POLICY crash_reports_writer_insert ON public.crash_reports
    FOR INSERT TO saferoad_writer_owner
    WITH CHECK (
        reporter_id = app_private.current_trusted_actor_id()
        AND organisation_id IS NOT NULL
        AND data_class IN ('test', 'simulated')
        AND verification_status = 'unverified'
        AND verified_by_id IS NULL
        AND verified_at IS NULL
        AND import_batch_id IS NULL
        AND version = 1
        AND deleted_at IS NULL
        AND app_private.actor_has_org_capability(organisation_id, 'report.create')
        AND EXISTS (
            SELECT 1 FROM public.organisations o
            WHERE o.id = organisation_id AND o.is_active = true
        )
    );

CREATE POLICY crash_report_versions_writer_insert ON public.crash_report_versions
    FOR INSERT TO saferoad_writer_owner
    WITH CHECK (
        version = 1
        AND EXISTS (
            SELECT 1 FROM public.crash_reports cr
            WHERE cr.id = crash_report_id
              AND cr.reporter_id = app_private.current_trusted_actor_id()
              AND cr.organisation_id IS NOT NULL
              AND app_private.actor_has_org_capability(cr.organisation_id, 'report.create')
        )
    );

CREATE POLICY crash_location_originals_writer_insert ON public.crash_location_originals
    FOR INSERT TO saferoad_writer_owner
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM public.crash_reports cr
            WHERE cr.id = crash_report_id
              AND cr.reporter_id = app_private.current_trusted_actor_id()
              AND cr.organisation_id IS NOT NULL
              AND app_private.actor_has_org_capability(cr.organisation_id, 'report.create')
        )
    );

CREATE POLICY audit_log_writer_select ON public.audit_log
    FOR SELECT TO saferoad_writer_owner USING (true);
CREATE POLICY audit_log_writer_insert ON public.audit_log
    FOR INSERT TO saferoad_writer_owner
    WITH CHECK (
        actor_id = app_private.current_trusted_actor_id()
        AND action = 'report.created'
        AND object_type = 'crash_report'
    );

CREATE POLICY audit_outbox_writer_select ON public.audit_outbox
    FOR SELECT TO saferoad_writer_owner USING (true);
CREATE POLICY audit_outbox_writer_insert ON public.audit_outbox
    FOR INSERT TO saferoad_writer_owner
    WITH CHECK (
        event_id = (payload->>'event_id')::uuid
        AND stream_id = payload->>'stream_id'
        AND sequence_number = (payload->>'sequence_number')::bigint
        AND previous_hash = payload->>'previous_hash'
        AND event_hash = payload->>'event_hash'
        AND payload->>'actor_id' = app_private.current_trusted_actor_id()::text
    );

CREATE POLICY audit_stream_allocator_writer_all ON public.audit_stream_allocator
    FOR ALL TO saferoad_writer_owner USING (true) WITH CHECK (true);

CREATE POLICY idempotency_keys_writer_all ON public.idempotency_keys
    FOR ALL TO saferoad_writer_owner USING (true) WITH CHECK (true);


CREATE OR REPLACE FUNCTION app_private.reserve_idempotency_key(
    p_scope_type text,
    p_scope_id text,
    p_endpoint text,
    p_key text,
    p_request_hash text,
    p_owner_token uuid,
    p_lease_seconds integer DEFAULT 120
)
RETURNS TABLE (
    result_state text,
    response_status smallint,
    response_body jsonb,
    owner_token uuid,
    fencing_generation bigint
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_row public.idempotency_keys%ROWTYPE;
    v_now timestamptz := clock_timestamp();
    v_org uuid;
BEGIN
    IF app_private.current_trusted_actor_id() IS NULL THEN
        result_state := 'denied'; response_status := NULL; response_body := NULL;
        owner_token := NULL; fencing_generation := NULL; RETURN NEXT; RETURN;
    END IF;
    IF p_scope_type IS DISTINCT FROM 'organisation'
       OR p_scope_id IS NULL
       OR p_endpoint IS DISTINCT FROM 'POST:/api/v1/reports'
       OR p_key IS NULL OR length(p_key) < 1 OR length(p_key) > 255
       OR p_request_hash IS NULL OR p_request_hash !~ '^[0-9a-f]{64}
        RAISE EXCEPTION 'invalid idempotency reservation arguments' USING ERRCODE = '22023';
    END IF;

    v_org := p_scope_id::uuid;
    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org, 'report.create') THEN
        result_state := 'denied'; response_status := NULL; response_body := NULL;
        owner_token := NULL; fencing_generation := NULL; RETURN NEXT; RETURN;
    END IF;

    INSERT INTO public.idempotency_keys (
        id, key, scope_type, scope_id, endpoint, request_hash, state,
        owner_token, fencing_generation, lease_expires_at, created_at, expires_at
    )
    VALUES (
        gen_random_uuid(), p_key, p_scope_type, p_scope_id, p_endpoint, p_request_hash,
        'in_progress', p_owner_token, 1,
        v_now + make_interval(secs => p_lease_seconds),
        v_now, v_now + interval '24 hours'
    )
    ON CONFLICT (scope_type, scope_id, endpoint, key) DO NOTHING;

    SELECT * INTO v_row
    FROM public.idempotency_keys
    WHERE scope_type = p_scope_type
      AND scope_id = p_scope_id
      AND endpoint = p_endpoint
      AND key = p_key
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'idempotency reservation could not be acquired' USING ERRCODE = '40001';
    END IF;

    IF v_row.expires_at <= v_now THEN
        UPDATE public.idempotency_keys AS ik
        SET request_hash = p_request_hash,
            state = 'in_progress',
            response_status = NULL,
            response_body = NULL,
            owner_token = p_owner_token,
            fencing_generation = ik.fencing_generation + 1,
            lease_expires_at = v_now + make_interval(secs => p_lease_seconds),
            created_at = v_now,
            expires_at = v_now + interval '24 hours'
        WHERE ik.id = v_row.id
        RETURNING ik.* INTO v_row;
    ELSIF v_row.request_hash <> p_request_hash THEN
        result_state := 'conflict'; response_status := NULL; response_body := NULL;
        owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
        RETURN NEXT; RETURN;
    ELSIF v_row.state = 'completed' THEN
        result_state := 'completed'; response_status := v_row.response_status;
        response_body := v_row.response_body; owner_token := v_row.owner_token;
        fencing_generation := v_row.fencing_generation; RETURN NEXT; RETURN;
    ELSIF v_row.lease_expires_at IS NOT NULL
          AND v_row.lease_expires_at > v_now
          AND v_row.owner_token IS DISTINCT FROM p_owner_token THEN
        result_state := 'in_progress'; response_status := NULL; response_body := NULL;
        owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
        RETURN NEXT; RETURN;
    ELSE
        UPDATE public.idempotency_keys AS ik
        SET owner_token = p_owner_token,
            fencing_generation = CASE
                WHEN ik.owner_token = p_owner_token THEN ik.fencing_generation
                ELSE ik.fencing_generation + 1
            END,
            lease_expires_at = v_now + make_interval(secs => p_lease_seconds)
        WHERE ik.id = v_row.id
        RETURNING ik.* INTO v_row;
    END IF;

    result_state := 'reserved'; response_status := NULL; response_body := NULL;
    owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.reserve_audit_sequence(
    p_stream_id text,
    p_idempotency_key text,
    p_owner_token uuid
)
RETURNS TABLE(sequence_number bigint, previous_hash text)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_next bigint;
    v_reserved_txid bigint;
    v_reserved_sequence bigint;
    v_txid bigint := txid_current();
    v_last_sequence bigint;
    v_last_hash text;
    v_previous_hash text;
    v_expected bigint;
    v_org_id uuid;
BEGIN
    IF app_private.current_trusted_actor_id() IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF p_stream_id IS NULL OR p_stream_id !~ '^org:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}
        RAISE EXCEPTION 'invalid audit stream id' USING ERRCODE = '22023';
    END IF;

    INSERT INTO public.audit_stream_allocator(stream_id, next_sequence, updated_at)
    VALUES (p_stream_id, 1, clock_timestamp())
    ON CONFLICT (stream_id) DO NOTHING;

    SELECT next_sequence, reserved_txid, reserved_sequence
    INTO v_next, v_reserved_txid, v_reserved_sequence
    FROM public.audit_stream_allocator
    WHERE stream_id = p_stream_id
    FOR UPDATE;

    IF v_reserved_txid IS NOT NULL THEN
        IF v_reserved_txid = v_txid THEN
            RAISE EXCEPTION 'audit sequence already reserved in this transaction' USING ERRCODE = '55000';
        END IF;
        IF EXISTS (
            SELECT 1 FROM public.audit_outbox ao
            WHERE ao.stream_id = p_stream_id AND ao.sequence_number = v_reserved_sequence
        ) THEN
            RAISE EXCEPTION 'stale audit reservation conflicts with an outbox event' USING ERRCODE = '23514';
        END IF;
        v_next := v_reserved_sequence;
        UPDATE public.audit_stream_allocator
        SET next_sequence = v_next,
            reserved_txid = NULL,
            reserved_sequence = NULL,
            reserved_previous_hash = NULL,
            reserved_at = NULL,
            updated_at = clock_timestamp()
        WHERE stream_id = p_stream_id;
    END IF;

    SELECT ao.sequence_number, ao.event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox ao
    WHERE ao.stream_id = p_stream_id
    ORDER BY ao.sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_previous_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
        v_previous_hash := v_last_hash;
    END IF;

    IF v_next <> v_expected THEN
        RAISE EXCEPTION 'audit allocator is not contiguous with outbox' USING ERRCODE = '23514';
    END IF;

    UPDATE public.audit_stream_allocator
    SET next_sequence = v_next + 1,
        reserved_txid = v_txid,
        reserved_sequence = v_next,
        reserved_previous_hash = v_previous_hash,
        reserved_at = clock_timestamp(),
        updated_at = clock_timestamp()
    WHERE stream_id = p_stream_id;

    PERFORM set_config('app.audit_reservation_txid', v_txid::text, true);
    PERFORM set_config('app.audit_reservation_stream', p_stream_id, true);
    PERFORM set_config('app.audit_reservation_sequence', v_next::text, true);
    PERFORM set_config('app.audit_reservation_previous_hash', v_previous_hash, true);

    sequence_number := v_next;
    previous_hash := v_previous_hash;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.commit_crash_report(
    p_report jsonb,
    p_idempotency jsonb,
    p_audit jsonb,
    p_preimage bytea
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_actor uuid := app_private.current_trusted_actor_id();
    v_report_id uuid := (p_report->>'id')::uuid;
    v_org_id uuid := (p_report->>'organisation_id')::uuid;
    v_occurred_at timestamptz := (p_report->>'occurred_at')::timestamptz;
    v_severity text := p_report->>'severity';
    v_data_class text := p_report->>'data_class';
    v_casualty_status text := p_report->>'casualty_assessment_status';
    v_location_wkt text := p_report->>'location_wkt';
    v_location geometry;
    v_accuracy numeric := NULLIF(p_report->>'location_accuracy_m', '')::numeric;
    v_location_source text := NULLIF(p_report->>'location_source', '');
    v_road_name text := NULLIF(p_report->>'road_name', '');
    v_created_at timestamptz := (p_audit->>'created_at')::timestamptz;
    v_event_id uuid := (p_audit->>'event_id')::uuid;
    v_stream_id text := p_audit->>'stream_id';
    v_sequence bigint := (p_audit->>'sequence_number')::bigint;
    v_previous_hash text := p_audit->>'previous_hash';
    v_event_hash text := p_audit->>'event_hash';
    v_changes jsonb := p_audit->'changes';
    v_idem public.idempotency_keys%ROWTYPE;
    v_allocator public.audit_stream_allocator%ROWTYPE;
    v_last_sequence bigint;
    v_last_hash text;
    v_expected bigint;
    v_snapshot jsonb;
    v_response jsonb;
    v_idem_key text := p_idempotency->>'key';
    v_request_hash text := p_idempotency->>'request_hash';
    v_owner_token uuid := (p_idempotency->>'owner_token')::uuid;
    v_fencing_generation bigint := (p_idempotency->>'fencing_generation')::bigint;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF v_report_id IS NULL OR v_org_id IS NULL THEN
        RAISE EXCEPTION 'report and organisation identifiers are required' USING ERRCODE = '22023';
    END IF;
    IF v_data_class IS NULL OR v_data_class NOT IN ('test', 'simulated') THEN
        RAISE EXCEPTION 'real data intake is disabled in this build' USING ERRCODE = '42501';
    END IF;
    IF v_severity IS NULL OR v_severity NOT IN ('fatal', 'serious', 'slight', 'damage') THEN
        RAISE EXCEPTION 'invalid severity' USING ERRCODE = '22023';
    END IF;
    IF v_casualty_status IS NULL OR v_casualty_status NOT IN ('confirmed_none', 'recorded', 'unknown', 'not_assessed') THEN
        RAISE EXCEPTION 'invalid casualty assessment status' USING ERRCODE = '22023';
    END IF;
    IF v_occurred_at IS NULL OR v_occurred_at > clock_timestamp() + interval '5 minutes' THEN
        RAISE EXCEPTION 'invalid occurred_at timestamp' USING ERRCODE = '22023';
    END IF;
    IF v_created_at IS NULL OR (extract(microseconds FROM v_created_at)::bigint % 1000) <> 0 THEN
        RAISE EXCEPTION 'created_at must have millisecond precision' USING ERRCODE = '22023';
    END IF;
    IF v_accuracy IS NOT NULL AND (v_accuracy < 0 OR v_accuracy > 999999.99) THEN
        RAISE EXCEPTION 'invalid location accuracy' USING ERRCODE = '22023';
    END IF;
    IF v_location_source IS NOT NULL AND length(v_location_source) > 32 THEN
        RAISE EXCEPTION 'location source too long' USING ERRCODE = '22023';
    END IF;
    IF v_road_name IS NOT NULL AND length(v_road_name) > 255 THEN
        RAISE EXCEPTION 'road name too long' USING ERRCODE = '22023';
    END IF;

    IF v_location_wkt IS NOT NULL THEN
        v_location := ST_GeomFromText(v_location_wkt, 4326);
        IF ST_GeometryType(v_location) <> 'ST_Point'
           OR NOT ST_IsValid(v_location)
           OR ST_X(v_location) < -180 OR ST_X(v_location) > 180
           OR ST_Y(v_location) < -90 OR ST_Y(v_location) > 90 THEN
            RAISE EXCEPTION 'invalid WGS84 point' USING ERRCODE = '22023';
        END IF;
    ELSIF v_accuracy IS NOT NULL OR v_location_source IS NOT NULL THEN
        RAISE EXCEPTION 'location metadata requires a location point' USING ERRCODE = '22023';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org_id AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org_id, 'report.create') THEN
        RAISE EXCEPTION 'report.create capability required for active organisation' USING ERRCODE = '42501';
    END IF;

    SELECT * INTO v_idem
    FROM public.idempotency_keys
    WHERE scope_type = 'organisation'
      AND scope_id = v_org_id::text
      AND endpoint = 'POST:/api/v1/reports'
      AND key = v_idem_key
    FOR UPDATE;

    IF NOT FOUND
       OR v_idem.state <> 'in_progress'
       OR v_request_hash IS NULL
       OR v_idem.request_hash IS DISTINCT FROM v_request_hash
       OR v_owner_token IS NULL
       OR v_fencing_generation IS NULL
       OR v_idem.owner_token IS DISTINCT FROM v_owner_token
       OR v_idem.fencing_generation <> v_fencing_generation
       OR v_idem.lease_expires_at IS NULL
       OR v_idem.lease_expires_at <= clock_timestamp()
       OR v_idem.expires_at <= clock_timestamp() THEN
        RAISE EXCEPTION 'idempotency reservation is stale or invalid' USING ERRCODE = '40001';
    END IF;

    IF v_event_id IS NULL
       OR v_stream_id IS DISTINCT FROM ('org:' || v_org_id::text)
       OR p_audit->>'actor_id' IS DISTINCT FROM v_actor::text
       OR p_audit->>'executing_service' IS DISTINCT FROM 'saferoad-api'
       OR p_audit->>'action' IS DISTINCT FROM 'report.created'
       OR p_audit->>'object_type' IS DISTINCT FROM 'crash_report'
       OR p_audit->>'object_id' IS DISTINCT FROM v_report_id::text
       OR p_audit->>'schema_version' IS DISTINCT FROM '1'
       OR v_sequence IS NULL OR v_sequence < 1
       OR v_previous_hash IS NULL OR v_previous_hash !~ '^[0-9a-f]{64}
        RAISE EXCEPTION 'audit event envelope or hash invalid' USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_allocator
    FROM public.audit_stream_allocator
    WHERE stream_id = v_stream_id
    FOR UPDATE;

    IF NOT FOUND
       OR v_allocator.reserved_txid IS DISTINCT FROM txid_current()
       OR v_allocator.reserved_sequence IS DISTINCT FROM v_sequence
       OR v_allocator.reserved_previous_hash IS DISTINCT FROM v_previous_hash
       OR v_allocator.next_sequence <> v_sequence + 1
       OR current_setting('app.audit_reservation_txid', true) IS DISTINCT FROM txid_current()::text
       OR current_setting('app.audit_reservation_stream', true) IS DISTINCT FROM v_stream_id
       OR current_setting('app.audit_reservation_sequence', true) IS DISTINCT FROM v_sequence::text
       OR current_setting('app.audit_reservation_previous_hash', true) IS DISTINCT FROM v_previous_hash THEN
        RAISE EXCEPTION 'audit sequence reservation is invalid or outside its transaction' USING ERRCODE = '23514';
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = v_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_last_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
    END IF;
    IF v_sequence <> v_expected OR v_previous_hash <> v_last_hash THEN
        RAISE EXCEPTION 'audit chain predecessor or sequence mismatch' USING ERRCODE = '23514';
    END IF;

    v_snapshot := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'occurred_at', v_occurred_at,
        'reported_at', v_created_at,
        'severity', v_severity,
        'data_class', v_data_class,
        'location', CASE
            WHEN v_location IS NULL THEN NULL
            ELSE jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(ST_X(v_location), ST_Y(v_location)))
        END,
        'location_accuracy_m', v_accuracy,
        'location_source', v_location_source,
        'road_name', v_road_name,
        'casualty_assessment_status', v_casualty_status,
        'verification_status', 'unverified',
        'source_channel', 'web',
        'reporter_id', v_actor,
        'version', 1
    );

    INSERT INTO public.crash_reports (
        id, external_ref, occurred_at, reported_at, severity, data_class,
        location, location_accuracy_m, location_source, road_name,
        casualty_assessment_status, verification_status, verified_by_id,
        verified_at, verification_notes, source_channel, reporter_id,
        organisation_id, import_batch_id, version, created_at, updated_at, deleted_at
    )
    VALUES (
        v_report_id, NULL, v_occurred_at, v_created_at, v_severity, v_data_class,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_road_name,
        v_casualty_status, 'unverified', NULL, NULL, NULL, 'web',
        v_actor, v_org_id, NULL, 1, v_created_at, v_created_at, NULL
    );

    INSERT INTO public.crash_report_versions (
        id, crash_report_id, version, recorded_at, snapshot
    )
    VALUES (gen_random_uuid(), v_report_id, 1, v_created_at, v_snapshot);

    INSERT INTO public.crash_location_originals (
        crash_report_id, location, accuracy_m, source, captured_at, raw_payload
    )
    VALUES (
        v_report_id,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_created_at, p_report->'original_payload'
    );

    INSERT INTO public.audit_log (
        id, event_id, stream_id, sequence_number, actor_id, executing_service,
        action, object_type, object_id, changes, ip_address, user_agent, created_at
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_actor,
        'saferoad-api', 'report.created', 'crash_report', v_report_id,
        v_changes, NULL, NULL, v_created_at
    );

    INSERT INTO public.audit_outbox (
        id, event_id, stream_id, sequence_number, previous_hash, event_hash,
        payload, delivery_status, created_at, delivered_at, attempts
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_previous_hash,
        v_event_hash, p_audit, 'pending', v_created_at, NULL, 0
    );

    v_response := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'data_class', v_data_class,
        'verification_status', 'unverified',
        'created_at', v_created_at
    );

    UPDATE public.audit_stream_allocator
    SET reserved_txid = NULL,
        reserved_sequence = NULL,
        reserved_previous_hash = NULL,
        reserved_at = NULL,
        updated_at = clock_timestamp()
    WHERE stream_id = v_stream_id
      AND reserved_txid = txid_current()
      AND reserved_sequence = v_sequence;

    UPDATE public.idempotency_keys
    SET state = 'completed',
        response_status = 201,
        response_body = v_response,
        lease_expires_at = NULL
    WHERE id = v_idem.id;

    RETURN v_response;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.enforce_audit_log_outbox_pair()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_event_id uuid;
    v_log public.audit_log%ROWTYPE;
    v_outbox public.audit_outbox%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_event_id := OLD.event_id;
    ELSE
        v_event_id := NEW.event_id;
    END IF;

    SELECT * INTO v_log FROM public.audit_log WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing audit_log event %', v_event_id USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_outbox FROM public.audit_outbox WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing outbox event %', v_event_id USING ERRCODE = '23514';
    END IF;

    IF v_log.stream_id IS DISTINCT FROM v_outbox.stream_id
       OR v_log.sequence_number IS DISTINCT FROM v_outbox.sequence_number
       OR v_log.actor_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'actor_id', '')::uuid
       OR v_log.executing_service IS DISTINCT FROM v_outbox.payload->>'executing_service'
       OR v_log.action IS DISTINCT FROM v_outbox.payload->>'action'
       OR v_log.object_type IS DISTINCT FROM v_outbox.payload->>'object_type'
       OR v_log.object_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'object_id', '')::uuid
       OR v_log.changes IS DISTINCT FROM v_outbox.payload->'changes'
       OR v_log.created_at IS DISTINCT FROM v_outbox.created_at
       OR v_outbox.event_hash IS DISTINCT FROM v_outbox.payload->>'event_hash'
       OR v_outbox.previous_hash IS DISTINCT FROM v_outbox.payload->>'previous_hash'
       OR v_outbox.payload->>'event_id' IS DISTINCT FROM v_event_id::text
       OR (v_outbox.payload->>'created_at')::timestamptz IS DISTINCT FROM v_outbox.created_at
       OR v_outbox.payload->>'stream_id' IS DISTINCT FROM v_outbox.stream_id
       OR NULLIF(v_outbox.payload->>'sequence_number', '')::bigint IS DISTINCT FROM v_outbox.sequence_number THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence mismatch for event %', v_event_id USING ERRCODE = '23514';
    END IF;

    RETURN NULL;
END
$fn$;

ALTER FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.reserve_audit_sequence(text, text, uuid) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.enforce_audit_log_outbox_pair() OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;

REVOKE ALL ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.reserve_audit_sequence(text, text, uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.enforce_audit_log_outbox_pair() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.reserve_audit_sequence(text, text, uuid) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) TO saferoad_app;

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_log
AFTER INSERT OR UPDATE OR DELETE ON public.audit_log
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_outbox
AFTER INSERT OR UPDATE OR DELETE ON public.audit_outbox
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_log ON public.audit_log;
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_outbox ON public.audit_outbox;
DROP FUNCTION IF EXISTS app_private.enforce_audit_log_outbox_pair();
DROP FUNCTION IF EXISTS app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea);
DROP FUNCTION IF EXISTS app_private.reserve_audit_sequence(text, text, uuid);
DROP FUNCTION IF EXISTS app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer);
DROP POLICY IF EXISTS organisations_writer_select ON public.organisations;
DROP POLICY IF EXISTS crash_reports_writer_select ON public.crash_reports;
DROP POLICY IF EXISTS crash_reports_writer_insert ON public.crash_reports;
DROP POLICY IF EXISTS crash_report_versions_writer_insert ON public.crash_report_versions;
DROP POLICY IF EXISTS crash_location_originals_writer_insert ON public.crash_location_originals;
DROP POLICY IF EXISTS audit_log_writer_select ON public.audit_log;
DROP POLICY IF EXISTS audit_log_writer_insert ON public.audit_log;
DROP POLICY IF EXISTS audit_outbox_writer_select ON public.audit_outbox;
DROP POLICY IF EXISTS audit_outbox_writer_insert ON public.audit_outbox;
DROP POLICY IF EXISTS audit_stream_allocator_writer_all ON public.audit_stream_allocator;
DROP POLICY IF EXISTS idempotency_keys_writer_all ON public.idempotency_keys;
REVOKE SELECT ON public.organisations, public.crash_reports, public.audit_log,
    public.audit_outbox, public.idempotency_keys, public.audit_stream_allocator
    FROM saferoad_writer_owner;
REVOKE INSERT ON public.crash_reports, public.crash_report_versions,
    public.crash_location_originals, public.audit_log, public.audit_outbox,
    public.idempotency_keys FROM saferoad_writer_owner;
REVOKE UPDATE ON public.audit_stream_allocator, public.idempotency_keys FROM saferoad_writer_owner;
"""

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0005_auth_lookup"),
    ]

    operations = [
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_txid",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_sequence",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_previous_hash",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="auditstreamallocator",
            constraint=models.CheckConstraint(
                condition=(
                    Q(reserved_txid__isnull=True, reserved_sequence__isnull=True, reserved_previous_hash__isnull=True, reserved_at__isnull=True)
                    | Q(reserved_txid__isnull=False, reserved_sequence__isnull=False, reserved_previous_hash__isnull=False, reserved_at__isnull=False)
                ),
                name="ck_audit_allocator_reservation_consistent",
            ),
        ),
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]

       OR p_owner_token IS NULL
       OR p_lease_seconds IS NULL OR p_lease_seconds < 30 OR p_lease_seconds > 600 THEN
        RAISE EXCEPTION 'invalid idempotency reservation arguments' USING ERRCODE = '22023';
    END IF;

    v_org := p_scope_id::uuid;
    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org, 'report.create') THEN
        result_state := 'denied'; response_status := NULL; response_body := NULL;
        owner_token := NULL; fencing_generation := NULL; RETURN NEXT; RETURN;
    END IF;

    INSERT INTO public.idempotency_keys (
        id, key, scope_type, scope_id, endpoint, request_hash, state,
        owner_token, fencing_generation, lease_expires_at, created_at, expires_at
    )
    VALUES (
        gen_random_uuid(), p_key, p_scope_type, p_scope_id, p_endpoint, p_request_hash,
        'in_progress', p_owner_token, 1,
        v_now + make_interval(secs => p_lease_seconds),
        v_now, v_now + interval '24 hours'
    )
    ON CONFLICT (scope_type, scope_id, endpoint, key) DO NOTHING;

    SELECT * INTO v_row
    FROM public.idempotency_keys
    WHERE scope_type = p_scope_type
      AND scope_id = p_scope_id
      AND endpoint = p_endpoint
      AND key = p_key
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'idempotency reservation could not be acquired' USING ERRCODE = '40001';
    END IF;

    IF v_row.expires_at <= v_now THEN
        UPDATE public.idempotency_keys
        SET request_hash = p_request_hash,
            state = 'in_progress',
            response_status = NULL,
            response_body = NULL,
            owner_token = p_owner_token,
            fencing_generation = fencing_generation + 1,
            lease_expires_at = v_now + make_interval(secs => p_lease_seconds),
            created_at = v_now,
            expires_at = v_now + interval '24 hours'
        WHERE id = v_row.id
        RETURNING * INTO v_row;
    ELSIF v_row.request_hash <> p_request_hash THEN
        result_state := 'conflict'; response_status := NULL; response_body := NULL;
        owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
        RETURN NEXT; RETURN;
    ELSIF v_row.state = 'completed' THEN
        result_state := 'completed'; response_status := v_row.response_status;
        response_body := v_row.response_body; owner_token := v_row.owner_token;
        fencing_generation := v_row.fencing_generation; RETURN NEXT; RETURN;
    ELSIF v_row.lease_expires_at IS NOT NULL
          AND v_row.lease_expires_at > v_now
          AND v_row.owner_token IS DISTINCT FROM p_owner_token THEN
        result_state := 'in_progress'; response_status := NULL; response_body := NULL;
        owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
        RETURN NEXT; RETURN;
    ELSE
        UPDATE public.idempotency_keys
        SET owner_token = p_owner_token,
            fencing_generation = CASE
                WHEN owner_token = p_owner_token THEN fencing_generation
                ELSE fencing_generation + 1
            END,
            lease_expires_at = v_now + make_interval(secs => p_lease_seconds)
        WHERE id = v_row.id
        RETURNING * INTO v_row;
    END IF;

    result_state := 'reserved'; response_status := NULL; response_body := NULL;
    owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.reserve_audit_sequence(p_stream_id text)
RETURNS TABLE(sequence_number bigint, previous_hash text)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_next bigint;
    v_reserved_txid bigint;
    v_reserved_sequence bigint;
    v_txid bigint := txid_current();
    v_last_sequence bigint;
    v_last_hash text;
    v_previous_hash text;
    v_expected bigint;
BEGIN
    IF app_private.current_trusted_actor_id() IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF p_stream_id !~ '^org:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' THEN
        RAISE EXCEPTION 'invalid audit stream id' USING ERRCODE = '22023';
    END IF;

    INSERT INTO public.audit_stream_allocator(stream_id, next_sequence, updated_at)
    VALUES (p_stream_id, 1, clock_timestamp())
    ON CONFLICT (stream_id) DO NOTHING;

    SELECT next_sequence, reserved_txid, reserved_sequence
    INTO v_next, v_reserved_txid, v_reserved_sequence
    FROM public.audit_stream_allocator
    WHERE stream_id = p_stream_id
    FOR UPDATE;

    IF v_reserved_txid IS NOT NULL THEN
        IF v_reserved_txid = v_txid THEN
            RAISE EXCEPTION 'audit sequence already reserved in this transaction' USING ERRCODE = '55000';
        END IF;
        IF EXISTS (
            SELECT 1 FROM public.audit_outbox
            WHERE stream_id = p_stream_id AND sequence_number = v_reserved_sequence
        ) THEN
            RAISE EXCEPTION 'stale audit reservation conflicts with an outbox event' USING ERRCODE = '23514';
        END IF;
        v_next := v_reserved_sequence;
        UPDATE public.audit_stream_allocator
        SET next_sequence = v_next,
            reserved_txid = NULL,
            reserved_sequence = NULL,
            reserved_previous_hash = NULL,
            reserved_at = NULL,
            updated_at = clock_timestamp()
        WHERE stream_id = p_stream_id;
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = p_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_previous_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
        v_previous_hash := v_last_hash;
    END IF;

    IF v_next <> v_expected THEN
        RAISE EXCEPTION 'audit allocator is not contiguous with outbox' USING ERRCODE = '23514';
    END IF;

    UPDATE public.audit_stream_allocator
    SET next_sequence = v_next + 1,
        reserved_txid = v_txid,
        reserved_sequence = v_next,
        reserved_previous_hash = v_previous_hash,
        reserved_at = clock_timestamp(),
        updated_at = clock_timestamp()
    WHERE stream_id = p_stream_id;

    PERFORM set_config('app.audit_reservation_txid', v_txid::text, true);
    PERFORM set_config('app.audit_reservation_stream', p_stream_id, true);
    PERFORM set_config('app.audit_reservation_sequence', v_next::text, true);
    PERFORM set_config('app.audit_reservation_previous_hash', v_previous_hash, true);

    sequence_number := v_next;
    previous_hash := v_previous_hash;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.commit_crash_report(
    p_report jsonb,
    p_idempotency jsonb,
    p_audit jsonb,
    p_preimage bytea
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_actor uuid := app_private.current_trusted_actor_id();
    v_report_id uuid := (p_report->>'id')::uuid;
    v_org_id uuid := (p_report->>'organisation_id')::uuid;
    v_occurred_at timestamptz := (p_report->>'occurred_at')::timestamptz;
    v_severity text := p_report->>'severity';
    v_data_class text := p_report->>'data_class';
    v_casualty_status text := p_report->>'casualty_assessment_status';
    v_location_wkt text := p_report->>'location_wkt';
    v_location geometry;
    v_accuracy numeric := NULLIF(p_report->>'location_accuracy_m', '')::numeric;
    v_location_source text := NULLIF(p_report->>'location_source', '');
    v_road_name text := NULLIF(p_report->>'road_name', '');
    v_created_at timestamptz := (p_audit->>'created_at')::timestamptz;
    v_event_id uuid := (p_audit->>'event_id')::uuid;
    v_stream_id text := p_audit->>'stream_id';
    v_sequence bigint := (p_audit->>'sequence_number')::bigint;
    v_previous_hash text := p_audit->>'previous_hash';
    v_event_hash text := p_audit->>'event_hash';
    v_changes jsonb := p_audit->'changes';
    v_idem public.idempotency_keys%ROWTYPE;
    v_allocator public.audit_stream_allocator%ROWTYPE;
    v_last_sequence bigint;
    v_last_hash text;
    v_expected bigint;
    v_snapshot jsonb;
    v_response jsonb;
    v_idem_key text := p_idempotency->>'key';
    v_request_hash text := p_idempotency->>'request_hash';
    v_owner_token uuid := (p_idempotency->>'owner_token')::uuid;
    v_fencing_generation bigint := (p_idempotency->>'fencing_generation')::bigint;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF v_data_class NOT IN ('test', 'simulated') THEN
        RAISE EXCEPTION 'real data intake is disabled in this build' USING ERRCODE = '42501';
    END IF;
    IF v_severity NOT IN ('fatal', 'serious', 'slight', 'damage') THEN
        RAISE EXCEPTION 'invalid severity' USING ERRCODE = '22023';
    END IF;
    IF v_casualty_status NOT IN ('confirmed_none', 'recorded', 'unknown', 'not_assessed') THEN
        RAISE EXCEPTION 'invalid casualty assessment status' USING ERRCODE = '22023';
    END IF;
    IF v_occurred_at IS NULL OR v_occurred_at > clock_timestamp() + interval '5 minutes' THEN
        RAISE EXCEPTION 'invalid occurred_at timestamp' USING ERRCODE = '22023';
    END IF;
    IF v_created_at IS NULL OR (extract(microseconds FROM v_created_at)::bigint % 1000) <> 0 THEN
        RAISE EXCEPTION 'created_at must have millisecond precision' USING ERRCODE = '22023';
    END IF;
    IF v_accuracy IS NOT NULL AND (v_accuracy < 0 OR v_accuracy > 999999.99) THEN
        RAISE EXCEPTION 'invalid location accuracy' USING ERRCODE = '22023';
    END IF;
    IF v_location_source IS NOT NULL AND length(v_location_source) > 32 THEN
        RAISE EXCEPTION 'location source too long' USING ERRCODE = '22023';
    END IF;
    IF v_road_name IS NOT NULL AND length(v_road_name) > 255 THEN
        RAISE EXCEPTION 'road name too long' USING ERRCODE = '22023';
    END IF;

    IF v_location_wkt IS NOT NULL THEN
        v_location := ST_GeomFromText(v_location_wkt, 4326);
        IF ST_GeometryType(v_location) <> 'ST_Point'
           OR NOT ST_IsValid(v_location)
           OR ST_X(v_location) < -180 OR ST_X(v_location) > 180
           OR ST_Y(v_location) < -90 OR ST_Y(v_location) > 90 THEN
            RAISE EXCEPTION 'invalid WGS84 point' USING ERRCODE = '22023';
        END IF;
    ELSIF v_accuracy IS NOT NULL OR v_location_source IS NOT NULL THEN
        RAISE EXCEPTION 'location metadata requires a location point' USING ERRCODE = '22023';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org_id AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org_id, 'report.create') THEN
        RAISE EXCEPTION 'report.create capability required for active organisation' USING ERRCODE = '42501';
    END IF;

    SELECT * INTO v_idem
    FROM public.idempotency_keys
    WHERE scope_type = 'organisation'
      AND scope_id = v_org_id::text
      AND endpoint = 'POST:/api/v1/reports'
      AND key = v_idem_key
    FOR UPDATE;

    IF NOT FOUND
       OR v_idem.state <> 'in_progress'
       OR v_idem.request_hash <> v_request_hash
       OR v_idem.owner_token IS DISTINCT FROM v_owner_token
       OR v_idem.fencing_generation <> v_fencing_generation
       OR v_idem.lease_expires_at IS NULL
       OR v_idem.lease_expires_at <= clock_timestamp()
       OR v_idem.expires_at <= clock_timestamp() THEN
        RAISE EXCEPTION 'idempotency reservation is stale or invalid' USING ERRCODE = '40001';
    END IF;

    IF v_stream_id <> 'org:' || v_org_id::text
       OR p_audit->>'actor_id' <> v_actor::text
       OR p_audit->>'executing_service' <> 'saferoad-api'
       OR p_audit->>'action' <> 'report.created'
       OR p_audit->>'object_type' <> 'crash_report'
       OR p_audit->>'object_id' <> v_report_id::text
       OR p_audit->>'schema_version' <> '1'
       OR v_sequence < 1
       OR v_previous_hash !~ '^[0-9a-f]{64}$'
       OR v_event_hash !~ '^[0-9a-f]{64}$'
       OR v_changes IS NULL
       OR p_preimage IS NULL
       OR encode(digest(p_preimage, 'sha256'), 'hex') <> v_event_hash THEN
        RAISE EXCEPTION 'audit event envelope or hash invalid' USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_allocator
    FROM public.audit_stream_allocator
    WHERE stream_id = v_stream_id
    FOR UPDATE;

    IF NOT FOUND
       OR v_allocator.reserved_txid IS DISTINCT FROM txid_current()
       OR v_allocator.reserved_sequence IS DISTINCT FROM v_sequence
       OR v_allocator.reserved_previous_hash IS DISTINCT FROM v_previous_hash
       OR v_allocator.next_sequence <> v_sequence + 1
       OR current_setting('app.audit_reservation_txid', true) IS DISTINCT FROM txid_current()::text
       OR current_setting('app.audit_reservation_stream', true) IS DISTINCT FROM v_stream_id
       OR current_setting('app.audit_reservation_sequence', true) IS DISTINCT FROM v_sequence::text
       OR current_setting('app.audit_reservation_previous_hash', true) IS DISTINCT FROM v_previous_hash THEN
        RAISE EXCEPTION 'audit sequence reservation is invalid or outside its transaction' USING ERRCODE = '23514';
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = v_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_last_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
    END IF;
    IF v_sequence <> v_expected OR v_previous_hash <> v_last_hash THEN
        RAISE EXCEPTION 'audit chain predecessor or sequence mismatch' USING ERRCODE = '23514';
    END IF;

    v_snapshot := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'occurred_at', v_occurred_at,
        'reported_at', v_created_at,
        'severity', v_severity,
        'data_class', v_data_class,
        'location', CASE
            WHEN v_location IS NULL THEN NULL
            ELSE jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(ST_X(v_location), ST_Y(v_location)))
        END,
        'location_accuracy_m', v_accuracy,
        'location_source', v_location_source,
        'road_name', v_road_name,
        'casualty_assessment_status', v_casualty_status,
        'verification_status', 'unverified',
        'source_channel', 'web',
        'reporter_id', v_actor,
        'version', 1
    );

    INSERT INTO public.crash_reports (
        id, external_ref, occurred_at, reported_at, severity, data_class,
        location, location_accuracy_m, location_source, road_name,
        casualty_assessment_status, verification_status, verified_by_id,
        verified_at, verification_notes, source_channel, reporter_id,
        organisation_id, import_batch_id, version, created_at, updated_at, deleted_at
    )
    VALUES (
        v_report_id, NULL, v_occurred_at, v_created_at, v_severity, v_data_class,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_road_name,
        v_casualty_status, 'unverified', NULL, NULL, NULL, 'web',
        v_actor, v_org_id, NULL, 1, v_created_at, v_created_at, NULL
    );

    INSERT INTO public.crash_report_versions (
        id, crash_report_id, version, recorded_at, snapshot
    )
    VALUES (gen_random_uuid(), v_report_id, 1, v_created_at, v_snapshot);

    INSERT INTO public.crash_location_originals (
        crash_report_id, location, accuracy_m, source, captured_at, raw_payload
    )
    VALUES (
        v_report_id,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_created_at, p_report->'original_payload'
    );

    INSERT INTO public.audit_log (
        id, event_id, stream_id, sequence_number, actor_id, executing_service,
        action, object_type, object_id, changes, ip_address, user_agent, created_at
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_actor,
        'saferoad-api', 'report.created', 'crash_report', v_report_id,
        v_changes, NULL, NULL, v_created_at
    );

    INSERT INTO public.audit_outbox (
        id, event_id, stream_id, sequence_number, previous_hash, event_hash,
        payload, delivery_status, created_at, delivered_at, attempts
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_previous_hash,
        v_event_hash, p_audit, 'pending', v_created_at, NULL, 0
    );

    v_response := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'data_class', v_data_class,
        'verification_status', 'unverified',
        'created_at', v_created_at
    );

    UPDATE public.audit_stream_allocator
    SET reserved_txid = NULL,
        reserved_sequence = NULL,
        reserved_previous_hash = NULL,
        reserved_at = NULL,
        updated_at = clock_timestamp()
    WHERE stream_id = v_stream_id
      AND reserved_txid = txid_current()
      AND reserved_sequence = v_sequence;

    UPDATE public.idempotency_keys
    SET state = 'completed',
        response_status = 201,
        response_body = v_response,
        lease_expires_at = NULL
    WHERE id = v_idem.id;

    RETURN v_response;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.enforce_audit_log_outbox_pair()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_event_id uuid;
    v_log public.audit_log%ROWTYPE;
    v_outbox public.audit_outbox%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_event_id := OLD.event_id;
    ELSE
        v_event_id := NEW.event_id;
    END IF;

    SELECT * INTO v_log FROM public.audit_log WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing audit_log event %', v_event_id USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_outbox FROM public.audit_outbox WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing outbox event %', v_event_id USING ERRCODE = '23514';
    END IF;

    IF v_log.stream_id IS DISTINCT FROM v_outbox.stream_id
       OR v_log.sequence_number IS DISTINCT FROM v_outbox.sequence_number
       OR v_log.actor_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'actor_id', '')::uuid
       OR v_log.executing_service IS DISTINCT FROM v_outbox.payload->>'executing_service'
       OR v_log.action IS DISTINCT FROM v_outbox.payload->>'action'
       OR v_log.object_type IS DISTINCT FROM v_outbox.payload->>'object_type'
       OR v_log.object_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'object_id', '')::uuid
       OR v_log.changes IS DISTINCT FROM v_outbox.payload->'changes'
       OR v_log.created_at IS DISTINCT FROM v_outbox.created_at
       OR v_outbox.event_hash IS DISTINCT FROM v_outbox.payload->>'event_hash'
       OR v_outbox.previous_hash IS DISTINCT FROM v_outbox.payload->>'previous_hash'
       OR v_outbox.payload->>'event_id' IS DISTINCT FROM v_event_id::text
       OR v_outbox.payload->>'stream_id' IS DISTINCT FROM v_outbox.stream_id
       OR NULLIF(v_outbox.payload->>'sequence_number', '')::bigint IS DISTINCT FROM v_outbox.sequence_number THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence mismatch for event %', v_event_id USING ERRCODE = '23514';
    END IF;

    RETURN NULL;
END
$fn$;

ALTER FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.reserve_audit_sequence(text) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.enforce_audit_log_outbox_pair() OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;

REVOKE ALL ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.reserve_audit_sequence(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.enforce_audit_log_outbox_pair() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.reserve_audit_sequence(text) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) TO saferoad_app;

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_log
AFTER INSERT OR UPDATE OR DELETE ON public.audit_log
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_outbox
AFTER INSERT OR UPDATE OR DELETE ON public.audit_outbox
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_log ON public.audit_log;
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_outbox ON public.audit_outbox;
DROP FUNCTION IF EXISTS app_private.enforce_audit_log_outbox_pair();
DROP FUNCTION IF EXISTS app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea);
DROP FUNCTION IF EXISTS app_private.reserve_audit_sequence(text);
DROP FUNCTION IF EXISTS app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer);
DROP POLICY IF EXISTS organisations_writer_select ON public.organisations;
DROP POLICY IF EXISTS crash_reports_writer_select ON public.crash_reports;
DROP POLICY IF EXISTS crash_reports_writer_insert ON public.crash_reports;
DROP POLICY IF EXISTS crash_report_versions_writer_insert ON public.crash_report_versions;
DROP POLICY IF EXISTS crash_location_originals_writer_insert ON public.crash_location_originals;
DROP POLICY IF EXISTS audit_log_writer_select ON public.audit_log;
DROP POLICY IF EXISTS audit_log_writer_insert ON public.audit_log;
DROP POLICY IF EXISTS audit_outbox_writer_select ON public.audit_outbox;
DROP POLICY IF EXISTS audit_outbox_writer_insert ON public.audit_outbox;
DROP POLICY IF EXISTS audit_stream_allocator_writer_all ON public.audit_stream_allocator;
DROP POLICY IF EXISTS idempotency_keys_writer_all ON public.idempotency_keys;
REVOKE SELECT ON public.organisations, public.crash_reports, public.audit_log,
    public.audit_outbox, public.idempotency_keys, public.audit_stream_allocator
    FROM saferoad_writer_owner;
REVOKE INSERT ON public.crash_reports, public.crash_report_versions,
    public.crash_location_originals, public.audit_log, public.audit_outbox,
    public.idempotency_keys FROM saferoad_writer_owner;
REVOKE UPDATE ON public.audit_stream_allocator, public.idempotency_keys FROM saferoad_writer_owner;
"""

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0005_auth_lookup"),
    ]

    operations = [
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_txid",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_sequence",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_previous_hash",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="auditstreamallocator",
            constraint=models.CheckConstraint(
                condition=(
                    Q(reserved_txid__isnull=True, reserved_sequence__isnull=True, reserved_previous_hash__isnull=True, reserved_at__isnull=True)
                    | Q(reserved_txid__isnull=False, reserved_sequence__isnull=False, reserved_previous_hash__isnull=False, reserved_at__isnull=False)
                ),
                name="ck_audit_allocator_reservation_consistent",
            ),
        ),
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]
 THEN
        RAISE EXCEPTION 'invalid audit stream id' USING ERRCODE = '22023';
    END IF;

    INSERT INTO public.audit_stream_allocator(stream_id, next_sequence, updated_at)
    VALUES (p_stream_id, 1, clock_timestamp())
    ON CONFLICT (stream_id) DO NOTHING;

    SELECT next_sequence, reserved_txid, reserved_sequence
    INTO v_next, v_reserved_txid, v_reserved_sequence
    FROM public.audit_stream_allocator
    WHERE stream_id = p_stream_id
    FOR UPDATE;

    IF v_reserved_txid IS NOT NULL THEN
        IF v_reserved_txid = v_txid THEN
            RAISE EXCEPTION 'audit sequence already reserved in this transaction' USING ERRCODE = '55000';
        END IF;
        IF EXISTS (
            SELECT 1 FROM public.audit_outbox
            WHERE stream_id = p_stream_id AND sequence_number = v_reserved_sequence
        ) THEN
            RAISE EXCEPTION 'stale audit reservation conflicts with an outbox event' USING ERRCODE = '23514';
        END IF;
        v_next := v_reserved_sequence;
        UPDATE public.audit_stream_allocator
        SET next_sequence = v_next,
            reserved_txid = NULL,
            reserved_sequence = NULL,
            reserved_previous_hash = NULL,
            reserved_at = NULL,
            updated_at = clock_timestamp()
        WHERE stream_id = p_stream_id;
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = p_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_previous_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
        v_previous_hash := v_last_hash;
    END IF;

    IF v_next <> v_expected THEN
        RAISE EXCEPTION 'audit allocator is not contiguous with outbox' USING ERRCODE = '23514';
    END IF;

    UPDATE public.audit_stream_allocator
    SET next_sequence = v_next + 1,
        reserved_txid = v_txid,
        reserved_sequence = v_next,
        reserved_previous_hash = v_previous_hash,
        reserved_at = clock_timestamp(),
        updated_at = clock_timestamp()
    WHERE stream_id = p_stream_id;

    PERFORM set_config('app.audit_reservation_txid', v_txid::text, true);
    PERFORM set_config('app.audit_reservation_stream', p_stream_id, true);
    PERFORM set_config('app.audit_reservation_sequence', v_next::text, true);
    PERFORM set_config('app.audit_reservation_previous_hash', v_previous_hash, true);

    sequence_number := v_next;
    previous_hash := v_previous_hash;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.commit_crash_report(
    p_report jsonb,
    p_idempotency jsonb,
    p_audit jsonb,
    p_preimage bytea
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_actor uuid := app_private.current_trusted_actor_id();
    v_report_id uuid := (p_report->>'id')::uuid;
    v_org_id uuid := (p_report->>'organisation_id')::uuid;
    v_occurred_at timestamptz := (p_report->>'occurred_at')::timestamptz;
    v_severity text := p_report->>'severity';
    v_data_class text := p_report->>'data_class';
    v_casualty_status text := p_report->>'casualty_assessment_status';
    v_location_wkt text := p_report->>'location_wkt';
    v_location geometry;
    v_accuracy numeric := NULLIF(p_report->>'location_accuracy_m', '')::numeric;
    v_location_source text := NULLIF(p_report->>'location_source', '');
    v_road_name text := NULLIF(p_report->>'road_name', '');
    v_created_at timestamptz := (p_audit->>'created_at')::timestamptz;
    v_event_id uuid := (p_audit->>'event_id')::uuid;
    v_stream_id text := p_audit->>'stream_id';
    v_sequence bigint := (p_audit->>'sequence_number')::bigint;
    v_previous_hash text := p_audit->>'previous_hash';
    v_event_hash text := p_audit->>'event_hash';
    v_changes jsonb := p_audit->'changes';
    v_idem public.idempotency_keys%ROWTYPE;
    v_allocator public.audit_stream_allocator%ROWTYPE;
    v_last_sequence bigint;
    v_last_hash text;
    v_expected bigint;
    v_snapshot jsonb;
    v_response jsonb;
    v_idem_key text := p_idempotency->>'key';
    v_request_hash text := p_idempotency->>'request_hash';
    v_owner_token uuid := (p_idempotency->>'owner_token')::uuid;
    v_fencing_generation bigint := (p_idempotency->>'fencing_generation')::bigint;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF v_data_class NOT IN ('test', 'simulated') THEN
        RAISE EXCEPTION 'real data intake is disabled in this build' USING ERRCODE = '42501';
    END IF;
    IF v_severity NOT IN ('fatal', 'serious', 'slight', 'damage') THEN
        RAISE EXCEPTION 'invalid severity' USING ERRCODE = '22023';
    END IF;
    IF v_casualty_status NOT IN ('confirmed_none', 'recorded', 'unknown', 'not_assessed') THEN
        RAISE EXCEPTION 'invalid casualty assessment status' USING ERRCODE = '22023';
    END IF;
    IF v_occurred_at IS NULL OR v_occurred_at > clock_timestamp() + interval '5 minutes' THEN
        RAISE EXCEPTION 'invalid occurred_at timestamp' USING ERRCODE = '22023';
    END IF;
    IF v_created_at IS NULL OR (extract(microseconds FROM v_created_at)::bigint % 1000) <> 0 THEN
        RAISE EXCEPTION 'created_at must have millisecond precision' USING ERRCODE = '22023';
    END IF;
    IF v_accuracy IS NOT NULL AND (v_accuracy < 0 OR v_accuracy > 999999.99) THEN
        RAISE EXCEPTION 'invalid location accuracy' USING ERRCODE = '22023';
    END IF;
    IF v_location_source IS NOT NULL AND length(v_location_source) > 32 THEN
        RAISE EXCEPTION 'location source too long' USING ERRCODE = '22023';
    END IF;
    IF v_road_name IS NOT NULL AND length(v_road_name) > 255 THEN
        RAISE EXCEPTION 'road name too long' USING ERRCODE = '22023';
    END IF;

    IF v_location_wkt IS NOT NULL THEN
        v_location := ST_GeomFromText(v_location_wkt, 4326);
        IF ST_GeometryType(v_location) <> 'ST_Point'
           OR NOT ST_IsValid(v_location)
           OR ST_X(v_location) < -180 OR ST_X(v_location) > 180
           OR ST_Y(v_location) < -90 OR ST_Y(v_location) > 90 THEN
            RAISE EXCEPTION 'invalid WGS84 point' USING ERRCODE = '22023';
        END IF;
    ELSIF v_accuracy IS NOT NULL OR v_location_source IS NOT NULL THEN
        RAISE EXCEPTION 'location metadata requires a location point' USING ERRCODE = '22023';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org_id AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org_id, 'report.create') THEN
        RAISE EXCEPTION 'report.create capability required for active organisation' USING ERRCODE = '42501';
    END IF;

    SELECT * INTO v_idem
    FROM public.idempotency_keys
    WHERE scope_type = 'organisation'
      AND scope_id = v_org_id::text
      AND endpoint = 'POST:/api/v1/reports'
      AND key = v_idem_key
    FOR UPDATE;

    IF NOT FOUND
       OR v_idem.state <> 'in_progress'
       OR v_idem.request_hash <> v_request_hash
       OR v_idem.owner_token IS DISTINCT FROM v_owner_token
       OR v_idem.fencing_generation <> v_fencing_generation
       OR v_idem.lease_expires_at IS NULL
       OR v_idem.lease_expires_at <= clock_timestamp()
       OR v_idem.expires_at <= clock_timestamp() THEN
        RAISE EXCEPTION 'idempotency reservation is stale or invalid' USING ERRCODE = '40001';
    END IF;

    IF v_stream_id <> 'org:' || v_org_id::text
       OR p_audit->>'actor_id' <> v_actor::text
       OR p_audit->>'executing_service' <> 'saferoad-api'
       OR p_audit->>'action' <> 'report.created'
       OR p_audit->>'object_type' <> 'crash_report'
       OR p_audit->>'object_id' <> v_report_id::text
       OR p_audit->>'schema_version' <> '1'
       OR v_sequence < 1
       OR v_previous_hash !~ '^[0-9a-f]{64}$'
       OR v_event_hash !~ '^[0-9a-f]{64}$'
       OR v_changes IS NULL
       OR p_preimage IS NULL
       OR encode(digest(p_preimage, 'sha256'), 'hex') <> v_event_hash THEN
        RAISE EXCEPTION 'audit event envelope or hash invalid' USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_allocator
    FROM public.audit_stream_allocator
    WHERE stream_id = v_stream_id
    FOR UPDATE;

    IF NOT FOUND
       OR v_allocator.reserved_txid IS DISTINCT FROM txid_current()
       OR v_allocator.reserved_sequence IS DISTINCT FROM v_sequence
       OR v_allocator.reserved_previous_hash IS DISTINCT FROM v_previous_hash
       OR v_allocator.next_sequence <> v_sequence + 1
       OR current_setting('app.audit_reservation_txid', true) IS DISTINCT FROM txid_current()::text
       OR current_setting('app.audit_reservation_stream', true) IS DISTINCT FROM v_stream_id
       OR current_setting('app.audit_reservation_sequence', true) IS DISTINCT FROM v_sequence::text
       OR current_setting('app.audit_reservation_previous_hash', true) IS DISTINCT FROM v_previous_hash THEN
        RAISE EXCEPTION 'audit sequence reservation is invalid or outside its transaction' USING ERRCODE = '23514';
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = v_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_last_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
    END IF;
    IF v_sequence <> v_expected OR v_previous_hash <> v_last_hash THEN
        RAISE EXCEPTION 'audit chain predecessor or sequence mismatch' USING ERRCODE = '23514';
    END IF;

    v_snapshot := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'occurred_at', v_occurred_at,
        'reported_at', v_created_at,
        'severity', v_severity,
        'data_class', v_data_class,
        'location', CASE
            WHEN v_location IS NULL THEN NULL
            ELSE jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(ST_X(v_location), ST_Y(v_location)))
        END,
        'location_accuracy_m', v_accuracy,
        'location_source', v_location_source,
        'road_name', v_road_name,
        'casualty_assessment_status', v_casualty_status,
        'verification_status', 'unverified',
        'source_channel', 'web',
        'reporter_id', v_actor,
        'version', 1
    );

    INSERT INTO public.crash_reports (
        id, external_ref, occurred_at, reported_at, severity, data_class,
        location, location_accuracy_m, location_source, road_name,
        casualty_assessment_status, verification_status, verified_by_id,
        verified_at, verification_notes, source_channel, reporter_id,
        organisation_id, import_batch_id, version, created_at, updated_at, deleted_at
    )
    VALUES (
        v_report_id, NULL, v_occurred_at, v_created_at, v_severity, v_data_class,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_road_name,
        v_casualty_status, 'unverified', NULL, NULL, NULL, 'web',
        v_actor, v_org_id, NULL, 1, v_created_at, v_created_at, NULL
    );

    INSERT INTO public.crash_report_versions (
        id, crash_report_id, version, recorded_at, snapshot
    )
    VALUES (gen_random_uuid(), v_report_id, 1, v_created_at, v_snapshot);

    INSERT INTO public.crash_location_originals (
        crash_report_id, location, accuracy_m, source, captured_at, raw_payload
    )
    VALUES (
        v_report_id,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_created_at, p_report->'original_payload'
    );

    INSERT INTO public.audit_log (
        id, event_id, stream_id, sequence_number, actor_id, executing_service,
        action, object_type, object_id, changes, ip_address, user_agent, created_at
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_actor,
        'saferoad-api', 'report.created', 'crash_report', v_report_id,
        v_changes, NULL, NULL, v_created_at
    );

    INSERT INTO public.audit_outbox (
        id, event_id, stream_id, sequence_number, previous_hash, event_hash,
        payload, delivery_status, created_at, delivered_at, attempts
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_previous_hash,
        v_event_hash, p_audit, 'pending', v_created_at, NULL, 0
    );

    v_response := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'data_class', v_data_class,
        'verification_status', 'unverified',
        'created_at', v_created_at
    );

    UPDATE public.audit_stream_allocator
    SET reserved_txid = NULL,
        reserved_sequence = NULL,
        reserved_previous_hash = NULL,
        reserved_at = NULL,
        updated_at = clock_timestamp()
    WHERE stream_id = v_stream_id
      AND reserved_txid = txid_current()
      AND reserved_sequence = v_sequence;

    UPDATE public.idempotency_keys
    SET state = 'completed',
        response_status = 201,
        response_body = v_response,
        lease_expires_at = NULL
    WHERE id = v_idem.id;

    RETURN v_response;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.enforce_audit_log_outbox_pair()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_event_id uuid;
    v_log public.audit_log%ROWTYPE;
    v_outbox public.audit_outbox%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_event_id := OLD.event_id;
    ELSE
        v_event_id := NEW.event_id;
    END IF;

    SELECT * INTO v_log FROM public.audit_log WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing audit_log event %', v_event_id USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_outbox FROM public.audit_outbox WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing outbox event %', v_event_id USING ERRCODE = '23514';
    END IF;

    IF v_log.stream_id IS DISTINCT FROM v_outbox.stream_id
       OR v_log.sequence_number IS DISTINCT FROM v_outbox.sequence_number
       OR v_log.actor_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'actor_id', '')::uuid
       OR v_log.executing_service IS DISTINCT FROM v_outbox.payload->>'executing_service'
       OR v_log.action IS DISTINCT FROM v_outbox.payload->>'action'
       OR v_log.object_type IS DISTINCT FROM v_outbox.payload->>'object_type'
       OR v_log.object_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'object_id', '')::uuid
       OR v_log.changes IS DISTINCT FROM v_outbox.payload->'changes'
       OR v_log.created_at IS DISTINCT FROM v_outbox.created_at
       OR v_outbox.event_hash IS DISTINCT FROM v_outbox.payload->>'event_hash'
       OR v_outbox.previous_hash IS DISTINCT FROM v_outbox.payload->>'previous_hash'
       OR v_outbox.payload->>'event_id' IS DISTINCT FROM v_event_id::text
       OR v_outbox.payload->>'stream_id' IS DISTINCT FROM v_outbox.stream_id
       OR NULLIF(v_outbox.payload->>'sequence_number', '')::bigint IS DISTINCT FROM v_outbox.sequence_number THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence mismatch for event %', v_event_id USING ERRCODE = '23514';
    END IF;

    RETURN NULL;
END
$fn$;

ALTER FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.reserve_audit_sequence(text) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.enforce_audit_log_outbox_pair() OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;

REVOKE ALL ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.reserve_audit_sequence(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.enforce_audit_log_outbox_pair() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.reserve_audit_sequence(text) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) TO saferoad_app;

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_log
AFTER INSERT OR UPDATE OR DELETE ON public.audit_log
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_outbox
AFTER INSERT OR UPDATE OR DELETE ON public.audit_outbox
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_log ON public.audit_log;
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_outbox ON public.audit_outbox;
DROP FUNCTION IF EXISTS app_private.enforce_audit_log_outbox_pair();
DROP FUNCTION IF EXISTS app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea);
DROP FUNCTION IF EXISTS app_private.reserve_audit_sequence(text);
DROP FUNCTION IF EXISTS app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer);
DROP POLICY IF EXISTS organisations_writer_select ON public.organisations;
DROP POLICY IF EXISTS crash_reports_writer_select ON public.crash_reports;
DROP POLICY IF EXISTS crash_reports_writer_insert ON public.crash_reports;
DROP POLICY IF EXISTS crash_report_versions_writer_insert ON public.crash_report_versions;
DROP POLICY IF EXISTS crash_location_originals_writer_insert ON public.crash_location_originals;
DROP POLICY IF EXISTS audit_log_writer_select ON public.audit_log;
DROP POLICY IF EXISTS audit_log_writer_insert ON public.audit_log;
DROP POLICY IF EXISTS audit_outbox_writer_select ON public.audit_outbox;
DROP POLICY IF EXISTS audit_outbox_writer_insert ON public.audit_outbox;
DROP POLICY IF EXISTS audit_stream_allocator_writer_all ON public.audit_stream_allocator;
DROP POLICY IF EXISTS idempotency_keys_writer_all ON public.idempotency_keys;
REVOKE SELECT ON public.organisations, public.crash_reports, public.audit_log,
    public.audit_outbox, public.idempotency_keys, public.audit_stream_allocator
    FROM saferoad_writer_owner;
REVOKE INSERT ON public.crash_reports, public.crash_report_versions,
    public.crash_location_originals, public.audit_log, public.audit_outbox,
    public.idempotency_keys FROM saferoad_writer_owner;
REVOKE UPDATE ON public.audit_stream_allocator, public.idempotency_keys FROM saferoad_writer_owner;
"""

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0005_auth_lookup"),
    ]

    operations = [
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_txid",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_sequence",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_previous_hash",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="auditstreamallocator",
            constraint=models.CheckConstraint(
                condition=(
                    Q(reserved_txid__isnull=True, reserved_sequence__isnull=True, reserved_previous_hash__isnull=True, reserved_at__isnull=True)
                    | Q(reserved_txid__isnull=False, reserved_sequence__isnull=False, reserved_previous_hash__isnull=False, reserved_at__isnull=False)
                ),
                name="ck_audit_allocator_reservation_consistent",
            ),
        ),
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]

       OR p_owner_token IS NULL
       OR p_lease_seconds IS NULL OR p_lease_seconds < 30 OR p_lease_seconds > 600 THEN
        RAISE EXCEPTION 'invalid idempotency reservation arguments' USING ERRCODE = '22023';
    END IF;

    v_org := p_scope_id::uuid;
    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org, 'report.create') THEN
        result_state := 'denied'; response_status := NULL; response_body := NULL;
        owner_token := NULL; fencing_generation := NULL; RETURN NEXT; RETURN;
    END IF;

    INSERT INTO public.idempotency_keys (
        id, key, scope_type, scope_id, endpoint, request_hash, state,
        owner_token, fencing_generation, lease_expires_at, created_at, expires_at
    )
    VALUES (
        gen_random_uuid(), p_key, p_scope_type, p_scope_id, p_endpoint, p_request_hash,
        'in_progress', p_owner_token, 1,
        v_now + make_interval(secs => p_lease_seconds),
        v_now, v_now + interval '24 hours'
    )
    ON CONFLICT (scope_type, scope_id, endpoint, key) DO NOTHING;

    SELECT * INTO v_row
    FROM public.idempotency_keys
    WHERE scope_type = p_scope_type
      AND scope_id = p_scope_id
      AND endpoint = p_endpoint
      AND key = p_key
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'idempotency reservation could not be acquired' USING ERRCODE = '40001';
    END IF;

    IF v_row.expires_at <= v_now THEN
        UPDATE public.idempotency_keys
        SET request_hash = p_request_hash,
            state = 'in_progress',
            response_status = NULL,
            response_body = NULL,
            owner_token = p_owner_token,
            fencing_generation = fencing_generation + 1,
            lease_expires_at = v_now + make_interval(secs => p_lease_seconds),
            created_at = v_now,
            expires_at = v_now + interval '24 hours'
        WHERE id = v_row.id
        RETURNING * INTO v_row;
    ELSIF v_row.request_hash <> p_request_hash THEN
        result_state := 'conflict'; response_status := NULL; response_body := NULL;
        owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
        RETURN NEXT; RETURN;
    ELSIF v_row.state = 'completed' THEN
        result_state := 'completed'; response_status := v_row.response_status;
        response_body := v_row.response_body; owner_token := v_row.owner_token;
        fencing_generation := v_row.fencing_generation; RETURN NEXT; RETURN;
    ELSIF v_row.lease_expires_at IS NOT NULL
          AND v_row.lease_expires_at > v_now
          AND v_row.owner_token IS DISTINCT FROM p_owner_token THEN
        result_state := 'in_progress'; response_status := NULL; response_body := NULL;
        owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
        RETURN NEXT; RETURN;
    ELSE
        UPDATE public.idempotency_keys
        SET owner_token = p_owner_token,
            fencing_generation = CASE
                WHEN owner_token = p_owner_token THEN fencing_generation
                ELSE fencing_generation + 1
            END,
            lease_expires_at = v_now + make_interval(secs => p_lease_seconds)
        WHERE id = v_row.id
        RETURNING * INTO v_row;
    END IF;

    result_state := 'reserved'; response_status := NULL; response_body := NULL;
    owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.reserve_audit_sequence(p_stream_id text)
RETURNS TABLE(sequence_number bigint, previous_hash text)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_next bigint;
    v_reserved_txid bigint;
    v_reserved_sequence bigint;
    v_txid bigint := txid_current();
    v_last_sequence bigint;
    v_last_hash text;
    v_previous_hash text;
    v_expected bigint;
BEGIN
    IF app_private.current_trusted_actor_id() IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF p_stream_id !~ '^org:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' THEN
        RAISE EXCEPTION 'invalid audit stream id' USING ERRCODE = '22023';
    END IF;

    INSERT INTO public.audit_stream_allocator(stream_id, next_sequence, updated_at)
    VALUES (p_stream_id, 1, clock_timestamp())
    ON CONFLICT (stream_id) DO NOTHING;

    SELECT next_sequence, reserved_txid, reserved_sequence
    INTO v_next, v_reserved_txid, v_reserved_sequence
    FROM public.audit_stream_allocator
    WHERE stream_id = p_stream_id
    FOR UPDATE;

    IF v_reserved_txid IS NOT NULL THEN
        IF v_reserved_txid = v_txid THEN
            RAISE EXCEPTION 'audit sequence already reserved in this transaction' USING ERRCODE = '55000';
        END IF;
        IF EXISTS (
            SELECT 1 FROM public.audit_outbox
            WHERE stream_id = p_stream_id AND sequence_number = v_reserved_sequence
        ) THEN
            RAISE EXCEPTION 'stale audit reservation conflicts with an outbox event' USING ERRCODE = '23514';
        END IF;
        v_next := v_reserved_sequence;
        UPDATE public.audit_stream_allocator
        SET next_sequence = v_next,
            reserved_txid = NULL,
            reserved_sequence = NULL,
            reserved_previous_hash = NULL,
            reserved_at = NULL,
            updated_at = clock_timestamp()
        WHERE stream_id = p_stream_id;
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = p_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_previous_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
        v_previous_hash := v_last_hash;
    END IF;

    IF v_next <> v_expected THEN
        RAISE EXCEPTION 'audit allocator is not contiguous with outbox' USING ERRCODE = '23514';
    END IF;

    UPDATE public.audit_stream_allocator
    SET next_sequence = v_next + 1,
        reserved_txid = v_txid,
        reserved_sequence = v_next,
        reserved_previous_hash = v_previous_hash,
        reserved_at = clock_timestamp(),
        updated_at = clock_timestamp()
    WHERE stream_id = p_stream_id;

    PERFORM set_config('app.audit_reservation_txid', v_txid::text, true);
    PERFORM set_config('app.audit_reservation_stream', p_stream_id, true);
    PERFORM set_config('app.audit_reservation_sequence', v_next::text, true);
    PERFORM set_config('app.audit_reservation_previous_hash', v_previous_hash, true);

    sequence_number := v_next;
    previous_hash := v_previous_hash;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.commit_crash_report(
    p_report jsonb,
    p_idempotency jsonb,
    p_audit jsonb,
    p_preimage bytea
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_actor uuid := app_private.current_trusted_actor_id();
    v_report_id uuid := (p_report->>'id')::uuid;
    v_org_id uuid := (p_report->>'organisation_id')::uuid;
    v_occurred_at timestamptz := (p_report->>'occurred_at')::timestamptz;
    v_severity text := p_report->>'severity';
    v_data_class text := p_report->>'data_class';
    v_casualty_status text := p_report->>'casualty_assessment_status';
    v_location_wkt text := p_report->>'location_wkt';
    v_location geometry;
    v_accuracy numeric := NULLIF(p_report->>'location_accuracy_m', '')::numeric;
    v_location_source text := NULLIF(p_report->>'location_source', '');
    v_road_name text := NULLIF(p_report->>'road_name', '');
    v_created_at timestamptz := (p_audit->>'created_at')::timestamptz;
    v_event_id uuid := (p_audit->>'event_id')::uuid;
    v_stream_id text := p_audit->>'stream_id';
    v_sequence bigint := (p_audit->>'sequence_number')::bigint;
    v_previous_hash text := p_audit->>'previous_hash';
    v_event_hash text := p_audit->>'event_hash';
    v_changes jsonb := p_audit->'changes';
    v_idem public.idempotency_keys%ROWTYPE;
    v_allocator public.audit_stream_allocator%ROWTYPE;
    v_last_sequence bigint;
    v_last_hash text;
    v_expected bigint;
    v_snapshot jsonb;
    v_response jsonb;
    v_idem_key text := p_idempotency->>'key';
    v_request_hash text := p_idempotency->>'request_hash';
    v_owner_token uuid := (p_idempotency->>'owner_token')::uuid;
    v_fencing_generation bigint := (p_idempotency->>'fencing_generation')::bigint;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF v_data_class NOT IN ('test', 'simulated') THEN
        RAISE EXCEPTION 'real data intake is disabled in this build' USING ERRCODE = '42501';
    END IF;
    IF v_severity NOT IN ('fatal', 'serious', 'slight', 'damage') THEN
        RAISE EXCEPTION 'invalid severity' USING ERRCODE = '22023';
    END IF;
    IF v_casualty_status NOT IN ('confirmed_none', 'recorded', 'unknown', 'not_assessed') THEN
        RAISE EXCEPTION 'invalid casualty assessment status' USING ERRCODE = '22023';
    END IF;
    IF v_occurred_at IS NULL OR v_occurred_at > clock_timestamp() + interval '5 minutes' THEN
        RAISE EXCEPTION 'invalid occurred_at timestamp' USING ERRCODE = '22023';
    END IF;
    IF v_created_at IS NULL OR (extract(microseconds FROM v_created_at)::bigint % 1000) <> 0 THEN
        RAISE EXCEPTION 'created_at must have millisecond precision' USING ERRCODE = '22023';
    END IF;
    IF v_accuracy IS NOT NULL AND (v_accuracy < 0 OR v_accuracy > 999999.99) THEN
        RAISE EXCEPTION 'invalid location accuracy' USING ERRCODE = '22023';
    END IF;
    IF v_location_source IS NOT NULL AND length(v_location_source) > 32 THEN
        RAISE EXCEPTION 'location source too long' USING ERRCODE = '22023';
    END IF;
    IF v_road_name IS NOT NULL AND length(v_road_name) > 255 THEN
        RAISE EXCEPTION 'road name too long' USING ERRCODE = '22023';
    END IF;

    IF v_location_wkt IS NOT NULL THEN
        v_location := ST_GeomFromText(v_location_wkt, 4326);
        IF ST_GeometryType(v_location) <> 'ST_Point'
           OR NOT ST_IsValid(v_location)
           OR ST_X(v_location) < -180 OR ST_X(v_location) > 180
           OR ST_Y(v_location) < -90 OR ST_Y(v_location) > 90 THEN
            RAISE EXCEPTION 'invalid WGS84 point' USING ERRCODE = '22023';
        END IF;
    ELSIF v_accuracy IS NOT NULL OR v_location_source IS NOT NULL THEN
        RAISE EXCEPTION 'location metadata requires a location point' USING ERRCODE = '22023';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org_id AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org_id, 'report.create') THEN
        RAISE EXCEPTION 'report.create capability required for active organisation' USING ERRCODE = '42501';
    END IF;

    SELECT * INTO v_idem
    FROM public.idempotency_keys
    WHERE scope_type = 'organisation'
      AND scope_id = v_org_id::text
      AND endpoint = 'POST:/api/v1/reports'
      AND key = v_idem_key
    FOR UPDATE;

    IF NOT FOUND
       OR v_idem.state <> 'in_progress'
       OR v_idem.request_hash <> v_request_hash
       OR v_idem.owner_token IS DISTINCT FROM v_owner_token
       OR v_idem.fencing_generation <> v_fencing_generation
       OR v_idem.lease_expires_at IS NULL
       OR v_idem.lease_expires_at <= clock_timestamp()
       OR v_idem.expires_at <= clock_timestamp() THEN
        RAISE EXCEPTION 'idempotency reservation is stale or invalid' USING ERRCODE = '40001';
    END IF;

    IF v_stream_id <> 'org:' || v_org_id::text
       OR p_audit->>'actor_id' <> v_actor::text
       OR p_audit->>'executing_service' <> 'saferoad-api'
       OR p_audit->>'action' <> 'report.created'
       OR p_audit->>'object_type' <> 'crash_report'
       OR p_audit->>'object_id' <> v_report_id::text
       OR p_audit->>'schema_version' <> '1'
       OR v_sequence < 1
       OR v_previous_hash !~ '^[0-9a-f]{64}$'
       OR v_event_hash !~ '^[0-9a-f]{64}$'
       OR v_changes IS NULL
       OR p_preimage IS NULL
       OR encode(digest(p_preimage, 'sha256'), 'hex') <> v_event_hash THEN
        RAISE EXCEPTION 'audit event envelope or hash invalid' USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_allocator
    FROM public.audit_stream_allocator
    WHERE stream_id = v_stream_id
    FOR UPDATE;

    IF NOT FOUND
       OR v_allocator.reserved_txid IS DISTINCT FROM txid_current()
       OR v_allocator.reserved_sequence IS DISTINCT FROM v_sequence
       OR v_allocator.reserved_previous_hash IS DISTINCT FROM v_previous_hash
       OR v_allocator.next_sequence <> v_sequence + 1
       OR current_setting('app.audit_reservation_txid', true) IS DISTINCT FROM txid_current()::text
       OR current_setting('app.audit_reservation_stream', true) IS DISTINCT FROM v_stream_id
       OR current_setting('app.audit_reservation_sequence', true) IS DISTINCT FROM v_sequence::text
       OR current_setting('app.audit_reservation_previous_hash', true) IS DISTINCT FROM v_previous_hash THEN
        RAISE EXCEPTION 'audit sequence reservation is invalid or outside its transaction' USING ERRCODE = '23514';
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = v_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_last_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
    END IF;
    IF v_sequence <> v_expected OR v_previous_hash <> v_last_hash THEN
        RAISE EXCEPTION 'audit chain predecessor or sequence mismatch' USING ERRCODE = '23514';
    END IF;

    v_snapshot := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'occurred_at', v_occurred_at,
        'reported_at', v_created_at,
        'severity', v_severity,
        'data_class', v_data_class,
        'location', CASE
            WHEN v_location IS NULL THEN NULL
            ELSE jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(ST_X(v_location), ST_Y(v_location)))
        END,
        'location_accuracy_m', v_accuracy,
        'location_source', v_location_source,
        'road_name', v_road_name,
        'casualty_assessment_status', v_casualty_status,
        'verification_status', 'unverified',
        'source_channel', 'web',
        'reporter_id', v_actor,
        'version', 1
    );

    INSERT INTO public.crash_reports (
        id, external_ref, occurred_at, reported_at, severity, data_class,
        location, location_accuracy_m, location_source, road_name,
        casualty_assessment_status, verification_status, verified_by_id,
        verified_at, verification_notes, source_channel, reporter_id,
        organisation_id, import_batch_id, version, created_at, updated_at, deleted_at
    )
    VALUES (
        v_report_id, NULL, v_occurred_at, v_created_at, v_severity, v_data_class,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_road_name,
        v_casualty_status, 'unverified', NULL, NULL, NULL, 'web',
        v_actor, v_org_id, NULL, 1, v_created_at, v_created_at, NULL
    );

    INSERT INTO public.crash_report_versions (
        id, crash_report_id, version, recorded_at, snapshot
    )
    VALUES (gen_random_uuid(), v_report_id, 1, v_created_at, v_snapshot);

    INSERT INTO public.crash_location_originals (
        crash_report_id, location, accuracy_m, source, captured_at, raw_payload
    )
    VALUES (
        v_report_id,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_created_at, p_report->'original_payload'
    );

    INSERT INTO public.audit_log (
        id, event_id, stream_id, sequence_number, actor_id, executing_service,
        action, object_type, object_id, changes, ip_address, user_agent, created_at
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_actor,
        'saferoad-api', 'report.created', 'crash_report', v_report_id,
        v_changes, NULL, NULL, v_created_at
    );

    INSERT INTO public.audit_outbox (
        id, event_id, stream_id, sequence_number, previous_hash, event_hash,
        payload, delivery_status, created_at, delivered_at, attempts
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_previous_hash,
        v_event_hash, p_audit, 'pending', v_created_at, NULL, 0
    );

    v_response := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'data_class', v_data_class,
        'verification_status', 'unverified',
        'created_at', v_created_at
    );

    UPDATE public.audit_stream_allocator
    SET reserved_txid = NULL,
        reserved_sequence = NULL,
        reserved_previous_hash = NULL,
        reserved_at = NULL,
        updated_at = clock_timestamp()
    WHERE stream_id = v_stream_id
      AND reserved_txid = txid_current()
      AND reserved_sequence = v_sequence;

    UPDATE public.idempotency_keys
    SET state = 'completed',
        response_status = 201,
        response_body = v_response,
        lease_expires_at = NULL
    WHERE id = v_idem.id;

    RETURN v_response;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.enforce_audit_log_outbox_pair()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_event_id uuid;
    v_log public.audit_log%ROWTYPE;
    v_outbox public.audit_outbox%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_event_id := OLD.event_id;
    ELSE
        v_event_id := NEW.event_id;
    END IF;

    SELECT * INTO v_log FROM public.audit_log WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing audit_log event %', v_event_id USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_outbox FROM public.audit_outbox WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing outbox event %', v_event_id USING ERRCODE = '23514';
    END IF;

    IF v_log.stream_id IS DISTINCT FROM v_outbox.stream_id
       OR v_log.sequence_number IS DISTINCT FROM v_outbox.sequence_number
       OR v_log.actor_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'actor_id', '')::uuid
       OR v_log.executing_service IS DISTINCT FROM v_outbox.payload->>'executing_service'
       OR v_log.action IS DISTINCT FROM v_outbox.payload->>'action'
       OR v_log.object_type IS DISTINCT FROM v_outbox.payload->>'object_type'
       OR v_log.object_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'object_id', '')::uuid
       OR v_log.changes IS DISTINCT FROM v_outbox.payload->'changes'
       OR v_log.created_at IS DISTINCT FROM v_outbox.created_at
       OR v_outbox.event_hash IS DISTINCT FROM v_outbox.payload->>'event_hash'
       OR v_outbox.previous_hash IS DISTINCT FROM v_outbox.payload->>'previous_hash'
       OR v_outbox.payload->>'event_id' IS DISTINCT FROM v_event_id::text
       OR v_outbox.payload->>'stream_id' IS DISTINCT FROM v_outbox.stream_id
       OR NULLIF(v_outbox.payload->>'sequence_number', '')::bigint IS DISTINCT FROM v_outbox.sequence_number THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence mismatch for event %', v_event_id USING ERRCODE = '23514';
    END IF;

    RETURN NULL;
END
$fn$;

ALTER FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.reserve_audit_sequence(text) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.enforce_audit_log_outbox_pair() OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;

REVOKE ALL ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.reserve_audit_sequence(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.enforce_audit_log_outbox_pair() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.reserve_audit_sequence(text) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) TO saferoad_app;

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_log
AFTER INSERT OR UPDATE OR DELETE ON public.audit_log
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_outbox
AFTER INSERT OR UPDATE OR DELETE ON public.audit_outbox
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_log ON public.audit_log;
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_outbox ON public.audit_outbox;
DROP FUNCTION IF EXISTS app_private.enforce_audit_log_outbox_pair();
DROP FUNCTION IF EXISTS app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea);
DROP FUNCTION IF EXISTS app_private.reserve_audit_sequence(text);
DROP FUNCTION IF EXISTS app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer);
DROP POLICY IF EXISTS organisations_writer_select ON public.organisations;
DROP POLICY IF EXISTS crash_reports_writer_select ON public.crash_reports;
DROP POLICY IF EXISTS crash_reports_writer_insert ON public.crash_reports;
DROP POLICY IF EXISTS crash_report_versions_writer_insert ON public.crash_report_versions;
DROP POLICY IF EXISTS crash_location_originals_writer_insert ON public.crash_location_originals;
DROP POLICY IF EXISTS audit_log_writer_select ON public.audit_log;
DROP POLICY IF EXISTS audit_log_writer_insert ON public.audit_log;
DROP POLICY IF EXISTS audit_outbox_writer_select ON public.audit_outbox;
DROP POLICY IF EXISTS audit_outbox_writer_insert ON public.audit_outbox;
DROP POLICY IF EXISTS audit_stream_allocator_writer_all ON public.audit_stream_allocator;
DROP POLICY IF EXISTS idempotency_keys_writer_all ON public.idempotency_keys;
REVOKE SELECT ON public.organisations, public.crash_reports, public.audit_log,
    public.audit_outbox, public.idempotency_keys, public.audit_stream_allocator
    FROM saferoad_writer_owner;
REVOKE INSERT ON public.crash_reports, public.crash_report_versions,
    public.crash_location_originals, public.audit_log, public.audit_outbox,
    public.idempotency_keys FROM saferoad_writer_owner;
REVOKE UPDATE ON public.audit_stream_allocator, public.idempotency_keys FROM saferoad_writer_owner;
"""

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0005_auth_lookup"),
    ]

    operations = [
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_txid",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_sequence",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_previous_hash",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="auditstreamallocator",
            constraint=models.CheckConstraint(
                condition=(
                    Q(reserved_txid__isnull=True, reserved_sequence__isnull=True, reserved_previous_hash__isnull=True, reserved_at__isnull=True)
                    | Q(reserved_txid__isnull=False, reserved_sequence__isnull=False, reserved_previous_hash__isnull=False, reserved_at__isnull=False)
                ),
                name="ck_audit_allocator_reservation_consistent",
            ),
        ),
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]

       OR v_event_hash IS NULL OR v_event_hash !~ '^[0-9a-f]{64}
        RAISE EXCEPTION 'audit event envelope or hash invalid' USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_allocator
    FROM public.audit_stream_allocator
    WHERE stream_id = v_stream_id
    FOR UPDATE;

    IF NOT FOUND
       OR v_allocator.reserved_txid IS DISTINCT FROM txid_current()
       OR v_allocator.reserved_sequence IS DISTINCT FROM v_sequence
       OR v_allocator.reserved_previous_hash IS DISTINCT FROM v_previous_hash
       OR v_allocator.next_sequence <> v_sequence + 1
       OR current_setting('app.audit_reservation_txid', true) IS DISTINCT FROM txid_current()::text
       OR current_setting('app.audit_reservation_stream', true) IS DISTINCT FROM v_stream_id
       OR current_setting('app.audit_reservation_sequence', true) IS DISTINCT FROM v_sequence::text
       OR current_setting('app.audit_reservation_previous_hash', true) IS DISTINCT FROM v_previous_hash THEN
        RAISE EXCEPTION 'audit sequence reservation is invalid or outside its transaction' USING ERRCODE = '23514';
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = v_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_last_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
    END IF;
    IF v_sequence <> v_expected OR v_previous_hash <> v_last_hash THEN
        RAISE EXCEPTION 'audit chain predecessor or sequence mismatch' USING ERRCODE = '23514';
    END IF;

    v_snapshot := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'occurred_at', v_occurred_at,
        'reported_at', v_created_at,
        'severity', v_severity,
        'data_class', v_data_class,
        'location', CASE
            WHEN v_location IS NULL THEN NULL
            ELSE jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(ST_X(v_location), ST_Y(v_location)))
        END,
        'location_accuracy_m', v_accuracy,
        'location_source', v_location_source,
        'road_name', v_road_name,
        'casualty_assessment_status', v_casualty_status,
        'verification_status', 'unverified',
        'source_channel', 'web',
        'reporter_id', v_actor,
        'version', 1
    );

    INSERT INTO public.crash_reports (
        id, external_ref, occurred_at, reported_at, severity, data_class,
        location, location_accuracy_m, location_source, road_name,
        casualty_assessment_status, verification_status, verified_by_id,
        verified_at, verification_notes, source_channel, reporter_id,
        organisation_id, import_batch_id, version, created_at, updated_at, deleted_at
    )
    VALUES (
        v_report_id, NULL, v_occurred_at, v_created_at, v_severity, v_data_class,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_road_name,
        v_casualty_status, 'unverified', NULL, NULL, NULL, 'web',
        v_actor, v_org_id, NULL, 1, v_created_at, v_created_at, NULL
    );

    INSERT INTO public.crash_report_versions (
        id, crash_report_id, version, recorded_at, snapshot
    )
    VALUES (gen_random_uuid(), v_report_id, 1, v_created_at, v_snapshot);

    INSERT INTO public.crash_location_originals (
        crash_report_id, location, accuracy_m, source, captured_at, raw_payload
    )
    VALUES (
        v_report_id,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_created_at, p_report->'original_payload'
    );

    INSERT INTO public.audit_log (
        id, event_id, stream_id, sequence_number, actor_id, executing_service,
        action, object_type, object_id, changes, ip_address, user_agent, created_at
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_actor,
        'saferoad-api', 'report.created', 'crash_report', v_report_id,
        v_changes, NULL, NULL, v_created_at
    );

    INSERT INTO public.audit_outbox (
        id, event_id, stream_id, sequence_number, previous_hash, event_hash,
        payload, delivery_status, created_at, delivered_at, attempts
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_previous_hash,
        v_event_hash, p_audit, 'pending', v_created_at, NULL, 0
    );

    v_response := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'data_class', v_data_class,
        'verification_status', 'unverified',
        'created_at', v_created_at
    );

    UPDATE public.audit_stream_allocator
    SET reserved_txid = NULL,
        reserved_sequence = NULL,
        reserved_previous_hash = NULL,
        reserved_at = NULL,
        updated_at = clock_timestamp()
    WHERE stream_id = v_stream_id
      AND reserved_txid = txid_current()
      AND reserved_sequence = v_sequence;

    UPDATE public.idempotency_keys
    SET state = 'completed',
        response_status = 201,
        response_body = v_response,
        lease_expires_at = NULL
    WHERE id = v_idem.id;

    RETURN v_response;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.enforce_audit_log_outbox_pair()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_event_id uuid;
    v_log public.audit_log%ROWTYPE;
    v_outbox public.audit_outbox%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_event_id := OLD.event_id;
    ELSE
        v_event_id := NEW.event_id;
    END IF;

    SELECT * INTO v_log FROM public.audit_log WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing audit_log event %', v_event_id USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_outbox FROM public.audit_outbox WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing outbox event %', v_event_id USING ERRCODE = '23514';
    END IF;

    IF v_log.stream_id IS DISTINCT FROM v_outbox.stream_id
       OR v_log.sequence_number IS DISTINCT FROM v_outbox.sequence_number
       OR v_log.actor_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'actor_id', '')::uuid
       OR v_log.executing_service IS DISTINCT FROM v_outbox.payload->>'executing_service'
       OR v_log.action IS DISTINCT FROM v_outbox.payload->>'action'
       OR v_log.object_type IS DISTINCT FROM v_outbox.payload->>'object_type'
       OR v_log.object_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'object_id', '')::uuid
       OR v_log.changes IS DISTINCT FROM v_outbox.payload->'changes'
       OR v_log.created_at IS DISTINCT FROM v_outbox.created_at
       OR v_outbox.event_hash IS DISTINCT FROM v_outbox.payload->>'event_hash'
       OR v_outbox.previous_hash IS DISTINCT FROM v_outbox.payload->>'previous_hash'
       OR v_outbox.payload->>'event_id' IS DISTINCT FROM v_event_id::text
       OR v_outbox.payload->>'stream_id' IS DISTINCT FROM v_outbox.stream_id
       OR NULLIF(v_outbox.payload->>'sequence_number', '')::bigint IS DISTINCT FROM v_outbox.sequence_number THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence mismatch for event %', v_event_id USING ERRCODE = '23514';
    END IF;

    RETURN NULL;
END
$fn$;

ALTER FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.reserve_audit_sequence(text) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.enforce_audit_log_outbox_pair() OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;

REVOKE ALL ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.reserve_audit_sequence(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.enforce_audit_log_outbox_pair() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.reserve_audit_sequence(text) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) TO saferoad_app;

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_log
AFTER INSERT OR UPDATE OR DELETE ON public.audit_log
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_outbox
AFTER INSERT OR UPDATE OR DELETE ON public.audit_outbox
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_log ON public.audit_log;
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_outbox ON public.audit_outbox;
DROP FUNCTION IF EXISTS app_private.enforce_audit_log_outbox_pair();
DROP FUNCTION IF EXISTS app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea);
DROP FUNCTION IF EXISTS app_private.reserve_audit_sequence(text);
DROP FUNCTION IF EXISTS app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer);
DROP POLICY IF EXISTS organisations_writer_select ON public.organisations;
DROP POLICY IF EXISTS crash_reports_writer_select ON public.crash_reports;
DROP POLICY IF EXISTS crash_reports_writer_insert ON public.crash_reports;
DROP POLICY IF EXISTS crash_report_versions_writer_insert ON public.crash_report_versions;
DROP POLICY IF EXISTS crash_location_originals_writer_insert ON public.crash_location_originals;
DROP POLICY IF EXISTS audit_log_writer_select ON public.audit_log;
DROP POLICY IF EXISTS audit_log_writer_insert ON public.audit_log;
DROP POLICY IF EXISTS audit_outbox_writer_select ON public.audit_outbox;
DROP POLICY IF EXISTS audit_outbox_writer_insert ON public.audit_outbox;
DROP POLICY IF EXISTS audit_stream_allocator_writer_all ON public.audit_stream_allocator;
DROP POLICY IF EXISTS idempotency_keys_writer_all ON public.idempotency_keys;
REVOKE SELECT ON public.organisations, public.crash_reports, public.audit_log,
    public.audit_outbox, public.idempotency_keys, public.audit_stream_allocator
    FROM saferoad_writer_owner;
REVOKE INSERT ON public.crash_reports, public.crash_report_versions,
    public.crash_location_originals, public.audit_log, public.audit_outbox,
    public.idempotency_keys FROM saferoad_writer_owner;
REVOKE UPDATE ON public.audit_stream_allocator, public.idempotency_keys FROM saferoad_writer_owner;
"""

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0005_auth_lookup"),
    ]

    operations = [
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_txid",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_sequence",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_previous_hash",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="auditstreamallocator",
            constraint=models.CheckConstraint(
                condition=(
                    Q(reserved_txid__isnull=True, reserved_sequence__isnull=True, reserved_previous_hash__isnull=True, reserved_at__isnull=True)
                    | Q(reserved_txid__isnull=False, reserved_sequence__isnull=False, reserved_previous_hash__isnull=False, reserved_at__isnull=False)
                ),
                name="ck_audit_allocator_reservation_consistent",
            ),
        ),
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]

       OR p_owner_token IS NULL
       OR p_lease_seconds IS NULL OR p_lease_seconds < 30 OR p_lease_seconds > 600 THEN
        RAISE EXCEPTION 'invalid idempotency reservation arguments' USING ERRCODE = '22023';
    END IF;

    v_org := p_scope_id::uuid;
    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org, 'report.create') THEN
        result_state := 'denied'; response_status := NULL; response_body := NULL;
        owner_token := NULL; fencing_generation := NULL; RETURN NEXT; RETURN;
    END IF;

    INSERT INTO public.idempotency_keys (
        id, key, scope_type, scope_id, endpoint, request_hash, state,
        owner_token, fencing_generation, lease_expires_at, created_at, expires_at
    )
    VALUES (
        gen_random_uuid(), p_key, p_scope_type, p_scope_id, p_endpoint, p_request_hash,
        'in_progress', p_owner_token, 1,
        v_now + make_interval(secs => p_lease_seconds),
        v_now, v_now + interval '24 hours'
    )
    ON CONFLICT (scope_type, scope_id, endpoint, key) DO NOTHING;

    SELECT * INTO v_row
    FROM public.idempotency_keys
    WHERE scope_type = p_scope_type
      AND scope_id = p_scope_id
      AND endpoint = p_endpoint
      AND key = p_key
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'idempotency reservation could not be acquired' USING ERRCODE = '40001';
    END IF;

    IF v_row.expires_at <= v_now THEN
        UPDATE public.idempotency_keys
        SET request_hash = p_request_hash,
            state = 'in_progress',
            response_status = NULL,
            response_body = NULL,
            owner_token = p_owner_token,
            fencing_generation = fencing_generation + 1,
            lease_expires_at = v_now + make_interval(secs => p_lease_seconds),
            created_at = v_now,
            expires_at = v_now + interval '24 hours'
        WHERE id = v_row.id
        RETURNING * INTO v_row;
    ELSIF v_row.request_hash <> p_request_hash THEN
        result_state := 'conflict'; response_status := NULL; response_body := NULL;
        owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
        RETURN NEXT; RETURN;
    ELSIF v_row.state = 'completed' THEN
        result_state := 'completed'; response_status := v_row.response_status;
        response_body := v_row.response_body; owner_token := v_row.owner_token;
        fencing_generation := v_row.fencing_generation; RETURN NEXT; RETURN;
    ELSIF v_row.lease_expires_at IS NOT NULL
          AND v_row.lease_expires_at > v_now
          AND v_row.owner_token IS DISTINCT FROM p_owner_token THEN
        result_state := 'in_progress'; response_status := NULL; response_body := NULL;
        owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
        RETURN NEXT; RETURN;
    ELSE
        UPDATE public.idempotency_keys
        SET owner_token = p_owner_token,
            fencing_generation = CASE
                WHEN owner_token = p_owner_token THEN fencing_generation
                ELSE fencing_generation + 1
            END,
            lease_expires_at = v_now + make_interval(secs => p_lease_seconds)
        WHERE id = v_row.id
        RETURNING * INTO v_row;
    END IF;

    result_state := 'reserved'; response_status := NULL; response_body := NULL;
    owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.reserve_audit_sequence(p_stream_id text)
RETURNS TABLE(sequence_number bigint, previous_hash text)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_next bigint;
    v_reserved_txid bigint;
    v_reserved_sequence bigint;
    v_txid bigint := txid_current();
    v_last_sequence bigint;
    v_last_hash text;
    v_previous_hash text;
    v_expected bigint;
BEGIN
    IF app_private.current_trusted_actor_id() IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF p_stream_id !~ '^org:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' THEN
        RAISE EXCEPTION 'invalid audit stream id' USING ERRCODE = '22023';
    END IF;

    INSERT INTO public.audit_stream_allocator(stream_id, next_sequence, updated_at)
    VALUES (p_stream_id, 1, clock_timestamp())
    ON CONFLICT (stream_id) DO NOTHING;

    SELECT next_sequence, reserved_txid, reserved_sequence
    INTO v_next, v_reserved_txid, v_reserved_sequence
    FROM public.audit_stream_allocator
    WHERE stream_id = p_stream_id
    FOR UPDATE;

    IF v_reserved_txid IS NOT NULL THEN
        IF v_reserved_txid = v_txid THEN
            RAISE EXCEPTION 'audit sequence already reserved in this transaction' USING ERRCODE = '55000';
        END IF;
        IF EXISTS (
            SELECT 1 FROM public.audit_outbox
            WHERE stream_id = p_stream_id AND sequence_number = v_reserved_sequence
        ) THEN
            RAISE EXCEPTION 'stale audit reservation conflicts with an outbox event' USING ERRCODE = '23514';
        END IF;
        v_next := v_reserved_sequence;
        UPDATE public.audit_stream_allocator
        SET next_sequence = v_next,
            reserved_txid = NULL,
            reserved_sequence = NULL,
            reserved_previous_hash = NULL,
            reserved_at = NULL,
            updated_at = clock_timestamp()
        WHERE stream_id = p_stream_id;
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = p_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_previous_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
        v_previous_hash := v_last_hash;
    END IF;

    IF v_next <> v_expected THEN
        RAISE EXCEPTION 'audit allocator is not contiguous with outbox' USING ERRCODE = '23514';
    END IF;

    UPDATE public.audit_stream_allocator
    SET next_sequence = v_next + 1,
        reserved_txid = v_txid,
        reserved_sequence = v_next,
        reserved_previous_hash = v_previous_hash,
        reserved_at = clock_timestamp(),
        updated_at = clock_timestamp()
    WHERE stream_id = p_stream_id;

    PERFORM set_config('app.audit_reservation_txid', v_txid::text, true);
    PERFORM set_config('app.audit_reservation_stream', p_stream_id, true);
    PERFORM set_config('app.audit_reservation_sequence', v_next::text, true);
    PERFORM set_config('app.audit_reservation_previous_hash', v_previous_hash, true);

    sequence_number := v_next;
    previous_hash := v_previous_hash;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.commit_crash_report(
    p_report jsonb,
    p_idempotency jsonb,
    p_audit jsonb,
    p_preimage bytea
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_actor uuid := app_private.current_trusted_actor_id();
    v_report_id uuid := (p_report->>'id')::uuid;
    v_org_id uuid := (p_report->>'organisation_id')::uuid;
    v_occurred_at timestamptz := (p_report->>'occurred_at')::timestamptz;
    v_severity text := p_report->>'severity';
    v_data_class text := p_report->>'data_class';
    v_casualty_status text := p_report->>'casualty_assessment_status';
    v_location_wkt text := p_report->>'location_wkt';
    v_location geometry;
    v_accuracy numeric := NULLIF(p_report->>'location_accuracy_m', '')::numeric;
    v_location_source text := NULLIF(p_report->>'location_source', '');
    v_road_name text := NULLIF(p_report->>'road_name', '');
    v_created_at timestamptz := (p_audit->>'created_at')::timestamptz;
    v_event_id uuid := (p_audit->>'event_id')::uuid;
    v_stream_id text := p_audit->>'stream_id';
    v_sequence bigint := (p_audit->>'sequence_number')::bigint;
    v_previous_hash text := p_audit->>'previous_hash';
    v_event_hash text := p_audit->>'event_hash';
    v_changes jsonb := p_audit->'changes';
    v_idem public.idempotency_keys%ROWTYPE;
    v_allocator public.audit_stream_allocator%ROWTYPE;
    v_last_sequence bigint;
    v_last_hash text;
    v_expected bigint;
    v_snapshot jsonb;
    v_response jsonb;
    v_idem_key text := p_idempotency->>'key';
    v_request_hash text := p_idempotency->>'request_hash';
    v_owner_token uuid := (p_idempotency->>'owner_token')::uuid;
    v_fencing_generation bigint := (p_idempotency->>'fencing_generation')::bigint;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF v_data_class NOT IN ('test', 'simulated') THEN
        RAISE EXCEPTION 'real data intake is disabled in this build' USING ERRCODE = '42501';
    END IF;
    IF v_severity NOT IN ('fatal', 'serious', 'slight', 'damage') THEN
        RAISE EXCEPTION 'invalid severity' USING ERRCODE = '22023';
    END IF;
    IF v_casualty_status NOT IN ('confirmed_none', 'recorded', 'unknown', 'not_assessed') THEN
        RAISE EXCEPTION 'invalid casualty assessment status' USING ERRCODE = '22023';
    END IF;
    IF v_occurred_at IS NULL OR v_occurred_at > clock_timestamp() + interval '5 minutes' THEN
        RAISE EXCEPTION 'invalid occurred_at timestamp' USING ERRCODE = '22023';
    END IF;
    IF v_created_at IS NULL OR (extract(microseconds FROM v_created_at)::bigint % 1000) <> 0 THEN
        RAISE EXCEPTION 'created_at must have millisecond precision' USING ERRCODE = '22023';
    END IF;
    IF v_accuracy IS NOT NULL AND (v_accuracy < 0 OR v_accuracy > 999999.99) THEN
        RAISE EXCEPTION 'invalid location accuracy' USING ERRCODE = '22023';
    END IF;
    IF v_location_source IS NOT NULL AND length(v_location_source) > 32 THEN
        RAISE EXCEPTION 'location source too long' USING ERRCODE = '22023';
    END IF;
    IF v_road_name IS NOT NULL AND length(v_road_name) > 255 THEN
        RAISE EXCEPTION 'road name too long' USING ERRCODE = '22023';
    END IF;

    IF v_location_wkt IS NOT NULL THEN
        v_location := ST_GeomFromText(v_location_wkt, 4326);
        IF ST_GeometryType(v_location) <> 'ST_Point'
           OR NOT ST_IsValid(v_location)
           OR ST_X(v_location) < -180 OR ST_X(v_location) > 180
           OR ST_Y(v_location) < -90 OR ST_Y(v_location) > 90 THEN
            RAISE EXCEPTION 'invalid WGS84 point' USING ERRCODE = '22023';
        END IF;
    ELSIF v_accuracy IS NOT NULL OR v_location_source IS NOT NULL THEN
        RAISE EXCEPTION 'location metadata requires a location point' USING ERRCODE = '22023';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org_id AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org_id, 'report.create') THEN
        RAISE EXCEPTION 'report.create capability required for active organisation' USING ERRCODE = '42501';
    END IF;

    SELECT * INTO v_idem
    FROM public.idempotency_keys
    WHERE scope_type = 'organisation'
      AND scope_id = v_org_id::text
      AND endpoint = 'POST:/api/v1/reports'
      AND key = v_idem_key
    FOR UPDATE;

    IF NOT FOUND
       OR v_idem.state <> 'in_progress'
       OR v_idem.request_hash <> v_request_hash
       OR v_idem.owner_token IS DISTINCT FROM v_owner_token
       OR v_idem.fencing_generation <> v_fencing_generation
       OR v_idem.lease_expires_at IS NULL
       OR v_idem.lease_expires_at <= clock_timestamp()
       OR v_idem.expires_at <= clock_timestamp() THEN
        RAISE EXCEPTION 'idempotency reservation is stale or invalid' USING ERRCODE = '40001';
    END IF;

    IF v_stream_id <> 'org:' || v_org_id::text
       OR p_audit->>'actor_id' <> v_actor::text
       OR p_audit->>'executing_service' <> 'saferoad-api'
       OR p_audit->>'action' <> 'report.created'
       OR p_audit->>'object_type' <> 'crash_report'
       OR p_audit->>'object_id' <> v_report_id::text
       OR p_audit->>'schema_version' <> '1'
       OR v_sequence < 1
       OR v_previous_hash !~ '^[0-9a-f]{64}$'
       OR v_event_hash !~ '^[0-9a-f]{64}$'
       OR v_changes IS NULL
       OR p_preimage IS NULL
       OR encode(digest(p_preimage, 'sha256'), 'hex') <> v_event_hash THEN
        RAISE EXCEPTION 'audit event envelope or hash invalid' USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_allocator
    FROM public.audit_stream_allocator
    WHERE stream_id = v_stream_id
    FOR UPDATE;

    IF NOT FOUND
       OR v_allocator.reserved_txid IS DISTINCT FROM txid_current()
       OR v_allocator.reserved_sequence IS DISTINCT FROM v_sequence
       OR v_allocator.reserved_previous_hash IS DISTINCT FROM v_previous_hash
       OR v_allocator.next_sequence <> v_sequence + 1
       OR current_setting('app.audit_reservation_txid', true) IS DISTINCT FROM txid_current()::text
       OR current_setting('app.audit_reservation_stream', true) IS DISTINCT FROM v_stream_id
       OR current_setting('app.audit_reservation_sequence', true) IS DISTINCT FROM v_sequence::text
       OR current_setting('app.audit_reservation_previous_hash', true) IS DISTINCT FROM v_previous_hash THEN
        RAISE EXCEPTION 'audit sequence reservation is invalid or outside its transaction' USING ERRCODE = '23514';
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = v_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_last_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
    END IF;
    IF v_sequence <> v_expected OR v_previous_hash <> v_last_hash THEN
        RAISE EXCEPTION 'audit chain predecessor or sequence mismatch' USING ERRCODE = '23514';
    END IF;

    v_snapshot := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'occurred_at', v_occurred_at,
        'reported_at', v_created_at,
        'severity', v_severity,
        'data_class', v_data_class,
        'location', CASE
            WHEN v_location IS NULL THEN NULL
            ELSE jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(ST_X(v_location), ST_Y(v_location)))
        END,
        'location_accuracy_m', v_accuracy,
        'location_source', v_location_source,
        'road_name', v_road_name,
        'casualty_assessment_status', v_casualty_status,
        'verification_status', 'unverified',
        'source_channel', 'web',
        'reporter_id', v_actor,
        'version', 1
    );

    INSERT INTO public.crash_reports (
        id, external_ref, occurred_at, reported_at, severity, data_class,
        location, location_accuracy_m, location_source, road_name,
        casualty_assessment_status, verification_status, verified_by_id,
        verified_at, verification_notes, source_channel, reporter_id,
        organisation_id, import_batch_id, version, created_at, updated_at, deleted_at
    )
    VALUES (
        v_report_id, NULL, v_occurred_at, v_created_at, v_severity, v_data_class,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_road_name,
        v_casualty_status, 'unverified', NULL, NULL, NULL, 'web',
        v_actor, v_org_id, NULL, 1, v_created_at, v_created_at, NULL
    );

    INSERT INTO public.crash_report_versions (
        id, crash_report_id, version, recorded_at, snapshot
    )
    VALUES (gen_random_uuid(), v_report_id, 1, v_created_at, v_snapshot);

    INSERT INTO public.crash_location_originals (
        crash_report_id, location, accuracy_m, source, captured_at, raw_payload
    )
    VALUES (
        v_report_id,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_created_at, p_report->'original_payload'
    );

    INSERT INTO public.audit_log (
        id, event_id, stream_id, sequence_number, actor_id, executing_service,
        action, object_type, object_id, changes, ip_address, user_agent, created_at
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_actor,
        'saferoad-api', 'report.created', 'crash_report', v_report_id,
        v_changes, NULL, NULL, v_created_at
    );

    INSERT INTO public.audit_outbox (
        id, event_id, stream_id, sequence_number, previous_hash, event_hash,
        payload, delivery_status, created_at, delivered_at, attempts
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_previous_hash,
        v_event_hash, p_audit, 'pending', v_created_at, NULL, 0
    );

    v_response := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'data_class', v_data_class,
        'verification_status', 'unverified',
        'created_at', v_created_at
    );

    UPDATE public.audit_stream_allocator
    SET reserved_txid = NULL,
        reserved_sequence = NULL,
        reserved_previous_hash = NULL,
        reserved_at = NULL,
        updated_at = clock_timestamp()
    WHERE stream_id = v_stream_id
      AND reserved_txid = txid_current()
      AND reserved_sequence = v_sequence;

    UPDATE public.idempotency_keys
    SET state = 'completed',
        response_status = 201,
        response_body = v_response,
        lease_expires_at = NULL
    WHERE id = v_idem.id;

    RETURN v_response;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.enforce_audit_log_outbox_pair()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_event_id uuid;
    v_log public.audit_log%ROWTYPE;
    v_outbox public.audit_outbox%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_event_id := OLD.event_id;
    ELSE
        v_event_id := NEW.event_id;
    END IF;

    SELECT * INTO v_log FROM public.audit_log WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing audit_log event %', v_event_id USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_outbox FROM public.audit_outbox WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing outbox event %', v_event_id USING ERRCODE = '23514';
    END IF;

    IF v_log.stream_id IS DISTINCT FROM v_outbox.stream_id
       OR v_log.sequence_number IS DISTINCT FROM v_outbox.sequence_number
       OR v_log.actor_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'actor_id', '')::uuid
       OR v_log.executing_service IS DISTINCT FROM v_outbox.payload->>'executing_service'
       OR v_log.action IS DISTINCT FROM v_outbox.payload->>'action'
       OR v_log.object_type IS DISTINCT FROM v_outbox.payload->>'object_type'
       OR v_log.object_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'object_id', '')::uuid
       OR v_log.changes IS DISTINCT FROM v_outbox.payload->'changes'
       OR v_log.created_at IS DISTINCT FROM v_outbox.created_at
       OR v_outbox.event_hash IS DISTINCT FROM v_outbox.payload->>'event_hash'
       OR v_outbox.previous_hash IS DISTINCT FROM v_outbox.payload->>'previous_hash'
       OR v_outbox.payload->>'event_id' IS DISTINCT FROM v_event_id::text
       OR v_outbox.payload->>'stream_id' IS DISTINCT FROM v_outbox.stream_id
       OR NULLIF(v_outbox.payload->>'sequence_number', '')::bigint IS DISTINCT FROM v_outbox.sequence_number THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence mismatch for event %', v_event_id USING ERRCODE = '23514';
    END IF;

    RETURN NULL;
END
$fn$;

ALTER FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.reserve_audit_sequence(text) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.enforce_audit_log_outbox_pair() OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;

REVOKE ALL ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.reserve_audit_sequence(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.enforce_audit_log_outbox_pair() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.reserve_audit_sequence(text) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) TO saferoad_app;

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_log
AFTER INSERT OR UPDATE OR DELETE ON public.audit_log
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_outbox
AFTER INSERT OR UPDATE OR DELETE ON public.audit_outbox
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_log ON public.audit_log;
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_outbox ON public.audit_outbox;
DROP FUNCTION IF EXISTS app_private.enforce_audit_log_outbox_pair();
DROP FUNCTION IF EXISTS app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea);
DROP FUNCTION IF EXISTS app_private.reserve_audit_sequence(text);
DROP FUNCTION IF EXISTS app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer);
DROP POLICY IF EXISTS organisations_writer_select ON public.organisations;
DROP POLICY IF EXISTS crash_reports_writer_select ON public.crash_reports;
DROP POLICY IF EXISTS crash_reports_writer_insert ON public.crash_reports;
DROP POLICY IF EXISTS crash_report_versions_writer_insert ON public.crash_report_versions;
DROP POLICY IF EXISTS crash_location_originals_writer_insert ON public.crash_location_originals;
DROP POLICY IF EXISTS audit_log_writer_select ON public.audit_log;
DROP POLICY IF EXISTS audit_log_writer_insert ON public.audit_log;
DROP POLICY IF EXISTS audit_outbox_writer_select ON public.audit_outbox;
DROP POLICY IF EXISTS audit_outbox_writer_insert ON public.audit_outbox;
DROP POLICY IF EXISTS audit_stream_allocator_writer_all ON public.audit_stream_allocator;
DROP POLICY IF EXISTS idempotency_keys_writer_all ON public.idempotency_keys;
REVOKE SELECT ON public.organisations, public.crash_reports, public.audit_log,
    public.audit_outbox, public.idempotency_keys, public.audit_stream_allocator
    FROM saferoad_writer_owner;
REVOKE INSERT ON public.crash_reports, public.crash_report_versions,
    public.crash_location_originals, public.audit_log, public.audit_outbox,
    public.idempotency_keys FROM saferoad_writer_owner;
REVOKE UPDATE ON public.audit_stream_allocator, public.idempotency_keys FROM saferoad_writer_owner;
"""

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0005_auth_lookup"),
    ]

    operations = [
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_txid",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_sequence",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_previous_hash",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="auditstreamallocator",
            constraint=models.CheckConstraint(
                condition=(
                    Q(reserved_txid__isnull=True, reserved_sequence__isnull=True, reserved_previous_hash__isnull=True, reserved_at__isnull=True)
                    | Q(reserved_txid__isnull=False, reserved_sequence__isnull=False, reserved_previous_hash__isnull=False, reserved_at__isnull=False)
                ),
                name="ck_audit_allocator_reservation_consistent",
            ),
        ),
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]
 THEN
        RAISE EXCEPTION 'invalid audit stream id' USING ERRCODE = '22023';
    END IF;

    INSERT INTO public.audit_stream_allocator(stream_id, next_sequence, updated_at)
    VALUES (p_stream_id, 1, clock_timestamp())
    ON CONFLICT (stream_id) DO NOTHING;

    SELECT next_sequence, reserved_txid, reserved_sequence
    INTO v_next, v_reserved_txid, v_reserved_sequence
    FROM public.audit_stream_allocator
    WHERE stream_id = p_stream_id
    FOR UPDATE;

    IF v_reserved_txid IS NOT NULL THEN
        IF v_reserved_txid = v_txid THEN
            RAISE EXCEPTION 'audit sequence already reserved in this transaction' USING ERRCODE = '55000';
        END IF;
        IF EXISTS (
            SELECT 1 FROM public.audit_outbox
            WHERE stream_id = p_stream_id AND sequence_number = v_reserved_sequence
        ) THEN
            RAISE EXCEPTION 'stale audit reservation conflicts with an outbox event' USING ERRCODE = '23514';
        END IF;
        v_next := v_reserved_sequence;
        UPDATE public.audit_stream_allocator
        SET next_sequence = v_next,
            reserved_txid = NULL,
            reserved_sequence = NULL,
            reserved_previous_hash = NULL,
            reserved_at = NULL,
            updated_at = clock_timestamp()
        WHERE stream_id = p_stream_id;
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = p_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_previous_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
        v_previous_hash := v_last_hash;
    END IF;

    IF v_next <> v_expected THEN
        RAISE EXCEPTION 'audit allocator is not contiguous with outbox' USING ERRCODE = '23514';
    END IF;

    UPDATE public.audit_stream_allocator
    SET next_sequence = v_next + 1,
        reserved_txid = v_txid,
        reserved_sequence = v_next,
        reserved_previous_hash = v_previous_hash,
        reserved_at = clock_timestamp(),
        updated_at = clock_timestamp()
    WHERE stream_id = p_stream_id;

    PERFORM set_config('app.audit_reservation_txid', v_txid::text, true);
    PERFORM set_config('app.audit_reservation_stream', p_stream_id, true);
    PERFORM set_config('app.audit_reservation_sequence', v_next::text, true);
    PERFORM set_config('app.audit_reservation_previous_hash', v_previous_hash, true);

    sequence_number := v_next;
    previous_hash := v_previous_hash;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.commit_crash_report(
    p_report jsonb,
    p_idempotency jsonb,
    p_audit jsonb,
    p_preimage bytea
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_actor uuid := app_private.current_trusted_actor_id();
    v_report_id uuid := (p_report->>'id')::uuid;
    v_org_id uuid := (p_report->>'organisation_id')::uuid;
    v_occurred_at timestamptz := (p_report->>'occurred_at')::timestamptz;
    v_severity text := p_report->>'severity';
    v_data_class text := p_report->>'data_class';
    v_casualty_status text := p_report->>'casualty_assessment_status';
    v_location_wkt text := p_report->>'location_wkt';
    v_location geometry;
    v_accuracy numeric := NULLIF(p_report->>'location_accuracy_m', '')::numeric;
    v_location_source text := NULLIF(p_report->>'location_source', '');
    v_road_name text := NULLIF(p_report->>'road_name', '');
    v_created_at timestamptz := (p_audit->>'created_at')::timestamptz;
    v_event_id uuid := (p_audit->>'event_id')::uuid;
    v_stream_id text := p_audit->>'stream_id';
    v_sequence bigint := (p_audit->>'sequence_number')::bigint;
    v_previous_hash text := p_audit->>'previous_hash';
    v_event_hash text := p_audit->>'event_hash';
    v_changes jsonb := p_audit->'changes';
    v_idem public.idempotency_keys%ROWTYPE;
    v_allocator public.audit_stream_allocator%ROWTYPE;
    v_last_sequence bigint;
    v_last_hash text;
    v_expected bigint;
    v_snapshot jsonb;
    v_response jsonb;
    v_idem_key text := p_idempotency->>'key';
    v_request_hash text := p_idempotency->>'request_hash';
    v_owner_token uuid := (p_idempotency->>'owner_token')::uuid;
    v_fencing_generation bigint := (p_idempotency->>'fencing_generation')::bigint;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF v_data_class NOT IN ('test', 'simulated') THEN
        RAISE EXCEPTION 'real data intake is disabled in this build' USING ERRCODE = '42501';
    END IF;
    IF v_severity NOT IN ('fatal', 'serious', 'slight', 'damage') THEN
        RAISE EXCEPTION 'invalid severity' USING ERRCODE = '22023';
    END IF;
    IF v_casualty_status NOT IN ('confirmed_none', 'recorded', 'unknown', 'not_assessed') THEN
        RAISE EXCEPTION 'invalid casualty assessment status' USING ERRCODE = '22023';
    END IF;
    IF v_occurred_at IS NULL OR v_occurred_at > clock_timestamp() + interval '5 minutes' THEN
        RAISE EXCEPTION 'invalid occurred_at timestamp' USING ERRCODE = '22023';
    END IF;
    IF v_created_at IS NULL OR (extract(microseconds FROM v_created_at)::bigint % 1000) <> 0 THEN
        RAISE EXCEPTION 'created_at must have millisecond precision' USING ERRCODE = '22023';
    END IF;
    IF v_accuracy IS NOT NULL AND (v_accuracy < 0 OR v_accuracy > 999999.99) THEN
        RAISE EXCEPTION 'invalid location accuracy' USING ERRCODE = '22023';
    END IF;
    IF v_location_source IS NOT NULL AND length(v_location_source) > 32 THEN
        RAISE EXCEPTION 'location source too long' USING ERRCODE = '22023';
    END IF;
    IF v_road_name IS NOT NULL AND length(v_road_name) > 255 THEN
        RAISE EXCEPTION 'road name too long' USING ERRCODE = '22023';
    END IF;

    IF v_location_wkt IS NOT NULL THEN
        v_location := ST_GeomFromText(v_location_wkt, 4326);
        IF ST_GeometryType(v_location) <> 'ST_Point'
           OR NOT ST_IsValid(v_location)
           OR ST_X(v_location) < -180 OR ST_X(v_location) > 180
           OR ST_Y(v_location) < -90 OR ST_Y(v_location) > 90 THEN
            RAISE EXCEPTION 'invalid WGS84 point' USING ERRCODE = '22023';
        END IF;
    ELSIF v_accuracy IS NOT NULL OR v_location_source IS NOT NULL THEN
        RAISE EXCEPTION 'location metadata requires a location point' USING ERRCODE = '22023';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org_id AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org_id, 'report.create') THEN
        RAISE EXCEPTION 'report.create capability required for active organisation' USING ERRCODE = '42501';
    END IF;

    SELECT * INTO v_idem
    FROM public.idempotency_keys
    WHERE scope_type = 'organisation'
      AND scope_id = v_org_id::text
      AND endpoint = 'POST:/api/v1/reports'
      AND key = v_idem_key
    FOR UPDATE;

    IF NOT FOUND
       OR v_idem.state <> 'in_progress'
       OR v_idem.request_hash <> v_request_hash
       OR v_idem.owner_token IS DISTINCT FROM v_owner_token
       OR v_idem.fencing_generation <> v_fencing_generation
       OR v_idem.lease_expires_at IS NULL
       OR v_idem.lease_expires_at <= clock_timestamp()
       OR v_idem.expires_at <= clock_timestamp() THEN
        RAISE EXCEPTION 'idempotency reservation is stale or invalid' USING ERRCODE = '40001';
    END IF;

    IF v_stream_id <> 'org:' || v_org_id::text
       OR p_audit->>'actor_id' <> v_actor::text
       OR p_audit->>'executing_service' <> 'saferoad-api'
       OR p_audit->>'action' <> 'report.created'
       OR p_audit->>'object_type' <> 'crash_report'
       OR p_audit->>'object_id' <> v_report_id::text
       OR p_audit->>'schema_version' <> '1'
       OR v_sequence < 1
       OR v_previous_hash !~ '^[0-9a-f]{64}$'
       OR v_event_hash !~ '^[0-9a-f]{64}$'
       OR v_changes IS NULL
       OR p_preimage IS NULL
       OR encode(digest(p_preimage, 'sha256'), 'hex') <> v_event_hash THEN
        RAISE EXCEPTION 'audit event envelope or hash invalid' USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_allocator
    FROM public.audit_stream_allocator
    WHERE stream_id = v_stream_id
    FOR UPDATE;

    IF NOT FOUND
       OR v_allocator.reserved_txid IS DISTINCT FROM txid_current()
       OR v_allocator.reserved_sequence IS DISTINCT FROM v_sequence
       OR v_allocator.reserved_previous_hash IS DISTINCT FROM v_previous_hash
       OR v_allocator.next_sequence <> v_sequence + 1
       OR current_setting('app.audit_reservation_txid', true) IS DISTINCT FROM txid_current()::text
       OR current_setting('app.audit_reservation_stream', true) IS DISTINCT FROM v_stream_id
       OR current_setting('app.audit_reservation_sequence', true) IS DISTINCT FROM v_sequence::text
       OR current_setting('app.audit_reservation_previous_hash', true) IS DISTINCT FROM v_previous_hash THEN
        RAISE EXCEPTION 'audit sequence reservation is invalid or outside its transaction' USING ERRCODE = '23514';
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = v_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_last_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
    END IF;
    IF v_sequence <> v_expected OR v_previous_hash <> v_last_hash THEN
        RAISE EXCEPTION 'audit chain predecessor or sequence mismatch' USING ERRCODE = '23514';
    END IF;

    v_snapshot := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'occurred_at', v_occurred_at,
        'reported_at', v_created_at,
        'severity', v_severity,
        'data_class', v_data_class,
        'location', CASE
            WHEN v_location IS NULL THEN NULL
            ELSE jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(ST_X(v_location), ST_Y(v_location)))
        END,
        'location_accuracy_m', v_accuracy,
        'location_source', v_location_source,
        'road_name', v_road_name,
        'casualty_assessment_status', v_casualty_status,
        'verification_status', 'unverified',
        'source_channel', 'web',
        'reporter_id', v_actor,
        'version', 1
    );

    INSERT INTO public.crash_reports (
        id, external_ref, occurred_at, reported_at, severity, data_class,
        location, location_accuracy_m, location_source, road_name,
        casualty_assessment_status, verification_status, verified_by_id,
        verified_at, verification_notes, source_channel, reporter_id,
        organisation_id, import_batch_id, version, created_at, updated_at, deleted_at
    )
    VALUES (
        v_report_id, NULL, v_occurred_at, v_created_at, v_severity, v_data_class,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_road_name,
        v_casualty_status, 'unverified', NULL, NULL, NULL, 'web',
        v_actor, v_org_id, NULL, 1, v_created_at, v_created_at, NULL
    );

    INSERT INTO public.crash_report_versions (
        id, crash_report_id, version, recorded_at, snapshot
    )
    VALUES (gen_random_uuid(), v_report_id, 1, v_created_at, v_snapshot);

    INSERT INTO public.crash_location_originals (
        crash_report_id, location, accuracy_m, source, captured_at, raw_payload
    )
    VALUES (
        v_report_id,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_created_at, p_report->'original_payload'
    );

    INSERT INTO public.audit_log (
        id, event_id, stream_id, sequence_number, actor_id, executing_service,
        action, object_type, object_id, changes, ip_address, user_agent, created_at
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_actor,
        'saferoad-api', 'report.created', 'crash_report', v_report_id,
        v_changes, NULL, NULL, v_created_at
    );

    INSERT INTO public.audit_outbox (
        id, event_id, stream_id, sequence_number, previous_hash, event_hash,
        payload, delivery_status, created_at, delivered_at, attempts
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_previous_hash,
        v_event_hash, p_audit, 'pending', v_created_at, NULL, 0
    );

    v_response := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'data_class', v_data_class,
        'verification_status', 'unverified',
        'created_at', v_created_at
    );

    UPDATE public.audit_stream_allocator
    SET reserved_txid = NULL,
        reserved_sequence = NULL,
        reserved_previous_hash = NULL,
        reserved_at = NULL,
        updated_at = clock_timestamp()
    WHERE stream_id = v_stream_id
      AND reserved_txid = txid_current()
      AND reserved_sequence = v_sequence;

    UPDATE public.idempotency_keys
    SET state = 'completed',
        response_status = 201,
        response_body = v_response,
        lease_expires_at = NULL
    WHERE id = v_idem.id;

    RETURN v_response;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.enforce_audit_log_outbox_pair()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_event_id uuid;
    v_log public.audit_log%ROWTYPE;
    v_outbox public.audit_outbox%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_event_id := OLD.event_id;
    ELSE
        v_event_id := NEW.event_id;
    END IF;

    SELECT * INTO v_log FROM public.audit_log WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing audit_log event %', v_event_id USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_outbox FROM public.audit_outbox WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing outbox event %', v_event_id USING ERRCODE = '23514';
    END IF;

    IF v_log.stream_id IS DISTINCT FROM v_outbox.stream_id
       OR v_log.sequence_number IS DISTINCT FROM v_outbox.sequence_number
       OR v_log.actor_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'actor_id', '')::uuid
       OR v_log.executing_service IS DISTINCT FROM v_outbox.payload->>'executing_service'
       OR v_log.action IS DISTINCT FROM v_outbox.payload->>'action'
       OR v_log.object_type IS DISTINCT FROM v_outbox.payload->>'object_type'
       OR v_log.object_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'object_id', '')::uuid
       OR v_log.changes IS DISTINCT FROM v_outbox.payload->'changes'
       OR v_log.created_at IS DISTINCT FROM v_outbox.created_at
       OR v_outbox.event_hash IS DISTINCT FROM v_outbox.payload->>'event_hash'
       OR v_outbox.previous_hash IS DISTINCT FROM v_outbox.payload->>'previous_hash'
       OR v_outbox.payload->>'event_id' IS DISTINCT FROM v_event_id::text
       OR v_outbox.payload->>'stream_id' IS DISTINCT FROM v_outbox.stream_id
       OR NULLIF(v_outbox.payload->>'sequence_number', '')::bigint IS DISTINCT FROM v_outbox.sequence_number THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence mismatch for event %', v_event_id USING ERRCODE = '23514';
    END IF;

    RETURN NULL;
END
$fn$;

ALTER FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.reserve_audit_sequence(text) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.enforce_audit_log_outbox_pair() OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;

REVOKE ALL ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.reserve_audit_sequence(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.enforce_audit_log_outbox_pair() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.reserve_audit_sequence(text) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) TO saferoad_app;

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_log
AFTER INSERT OR UPDATE OR DELETE ON public.audit_log
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_outbox
AFTER INSERT OR UPDATE OR DELETE ON public.audit_outbox
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_log ON public.audit_log;
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_outbox ON public.audit_outbox;
DROP FUNCTION IF EXISTS app_private.enforce_audit_log_outbox_pair();
DROP FUNCTION IF EXISTS app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea);
DROP FUNCTION IF EXISTS app_private.reserve_audit_sequence(text);
DROP FUNCTION IF EXISTS app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer);
DROP POLICY IF EXISTS organisations_writer_select ON public.organisations;
DROP POLICY IF EXISTS crash_reports_writer_select ON public.crash_reports;
DROP POLICY IF EXISTS crash_reports_writer_insert ON public.crash_reports;
DROP POLICY IF EXISTS crash_report_versions_writer_insert ON public.crash_report_versions;
DROP POLICY IF EXISTS crash_location_originals_writer_insert ON public.crash_location_originals;
DROP POLICY IF EXISTS audit_log_writer_select ON public.audit_log;
DROP POLICY IF EXISTS audit_log_writer_insert ON public.audit_log;
DROP POLICY IF EXISTS audit_outbox_writer_select ON public.audit_outbox;
DROP POLICY IF EXISTS audit_outbox_writer_insert ON public.audit_outbox;
DROP POLICY IF EXISTS audit_stream_allocator_writer_all ON public.audit_stream_allocator;
DROP POLICY IF EXISTS idempotency_keys_writer_all ON public.idempotency_keys;
REVOKE SELECT ON public.organisations, public.crash_reports, public.audit_log,
    public.audit_outbox, public.idempotency_keys, public.audit_stream_allocator
    FROM saferoad_writer_owner;
REVOKE INSERT ON public.crash_reports, public.crash_report_versions,
    public.crash_location_originals, public.audit_log, public.audit_outbox,
    public.idempotency_keys FROM saferoad_writer_owner;
REVOKE UPDATE ON public.audit_stream_allocator, public.idempotency_keys FROM saferoad_writer_owner;
"""

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0005_auth_lookup"),
    ]

    operations = [
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_txid",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_sequence",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_previous_hash",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="auditstreamallocator",
            constraint=models.CheckConstraint(
                condition=(
                    Q(reserved_txid__isnull=True, reserved_sequence__isnull=True, reserved_previous_hash__isnull=True, reserved_at__isnull=True)
                    | Q(reserved_txid__isnull=False, reserved_sequence__isnull=False, reserved_previous_hash__isnull=False, reserved_at__isnull=False)
                ),
                name="ck_audit_allocator_reservation_consistent",
            ),
        ),
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]

       OR p_owner_token IS NULL
       OR p_lease_seconds IS NULL OR p_lease_seconds < 30 OR p_lease_seconds > 600 THEN
        RAISE EXCEPTION 'invalid idempotency reservation arguments' USING ERRCODE = '22023';
    END IF;

    v_org := p_scope_id::uuid;
    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org, 'report.create') THEN
        result_state := 'denied'; response_status := NULL; response_body := NULL;
        owner_token := NULL; fencing_generation := NULL; RETURN NEXT; RETURN;
    END IF;

    INSERT INTO public.idempotency_keys (
        id, key, scope_type, scope_id, endpoint, request_hash, state,
        owner_token, fencing_generation, lease_expires_at, created_at, expires_at
    )
    VALUES (
        gen_random_uuid(), p_key, p_scope_type, p_scope_id, p_endpoint, p_request_hash,
        'in_progress', p_owner_token, 1,
        v_now + make_interval(secs => p_lease_seconds),
        v_now, v_now + interval '24 hours'
    )
    ON CONFLICT (scope_type, scope_id, endpoint, key) DO NOTHING;

    SELECT * INTO v_row
    FROM public.idempotency_keys
    WHERE scope_type = p_scope_type
      AND scope_id = p_scope_id
      AND endpoint = p_endpoint
      AND key = p_key
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'idempotency reservation could not be acquired' USING ERRCODE = '40001';
    END IF;

    IF v_row.expires_at <= v_now THEN
        UPDATE public.idempotency_keys
        SET request_hash = p_request_hash,
            state = 'in_progress',
            response_status = NULL,
            response_body = NULL,
            owner_token = p_owner_token,
            fencing_generation = fencing_generation + 1,
            lease_expires_at = v_now + make_interval(secs => p_lease_seconds),
            created_at = v_now,
            expires_at = v_now + interval '24 hours'
        WHERE id = v_row.id
        RETURNING * INTO v_row;
    ELSIF v_row.request_hash <> p_request_hash THEN
        result_state := 'conflict'; response_status := NULL; response_body := NULL;
        owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
        RETURN NEXT; RETURN;
    ELSIF v_row.state = 'completed' THEN
        result_state := 'completed'; response_status := v_row.response_status;
        response_body := v_row.response_body; owner_token := v_row.owner_token;
        fencing_generation := v_row.fencing_generation; RETURN NEXT; RETURN;
    ELSIF v_row.lease_expires_at IS NOT NULL
          AND v_row.lease_expires_at > v_now
          AND v_row.owner_token IS DISTINCT FROM p_owner_token THEN
        result_state := 'in_progress'; response_status := NULL; response_body := NULL;
        owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
        RETURN NEXT; RETURN;
    ELSE
        UPDATE public.idempotency_keys
        SET owner_token = p_owner_token,
            fencing_generation = CASE
                WHEN owner_token = p_owner_token THEN fencing_generation
                ELSE fencing_generation + 1
            END,
            lease_expires_at = v_now + make_interval(secs => p_lease_seconds)
        WHERE id = v_row.id
        RETURNING * INTO v_row;
    END IF;

    result_state := 'reserved'; response_status := NULL; response_body := NULL;
    owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.reserve_audit_sequence(p_stream_id text)
RETURNS TABLE(sequence_number bigint, previous_hash text)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_next bigint;
    v_reserved_txid bigint;
    v_reserved_sequence bigint;
    v_txid bigint := txid_current();
    v_last_sequence bigint;
    v_last_hash text;
    v_previous_hash text;
    v_expected bigint;
BEGIN
    IF app_private.current_trusted_actor_id() IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF p_stream_id !~ '^org:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' THEN
        RAISE EXCEPTION 'invalid audit stream id' USING ERRCODE = '22023';
    END IF;

    INSERT INTO public.audit_stream_allocator(stream_id, next_sequence, updated_at)
    VALUES (p_stream_id, 1, clock_timestamp())
    ON CONFLICT (stream_id) DO NOTHING;

    SELECT next_sequence, reserved_txid, reserved_sequence
    INTO v_next, v_reserved_txid, v_reserved_sequence
    FROM public.audit_stream_allocator
    WHERE stream_id = p_stream_id
    FOR UPDATE;

    IF v_reserved_txid IS NOT NULL THEN
        IF v_reserved_txid = v_txid THEN
            RAISE EXCEPTION 'audit sequence already reserved in this transaction' USING ERRCODE = '55000';
        END IF;
        IF EXISTS (
            SELECT 1 FROM public.audit_outbox
            WHERE stream_id = p_stream_id AND sequence_number = v_reserved_sequence
        ) THEN
            RAISE EXCEPTION 'stale audit reservation conflicts with an outbox event' USING ERRCODE = '23514';
        END IF;
        v_next := v_reserved_sequence;
        UPDATE public.audit_stream_allocator
        SET next_sequence = v_next,
            reserved_txid = NULL,
            reserved_sequence = NULL,
            reserved_previous_hash = NULL,
            reserved_at = NULL,
            updated_at = clock_timestamp()
        WHERE stream_id = p_stream_id;
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = p_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_previous_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
        v_previous_hash := v_last_hash;
    END IF;

    IF v_next <> v_expected THEN
        RAISE EXCEPTION 'audit allocator is not contiguous with outbox' USING ERRCODE = '23514';
    END IF;

    UPDATE public.audit_stream_allocator
    SET next_sequence = v_next + 1,
        reserved_txid = v_txid,
        reserved_sequence = v_next,
        reserved_previous_hash = v_previous_hash,
        reserved_at = clock_timestamp(),
        updated_at = clock_timestamp()
    WHERE stream_id = p_stream_id;

    PERFORM set_config('app.audit_reservation_txid', v_txid::text, true);
    PERFORM set_config('app.audit_reservation_stream', p_stream_id, true);
    PERFORM set_config('app.audit_reservation_sequence', v_next::text, true);
    PERFORM set_config('app.audit_reservation_previous_hash', v_previous_hash, true);

    sequence_number := v_next;
    previous_hash := v_previous_hash;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.commit_crash_report(
    p_report jsonb,
    p_idempotency jsonb,
    p_audit jsonb,
    p_preimage bytea
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_actor uuid := app_private.current_trusted_actor_id();
    v_report_id uuid := (p_report->>'id')::uuid;
    v_org_id uuid := (p_report->>'organisation_id')::uuid;
    v_occurred_at timestamptz := (p_report->>'occurred_at')::timestamptz;
    v_severity text := p_report->>'severity';
    v_data_class text := p_report->>'data_class';
    v_casualty_status text := p_report->>'casualty_assessment_status';
    v_location_wkt text := p_report->>'location_wkt';
    v_location geometry;
    v_accuracy numeric := NULLIF(p_report->>'location_accuracy_m', '')::numeric;
    v_location_source text := NULLIF(p_report->>'location_source', '');
    v_road_name text := NULLIF(p_report->>'road_name', '');
    v_created_at timestamptz := (p_audit->>'created_at')::timestamptz;
    v_event_id uuid := (p_audit->>'event_id')::uuid;
    v_stream_id text := p_audit->>'stream_id';
    v_sequence bigint := (p_audit->>'sequence_number')::bigint;
    v_previous_hash text := p_audit->>'previous_hash';
    v_event_hash text := p_audit->>'event_hash';
    v_changes jsonb := p_audit->'changes';
    v_idem public.idempotency_keys%ROWTYPE;
    v_allocator public.audit_stream_allocator%ROWTYPE;
    v_last_sequence bigint;
    v_last_hash text;
    v_expected bigint;
    v_snapshot jsonb;
    v_response jsonb;
    v_idem_key text := p_idempotency->>'key';
    v_request_hash text := p_idempotency->>'request_hash';
    v_owner_token uuid := (p_idempotency->>'owner_token')::uuid;
    v_fencing_generation bigint := (p_idempotency->>'fencing_generation')::bigint;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF v_data_class NOT IN ('test', 'simulated') THEN
        RAISE EXCEPTION 'real data intake is disabled in this build' USING ERRCODE = '42501';
    END IF;
    IF v_severity NOT IN ('fatal', 'serious', 'slight', 'damage') THEN
        RAISE EXCEPTION 'invalid severity' USING ERRCODE = '22023';
    END IF;
    IF v_casualty_status NOT IN ('confirmed_none', 'recorded', 'unknown', 'not_assessed') THEN
        RAISE EXCEPTION 'invalid casualty assessment status' USING ERRCODE = '22023';
    END IF;
    IF v_occurred_at IS NULL OR v_occurred_at > clock_timestamp() + interval '5 minutes' THEN
        RAISE EXCEPTION 'invalid occurred_at timestamp' USING ERRCODE = '22023';
    END IF;
    IF v_created_at IS NULL OR (extract(microseconds FROM v_created_at)::bigint % 1000) <> 0 THEN
        RAISE EXCEPTION 'created_at must have millisecond precision' USING ERRCODE = '22023';
    END IF;
    IF v_accuracy IS NOT NULL AND (v_accuracy < 0 OR v_accuracy > 999999.99) THEN
        RAISE EXCEPTION 'invalid location accuracy' USING ERRCODE = '22023';
    END IF;
    IF v_location_source IS NOT NULL AND length(v_location_source) > 32 THEN
        RAISE EXCEPTION 'location source too long' USING ERRCODE = '22023';
    END IF;
    IF v_road_name IS NOT NULL AND length(v_road_name) > 255 THEN
        RAISE EXCEPTION 'road name too long' USING ERRCODE = '22023';
    END IF;

    IF v_location_wkt IS NOT NULL THEN
        v_location := ST_GeomFromText(v_location_wkt, 4326);
        IF ST_GeometryType(v_location) <> 'ST_Point'
           OR NOT ST_IsValid(v_location)
           OR ST_X(v_location) < -180 OR ST_X(v_location) > 180
           OR ST_Y(v_location) < -90 OR ST_Y(v_location) > 90 THEN
            RAISE EXCEPTION 'invalid WGS84 point' USING ERRCODE = '22023';
        END IF;
    ELSIF v_accuracy IS NOT NULL OR v_location_source IS NOT NULL THEN
        RAISE EXCEPTION 'location metadata requires a location point' USING ERRCODE = '22023';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org_id AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org_id, 'report.create') THEN
        RAISE EXCEPTION 'report.create capability required for active organisation' USING ERRCODE = '42501';
    END IF;

    SELECT * INTO v_idem
    FROM public.idempotency_keys
    WHERE scope_type = 'organisation'
      AND scope_id = v_org_id::text
      AND endpoint = 'POST:/api/v1/reports'
      AND key = v_idem_key
    FOR UPDATE;

    IF NOT FOUND
       OR v_idem.state <> 'in_progress'
       OR v_idem.request_hash <> v_request_hash
       OR v_idem.owner_token IS DISTINCT FROM v_owner_token
       OR v_idem.fencing_generation <> v_fencing_generation
       OR v_idem.lease_expires_at IS NULL
       OR v_idem.lease_expires_at <= clock_timestamp()
       OR v_idem.expires_at <= clock_timestamp() THEN
        RAISE EXCEPTION 'idempotency reservation is stale or invalid' USING ERRCODE = '40001';
    END IF;

    IF v_stream_id <> 'org:' || v_org_id::text
       OR p_audit->>'actor_id' <> v_actor::text
       OR p_audit->>'executing_service' <> 'saferoad-api'
       OR p_audit->>'action' <> 'report.created'
       OR p_audit->>'object_type' <> 'crash_report'
       OR p_audit->>'object_id' <> v_report_id::text
       OR p_audit->>'schema_version' <> '1'
       OR v_sequence < 1
       OR v_previous_hash !~ '^[0-9a-f]{64}$'
       OR v_event_hash !~ '^[0-9a-f]{64}$'
       OR v_changes IS NULL
       OR p_preimage IS NULL
       OR encode(digest(p_preimage, 'sha256'), 'hex') <> v_event_hash THEN
        RAISE EXCEPTION 'audit event envelope or hash invalid' USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_allocator
    FROM public.audit_stream_allocator
    WHERE stream_id = v_stream_id
    FOR UPDATE;

    IF NOT FOUND
       OR v_allocator.reserved_txid IS DISTINCT FROM txid_current()
       OR v_allocator.reserved_sequence IS DISTINCT FROM v_sequence
       OR v_allocator.reserved_previous_hash IS DISTINCT FROM v_previous_hash
       OR v_allocator.next_sequence <> v_sequence + 1
       OR current_setting('app.audit_reservation_txid', true) IS DISTINCT FROM txid_current()::text
       OR current_setting('app.audit_reservation_stream', true) IS DISTINCT FROM v_stream_id
       OR current_setting('app.audit_reservation_sequence', true) IS DISTINCT FROM v_sequence::text
       OR current_setting('app.audit_reservation_previous_hash', true) IS DISTINCT FROM v_previous_hash THEN
        RAISE EXCEPTION 'audit sequence reservation is invalid or outside its transaction' USING ERRCODE = '23514';
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = v_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_last_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
    END IF;
    IF v_sequence <> v_expected OR v_previous_hash <> v_last_hash THEN
        RAISE EXCEPTION 'audit chain predecessor or sequence mismatch' USING ERRCODE = '23514';
    END IF;

    v_snapshot := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'occurred_at', v_occurred_at,
        'reported_at', v_created_at,
        'severity', v_severity,
        'data_class', v_data_class,
        'location', CASE
            WHEN v_location IS NULL THEN NULL
            ELSE jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(ST_X(v_location), ST_Y(v_location)))
        END,
        'location_accuracy_m', v_accuracy,
        'location_source', v_location_source,
        'road_name', v_road_name,
        'casualty_assessment_status', v_casualty_status,
        'verification_status', 'unverified',
        'source_channel', 'web',
        'reporter_id', v_actor,
        'version', 1
    );

    INSERT INTO public.crash_reports (
        id, external_ref, occurred_at, reported_at, severity, data_class,
        location, location_accuracy_m, location_source, road_name,
        casualty_assessment_status, verification_status, verified_by_id,
        verified_at, verification_notes, source_channel, reporter_id,
        organisation_id, import_batch_id, version, created_at, updated_at, deleted_at
    )
    VALUES (
        v_report_id, NULL, v_occurred_at, v_created_at, v_severity, v_data_class,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_road_name,
        v_casualty_status, 'unverified', NULL, NULL, NULL, 'web',
        v_actor, v_org_id, NULL, 1, v_created_at, v_created_at, NULL
    );

    INSERT INTO public.crash_report_versions (
        id, crash_report_id, version, recorded_at, snapshot
    )
    VALUES (gen_random_uuid(), v_report_id, 1, v_created_at, v_snapshot);

    INSERT INTO public.crash_location_originals (
        crash_report_id, location, accuracy_m, source, captured_at, raw_payload
    )
    VALUES (
        v_report_id,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_created_at, p_report->'original_payload'
    );

    INSERT INTO public.audit_log (
        id, event_id, stream_id, sequence_number, actor_id, executing_service,
        action, object_type, object_id, changes, ip_address, user_agent, created_at
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_actor,
        'saferoad-api', 'report.created', 'crash_report', v_report_id,
        v_changes, NULL, NULL, v_created_at
    );

    INSERT INTO public.audit_outbox (
        id, event_id, stream_id, sequence_number, previous_hash, event_hash,
        payload, delivery_status, created_at, delivered_at, attempts
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_previous_hash,
        v_event_hash, p_audit, 'pending', v_created_at, NULL, 0
    );

    v_response := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'data_class', v_data_class,
        'verification_status', 'unverified',
        'created_at', v_created_at
    );

    UPDATE public.audit_stream_allocator
    SET reserved_txid = NULL,
        reserved_sequence = NULL,
        reserved_previous_hash = NULL,
        reserved_at = NULL,
        updated_at = clock_timestamp()
    WHERE stream_id = v_stream_id
      AND reserved_txid = txid_current()
      AND reserved_sequence = v_sequence;

    UPDATE public.idempotency_keys
    SET state = 'completed',
        response_status = 201,
        response_body = v_response,
        lease_expires_at = NULL
    WHERE id = v_idem.id;

    RETURN v_response;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.enforce_audit_log_outbox_pair()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_event_id uuid;
    v_log public.audit_log%ROWTYPE;
    v_outbox public.audit_outbox%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_event_id := OLD.event_id;
    ELSE
        v_event_id := NEW.event_id;
    END IF;

    SELECT * INTO v_log FROM public.audit_log WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing audit_log event %', v_event_id USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_outbox FROM public.audit_outbox WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing outbox event %', v_event_id USING ERRCODE = '23514';
    END IF;

    IF v_log.stream_id IS DISTINCT FROM v_outbox.stream_id
       OR v_log.sequence_number IS DISTINCT FROM v_outbox.sequence_number
       OR v_log.actor_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'actor_id', '')::uuid
       OR v_log.executing_service IS DISTINCT FROM v_outbox.payload->>'executing_service'
       OR v_log.action IS DISTINCT FROM v_outbox.payload->>'action'
       OR v_log.object_type IS DISTINCT FROM v_outbox.payload->>'object_type'
       OR v_log.object_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'object_id', '')::uuid
       OR v_log.changes IS DISTINCT FROM v_outbox.payload->'changes'
       OR v_log.created_at IS DISTINCT FROM v_outbox.created_at
       OR v_outbox.event_hash IS DISTINCT FROM v_outbox.payload->>'event_hash'
       OR v_outbox.previous_hash IS DISTINCT FROM v_outbox.payload->>'previous_hash'
       OR v_outbox.payload->>'event_id' IS DISTINCT FROM v_event_id::text
       OR v_outbox.payload->>'stream_id' IS DISTINCT FROM v_outbox.stream_id
       OR NULLIF(v_outbox.payload->>'sequence_number', '')::bigint IS DISTINCT FROM v_outbox.sequence_number THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence mismatch for event %', v_event_id USING ERRCODE = '23514';
    END IF;

    RETURN NULL;
END
$fn$;

ALTER FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.reserve_audit_sequence(text) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.enforce_audit_log_outbox_pair() OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;

REVOKE ALL ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.reserve_audit_sequence(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.enforce_audit_log_outbox_pair() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.reserve_audit_sequence(text) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) TO saferoad_app;

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_log
AFTER INSERT OR UPDATE OR DELETE ON public.audit_log
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_outbox
AFTER INSERT OR UPDATE OR DELETE ON public.audit_outbox
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_log ON public.audit_log;
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_outbox ON public.audit_outbox;
DROP FUNCTION IF EXISTS app_private.enforce_audit_log_outbox_pair();
DROP FUNCTION IF EXISTS app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea);
DROP FUNCTION IF EXISTS app_private.reserve_audit_sequence(text);
DROP FUNCTION IF EXISTS app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer);
DROP POLICY IF EXISTS organisations_writer_select ON public.organisations;
DROP POLICY IF EXISTS crash_reports_writer_select ON public.crash_reports;
DROP POLICY IF EXISTS crash_reports_writer_insert ON public.crash_reports;
DROP POLICY IF EXISTS crash_report_versions_writer_insert ON public.crash_report_versions;
DROP POLICY IF EXISTS crash_location_originals_writer_insert ON public.crash_location_originals;
DROP POLICY IF EXISTS audit_log_writer_select ON public.audit_log;
DROP POLICY IF EXISTS audit_log_writer_insert ON public.audit_log;
DROP POLICY IF EXISTS audit_outbox_writer_select ON public.audit_outbox;
DROP POLICY IF EXISTS audit_outbox_writer_insert ON public.audit_outbox;
DROP POLICY IF EXISTS audit_stream_allocator_writer_all ON public.audit_stream_allocator;
DROP POLICY IF EXISTS idempotency_keys_writer_all ON public.idempotency_keys;
REVOKE SELECT ON public.organisations, public.crash_reports, public.audit_log,
    public.audit_outbox, public.idempotency_keys, public.audit_stream_allocator
    FROM saferoad_writer_owner;
REVOKE INSERT ON public.crash_reports, public.crash_report_versions,
    public.crash_location_originals, public.audit_log, public.audit_outbox,
    public.idempotency_keys FROM saferoad_writer_owner;
REVOKE UPDATE ON public.audit_stream_allocator, public.idempotency_keys FROM saferoad_writer_owner;
"""

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0005_auth_lookup"),
    ]

    operations = [
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_txid",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_sequence",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_previous_hash",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="auditstreamallocator",
            constraint=models.CheckConstraint(
                condition=(
                    Q(reserved_txid__isnull=True, reserved_sequence__isnull=True, reserved_previous_hash__isnull=True, reserved_at__isnull=True)
                    | Q(reserved_txid__isnull=False, reserved_sequence__isnull=False, reserved_previous_hash__isnull=False, reserved_at__isnull=False)
                ),
                name="ck_audit_allocator_reservation_consistent",
            ),
        ),
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]

       OR v_changes IS NULL OR jsonb_typeof(v_changes) <> 'object'
       OR p_preimage IS NULL
       OR encode(digest(p_preimage, 'sha256'), 'hex') IS DISTINCT FROM v_event_hash THEN
        RAISE EXCEPTION 'audit event envelope or hash invalid' USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_allocator
    FROM public.audit_stream_allocator
    WHERE stream_id = v_stream_id
    FOR UPDATE;

    IF NOT FOUND
       OR v_allocator.reserved_txid IS DISTINCT FROM txid_current()
       OR v_allocator.reserved_sequence IS DISTINCT FROM v_sequence
       OR v_allocator.reserved_previous_hash IS DISTINCT FROM v_previous_hash
       OR v_allocator.next_sequence <> v_sequence + 1
       OR current_setting('app.audit_reservation_txid', true) IS DISTINCT FROM txid_current()::text
       OR current_setting('app.audit_reservation_stream', true) IS DISTINCT FROM v_stream_id
       OR current_setting('app.audit_reservation_sequence', true) IS DISTINCT FROM v_sequence::text
       OR current_setting('app.audit_reservation_previous_hash', true) IS DISTINCT FROM v_previous_hash THEN
        RAISE EXCEPTION 'audit sequence reservation is invalid or outside its transaction' USING ERRCODE = '23514';
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = v_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_last_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
    END IF;
    IF v_sequence <> v_expected OR v_previous_hash <> v_last_hash THEN
        RAISE EXCEPTION 'audit chain predecessor or sequence mismatch' USING ERRCODE = '23514';
    END IF;

    v_snapshot := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'occurred_at', v_occurred_at,
        'reported_at', v_created_at,
        'severity', v_severity,
        'data_class', v_data_class,
        'location', CASE
            WHEN v_location IS NULL THEN NULL
            ELSE jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(ST_X(v_location), ST_Y(v_location)))
        END,
        'location_accuracy_m', v_accuracy,
        'location_source', v_location_source,
        'road_name', v_road_name,
        'casualty_assessment_status', v_casualty_status,
        'verification_status', 'unverified',
        'source_channel', 'web',
        'reporter_id', v_actor,
        'version', 1
    );

    INSERT INTO public.crash_reports (
        id, external_ref, occurred_at, reported_at, severity, data_class,
        location, location_accuracy_m, location_source, road_name,
        casualty_assessment_status, verification_status, verified_by_id,
        verified_at, verification_notes, source_channel, reporter_id,
        organisation_id, import_batch_id, version, created_at, updated_at, deleted_at
    )
    VALUES (
        v_report_id, NULL, v_occurred_at, v_created_at, v_severity, v_data_class,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_road_name,
        v_casualty_status, 'unverified', NULL, NULL, NULL, 'web',
        v_actor, v_org_id, NULL, 1, v_created_at, v_created_at, NULL
    );

    INSERT INTO public.crash_report_versions (
        id, crash_report_id, version, recorded_at, snapshot
    )
    VALUES (gen_random_uuid(), v_report_id, 1, v_created_at, v_snapshot);

    INSERT INTO public.crash_location_originals (
        crash_report_id, location, accuracy_m, source, captured_at, raw_payload
    )
    VALUES (
        v_report_id,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_created_at, p_report->'original_payload'
    );

    INSERT INTO public.audit_log (
        id, event_id, stream_id, sequence_number, actor_id, executing_service,
        action, object_type, object_id, changes, ip_address, user_agent, created_at
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_actor,
        'saferoad-api', 'report.created', 'crash_report', v_report_id,
        v_changes, NULL, NULL, v_created_at
    );

    INSERT INTO public.audit_outbox (
        id, event_id, stream_id, sequence_number, previous_hash, event_hash,
        payload, delivery_status, created_at, delivered_at, attempts
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_previous_hash,
        v_event_hash, p_audit, 'pending', v_created_at, NULL, 0
    );

    v_response := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'data_class', v_data_class,
        'verification_status', 'unverified',
        'created_at', v_created_at
    );

    UPDATE public.audit_stream_allocator
    SET reserved_txid = NULL,
        reserved_sequence = NULL,
        reserved_previous_hash = NULL,
        reserved_at = NULL,
        updated_at = clock_timestamp()
    WHERE stream_id = v_stream_id
      AND reserved_txid = txid_current()
      AND reserved_sequence = v_sequence;

    UPDATE public.idempotency_keys
    SET state = 'completed',
        response_status = 201,
        response_body = v_response,
        lease_expires_at = NULL
    WHERE id = v_idem.id;

    RETURN v_response;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.enforce_audit_log_outbox_pair()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_event_id uuid;
    v_log public.audit_log%ROWTYPE;
    v_outbox public.audit_outbox%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_event_id := OLD.event_id;
    ELSE
        v_event_id := NEW.event_id;
    END IF;

    SELECT * INTO v_log FROM public.audit_log WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing audit_log event %', v_event_id USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_outbox FROM public.audit_outbox WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing outbox event %', v_event_id USING ERRCODE = '23514';
    END IF;

    IF v_log.stream_id IS DISTINCT FROM v_outbox.stream_id
       OR v_log.sequence_number IS DISTINCT FROM v_outbox.sequence_number
       OR v_log.actor_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'actor_id', '')::uuid
       OR v_log.executing_service IS DISTINCT FROM v_outbox.payload->>'executing_service'
       OR v_log.action IS DISTINCT FROM v_outbox.payload->>'action'
       OR v_log.object_type IS DISTINCT FROM v_outbox.payload->>'object_type'
       OR v_log.object_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'object_id', '')::uuid
       OR v_log.changes IS DISTINCT FROM v_outbox.payload->'changes'
       OR v_log.created_at IS DISTINCT FROM v_outbox.created_at
       OR v_outbox.event_hash IS DISTINCT FROM v_outbox.payload->>'event_hash'
       OR v_outbox.previous_hash IS DISTINCT FROM v_outbox.payload->>'previous_hash'
       OR v_outbox.payload->>'event_id' IS DISTINCT FROM v_event_id::text
       OR v_outbox.payload->>'stream_id' IS DISTINCT FROM v_outbox.stream_id
       OR NULLIF(v_outbox.payload->>'sequence_number', '')::bigint IS DISTINCT FROM v_outbox.sequence_number THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence mismatch for event %', v_event_id USING ERRCODE = '23514';
    END IF;

    RETURN NULL;
END
$fn$;

ALTER FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.reserve_audit_sequence(text) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.enforce_audit_log_outbox_pair() OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;

REVOKE ALL ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.reserve_audit_sequence(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.enforce_audit_log_outbox_pair() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.reserve_audit_sequence(text) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) TO saferoad_app;

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_log
AFTER INSERT OR UPDATE OR DELETE ON public.audit_log
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_outbox
AFTER INSERT OR UPDATE OR DELETE ON public.audit_outbox
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_log ON public.audit_log;
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_outbox ON public.audit_outbox;
DROP FUNCTION IF EXISTS app_private.enforce_audit_log_outbox_pair();
DROP FUNCTION IF EXISTS app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea);
DROP FUNCTION IF EXISTS app_private.reserve_audit_sequence(text);
DROP FUNCTION IF EXISTS app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer);
DROP POLICY IF EXISTS organisations_writer_select ON public.organisations;
DROP POLICY IF EXISTS crash_reports_writer_select ON public.crash_reports;
DROP POLICY IF EXISTS crash_reports_writer_insert ON public.crash_reports;
DROP POLICY IF EXISTS crash_report_versions_writer_insert ON public.crash_report_versions;
DROP POLICY IF EXISTS crash_location_originals_writer_insert ON public.crash_location_originals;
DROP POLICY IF EXISTS audit_log_writer_select ON public.audit_log;
DROP POLICY IF EXISTS audit_log_writer_insert ON public.audit_log;
DROP POLICY IF EXISTS audit_outbox_writer_select ON public.audit_outbox;
DROP POLICY IF EXISTS audit_outbox_writer_insert ON public.audit_outbox;
DROP POLICY IF EXISTS audit_stream_allocator_writer_all ON public.audit_stream_allocator;
DROP POLICY IF EXISTS idempotency_keys_writer_all ON public.idempotency_keys;
REVOKE SELECT ON public.organisations, public.crash_reports, public.audit_log,
    public.audit_outbox, public.idempotency_keys, public.audit_stream_allocator
    FROM saferoad_writer_owner;
REVOKE INSERT ON public.crash_reports, public.crash_report_versions,
    public.crash_location_originals, public.audit_log, public.audit_outbox,
    public.idempotency_keys FROM saferoad_writer_owner;
REVOKE UPDATE ON public.audit_stream_allocator, public.idempotency_keys FROM saferoad_writer_owner;
"""

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0005_auth_lookup"),
    ]

    operations = [
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_txid",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_sequence",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_previous_hash",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="auditstreamallocator",
            constraint=models.CheckConstraint(
                condition=(
                    Q(reserved_txid__isnull=True, reserved_sequence__isnull=True, reserved_previous_hash__isnull=True, reserved_at__isnull=True)
                    | Q(reserved_txid__isnull=False, reserved_sequence__isnull=False, reserved_previous_hash__isnull=False, reserved_at__isnull=False)
                ),
                name="ck_audit_allocator_reservation_consistent",
            ),
        ),
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]

       OR p_owner_token IS NULL
       OR p_lease_seconds IS NULL OR p_lease_seconds < 30 OR p_lease_seconds > 600 THEN
        RAISE EXCEPTION 'invalid idempotency reservation arguments' USING ERRCODE = '22023';
    END IF;

    v_org := p_scope_id::uuid;
    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org, 'report.create') THEN
        result_state := 'denied'; response_status := NULL; response_body := NULL;
        owner_token := NULL; fencing_generation := NULL; RETURN NEXT; RETURN;
    END IF;

    INSERT INTO public.idempotency_keys (
        id, key, scope_type, scope_id, endpoint, request_hash, state,
        owner_token, fencing_generation, lease_expires_at, created_at, expires_at
    )
    VALUES (
        gen_random_uuid(), p_key, p_scope_type, p_scope_id, p_endpoint, p_request_hash,
        'in_progress', p_owner_token, 1,
        v_now + make_interval(secs => p_lease_seconds),
        v_now, v_now + interval '24 hours'
    )
    ON CONFLICT (scope_type, scope_id, endpoint, key) DO NOTHING;

    SELECT * INTO v_row
    FROM public.idempotency_keys
    WHERE scope_type = p_scope_type
      AND scope_id = p_scope_id
      AND endpoint = p_endpoint
      AND key = p_key
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'idempotency reservation could not be acquired' USING ERRCODE = '40001';
    END IF;

    IF v_row.expires_at <= v_now THEN
        UPDATE public.idempotency_keys
        SET request_hash = p_request_hash,
            state = 'in_progress',
            response_status = NULL,
            response_body = NULL,
            owner_token = p_owner_token,
            fencing_generation = fencing_generation + 1,
            lease_expires_at = v_now + make_interval(secs => p_lease_seconds),
            created_at = v_now,
            expires_at = v_now + interval '24 hours'
        WHERE id = v_row.id
        RETURNING * INTO v_row;
    ELSIF v_row.request_hash <> p_request_hash THEN
        result_state := 'conflict'; response_status := NULL; response_body := NULL;
        owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
        RETURN NEXT; RETURN;
    ELSIF v_row.state = 'completed' THEN
        result_state := 'completed'; response_status := v_row.response_status;
        response_body := v_row.response_body; owner_token := v_row.owner_token;
        fencing_generation := v_row.fencing_generation; RETURN NEXT; RETURN;
    ELSIF v_row.lease_expires_at IS NOT NULL
          AND v_row.lease_expires_at > v_now
          AND v_row.owner_token IS DISTINCT FROM p_owner_token THEN
        result_state := 'in_progress'; response_status := NULL; response_body := NULL;
        owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
        RETURN NEXT; RETURN;
    ELSE
        UPDATE public.idempotency_keys
        SET owner_token = p_owner_token,
            fencing_generation = CASE
                WHEN owner_token = p_owner_token THEN fencing_generation
                ELSE fencing_generation + 1
            END,
            lease_expires_at = v_now + make_interval(secs => p_lease_seconds)
        WHERE id = v_row.id
        RETURNING * INTO v_row;
    END IF;

    result_state := 'reserved'; response_status := NULL; response_body := NULL;
    owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.reserve_audit_sequence(p_stream_id text)
RETURNS TABLE(sequence_number bigint, previous_hash text)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_next bigint;
    v_reserved_txid bigint;
    v_reserved_sequence bigint;
    v_txid bigint := txid_current();
    v_last_sequence bigint;
    v_last_hash text;
    v_previous_hash text;
    v_expected bigint;
BEGIN
    IF app_private.current_trusted_actor_id() IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF p_stream_id !~ '^org:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' THEN
        RAISE EXCEPTION 'invalid audit stream id' USING ERRCODE = '22023';
    END IF;

    INSERT INTO public.audit_stream_allocator(stream_id, next_sequence, updated_at)
    VALUES (p_stream_id, 1, clock_timestamp())
    ON CONFLICT (stream_id) DO NOTHING;

    SELECT next_sequence, reserved_txid, reserved_sequence
    INTO v_next, v_reserved_txid, v_reserved_sequence
    FROM public.audit_stream_allocator
    WHERE stream_id = p_stream_id
    FOR UPDATE;

    IF v_reserved_txid IS NOT NULL THEN
        IF v_reserved_txid = v_txid THEN
            RAISE EXCEPTION 'audit sequence already reserved in this transaction' USING ERRCODE = '55000';
        END IF;
        IF EXISTS (
            SELECT 1 FROM public.audit_outbox
            WHERE stream_id = p_stream_id AND sequence_number = v_reserved_sequence
        ) THEN
            RAISE EXCEPTION 'stale audit reservation conflicts with an outbox event' USING ERRCODE = '23514';
        END IF;
        v_next := v_reserved_sequence;
        UPDATE public.audit_stream_allocator
        SET next_sequence = v_next,
            reserved_txid = NULL,
            reserved_sequence = NULL,
            reserved_previous_hash = NULL,
            reserved_at = NULL,
            updated_at = clock_timestamp()
        WHERE stream_id = p_stream_id;
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = p_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_previous_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
        v_previous_hash := v_last_hash;
    END IF;

    IF v_next <> v_expected THEN
        RAISE EXCEPTION 'audit allocator is not contiguous with outbox' USING ERRCODE = '23514';
    END IF;

    UPDATE public.audit_stream_allocator
    SET next_sequence = v_next + 1,
        reserved_txid = v_txid,
        reserved_sequence = v_next,
        reserved_previous_hash = v_previous_hash,
        reserved_at = clock_timestamp(),
        updated_at = clock_timestamp()
    WHERE stream_id = p_stream_id;

    PERFORM set_config('app.audit_reservation_txid', v_txid::text, true);
    PERFORM set_config('app.audit_reservation_stream', p_stream_id, true);
    PERFORM set_config('app.audit_reservation_sequence', v_next::text, true);
    PERFORM set_config('app.audit_reservation_previous_hash', v_previous_hash, true);

    sequence_number := v_next;
    previous_hash := v_previous_hash;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.commit_crash_report(
    p_report jsonb,
    p_idempotency jsonb,
    p_audit jsonb,
    p_preimage bytea
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_actor uuid := app_private.current_trusted_actor_id();
    v_report_id uuid := (p_report->>'id')::uuid;
    v_org_id uuid := (p_report->>'organisation_id')::uuid;
    v_occurred_at timestamptz := (p_report->>'occurred_at')::timestamptz;
    v_severity text := p_report->>'severity';
    v_data_class text := p_report->>'data_class';
    v_casualty_status text := p_report->>'casualty_assessment_status';
    v_location_wkt text := p_report->>'location_wkt';
    v_location geometry;
    v_accuracy numeric := NULLIF(p_report->>'location_accuracy_m', '')::numeric;
    v_location_source text := NULLIF(p_report->>'location_source', '');
    v_road_name text := NULLIF(p_report->>'road_name', '');
    v_created_at timestamptz := (p_audit->>'created_at')::timestamptz;
    v_event_id uuid := (p_audit->>'event_id')::uuid;
    v_stream_id text := p_audit->>'stream_id';
    v_sequence bigint := (p_audit->>'sequence_number')::bigint;
    v_previous_hash text := p_audit->>'previous_hash';
    v_event_hash text := p_audit->>'event_hash';
    v_changes jsonb := p_audit->'changes';
    v_idem public.idempotency_keys%ROWTYPE;
    v_allocator public.audit_stream_allocator%ROWTYPE;
    v_last_sequence bigint;
    v_last_hash text;
    v_expected bigint;
    v_snapshot jsonb;
    v_response jsonb;
    v_idem_key text := p_idempotency->>'key';
    v_request_hash text := p_idempotency->>'request_hash';
    v_owner_token uuid := (p_idempotency->>'owner_token')::uuid;
    v_fencing_generation bigint := (p_idempotency->>'fencing_generation')::bigint;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF v_data_class NOT IN ('test', 'simulated') THEN
        RAISE EXCEPTION 'real data intake is disabled in this build' USING ERRCODE = '42501';
    END IF;
    IF v_severity NOT IN ('fatal', 'serious', 'slight', 'damage') THEN
        RAISE EXCEPTION 'invalid severity' USING ERRCODE = '22023';
    END IF;
    IF v_casualty_status NOT IN ('confirmed_none', 'recorded', 'unknown', 'not_assessed') THEN
        RAISE EXCEPTION 'invalid casualty assessment status' USING ERRCODE = '22023';
    END IF;
    IF v_occurred_at IS NULL OR v_occurred_at > clock_timestamp() + interval '5 minutes' THEN
        RAISE EXCEPTION 'invalid occurred_at timestamp' USING ERRCODE = '22023';
    END IF;
    IF v_created_at IS NULL OR (extract(microseconds FROM v_created_at)::bigint % 1000) <> 0 THEN
        RAISE EXCEPTION 'created_at must have millisecond precision' USING ERRCODE = '22023';
    END IF;
    IF v_accuracy IS NOT NULL AND (v_accuracy < 0 OR v_accuracy > 999999.99) THEN
        RAISE EXCEPTION 'invalid location accuracy' USING ERRCODE = '22023';
    END IF;
    IF v_location_source IS NOT NULL AND length(v_location_source) > 32 THEN
        RAISE EXCEPTION 'location source too long' USING ERRCODE = '22023';
    END IF;
    IF v_road_name IS NOT NULL AND length(v_road_name) > 255 THEN
        RAISE EXCEPTION 'road name too long' USING ERRCODE = '22023';
    END IF;

    IF v_location_wkt IS NOT NULL THEN
        v_location := ST_GeomFromText(v_location_wkt, 4326);
        IF ST_GeometryType(v_location) <> 'ST_Point'
           OR NOT ST_IsValid(v_location)
           OR ST_X(v_location) < -180 OR ST_X(v_location) > 180
           OR ST_Y(v_location) < -90 OR ST_Y(v_location) > 90 THEN
            RAISE EXCEPTION 'invalid WGS84 point' USING ERRCODE = '22023';
        END IF;
    ELSIF v_accuracy IS NOT NULL OR v_location_source IS NOT NULL THEN
        RAISE EXCEPTION 'location metadata requires a location point' USING ERRCODE = '22023';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org_id AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org_id, 'report.create') THEN
        RAISE EXCEPTION 'report.create capability required for active organisation' USING ERRCODE = '42501';
    END IF;

    SELECT * INTO v_idem
    FROM public.idempotency_keys
    WHERE scope_type = 'organisation'
      AND scope_id = v_org_id::text
      AND endpoint = 'POST:/api/v1/reports'
      AND key = v_idem_key
    FOR UPDATE;

    IF NOT FOUND
       OR v_idem.state <> 'in_progress'
       OR v_idem.request_hash <> v_request_hash
       OR v_idem.owner_token IS DISTINCT FROM v_owner_token
       OR v_idem.fencing_generation <> v_fencing_generation
       OR v_idem.lease_expires_at IS NULL
       OR v_idem.lease_expires_at <= clock_timestamp()
       OR v_idem.expires_at <= clock_timestamp() THEN
        RAISE EXCEPTION 'idempotency reservation is stale or invalid' USING ERRCODE = '40001';
    END IF;

    IF v_stream_id <> 'org:' || v_org_id::text
       OR p_audit->>'actor_id' <> v_actor::text
       OR p_audit->>'executing_service' <> 'saferoad-api'
       OR p_audit->>'action' <> 'report.created'
       OR p_audit->>'object_type' <> 'crash_report'
       OR p_audit->>'object_id' <> v_report_id::text
       OR p_audit->>'schema_version' <> '1'
       OR v_sequence < 1
       OR v_previous_hash !~ '^[0-9a-f]{64}$'
       OR v_event_hash !~ '^[0-9a-f]{64}$'
       OR v_changes IS NULL
       OR p_preimage IS NULL
       OR encode(digest(p_preimage, 'sha256'), 'hex') <> v_event_hash THEN
        RAISE EXCEPTION 'audit event envelope or hash invalid' USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_allocator
    FROM public.audit_stream_allocator
    WHERE stream_id = v_stream_id
    FOR UPDATE;

    IF NOT FOUND
       OR v_allocator.reserved_txid IS DISTINCT FROM txid_current()
       OR v_allocator.reserved_sequence IS DISTINCT FROM v_sequence
       OR v_allocator.reserved_previous_hash IS DISTINCT FROM v_previous_hash
       OR v_allocator.next_sequence <> v_sequence + 1
       OR current_setting('app.audit_reservation_txid', true) IS DISTINCT FROM txid_current()::text
       OR current_setting('app.audit_reservation_stream', true) IS DISTINCT FROM v_stream_id
       OR current_setting('app.audit_reservation_sequence', true) IS DISTINCT FROM v_sequence::text
       OR current_setting('app.audit_reservation_previous_hash', true) IS DISTINCT FROM v_previous_hash THEN
        RAISE EXCEPTION 'audit sequence reservation is invalid or outside its transaction' USING ERRCODE = '23514';
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = v_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_last_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
    END IF;
    IF v_sequence <> v_expected OR v_previous_hash <> v_last_hash THEN
        RAISE EXCEPTION 'audit chain predecessor or sequence mismatch' USING ERRCODE = '23514';
    END IF;

    v_snapshot := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'occurred_at', v_occurred_at,
        'reported_at', v_created_at,
        'severity', v_severity,
        'data_class', v_data_class,
        'location', CASE
            WHEN v_location IS NULL THEN NULL
            ELSE jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(ST_X(v_location), ST_Y(v_location)))
        END,
        'location_accuracy_m', v_accuracy,
        'location_source', v_location_source,
        'road_name', v_road_name,
        'casualty_assessment_status', v_casualty_status,
        'verification_status', 'unverified',
        'source_channel', 'web',
        'reporter_id', v_actor,
        'version', 1
    );

    INSERT INTO public.crash_reports (
        id, external_ref, occurred_at, reported_at, severity, data_class,
        location, location_accuracy_m, location_source, road_name,
        casualty_assessment_status, verification_status, verified_by_id,
        verified_at, verification_notes, source_channel, reporter_id,
        organisation_id, import_batch_id, version, created_at, updated_at, deleted_at
    )
    VALUES (
        v_report_id, NULL, v_occurred_at, v_created_at, v_severity, v_data_class,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_road_name,
        v_casualty_status, 'unverified', NULL, NULL, NULL, 'web',
        v_actor, v_org_id, NULL, 1, v_created_at, v_created_at, NULL
    );

    INSERT INTO public.crash_report_versions (
        id, crash_report_id, version, recorded_at, snapshot
    )
    VALUES (gen_random_uuid(), v_report_id, 1, v_created_at, v_snapshot);

    INSERT INTO public.crash_location_originals (
        crash_report_id, location, accuracy_m, source, captured_at, raw_payload
    )
    VALUES (
        v_report_id,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_created_at, p_report->'original_payload'
    );

    INSERT INTO public.audit_log (
        id, event_id, stream_id, sequence_number, actor_id, executing_service,
        action, object_type, object_id, changes, ip_address, user_agent, created_at
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_actor,
        'saferoad-api', 'report.created', 'crash_report', v_report_id,
        v_changes, NULL, NULL, v_created_at
    );

    INSERT INTO public.audit_outbox (
        id, event_id, stream_id, sequence_number, previous_hash, event_hash,
        payload, delivery_status, created_at, delivered_at, attempts
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_previous_hash,
        v_event_hash, p_audit, 'pending', v_created_at, NULL, 0
    );

    v_response := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'data_class', v_data_class,
        'verification_status', 'unverified',
        'created_at', v_created_at
    );

    UPDATE public.audit_stream_allocator
    SET reserved_txid = NULL,
        reserved_sequence = NULL,
        reserved_previous_hash = NULL,
        reserved_at = NULL,
        updated_at = clock_timestamp()
    WHERE stream_id = v_stream_id
      AND reserved_txid = txid_current()
      AND reserved_sequence = v_sequence;

    UPDATE public.idempotency_keys
    SET state = 'completed',
        response_status = 201,
        response_body = v_response,
        lease_expires_at = NULL
    WHERE id = v_idem.id;

    RETURN v_response;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.enforce_audit_log_outbox_pair()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_event_id uuid;
    v_log public.audit_log%ROWTYPE;
    v_outbox public.audit_outbox%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_event_id := OLD.event_id;
    ELSE
        v_event_id := NEW.event_id;
    END IF;

    SELECT * INTO v_log FROM public.audit_log WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing audit_log event %', v_event_id USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_outbox FROM public.audit_outbox WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing outbox event %', v_event_id USING ERRCODE = '23514';
    END IF;

    IF v_log.stream_id IS DISTINCT FROM v_outbox.stream_id
       OR v_log.sequence_number IS DISTINCT FROM v_outbox.sequence_number
       OR v_log.actor_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'actor_id', '')::uuid
       OR v_log.executing_service IS DISTINCT FROM v_outbox.payload->>'executing_service'
       OR v_log.action IS DISTINCT FROM v_outbox.payload->>'action'
       OR v_log.object_type IS DISTINCT FROM v_outbox.payload->>'object_type'
       OR v_log.object_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'object_id', '')::uuid
       OR v_log.changes IS DISTINCT FROM v_outbox.payload->'changes'
       OR v_log.created_at IS DISTINCT FROM v_outbox.created_at
       OR v_outbox.event_hash IS DISTINCT FROM v_outbox.payload->>'event_hash'
       OR v_outbox.previous_hash IS DISTINCT FROM v_outbox.payload->>'previous_hash'
       OR v_outbox.payload->>'event_id' IS DISTINCT FROM v_event_id::text
       OR v_outbox.payload->>'stream_id' IS DISTINCT FROM v_outbox.stream_id
       OR NULLIF(v_outbox.payload->>'sequence_number', '')::bigint IS DISTINCT FROM v_outbox.sequence_number THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence mismatch for event %', v_event_id USING ERRCODE = '23514';
    END IF;

    RETURN NULL;
END
$fn$;

ALTER FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.reserve_audit_sequence(text) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.enforce_audit_log_outbox_pair() OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;

REVOKE ALL ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.reserve_audit_sequence(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.enforce_audit_log_outbox_pair() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.reserve_audit_sequence(text) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) TO saferoad_app;

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_log
AFTER INSERT OR UPDATE OR DELETE ON public.audit_log
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_outbox
AFTER INSERT OR UPDATE OR DELETE ON public.audit_outbox
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_log ON public.audit_log;
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_outbox ON public.audit_outbox;
DROP FUNCTION IF EXISTS app_private.enforce_audit_log_outbox_pair();
DROP FUNCTION IF EXISTS app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea);
DROP FUNCTION IF EXISTS app_private.reserve_audit_sequence(text);
DROP FUNCTION IF EXISTS app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer);
DROP POLICY IF EXISTS organisations_writer_select ON public.organisations;
DROP POLICY IF EXISTS crash_reports_writer_select ON public.crash_reports;
DROP POLICY IF EXISTS crash_reports_writer_insert ON public.crash_reports;
DROP POLICY IF EXISTS crash_report_versions_writer_insert ON public.crash_report_versions;
DROP POLICY IF EXISTS crash_location_originals_writer_insert ON public.crash_location_originals;
DROP POLICY IF EXISTS audit_log_writer_select ON public.audit_log;
DROP POLICY IF EXISTS audit_log_writer_insert ON public.audit_log;
DROP POLICY IF EXISTS audit_outbox_writer_select ON public.audit_outbox;
DROP POLICY IF EXISTS audit_outbox_writer_insert ON public.audit_outbox;
DROP POLICY IF EXISTS audit_stream_allocator_writer_all ON public.audit_stream_allocator;
DROP POLICY IF EXISTS idempotency_keys_writer_all ON public.idempotency_keys;
REVOKE SELECT ON public.organisations, public.crash_reports, public.audit_log,
    public.audit_outbox, public.idempotency_keys, public.audit_stream_allocator
    FROM saferoad_writer_owner;
REVOKE INSERT ON public.crash_reports, public.crash_report_versions,
    public.crash_location_originals, public.audit_log, public.audit_outbox,
    public.idempotency_keys FROM saferoad_writer_owner;
REVOKE UPDATE ON public.audit_stream_allocator, public.idempotency_keys FROM saferoad_writer_owner;
"""

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0005_auth_lookup"),
    ]

    operations = [
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_txid",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_sequence",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_previous_hash",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="auditstreamallocator",
            constraint=models.CheckConstraint(
                condition=(
                    Q(reserved_txid__isnull=True, reserved_sequence__isnull=True, reserved_previous_hash__isnull=True, reserved_at__isnull=True)
                    | Q(reserved_txid__isnull=False, reserved_sequence__isnull=False, reserved_previous_hash__isnull=False, reserved_at__isnull=False)
                ),
                name="ck_audit_allocator_reservation_consistent",
            ),
        ),
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]
 THEN
        RAISE EXCEPTION 'invalid audit stream id' USING ERRCODE = '22023';
    END IF;

    INSERT INTO public.audit_stream_allocator(stream_id, next_sequence, updated_at)
    VALUES (p_stream_id, 1, clock_timestamp())
    ON CONFLICT (stream_id) DO NOTHING;

    SELECT next_sequence, reserved_txid, reserved_sequence
    INTO v_next, v_reserved_txid, v_reserved_sequence
    FROM public.audit_stream_allocator
    WHERE stream_id = p_stream_id
    FOR UPDATE;

    IF v_reserved_txid IS NOT NULL THEN
        IF v_reserved_txid = v_txid THEN
            RAISE EXCEPTION 'audit sequence already reserved in this transaction' USING ERRCODE = '55000';
        END IF;
        IF EXISTS (
            SELECT 1 FROM public.audit_outbox
            WHERE stream_id = p_stream_id AND sequence_number = v_reserved_sequence
        ) THEN
            RAISE EXCEPTION 'stale audit reservation conflicts with an outbox event' USING ERRCODE = '23514';
        END IF;
        v_next := v_reserved_sequence;
        UPDATE public.audit_stream_allocator
        SET next_sequence = v_next,
            reserved_txid = NULL,
            reserved_sequence = NULL,
            reserved_previous_hash = NULL,
            reserved_at = NULL,
            updated_at = clock_timestamp()
        WHERE stream_id = p_stream_id;
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = p_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_previous_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
        v_previous_hash := v_last_hash;
    END IF;

    IF v_next <> v_expected THEN
        RAISE EXCEPTION 'audit allocator is not contiguous with outbox' USING ERRCODE = '23514';
    END IF;

    UPDATE public.audit_stream_allocator
    SET next_sequence = v_next + 1,
        reserved_txid = v_txid,
        reserved_sequence = v_next,
        reserved_previous_hash = v_previous_hash,
        reserved_at = clock_timestamp(),
        updated_at = clock_timestamp()
    WHERE stream_id = p_stream_id;

    PERFORM set_config('app.audit_reservation_txid', v_txid::text, true);
    PERFORM set_config('app.audit_reservation_stream', p_stream_id, true);
    PERFORM set_config('app.audit_reservation_sequence', v_next::text, true);
    PERFORM set_config('app.audit_reservation_previous_hash', v_previous_hash, true);

    sequence_number := v_next;
    previous_hash := v_previous_hash;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.commit_crash_report(
    p_report jsonb,
    p_idempotency jsonb,
    p_audit jsonb,
    p_preimage bytea
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_actor uuid := app_private.current_trusted_actor_id();
    v_report_id uuid := (p_report->>'id')::uuid;
    v_org_id uuid := (p_report->>'organisation_id')::uuid;
    v_occurred_at timestamptz := (p_report->>'occurred_at')::timestamptz;
    v_severity text := p_report->>'severity';
    v_data_class text := p_report->>'data_class';
    v_casualty_status text := p_report->>'casualty_assessment_status';
    v_location_wkt text := p_report->>'location_wkt';
    v_location geometry;
    v_accuracy numeric := NULLIF(p_report->>'location_accuracy_m', '')::numeric;
    v_location_source text := NULLIF(p_report->>'location_source', '');
    v_road_name text := NULLIF(p_report->>'road_name', '');
    v_created_at timestamptz := (p_audit->>'created_at')::timestamptz;
    v_event_id uuid := (p_audit->>'event_id')::uuid;
    v_stream_id text := p_audit->>'stream_id';
    v_sequence bigint := (p_audit->>'sequence_number')::bigint;
    v_previous_hash text := p_audit->>'previous_hash';
    v_event_hash text := p_audit->>'event_hash';
    v_changes jsonb := p_audit->'changes';
    v_idem public.idempotency_keys%ROWTYPE;
    v_allocator public.audit_stream_allocator%ROWTYPE;
    v_last_sequence bigint;
    v_last_hash text;
    v_expected bigint;
    v_snapshot jsonb;
    v_response jsonb;
    v_idem_key text := p_idempotency->>'key';
    v_request_hash text := p_idempotency->>'request_hash';
    v_owner_token uuid := (p_idempotency->>'owner_token')::uuid;
    v_fencing_generation bigint := (p_idempotency->>'fencing_generation')::bigint;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF v_data_class NOT IN ('test', 'simulated') THEN
        RAISE EXCEPTION 'real data intake is disabled in this build' USING ERRCODE = '42501';
    END IF;
    IF v_severity NOT IN ('fatal', 'serious', 'slight', 'damage') THEN
        RAISE EXCEPTION 'invalid severity' USING ERRCODE = '22023';
    END IF;
    IF v_casualty_status NOT IN ('confirmed_none', 'recorded', 'unknown', 'not_assessed') THEN
        RAISE EXCEPTION 'invalid casualty assessment status' USING ERRCODE = '22023';
    END IF;
    IF v_occurred_at IS NULL OR v_occurred_at > clock_timestamp() + interval '5 minutes' THEN
        RAISE EXCEPTION 'invalid occurred_at timestamp' USING ERRCODE = '22023';
    END IF;
    IF v_created_at IS NULL OR (extract(microseconds FROM v_created_at)::bigint % 1000) <> 0 THEN
        RAISE EXCEPTION 'created_at must have millisecond precision' USING ERRCODE = '22023';
    END IF;
    IF v_accuracy IS NOT NULL AND (v_accuracy < 0 OR v_accuracy > 999999.99) THEN
        RAISE EXCEPTION 'invalid location accuracy' USING ERRCODE = '22023';
    END IF;
    IF v_location_source IS NOT NULL AND length(v_location_source) > 32 THEN
        RAISE EXCEPTION 'location source too long' USING ERRCODE = '22023';
    END IF;
    IF v_road_name IS NOT NULL AND length(v_road_name) > 255 THEN
        RAISE EXCEPTION 'road name too long' USING ERRCODE = '22023';
    END IF;

    IF v_location_wkt IS NOT NULL THEN
        v_location := ST_GeomFromText(v_location_wkt, 4326);
        IF ST_GeometryType(v_location) <> 'ST_Point'
           OR NOT ST_IsValid(v_location)
           OR ST_X(v_location) < -180 OR ST_X(v_location) > 180
           OR ST_Y(v_location) < -90 OR ST_Y(v_location) > 90 THEN
            RAISE EXCEPTION 'invalid WGS84 point' USING ERRCODE = '22023';
        END IF;
    ELSIF v_accuracy IS NOT NULL OR v_location_source IS NOT NULL THEN
        RAISE EXCEPTION 'location metadata requires a location point' USING ERRCODE = '22023';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org_id AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org_id, 'report.create') THEN
        RAISE EXCEPTION 'report.create capability required for active organisation' USING ERRCODE = '42501';
    END IF;

    SELECT * INTO v_idem
    FROM public.idempotency_keys
    WHERE scope_type = 'organisation'
      AND scope_id = v_org_id::text
      AND endpoint = 'POST:/api/v1/reports'
      AND key = v_idem_key
    FOR UPDATE;

    IF NOT FOUND
       OR v_idem.state <> 'in_progress'
       OR v_idem.request_hash <> v_request_hash
       OR v_idem.owner_token IS DISTINCT FROM v_owner_token
       OR v_idem.fencing_generation <> v_fencing_generation
       OR v_idem.lease_expires_at IS NULL
       OR v_idem.lease_expires_at <= clock_timestamp()
       OR v_idem.expires_at <= clock_timestamp() THEN
        RAISE EXCEPTION 'idempotency reservation is stale or invalid' USING ERRCODE = '40001';
    END IF;

    IF v_stream_id <> 'org:' || v_org_id::text
       OR p_audit->>'actor_id' <> v_actor::text
       OR p_audit->>'executing_service' <> 'saferoad-api'
       OR p_audit->>'action' <> 'report.created'
       OR p_audit->>'object_type' <> 'crash_report'
       OR p_audit->>'object_id' <> v_report_id::text
       OR p_audit->>'schema_version' <> '1'
       OR v_sequence < 1
       OR v_previous_hash !~ '^[0-9a-f]{64}$'
       OR v_event_hash !~ '^[0-9a-f]{64}$'
       OR v_changes IS NULL
       OR p_preimage IS NULL
       OR encode(digest(p_preimage, 'sha256'), 'hex') <> v_event_hash THEN
        RAISE EXCEPTION 'audit event envelope or hash invalid' USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_allocator
    FROM public.audit_stream_allocator
    WHERE stream_id = v_stream_id
    FOR UPDATE;

    IF NOT FOUND
       OR v_allocator.reserved_txid IS DISTINCT FROM txid_current()
       OR v_allocator.reserved_sequence IS DISTINCT FROM v_sequence
       OR v_allocator.reserved_previous_hash IS DISTINCT FROM v_previous_hash
       OR v_allocator.next_sequence <> v_sequence + 1
       OR current_setting('app.audit_reservation_txid', true) IS DISTINCT FROM txid_current()::text
       OR current_setting('app.audit_reservation_stream', true) IS DISTINCT FROM v_stream_id
       OR current_setting('app.audit_reservation_sequence', true) IS DISTINCT FROM v_sequence::text
       OR current_setting('app.audit_reservation_previous_hash', true) IS DISTINCT FROM v_previous_hash THEN
        RAISE EXCEPTION 'audit sequence reservation is invalid or outside its transaction' USING ERRCODE = '23514';
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = v_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_last_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
    END IF;
    IF v_sequence <> v_expected OR v_previous_hash <> v_last_hash THEN
        RAISE EXCEPTION 'audit chain predecessor or sequence mismatch' USING ERRCODE = '23514';
    END IF;

    v_snapshot := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'occurred_at', v_occurred_at,
        'reported_at', v_created_at,
        'severity', v_severity,
        'data_class', v_data_class,
        'location', CASE
            WHEN v_location IS NULL THEN NULL
            ELSE jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(ST_X(v_location), ST_Y(v_location)))
        END,
        'location_accuracy_m', v_accuracy,
        'location_source', v_location_source,
        'road_name', v_road_name,
        'casualty_assessment_status', v_casualty_status,
        'verification_status', 'unverified',
        'source_channel', 'web',
        'reporter_id', v_actor,
        'version', 1
    );

    INSERT INTO public.crash_reports (
        id, external_ref, occurred_at, reported_at, severity, data_class,
        location, location_accuracy_m, location_source, road_name,
        casualty_assessment_status, verification_status, verified_by_id,
        verified_at, verification_notes, source_channel, reporter_id,
        organisation_id, import_batch_id, version, created_at, updated_at, deleted_at
    )
    VALUES (
        v_report_id, NULL, v_occurred_at, v_created_at, v_severity, v_data_class,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_road_name,
        v_casualty_status, 'unverified', NULL, NULL, NULL, 'web',
        v_actor, v_org_id, NULL, 1, v_created_at, v_created_at, NULL
    );

    INSERT INTO public.crash_report_versions (
        id, crash_report_id, version, recorded_at, snapshot
    )
    VALUES (gen_random_uuid(), v_report_id, 1, v_created_at, v_snapshot);

    INSERT INTO public.crash_location_originals (
        crash_report_id, location, accuracy_m, source, captured_at, raw_payload
    )
    VALUES (
        v_report_id,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_created_at, p_report->'original_payload'
    );

    INSERT INTO public.audit_log (
        id, event_id, stream_id, sequence_number, actor_id, executing_service,
        action, object_type, object_id, changes, ip_address, user_agent, created_at
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_actor,
        'saferoad-api', 'report.created', 'crash_report', v_report_id,
        v_changes, NULL, NULL, v_created_at
    );

    INSERT INTO public.audit_outbox (
        id, event_id, stream_id, sequence_number, previous_hash, event_hash,
        payload, delivery_status, created_at, delivered_at, attempts
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_previous_hash,
        v_event_hash, p_audit, 'pending', v_created_at, NULL, 0
    );

    v_response := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'data_class', v_data_class,
        'verification_status', 'unverified',
        'created_at', v_created_at
    );

    UPDATE public.audit_stream_allocator
    SET reserved_txid = NULL,
        reserved_sequence = NULL,
        reserved_previous_hash = NULL,
        reserved_at = NULL,
        updated_at = clock_timestamp()
    WHERE stream_id = v_stream_id
      AND reserved_txid = txid_current()
      AND reserved_sequence = v_sequence;

    UPDATE public.idempotency_keys
    SET state = 'completed',
        response_status = 201,
        response_body = v_response,
        lease_expires_at = NULL
    WHERE id = v_idem.id;

    RETURN v_response;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.enforce_audit_log_outbox_pair()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_event_id uuid;
    v_log public.audit_log%ROWTYPE;
    v_outbox public.audit_outbox%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_event_id := OLD.event_id;
    ELSE
        v_event_id := NEW.event_id;
    END IF;

    SELECT * INTO v_log FROM public.audit_log WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing audit_log event %', v_event_id USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_outbox FROM public.audit_outbox WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing outbox event %', v_event_id USING ERRCODE = '23514';
    END IF;

    IF v_log.stream_id IS DISTINCT FROM v_outbox.stream_id
       OR v_log.sequence_number IS DISTINCT FROM v_outbox.sequence_number
       OR v_log.actor_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'actor_id', '')::uuid
       OR v_log.executing_service IS DISTINCT FROM v_outbox.payload->>'executing_service'
       OR v_log.action IS DISTINCT FROM v_outbox.payload->>'action'
       OR v_log.object_type IS DISTINCT FROM v_outbox.payload->>'object_type'
       OR v_log.object_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'object_id', '')::uuid
       OR v_log.changes IS DISTINCT FROM v_outbox.payload->'changes'
       OR v_log.created_at IS DISTINCT FROM v_outbox.created_at
       OR v_outbox.event_hash IS DISTINCT FROM v_outbox.payload->>'event_hash'
       OR v_outbox.previous_hash IS DISTINCT FROM v_outbox.payload->>'previous_hash'
       OR v_outbox.payload->>'event_id' IS DISTINCT FROM v_event_id::text
       OR v_outbox.payload->>'stream_id' IS DISTINCT FROM v_outbox.stream_id
       OR NULLIF(v_outbox.payload->>'sequence_number', '')::bigint IS DISTINCT FROM v_outbox.sequence_number THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence mismatch for event %', v_event_id USING ERRCODE = '23514';
    END IF;

    RETURN NULL;
END
$fn$;

ALTER FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.reserve_audit_sequence(text) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.enforce_audit_log_outbox_pair() OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;

REVOKE ALL ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.reserve_audit_sequence(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.enforce_audit_log_outbox_pair() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.reserve_audit_sequence(text) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) TO saferoad_app;

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_log
AFTER INSERT OR UPDATE OR DELETE ON public.audit_log
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_outbox
AFTER INSERT OR UPDATE OR DELETE ON public.audit_outbox
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_log ON public.audit_log;
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_outbox ON public.audit_outbox;
DROP FUNCTION IF EXISTS app_private.enforce_audit_log_outbox_pair();
DROP FUNCTION IF EXISTS app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea);
DROP FUNCTION IF EXISTS app_private.reserve_audit_sequence(text);
DROP FUNCTION IF EXISTS app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer);
DROP POLICY IF EXISTS organisations_writer_select ON public.organisations;
DROP POLICY IF EXISTS crash_reports_writer_select ON public.crash_reports;
DROP POLICY IF EXISTS crash_reports_writer_insert ON public.crash_reports;
DROP POLICY IF EXISTS crash_report_versions_writer_insert ON public.crash_report_versions;
DROP POLICY IF EXISTS crash_location_originals_writer_insert ON public.crash_location_originals;
DROP POLICY IF EXISTS audit_log_writer_select ON public.audit_log;
DROP POLICY IF EXISTS audit_log_writer_insert ON public.audit_log;
DROP POLICY IF EXISTS audit_outbox_writer_select ON public.audit_outbox;
DROP POLICY IF EXISTS audit_outbox_writer_insert ON public.audit_outbox;
DROP POLICY IF EXISTS audit_stream_allocator_writer_all ON public.audit_stream_allocator;
DROP POLICY IF EXISTS idempotency_keys_writer_all ON public.idempotency_keys;
REVOKE SELECT ON public.organisations, public.crash_reports, public.audit_log,
    public.audit_outbox, public.idempotency_keys, public.audit_stream_allocator
    FROM saferoad_writer_owner;
REVOKE INSERT ON public.crash_reports, public.crash_report_versions,
    public.crash_location_originals, public.audit_log, public.audit_outbox,
    public.idempotency_keys FROM saferoad_writer_owner;
REVOKE UPDATE ON public.audit_stream_allocator, public.idempotency_keys FROM saferoad_writer_owner;
"""

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0005_auth_lookup"),
    ]

    operations = [
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_txid",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_sequence",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_previous_hash",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="auditstreamallocator",
            constraint=models.CheckConstraint(
                condition=(
                    Q(reserved_txid__isnull=True, reserved_sequence__isnull=True, reserved_previous_hash__isnull=True, reserved_at__isnull=True)
                    | Q(reserved_txid__isnull=False, reserved_sequence__isnull=False, reserved_previous_hash__isnull=False, reserved_at__isnull=False)
                ),
                name="ck_audit_allocator_reservation_consistent",
            ),
        ),
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]

       OR p_owner_token IS NULL
       OR p_lease_seconds IS NULL OR p_lease_seconds < 30 OR p_lease_seconds > 600 THEN
        RAISE EXCEPTION 'invalid idempotency reservation arguments' USING ERRCODE = '22023';
    END IF;

    v_org := p_scope_id::uuid;
    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org, 'report.create') THEN
        result_state := 'denied'; response_status := NULL; response_body := NULL;
        owner_token := NULL; fencing_generation := NULL; RETURN NEXT; RETURN;
    END IF;

    INSERT INTO public.idempotency_keys (
        id, key, scope_type, scope_id, endpoint, request_hash, state,
        owner_token, fencing_generation, lease_expires_at, created_at, expires_at
    )
    VALUES (
        gen_random_uuid(), p_key, p_scope_type, p_scope_id, p_endpoint, p_request_hash,
        'in_progress', p_owner_token, 1,
        v_now + make_interval(secs => p_lease_seconds),
        v_now, v_now + interval '24 hours'
    )
    ON CONFLICT (scope_type, scope_id, endpoint, key) DO NOTHING;

    SELECT * INTO v_row
    FROM public.idempotency_keys
    WHERE scope_type = p_scope_type
      AND scope_id = p_scope_id
      AND endpoint = p_endpoint
      AND key = p_key
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'idempotency reservation could not be acquired' USING ERRCODE = '40001';
    END IF;

    IF v_row.expires_at <= v_now THEN
        UPDATE public.idempotency_keys
        SET request_hash = p_request_hash,
            state = 'in_progress',
            response_status = NULL,
            response_body = NULL,
            owner_token = p_owner_token,
            fencing_generation = fencing_generation + 1,
            lease_expires_at = v_now + make_interval(secs => p_lease_seconds),
            created_at = v_now,
            expires_at = v_now + interval '24 hours'
        WHERE id = v_row.id
        RETURNING * INTO v_row;
    ELSIF v_row.request_hash <> p_request_hash THEN
        result_state := 'conflict'; response_status := NULL; response_body := NULL;
        owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
        RETURN NEXT; RETURN;
    ELSIF v_row.state = 'completed' THEN
        result_state := 'completed'; response_status := v_row.response_status;
        response_body := v_row.response_body; owner_token := v_row.owner_token;
        fencing_generation := v_row.fencing_generation; RETURN NEXT; RETURN;
    ELSIF v_row.lease_expires_at IS NOT NULL
          AND v_row.lease_expires_at > v_now
          AND v_row.owner_token IS DISTINCT FROM p_owner_token THEN
        result_state := 'in_progress'; response_status := NULL; response_body := NULL;
        owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
        RETURN NEXT; RETURN;
    ELSE
        UPDATE public.idempotency_keys
        SET owner_token = p_owner_token,
            fencing_generation = CASE
                WHEN owner_token = p_owner_token THEN fencing_generation
                ELSE fencing_generation + 1
            END,
            lease_expires_at = v_now + make_interval(secs => p_lease_seconds)
        WHERE id = v_row.id
        RETURNING * INTO v_row;
    END IF;

    result_state := 'reserved'; response_status := NULL; response_body := NULL;
    owner_token := v_row.owner_token; fencing_generation := v_row.fencing_generation;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.reserve_audit_sequence(p_stream_id text)
RETURNS TABLE(sequence_number bigint, previous_hash text)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_next bigint;
    v_reserved_txid bigint;
    v_reserved_sequence bigint;
    v_txid bigint := txid_current();
    v_last_sequence bigint;
    v_last_hash text;
    v_previous_hash text;
    v_expected bigint;
BEGIN
    IF app_private.current_trusted_actor_id() IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF p_stream_id !~ '^org:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' THEN
        RAISE EXCEPTION 'invalid audit stream id' USING ERRCODE = '22023';
    END IF;

    INSERT INTO public.audit_stream_allocator(stream_id, next_sequence, updated_at)
    VALUES (p_stream_id, 1, clock_timestamp())
    ON CONFLICT (stream_id) DO NOTHING;

    SELECT next_sequence, reserved_txid, reserved_sequence
    INTO v_next, v_reserved_txid, v_reserved_sequence
    FROM public.audit_stream_allocator
    WHERE stream_id = p_stream_id
    FOR UPDATE;

    IF v_reserved_txid IS NOT NULL THEN
        IF v_reserved_txid = v_txid THEN
            RAISE EXCEPTION 'audit sequence already reserved in this transaction' USING ERRCODE = '55000';
        END IF;
        IF EXISTS (
            SELECT 1 FROM public.audit_outbox
            WHERE stream_id = p_stream_id AND sequence_number = v_reserved_sequence
        ) THEN
            RAISE EXCEPTION 'stale audit reservation conflicts with an outbox event' USING ERRCODE = '23514';
        END IF;
        v_next := v_reserved_sequence;
        UPDATE public.audit_stream_allocator
        SET next_sequence = v_next,
            reserved_txid = NULL,
            reserved_sequence = NULL,
            reserved_previous_hash = NULL,
            reserved_at = NULL,
            updated_at = clock_timestamp()
        WHERE stream_id = p_stream_id;
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = p_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_previous_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
        v_previous_hash := v_last_hash;
    END IF;

    IF v_next <> v_expected THEN
        RAISE EXCEPTION 'audit allocator is not contiguous with outbox' USING ERRCODE = '23514';
    END IF;

    UPDATE public.audit_stream_allocator
    SET next_sequence = v_next + 1,
        reserved_txid = v_txid,
        reserved_sequence = v_next,
        reserved_previous_hash = v_previous_hash,
        reserved_at = clock_timestamp(),
        updated_at = clock_timestamp()
    WHERE stream_id = p_stream_id;

    PERFORM set_config('app.audit_reservation_txid', v_txid::text, true);
    PERFORM set_config('app.audit_reservation_stream', p_stream_id, true);
    PERFORM set_config('app.audit_reservation_sequence', v_next::text, true);
    PERFORM set_config('app.audit_reservation_previous_hash', v_previous_hash, true);

    sequence_number := v_next;
    previous_hash := v_previous_hash;
    RETURN NEXT;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.commit_crash_report(
    p_report jsonb,
    p_idempotency jsonb,
    p_audit jsonb,
    p_preimage bytea
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_actor uuid := app_private.current_trusted_actor_id();
    v_report_id uuid := (p_report->>'id')::uuid;
    v_org_id uuid := (p_report->>'organisation_id')::uuid;
    v_occurred_at timestamptz := (p_report->>'occurred_at')::timestamptz;
    v_severity text := p_report->>'severity';
    v_data_class text := p_report->>'data_class';
    v_casualty_status text := p_report->>'casualty_assessment_status';
    v_location_wkt text := p_report->>'location_wkt';
    v_location geometry;
    v_accuracy numeric := NULLIF(p_report->>'location_accuracy_m', '')::numeric;
    v_location_source text := NULLIF(p_report->>'location_source', '');
    v_road_name text := NULLIF(p_report->>'road_name', '');
    v_created_at timestamptz := (p_audit->>'created_at')::timestamptz;
    v_event_id uuid := (p_audit->>'event_id')::uuid;
    v_stream_id text := p_audit->>'stream_id';
    v_sequence bigint := (p_audit->>'sequence_number')::bigint;
    v_previous_hash text := p_audit->>'previous_hash';
    v_event_hash text := p_audit->>'event_hash';
    v_changes jsonb := p_audit->'changes';
    v_idem public.idempotency_keys%ROWTYPE;
    v_allocator public.audit_stream_allocator%ROWTYPE;
    v_last_sequence bigint;
    v_last_hash text;
    v_expected bigint;
    v_snapshot jsonb;
    v_response jsonb;
    v_idem_key text := p_idempotency->>'key';
    v_request_hash text := p_idempotency->>'request_hash';
    v_owner_token uuid := (p_idempotency->>'owner_token')::uuid;
    v_fencing_generation bigint := (p_idempotency->>'fencing_generation')::bigint;
BEGIN
    IF v_actor IS NULL THEN
        RAISE EXCEPTION 'trusted actor context required' USING ERRCODE = '42501';
    END IF;
    IF v_data_class NOT IN ('test', 'simulated') THEN
        RAISE EXCEPTION 'real data intake is disabled in this build' USING ERRCODE = '42501';
    END IF;
    IF v_severity NOT IN ('fatal', 'serious', 'slight', 'damage') THEN
        RAISE EXCEPTION 'invalid severity' USING ERRCODE = '22023';
    END IF;
    IF v_casualty_status NOT IN ('confirmed_none', 'recorded', 'unknown', 'not_assessed') THEN
        RAISE EXCEPTION 'invalid casualty assessment status' USING ERRCODE = '22023';
    END IF;
    IF v_occurred_at IS NULL OR v_occurred_at > clock_timestamp() + interval '5 minutes' THEN
        RAISE EXCEPTION 'invalid occurred_at timestamp' USING ERRCODE = '22023';
    END IF;
    IF v_created_at IS NULL OR (extract(microseconds FROM v_created_at)::bigint % 1000) <> 0 THEN
        RAISE EXCEPTION 'created_at must have millisecond precision' USING ERRCODE = '22023';
    END IF;
    IF v_accuracy IS NOT NULL AND (v_accuracy < 0 OR v_accuracy > 999999.99) THEN
        RAISE EXCEPTION 'invalid location accuracy' USING ERRCODE = '22023';
    END IF;
    IF v_location_source IS NOT NULL AND length(v_location_source) > 32 THEN
        RAISE EXCEPTION 'location source too long' USING ERRCODE = '22023';
    END IF;
    IF v_road_name IS NOT NULL AND length(v_road_name) > 255 THEN
        RAISE EXCEPTION 'road name too long' USING ERRCODE = '22023';
    END IF;

    IF v_location_wkt IS NOT NULL THEN
        v_location := ST_GeomFromText(v_location_wkt, 4326);
        IF ST_GeometryType(v_location) <> 'ST_Point'
           OR NOT ST_IsValid(v_location)
           OR ST_X(v_location) < -180 OR ST_X(v_location) > 180
           OR ST_Y(v_location) < -90 OR ST_Y(v_location) > 90 THEN
            RAISE EXCEPTION 'invalid WGS84 point' USING ERRCODE = '22023';
        END IF;
    ELSIF v_accuracy IS NOT NULL OR v_location_source IS NOT NULL THEN
        RAISE EXCEPTION 'location metadata requires a location point' USING ERRCODE = '22023';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.organisations o
        WHERE o.id = v_org_id AND o.is_active = true
    ) OR NOT app_private.actor_has_org_capability(v_org_id, 'report.create') THEN
        RAISE EXCEPTION 'report.create capability required for active organisation' USING ERRCODE = '42501';
    END IF;

    SELECT * INTO v_idem
    FROM public.idempotency_keys
    WHERE scope_type = 'organisation'
      AND scope_id = v_org_id::text
      AND endpoint = 'POST:/api/v1/reports'
      AND key = v_idem_key
    FOR UPDATE;

    IF NOT FOUND
       OR v_idem.state <> 'in_progress'
       OR v_idem.request_hash <> v_request_hash
       OR v_idem.owner_token IS DISTINCT FROM v_owner_token
       OR v_idem.fencing_generation <> v_fencing_generation
       OR v_idem.lease_expires_at IS NULL
       OR v_idem.lease_expires_at <= clock_timestamp()
       OR v_idem.expires_at <= clock_timestamp() THEN
        RAISE EXCEPTION 'idempotency reservation is stale or invalid' USING ERRCODE = '40001';
    END IF;

    IF v_stream_id <> 'org:' || v_org_id::text
       OR p_audit->>'actor_id' <> v_actor::text
       OR p_audit->>'executing_service' <> 'saferoad-api'
       OR p_audit->>'action' <> 'report.created'
       OR p_audit->>'object_type' <> 'crash_report'
       OR p_audit->>'object_id' <> v_report_id::text
       OR p_audit->>'schema_version' <> '1'
       OR v_sequence < 1
       OR v_previous_hash !~ '^[0-9a-f]{64}$'
       OR v_event_hash !~ '^[0-9a-f]{64}$'
       OR v_changes IS NULL
       OR p_preimage IS NULL
       OR encode(digest(p_preimage, 'sha256'), 'hex') <> v_event_hash THEN
        RAISE EXCEPTION 'audit event envelope or hash invalid' USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_allocator
    FROM public.audit_stream_allocator
    WHERE stream_id = v_stream_id
    FOR UPDATE;

    IF NOT FOUND
       OR v_allocator.reserved_txid IS DISTINCT FROM txid_current()
       OR v_allocator.reserved_sequence IS DISTINCT FROM v_sequence
       OR v_allocator.reserved_previous_hash IS DISTINCT FROM v_previous_hash
       OR v_allocator.next_sequence <> v_sequence + 1
       OR current_setting('app.audit_reservation_txid', true) IS DISTINCT FROM txid_current()::text
       OR current_setting('app.audit_reservation_stream', true) IS DISTINCT FROM v_stream_id
       OR current_setting('app.audit_reservation_sequence', true) IS DISTINCT FROM v_sequence::text
       OR current_setting('app.audit_reservation_previous_hash', true) IS DISTINCT FROM v_previous_hash THEN
        RAISE EXCEPTION 'audit sequence reservation is invalid or outside its transaction' USING ERRCODE = '23514';
    END IF;

    SELECT sequence_number, event_hash
    INTO v_last_sequence, v_last_hash
    FROM public.audit_outbox
    WHERE stream_id = v_stream_id
    ORDER BY sequence_number DESC
    LIMIT 1;

    IF NOT FOUND THEN
        v_expected := 1;
        v_last_hash := repeat('0', 64);
    ELSE
        v_expected := v_last_sequence + 1;
    END IF;
    IF v_sequence <> v_expected OR v_previous_hash <> v_last_hash THEN
        RAISE EXCEPTION 'audit chain predecessor or sequence mismatch' USING ERRCODE = '23514';
    END IF;

    v_snapshot := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'occurred_at', v_occurred_at,
        'reported_at', v_created_at,
        'severity', v_severity,
        'data_class', v_data_class,
        'location', CASE
            WHEN v_location IS NULL THEN NULL
            ELSE jsonb_build_object('type', 'Point', 'coordinates', jsonb_build_array(ST_X(v_location), ST_Y(v_location)))
        END,
        'location_accuracy_m', v_accuracy,
        'location_source', v_location_source,
        'road_name', v_road_name,
        'casualty_assessment_status', v_casualty_status,
        'verification_status', 'unverified',
        'source_channel', 'web',
        'reporter_id', v_actor,
        'version', 1
    );

    INSERT INTO public.crash_reports (
        id, external_ref, occurred_at, reported_at, severity, data_class,
        location, location_accuracy_m, location_source, road_name,
        casualty_assessment_status, verification_status, verified_by_id,
        verified_at, verification_notes, source_channel, reporter_id,
        organisation_id, import_batch_id, version, created_at, updated_at, deleted_at
    )
    VALUES (
        v_report_id, NULL, v_occurred_at, v_created_at, v_severity, v_data_class,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_road_name,
        v_casualty_status, 'unverified', NULL, NULL, NULL, 'web',
        v_actor, v_org_id, NULL, 1, v_created_at, v_created_at, NULL
    );

    INSERT INTO public.crash_report_versions (
        id, crash_report_id, version, recorded_at, snapshot
    )
    VALUES (gen_random_uuid(), v_report_id, 1, v_created_at, v_snapshot);

    INSERT INTO public.crash_location_originals (
        crash_report_id, location, accuracy_m, source, captured_at, raw_payload
    )
    VALUES (
        v_report_id,
        CASE WHEN v_location IS NULL THEN NULL ELSE v_location::geography END,
        v_accuracy, v_location_source, v_created_at, p_report->'original_payload'
    );

    INSERT INTO public.audit_log (
        id, event_id, stream_id, sequence_number, actor_id, executing_service,
        action, object_type, object_id, changes, ip_address, user_agent, created_at
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_actor,
        'saferoad-api', 'report.created', 'crash_report', v_report_id,
        v_changes, NULL, NULL, v_created_at
    );

    INSERT INTO public.audit_outbox (
        id, event_id, stream_id, sequence_number, previous_hash, event_hash,
        payload, delivery_status, created_at, delivered_at, attempts
    )
    VALUES (
        gen_random_uuid(), v_event_id, v_stream_id, v_sequence, v_previous_hash,
        v_event_hash, p_audit, 'pending', v_created_at, NULL, 0
    );

    v_response := jsonb_build_object(
        'id', v_report_id,
        'organisation_id', v_org_id,
        'data_class', v_data_class,
        'verification_status', 'unverified',
        'created_at', v_created_at
    );

    UPDATE public.audit_stream_allocator
    SET reserved_txid = NULL,
        reserved_sequence = NULL,
        reserved_previous_hash = NULL,
        reserved_at = NULL,
        updated_at = clock_timestamp()
    WHERE stream_id = v_stream_id
      AND reserved_txid = txid_current()
      AND reserved_sequence = v_sequence;

    UPDATE public.idempotency_keys
    SET state = 'completed',
        response_status = 201,
        response_body = v_response,
        lease_expires_at = NULL
    WHERE id = v_idem.id;

    RETURN v_response;
END
$fn$;


CREATE OR REPLACE FUNCTION app_private.enforce_audit_log_outbox_pair()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_event_id uuid;
    v_log public.audit_log%ROWTYPE;
    v_outbox public.audit_outbox%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_event_id := OLD.event_id;
    ELSE
        v_event_id := NEW.event_id;
    END IF;

    SELECT * INTO v_log FROM public.audit_log WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing audit_log event %', v_event_id USING ERRCODE = '23514';
    END IF;

    SELECT * INTO v_outbox FROM public.audit_outbox WHERE event_id = v_event_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence missing outbox event %', v_event_id USING ERRCODE = '23514';
    END IF;

    IF v_log.stream_id IS DISTINCT FROM v_outbox.stream_id
       OR v_log.sequence_number IS DISTINCT FROM v_outbox.sequence_number
       OR v_log.actor_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'actor_id', '')::uuid
       OR v_log.executing_service IS DISTINCT FROM v_outbox.payload->>'executing_service'
       OR v_log.action IS DISTINCT FROM v_outbox.payload->>'action'
       OR v_log.object_type IS DISTINCT FROM v_outbox.payload->>'object_type'
       OR v_log.object_id IS DISTINCT FROM NULLIF(v_outbox.payload->>'object_id', '')::uuid
       OR v_log.changes IS DISTINCT FROM v_outbox.payload->'changes'
       OR v_log.created_at IS DISTINCT FROM v_outbox.created_at
       OR v_outbox.event_hash IS DISTINCT FROM v_outbox.payload->>'event_hash'
       OR v_outbox.previous_hash IS DISTINCT FROM v_outbox.payload->>'previous_hash'
       OR v_outbox.payload->>'event_id' IS DISTINCT FROM v_event_id::text
       OR v_outbox.payload->>'stream_id' IS DISTINCT FROM v_outbox.stream_id
       OR NULLIF(v_outbox.payload->>'sequence_number', '')::bigint IS DISTINCT FROM v_outbox.sequence_number THEN
        RAISE EXCEPTION 'audit_log/outbox correspondence mismatch for event %', v_event_id USING ERRCODE = '23514';
    END IF;

    RETURN NULL;
END
$fn$;

ALTER FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.reserve_audit_sequence(text) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) OWNER TO saferoad_writer_owner;
ALTER FUNCTION app_private.enforce_audit_log_outbox_pair() OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;

REVOKE ALL ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.reserve_audit_sequence(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.enforce_audit_log_outbox_pair() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.reserve_audit_sequence(text) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea) TO saferoad_app;

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_log
AFTER INSERT OR UPDATE OR DELETE ON public.audit_log
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();

CREATE CONSTRAINT TRIGGER audit_log_outbox_pair_from_outbox
AFTER INSERT OR UPDATE OR DELETE ON public.audit_outbox
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION app_private.enforce_audit_log_outbox_pair();
"""

REVERSE_SQL = r"""
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_log ON public.audit_log;
DROP TRIGGER IF EXISTS audit_log_outbox_pair_from_outbox ON public.audit_outbox;
DROP FUNCTION IF EXISTS app_private.enforce_audit_log_outbox_pair();
DROP FUNCTION IF EXISTS app_private.commit_crash_report(jsonb, jsonb, jsonb, bytea);
DROP FUNCTION IF EXISTS app_private.reserve_audit_sequence(text);
DROP FUNCTION IF EXISTS app_private.reserve_idempotency_key(text, text, text, text, text, uuid, integer);
DROP POLICY IF EXISTS organisations_writer_select ON public.organisations;
DROP POLICY IF EXISTS crash_reports_writer_select ON public.crash_reports;
DROP POLICY IF EXISTS crash_reports_writer_insert ON public.crash_reports;
DROP POLICY IF EXISTS crash_report_versions_writer_insert ON public.crash_report_versions;
DROP POLICY IF EXISTS crash_location_originals_writer_insert ON public.crash_location_originals;
DROP POLICY IF EXISTS audit_log_writer_select ON public.audit_log;
DROP POLICY IF EXISTS audit_log_writer_insert ON public.audit_log;
DROP POLICY IF EXISTS audit_outbox_writer_select ON public.audit_outbox;
DROP POLICY IF EXISTS audit_outbox_writer_insert ON public.audit_outbox;
DROP POLICY IF EXISTS audit_stream_allocator_writer_all ON public.audit_stream_allocator;
DROP POLICY IF EXISTS idempotency_keys_writer_all ON public.idempotency_keys;
REVOKE SELECT ON public.organisations, public.crash_reports, public.audit_log,
    public.audit_outbox, public.idempotency_keys, public.audit_stream_allocator
    FROM saferoad_writer_owner;
REVOKE INSERT ON public.crash_reports, public.crash_report_versions,
    public.crash_location_originals, public.audit_log, public.audit_outbox,
    public.idempotency_keys FROM saferoad_writer_owner;
REVOKE UPDATE ON public.audit_stream_allocator, public.idempotency_keys FROM saferoad_writer_owner;
"""

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0005_auth_lookup"),
    ]

    operations = [
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_txid",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_sequence",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_previous_hash",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name="auditstreamallocator",
            name="reserved_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="auditstreamallocator",
            constraint=models.CheckConstraint(
                condition=(
                    Q(reserved_txid__isnull=True, reserved_sequence__isnull=True, reserved_previous_hash__isnull=True, reserved_at__isnull=True)
                    | Q(reserved_txid__isnull=False, reserved_sequence__isnull=False, reserved_previous_hash__isnull=False, reserved_at__isnull=False)
                ),
                name="ck_audit_allocator_reservation_consistent",
            ),
        ),
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]
