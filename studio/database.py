"""Database schema and tenant-scoped transactions for PostgreSQL and local SQLite."""
import json
from contextlib import contextmanager
from functools import lru_cache
from sqlalchemy import (MetaData,Table,Column,String,Text,Integer,Float,Boolean,Index,
                        UniqueConstraint,create_engine,event,text)
from . import config
from .security import tenant

metadata=MetaData()
def scoped(name,*columns):
    return Table(name,metadata,Column("tenant_id",String(80),primary_key=True),
                 Column("id",String(100),primary_key=True),*columns)
datasets=scoped("studio_datasets",Column("data",Text,nullable=False))
scenarios=scoped("studio_scenarios",Column("data",Text,nullable=False))
entries=scoped("studio_ontology",Column("kind",String(12),nullable=False),Column("data",Text,nullable=False))
documents=scoped("studio_documents",Column("title",String(160),nullable=False),Column("source",String(200),nullable=False),
    Column("chunks",Text,nullable=False),Column("chunk_count",Integer,nullable=False))
runs=scoped("studio_runs",Column("scenario_id",String(60),nullable=False),Column("dataset_id",String(60),nullable=False),
    Column("status",String(16),nullable=False),Column("created",String(40),nullable=False),
    Column("finished",String(40)),Column("result",Text),Column("error",Text),Column("idempotency_key",String(100)),
    UniqueConstraint("tenant_id","idempotency_key"))
Index("ix_studio_runs_dataset",runs.c.tenant_id,runs.c.dataset_id,runs.c.status,runs.c.finished)
reviews=scoped("studio_reviews",Column("run_id",String(100),nullable=False),Column("entity_id",String(80),nullable=False),
    Column("decision",String(20),nullable=False),Column("reason",Text,nullable=False),
    Column("actor",String(200),nullable=False),Column("created",String(40),nullable=False))
Index("ix_studio_reviews_run",reviews.c.tenant_id,reviews.c.run_id)
audit=scoped("studio_audit",Column("actor",String(200),nullable=False),Column("action",String(60),nullable=False),
    Column("resource",String(120),nullable=False),Column("created",String(40),nullable=False))
Index("ix_studio_audit_created",audit.c.tenant_id,audit.c.created)
# Queue contains routing metadata only. Business records remain tenant scoped.
jobs=Table("studio_jobs",metadata,Column("id",String(100),primary_key=True),Column("tenant_id",String(80),nullable=False),
    Column("status",String(16),nullable=False),Column("created",String(40),nullable=False),
    Column("lease_until",Float),Column("available_at",Float,nullable=False,default=0),Column("token",String(64)),Column("attempts",Integer,nullable=False))
Index("ix_studio_jobs_queue",jobs.c.status,jobs.c.created)
versions=Table("studio_schema_versions",metadata,Column("version",Integer,primary_key=True))
mappings=scoped("studio_mappings",Column("data",Text,nullable=False))
evaluations=scoped("studio_evaluations",Column("data",Text,nullable=False))
TENANT_TABLES=(datasets,scenarios,entries,documents,runs,reviews,audit,mappings,evaluations)
SCHEMA_VERSION=3

@lru_cache(maxsize=4)
def engine_for(url):
    kwargs={"pool_pre_ping":True,"hide_parameters":True}
    if url.startswith("sqlite:"): kwargs["connect_args"]={"check_same_thread":False,"timeout":20}
    engine=create_engine(url,**kwargs)
    if engine.dialect.name=="sqlite":
        @event.listens_for(engine,"connect")
        def sqlite_setup(conn,record):
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
    return engine

def engine():
    return engine_for(config.database_url())

def set_tenant(conn,tid):
    if conn.dialect.name=="postgresql":
        conn.execute(text("SELECT set_config('app.tenant_id', :tenant, true)"),{"tenant":tid})

@contextmanager
def transaction(scoped_access=True):
    with engine().begin() as conn:
        if scoped_access: set_tenant(conn,tenant())
        yield conn

def migrate():
    e=engine()
    with e.begin() as conn:
        metadata.create_all(conn)
        if conn.dialect.name=="postgresql":
            for table in TENANT_TABLES:
                name=table.name
                conn.exec_driver_sql(f'ALTER TABLE {name} ENABLE ROW LEVEL SECURITY')
                conn.exec_driver_sql(f'ALTER TABLE {name} FORCE ROW LEVEL SECURITY')
                conn.exec_driver_sql(f'DROP POLICY IF EXISTS tenant_scope ON {name}')
                conn.exec_driver_sql(f"""CREATE POLICY tenant_scope ON {name}
                    USING (tenant_id = current_setting('app.tenant_id', true))
                    WITH CHECK (tenant_id = current_setting('app.tenant_id', true))""")
        if not conn.execute(versions.select().where(versions.c.version==SCHEMA_VERSION)).first():
            conn.execute(versions.insert().values(version=SCHEMA_VERSION))

def check_schema():
    with transaction(False) as conn:
        if not conn.execute(versions.select().where(versions.c.version==SCHEMA_VERSION)).first():
            raise RuntimeError("Database migration required")
        if config.production():
            if conn.dialect.name!="postgresql": raise RuntimeError("PostgreSQL required")
            row=conn.execute(text("SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user")).first()
            if row.rolsuper or row.rolbypassrls: raise RuntimeError("Application role must not bypass RLS")
            for table in TENANT_TABLES:
                row=conn.execute(text("SELECT relrowsecurity,relforcerowsecurity,pg_has_role(current_user,relowner,'MEMBER') AS owns FROM pg_class WHERE oid=to_regclass(:name)"),
                                 {"name":table.name}).first()
                if not row or not row[0] or not row[1] or row[2]:
                    raise RuntimeError("Tenant RLS must be forced and runtime role must not own tables")
            for table in (audit,reviews):
                writable=conn.execute(text("SELECT has_table_privilege(current_user,:name,'UPDATE,DELETE,TRUNCATE')"),
                                      {"name":table.name}).scalar_one()
                if writable: raise RuntimeError("Audit and review records must be append-only")
