# MVP Implementation Notes

**Status:** Built and tested, 2026-12-08.
**Council ruling:** Approved; Stack B chosen as a provisional, reversible local MVP.
**Related:** `03-architecture.md` (original Next.js recommendation), `07-roadmap-qa-launch.md`.

---

## 1. Stack decision and deviation from the architecture doc

The architecture document recommended Next.js 15 + Drizzle + Better Auth. The council
re-evaluated the stack against this workspace and ruled for **Stack B**:

- **Python 3.14 standard library** (`http.server` / `ThreadingHTTPServer`, `sqlite3`, `unittest`)
- Server-rendered HTML + vanilla JavaScript progressive enhancement
- SQLite in WAL mode, one connection per request
- In-house auth: scrypt password hashing, DB-backed HttpOnly sessions, double-submit CSRF

Why: no Node.js runtime was installed, no browser automation was available for the
documented Playwright E2E path, and the product's value is in the domain logic, not the
framework. The stack is **provisional**: Q1 (deployment model) remains open, and the pure
domain modules (`engine.py`, `targets.py`) are framework-free so a later Next.js/Postgres
migration is a port, not a rewrite.

No production deployment claims are made. The app is a local/self-hosted MVP.

## 2. How to run

```bash
cd "Diet Mixer"
python3 run.py                     # http://127.0.0.1:8000, DB at data/dietmixer.db
python3 run.py --port 8080 --db /path/to/app.db
```

First run creates the database, schema and the bundled reference library automatically.
Create an account, add a person, add foods, generate a plan.

Optional demo household:

```bash
python3 scripts/demo_data.py       # creates demo@example.com / demo-password
```

Tests:

```bash
python3 -m unittest discover -s tests -v
```

## 3. Module map

| Module | Responsibility |
|---|---|
| `dietmixer/schema.sql` | Full SQLite schema |
| `dietmixer/db.py` | Connection (WAL/FK), schema init, reference seeding |
| `dietmixer/auth.py` | scrypt hashing, sessions, CSRF comparison, login throttle |
| `dietmixer/targets.py` | Pure Mifflin-St Jeor / macro / fibre estimation and overrides |
| `dietmixer/engine.py` | Pure scaling, uncertainty, eligibility, portion solver, plan generation, alternatives, replacement |
| `dietmixer/entry.py` | Deterministic multi-food text parser |
| `dietmixer/foods.py` | Food library, nutrition provenance, revisions, candidate approval |
| `dietmixer/profiles.py` | Person profiles, allergens, targets, planning settings |
| `dietmixer/plans.py` | Plan persistence, snapshots, replacement/adjustment, grocery |
| `dietmixer/ui.py` | HTML helpers and layout |
| `dietmixer/views/` | Page rendering per feature |
| `dietmixer/web.py` | Router, request handling, sessions, CSRF, static files |
| `tests/` | Domain invariants and HTTP acceptance/isolation tests |

## 4. Data model deltas from `04-data-model.md`

- Auth tables are `users` + `sessions` (self-contained) instead of Better Auth's tables.
- Added `reference_foods` for the bundled matching library. Users never plan from it;
  they approve a match into their own `food_items` + `nutrition_profiles`.
- Added `planned_meals.share` to keep the meal's energy share for rebalancing.
- All other core tables follow the documented model: profiles, allergens, planning
  settings, foods and relations, sources, nutrition profiles, revisions, candidates,
  plans, planned meals/foods, grocery items.

## 5. Honesty and safety controls

- Per-100 g baseline; blanks are stored as `NULL`, rendered as `—`, never zero.
- Source values are immutable. User edits go to final columns + `field_overrides` and
  append a `nutrition_revisions` row.
- Confidence is only `verified` / `calculated` / `estimated`. A "verified" choice without
  a recorded source is downgraded to `estimated`.
- The 20% allowance is applied per food item inside planning only (solver, day summary,
  conservative estimates). Displayed and stored values are untouched; it is never
  applied twice. Verified foods are not uplifted by default.
- Allergies are hard filters in the engine, including alternatives and replacement.
  Foods with unreviewed allergens are excluded for allergic people.
- AI is not in the calculation path. This environment has no AI key; the deterministic
  parser is the only parser. There is no fabricated AI estimate.
- The bundled seed library is explicitly labelled `estimated` with a composite-estimate
  source, not presented as verified data.

## 6. Acceptance scenario evidence

| # | Scenario | Evidence |
|---|---|---|
| 1 | Add a food with source/confidence, approve/edit, per-100 g saved | `tests/test_web.py` approve flow; `foods.py`; food detail UI |
| 2 | Multiple foods in one entry, independent review | `tests/test_web.py` (4 foods added in two entries, each approved separately) |
| 3 | Different people, different portions from one library | `tests/test_engine.py::test_two_profiles_get_different_portions`; HTTP test creates two profiles and two plans |
| 4 | 3/5/7-day plan with portions and balance | `tests/test_engine.py` generation tests; HTTP test generates 3- and 5-day plans |
| 5 | Replace one food without regenerating others | `tests/test_engine.py::test_others_fixed_after_replace`; HTTP test compares every other `planned_foods` row before/after |
| 6 | Estimated 500 kcal displayed, 600 used in planning, stored 500 | `tests/test_engine.py::test_single_estimated_food_500_to_600` and mixed-meal/no-double-count tests |
| 7 | No reliable match: no "verified" claim, labelled estimate or manual | Review UI with "No reliable match" path; confidence downgrade rule; no fabricated verified data |
| 8 | Family meal: same foods, separate portions/summaries | Per-profile plans with separate target snapshots; engine per-person solves |

## 7. Test inventory (45 tests)

- `tests/test_targets.py` - worked examples, missing inputs, unknown sex, warnings, manual overrides.
- `tests/test_engine.py` - scaling/nulls, uncertainty (500→600, mixed no double count, zero allowance,
  stored profile unchanged), allergy/dietary/dislike/approval filters, portion bounds/5 g/determinism,
  plan determinism, allergy exclusion in plans, two-profile portions, 7-day/500-food performance,
  day totals, replacement isolation, alternatives, rebalance, serving equivalents.
- `tests/test_web.py` - real threaded server + cookie jar: signup, profile, multi-food entry, approval,
  plan generation, portion adjustment (other rows unchanged), replacement (other rows unchanged),
  second profile, two-account read isolation, cross-account mutation rejection (404), CSRF rejection,
  unauthenticated redirect, grocery generation/check-off, rename, logout/login, secondary page renders.

## 8. Known limitations (honest)

- No AI provider adapter (no key in this environment); deterministic parsing + manual entry only.
- No external nutrition provider search (USDA/IFCT/INDB); bundled estimates + manual entry.
- Reference seed values are composite estimates that need professional review and/or licensed data.
- No whole-meal alternative generator (single-food alternatives are implemented).
- No day/meal regeneration endpoint (plan-level generation and meal rebalance exist).
- No raw/cooked automatic conversion; preparation state is recorded and matched informationally.
- Voice depends on browser Web Speech API support; text always works.
- PWA manifest/service worker cache static assets only; not offline planning.
- SQLite single-server deployment; no Postgres/RLS path implemented yet.
- No data export; account deletion is implemented with cascade.
- Single snack slot in the default structure (the engine accepts arbitrary structure JSON).
- E2E is HTTP-level plus manual responsive checks; no browser automation in this environment.

## 9. Operations

- **Backup:** `scripts/backup.sh [db] [dest]` uses SQLite's online backup, runs
  `PRAGMA integrity_check`, and keeps 30 days by default.
- **Restore:** stop the app, copy the backup over `data/dietmixer.db`, start the app, sign in.
- **Production cookies:** set `DIETMIXER_SECURE_COOKIES=1` when serving over HTTPS.
- **Reverse proxy/TLS** is the deployment layer's job; the app binds to 127.0.0.1 by default.
- **Retention:** no telemetry. Backups contain personal data and must be access-controlled.

## 10. Next steps after this MVP

1. Resolve Q1 (deployment) and Q4 (nutrition data licensing) before production claims.
2. Add a nutrition provider adapter (USDA FDC first, public domain) and optionally the AI
   food-parser adapter behind the existing candidate-staging boundary.
3. Whole-meal alternatives, regenerate day, multi-snack structures.
4. Professional review of seed nutrition; replace with licensed IFCT/INDB data.
5. Port to Next.js/Postgres only if multi-household SaaS becomes the goal.
