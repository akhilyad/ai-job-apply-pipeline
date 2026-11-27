-- PostgreSQL Row-Level Security (RLS) policies for strict multi-tenant isolation.
-- Execute under a migration role in PostgreSQL deployments; application queries run under
-- a non-BYPASSRLS role after setting `SET LOCAL app.current_tenant_id = '<uuid>'`.

DO $$
DECLARE
  tbl text;
BEGIN
  FOREACH tbl IN ARRAY ARRAY[
    'subscriptions',
    'credit_ledger',
    'candidate_profiles',
    'screening_qa',
    'portal_credentials',
    'base_cvs',
    'scraped_jobs',
    'tailored_documents',
    'applications'
  ]
  LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY;', tbl);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY;', tbl);
    EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I;', tbl);
    EXECUTE format(
      'CREATE POLICY tenant_isolation ON %I USING (tenant_id = current_setting(''app.current_tenant_id'', true)) WITH CHECK (tenant_id = current_setting(''app.current_tenant_id'', true));',
      tbl
    );
  END LOOP;
END $$;
