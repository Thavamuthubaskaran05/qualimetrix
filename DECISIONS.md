# Decisions

Running log of non-obvious calls made during the build, kept up to date as
the project progresses (not written after the fact).

## Generator (Part 0)

- **Stdlib-only.** No `faker`/numpy — a single `random.Random(seed)` instance
  threaded through every module in a fixed call order. Avoids any risk of a
  third-party library's own RNG or version drift breaking byte-identical
  reproducibility across environments.
- **`dashboard_role` column added to `people.csv`**, beyond the columns
  REQUIREMENTS.md §2.1 lists. The four RBAC roles in §2.7
  (member/squad_lead/manager/leadership) are an org-hierarchy concept,
  separate from the job-title `role` column (Developer/QA Engineer/Tech
  Lead) that's shown in the per-person table. Something has to map one to
  the other deterministically; doing it in generated data (rather than a
  hardcoded id list in backend config) keeps the mapping reproducible per
  seed. Rule: all Tech Leads default to `squad_lead`; the lowest-employee-id
  Tech Lead is promoted to `manager`, the next to `leadership`; everyone
  else is `member`.
- **Identity duality is intentional.** The same physical person appears
  under two different identity keys in the raw event stream — their email
  (Anthropic/OpenAI/Google-shaped events) and their `employee_id`
  (in-house-shaped events) — because that's what the vendor shapes actually
  key on (§2.6). The normalizer has to resolve both back to one `people`
  row. Verified in the generated data: 91 distinct raw identity strings
  resolve to 42 real people + 4 planted unmapped identities.
- **Inactive employees still generate historical events.** Realistic (they
  had usage before going inactive) and gives the backend's "active AI
  users" exclusion logic something real to filter.
- **Planted low-acceptance/high-spend person** is `emp_0011`
  (ingrid.o@qualimetrix.io in this seed) — ranks #1 by volume with a ~0.09
  accept rate vs. ~0.7-0.75 for other high-volume users. Verified directly
  against generated output, not just asserted by construction.
- **`data/` is gitignored.** Only the generator code is committed, per
  §2.1's "committed to the repo" applying to the generator, not its output
  — §4 explicitly expects "one documented command to generate the data."

## Source API (Part 1)

- **Cursor is a plain offset string** into a pre-shuffled (out-of-time-order)
  event array, not an opaque/encoded token. Simplest thing that satisfies
  the contract; `since` is honored as a page-local filter only, per spec
  ("`since` filters a page; it does not seek") — it does not change which
  slice is fetched.
- **Fault plan lives in `generator/faults.py`** as a pure function of
  `(cursor, seed)`; `source-api/fault_injection.py` adds the one piece of
  genuine runtime state a pure function can't provide — a per-cursor
  attempt counter, so a "fail on first attempt, then succeed" plan actually
  recovers. Verified live: triggered and observed a real 500-then-succeed,
  a 429 with `Retry-After`, a >1s slow response, and a replay-tail
  duplicate, each by hitting the specific cursor `faults.fault_plan`
  assigns that behavior to.
- **Auth applies uniformly to all `/v1/*` routes**, not just
  `/v1/usage/events` as the contract block's indentation might suggest —
  simpler mental model, and a real vendor API would not leave reference
  endpoints open while gating the usage endpoint.

## Backend — schema & aggregation (Part 3)

- **Two rollup tables, not one.** `sprint_rollups` is grained at
  `(sprint_number, squad, product, model_key, activity)` and answers every
  chart that doesn't need a specific person (KPIs, spend-by-model,
  token-trend, tokens-by-activity, model/vendor breakdown). `sprint_person_rollups`
  is grained at `(sprint_number, person_id, model_key, product)` and exists
  specifically for the per-person table, active-user counts, and adoption
  skew — none of which are correctly derivable from the first table without
  either double-counting or losing the ability to count *distinct* people.
- **Unmapped-identity rows use a sentinel squad (`__unmapped__`), not
  `NULL`.** Postgres `UNIQUE` constraints treat `NULL` as distinct from
  itself, which would silently defeat `ON CONFLICT` idempotency for exactly
  the unmapped-identity rollup rows — the one place re-aggregation most
  needs to be safe, since unmapped volume is real and ongoing. A concrete
  sentinel keeps the upsert well-defined; `WHERE squad = 'Atlas'` still
  naturally excludes it, and it's queried explicitly for the "unmapped
  identities" bucket in the KPI response.
- **Full recompute + UPSERT per grain**, scoped by an optional
  `sprint_numbers` list. At 50k rows a full-table recompute is cheap and
  was what was actually run during development; at 50M rows, a real
  deployment would pass only the sprint numbers touched by the sync just
  completed — the function already accepts that, it's just unused in the
  current call site (`ingestion.py` always recomputes globally, to keep the
  demo simple to reason about end to end).
- **Reference data (people/sprints/pricing) refreshed at the start of every
  sync**, not as a separate one-off script. Small (≤~56 rows total), cheap,
  and means new hires or a repricing show up without a manual step —
  simpler than IMPLEMENTATION.md's suggested separate script, at the cost
  of doing a little redundant work every sync.
- **UPSERTs are batched at 1000 rows.** Hit asyncpg's 32,767-bound-parameter
  limit during real testing with the full unbatched rollup (thousands of
  groups × 16 columns) — batching was a genuine bug found and fixed against
  live data, not a preemptive guess.
- **`invalid_cache_math` checked before the generic negative-token
  guard**, not after. `prompt_tokens < cached_tokens` always makes the
  derived `billable_input` negative, so checking negative-tokens first
  would make the more specific rule permanently unreachable — caught by a
  failing unit test, not by inspection.
- **Inactive employees are excluded from "active AI users" by their
  *current* `is_active` flag**, not a historized per-sprint status. If
  someone went inactive between sprints, they're excluded from every
  period's active-user count, not just periods after they left. The
  dataset models activity the same way (a single boolean, not
  time-versioned), so this is a matched simplification, not a mismatch —
  worth revisiting if the real system needs sprint-accurate headcount.
- **"Time range" filter resolves to the set of overlapping sprints**, not
  day-level filtering within a sprint. Rollups are sprint-grained (§2.5's
  "optionally finer grain" was not taken up, for scope reasons); a
  `since`/`until` pair maps to whichever sprints' `[start_date, end_date]`
  windows overlap the requested range.

## Backend — serving API & auth (Part 4)

- **Triggering a sync is manager-only.** `POST /sync` now requires a valid
  token *and* `dashboard_role == manager` (`require_manager` in
  `permissions.py`) — every other role gets 403, no token gets 401. This
  is a different kind of gate than the per-person scoping elsewhere in
  this section: it's not about which rows a role can see, it's about which
  roles can perform an org-wide write action at all. `POST /sync/reference`
  deliberately stays unauthenticated — it's what the login page's
  first-time-setup button calls *before* anyone has a token, and gating it
  would create a chicken-and-egg problem on a fresh database. The frontend
  mirrors this: the "Integrations" nav link only renders for `manager`,
  and the route itself redirects any other role straight back to
  `/ai-usage` — but the 403 above is the real enforcement, the UI hiding
  is just so a non-manager doesn't land on a page with a button that
  always fails.
- **Login page shows a live "who can do what" panel.** Added
  `GET /auth/sample-accounts` (unauthenticated on purpose, same reasoning
  as `/sync/reference` above — it needs to work before login) returning
  one example person per `dashboard_role` with a plain-language
  description of what they can view/do. Picked dynamically (lowest
  `employee_id` per role) rather than hardcoding emails in the frontend,
  so it can't go stale if the dataset is regenerated with a different
  seed. Clicking an entry fills the login form's email field.
- **`leadership` gets 403 on every per-person route**, including the list
  endpoint — not an empty `200`. Both satisfy "no per-person rows at all,"
  but 403 makes the boundary unambiguous to a test and to the frontend (an
  empty list is indistinguishable from "no data"; a 403 is unambiguous).
  The frontend treats this specific 403 as an expected, permanent state for
  that section — not a page-level error (see below).
- **Budget cap: $150/sprint**, set from the seeded dataset's own observed
  spend ($87 in Sprint 6, rising to $134 in Sprint 12) — high enough that
  pacing doesn't read as broken from day one, low enough that Sprint 12
  paces at ~90%, giving the pacing KPI something real to say instead of
  either a non-event or an always-red alarm. A real deployment would take
  this from finance, not from the data it's measuring against.
- **Reference data (`people`/`sprints`/`pricing`) auto-loads on API
  startup**, not on first login. Originally this was purely a frontend
  fallback: dev login 404s on an empty `people` table, the login page
  catches that specific error and offers a "Load reference data" button.
  That's still there as a fallback, but it meant a genuinely fresh
  `docker compose up` always failed the *first* login attempt before
  self-healing — confusing for anyone not expecting it. Moved the fix
  upstream instead: `backend/app/bootstrap_reference.py` runs once per
  container start (after migrations, before uvicorn — see
  `backend/Dockerfile`'s `CMD`), pulling the same three CSVs the manual
  button does. It's an upsert, so re-running it on every restart is a
  no-op once data exists. Verified against a genuinely empty database
  (fresh Postgres, no prior `people` rows): the very first login attempt
  succeeds, no manual step required.
- **The target database itself is checked-and-created before migrations
  run**, not just its tables. `POSTGRES_DB` only gets applied by the
  official Postgres image the very first time its data volume
  initializes — env var changes are silently ignored against an existing
  volume, and if the database is ever dropped afterwards while the
  Postgres *cluster* keeps running, every later boot fails outright with
  "database ... does not exist" before Alembic (or bootstrap_reference
  above) ever runs. Hit exactly this during development: the app
  database went missing mid-session while the `db` container stayed up.
  `backend/app/bootstrap_database.py` now runs first in the `CMD` chain —
  connects to the server's default `postgres` maintenance database,
  checks `pg_database` for the target name, creates it only if missing.
  Verified both paths directly: against an already-existing database it
  logs "already exists, nothing to do"; against a name that had never
  existed, it created the database and the rest of the chain (migrations,
  reference bootstrap, login) completed normally in the same boot.

## Frontend (Part 5)

- **A 403 from `/dashboard/people` is not a whole-page error.** Originally
  wired all six dashboard queries into one shared `firstError` check, which
  meant `leadership` — expected to get a 403 there — saw the entire
  dashboard replaced by an error screen instead of just the per-person
  section. Found by actually logging in as `leadership` in a real browser
  and looking at the screenshot, not by reading the code. Fixed by giving
  the per-person section its own loading/error handling, with a 403
  specifically rendered as "Per-person rows aren't available for your
  role" rather than a generic error.
- **Filter state lives entirely in `useSearchParams`**, no component-level
  mirror — verified a filter change updates the URL and that URL alone
  (copy/paste into a fresh context) reproduces the view.

## Headline numbers (seed 42)

Recorded directly from a real sync against a live Postgres instance and the
live source API (see the backend commit message for the specific checks
run — idempotent re-sync, safe re-aggregation, and role-scoping were all
verified this way, not just unit-tested).

**Sprint 12** (2026-07-27 to 2026-08-09):
- Total spend: **$134.29**
- Total tokens: **84,569,994** (billable input + cached input + output)
- Valid events ingested (this sprint): **9,360**
- Avg accept rate: **64.4%** (`SUM(accepted) / SUM(offered)` = 10,078 / 15,650)
- Active AI users: **38**
- Adoption skew: **9.9x**

**Whole history (sprints 6-12, one full sync run)**:
- Valid events ingested: **49,000**
- Duplicate event IDs dropped: **985** (~2.0% of base volume, per §2.1's requirement)
- Rows quarantined, by reason:

  | Reason | Count |
  |---|---|
  | `negative_token_counts` | 10 |
  | `unparseable_timestamp` | 10 |
  | `missing_identity` | 10 |
  | `unknown_model` | 10 |
  | `unrecognized_shape` | 6 |
  | `invalid_cache_math` | 6 |
  | **Total** | **52** |

- Total spend, all sprints: **$811.72**
- Total tokens, all sprints: **403,188,738**
- Unmapped-identity events: **937** (spend real, counted in org totals,
  excluded from per-person/squad breakdowns)

To reproduce: `python generator/generate.py --seed 42`, then sync. The
generator is deterministic — these numbers are exact for this seed, not
approximate.

## Known gaps / what's unfinished

Naming these explicitly rather than leaving them implicit:

- **No incremental (`since`-based) sync.** Every `POST /sync` pulls the
  full event history again; correctness relies entirely on idempotency
  (verified) rather than avoiding redundant work. Listed as a stretch goal
  in the spec and not built — at 50k rows the redundant pull costs a few
  minutes, not hours, but it would not scale to 50M rows as-is.
- **No caching layer on the serving API.** Every dashboard request re-runs
  its rollup-table query, with no cache/invalidation story if the rollup
  tables ever stop being small enough for that to be fine.

  Whether it's fine today was actually measured, not assumed —
  `backend/scripts/bench_dashboard.py` hits all 8 dashboard endpoints 30x
  each against a fully-synced stack (49,000 events, 8,138
  `sprint_person_rollups` rows). First run found a real miss:
  unfiltered `GET /dashboard/people` (no sprint/squad filter — the
  "manager viewing everyone" case) was pulling all 8,138 raw
  `(sprint, person, model, product)` rollup rows over the wire and summing
  them in Python, at **p95 ≈ 406ms** — over double the 200ms target.
  Root cause was in `_fetch_person_model_rows`
  (`app/routers/dashboard.py`): it selected ungrouped rows instead of
  letting Postgres collapse the sprint/product dimensions first. Since
  summation is associative, adding `GROUP BY (person, model)` with
  `func.sum(...)` there is a pure perf fix with an identical result — the
  raw SQL itself was never the bottleneck (`EXPLAIN ANALYZE` on the old
  query: 5.7ms; the other ~400ms was asyncpg/SQLAlchemy row-materialization
  overhead for 8k+ Python `Row` objects). After the fix, the same
  unfiltered call measures **p95 ≈ 47ms**, and the worst p95 across all 8
  endpoints is **~35-55ms** — comfortably inside the target. This is the
  one place in this list where the fix was a query rewrite, not just an
  acknowledged gap.
- **Aggregation recompute is global, not scoped to touched sprints**, even
  though `recompute_all_rollups(sprint_numbers=...)` supports scoping. At
  50k rows this is unmeasurable; it's the first thing to change if this
  system had to handle the 50M-row case the spec asks you to design for.
- **Partial automated coverage against a live Postgres.**
  `tests/test_aggregation_integration.py` now covers idempotent
  re-aggregation (upsert, not append) and the unmapped-identity bucket's
  structural exclusion from per-person rollups against a real database
  (auto-skipped if none is reachable — see README's "Tests" section).
  Resumability across a killed process and end-to-end role-scoping over
  real HTTP are still only verified manually (see headline numbers
  section), not captured as a repeatable pytest suite.
- **Frontend has no automated tests** (unit or e2e) — verified manually via
  a real browser (screenshots, console-error checks, role-switching) during
  development, not via a checked-in test suite.
- **CSV/anomaly-panel/per-squad-drill-down stretch goals** (§8) not built —
  core requirements took priority within the time budget.
