# CI/CD and local validation

## Pipeline boundaries

[CI](../.github/workflows/ci.yml) runs three jobs on pull requests, pushes to `master` and manual requests. The jobs share no deployment secrets. Python caches pip downloads against the requirements file. Node caches npm downloads against the frontend lockfile. Each install still runs from the checked-out revision.

| Job | What it establishes |
| --- | --- |
| `backend` | Ruff, mocked Render release decisions and pytest against both SQLite and disposable PostgreSQL 16 |
| `frontend` | `npm ci`, Oxlint and `npm run build`, which runs `tsc -b` before Vite |
| `containers` | ShellCheck, Compose validation, both image builds, healthy startup, direct and proxied smoke checks, shutdown and a separate rollback drill |

[Deploy Render](../.github/workflows/deploy.yml) follows a successful master push or an explicit manual dispatch. It checks the CI workflow by filename and full commit ID. Both environment jobs reuse the same steps. Production depends on staging. A release uses no artifacts produced by PR code. See [deployment configuration](deployment.md).

## Reproduce the checks

Run from the repo root on Linux with Python 3.12, Node 24, npm, Docker Compose and the [local prerequisites](../README.md#run-with-docker). Install ShellCheck and actionlint for the static checks.

```bash
python3 -m venv backend/.venv
source backend/.venv/bin/activate
python -m pip install -r backend/requirements.txt ruff==0.11.12
ruff check backend/app backend/tests scripts
python -m unittest discover -s scripts -v
(cd backend && python -m pytest -q)
(cd frontend && npm ci && npm run lint && npm run build)
shellcheck -x scripts/*.sh
actionlint .github/workflows/*.yml
```

For the PostgreSQL pass use a disposable container. The following subshell stops only the container it created. Port 55432 must be available.

```bash
(
  set -eu
  pg=$(docker run -d --rm -p 127.0.0.1:55432:5432 \
    -e POSTGRES_USER=relay -e POSTGRES_PASSWORD=test -e POSTGRES_DB=relay_test \
    postgres:16-alpine)
  trap 'docker stop "$pg" >/dev/null' EXIT
  for i in {1..40}; do
    if docker exec "$pg" pg_isready -h 127.0.0.1 -U relay -d relay_test; then break; fi
    sleep 1
  done
  docker exec "$pg" pg_isready -h 127.0.0.1 -U relay -d relay_test
  cd backend
  TEST_POSTGRES_PORT=55432 .venv/bin/python -m pytest -q
)
```

The test bootstrap overrides both application database settings. Without the test port, the fixture creates a temporary SQLite file. With the port, it connects only to `127.0.0.1` and uses a new schema per test inside `relay_test`. Schemas disappear with the disposable database. HTTPX mock transports stand in for receivers. The tests cover signed bytes, rejection, key and fallback deduplication, retry timing, exhausted failures, transient recovery, manual replay, log privacy, health timeouts and demo sink behavior.

```bash
scripts/setup.sh
docker compose --env-file .relay/webhook-relay/local.env config --quiet
scripts/start.sh
scripts/smoke-test.sh http://127.0.0.1:5173
scripts/stop.sh
scripts/demo-rollback.sh
```

Smoke checks call only liveness, readiness and the built-in in-memory demo sink. They do not register a target or deliver to a customer. The rollback drill requires committed changes. See [recovery](rollback.md) for the expected failure and success conditions.

## Interview guide

| Topic | How to explain it |
| --- | --- |
| Docker | I copy requirements before application code so a code edit can reuse the dependency layer. The backend runs as UID 10001, expands the runtime port and uses Python for its health probe. |
| Compose | Service DNS resolves `db` and `backend`. The database has no host port. Compose waits for PostgreSQL, then the API, then the UI proxy. A named volume survives restarts. |
| Health | Liveness answers whether the process can serve HTTP. Readiness checks whether it can reach its database. I stopped Postgres after startup and observed 200 and 503 respectively. |
| Delivery guarantees | I verify a signature over raw bytes, persist a unique key per endpoint and return 202. Retries can still reach a receiver twice. The stable relay ID lets it deduplicate. A durable job queue would improve restart recovery. |
| Testing | Mock transports let me force timeouts, failures and success without contacting a real receiver. Disposable Postgres also exercises the production database dialect. |
| CI | The three jobs catch application, build and packaging failures independently. Caches reduce repeated downloads. The lockfile and requirements determine the installs. |
| CD | I select the full SHA with successful CI, recheck the branch after approvals, and ask Render for that SHA. I poll the specific deployment, verify the live revision and probe the service before promotion. |
| Secrets | I separate test credentials, local generated state and environment-scoped release secrets. Provider database URLs stay on Render. Everything prefixed with `VITE_` is public. |
| Bash and rollback | I use a lock, deadlines, nonzero exits and a healthy SHA record. I inject a database query failure in a separate clone, restore the previously verified image and compare image IDs. Database changes need their own recovery plan. |
| Logs | A generated request ID connects HTTP timing to delivery attempts and retry delays. I log route templates and controlled categories so that a URL, payload or exception cannot leak through those fields. |

## Resume bullets

- Containerized a FastAPI and React webhook relay with Docker Compose, PostgreSQL health checks, persistent storage and non-root application containers.
- Built GitHub Actions workflows for dual-database pytest coverage, TypeScript builds, container smoke tests and commit-specific Render releases through staging and production environments.
- Automated a local rollback drill in Bash, reproduced a readiness failure and verified recovery by Docker image ID and HTTP probes.

These describe implementation and local verification. Report hosted run results, availability improvements or recovery times only after measuring them.
