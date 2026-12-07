# Diet Mixer

A household meal-planning web app for people who cook for others. Build a personal
library of the foods you actually eat, define the people you plan for, and generate
flexible 3/5/7-day meal plans with **individual portions** for each person.

It is deliberately **not** a calorie tracker or food diary. Nutrition exists to make
planning and portion decisions better - honestly labelled, never treated as exact.

## Quick start

Requirements: Python 3.11+ (developed on 3.14), no third-party packages.

```bash
python3 run.py
```

Open <http://127.0.0.1:8000>. The database (`data/dietmixer.db`) is created on first run.

Optional demo household:

```bash
python3 scripts/demo_data.py    # demo@example.com / demo-password
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

45 tests: pure engine/target invariants plus HTTP-level acceptance, CSRF and
two-account isolation tests against a real server and SQLite database.

## What works

- Email/password accounts, isolated data, multiple person profiles per account
- Prepared-food library: categories, dietary type, prep type/state, allergens +
  reviewed flag, tags, favourites, serving presets, search/filters
- Text food entry (multi-item, voice progressive enhancement), per-item review
- Nutrition per 100 g with source, confidence, overrides and revision history
- Individual energy/protein/fat/carb/fibre targets (Mifflin-St Jeor + activity + goal,
  manual overrides) and planning settings
- Personalised 3/5/7-day plans, per-person gram portions, serving equivalents
- Alternatives, single-food replacement with isolated recalculation, portion edits,
  meal rebalance
- The 20% calorie uncertainty allowance inside planning only - never in saved or
  displayed food values
- Grocery list from optional ingredients; PWA manifest and static-asset caching

## Documentation

Start with [docs/README.md](docs/README.md). The MVP implementation record is
[docs/08-mvp-implementation.md](docs/08-mvp-implementation.md).

## Decision framework

This workspace also contains an OpenCode council setup (`.opencode/agents/`,
`opencode.jsonc`) used to make non-trivial product and stack decisions. The MVP stack
was chosen by that council; see `docs/08-mvp-implementation.md`.
