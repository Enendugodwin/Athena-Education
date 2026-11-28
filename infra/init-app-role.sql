-- Runs once, on first initialisation of the database volume.
-- The runtime role is deliberately NOT the schema owner: that is what makes
-- Row Level Security effective. Migrations and seeds connect as `athena`.

CREATE ROLE athena_app LOGIN PASSWORD 'athena_app_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE;

GRANT CONNECT ON DATABASE athena TO athena_app;
GRANT USAGE ON SCHEMA public TO athena_app;

-- Default privileges are also set by the RLS migration so later tables inherit them.
ALTER DEFAULT PRIVILEGES FOR ROLE athena IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO athena_app;
ALTER DEFAULT PRIVILEGES FOR ROLE athena IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO athena_app;
