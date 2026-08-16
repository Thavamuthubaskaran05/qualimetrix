# QualiMetrix — AI Usage Ingestion & Dashboard

Engineering-intelligence slice: ingest AI coding-assistant usage from a
messy, unreliable vendor API, normalize it, aggregate it, and serve a
dashboard showing spend, adoption, acceptance, and budget pacing.

```
Vendor API (paginated, flaky, 3 shapes) → Ingest (retry/dedupe/resume)
→ Normalize (3 shapes → 1 model, quarantine bad rows) → Aggregate (idempotent rollups)
→ Serve (filtered, role-scoped, fast) → React dashboard
```

## Services

| Service | What it is | Port |
|---|---|---|
| `generator` | One-shot: writes a deterministic synthetic dataset to a shared volume | — |
| `source` | FastAPI vendor-usage API serving that dataset, with fault injection | 8100 |
| `db` | PostgreSQL 16 | 5432 |
| `api` | FastAPI backend — ingestion, normalization, aggregation, serving API, auth | 8000 |
| `web` | React dashboard | 5173 |

## Run everything (Docker — only Docker required)

```bash
cp .env.example .env
docker compose up --build
```

This builds and starts every service. `generator` runs once and populates a
shared volume before `source` starts; `api` waits on `db` and `source` to be
healthy, then on every container start: checks the target Postgres
*database* exists and creates it if not (`app/bootstrap_database.py` —
`POSTGRES_DB` only gets applied the very first time the `db` volume
initializes, so this is what recovers automatically if that database is
ever missing on a later boot), runs Alembic migrations, then auto-loads
`people`/`sprints`/`pricing` from the source API
(`app/bootstrap_reference.py`) before it starts accepting requests. That
means the dev login (email in, no password — looks up the person in
Postgres) works the moment the stack is up; there's no separate "first
login fails, load reference data, log in again" step to think about. Both
bootstrap steps are idempotent, so they're a harmless no-op on every
restart after the first.

(If the source API genuinely isn't reachable yet when `api` starts, the
bootstrap logs a warning and gets out of the way rather than blocking
startup — the login page still has a manual **"First time here? Load
reference data"** button as a fallback for that case.)

Open the dashboard at **http://localhost:5173**.

To populate the actual dashboard (all ~50k events, a couple of minutes):

- Log in, go to **Integrations** → click **Sync now** on the "AI Usage
  Provider" card, or
- `curl -X POST http://localhost:8000/sync`

Poll progress with `curl http://localhost:8000/sync/<id>`, or watch the
Integrations page (it polls automatically).

**Login**: the dev-only login is email-in, token-out — no password. Any
person from the generated `people.csv` works. The login page itself shows a
**"Try a role"** panel — one example email per role, fetched live from
`GET /auth/sample-accounts` (unauthenticated, so it works pre-login), with
a description of what each can see and do; click one to fill the email
field. The same information, for reference:

| Role | Example email (seed 42) | Sees | Can do |
|---|---|---|---|
| `member` | `rania.n@qualimetrix.io` | Only their own per-person row | Nothing beyond viewing it |
| `squad_lead` | any Tech Lead not promoted to manager/leadership (see below) | Their squad's per-person rows only | Nothing beyond viewing them |
| `manager` | the lowest-`employee_id` Tech Lead | Every per-person row, all squads/projects | **Only manager can trigger a sync** — the Integrations page and `POST /sync` are manager-only; every other role gets a 403 (and doesn't even see the "Integrations" nav link) |
| `leadership` | the second-lowest-`employee_id` Tech Lead | Org/squad aggregates only, no per-person rows | Nothing beyond viewing aggregates |

Exact emails depend on the seed — after generating, check `data/people.csv`
for the `dashboard_role` column, query the `sample-accounts` endpoint
directly (`curl http://localhost:8000/auth/sample-accounts`), or use the
login page's panel above.

## Run locally without Docker

Needs Python 3.12, Node 20+, and a reachable PostgreSQL 16 instance.

**1. Generate the data** (one command, deterministic):

```bash
cd generator
python generate.py --seed 42 --out ../data
```

Re-running with the same seed produces byte-identical output — this is
verified as part of the generator's own design (see `DECISIONS.md`).

**2. Start the source API:**

```bash
cd source-api
cp ../generator/faults.py ./faults.py   # source-api imports the generator's fault-plan module
pip install -r requirements.txt
QM_DATA_DIR=../data QM_SOURCE_TOKEN=dev-source-token QM_FAULT_INJECTION_ENABLED=true \
  uvicorn main:app --port 8100
```

**3. Create the database and run migrations:**

```bash
createdb qualimetrix   # or via psql: CREATE DATABASE qualimetrix;
cd backend
pip install -r requirements.txt
QM_DATABASE_URL_SYNC=postgresql+psycopg2://<user>:<pass>@<host>:<port>/qualimetrix \
  alembic upgrade head
```

**4. Start the backend API** (the env vars below are needed by both commands):

```bash
export QM_DATABASE_URL=postgresql+asyncpg://<user>:<pass>@<host>:<port>/qualimetrix
export QM_PROVIDER_BASE_URL=http://127.0.0.1:8100
export QM_PROVIDER_TOKEN=dev-source-token
export QM_JWT_SECRET=dev-jwt-secret-change-me

python -m app.bootstrap_reference   # loads people/sprints/pricing so login works immediately
uvicorn app.main:app --port 8000
```

`bootstrap_reference` is the same script Docker's `api` container runs on
every start (see `backend/Dockerfile`) — it's what makes the very first
login attempt succeed instead of 404ing on an empty `people` table. It's
an upsert, safe to re-run.

**5. Trigger a sync** (this is what actually populates the dashboard — the
step above only loads `people`/`sprints`/`pricing`, not usage events):

```bash
curl -X POST http://localhost:8000/sync
curl http://localhost:8000/sync/<returned-id>   # poll until status: succeeded
```

**6. Start the frontend:**

```bash
cd frontend
npm install
VITE_API_BASE_URL=http://localhost:8000 npm run dev
```

Open http://localhost:5173.

## Tests

```bash
cd backend
pip install -r requirements.txt
pytest
```

57 of the 61 tests are pure unit tests with no database required — they
cover the highest-risk logic called out in the spec: token math for all
three payload shapes, timestamp normalization (all three formats → UTC),
time-versioned pricing resolution, dedupe-before-validate ordering,
role-scoping 403s, and the two places §5.5/§5.9's weighted-ratio formulas
(accept rate, adoption skew) are easy to get plausibly-wrong (averaging
instead of summing).

The remaining 4, in `tests/test_aggregation_integration.py`, exercise the
rollup upsert logic against a real Postgres — idempotent re-aggregation and
the unmapped-identity bucket's structural exclusion from per-person rows
aren't fakeable without a database. They auto-skip if none is reachable, so
plain `pytest` still passes standalone; to run them too, point at a running
Postgres (docker-compose's `db` service on `localhost:5432` works out of
the box — the fixture creates its own `qualimetrix_test` database there and
never touches the app's real one):

```bash
docker compose up -d db
QM_TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/qualimetrix_test pytest
```

Dashboard-endpoint p95 latency (§2.7's <200ms target) is checked with
`python scripts/bench_dashboard.py` against a running, synced stack — see
`DECISIONS.md` for the measured numbers.

Idempotent re-sync and live role-scoping were additionally verified
end-to-end against a real Postgres instance and real HTTP calls during
development — see `DECISIONS.md` for the numbers.

## API contract

`GET /docs` on the running backend (FastAPI's interactive OpenAPI docs) is
the source of truth for the full serving API contract.

## Repository layout

```
generator/      Deterministic synthetic dataset generator (Part 0)
source-api/     Vendor usage API — paginated, flaky, 3 payload shapes (Part 1)
backend/        FastAPI: ingestion, normalization, aggregation, serving API, auth (Parts 2-4)
frontend/       React dashboard — /ai-usage and /integrations (Part 5)
docker-compose.yml
.env.example
DECISIONS.md    Design decisions, known gaps, headline numbers
```
