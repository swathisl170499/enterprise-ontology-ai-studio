"""Asynchronous REST adapter for the ontology studio."""
import asyncio
import logging
import httpx
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query, Request, Header
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from . import service, store, intelligence, semantic, config, database
from sqlalchemy.exc import IntegrityError
from .middleware import StudioMiddleware
from .telemetry import configure
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from .catalog import registry
from .models import Dataset, Scenario, RunRequest, Review, OntologyType, OntologyRelation
from pydantic import BaseModel, Field

@asynccontextmanager
async def lifespan(app):
    configure()
    config.validate()
    if not config.production() and config.database_url().startswith("sqlite:"):
        await asyncio.to_thread(database.migrate)
    await asyncio.to_thread(database.check_schema)
    if config.auth_mode()=="dev" and not config.production():
        await asyncio.to_thread(service.seed)
    stop = asyncio.Event()
    task = asyncio.create_task(service.worker(stop)) if config.embedded_worker() else None
    yield
    stop.set()
    if task: await task

app = FastAPI(title="Enterprise Ontology AI Studio",version="2.0.0",lifespan=lifespan,
              docs_url=None,redoc_url=None)
app.add_middleware(StudioMiddleware)
WEB = Path(__file__).resolve().parent.parent / "web"
app.mount("/assets",StaticFiles(directory=WEB),name="assets")

@app.exception_handler(KeyError)
async def missing(request, exc):
    return JSONResponse({"detail":str(exc.args[0])},status_code=404)

@app.exception_handler(ValueError)
async def invalid(request, exc):
    return JSONResponse({"detail":str(exc)},status_code=422)

@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return JSONResponse({"detail":"Identifier already exists"},status_code=409)

@app.get("/",include_in_schema=False)
async def index():
    return FileResponse(WEB/"index.html")

@app.get("/api/v1/health")
async def health():
    return {"status":"ok"}

@app.get("/api/v1/overview")
async def overview(dataset_id: str="marsh-synthetic"):
    return await asyncio.to_thread(service.overview,dataset_id)

@app.get("/api/v1/ontology")
async def ontology():
    types, relations = await asyncio.to_thread(registry)
    return {"types":types,"relations":relations}

@app.get("/api/v1/datasets")
async def datasets():
    items = await asyncio.to_thread(store.list_items,"datasets")
    return [{"id":d["id"],"name":d["name"],"entity_count":len(d["entities"])} for d in items]

@app.post("/api/v1/datasets",status_code=201)
async def add_dataset(body: Dataset):
    return await asyncio.to_thread(service.register_dataset,body)

@app.get("/api/v1/datasets/{id}/entities")
async def entities(id: str, type: str | None=None, offset: int=Query(0,ge=0), limit: int=Query(50,ge=1,le=200)):
    return await asyncio.to_thread(service.entities,id,type,offset,limit)

@app.get("/api/v1/datasets/{id}/graph")
async def graph(id: str, focus: str | None=None):
    return await asyncio.to_thread(service.graph,id,focus)

@app.get("/api/v1/scenarios")
async def scenarios():
    return await asyncio.to_thread(store.list_items,"scenarios")

@app.post("/api/v1/scenarios",status_code=201)
async def add_scenario(body: Scenario):
    return await asyncio.to_thread(service.register_scenario,body)

@app.get("/api/v1/runs")
async def runs():
    return await asyncio.to_thread(store.recent)

@app.post("/api/v1/runs",status_code=202)
async def start(body: RunRequest, idempotency_key: str | None=Header(None, max_length=100)):
    return {"id":await asyncio.to_thread(service.submit,body,idempotency_key),"status":"queued"}

@app.get("/api/v1/runs/{id}")
async def read_run(id: str):
    result = await asyncio.to_thread(store.run,id)
    if result is None: raise KeyError("Run not found")
    return result

def save_review(id, entity_id, body, actor):
    run = store.run(id)
    if not run or not run["result"]: raise KeyError("Completed run not found")
    if not any(f["entity_id"]==entity_id for f in run["result"]["findings"]):
        raise KeyError("Finding not found")
    store.review(id,entity_id,body.decision,body.reason,actor)
    return {"status":"saved"}

@app.put("/api/v1/runs/{id}/reviews/{entity_id}")
async def review(id: str, entity_id: str, body: Review, request: Request):
    return await asyncio.to_thread(save_review,id,entity_id,body,request.state.principal.subject)

@app.get("/api/v1/datasets/{id}/schema-graph")
async def schema_graph(id: str):
    return await asyncio.to_thread(service.schema_graph,id)


class SearchRequest(BaseModel):
    text: str = Field(min_length=3,max_length=500)

@app.get("/api/v1/capabilities")
async def capabilities():
    return {**intelligence.CAPABILITIES,"llm_drafting":proposals.enabled()}

@app.post("/api/v1/scenario-suggestions")
async def suggestions(body: SearchRequest):
    return await asyncio.to_thread(intelligence.suggest,body.text)


@app.get("/api/v1/ontology/turtle",response_class=PlainTextResponse)
async def export_ontology():
    return PlainTextResponse(semantic.ontology(await asyncio.to_thread(registry)),media_type="text/turtle")

@app.get("/api/v1/ontology/shapes",response_class=PlainTextResponse)
async def export_shapes():
    return PlainTextResponse(semantic.shapes(await asyncio.to_thread(registry)),media_type="text/turtle")

@app.get("/api/v1/datasets/{id}/turtle",response_class=PlainTextResponse)
async def export_dataset(id: str):
    dataset = await asyncio.to_thread(service.get_dataset,id)
    return PlainTextResponse(await asyncio.to_thread(semantic.dataset_turtle,dataset,await asyncio.to_thread(registry)),media_type="text/turtle")

@app.get("/api/v1/runs/{id}/provenance",response_class=PlainTextResponse)
async def export_provenance(id: str):
    run = await asyncio.to_thread(store.run,id)
    if not run: raise KeyError("Run not found")
    return PlainTextResponse(semantic.provenance(run),media_type="text/turtle")

@app.post("/api/v1/ontology/types",status_code=201)
async def add_type(body: OntologyType):
    return await asyncio.to_thread(service.register_type,body)

@app.post("/api/v1/ontology/relations",status_code=201)
async def add_relation(body: OntologyRelation):
    return await asyncio.to_thread(service.register_relation,body)

@app.get("/api/v1/auth/config")
async def auth_config():
    return config.public_auth()

@app.get("/api/v1/ready")
async def ready():
    await asyncio.to_thread(database.check_schema)
    return {"status":"ready"}

@app.get("/metrics",include_in_schema=False)
async def metrics():
    from fastapi.responses import Response
    return Response(generate_latest(),media_type=CONTENT_TYPE_LATEST)

@app.post("/api/v1/workspace/bootstrap",status_code=201)
async def bootstrap():
    await asyncio.to_thread(service.seed)
    return {"status":"initialized","dataset_id":"marsh-synthetic"}

@app.get("/docs",include_in_schema=False)
async def docs():
    return FileResponse(WEB/"docs.html")

from . import imports, proposals
from .models import ImportRequest, ProposalRequest

@app.post("/api/v1/imports/tabular",status_code=201)
async def import_tabular(body: ImportRequest):
    dataset=await asyncio.to_thread(imports.convert,body)
    return await asyncio.to_thread(service.register_dataset,dataset)

@app.post("/api/v1/scenario-proposals")
async def draft_scenario(body: ProposalRequest):
    if not proposals.enabled(): raise HTTPException(503,"LLM drafting is not configured")
    try:
        return await asyncio.to_thread(proposals.propose,body.requirement)
    except (httpx.HTTPError,KeyError,IndexError,TypeError,RuntimeError):
        raise HTTPException(502,"Model service unavailable or invalid response")

@app.get("/api/v1/audit")
async def audit(offset: int=Query(0,ge=0),limit: int=Query(50,ge=1,le=200)):
    return await asyncio.to_thread(store.audit_page,offset,limit)

from . import knowledge
from .models import KnowledgeDocument, KnowledgeQuery

@app.post("/api/v1/knowledge/documents",status_code=201)
async def add_document(body: KnowledgeDocument):
    return await asyncio.to_thread(knowledge.ingest,body)

@app.post("/api/v1/knowledge/search")
async def search_documents(body: KnowledgeQuery):
    return await asyncio.to_thread(knowledge.search,body.query,body.limit)

@app.post("/api/v1/knowledge/answer")
async def answer_documents(body: KnowledgeQuery):
    if not proposals.enabled(): raise HTTPException(503,"Model service is not configured")
    try:
        return await asyncio.to_thread(knowledge.answer,body.query,body.limit)
    except (httpx.HTTPError,KeyError,IndexError,TypeError,RuntimeError):
        raise HTTPException(502,"Model service unavailable or invalid response")

from . import mapping, evaluation

@app.post("/api/v1/mapping/preview")
async def mapping_preview(body: mapping.MappingSpec):
    report,_=await asyncio.to_thread(mapping.preview,body)
    return report

@app.post("/api/v1/mapping/publish",status_code=201)
async def mapping_publish(body: mapping.PublishRequest):
    return await asyncio.to_thread(mapping.publish,body)

@app.get("/api/v1/mapping/lineage/{dataset_id}")
async def mapping_lineage(dataset_id: str):
    value=await asyncio.to_thread(store.read_record,database.mappings,dataset_id)
    if value is None: raise KeyError("No mapping lineage recorded for this dataset")
    return value

@app.post("/api/v1/model-evaluations",status_code=201)
async def evaluate_model(body: evaluation.EvaluationRequest):
    return await asyncio.to_thread(evaluation.evaluate,body)

@app.get("/api/v1/model-evaluations")
async def model_evaluations():
    return await asyncio.to_thread(store.records,database.evaluations)

@app.post("/api/v1/mapping/suggestions")
async def mapping_suggestions(body: mapping.MappingSpec):
    return await asyncio.to_thread(mapping.suggest,body)

@app.post("/api/v1/mapping/sheet")
async def mapping_sheet(body: mapping.MappingSheet):
    return await asyncio.to_thread(mapping.read_sheet,body)

from . import checks

@app.post("/api/v1/acceptance-checks")
async def acceptance_checks():
    return await asyncio.to_thread(checks.run)

def pipeline_status(dataset_id):
    dataset=service.get_dataset(dataset_id)
    lineage=store.read_record(database.mappings,dataset_id)
    latest=store.latest_for_dataset(dataset_id)
    run=store.run(latest["id"]) if latest else None
    result=run["result"] if run else None
    return {"dataset_id":dataset_id,"entities":len(dataset.entities),"relations":len(dataset.relations),
        "mapping":lineage,"latest_run":latest,"scanned":result["scanned"] if result else None,
        "findings":len(result["findings"]) if result else None,
        "review_events":len(run["reviews"]) if run else 0,
        "model_version":result["model_version"] if result else None}

@app.get("/api/v1/pipeline/{dataset_id}")
async def pipeline(dataset_id: str):
    return await asyncio.to_thread(pipeline_status,dataset_id)

@app.post("/api/v1/mapping/ai-suggestions")
async def mapping_ai_suggestions(body: mapping.MappingSpec):
    if not proposals.enabled(): raise HTTPException(503,"Model is not configured")
    try:
        return await asyncio.to_thread(mapping.ai_suggest,body)
    except (httpx.HTTPError,KeyError,IndexError,TypeError,RuntimeError):
        raise HTTPException(502,"Model service unavailable or invalid response")
