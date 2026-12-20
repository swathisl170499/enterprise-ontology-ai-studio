"""Asynchronous REST adapter for the ontology studio."""
import asyncio
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from . import service, store, intelligence, semantic
from .catalog import registry
from .models import Dataset, Scenario, RunRequest, Review, OntologyType, OntologyRelation
from pydantic import BaseModel, Field

@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(service.seed)
    stop = asyncio.Event()
    task = asyncio.create_task(service.worker(stop))
    yield
    stop.set()
    await task

app = FastAPI(title="Enterprise Ontology AI Studio",version="1.0.0",lifespan=lifespan)
WEB = Path(__file__).resolve().parent.parent / "web"
app.mount("/assets",StaticFiles(directory=WEB),name="assets")

@app.exception_handler(KeyError)
async def missing(request, exc):
    return JSONResponse({"detail":str(exc.args[0])},status_code=404)

@app.exception_handler(ValueError)
async def invalid(request, exc):
    return JSONResponse({"detail":str(exc)},status_code=422)

@app.exception_handler(sqlite3.IntegrityError)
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
async def start(body: RunRequest):
    return {"id":await asyncio.to_thread(service.submit,body),"status":"queued"}

@app.get("/api/v1/runs/{id}")
async def read_run(id: str):
    result = await asyncio.to_thread(store.run,id)
    if result is None: raise KeyError("Run not found")
    return result

def save_review(id, entity_id, body):
    run = store.run(id)
    if not run or not run["result"]: raise KeyError("Completed run not found")
    if not any(f["entity_id"]==entity_id for f in run["result"]["findings"]):
        raise KeyError("Finding not found")
    store.review(id,entity_id,body.decision,body.reason)
    return {"status":"saved"}

@app.put("/api/v1/runs/{id}/reviews/{entity_id}")
async def review(id: str, entity_id: str, body: Review):
    return await asyncio.to_thread(save_review,id,entity_id,body)

@app.get("/api/v1/datasets/{id}/schema-graph")
async def schema_graph(id: str):
    return await asyncio.to_thread(service.schema_graph,id)


class SearchRequest(BaseModel):
    text: str = Field(min_length=3,max_length=500)

@app.get("/api/v1/capabilities")
async def capabilities():
    return intelligence.CAPABILITIES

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
