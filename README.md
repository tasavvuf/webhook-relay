# Webhook Relay & Inspector

[![CI](https://github.com/tasavvuf/webhook-relay/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/tasavvuf/webhook-relay/actions/workflows/ci.yml)

Register a destination, send a signed webhook and inspect each delivery from a React console. The API acknowledges new events with HTTP 202. The background worker retries failed deliveries and the inspector lets you replay an event.

## How a webhook moves

```mermaid
flowchart LR
    Sender -->|POST /api/ingest/slug| API[FastAPI]
    UI[React inspector] -->|Inspect or replay| API
    API --> Verify{Valid signature?}
    Verify -->|No| Reject[401]
    Verify -->|Yes or unsigned route| DB[(PostgreSQL or SQLite)]
    DB -->|Existing key| Duplicate[200 duplicate_ignored]
    DB -->|New event| Task[202 and background task]
    Task --> Worker[httpx worker]
    Worker -->|POST with relay event ID| Target[Target or demo sink]
    Worker -->|Attempts and outcome| DB
```

The signature covers the raw bytes. A unique constraint on endpoint and idempotency key prevents duplicate inserts. With no key, the relay hashes the slug and body. The worker allows three attempts by default, waiting two and four seconds between attempts. A timeout can occur after a destination has processed the event, so receivers should deduplicate the relay event ID too.

**Use synthetic data.** The inspector exposes stored headers, payloads and signing secrets to its users. The current application has no management authentication or destination allowlist. Restrict access and outbound traffic before handling private data. In-process background tasks can be interrupted by restarts.

## Run with Docker

Use Linux or WSL with Git, Bash, Docker Engine with BuildKit, Docker Compose v2.20+, GNU coreutils, util-linux (`flock`), OpenSSL, curl and jq. From a fresh clone run the following at the repository root.

```bash
scripts/setup.sh
scripts/start.sh
scripts/healthcheck.sh
scripts/smoke-test.sh
```

Open [the console](http://localhost:5173) and choose **Load Live Demo**. The built-in sink handles successful and failing deliveries locally. Watch the second endpoint retry, then replay it. The API also serves [Swagger UI](http://127.0.0.1:8000/docs).

```bash
curl -fsS http://127.0.0.1:8000/health/live
curl -fsS http://127.0.0.1:8000/health/ready
docker compose --env-file .relay/webhook-relay/local.env ps
scripts/stop.sh
```

Liveness checks the process. Readiness runs a database query with a two-second deadline and returns 503 on failure. The original `/health` remains available. Compose binds both published ports to loopback. Postgres is internal and persists in a named volume. Keep the generated, ignored `.relay/` directory with that volume. No Neon credentials are needed.

## Configuration

| Variable | Where it belongs | Purpose |
| --- | --- | --- |
| `RELAY_PROJECT`, `RELAY_PORT`, `RELAY_UI_PORT` | Shell | Local Compose project and host ports, defaulting to `webhook-relay`, `8000` and `5173`. Export overrides before running the scripts. |
| `RELAY_DB_PASSWORD` | Generated local.env | Random local password. Setup reuses it across restarts. |
| `RELAY_IMAGE` | Set by deployment scripts | Backend tag. Development uses `webhook-relay:dev`. |
| `RELAY_PROXY_TARGET`, `VITE_RELAY_PORT` | Set by Compose | Vite service address and browser-facing API port. |
| `DATABASE_URL` | Backend | SQLite by default, internal PostgreSQL in Compose, pooled Neon URL on Render. |
| `DATABASE_URL_UNPOOLED` | Backend | Optional direct URL for table creation. Use the same database as the pooled URL. |
| `PORT` | Backend container or Render | Uvicorn listener, default 8000 in the container. |
| `CORS_ORIGINS`, `CORS_ORIGIN_REGEX` | Backend | Allowed origins and optional pattern. Restrict the default Vercel wildcard for private use. |
| `DELIVERY_TIMEOUT_SECONDS`, `MAX_DELIVERY_ATTEMPTS`, `BACKOFF_BASE_SECONDS` | Backend | Defaults of 10 seconds, 3 attempts and base 2. |
| `VITE_API_BASE_URL` | Vercel build | Public Render origin. Vite exposes `VITE_*` to browsers. Never use them for secrets. |

For native development the backend reads root and backend `.env` and `.env.local` files. See [.env.example](.env.example) and [frontend/.env.example](frontend/.env.example). Leave them absent for local SQLite and the default Vite proxy. Compose does not import the host's Neon URLs.

## Run without containers

Use Python 3.12 and Node 24. Run each block in its own terminal from the repo root.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
uvicorn app.main:app --reload --port 8000 --no-access-log
```

```bash
cd frontend
npm ci
npm run dev
```

The existing npm scripts and Vercel build use npm. Keep `frontend/package-lock.json` in sync with the frontend package. The root npm package provides Neon tooling and shortcuts. It is separate from the frontend install.

## Pipeline and recovery

```mermaid
flowchart TD
    Code[PR, master push or manual CI] --> CI[Backend tests, frontend build, Docker smoke and rollback]
    CI -->|Successful master push| Gate[Check trusted CI SHA and opt-in]
    Manual[Manual deploy from master] --> Gate
    Gate --> Stage[Render staging]
    Stage --> Check[Poll deployment, verify SHA, probe API]
    Check -->|Success| Approval[Production environment rules]
    Approval --> Prod[Render production]
    Prod --> Verify[Repeat revision and smoke checks]
```

Before merging, follow the [hosting checklist](docs/deployment.md) to turn off independent deploy triggers. The Render workflow is opt-in. Vercel publication is separate. Keep automatic deployment disabled until staging has its own database and the environment protections are ready.

```bash
scripts/demo-rollback.sh
```

The drill uses a local clone, a separate Compose project and port 18081. It introduces a broken readiness query, checks for HTTP 503, restores the previous SHA and compares the running image ID. It never rewinds database state.

| Symptom | Start here |
| --- | --- |
| API live but unavailable | Check the database health and URL pairing in [troubleshooting](docs/troubleshooting.md). |
| Delivery stalls or repeats | Check the destination and retry logs, then review [replay safety](docs/rollback.md). |
| CI passed but no deployment started | Check the [deployment gate](docs/deployment.md). |
| Need the full local test sequence or interview notes | See [CI/CD and validation](docs/ci-cd.md). |

## Try a signed delivery

With the default local stack, the following example targets the built-in sink. It creates one synthetic endpoint. Run it in Bash with tracing disabled.

```bash
api=http://127.0.0.1:8000
endpoint=$(curl -fsS "$api/api/endpoints" -H 'Content-Type: application/json' \
  -d '{"name":"Example","target_url":"http://127.0.0.1:8000/api/demo/sink","use_secret":true}')
slug=$(jq -r .slug <<<"$endpoint")
body='{"event":"invoice.paid","amount":4900}'
sig=$(jq -r .signing_secret <<<"$endpoint" | python3 -c \
  'import hmac,sys; print("sha256="+hmac.digest(sys.stdin.buffer.read().strip(),sys.argv[1].encode(),"sha256").hex())' "$body")
unset endpoint
for attempt in 1 2; do
  curl -fsS "$api/api/ingest/$slug" -H 'Content-Type: application/json' \
    -H "X-Webhook-Signature: $sig" -H 'X-Idempotency-Key: sample-1' -d "$body"
  echo
done
```

Both responses should share one event ID. The second says `duplicate_ignored`. To replay a previously inspected event, send `POST /api/events/{event_id}/replay`. Replay deliberately sends the payload again.
