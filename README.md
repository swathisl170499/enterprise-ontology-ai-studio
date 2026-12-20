# Enterprise Ontology AI Studio

A working, local-first platform prototype for configuring business ontologies, mapping datasets, running rules and ML scoring, and reviewing evidence through a web dashboard.

![Architecture](docs/architecture.svg)

## Run locally

Python 3.12 is recommended.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn studio.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 for the studio and /docs for the interactive REST reference. The first launch seeds a fictional enterprise dataset and an example claims run. The database defaults to `studio.sqlite`. Set `STUDIO_DB` to change its path.

```bash
docker compose up --build
```

Compose binds to loopback and persists data in a named volume. Removing the volume deletes the stored workspace.

## Explore the product

- **Overview** shows the selected dataset, interactive ontology map, scenario runner and recent findings.
- **Ontology explorer** inspects entities and relationships, imports JSON, and registers new types and relationships.
- **Scenario studio** creates rules, duplicates configurations and searches existing templates using TF-IDF.
- **Run history** shows queued, running, completed and failed jobs. Review findings and append decisions with reasons.
- **Semantic exports** provide OWL ontology, SHACL shapes, RDF instance data and PROV run provenance in Turtle.

The sample includes 489 fictional entities across claims, policies, invoices, projects, systems and business units. Values and injected exceptions are generated reproducibly. No company data is included.

See [use cases and extension steps](docs/use-cases.md) and the [editable architecture diagram](docs/architecture.mmd).

## REST API

All API routes are under `/api/v1`. The API uses async request handlers, offloads blocking database operations and runs analysis in a background worker. Submission returns HTTP 202 with a run ID.

```bash
curl -X POST http://127.0.0.1:8000/api/v1/runs \
  -H 'Content-Type: application/json' \
  -d '{"scenario_id":"claims-review","dataset_id":"marsh-synthetic"}'
curl http://127.0.0.1:8000/api/v1/runs/RUN_ID
curl -X PUT http://127.0.0.1:8000/api/v1/runs/RUN_ID/reviews/CLM-0001 \
  -H 'Content-Type: application/json' \
  -d '{"decision":"investigate","reason":"Verify policy limit"}'
```

Other endpoints include

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /ontology | Current type and relation definitions |
| POST | /ontology/types | Register an entity type |
| POST | /ontology/relations | Register a typed relationship |
| GET, POST | /datasets | List or import datasets |
| GET | /datasets/{id}/entities | Page entities by type |
| GET | /datasets/{id}/graph?focus={entity} | Inspect neighboring entities |
| GET | /datasets/{id}/schema-graph | Aggregate type relationships |
| GET, POST | /scenarios | List or register immutable scenarios |
| POST | /scenario-suggestions | Rank templates from a text query |
| GET, POST | /runs | List or submit runs |
| GET | /runs/{id} | Read status, findings and reviews |
| PUT | /runs/{id}/reviews/{entity_id} | Append a review event |
| GET | /ontology/turtle | Export OWL vocabulary |
| GET | /ontology/shapes | Export SHACL shapes |
| GET | /datasets/{id}/turtle | Export RDF instances |
| GET | /runs/{id}/provenance | Export PROV evidence links |
| GET | /capabilities | Inspect registered AI, ML and workflow metadata |

Import [the example dataset](examples/enterprise-sample.json) with POST /datasets. Dataset IDs and scenario IDs must be unique. A schema extension is additive. Register a new name to change a definition.

## ML and AI behavior

Built-in scenarios use an Isolation Forest fitted on independently generated synthetic normal samples. For new numeric types with at least eight records, the model fits the submitted dataset itself. Smaller custom datasets use rules only. Dataset-fitted scores are exploratory and require separate validation before operational use.

The AI search ranks existing scenarios using TF-IDF. It does not generate new policies or call an external LLM. Rules and model flags produce review candidates. The workflow never executes external business actions.

The application validates data using typed Python constraints and relationship checks. OWL and SHACL exports support interoperability. An external OWL reasoner or SHACL validator is not bundled.

## Project structure

| Path | Responsibility |
| --- | --- |
| studio/api.py | Async REST endpoints and lifecycle |
| studio/catalog.py | Ontology registry and validation |
| studio/data.py | Reproducible synthetic data |
| studio/engine.py | Rules and anomaly scoring |
| studio/intelligence.py | Capability metadata and template search |
| studio/semantic.py | Turtle exports |
| studio/service.py | Application orchestration |
| studio/store.py | SQLite persistence and run queue |
| web/ | Responsive dashboard and editors |
| tests/ | Domain and API integration tests |
| docs/ | Architecture and use cases |

## Verification

```bash
python -m unittest discover -s tests -v
node --check web/app.js
```

CI runs both checks. Tests cover validation, reproducibility, graph navigation, asynchronous execution, review history, schema extension and semantic exports.

## Deployment boundary

This is a single-host prototype. The embedded worker recovers interrupted runs when the application starts. Run one application process per SQLite database. Back up the database using SQLite's backup API.

The prototype has no authentication, tenant isolation, encryption at rest or external action approvals. Keep it on loopback and use synthetic or approved anonymized data. Before an enterprise pilot, add identity and authorization, tenant-scoped storage, encrypted transport and storage, request limits, audit retention, monitoring, a distributed worker queue and model validation with domain owners.
