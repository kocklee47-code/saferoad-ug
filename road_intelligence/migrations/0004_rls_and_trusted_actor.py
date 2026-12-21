from django.db import migrations

SQL = r"""
DO $roles$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'saferoad_app') THEN
        CREATE ROLE saferoad_app NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'security_helpers_owner') THEN
        CREATE ROLE security_helpers_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'saferoad_writer_owner') THEN
        CREATE ROLE saferoad_writer_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    END IF;
END
$roles$;

ALTER ROLE saferoad_app NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
ALTER ROLE security_helpers_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
ALTER ROLE saferoad_writer_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;

CREATE SCHEMA IF NOT EXISTS app_private AUTHORIZATION security_helpers_owner;
ALTER SCHEMA app_private OWNER TO security_helpers_owner;
REVOKE ALL ON SCHEMA app_private FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO saferoad_app, security_helpers_owner, saferoad_writer_owner;
GRANT USAGE ON SCHEMA app_private TO saferoad_app, security_helpers_owner, saferoad_writer_owner;
GRANT CREATE ON SCHEMA app_private TO saferoad_writer_owner;

CREATE OR REPLACE FUNCTION app_private.current_session_token()
RETURNS uuid
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = pg_catalog
AS $fn$
DECLARE
    v_token text;
BEGIN
    v_token := current_setting('app.session_token', true);
    IF v_token IS NULL OR v_token = '' THEN
        RETURN NULL;
    END IF;
    RETURN v_token::uuid;
EXCEPTION
    WHEN invalid_text_representation THEN
        RETURN NULL;
END
$fn$;

CREATE OR REPLACE FUNCTION app_private.current_trusted_actor_id()
RETURNS uuid
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
    SELECT si.actor_id
    FROM public.session_identity AS si
    WHERE si.session_token = app_private.current_session_token()
      AND si.revoked_at IS NULL
      AND si.expires_at > statement_timestamp()
    LIMIT 1
$fn$;

CREATE OR REPLACE FUNCTION app_private.current_actor_org_ids()
RETURNS uuid[]
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
    SELECT COALESCE(array_agg(DISTINCT ur.organisation_id), ARRAY[]::uuid[])
    FROM public.user_roles AS ur
    WHERE ur.user_id = app_private.current_trusted_actor_id()
      AND ur.revoked_at IS NULL
      AND ur.organisation_id IS NOT NULL
$fn$;

CREATE OR REPLACE FUNCTION app_private.actor_has_global_capability(p_capability_code text)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
    SELECT EXISTS (
        SELECT 1
        FROM public.user_roles AS ur
        JOIN public.roles AS r ON r.id = ur.role_id
        WHERE ur.user_id = app_private.current_trusted_actor_id()
          AND ur.organisation_id IS NULL
          AND ur.revoked_at IS NULL
          AND r.capabilities ? p_capability_code
    )
$fn$;

CREATE OR REPLACE FUNCTION app_private.actor_has_org_capability(p_organisation_id uuid, p_capability_code text)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
    SELECT EXISTS (
        SELECT 1
        FROM public.user_roles AS ur
        JOIN public.roles AS r ON r.id = ur.role_id
        WHERE ur.user_id = app_private.current_trusted_actor_id()
          AND ur.organisation_id = p_organisation_id
          AND ur.revoked_at IS NULL
          AND r.capabilities ? p_capability_code
    )
$fn$;

ALTER FUNCTION app_private.current_trusted_actor_id() OWNER TO security_helpers_owner;
ALTER FUNCTION app_private.current_actor_org_ids() OWNER TO security_helpers_owner;
ALTER FUNCTION app_private.actor_has_global_capability(text) OWNER TO security_helpers_owner;
ALTER FUNCTION app_private.actor_has_org_capability(uuid, text) OWNER TO security_helpers_owner;

CREATE OR REPLACE FUNCTION app_private.establish_trusted_actor(
    p_actor_id uuid,
    p_jti uuid,
    p_expires_at timestamptz
)
RETURNS uuid
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_now timestamptz := clock_timestamp();
    v_token uuid;
BEGIN
    IF p_actor_id IS NULL OR p_jti IS NULL OR p_expires_at IS NULL
       OR p_expires_at <= v_now
       OR p_expires_at > v_now + interval '5 minutes' THEN
        RAISE EXCEPTION 'invalid actor assertion lifetime or identifiers'
            USING ERRCODE = '22023';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.users
        WHERE id = p_actor_id AND is_active = true AND deleted_at IS NULL
    ) THEN
        RAISE EXCEPTION 'actor is inactive or unknown' USING ERRCODE = '28000';
    END IF;

    BEGIN
        INSERT INTO public.actor_assertion_jti (jti, actor_id, issued_at, expires_at)
        VALUES (p_jti, p_actor_id, v_now, p_expires_at);
    EXCEPTION
        WHEN unique_violation THEN
            RAISE EXCEPTION 'actor assertion replay detected' USING ERRCODE = '28000';
    END;

    v_token := gen_random_uuid();
    INSERT INTO public.session_identity (
        session_token, actor_id, assertion_jti, established_at, expires_at
    ) VALUES (
        v_token, p_actor_id, p_jti, v_now, p_expires_at
    );

    PERFORM set_config('app.session_token', v_token::text, true);
    RETURN v_token;
END
$fn$;

ALTER FUNCTION app_private.establish_trusted_actor(uuid, uuid, timestamptz) OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA app_private FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.current_session_token() TO saferoad_app, security_helpers_owner, saferoad_writer_owner;
GRANT EXECUTE ON FUNCTION app_private.current_trusted_actor_id() TO saferoad_app, saferoad_writer_owner;
GRANT EXECUTE ON FUNCTION app_private.current_actor_org_ids() TO saferoad_app, saferoad_writer_owner;
GRANT EXECUTE ON FUNCTION app_private.actor_has_global_capability(text) TO saferoad_app, saferoad_writer_owner;
GRANT EXECUTE ON FUNCTION app_private.actor_has_org_capability(uuid, text) TO saferoad_app, saferoad_writer_owner;
GRANT EXECUTE ON FUNCTION app_private.establish_trusted_actor(uuid, uuid, timestamptz) TO saferoad_app;

GRANT SELECT ON public.session_identity, public.user_roles, public.roles TO security_helpers_owner;
GRANT SELECT ON public.users TO saferoad_writer_owner;
GRANT INSERT ON public.actor_assertion_jti, public.session_identity TO saferoad_writer_owner;

REVOKE ALL ON TABLE
    public.organisations, public.users, public.roles, public.user_roles,
    public.crash_reports, public.crash_location_originals, public.crash_location_corrections,
    public.crash_report_versions, public.verification_events, public.crash_parties,
    public.crash_casualties, public.evidence, public.audit_log, public.audit_outbox,
    public.idempotency_keys, public.audit_stream_allocator, public.actor_assertion_jti,
    public.session_identity, public.import_batches, public.black_spot_runs,
    public.black_spot_run_inputs, public.black_spot_run_organisations,
    public.data_subject_requests, public.sensitive_export_requests
FROM PUBLIC;

GRANT SELECT ON
    public.organisations, public.users, public.roles, public.user_roles,
    public.crash_reports, public.crash_location_originals, public.crash_location_corrections,
    public.crash_report_versions, public.verification_events, public.crash_parties,
    public.crash_casualties, public.evidence, public.audit_log,
    public.idempotency_keys, public.import_batches, public.black_spot_runs,
    public.black_spot_run_inputs, public.black_spot_run_organisations,
    public.data_subject_requests, public.sensitive_export_requests
TO saferoad_app;

DO $rls$
DECLARE
    t text;
    tables text[] := ARRAY[
        'organisations','users','roles','user_roles','crash_reports',
        'crash_location_originals','crash_location_corrections','crash_report_versions',
        'verification_events','crash_parties','crash_casualties','evidence',
        'audit_log','audit_outbox','idempotency_keys','audit_stream_allocator',
        'actor_assertion_jti','session_identity','import_batches','black_spot_runs',
        'black_spot_run_inputs','black_spot_run_organisations',
        'data_subject_requests','sensitive_export_requests'
    ];
BEGIN
    FOREACH t IN ARRAY tables LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY', t);
    END LOOP;
END
$rls$;

CREATE POLICY session_identity_helper_select ON public.session_identity
    FOR SELECT TO security_helpers_owner
    USING (
        session_token = app_private.current_session_token()
        AND revoked_at IS NULL
        AND expires_at > clock_timestamp()
    );
CREATE POLICY session_identity_writer_insert ON public.session_identity
    FOR INSERT TO saferoad_writer_owner
    WITH CHECK (expires_at > established_at AND revoked_at IS NULL);

CREATE POLICY assertion_jti_writer_insert ON public.actor_assertion_jti
    FOR INSERT TO saferoad_writer_owner
    WITH CHECK (expires_at > issued_at);

CREATE POLICY users_app_select ON public.users
    FOR SELECT TO saferoad_app
    USING (
        id = app_private.current_trusted_actor_id()
        OR app_private.actor_has_global_capability('user.manage')
        OR (
            organisation_id = ANY(app_private.current_actor_org_ids())
            AND app_private.actor_has_org_capability(organisation_id, 'user.manage')
        )
    );
CREATE POLICY users_writer_lookup ON public.users
    FOR SELECT TO saferoad_writer_owner
    USING (is_active = true AND deleted_at IS NULL);

CREATE POLICY user_roles_helper_select ON public.user_roles
    FOR SELECT TO security_helpers_owner
    USING (
        user_id = (
            SELECT si.actor_id
            FROM public.session_identity AS si
            WHERE si.session_token = app_private.current_session_token()
              AND si.revoked_at IS NULL
              AND si.expires_at > clock_timestamp()
        )
    );
CREATE POLICY user_roles_app_select ON public.user_roles
    FOR SELECT TO saferoad_app
    USING (
        user_id = app_private.current_trusted_actor_id()
        OR app_private.actor_has_global_capability('role.grant')
        OR (
            organisation_id = ANY(app_private.current_actor_org_ids())
            AND app_private.actor_has_org_capability(organisation_id, 'role.grant')
        )
    );

CREATE POLICY roles_helper_select ON public.roles
    FOR SELECT TO security_helpers_owner
    USING (
        id IN (
            SELECT ur.role_id
            FROM public.user_roles AS ur
            WHERE ur.user_id = (
                SELECT si.actor_id
                FROM public.session_identity AS si
                WHERE si.session_token = app_private.current_session_token()
                  AND si.revoked_at IS NULL
                  AND si.expires_at > clock_timestamp()
            )
              AND ur.revoked_at IS NULL
        )
    );
CREATE POLICY roles_app_select ON public.roles
    FOR SELECT TO saferoad_app
    USING (
        id IN (
            SELECT ur.role_id
            FROM public.user_roles AS ur
            WHERE ur.user_id = app_private.current_trusted_actor_id()
              AND ur.revoked_at IS NULL
        )
        OR app_private.actor_has_global_capability('role.grant')
    );

CREATE POLICY organisations_app_select ON public.organisations
    FOR SELECT TO saferoad_app
    USING (
        id = ANY(app_private.current_actor_org_ids())
    );

CREATE POLICY crash_reports_app_select ON public.crash_reports
    FOR SELECT TO saferoad_app
    USING (
        (
            organisation_id = ANY(app_private.current_actor_org_ids())
            AND app_private.actor_has_org_capability(organisation_id, 'report.read')
        )
        OR (organisation_id IS NULL AND app_private.actor_has_global_capability('report.read_unassigned'))
        OR app_private.actor_has_global_capability('report.read')
    );

CREATE POLICY crash_location_originals_app_select ON public.crash_location_originals
    FOR SELECT TO saferoad_app
    USING (EXISTS (SELECT 1 FROM public.crash_reports cr WHERE cr.id = crash_report_id));
CREATE POLICY crash_location_corrections_app_select ON public.crash_location_corrections
    FOR SELECT TO saferoad_app
    USING (EXISTS (SELECT 1 FROM public.crash_reports cr WHERE cr.id = crash_report_id));
CREATE POLICY crash_report_versions_app_select ON public.crash_report_versions
    FOR SELECT TO saferoad_app
    USING (EXISTS (SELECT 1 FROM public.crash_reports cr WHERE cr.id = crash_report_id));
CREATE POLICY verification_events_app_select ON public.verification_events
    FOR SELECT TO saferoad_app
    USING (EXISTS (SELECT 1 FROM public.crash_reports cr WHERE cr.id = crash_report_id));
CREATE POLICY crash_parties_app_select ON public.crash_parties
    FOR SELECT TO saferoad_app
    USING (EXISTS (SELECT 1 FROM public.crash_reports cr WHERE cr.id = crash_report_id));
CREATE POLICY crash_casualties_app_select ON public.crash_casualties
    FOR SELECT TO saferoad_app
    USING (EXISTS (SELECT 1 FROM public.crash_reports cr WHERE cr.id = crash_report_id));
CREATE POLICY evidence_app_select ON public.evidence
    FOR SELECT TO saferoad_app
    USING (
        EXISTS (
            SELECT 1 FROM public.crash_reports cr
            WHERE cr.id = evidence.crash_report_id
              AND (
                  app_private.actor_has_global_capability('evidence.read')
                  OR (
                      cr.organisation_id = ANY(app_private.current_actor_org_ids())
                      AND app_private.actor_has_org_capability(cr.organisation_id, 'evidence.read')
                  )
              )
        )
    );

CREATE POLICY import_batches_app_select ON public.import_batches
    FOR SELECT TO saferoad_app
    USING (
        organisation_id = ANY(app_private.current_actor_org_ids())
        AND app_private.actor_has_org_capability(organisation_id, 'import.validate')
    );

CREATE POLICY black_spot_run_organisations_app_select ON public.black_spot_run_organisations
    FOR SELECT TO saferoad_app
    USING (
        organisation_id = ANY(app_private.current_actor_org_ids())
        AND app_private.actor_has_org_capability(organisation_id, 'blackspot.read_metadata')
    );
CREATE POLICY black_spot_runs_app_select ON public.black_spot_runs
    FOR SELECT TO saferoad_app
    USING (
        EXISTS (
            SELECT 1 FROM public.black_spot_run_organisations AS bo
            WHERE bo.run_id = black_spot_runs.id
              AND bo.organisation_id = ANY(app_private.current_actor_org_ids())
              AND app_private.actor_has_org_capability(bo.organisation_id, 'blackspot.read_inputs')
        )
    );
CREATE POLICY black_spot_run_inputs_app_select ON public.black_spot_run_inputs
    FOR SELECT TO saferoad_app
    USING (
        EXISTS (SELECT 1 FROM public.crash_reports AS cr WHERE cr.id = black_spot_run_inputs.crash_report_id)
        AND EXISTS (
            SELECT 1 FROM public.black_spot_run_organisations AS bo
            WHERE bo.run_id = black_spot_run_inputs.run_id
              AND bo.organisation_id = ANY(app_private.current_actor_org_ids())
              AND app_private.actor_has_org_capability(bo.organisation_id, 'blackspot.read_inputs')
        )
    );

CREATE POLICY data_subject_requests_app_select ON public.data_subject_requests
    FOR SELECT TO saferoad_app
    USING (
        requested_by_id = app_private.current_trusted_actor_id()
        OR (
            organisation_id = ANY(app_private.current_actor_org_ids())
            AND app_private.actor_has_org_capability(organisation_id, 'data_subject_request.manage')
        )
    );
CREATE POLICY sensitive_export_requests_app_select ON public.sensitive_export_requests
    FOR SELECT TO saferoad_app
    USING (
        requested_by_id = app_private.current_trusted_actor_id()
        OR approved_by_id = app_private.current_trusted_actor_id()
        OR (
            organisation_id = ANY(app_private.current_actor_org_ids())
            AND app_private.actor_has_org_capability(organisation_id, 'export.read_sensitive')
        )
    );

CREATE POLICY audit_log_app_select ON public.audit_log
    FOR SELECT TO saferoad_app
    USING (app_private.actor_has_global_capability('audit.read'));

CREATE POLICY idempotency_keys_app_select ON public.idempotency_keys
    FOR SELECT TO saferoad_app
    USING (
        (scope_type = 'user' AND scope_id = app_private.current_trusted_actor_id()::text)
        OR (
            scope_type = 'organisation'
            AND EXISTS (
                SELECT 1 FROM public.organisations o
                WHERE o.id::text = idempotency_keys.scope_id
            )
        )
        OR (
            scope_type = 'anonymous'
            AND scope_id = app_private.current_session_token()::text
        )
    );
"""

REVERSE_SQL = r"""
DO $drop_policies$
DECLARE
    p record;
BEGIN
    FOR p IN
        SELECT schemaname, tablename, policyname
        FROM pg_policies
        WHERE schemaname = 'public'
          AND tablename = ANY (ARRAY[
            'organisations','users','roles','user_roles','crash_reports',
            'crash_location_originals','crash_location_corrections','crash_report_versions',
            'verification_events','crash_parties','crash_casualties','evidence',
            'audit_log','audit_outbox','idempotency_keys','audit_stream_allocator',
            'actor_assertion_jti','session_identity','import_batches','black_spot_runs',
            'black_spot_run_inputs','black_spot_run_organisations',
            'data_subject_requests','sensitive_export_requests'
          ])
    LOOP
        EXECUTE format('DROP POLICY IF EXISTS %I ON %I.%I', p.policyname, p.schemaname, p.tablename);
    END LOOP;
END
$drop_policies$;

ALTER TABLE public.organisations NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.users NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.roles NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.user_roles NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.crash_reports NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.crash_location_originals NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.crash_location_corrections NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.crash_report_versions NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.verification_events NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.crash_parties NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.crash_casualties NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.evidence NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.audit_log NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.audit_outbox NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.idempotency_keys NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.audit_stream_allocator NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.actor_assertion_jti NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.session_identity NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.import_batches NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.black_spot_runs NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.black_spot_run_inputs NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.black_spot_run_organisations NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.data_subject_requests NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.sensitive_export_requests NO FORCE ROW LEVEL SECURITY;

DROP SCHEMA IF EXISTS app_private CASCADE;
"""

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0003_role_capabilities"),
    ]

    operations = [
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]
