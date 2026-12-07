# Assumptions, Open Questions, and Risk Register

**Status:** Draft. Blocking items must be decided before the dependent build increment.

---

## 1. Assumptions

Each assumption has a default so work can proceed if nobody objects.

| ID | Assumption | Default if unresolved | Impact if wrong |
|---|---|---|---|
| A1 | One account = one household, up to ~6 person profiles. | Proceed. | High: sharing across accounts would change auth, tenancy, and plan ownership. |
| A2 | English UI for MVP; Indian food vocabulary is first-class. | Proceed. | Medium: localisation later. |
| A3 | Metric units (g, kg, cm) only in MVP. | Proceed. | Low. |
| A4 | Users plan for the household; not every family member logs in. | Proceed. | Medium: per-member login would add sharing/permissions. |
| A5 | Prepared foods are the library unit; ingredients are optional. | Proceed. | Low: recipe-first users may be underserved. |
| A6 | Online-required responsive web app; PWA install is a should-have. | Proceed. | Medium: offline is a future feature. |
| A7 | Serving preset weights are estimates the user can edit. | Proceed. | High if treated as exact: wrong portions. We label them. |
| A8 | AI is an optional enhancement; the product works without a key. | Proceed. | High: if AI is required, environments without keys break. |
| A9 | Estimates are acceptable if confidence is visible and the user can correct them. | Proceed. | High: the product's honesty depends on it. |
| A10 | Nutrition reference data can be bundled or entered manually; no paid database is assumed. | Proceed. | High: coverage/quality of the seed library. |
| A11 | A user can approve nutrition without being a nutritionist. | Proceed, with clear source display. | Medium: trust and error rate. |
| A12 | Voice input may be unavailable in some browsers; text is always the fallback. | Proceed. | Low. |
| A13 | Household health data is sensitive and stays local/minimal. | Proceed. | High. |
| A14 | Meal plans are forward-looking only; there is no consumption logging. | Proceed. | High: it is a core philosophy. |
| A15 | The app is single-tenant per deployment or multi-tenant with strict scoping; both supported by the same schema. | Proceed with account scoping everywhere. | Medium. |

## 2. Unresolved questions

Ordered by how much they block. Each has a recommendation so the decision can be a quick yes/no.

### Q1 (BLOCKING) Deployment model: local/home server vs cloud SaaS?

- **Why it matters:** it determines database, auth, hosting, backup, and privacy design.
- **Options:**
  - **A. Self-hosted, single deployment (recommended for MVP):** Next.js + SQLite + first-party auth. Runs on a home server/VPS; installable PWA; near-zero cost and external dependencies; health data stays under the user's control. Limitation: one server, SQLite concurrency, you manage backups.
  - **B. Managed cloud:** Next.js on Vercel + Supabase Postgres/Auth + RLS. Better for multi-household SaaS and multi-instance scale; needs cloud accounts, keys, and a data-processing posture for health data.
- **Recommendation:** A for the MVP, with the data layer kept portable so B is a migration, not a rewrite. The brief itself says the stack is a candidate, not a mandate.
- This workspace has **no Node.js, PostgreSQL, or Docker**; SQLite is available. Option A is also the only one that can be run and tested here without external accounts.

### Q2 (BLOCKING) AI provider and key availability?

- **Why it matters:** food parsing quality, cost, privacy.
- **Recommendation:** a provider-agnostic server adapter (OpenAI-compatible JSON mode), no key required to run. If no key is provided, use the deterministic parser and manual entry. Confirm which provider/key the user has.
- Hard rule: AI never writes nutrition numbers into an approved profile.

### Q3 (BLOCKING) Is voice in the MVP?

- **Recommendation:** include only the browser Web Speech API as progressive enhancement (Chrome/Edge; editable transcript). Do not add a paid server STT dependency in the MVP. If the user wants voice everywhere, that is a Should with a provider decision.

### Q4 (BLOCKING) Nutrition seed data source and licensing?

- **Why it matters:** the app is only as good as its food data, and we cannot fabricate values.
- **Recommendation:** bundle a small curated set of common foods with explicit provenance:
  - Public-domain USDA FoodData Central data for generic ingredients and close matches.
  - Clearly labelled `estimated` entries for common Indian prepared dishes (home-cooked composite estimates), every number traceable to a stated basis.
  - Manual entry for everything else.
  - Verify IFCT/INDB terms before incorporating them. Do not assume they are redistributable.
- Need: the user's preference and any data they already have.

### Q5 How many households/accounts per deployment?

- Default A1: one household. If this becomes a SaaS, add household invitations and roles.
- Recommendation: schema uses `user_id` everywhere now, so multi-tenant is possible later.

### Q6 Should family members have their own logins?

- Recommendation: no in MVP. Profiles are managed by the account owner. Add read-only sharing later.

### Q7 How deep should health-condition handling go?

- Recommendation: allergies = hard filter; dietary preference = hard filter; health notes = stored, shown, and used only to trigger a guidance flag. No therapeutic diet logic. (See the brief's own caution.)

### Q8 Meal structure defaults?

- Recommendation: breakfast, lunch, dinner + one snack; energy split 25/35/30/10; all editable per profile.

### Q9 Units and serving presets?

- Recommendation: grams canonical; presets per food (bowl, plate, piece, cup, slice, glass, burger). Estimated weights are labelled and editable.

### Q10 Data export/deletion in MVP?

- Recommendation: at least account deletion with cascade; export is a should-have.

### Q11 Should plans be shareable between profiles?

- Recommendation: no shared plan rows. Same foods, separate plans per profile. A "family view" can read multiple plans side by side later.

### Q12 What happens if no AI and no nutrition match?

- Recommendation: the manual entry path is a first-class flow, not an error state. The food can be saved only after the user supplies values or explicitly saves as incomplete (not plannable).

## 3. Risk register

Likelihood/impact: L/M/H. "Owner" is the role that must act.

| ID | Risk | L | I | Mitigation | Owner |
|---|---|---|---|---|---|
| R1 | Nutrition data is unavailable, low quality, or licence-encumbered. | H | H | Curated seed + provenance + manual entry; verify IFCT/INDB terms; never fabricate. | Nutrition specialist / PM |
| R2 | AI invents nutrition values or mangles food names. | H | H | AI only stages candidates; no numeric values auto-saved; strict JSON schema; deterministic fallback; user approval. | AI engineer |
| R3 | Users trust estimates as facts. | M | H | Confidence labels, source display, ranges, planning-vs-display distinction, plain-language caveats. | Designer / nutrition |
| R4 | Portion solver produces impractical or weird meals. | H | M | Realistic gram bounds, serving presets, role diversity, human-readable explanations, "slightly imperfect but cookable" objective. | Engineer / designer |
| R5 | Scope creep turns the MVP into a recipe/ingredient platform. | H | H | Phase gates; prepared-food-first; explicit non-goals. | PM |
| R6 | Health advice liability. | M | H | No therapeutic diets; disclaimers; clinical-guidance flag; allergies only as filters, not guarantees. | PM / nutrition |
| R7 | No Node.js runtime in the current environment. | H | M | Install a local Node tarball (network is available) or use the user's machine runtime; document versions. | Engineer |
| R8 | SQLite backup/corruption or single-writer limits. | L | M | WAL mode, single app process, automated backups + restore test, export. | Engineer |
| R9 | Speech-to-text misrecognises Indian food names. | H | M | Editable transcript; text fallback; do not auto-submit. | Engineer |
| R10 | Health/personal data exposure. | M | H | Minimal collection; no health data to AI; scoped queries; encrypted backups; deletion. | Engineer |
| R11 | Allergen data is incomplete, giving false safety. | M | H | "Allergens reviewed" flag; unknown ≠ safe; warn; user confirmation; never claim allergen-free. | Nutrition / engineer |
| R12 | Meal combinations explode or feel repetitive. | M | M | Bounded candidate pools, seeded sampling, variety penalty, repeat caps. | Engineer |
| R13 | Multi-profile UX confuses users about whose plan they see. | M | M | Persistent profile switcher with name/avatar; per-profile plan ownership; clear headers. | Designer |
| R14 | Serving sizes are ambiguous (one "bowl" varies hugely). | H | M | Per-food presets with gram estimates, editable; show grams first. | Nutrition / designer |
| R15 | The 20% allowance is misunderstood as "this meal has 20% more calories". | M | M | Copy: "planning buffer for possible underestimation", shown separately; never baked into saved data. | Designer |
| R16 | Testing only with programmer fixtures hides real-food problems. | M | M | Build a realistic fixture library across diets; dogfood daily; QA matrix. | QA |
| R17 | Duplicate foods fragment the library. | M | L | Duplicate warning; merge later. | Engineer |

## 4. Decision log

Record decisions here with date and owner.

| # | Decision | Choice | Date | Owner |
|---|---|---|---|---|
| D1 | Deployment model | Local/self-hosted MVP: Python 3.14 stdlib + SQLite (Stack B), provisional. Production deployment deferred. | 2026-12-08 | Council |
| D2 | AI provider | No provider in the MVP (no key in this environment). Deterministic parser only; AI adapter boundary documented. | 2026-12-08 | Council |
| D3 | Voice scope | Browser Web Speech API as progressive enhancement only; text always works. | 2026-12-08 | Council |
| D4 | Nutrition seed data | Bundled composite estimates explicitly labelled `estimated` + manual entry. IFCT/INDB licensing still pending. | 2026-12-08 | Council |
