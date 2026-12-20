"""Import a v1 SQLite snapshot into an empty v2 tenant. Dry run by default."""
import argparse
import json
import sqlite3
from pathlib import Path
from uuid import uuid4
from sqlalchemy import insert,select,func
from . import database as db,security,store
from .catalog import TYPES,RELATIONS,validate_dataset,validate_scenario
from .models import Dataset,Scenario,OntologyType,OntologyRelation

def load(path):
    uri=Path(path).resolve().as_uri()+"?mode=ro"
    conn=sqlite3.connect(uri,uri=True)
    conn.row_factory=sqlite3.Row
    try:
        tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        required={"datasets","scenarios","runs","ontology_entries"}
        if not required.issubset(tables): raise ValueError("Not a supported v1 studio database")
        return {name:[dict(r) for r in conn.execute(f'SELECT * FROM {name}')]
                for name in [*sorted(required),*(["review_events"] if "review_events" in tables else
                                                ["reviews"] if "reviews" in tables else [])]}
    finally: conn.close()

def prepare(raw):
    types={k:dict(v) for k,v in TYPES.items()}; relations=dict(RELATIONS)
    for row in raw["ontology_entries"]:
        value=json.loads(row["data"])
        if row["kind"]=="type":
            item=OntologyType.model_validate(value)
            if item.name in types: raise ValueError("Conflicting ontology type")
            types[item.name]=item.fields
        else:
            item=OntologyRelation.model_validate(value)
            if item.name in relations: raise ValueError("Conflicting ontology relation")
            relations[item.name]=(item.source,item.target)
    for row in raw["datasets"]:
        data=Dataset.model_validate_json(row["data"])
        validate_dataset(data.entities,data.relations,(types,relations))
    for row in raw["scenarios"]:
        validate_scenario(Scenario.model_validate_json(row["data"]),(types,relations))

def apply(raw):
    tid=security.tenant()
    with db.transaction() as conn:
        for table in db.TENANT_TABLES:
            count=conn.execute(select(func.count()).select_from(table).where(table.c.tenant_id==tid)).scalar_one()
            if count: raise ValueError("Destination tenant must be empty")
        for row in raw["ontology_entries"]:
            data=json.loads(row["data"])
            conn.execute(insert(db.entries).values(tenant_id=tid,id=row["kind"]+":"+data["name"],
                kind=row["kind"],data=row["data"]))
        for name,table in (("datasets",db.datasets),("scenarios",db.scenarios)):
            for row in raw[name]:
                conn.execute(insert(table).values(tenant_id=tid,id=row["id"],data=row["data"]))
        for row in raw["runs"]:
            status=row["status"]
            interrupted=status in {"queued","running"}
            conn.execute(insert(db.runs).values(tenant_id=tid,id=row["id"],scenario_id=row["scenario_id"],
                dataset_id=row["dataset_id"],status="failed" if interrupted else status,
                created=row["created"],finished=row.get("finished"),result=row.get("result"),
                error="Imported interrupted run; resubmit" if interrupted else row.get("error")))
        for row in raw.get("review_events",raw.get("reviews",[])):
            conn.execute(insert(db.reviews).values(tenant_id=tid,id=uuid4().hex,run_id=row["run_id"],
                entity_id=row["entity_id"],decision=row["decision"],reason=row["reason"],
                actor=row.get("actor") or "legacy-import",created=row["created"]))
        store.audit_event(conn,"import_legacy","v1-snapshot")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",required=True)
    parser.add_argument("--tenant",required=True)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    import re
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}",args.tenant): parser.error("Invalid tenant")
    raw=load(args.source);prepare(raw)
    print("Validated records:",{k:len(v) for k,v in raw.items()})
    if args.apply:
        token=security.tenant_context.set(args.tenant)
        try: apply(raw)
        finally: security.tenant_context.reset(token)
        print("Import committed")
    else: print("Dry run only. Use --apply after reviewing the counts.")

if __name__=="__main__": main()
