# Diet Mixer — Planning Package

This folder is the pre-code deliverable set for the Diet Mixer MVP. It maps to the
12 deliverables requested in the master brief.

| # | Deliverable | Document |
|---|---|---|
| 1 | Product understanding | `01-prd.md` §1–2 |
| 2 | PRD | `01-prd.md` |
| 3 | Assumptions & unresolved questions | `02-open-questions-risks.md` |
| 4 | Technical architecture | `03-architecture.md` |
| 5 | Database schema | `04-data-model.md` |
| 6 | Nutrition data & uncertainty methodology | `05-nutrition-and-planning-engine.md` §A–B |
| 7 | Meal planning algorithm | `05-nutrition-and-planning-engine.md` §C–F |
| 8 | Core user journeys | `06-ux-journeys-wireframes.md` §2 |
| 9 | Wireframe plan | `06-ux-journeys-wireframes.md` §3 |
| 10 | MVP roadmap | `07-roadmap-qa-launch.md` |
| 11 | Success metrics | `01-prd.md` §11, `07-roadmap-qa-launch.md` §7 |
| 12 | Technical & product risks | `02-open-questions-risks.md` §3 |
| — | MVP implementation record (stack ruling, tests, limitations) | `08-mvp-implementation.md` |
| — | Design system (tokens, states, motion, skill provenance) | `09-design-system.md` |

## Working name

**Diet Mixer.** The name is a placeholder; it should be tested with users before launch.

## Reading order

1. `01-prd.md` to agree on what we are building and what we are not.
2. `02-open-questions-risks.md` to make the blocking decisions.
3. `03-architecture.md` + `04-data-model.md` to agree on the technical shape.
4. `05-nutrition-and-planning-engine.md` for the logic that makes the product defensible.
5. `06-ux-journeys-wireframes.md` and `07-roadmap-qa-launch.md` to plan delivery.

## Status

**MVP implemented** on Stack B (Python 3.14 stdlib + SQLite + server-rendered UI), as a
provisional, reversible local build. See `08-mvp-implementation.md` for what was built,
the acceptance-scenario evidence and the known limitations. Production deployment and
nutrition-data licensing remain open decisions (`02-open-questions-risks.md`).
