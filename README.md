# Enterprise Ontology AI Studio

A deployment-oriented, multi-tenant ontology and AI workflow platform. Define business concepts, map source data, run rules and ML scoring, retrieve evidence and review results in a web workspace.

![Architecture](docs/architecture.svg)

## Try the local stack

```bash
docker compose up --build
```

Open http://localhost:8000. The local Compose stack starts PostgreSQL, runs the schema migration, starts the API and worker, and seeds fictional examples. It binds the UI to loopback. Its development authentication and passwords are for local use only.

For a lightweight development run without Docker:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn studio.api:app --host 127.0.0.1 --port 8000
```

Development defaults to SQLite and an embedded worker. Do not expose this mode to a network. Open `/docs` for the interactive REST explorer and `/openapi.json` for the API contract.

## New mapping and evaluation workbench

Open **Mapping workbench** to upload JSON or XML, test paths and preview coverage before publishing. **Processing dashboard**, **Lineage graph**, **Model evaluation** and **Acceptance tests** expose the workflow and evidence.

![Mapping and evaluation workflow](docs/workbench.svg)

Start with the [step-by-step walkthrough](docs/workbench.md) and [workflow diagram](docs/workflow.mmd). Mapping supports a restricted path syntax. Model evaluation requires independent labels for meaningful real-world performance estimates.

## Product capabilities

- **Ontology explorer** registers types and relationships, maps source fields and exports OWL, RDF and SHACL in Turtle.
- **Scenario studio** configures rules and model features. Optional model-assisted drafting returns a validated proposal for human editing and approval.
- **Knowledge library** ingests text or text-based PDFs, retrieves cited passages and optionally answers using a configured model.
- **Execution** uses a PostgreSQL-backed job queue, leased workers, retries, idempotency keys and persistent review events.
- **Governance** verifies OIDC access tokens, enforces roles, scopes data to a tenant and records mutation and review events.
- **Operations** include readiness checks, Prometheus metrics, structured request logs, a non-root container and Kubernetes deployment templates.

The synthetic workspace contains 489 entities covering claims, policies, invoices, projects, systems and business units. Example files live in [examples](examples). No actual Marsh data is included.

## Example workflow

1. Select **Invoice controls** in Overview and run it against the synthetic dataset.
2. Inspect a finding, its rule evidence and model score. Record a review decision.
3. In Ontology explorer, import [invoices.csv](examples/invoices.csv). Map the source columns to the Invoice fields.
4. Add [claims-policy.txt](examples/claims-policy.txt) to the Knowledge library and search for policy limits.
5. Create a new type, relationship and scenario. Import a JSON dataset matching the new schema and run it.

The built-in Isolation Forest uses synthetic normal training data. New types use a dataset-fitted exploratory baseline when at least eight records are available. Smaller datasets use rules only. Scores are not probabilities or evidence of fraud. Validate models with representative, independently labelled data before operational use.

## REST API

All application endpoints are under `/api/v1`. In OIDC mode, send `Authorization: Bearer ACCESS_TOKEN`. The tenant and roles come from the verified token.

```bash
curl -X POST http://localhost:8000/api/v1/runs \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: invoice-demo-001' \
  -d '{"scenario_id":"invoice-control","dataset_id":"marsh-synthetic"}'
curl http://localhost:8000/api/v1/runs/RUN_ID
```

| Endpoint | Purpose |
| --- | --- |
| GET /ontology | Current type and relationship registry |
| POST /ontology/types, /ontology/relations | Register immutable definitions |
| GET, POST /datasets | List and import JSON datasets |
| POST /imports/tabular | Map base64 CSV or XLSX into an ontology type |
| GET, POST /scenarios | List and register scenarios |
| POST /scenario-suggestions | Rank existing templates |
| POST /scenario-proposals | Draft a scenario using the configured model |
| POST /runs | Queue a run, returns HTTP 202 |
| GET /runs/{id} | Read status, findings and reviews |
| PUT /runs/{id}/reviews/{entity_id} | Append a review decision |
| POST /knowledge/documents | Ingest text or base64 PDF |
| POST /knowledge/search, /knowledge/answer | Retrieve passages or request a cited AI answer |
| GET /ontology/turtle, /ontology/shapes | Export ontology and validation shapes |
| GET /datasets/{id}/turtle, /runs/{id}/provenance | Export data and run provenance |
| GET /audit | Administrator audit history |
| POST /workspace/bootstrap | Administrator opt-in synthetic workspace |
| GET /health, /ready | Liveness and database readiness |

CSV/XLSX imports accept a 5 MiB file, a type, ID and label column names, and a mapping from ontology fields to source columns. PDF ingestion supports text extraction, up to 100 pages and 50,000 extracted characters. Scanned PDFs require external OCR. Documents and datasets are immutable after registration.

## Production deployment

Read the [deployment and operations runbook](docs/operations.md) before deploying. The supplied manifests require organization-specific identity, TLS, secrets, database provisioning and security review.

1. Provision PostgreSQL and separate migration and runtime roles. The runtime role must not own tables, be a superuser or have BYPASSRLS.
2. Configure OIDC issuer, audience, JWKS and public-client PKCE endpoints using [.env.example](.env.example) as a template. Configure a TLS ingress and an approved identity provider.
3. Run migrations with the migration role, then start API and worker deployments using the restricted runtime role.
4. Provision tenant claims and roles in the identity provider. An administrator can initialize synthetic examples per tenant.
5. Validate tenant isolation, recovery, load limits and business policies in staging.

Production mode refuses SQLite, development authentication and embedded workers. It checks forced PostgreSQL row security and rejects roles with ownership or audit mutation privileges. Use the [Kubernetes templates](deploy/k8s) after replacing image and secret references.

## AI data handling

AI drafting and answers are disabled until `LLM_BASE_URL` and `LLM_MODEL` are configured. In production the endpoint must use HTTPS. Only enable an organization-approved model endpoint. Explicit draft requests send the requirement and ontology field names. Explicit answer requests send the question and retrieved passages. The model has no tools and cannot execute actions or save scenarios. Citation IDs are validated against retrieved passages, but factual accuracy still requires human review.

## Verification

```bash
python -m unittest discover -s tests -v
node --check web/app.js
node --check web/workbench.js
node --check web/auth.js
node --check web/docs.js
```

CI includes PostgreSQL RLS and queue integration tests, Python tests, JavaScript syntax checks and a container build. The PostgreSQL test is skipped locally unless `STUDIO_TEST_POSTGRES_ADMIN_URL` points to a disposable database with role-creation privileges. Never point this test at a shared or production database.

## Architecture and limitations

See the [editable diagram](docs/architecture.mmd), [use cases](docs/use-cases.md) and [operations guide](docs/operations.md). OWL and SHACL are exported for interoperability; runtime validation uses typed constraints and relationship checks. The platform does not bundle a general OWL reasoner. The worker executes read-only analysis and records human review decisions. It does not make payments or modify source systems.

This is a production-oriented implementation requiring organization-specific acceptance testing. It has no built-in source-system credentials, OCR, external action connectors or automatic model retraining.
