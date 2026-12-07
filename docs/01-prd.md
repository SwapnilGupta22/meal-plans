# Diet Mixer — Product Requirements Document

**Version:** 0.1 (discovery)
**Date:** 2026-12-07
**Status:** Draft for review

---

## 1. Product understanding

Diet Mixer is a **household meal-planning workspace**. Its center of gravity is:

1. A shared, personal library of **prepared foods** a household actually eats.
2. A set of **person profiles**, each with their own nutritional requirements.
3. A **planner** that turns those two things into flexible meal plans with
   per-person portions.

The product loop is:

```
add foods once  →  define the people  →  generate a flexible plan
      ↑                                        ↓
      └────────  improve library  ←  replace / adjust / shop
```

It is deliberately **not** a food diary. We never ask the user to log what they
ate, keep streaks, or treat calories as a score. Nutrition exists to make
planning and portion decisions better, and to explain them.

The hardest and most valuable part is not CRUD. It is the combination of:

- **honest nutrition data** (per-100 g, sourced, confidence-labelled, correctable), and
- **personalised portions** (same food, different grams, different people).

## 2. Problem and insight

Planning balanced meals for a household is a repeated, high-friction decision.
The people who cook usually hold the whole plan in their heads, and existing
tools don't fit:

- **Calorie trackers** optimise logging after the fact. They add work instead of
  removing it.
- **Recipe apps** are collections, not planners. They don't know the people.
- **Automated meal planners** generate plans from recipes users won't cook, with
  identical portions for everyone.
- **Nutrition databases** are opaque about where numbers come from, which makes
  them untrustworthy for home-cooked Indian food.

Insight: a household already has a "food library" in its head. If we capture it
once, with honest nutrition, we can plan for several people with different
needs and different portions from the same dishes.

## 3. Target users and personas

**P1 — The household planner (primary).**
An adult who decides what the household eats. 25–60. Uses a phone more than a
laptop. Knows the food, not the nutrition science. Wants planning to take
minutes, not evenings.

**P2 — The family member (secondary viewer).**
Another adult in the household with different goals or restrictions. Rarely
adds food, but needs their own portions and plan. Needs to trust that their
allergy or preference is respected.

**P3 — The fitness- or health-oriented adult.**
Wants adequate protein, fat loss or maintenance, and an honest view of what a
meal provides. Sensitive to being handed a one-size-fits-all plan.

**P4 — The restricted eater.**
Vegetarian, egg-inclusive, allergic to a specific food, or managing a condition.
For them, safety and clarity outrank variety.

## 4. Jobs to be done

- *When I need to plan the week's meals,* I want a plan built from food we
  already eat, so I don't start from a blank page.
- *When I cook one dinner for the family,* I want to know how much each person
  should eat, because our needs differ.
- *When I add a food,* I want its nutrition to be transparent and correctable,
  so I can trust the plan without pretending it is exact.
- *When I don't like one item,* I want to swap it and see the impact, without
  rebuilding the week.
- *When someone has an allergy or preference,* I want it treated as a rule,
  not a suggestion.

## 5. Product principles (operationalised)

| Principle | How it shows up in the product |
|---|---|
| Food-first, not calorie-first | Food name and portion are the largest elements; kcal is a secondary label. Home is a plan, not a dashboard. |
| Personalisation is essential | Every plan belongs to a person profile. The same food can appear with different grams for different profiles. |
| Flexibility over rigidity | Every generated meal/food is editable. Single-item replacement; no forced full regeneration. |
| Realistic estimates | Every nutrition profile carries a source and a confidence label. Missing values show as unknown, never zero. |
| Sustainable everyday eating | No moral labels on food. No "good/bad" scoring. Indian foods are first-class, not a special case. |
| Plan, don't police | No diary, streaks, consumption logging, or guilt mechanics. |

## 6. Scope

### MVP (must ship)

1. Email/password authentication and isolated user data.
2. Multiple person profiles under one account.
3. Prepared-food library with categories, dietary type, allergens, tags, favourites.
4. Text-based multi-item food entry with a review step per item.
5. Nutrition per 100 g with source, confidence, manual editing, revision history.
6. Serving presets mapped to grams.
7. Individual nutritional targets (auto-estimated, manually overridable).
8. Personalised meal-plan generation for 3, 5, or 7 days.
9. Recommended portions per person, in grams plus serving equivalent.
10. Meal alternatives, single-food replacement, portion adjustment.
11. Dynamic meal/day recalculation without full-plan regeneration.
12. Conservative 20% calorie uncertainty allowance in planning (never in saved food data).
13. Responsive mobile-first web UI.

### Should (ship if the core is solid)

- Voice entry (browser speech-to-text, progressive enhancement).
- Favourites, search, filters, tags.
- Variety controls and short recommendation explanations.
- Basic grocery list from optional ingredient data.
- PWA install.
- Duplicate-food detection.

### Future (explicitly out)

Recipe editor, barcode/photo capture, restaurant menu integrations, micronutrient planning, offline-first sync, native apps, household shopping coordination, therapeutic diets, social features.

### Non-goals

- Daily food logging or a consumption diary.
- Weight-loss challenges, streaks, or gamification.
- Workout tracking.
- Medical diagnosis or therapeutic diet prescription.
- A general recipe management system.
- Requiring ingredient-level entry before a food can be used.

## 7. Functional requirements

Priorities: **M** = MVP, **S** = should, **F** = future.

### 7.1 Accounts and access

- **AUTH-1 (M):** A user can create an account and sign in.
- **AUTH-2 (M):** Sessions are server-side, in HttpOnly cookies, with CSRF protection.
- **AUTH-3 (M):** Every user-owned row is scoped to its account. One account can never read another's data.
- **AUTH-4 (S):** Account data export and account deletion.

### 7.2 Person profiles

- **PROF-1 (M):** Multiple profiles per account (family members).
- **PROF-2 (M):** Name, age/DOB, sex (optional), height, weight, goal weight, activity, exercise frequency, goal, dietary preference, allergies, health notes.
- **PROF-3 (M):** Energy and macro targets are estimated from the profile, explained as estimates, and can be manually overridden.
- **PROF-4 (M):** Allergies are hard constraints in every plan and replacement.
- **PROF-5 (M):** Dietary preference filters foods (vegetarian, ovo-vegetarian, non-vegetarian, vegan).
- **PROF-6 (M):** A health condition that needs clinical nutrition triggers a "seek qualified guidance" note; the app does not prescribe a therapeutic diet.
- **PROF-7 (S):** Per-profile planning settings (meal count, energy split, variety, uncertainty allowance).

### 7.3 Food library

- **FOOD-1 (M):** Create, edit, archive prepared food items. Archive, not hard delete, when referenced by a plan.
- **FOOD-2 (M):** A food belongs to 0..n meal categories (breakfast, lunch, dinner, snacks).
- **FOOD-3 (M):** Dietary type (vegan / vegetarian / ovo-vegetarian / non-vegetarian).
- **FOOD-4 (M):** Preparation type (homemade / restaurant / packaged / other) and preparation state (raw / cooked / fried / grilled / …).
- **FOOD-5 (M):** Allergen tags plus a "allergens reviewed" flag. Unknown is not "free from".
- **FOOD-6 (M):** Serving presets (bowl, plate, piece, cup, burger…) each with an estimated gram weight, editable.
- **FOOD-7 (M):** Tags and favourite flag.
- **FOOD-8 (M):** Search by name; filter by category, dietary type, favourite, tag.
- **FOOD-9 (S):** Optional ingredient list for future grocery lists.
- **FOOD-10 (S):** Duplicate detection warns before creating a near-identical food.

### 7.4 Food entry and nutrition

- **ENTRY-1 (M):** Free-text entry, including multiple foods in one sentence ("vegetable poha, paneer bhurji and masala dosa").
- **ENTRY-2 (S):** Voice entry via browser speech-to-text; transcript is editable before parsing.
- **ENTRY-3 (M):** Each parsed item becomes an independent candidate the user reviews separately.
- **ENTRY-4 (M):** The app asks a clarifying question only when the answer materially changes identification or nutrition (e.g., "restaurant or homemade?").
- **ENTRY-5 (M):** Without an AI key the flow still works through a deterministic parser + manual entry.
- **NUT-1 (M):** All nutrition is stored per 100 g edible portion.
- **NUT-2 (M):** Missing nutrients are `null`, displayed as "unknown" (`—`), never silently zero.
- **NUT-3 (M):** Each nutrition profile records source name/type/URL, retrieval date, serving basis, and preparation state.
- **NUT-4 (M):** Confidence is `verified`, `calculated`, or `estimated` (no invented percentages).
- **NUT-5 (M):** The user can edit individual fields; the original source values remain preserved.
- **NUT-6 (M):** Every nutrition change creates an append-only revision with previous/new values, reason, author, time.
- **NUT-7 (M):** A food is only usable in planning after its nutrition is approved.
- **NUT-8 (M):** Nutrition calculations are deterministic: `per100g × grams / 100`; rounding only at display.
- **NUT-9 (M):** Source-provided energy is never automatically recomputed from macros; a macro-derived value is a separate `calculated` value and is labelled as such.

### 7.5 Meal planning

- **PLAN-1 (M):** Plans for 3, 5, or 7 days, starting on a chosen date.
- **PLAN-2 (M):** Configurable meals per day (breakfast / lunch / dinner / snacks; more than one snack allowed).
- **PLAN-3 (M):** Only eligible foods: not archived, approved nutrition, respects allergies and dietary preference, excluded dislikes.
- **PLAN-4 (M):** Balance is evaluated across the day (and softly across the week), not forced identical macro ratios per meal.
- **PLAN-5 (M):** Each food gets a recommended portion per person, in grams, with serving equivalent.
- **PLAN-6 (M):** Each food/meal/day shows kcal, protein, carbs, fat, and fibre where available.
- **PLAN-7 (M):** Each meal offers nutritionally evaluated alternatives.
- **PLAN-8 (M):** Replacing one food recalculates that meal and that day only; other meals/days are untouched.
- **PLAN-9 (M):** Changing grams recalculates immediately and flags gaps/surpluses.
- **PLAN-10 (M):** The 20% uncertainty allowance is applied inside the planning evaluation for uncertain foods; displayed estimates and stored food values are unchanged.
- **PLAN-11 (S):** Short, template-based explanations for material recommendations (no nutrition lectures).
- **PLAN-12 (M):** Variety: avoid repeating the same food excessively when alternatives exist.
- **PLAN-13 (M):** Plans can be saved, renamed, archived, and reopened.
- **PLAN-14 (S):** Regenerate a single day or meal on request.

### 7.6 Grocery

- **GRO-1 (S):** Generate a grocery list from a plan's optional ingredient data.
- **GRO-2 (S):** Merge duplicate ingredients and aggregate compatible units.
- **GRO-3 (S):** Check off items.
- **GRO-4 (S):** Foods without ingredients never block planning or list generation.

### 7.7 UX and non-functional

- **UX-1 (M):** Responsive from 360 px phone to desktop; mobile-first.
- **UX-2 (M):** Accessible: semantic HTML, keyboard operable, visible focus, contrast AA, touch targets ≥ 44 px.
- **UX-3 (M):** Onboarding asks only for what planning needs now; everything else is progressive.
- **UX-4 (S):** Installable PWA.
- **NFR-1 (M):** Server-side validation of every input; safe error handling.
- **NFR-2 (M):** AI and external-service keys stay server-side; rate limits on expensive endpoints.
- **NFR-3 (M):** Database backups and a documented restore path.
- **NFR-4 (M):** Deterministic tests for every nutrition/portion calculation.
- **NFR-5 (M):** AI output is staged in a candidate area and cannot become trusted data without user approval.

## 8. Key flows

**F1 — First run**
Create account → create first person (name + basics, skip allowed) → add 3 foods (text) → review nutrition → generate first 3-day plan.

**F2 — Add multiple foods**
Text or voice → transcript editable → parse into candidates → review each: identify/match/approve or edit → save to library.

**F3 — Plan the week**
Pick person + 3/5/7 days + start date → generate → overview (per day, per meal) → replace one food → adjust a portion → accept → grocery list.

**F4 — Family portions**
Open plan for person A → same foods as person B's plan but different grams → switch profile → see the other person's portion for the same meal.

**F5 — Improve a meal**
Meal detail → gap summary ("protein low, fibre okay") → alternatives → add/replace → recalculated totals → short explanation.

**F6 — No reliable nutrition match**
Add "restaurant chicken burger" → no confident match → app offers a clearly labelled estimate or manual entry → user approves as `estimated` → usable, never presented as verified.

## 9. Data and privacy requirements

- Collect the minimum: name/handle, auth identifier, body metrics needed for targets, dietary constraints.
- Health notes are optional and never sent to an AI provider. Food text sent to AI contains no profile data.
- Per-account isolation is enforced in the data layer and tested.
- Passwords are hashed with a modern KDF; sessions are revocable.
- Backup contains personal data: encrypt at rest, restrict access, document retention.
- Deletion removes or anonymises all user-owned records, including plans and revisions (or archives them with the account).
- No third-party analytics with health inferences in the MVP.

## 10. Acceptance criteria (testable)

1. **Add a food:** "vegetable poha" produces a match with visible source and confidence; the user can approve or edit; the saved profile is per 100 g and appears in the library.
2. **Add multiple foods:** one entry with 4 foods creates 4 independent review candidates; rejecting one does not affect the others.
3. **Different people, different portions:** two profiles sharing a library receive different gram recommendations from their own targets, and each plan shows only that profile's numbers.
4. **Build a meal plan:** a 7-day request returns a practical plan from available foods with portions, daily totals, and no allergy violation.
5. **Replace a food:** replacing one lunch item leaves all other meals byte-for-byte unchanged (or equivalent) and updates only the affected meal/day totals.
6. **Uncertain nutrition:** an estimated 500 kcal food is displayed as 500 but evaluated at 600 in planning; the stored profile remains 500.
7. **No reliable match:** an unfamiliar dish yields no "verified" claim; the user can save a labelled estimate or manual values, and planning treats it as estimated.
8. **Family meal:** two people eating the same dinner foods get separate portions and separate daily summaries.

## 11. Success metrics

Measure whether the app helps people plan and choose food, not how much they log.

| Area | Metric | How measured | Initial target stance |
|---|---|---|---|
| Food library | Foods added; % with approved nutrition; time per food | Product events | Set baseline after 2 weeks of dogfooding; aim to reduce time-to-add |
| Planning | Plans generated; % accepted/edited; replacements per plan; time to usable plan | Product events | Measure first; target "median < 5 min to accepted plan" after baseline |
| Personalisation | % plans using the right profile; portion edits; user rating of portions | Events + in-app thumbs | Target zero cross-profile errors; portion satisfaction measured, not assumed |
| Nutrition reliability | % values with source; % estimates labelled; correction frequency; missing-value incidents | DB audit | 100% of saved profiles have source + confidence; 0 missing values stored as zero |
| Retention | Weekly active households; repeat plans; library reuse | Product events | Compare cohorts; no arbitrary % target before baseline |
| Usefulness | "This saved me time deciding" self-report | In-app survey | Qualitative target: majority agree after 4 weeks |

Explicitly **not** a success metric: daily logging streak, calories tracked, time in app.

## 12. Open product decisions

See `02-open-questions-risks.md`. The blocking decisions are deployment model, AI provider, voice scope, and nutrition seed data.
