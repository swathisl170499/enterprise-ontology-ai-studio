"""Apply schema and least-privilege grants using a migration-only database role."""
import os
import re
from . import config,database as db

def grant_runtime_role(role):
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}",role):
        raise ValueError("Invalid database role name")
    with db.engine().begin() as conn:
        if conn.dialect.name!="postgresql": raise RuntimeError("PostgreSQL required for grants")
        conn.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO "{role}"')
        for table in db.TENANT_TABLES:
            privileges="SELECT, INSERT" if table in (db.audit,db.reviews,db.datasets,db.scenarios,db.entries,db.documents,db.mappings,db.evaluations) else "SELECT, INSERT, UPDATE"
            conn.exec_driver_sql(f'GRANT {privileges} ON TABLE {table.name} TO "{role}"')
        conn.exec_driver_sql(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE studio_jobs TO "{role}"')
        conn.exec_driver_sql(f'GRANT SELECT ON TABLE studio_schema_versions TO "{role}"')

if __name__=="__main__":
    config.validate()
    db.migrate()
    if os.getenv("STUDIO_APP_ROLE"): grant_runtime_role(os.environ["STUDIO_APP_ROLE"])
    print("Schema migration completed")
