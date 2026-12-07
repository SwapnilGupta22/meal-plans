# Technical Architecture

**Status:** Recommendation for review. Q1 in `02-open-questions-risks.md` decides between the primary and the cloud alternative.

> **Implementation note (2026-12-08):** the council ruled for **Stack B** for the local
> MVP - Python 3.14 standard library, SQLite, server-rendered HTML/vanilla JS. This
> document remains the target architecture for a future Next.js/Postgres deployment.
> The delivered MVP is recorded in `08-mvp-implementation.md`.

---

## 1. Summary

| Layer | Recommendation | Why |
|---|---|---|
| App | **Next.js 15 (App Router) + TypeScript** | One deployable for UI and server logic; React ecosystem; server components keep data on the server. |
| UI | **Tailwind CSS + Radix primitives** (shadcn-style local components) | Fast, accessible, mobile-first, no heavyweight design system. |
| Data | **SQLite (better-sqlite3) + Drizzle ORM + WAL** for the self-hosted MVP | Zero external services, single file backup, relational strength for this model, runs in this workspace. |
| Auth | **Better Auth** (email/password, DB-backed sessions) | Sessions live in our own database; no vendor lock-in; works with SQLite and Postgres. |
| Validation | **Zod** at every boundary | One schema shared by forms and server actions. |
| AI | **Provider-agnostic server adapter** (OpenAI-compatible JSON mode), optional | The app must work without a key; AI only stages candidates. |
| Voice | **Web Speech API** in the browser, editable transcript | No paid STT dependency for MVP; text always works. |
| Nutrition | Bundled seed dataset + manual entry + optional USDA FDC search | No paid database assumed; provenance is explicit. |
| Tests | **Vitest** (domain), **Playwright** (E2E) | Deterministic engine tests are non-negotiable. |
| Deploy | Single Node process on a home server/VPS, PWA install | Household-scale app; health data stays under the household's control. |

**Cloud alternative (if Q1 = managed):** the same Next.js app with Supabase Postgres + Supabase Auth + RLS, deployed on Vercel or similar. The domain layer and schema are portable; the repository/auth layer is the only swap.

---

## 2. Context and constraints

- Workspace has **no Node.js, PostgreSQL, or Docker**; SQLite and network access are available. Node 22 LTS can be installed locally from the official tarball for development.
- The product is household-scale: tens of users, thousands of foods, dozens of plans. It does not need distributed systems.
- Personal health data argues for minimal third-party exposure and clear retention.
- The meal planner must be deterministic and testable; an LLM must not be in the calculation path.

## 3. Options considered

### Option A — Self-hosted modular monolith (recommended)

Next.js serves UI and server actions/route handlers. Domain services (`food-entry`, `nutrition`, `targets`, `planner`, `portions`, `grocery`) are plain TypeScript modules with no framework imports. Drizzle owns SQL. SQLite in WAL mode.

- **Pros:** runs anywhere Node runs; no cloud accounts or keys; one backup file; easiest to run and test in this environment; private by default; fast local reads.
- **Cons:** single writer (fine at household scale); no built-in RLS (authorization must be enforced in the data layer and tested); horizontal scaling is not possible without moving the DB.
- **When it stops fitting:** multi-household SaaS, multiple app instances, or managed reliability requirements → migrate to Postgres/Supabase.

### Option B — Managed cloud (Supabase + Vercel)

- **Pros:** managed auth/DB/backups, Postgres RLS, easy multi-tenant SaaS, global hosting.
- **Cons:** external accounts and keys; health data leaves the household's control; Vercel + SQLite is not viable, so the DB must be Postgres; more moving parts than the MVP needs; cannot be exercised in this workspace without credentials.

### Option C — Separate API service (e.g., FastAPI or Nest) + React SPA

- **Pros:** clean separation if multiple clients (native apps) are planned.
- **Cons:** two deployables, two test setups, duplicated types; no MVP justification. Rejected.

**Decision:** A now, B as a migration path. The brief explicitly treats the stack as a candidate, and A is the only option that is fully runnable and testable in this environment without external accounts.

## 4. Architecture diagram

```
┌──────────────────────────────────────────────────────────────┐
│  Browser (mobile-first PWA, React Server Components + client)│
│  forms ── Zod ──► server actions / route handlers             │
└──────────────────────────────┬───────────────────────────────┘
                               │ HTTPS, HttpOnly session cookie
┌──────────────────────────────▼───────────────────────────────┐
│  Next.js 15 (Node runtime, single process)                    │
│                                                              │
│  app/ (routes, layouts, UI)                                   │
│  actions/ (thin: authz + validation + call service)           │
│  services/                                                   │
│    food-entry   nutrition   targets    planner   portions     │
│    grocery      profiles    auth-scope                        │
│  lib/                                                        │
│    db (Drizzle)   ai-adapter   nutrition-providers   seed    │
│                                                              │
│  Better Auth ── sessions in DB ──┐                           │
└─────────────────────────────────┼───────────────────────────┘
                                  │
       ┌──────────────────────────▼──────────────────┐
       │  SQLite (WAL)  app.db                       │
       │  auth tables + domain tables               │
       │  nightly backup → encrypted archive        │
       └────────────────────────────────────────────┘
                                  │ optional, server only
       ┌──────────────────────────▼──────────────────┐
       │  AI provider (JSON mode)                    │
       │  nutrition providers (seed, USDA FDC)       │
       └────────────────────────────────────────────┘
```

## 5. Module boundaries

| Module | Responsibility | Must not |
|---|---|---|
| `auth-scope` | Resolve session → user; provide scoped repository accessors. | Be bypassed by any service. |
| `profiles` | Person profile CRUD, target estimation orchestration. | Contain planner logic. |
| `food-entry` | Parse text (AI or fallback), create candidates, clarifying questions. | Write approved nutrition or foods directly. |
| `nutrition` | Matching, source selection, approval, overrides, revisions, per-100 g math. | Invent values or overwrite source data. |
| `targets` | BMR/TDEE/macro/fibre targets from profile + overrides. | Make medical claims. |
| `planner` | Eligibility, meal composition, variety, alternatives, replacement, explanations. | Do portion math inline; call AI for numbers. |
| `portions` | Pure functions: solve grams, scale nutrients, uncertainty allowance. | Touch the database. |
| `grocery` | Aggregate optional ingredients. | Require ingredients. |

Pure domain modules take plain inputs and return plain outputs. This is what makes the planner testable without a browser or a database.

## 6. Authentication and authorisation

- **Better Auth** with email/password. Passwords hashed by the library's KDF (never stored or logged in plaintext).
- Sessions: database-backed, HttpOnly + Secure + SameSite=Lax cookies, expiring and revocable.
- Authorisation is **not** a UI concern. Every repository function takes a `userId` from the session and adds `where user_id = ?`. Child rows (meals, planned foods) are reached through their parent plan, which is owner-scoped.
- Add an integration test that creates two accounts and asserts every read/write path crosses zero rows for the other account.
- Rate-limit auth, AI parsing, and any external lookup per session/IP.
- CSRF: server actions use Next.js's origin checks; route handlers validate content type and origin; cookies are SameSite.

If we later move to Supabase, RLS policies become the second line of defence, but the application scoping stays.

## 7. AI integration design

AI is an **interpreter and explainer**, never the source of truth.

### 7.1 Adapter

```
interface FoodParser {
  parse(input: string, context: ParseContext): Promise<ParsedFoodCandidate[]>
}
```

- `AiFoodParser` when `AI_API_KEY`/`AI_BASE_URL`/`AI_MODEL` are configured.
- `RuleFoodParser` fallback: split on commas/"and", trim, detect quantities, produce candidates with `needsIdentification` flags.
- Both return the same shape, so the UI doesn't care.

### 7.2 Guardrails

1. Strict JSON schema; reject and retry once on invalid output; then fall back to rules.
2. The model may return **names, descriptions, cuisine, preparation type/state, likely categories, dietary hints, and clarifying questions**. It may not return final nutrition values.
3. If it suggests a nutrition match, that is stored as a suggestion with `source_type = ai_estimate`, requiring explicit user approval. It is never `verified`.
4. All output goes to `food_candidates` with `status = pending`. Only an explicit user action creates a `food_item` / `nutrition_profile`.
5. Timeout (e.g., 20 s) and per-user rate limit.
6. Data minimisation: send only the food text and the minimal library vocabulary needed to avoid duplicates. **Never** send profile health data, allergies, or body metrics.
7. Log model name and latency, not raw personal text beyond what's needed to debug; make retention configurable.

### 7.3 Prompts (outline)

- **Parse:** "Extract each distinct food. Do not invent nutrition. If a detail materially changes identity (restaurant vs homemade, brand), ask one short question. Return JSON."
- **Explain (optional):** "Given these already-computed deltas, write one short sentence. Do not add health claims." If AI is off, template explanations are used.

## 8. Nutrition provider integration

- **Bundled seed** (`data/seed/foods/*.json`): each record has name, aliases, cuisine, category hints, per-100 g values, source metadata, and confidence. Seed data is versioned and reviewed like code.
- **Search** runs locally first (SQLite FTS5 or trigram). External providers are only queried on explicit user action.
- **USDA FoodData Central** (optional): server-side API key; results are presented as candidates with source URL and retrieval date. Public-domain data, but preparation state must be matched.
- **Open Food Facts** (future): packaged/barcode products; ODbL attribution required.
- **IFCT / INDB:** do not integrate until the user confirms access and redistribution terms. Document the licence in `nutrition_sources.license_note`.
- Every imported value keeps `source_values` intact. User edits go to overrides + revisions.

## 9. Voice

- `SpeechRecognition` / `webkitSpeechRecognition` when available.
- Stream the transcript into an editable textarea; nothing is parsed until the user taps "Parse".
- Unsupported browser: hide the mic, keep text entry.
- Server-side STT is a future provider decision, not MVP.

## 10. Security and privacy

| Concern | Control |
|---|---|
| Secrets | Server-only env vars; never `NEXT_PUBLIC_` for AI/DB secrets; `.env` gitignored. |
| Input | Zod validation, length limits, allow-lists for enums, parameterised SQL via Drizzle. |
| Output | React escaping; no `dangerouslySetInnerHTML` on user data. |
| AuthZ | Session-derived user id in every query; two-account cross-tenant tests. |
| Uploads | None in MVP. |
| Rate limits | Auth, AI parse, external nutrition search. |
| Backups | Encrypted at rest, restricted, tested restore, documented retention. |
| Privacy | Minimal PII; no health data to AI; deletion path. |
| Audit | `nutrition_revisions` is append-only and includes actor + reason. |
| Dependencies | Lockfile, review, regular updates. |

## 11. Performance targets

- 7-day plan generation: **< 2 s** server time for a 500-food library (planner is bounded; no LLM in the loop).
- Meal recalculation after one replacement: **< 100 ms**.
- Library search: **< 50 ms** for 10k foods (FTS5).
- Initial page: server-rendered, no blocking external calls.
- Mobile: usable at 360 px; no horizontal scrolling; touch targets ≥ 44 px.

## 12. Testing strategy

- **Unit (Vitest):** per-100 g scaling, null handling, rounding, target equations, uncertainty (no double count), portion solver bounds/invariants, allergen filtering, replacement isolation, seeded determinism.
- **Integration:** repository scoping with two users; nutrition approval/revision flow; plan persistence with snapshots.
- **E2E (Playwright):** the 8 acceptance scenarios from `01-prd.md` §10.
- **Fixtures:** a realistic food library (mixed Indian dishes, vegetarian/egg/non-veg, restaurant/packaged, verified/estimated/calculated, missing fields) and two contrasting profiles.
- **QA matrix:** see `07-roadmap-qa-launch.md` §5.

## 13. Deployment and operations

```
# development
nvm/node 22 LTS (local tarball or user's machine)
npm install
npm run db:migrate
npm run dev

# production (single server)
npm run build
npm start            # Node process, e.g. systemd service
sqlite3 app.db ".backup 'backups/app-$(date +%F).db'"   # nightly cron
```

- Environment: `DATABASE_URL`, `BETTER_AUTH_SECRET`, `BETTER_AUTH_URL`, optional `AI_*`, optional `USDA_FDC_API_KEY`.
- Migrations: Drizzle-generated SQL, applied on deploy, forward-only; back up before migrating.
- Monitoring: process health, error log, backup success. No third-party analytics in MVP.
- Retention: keep backups 30 days by default (configurable); delete account data on request.

## 14. What we deliberately do not add

Microservices, GraphQL, Redis, a job queue, vector search, event sourcing, an LLM in the planning loop, or a separate mobile app. Each would add operational and testing cost without serving the household-scale MVP. The modular monolith keeps the door open without paying for it now.
