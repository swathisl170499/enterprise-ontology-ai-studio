"""Application services shared by the API and worker."""
import asyncio
import logging
import hashlib
from sqlalchemy.exc import OperationalError
import threading
from . import store, security
from .catalog import validate_dataset, validate_scenario, registry
from .data import generate, catalog
from .engine import execute
from .models import Dataset, Scenario

log = logging.getLogger(__name__)

def seed():
    entities, relations, _ = generate()
    dataset = Dataset(id="marsh-synthetic", name="Synthetic enterprise dataset", entities=entities, relations=relations)
    store.put("datasets",dataset.id,dataset.model_dump(),ignore=True)
    for scenario in catalog():
        store.put("scenarios",scenario.id,scenario.model_dump(),ignore=True)
    # Stable example run makes the dashboard useful on first launch.
    tid = security.tenant()
    rid = "demo-claims-" + hashlib.sha256(tid.encode()).hexdigest()[:16]
    if not store.run(rid):
        result = execute(catalog()[0],dataset)
        try:
            store.enqueue("claims-review",dataset.id,rid)
        except Exception:
            if store.run(rid): return
            raise
        store.finish(rid,result)

def get_dataset(id):
    value = store.get("datasets",id)
    if value is None: raise KeyError("Dataset not found")
    return Dataset.model_validate(value)

def get_scenario(id):
    value = store.get("scenarios",id)
    if value is None: raise KeyError("Scenario not found")
    return Scenario.model_validate(value)

def register_dataset(dataset):
    validate_dataset(dataset.entities,dataset.relations,registry())
    store.put("datasets",dataset.id,dataset.model_dump())
    return {"id":dataset.id,"entities":len(dataset.entities),"relations":len(dataset.relations)}

def register_scenario(scenario):
    validate_scenario(scenario,registry())
    store.put("scenarios",scenario.id,scenario.model_dump())
    return scenario.model_dump()

def submit(request,idempotency_key=None):
    get_scenario(request.scenario_id)
    get_dataset(request.dataset_id)
    return store.enqueue(request.scenario_id,request.dataset_id,idempotency_key=idempotency_key)

def process_one():
    job = store.claim()
    if not job: return False
    if job.get("skipped"): return True
    context = security.tenant_context.set(job["tenant"])
    stop = threading.Event()
    def heartbeat():
        while not stop.wait(30):
            try:
                if not store.renew(job): return
            except Exception:
                log.exception("Lease renewal failed")
    pulse = threading.Thread(target=heartbeat,daemon=True)
    pulse.start()
    try:
        result = execute(get_scenario(job["scenario_id"]),get_dataset(job["dataset_id"]),registry())
        store.finish(job["id"],result,job=job)
    except (OperationalError,TimeoutError):
        log.exception("Transient run failure: %s",job["id"])
        store.retry(job)
    except Exception:
        log.error("Run failed: %s",job["id"])
        store.finish(job["id"],error="Execution failed; check server logs.",job=job)
    finally:
        stop.set()
        pulse.join(timeout=2)
        security.tenant_context.reset(context)
    return True

async def worker(stop):
    while not stop.is_set():
        try:
            busy = await asyncio.to_thread(process_one)
        except Exception:
            log.exception("Worker polling failed")
            busy = False
        if not busy:
            try: await asyncio.wait_for(stop.wait(),timeout=0.5)
            except TimeoutError: pass

def overview(dataset_id="marsh-synthetic"):
    dataset = get_dataset(dataset_id)
    scenarios = store.list_items("scenarios")
    run_count, latest_id = store.run_stats(dataset_id)
    types = {}
    for e in dataset.entities:
        types[e.type] = types.get(e.type, 0) + 1
    latest = store.run(latest_id) if latest_id else None
    result = latest["result"] if latest else None
    return {"entity_count":sum(types.values()),"type_count":len(types),"types":types,
            "scenario_count":len(scenarios),"run_count":run_count,
            "latest_run": {"id":latest["id"],"scenario_id":latest["scenario_id"],
                "scanned":result["scanned"],"findings":len(result["findings"])} if latest else None}

def graph(dataset_id, focus=None):
    dataset = get_dataset(dataset_id)
    by_id = {e.id:e for e in dataset.entities}
    if focus is None:
        focus = next((e.id for e in dataset.entities if e.type=="Claim"),dataset.entities[0].id)
    if focus not in by_id: raise KeyError("Entity not found")
    edges = [r for r in dataset.relations if r.source==focus or r.target==focus][:40]
    ids = {focus} | {r.source for r in edges} | {r.target for r in edges}
    return {"focus":focus,"nodes":[by_id[i].model_dump() for i in sorted(ids)],
            "edges":[r.model_dump() for r in edges]}

def entities(dataset_id, type=None, offset=0, limit=50):
    dataset = get_dataset(dataset_id)
    items = [e.model_dump() for e in dataset.entities if not type or e.type==type]
    return {"total":len(items),"items":items[offset:offset+limit]}

def schema_graph(dataset_id):
    dataset = get_dataset(dataset_id)
    types = {e.id:e.type for e in dataset.entities}
    counts = {}
    for type in types.values(): counts[type] = counts.get(type,0)+1
    links = {}
    for edge in dataset.relations:
        key = (types[edge.source],types[edge.target],edge.relation)
        links[key] = links.get(key,0)+1
    return {"nodes":[{"type":k,"count":v} for k,v in counts.items()],
            "edges":[{"source":k[0],"target":k[1],"relation":k[2],"count":v} for k,v in links.items()]}

def register_type(body):
    types, relations = registry()
    if body.name in types or body.name in relations: raise ValueError("Ontology name already exists")
    field_kinds = {f:k for fields in types.values() for f,k in fields.items()}
    if any(f in field_kinds and field_kinds[f] != k for f,k in body.fields.items()):
        raise ValueError("Field datatype conflicts with existing ontology")
    if set(body.fields) & set(relations): raise ValueError("Field conflicts with a relationship")
    store.add_ontology("type",body.name,body.model_dump())
    return body.model_dump()

def register_relation(body):
    types, relations = registry()
    if body.name in relations or body.name in types or any(body.name in f for f in types.values()):
        raise ValueError("Ontology name already exists")
    if body.source not in types or body.target not in types: raise ValueError("Unknown endpoint type")
    store.add_ontology("relation",body.name,body.model_dump())
    return body.model_dump()
