# MVP Roadmap, QA Plan, and Launch

**Status:** Plan v0.1. Increments are ordered by dependency, not by calendar. Sizes are relative effort, not promises.

---

## 1. Delivery principles

- Every increment is a **vertical slice**: schema → service → action → UI → test, demoable end to end.
- The planner math is built and tested **before** its UI.
- Nothing is marked done without an automated test for its calculation or its access-control boundary.
- We do not build future features while a must-have is unreliable.
- The brief's acceptance scenarios (`01-prd.md` §10) are the release gate.

## 2. Increments

### Inc 0 - Foundation (M)

Scope: install a local Node 22 LTS runtime (none is present in this workspace), scaffold Next.js + TypeScript + Tailwind, Drizzle + SQLite, lint/format, Vitest, error boundaries, env handling, base layout.

Exit criteria: app runs, one migration applies, one unit test and one Playwright smoke test pass in CI/local.

### Inc 1 - Accounts and profiles (M)

Scope: Better Auth email/password, session cookies, sign-up/in/out, scoped repositories, person profile CRUD, allergens, dietary preference, health notes, profile switcher.

Exit criteria: two accounts cannot read each other's profiles (integration test); profile validation; mobile layout.

### Inc 2 - Food library (M)

Scope: food items, categories, dietary type, preparation type/state, tags, favourites, archive, serving presets, allergen tags + reviewed flag, search/filter.

Exit criteria: CRUD; multi-category; search; archive hides from active lists but not history; no approved nutrition yet → not plannable.

### Inc 3 - Add-food pipeline and nutrition approval (M)

Scope: text entry → rule parser → candidates → per-candidate review; optional AI adapter behind env; nutrition source search (seed + manual); per-100 g editor; confidence; approve; `field_overrides`; revision history; duplicate warning.

Exit criteria: the multi-food acceptance scenario; AI absent → manual path works; AI output cannot create an approved profile without a user action; revision appended on every edit; missing values stay null.

### Inc 4 - Targets and settings (M)

Scope: Mifflin-St Jeor + activity + goal, macro/fibre targets, explanation, manual overrides, planning settings (meal structure, allowance, variety).

Exit criteria: worked examples reproduce within tolerance; manual override persists; invalid/missing fields produce guidance, not crashes.

### Inc 5 - Planning engine core (M)

Scope: eligibility filter, meal composition, portion solver, day balancing, variety, seeded determinism, plan persistence with snapshots. **Pure services + tests, no UI.**

Exit criteria: invariants G1–G16 in `05-nutrition-and-planning-engine.md` pass; allergy exclusion property test; 7-day performance budget.

### Inc 6 - Plan generation UI (M)

Scope: new-plan flow, 3/5/7 days, overview by day/meal, totals, gap summary, accept/save, plan list, empty/error states.

Exit criteria: 7-day plan acceptance scenario; no allergy violation; plan belongs to the selected profile; responsive.

### Inc 7 - Plan editing (M)

Scope: meal detail, alternatives, replace one food (others fixed), portion adjustment, rebalance meal, dynamic meal/day recalculation, explanations, regenerate day.

Exit criteria: replace-isolation test; day totals correct; user-adjusted portions are not silently overwritten; plan revision increments.

### Inc 8 - Grocery and voice (S)

Scope: optional ingredient aggregation, checked state; browser speech-to-text with editable transcript.

Exit criteria: foods without ingredients never block; aggregation merges compatible units; unsupported browsers hide voice cleanly.

### Inc 9 - Hardening, PWA, and launch (M)

Scope: accessibility pass, empty/error/loading states, rate limits, backup/restore script, deployment docs, seed data review, full QA matrix, PWA manifest/install.

Exit criteria: QA matrix green; backup restored into a fresh instance; acceptance scenarios pass on mobile and desktop; known limitations documented.

## 3. Recommended build order and dependencies

```
Inc0 → Inc1 → Inc2 → Inc3 → Inc4 → Inc5 → Inc6 → Inc7 → Inc8 → Inc9
                         └──────────┘     └──────────┘
                        data needed        engine needed
                        before engine      before plan UI
```

Inc 3 (nutrition) and Inc 5 (planner) are the riskiest. They get extra tests and a review gate before UI work.

## 4. What is deliberately deferred

Voice beyond browser STT, barcode/photo, recipe editor, offline sync, multi-account sharing, micronutrient planning, native apps, restaurant integrations, advanced grocery workflows.

## 5. QA matrix

Maps the brief's Phase 6 list to test level. U = unit, I = integration, E = E2E, M = manual.

| Area | Scenario | Level | Notes |
|---|---|---|---|
| Food entry | Multiple foods in one input | E/I | 4 items, reject one |
| Food entry | Duplicate detection | I/M | Near-identical names |
| Nutrition | Source conflicts | U/I | User chooses; source preserved |
| Nutrition | Manual override | I | Original values still visible; revision exists |
| Nutrition | Missing values | U | Never stored/rendered as 0 |
| Nutrition | Raw vs cooked | U/M | Mismatch is not silently accepted |
| Nutrition | Serving presets | U | Preset grams → same totals as direct grams |
| Portions | Scaling and rounding | U | Display vs internal precision |
| Uncertainty | 20% allowance | U | 500→600; mixed meal no double count; stored value unchanged |
| Profiles | Different requirements | U/E | Two profiles, different targets |
| Allergies | Hard restriction | U/E | Never appears; unknown allergens excluded for allergic profiles |
| Plans | Alternatives | I/E | Ranked, deltas shown |
| Plans | Meal replacement | E | Other meals unchanged |
| Plans | Day recalculation | U/E | Totals equal sum |
| Plans | 3/5/7-day plans | E | All durations |
| UX | Mobile and desktop | M/E | 360 px, tablet, desktop |
| Security | Data isolation | I | Two accounts, every path |
| Security | AuthZ on child rows | I | Guessing ids returns nothing |
| Privacy | Health data not sent to AI | M/code review | Adapter input allow-list |
| Reliability | Backup/restore | M | Restore into fresh instance |
| Performance | 7-day generation | U | < 2 s at 500 foods |

Property tests worth writing: allergy exclusion for random libraries; portions always in bounds; replacement isolation; uncertainty never applied twice; totals equal the sum of parts.

## 6. Deployment plan (to be finalised with Q1)

Environment variables:

```
DATABASE_URL=./data/app.db
BETTER_AUTH_SECRET=<32+ bytes>
BETTER_AUTH_URL=https://your-host
AI_BASE_URL=            # optional
AI_API_KEY=             # optional
AI_MODEL=               # optional
USDA_FDC_API_KEY=       # optional
```

Steps:

1. Install Node 22 LTS on the host.
2. `npm ci`
3. `npm run db:migrate`
4. `npm run db:seed` (nutrition sources + optional seed foods)
5. `npm run build`
6. `npm start` under a process manager (systemd) with a reverse proxy and TLS.
7. Nightly `sqlite3 .backup` to an encrypted, access-controlled location; monthly restore drill.
8. Log rotation and a health check.

Backup/restore: stop writes or use SQLite's online backup; copy the backup; verify with `PRAGMA integrity_check`; restore into a fresh instance and run a smoke test. Document retention (30 days default) and account deletion.

Upgrades: back up → apply forward-only migrations → smoke test → keep the previous release and backup for rollback.

## 7. Success metrics instrumentation

Privacy-respecting product events, stored locally (no third-party analytics in MVP):

```
account_created, profile_created, targets_estimated, targets_overridden
food_add_started, food_candidate_parsed, nutrition_approved, nutrition_edited, food_saved
plan_generated, plan_accepted, plan_regenerated, food_replaced, portion_adjusted, meal_rebalanced
plan_reopened, profile_switched, grocery_generated, grocery_item_checked
```

Derived metrics (see `01-prd.md` §11): time to first plan, approval rate, replacement rate, repeat planning, library reuse, estimate-labelling coverage. Establish a baseline with dogfooding before setting targets. No event contains free-text food descriptions or health data.

## 8. Known limitations at MVP launch

- Nutrition values are largely estimates for prepared Indian dishes; coverage of the seed library is finite.
- Serving preset weights are estimates.
- Voice works only in browsers with speech recognition.
- Online-required; PWA install is a convenience, not offline planning.
- One household per account; no member logins.
- No recipe editor or full grocery management.
- The planner aims for "practical and balanced", not mathematical optimality.
- Health conditions beyond allergies/preferences are not therapeutically managed.
- SQLite deployment is single-server.

## 9. Future roadmap (after validated MVP)

1. Better nutrition data partnerships (licensed IFCT/INDB) and user-contributed verified labels.
2. Recipe + ingredient capture → real grocery lists and household shopping.
3. Photo/barcode/restaurant menu capture.
4. Family view: side-by-side portions for one shared meal.
5. Member accounts and shared plans.
6. Offline-first PWA with sync.
7. Micronutrient priorities and clinician-reviewed content.
8. Native apps only if PWA limits are proven painful.

## 10. Definition of done (per increment)

- Schema migrated; no uncommitted migration.
- Service logic tested (unit + integration where relevant).
- Access-control boundary tested.
- UI covers loading, empty, error, and success states.
- Responsive at 360 px and desktop.
- No fabricated nutrition values or unlabelled estimates.
- Docs updated (this folder).
- Acceptance criteria met and demo recorded/described.
