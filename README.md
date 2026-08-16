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
healthy, then runs Alembic migrations automatically on container start.

Open the dashboard at **http://localhost:5173**.

**First login on an empty database:** the dev login (email in, no password)
looks up the person in Postgres, which starts out empty — so the very
first login attempt will fail with "no such person." The login page
detects this itself and shows a **"First time here? Load reference data"**
button — click it (pulls `people`/`sprints`/`pricing` from the source API,
takes under a second), then log in for real.

To populate the actual dashboard (all ~50k events, a couple of minutes):

- Log in, go to **Integrations** → click **Sync now** on the "AI Usage
  Provider" card, or
- `curl -X POST http://localhost:8000/sync`

Poll progress with `curl http://localhost:8000/sync/<id>`, or watch the
Integrations page (it polls automatically).

**Login**: the dev-only login is email-in, token-out — no password. Any
person from the generated `people.csv` works (once reference data is
loaded, per above). Roles to try:

| Role | Example email (seed 42) | Sees |
|---|---|---|
| `member` | `rania.n@qualimetrix.io` | Only their own per-person row |
| `squad_lead` | any Tech Lead not promoted to manager/leadership (see below) | Their squad's per-person rows |
| `manager` | the lowest-`employee_id` Tech Lead | Every per-person row |
| `leadership` | the second-lowest-`employee_id` Tech Lead | Org/squad aggregates only, no per-person rows |

Exact emails depend on the seed — after generating, check `data/people.csv`
for the `dashboard_role` column, or query:

```bash
# after the generator has run
python -c "import csv; [print(r['email'], r['dashboard_role']) for r in csv.DictReader(open('data/people.csv')) if r['dashboard_role'] != 'member']"
```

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

**4. Start the backend API:**

```bash
QM_DATABASE_URL=postgresql+asyncpg://<user>:<pass>@<host>:<port>/qualimetrix \
QM_PROVIDER_BASE_URL=http://127.0.0.1:8100 \
QM_PROVIDER_TOKEN=dev-source-token \
QM_JWT_SECRET=dev-jwt-secret-change-me \
  uvicorn app.main:app --port 8000
```

**5. Trigger a sync:**

```bash
curl -X POST http://localhost:8000/sync
curl http://localhost:8000/sync/<returned-id>   # poll until status: succeeded
```

(Or, faster, `curl -X POST http://localhost:8000/sync/reference` — populates
just `people`/`sprints`/`pricing` in under a second so login works
immediately; the dashboard itself will be empty until the full sync above
also runs. The login page in Step 6 offers this same shortcut as a button
if you skip this step.)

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

48 unit tests, no database required — they cover the highest-risk logic
called out in the spec: token math for all three payload shapes, timestamp
normalization (all three formats → UTC), time-versioned pricing resolution,
dedupe-before-validate ordering, and role-scoping 403s. Idempotent re-sync
and live role-scoping were additionally verified end-to-end against a real
Postgres instance and real HTTP calls during development — see
`DECISIONS.md` for the numbers.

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
