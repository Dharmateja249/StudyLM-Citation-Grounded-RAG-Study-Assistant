"""Emit a one-time migration for a fresh StudyLM Supabase project, without connecting."""
from procrastinate.schema import SchemaManager
from sqlalchemy import create_mock_engine

from app.models import SQLModel


def bootstrap():
    statements = ["""
SET LOCAL search_path = public, pg_temp;
SELECT pg_advisory_xact_lock(hashtext('studylm.tables'));
SELECT pg_advisory_xact_lock(hashtext('studylm.queue'));
DO $guard$
BEGIN
    IF EXISTS (SELECT FROM pg_class WHERE relnamespace = 'public'::regnamespace)
       OR EXISTS (SELECT FROM pg_proc WHERE pronamespace = 'public'::regnamespace) THEN
        RAISE EXCEPTION 'StudyLM bootstrap requires an empty public schema';
    END IF;
END
$guard$;
"""]

    def emit(ddl, *args, **kwargs):
        statements.append(str(ddl.compile(dialect=engine.dialect)).strip() + ";")

    engine = create_mock_engine("postgresql://", emit)
    SQLModel.metadata.create_all(engine, checkfirst=False)
    statements.append(SchemaManager.get_schema())
    # FastAPI owns auth. Browser roles must never access user records or queue RPCs.
    statements.append("""
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC, anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC, anon, authenticated;
DO $secure$
DECLARE obj record;
BEGIN
    FOR obj IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', obj.tablename);
    END LOOP;
    FOR obj IN SELECT oid::regprocedure AS signature FROM pg_proc
               WHERE pronamespace = 'public'::regnamespace LOOP
        EXECUTE format('ALTER FUNCTION %s SET search_path = pg_catalog, public, pg_temp', obj.signature);
    END LOOP;
END
$secure$;
""")
    return "\n".join(statements)


if __name__ == "__main__":
    print(bootstrap())
