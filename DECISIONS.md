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
