-- Local Compose only. Production roles and secrets must be provisioned separately.
CREATE ROLE studio_app LOGIN PASSWORD 'local-studio-app' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
