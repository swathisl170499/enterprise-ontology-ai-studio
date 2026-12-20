"""Tenant-scoped persistence and a leased, retryable database queue."""
import json
import time
from datetime import datetime,timezone
from uuid import uuid4
from sqlalchemy import select,insert,update,delete,and_,or_,func
from sqlalchemy.exc import IntegrityError
from . import database as db
from .security import tenant,actor_context

def now(): return datetime.now(timezone.utc).isoformat()
def dump(value): return json.dumps(value,separators=(",",":"),allow_nan=False)
def scope(table): return table.c.tenant_id==tenant()
def collection(name): return {"datasets":db.datasets,"scenarios":db.scenarios}[name]

def audit_event(conn,action,resource):
    conn.execute(insert(db.audit).values(tenant_id=tenant(),id=uuid4().hex,actor=actor_context.get()[:200],
        action=action,resource=resource[:120],created=now()))

def init():
    db.migrate()

def put(table,id,data,ignore=False):
    t=collection(table)
    try:
        with db.transaction() as c:
            if ignore and c.execute(select(t.c.id).where(scope(t),t.c.id==id)).first(): return
            c.execute(insert(t).values(tenant_id=tenant(),id=id,data=dump(data)))
            audit_event(c,"create_"+table,id)
    except IntegrityError:
        if not ignore: raise

def get(table,id):
    t=collection(table)
    with db.transaction() as c:
        value=c.execute(select(t.c.data).where(scope(t),t.c.id==id)).scalar_one_or_none()
        return json.loads(value) if value is not None else None

def list_items(table):
    t=collection(table)
    with db.transaction() as c:
        return [json.loads(v) for v in c.execute(select(t.c.data).where(scope(t)).order_by(t.c.id)).scalars()]

def enqueue(scenario_id,dataset_id,run_id=None,idempotency_key=None):
    rid=run_id or uuid4().hex
    try:
        with db.transaction() as c:
            if idempotency_key:
                old=c.execute(select(db.runs.c.id,db.runs.c.scenario_id,db.runs.c.dataset_id).where(
                    scope(db.runs),db.runs.c.idempotency_key==idempotency_key)).first()
                if old:
                    if (old.scenario_id,old.dataset_id)!=(scenario_id,dataset_id):
                        raise ValueError("Idempotency key used for a different request")
                    return old.id
            c.execute(insert(db.runs).values(tenant_id=tenant(),id=rid,scenario_id=scenario_id,
                dataset_id=dataset_id,status="queued",created=now(),idempotency_key=idempotency_key))
            c.execute(insert(db.jobs).values(id=rid,tenant_id=tenant(),status="queued",created=now(),attempts=0))
            audit_event(c,"submit_run",rid)
    except IntegrityError:
        if not idempotency_key: raise
        with db.transaction() as c:
            old=c.execute(select(db.runs.c.id,db.runs.c.scenario_id,db.runs.c.dataset_id).where(
                scope(db.runs),db.runs.c.idempotency_key==idempotency_key)).first()
        if not old: raise
        if (old.scenario_id,old.dataset_id)!=(scenario_id,dataset_id):
            raise ValueError("Idempotency key used for a different request")
        return old.id
    return rid

def claim():
    clock=time.time(); token=uuid4().hex
    with db.transaction(False) as c:
        eligible=or_(and_(db.jobs.c.status=="queued",db.jobs.c.available_at<=clock),and_(db.jobs.c.status=="running",db.jobs.c.lease_until<clock))
        q=select(db.jobs).where(eligible).order_by(db.jobs.c.created).limit(1)
        if c.dialect.name=="postgresql": q=q.with_for_update(skip_locked=True)
        # SQLite serializes writers before selecting a job.
        if c.dialect.name=="sqlite":
            # A write lock is acquired by this harmless update.
            c.execute(update(db.jobs).where(db.jobs.c.id=="__lock__").values(attempts=db.jobs.c.attempts))
        row=c.execute(q).mappings().first()
        if not row: return None
        tid=row["tenant_id"]; db.set_tenant(c,tid)
        if row["attempts"]>=3:
            c.execute(update(db.jobs).where(db.jobs.c.id==row["id"]).values(status="failed",token=None))
            c.execute(update(db.runs).where(db.runs.c.tenant_id==tid,db.runs.c.id==row["id"]).values(
                status="failed",finished=now(),error="Worker lease expired"))
            return {"skipped":True}
        c.execute(update(db.jobs).where(db.jobs.c.id==row["id"]).values(
            status="running",token=token,lease_until=clock+300,attempts=row["attempts"]+1))
        c.execute(update(db.runs).where(db.runs.c.tenant_id==tid,db.runs.c.id==row["id"]).values(status="running"))
        run=c.execute(select(db.runs.c.scenario_id,db.runs.c.dataset_id).where(
            db.runs.c.tenant_id==tid,db.runs.c.id==row["id"])).first()
        return {"id":row["id"],"tenant":tid,"token":token,"scenario_id":run.scenario_id,"dataset_id":run.dataset_id}

def renew(job):
    with db.transaction(False) as c:
        return bool(c.execute(update(db.jobs).where(db.jobs.c.id==job["id"],db.jobs.c.token==job["token"],
            db.jobs.c.status=="running").values(lease_until=time.time()+300)).rowcount)

def finish(id,result=None,error=None,job=None):
    with db.transaction() as c:
        if job:
            changed=c.execute(update(db.jobs).where(db.jobs.c.id==id,db.jobs.c.token==job["token"],
                db.jobs.c.status=="running").values(status="failed" if error else "completed",token=None,lease_until=None)).rowcount
            if not changed: return False
        else:
            c.execute(delete(db.jobs).where(db.jobs.c.id==id,db.jobs.c.tenant_id==tenant()))
        c.execute(update(db.runs).where(scope(db.runs),db.runs.c.id==id).values(
            status="failed" if error else "completed",finished=now(),
            result=dump(result) if result is not None else None,error=error))
        audit_event(c,"run_failed" if error else "run_completed",id)
    return True

def run(id):
    with db.transaction() as c:
        row=c.execute(select(db.runs).where(scope(db.runs),db.runs.c.id==id)).mappings().first()
        if not row: return None
        result=dict(row);result.pop("tenant_id");result.pop("idempotency_key")
        result["result"]=json.loads(result["result"]) if result["result"] else None
        result["reviews"]=[dict(r) for r in c.execute(select(db.reviews.c.entity_id,db.reviews.c.decision,
            db.reviews.c.reason,db.reviews.c.actor,db.reviews.c.created).where(scope(db.reviews),
            db.reviews.c.run_id==id).order_by(db.reviews.c.created)).mappings()]
        return result

def recent():
    with db.transaction() as c:
        return [dict(r) for r in c.execute(select(db.runs.c.id,db.runs.c.scenario_id,db.runs.c.dataset_id,
            db.runs.c.status,db.runs.c.created,db.runs.c.finished).where(scope(db.runs))
            .order_by(db.runs.c.created.desc()).limit(50)).mappings()]

def review(run_id,entity_id,decision,reason,actor="system"):
    with db.transaction() as c:
        c.execute(insert(db.reviews).values(tenant_id=tenant(),id=uuid4().hex,run_id=run_id,
            entity_id=entity_id,decision=decision,reason=reason,actor=actor[:200],created=now()))

def ontology_entries():
    with db.transaction() as c:
        return [(r.kind,json.loads(r.data)) for r in c.execute(select(db.entries.c.kind,db.entries.c.data)
            .where(scope(db.entries)).order_by(db.entries.c.id))]

def add_ontology(kind,name,data):
    with db.transaction() as c:
        c.execute(insert(db.entries).values(tenant_id=tenant(),id=kind+":"+name,kind=kind,data=dump(data)))
        audit_event(c,"register_"+kind,name)

def run_stats(dataset_id):
    with db.transaction() as c:
        count=c.execute(select(func.count()).select_from(db.runs).where(scope(db.runs),db.runs.c.dataset_id==dataset_id)).scalar_one()
        rid=c.execute(select(db.runs.c.id).where(scope(db.runs),db.runs.c.dataset_id==dataset_id,
            db.runs.c.status=="completed").order_by(db.runs.c.finished.desc()).limit(1)).scalar_one_or_none()
        return count,rid

def retry(job):
    with db.transaction() as c:
        row=c.execute(select(db.jobs.c.attempts).where(db.jobs.c.id==job["id"],db.jobs.c.token==job["token"])
                      .with_for_update()).first()
        if not row: return False
        if row.attempts>=3:
            c.execute(update(db.jobs).where(db.jobs.c.id==job["id"]).values(status="failed",token=None))
            c.execute(update(db.runs).where(scope(db.runs),db.runs.c.id==job["id"]).values(
                status="failed",finished=now(),error="Retry limit reached"))
            audit_event(c,"run_failed",job["id"])
        else:
            c.execute(update(db.jobs).where(db.jobs.c.id==job["id"]).values(status="queued",token=None,
                lease_until=None,available_at=time.time()+2**row.attempts))
            c.execute(update(db.runs).where(scope(db.runs),db.runs.c.id==job["id"]).values(status="queued"))
        return True

def audit_page(offset,limit):
    with db.transaction() as c:
        return [dict(r) for r in c.execute(select(db.audit.c.id,db.audit.c.actor,db.audit.c.action,
            db.audit.c.resource,db.audit.c.created).where(scope(db.audit)).order_by(db.audit.c.created.desc())
            .offset(offset).limit(limit)).mappings()]

def publish_mapping(dataset, lineage):
    with db.transaction() as c:
        c.execute(insert(db.datasets).values(tenant_id=tenant(),id=dataset["id"],data=dump(dataset)))
        c.execute(insert(db.mappings).values(tenant_id=tenant(),id=dataset["id"],data=dump(lineage)))
        audit_event(c,"publish_mapping",dataset["id"])

def save_evaluation(id, data):
    with db.transaction() as c:
        c.execute(insert(db.evaluations).values(tenant_id=tenant(),id=id,data=dump(data)))
        audit_event(c,"evaluate_model",id)

def read_record(table, id):
    with db.transaction() as c:
        value=c.execute(select(table.c.data).where(scope(table),table.c.id==id)).scalar_one_or_none()
        return json.loads(value) if value else None

def records(table):
    with db.transaction() as c:
        return [{"id":r.id,**json.loads(r.data)} for r in c.execute(
            select(table.c.id,table.c.data).where(scope(table)).order_by(table.c.id))]

def latest_for_dataset(dataset_id):
    with db.transaction() as c:
        row=c.execute(select(db.runs.c.id,db.runs.c.status,db.runs.c.created,db.runs.c.finished)
            .where(scope(db.runs),db.runs.c.dataset_id==dataset_id)
            .order_by(db.runs.c.created.desc()).limit(1)).mappings().first()
        return dict(row) if row else None
