# Deployment and operations

## Configuration

| Variable | Meaning |
| --- | --- |
| STUDIO_ENV | development, test or production |
| DATABASE_URL | SQLAlchemy URL, e.g. postgresql+psycopg://... |
| STUDIO_AUTH_MODE | dev or oidc |
| STUDIO_EMBEDDED_WORKER | true for local development only |
| OIDC_ISSUER | Exact access-token issuer |
| OIDC_AUDIENCE | API audience |
| OIDC_JWKS_URL | HTTPS signing-key endpoint |
| OIDC_AUTHORIZATION_URL, OIDC_TOKEN_URL | Public OIDC endpoints |
| OIDC_CLIENT_ID, OIDC_REDIRECT_URI, OIDC_SCOPE | Public PKCE client settings |
| OIDC_TENANT_CLAIM, OIDC_ROLES_CLAIM | Claim names, default tenant_id and roles |
| LLM_BASE_URL, LLM_MODEL, LLM_API_KEY | Optional approved JSON-capable model endpoint |

Configure the identity provider to issue **access tokens** with RS256, issuer, audience, expiry, issued-at, subject, tenant ID and a string-array roles claim. Register the exact HTTPS root redirect URI for the public client. Enable authorization code with PKCE and token endpoint CORS for the UI origin. The browser stores the access token in session storage until sign-out or expiry. Sign in again when it expires. Use short token lifetimes and TLS.

## Roles

| Role | Access |
| --- | --- |
| viewer | Read workspace, search evidence, request cited answers |
| editor | Viewer access plus register types, datasets, scenarios and submit runs |
| reviewer | Viewer access plus record review decisions |
| admin | All workspace operations, bootstrap and audit access |

Assign roles through the identity provider. A subject belongs to exactly the tenant in its verified token. Do not accept tenant IDs from request headers. Configure your gateway for rate limits, concurrency limits, TLS and access logs with appropriate redaction.

## PostgreSQL

Provision a migration role that owns the schema and a separate non-owner runtime role. The runtime role must not be a member of the owner role, superuser or have BYPASSRLS. Set a strong secret and use TLS with certificate verification.

Run the migration with the migration URL and the same production configuration as the application. Set `STUDIO_APP_ROLE` to the runtime role name to apply limited grants.

```bash
python -m studio.migrate
```

The migration creates tables, indexes, forced row-level policies and grants. It grants only SELECT and INSERT on audit, review, dataset, scenario, ontology and document tables. The queue contains routing metadata, and the runtime role can update queue state. The API checks RLS and privileges at startup in production. Run migrations once per release before rolling out API and workers.

Start the API and workers separately.

```bash
uvicorn studio.api:app --host 0.0.0.0 --port 8000 --no-access-log
python -m studio.worker
```

Workers claim rows using PostgreSQL SKIP LOCKED, renew leases every 30 seconds and fence completion with a token. Expired jobs can be reclaimed. Transient database errors retry with backoff up to three attempts. A failed run can be submitted again with a new idempotency key. Queue state is durable across process restarts.

## Kubernetes

The templates in deploy/k8s are examples. Build and scan an image, pin its digest, provision the studio-runtime Secret and configure a TLS ingress. Run the migration as a separate job with the migration secret before applying the API and worker deployments. Restrict database and model egress with network policy. Configure backup, restore, autoscaling and alerting with your platform team.

## Legacy data

The v1 SQLite schema is separate from the v2 schema. Back up the source and target first. Import into an empty tenant using the restricted runtime role after migrations.

```bash
python -m studio.import_legacy --source studio.sqlite --tenant TENANT_ID
python -m studio.import_legacy --source studio.sqlite --tenant TENANT_ID --apply
```

The first command validates and reports counts. The second imports atomically. Interrupted v1 runs are marked failed for resubmission. Review imported records before enabling users.

## Observability and recovery

`/metrics` requires an administrator bearer token in OIDC mode. Scrape through a protected internal monitoring path. Metrics include HTTP count and latency. Logs contain request IDs, method, status and duration without bodies or tokens. Audit events record actor, operation and resource. Database grants prevent the runtime role from changing audit and review rows.

Monitor database availability, queue age, worker restarts, failed runs, model quality and storage growth. Back up PostgreSQL with tested point-in-time recovery. Retain audit records according to policy. Use external monitoring for worker and queue health. Configure database connection limits for the number of replicas.

## Model and document safety

Enable model calls only after approval of the endpoint and data handling. No model is called by default. Retrieved passages are untrusted context. Citation checking cannot guarantee factual correctness. Review all generated drafts and answers. Do not use model scores for automatic adverse decisions.

Uploads are size bounded. Spreadsheet formulas are rejected. PDF parsing is limited by input size and page count, but untrusted documents should also be scanned and processed in a resource-isolated environment before ingestion. Define data retention and deletion procedures before loading sensitive records.
