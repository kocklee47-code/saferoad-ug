from django.db import migrations

SQL = r"""
DO $roles$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'saferoad_auth_owner') THEN
        CREATE ROLE saferoad_auth_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    END IF;
END
$roles$;
ALTER ROLE saferoad_auth_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;

GRANT USAGE ON SCHEMA public, app_private TO saferoad_auth_owner;
GRANT CREATE ON SCHEMA app_private TO saferoad_auth_owner;
GRANT SELECT ON public.users TO saferoad_auth_owner;

CREATE POLICY users_auth_lookup ON public.users
    FOR SELECT TO saferoad_auth_owner
    USING (is_active = true AND deleted_at IS NULL);

CREATE OR REPLACE FUNCTION app_private.auth_lookup_user(p_identifier text)
RETURNS TABLE (
    id uuid,
    email text,
    phone text,
    password_hash text,
    full_name text,
    is_active boolean
)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
    SELECT u.id, u.email::text, u.phone, u.password_hash, u.full_name, u.is_active
    FROM public.users AS u
    WHERE u.is_active = true
      AND u.deleted_at IS NULL
      AND (
          lower(u.email::text) = lower(p_identifier)
          OR u.phone = p_identifier
      )
    ORDER BY u.id
    LIMIT 1
$fn$;

CREATE OR REPLACE FUNCTION app_private.auth_lookup_user_by_id(p_user_id uuid)
RETURNS TABLE (
    id uuid,
    email text,
    phone text,
    password_hash text,
    full_name text,
    is_active boolean
)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
    SELECT u.id, u.email::text, u.phone, u.password_hash, u.full_name, u.is_active
    FROM public.users AS u
    WHERE u.id = p_user_id
      AND u.is_active = true
      AND u.deleted_at IS NULL
    LIMIT 1
$fn$;

ALTER FUNCTION app_private.auth_lookup_user(text) OWNER TO saferoad_auth_owner;
ALTER FUNCTION app_private.auth_lookup_user_by_id(uuid) OWNER TO saferoad_auth_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_auth_owner;
REVOKE ALL ON FUNCTION app_private.auth_lookup_user(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_private.auth_lookup_user_by_id(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.auth_lookup_user(text) TO saferoad_app;
GRANT EXECUTE ON FUNCTION app_private.auth_lookup_user_by_id(uuid) TO saferoad_app;

GRANT SELECT (session_token, revoked_at) ON public.session_identity TO saferoad_writer_owner;
GRANT UPDATE (revoked_at) ON public.session_identity TO saferoad_writer_owner;

CREATE POLICY session_identity_writer_current_select ON public.session_identity
    FOR SELECT TO saferoad_writer_owner
    USING (session_token = app_private.current_session_token());

CREATE POLICY session_identity_writer_revoke ON public.session_identity
    FOR UPDATE TO saferoad_writer_owner
    USING (
        session_token = app_private.current_session_token()
        AND revoked_at IS NULL
    )
    WITH CHECK (
        session_token = app_private.current_session_token()
        AND revoked_at IS NOT NULL
    );

GRANT CREATE ON SCHEMA app_private TO saferoad_writer_owner;
CREATE OR REPLACE FUNCTION app_private.revoke_current_trusted_actor_session()
RETURNS boolean
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, app_private
AS $fn$
DECLARE
    v_rows integer;
BEGIN
    UPDATE public.session_identity
    SET revoked_at = clock_timestamp()
    WHERE session_token = app_private.current_session_token()
      AND revoked_at IS NULL;
    GET DIAGNOSTICS v_rows = ROW_COUNT;
    RETURN v_rows = 1;
END
$fn$;
ALTER FUNCTION app_private.revoke_current_trusted_actor_session() OWNER TO saferoad_writer_owner;
REVOKE CREATE ON SCHEMA app_private FROM saferoad_writer_owner;
REVOKE ALL ON FUNCTION app_private.revoke_current_trusted_actor_session() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app_private.revoke_current_trusted_actor_session() TO saferoad_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON public.django_session TO saferoad_app;
"""

REVERSE_SQL = r"""
DROP POLICY IF EXISTS users_auth_lookup ON public.users;
DROP POLICY IF EXISTS session_identity_writer_revoke ON public.session_identity;
DROP POLICY IF EXISTS session_identity_writer_current_select ON public.session_identity;
DROP FUNCTION IF EXISTS app_private.auth_lookup_user(text);
DROP FUNCTION IF EXISTS app_private.auth_lookup_user_by_id(uuid);
DROP FUNCTION IF EXISTS app_private.revoke_current_trusted_actor_session();
REVOKE SELECT, INSERT, UPDATE, DELETE ON public.django_session FROM saferoad_app;
"""

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0004_rls_and_trusted_actor"),
        ("sessions", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(sql=SQL, reverse_sql=REVERSE_SQL),
    ]
