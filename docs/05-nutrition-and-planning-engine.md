# Nutrition, Uncertainty, and Meal Planning Engine

**Status:** Design v0.1. This document is the source of truth for the calculations the app must reproduce.

All food values in worked examples are **illustrative**, not authoritative. They exist to prove the math, not to seed the database.

---

# A. Nutrition model

## A1. Baseline and storage

- Canonical basis: **100 g of edible portion**.
- Canonical quantity: **grams**. Serving presets are a convenience layer that resolves to grams.
- Stored per food: energy (kcal), protein, carbohydrate, fat, fibre. Optional: saturated fat, sugars, sodium, micronutrients.
- A food has one **current approved** nutrition profile at a time; older profiles are kept as superseded history.

## A2. Null semantics and rounding

- Missing = `NULL`. The UI renders `—` and the label "unknown". **Never 0.**
- Calculations keep full precision. Round only for display:
  - kcal: nearest 1 (day totals nearest 10 is acceptable for summaries)
  - macros and fibre: 1 decimal
  - grams: nearest 1 g in display; generated portions are quantised to 5 g
  - per-100 g values: as stored (up to 2 decimals)
- A total with a missing component is shown as "≥ X" or "X (some values unknown)" rather than pretending the missing part is zero.

## A3. Source hierarchy

When searching for a match, prefer:

1. Official manufacturer label (packaged food).
2. IFCT (Indian Food Composition Tables) - **only after access/redistribution terms are confirmed**.
3. INDB - **only after access/licensing is confirmed**.
4. USDA FoodData Central - public domain, but match preparation state and food form.
5. Official restaurant nutrition disclosure.
6. Other credible database (e.g., Open Food Facts for packaged products, with ODbL attribution).
7. AI-assisted estimate - always `estimated`, never auto-approved.

The hierarchy is a preference, not a guarantee. A raw-ingredient value is not automatically a valid match for a cooked mixed dish. If no source matches the preparation state, it is better to show "no reliable match" than to borrow a wrong number.

## A4. Confidence classification

Decision tree, applied to the **specific food and preparation**:

```
Is there an official label/disclosure or an analytical value for this exact food
and preparation state?
  yes → verified
  no
   ↓
Can the value be derived from a known recipe (ingredients + quantities) with
documented assumptions?
  yes → calculated
  no
   ↓
Is it a generic/close match, an incomplete match, or an AI-assisted value?
  yes → estimated
```

Rules:

- Confidence belongs to the nutrition profile, not the food name.
- A generic USDA match for "poha" is `estimated`, not `verified`, unless the form matches and the user accepts it as such.
- No percentage confidence unless a validated method exists.
- A user's manual values are `estimated` unless they paste an official source; the UI records the source they claim. We do not call user-entered values verified automatically.

## A5. Matching workflow

1. Normalise the candidate name: lowercase, strip punctuation, keep food words, expand common synonyms (`curd`/`yogurt`, `roti`/`chapati`/`phulka`).
2. Determine preparation state and type (homemade/restaurant/packaged) from the description; ask only if it changes the match.
3. Search local seed and approved foods first; then optional external providers on explicit request.
4. Score candidates:
   - name/synonym similarity (highest weight),
   - preparation state compatibility (hard penalty if mismatched),
   - cuisine/food form,
   - dietary compatibility (informational),
   - source quality.
5. Show the best match plus up to 3 alternatives with source, basis, preparation state, and confidence.
6. The user accepts, edits, searches again, or enters values manually. Nothing is saved as approved without this step.

## A6. Overrides and revisions

- `source_values` is the raw retrieved data and is immutable.
- User edits change the final fields and are recorded in `field_overrides` with a reason.
- Every change appends a `nutrition_revisions` row (previous/new values, actor, reason, time).
- The UI shows "edited by you" next to overridden fields and still displays the original source values on demand.

## A7. Preparation state

Raw, cooked, boiled, steamed, fried, grilled, roasted, baked, prepared. A match must not silently cross states (e.g., raw rice vs cooked rice is a ~3x water difference). When the state is unknown, it is shown as unknown and the match is `estimated`.

## A8. Deterministic scaling

```
nutrient(amount) = per100g × grams / 100
```

Source-provided energy is authoritative for display. If energy is missing but macros exist, compute Atwater energy (protein 4, carbs 4, fat 9) and label it `calculated from macros`; never overwrite source energy. Differences between label energy and macro-derived energy are expected (fibre, rounding, conventions) and are not "fixed".

---

# B. The 20% uncertainty allowance

## B1. Principle

Prepared-food calories are often underestimated because of oil, ghee, sauces, larger servings, and restaurant preparation. The planner therefore evaluates uncertain foods conservatively, while showing the honest estimate.

**The allowance is a planning assumption, not a correction to the food.**

## B2. Formula

Applied per food item, once:

```
uncertain_kcal(item) = kcal(item) × allowance   if confidence(item) ∈ applies_to
                     = 0                        otherwise

conservative_kcal(meal) = Σ (kcal(item) + uncertain_kcal(item))
```

Defaults: `allowance = 0.20`, `applies_to = ["estimated"]`.

- `verified` is never uplifted by default.
- `calculated` is not uplifted by default (it can be configured, because a recipe can omit oil).
- Applying at the leaf-item level and summing once prevents double counting.
- Ranges: if a source provides a range, evaluate the upper bound for planning and display the range.

## B3. Worked examples

**Single food:** estimated 500 kcal → displayed 500, planning 500 × 1.20 = **600 kcal**.

**Mixed meal:** estimated item 400 kcal + verified item 200 kcal.
- Displayed total: **600 kcal**.
- Planning total: 400 × 1.20 + 200 = **680 kcal**.
- Uplift: 80 kcal, which is 20% of the uncertain 400, not 20% of 600.

**Already conservative:** a 600 kcal meal whose items were already individually rounded up by the source is still evaluated at 720 if all are `estimated`. The app does not try to guess the source's own conservatism; it shows the assumption and lets the user change it.

## B4. Where it applies, and where it does not

Applies:
- Energy evaluation inside plan generation, portion solving, gap analysis, and "will this fit my day" checks.
- The separate "conservative planning estimate" shown to the user when useful.

Never applies:
- Stored `nutrition_profiles` values.
- The displayed estimate.
- Protein, carbohydrate, fat, or fibre by default.
- Twice (e.g., once per food and again on the meal total).
- To `verified` values without an explicit reason.

## B5. Configuration

`planning_settings.calorie_uncertainty_allowance` (0–1, default 0.20) and
`uncertainty_applies_to` (default `["estimated"]`). The plan stores a snapshot of both so old plans remain reproducible.

## B6. User-facing copy

- "Estimated: 500 kcal"
- "Planning buffer: +100 kcal (20% allowance for possible underestimation)"
- "Conservative planning estimate: 600 kcal"
- "This is not a claim that the meal contains 600 kcal."

Never show the conservative number as the headline.

---

# C. Individual nutritional targets

These are **estimates**, not prescriptions. The UI says so, explains the inputs, and allows manual overrides.

## C1. Energy

```
BMR (Mifflin-St Jeor):
  male:    10×weight_kg + 6.25×height_cm − 5×age + 5
  female:  10×weight_kg + 6.25×height_cm − 5×age − 161
  other/unspecified: average of the two, or ask; explain the limitation

TDEE = BMR × activity_factor
  sedentary 1.20 | light 1.375 | moderate 1.55 | active 1.725 | very_active 1.90

goal adjustment:
  fat_loss:     −15% (range −10% to −20%)
  maintenance:   0%
  muscle_gain:  +8%  (range +5% to +10%)
  general_health: 0%
```

Round to the nearest 10 kcal for display, keep the unrounded value internally.

Guardrails: if the result is below 1200 kcal (female) / 1500 kcal (male) or above 4000 kcal, show a prominent "this estimate is outside a typical range; consider professional guidance" warning. Do not silently clamp. Users with a BMI under 18.5 or over 30, or who are pregnant, see a guidance note.

## C2. Macros

```
protein_g = weight_kg × protein_factor
  general adult: 1.2 g/kg
  fat loss / preserving muscle: 1.6 g/kg
  muscle gain: 1.8 g/kg
  (range 1.0–2.0; condition-specific users are told to seek guidance)

fat_g = energy_kcal × fat_share / 9
  fat_share: 0.27–0.30 default (fat loss 0.30, muscle gain 0.27)

carbs_g = (energy_kcal − protein_g×4 − fat_g×9) / 4
  if negative → warn and set energy estimate invalid

fibre_g = clamp(14 g per 1000 kcal, 25, 40)
```

These are planning defaults, not medical advice. Manual targets always win.

## C3. Display

Show a target **range** where useful (e.g., energy ±5%, protein "at least X g") rather than a single false-precision number.

## C4. Health considerations

- Allergies and explicit dietary preferences: hard constraints.
- Health notes: stored, visible, and used to show a "seek qualified medical/dietetic guidance" banner. The app does not independently prescribe a therapeutic diet.
- Pregnancy, kidney disease, diabetes, and similar conditions: guidance banner, no specialised macro prescription.

## C5. Worked target examples

**Profile A - Meera:** female, 52 y, 160 cm, 68 kg, moderate activity, fat loss.

```
BMR  = 10(68) + 6.25(160) − 5(52) − 161 = 680 + 1000 − 260 − 161 = 1259 kcal
TDEE = 1259 × 1.55 = 1951.5 kcal
Target = 1951.5 × 0.85 = 1658.7 → 1660 kcal (display)
Protein = 68 × 1.6 = 108.8 → 109 g (436 kcal)
Fat = 1660 × 0.30 = 498 kcal → 55 g (495 kcal)
Carbs = (1660 − 436 − 495) / 4 = 182.25 → 182 g
Fibre = clamp(14 × 1.66, 25, 40) = 25 g
```

**Profile B - Arjun:** male, 24 y, 178 cm, 76 kg, active, muscle gain.

```
BMR  = 10(76) + 6.25(178) − 5(24) + 5 = 760 + 1112.5 − 120 + 5 = 1757.5 kcal
TDEE = 1757.5 × 1.725 = 3031.7 kcal
Target = 3031.7 × 1.08 = 3274.2 → 3270 kcal (display)
Protein = 76 × 1.8 = 136.8 → 137 g (548 kcal)
Fat = 3270 × 0.27 = 882.9 kcal → 98 g (882 kcal)
Carbs = (3270 − 548 − 882) / 4 = 460 g
Fibre = clamp(14 × 3.27, 25, 40) = 40 g
```

The two profiles differ by ~2x in energy and ~25% in protein per kg. Same library, different portions.

---

# D. Portion calculation

## D1. Scaling

For food `i` at `g` grams:

```
kcal_i = kcal100_i × g / 100
protein_i = p100_i × g / 100   (same for carbs, fat, fibre)
```

## D2. Serving presets

Each food may have presets (`1 bowl = 180 g`, `1 roti = 40 g`, `1 burger = 220 g`) with `verified` or `estimated` confidence. The UI shows grams first and the serving equivalent second:

> 180 g · about 1 bowl

The user can edit grams or pick a preset. Presets are per-food estimates, never global assumptions (an "Indian bowl" is not a universal unit).

## D3. Planner bounds

Generated portions respect per-food realistic bounds:

```
min_g = max(20 g, 0.5 × default_serving or 0.5 × smallest preset)
max_g = min(600 g, 3 × default_serving or 3 × largest preset)
```

Food-specific overrides are allowed. User edits are not clamped by these bounds; they are warned if extreme. Bounds exist to keep *generated* plans cookable.

## D4. Solver formulation

For a meal with selected foods `i` and targets `E_m` (energy), `P_m` (protein floor), `F_m` (fat), `C_m` (carbs), `Fib_m` (fibre floor):

```
minimise J(g) =
    wE  · ((Ê(g) − E_m) / E_m)²          // Ê uses conservative kcal
  + wP  · (max(0, P_m − P(g)) / P_m)²    // one-sided protein shortfall
  + wF  · ((F(g) − F_m) / F_m)²
  + wC  · ((C(g) − C_m) / C_m)²
  + wFib· (max(0, Fib_m − Fib(g)) / Fib_m)²
  + wS  · Σ ((g_i − s_i) / s_i)²          // stay near a sensible serving
subject to  min_i ≤ g_i ≤ max_i
```

Default weights (tunable, documented): `wP = 3`, `wE = 2`, `wFib = 1`, `wF = 1`, `wC = 0.5`, `wS = 0.5`.
Protein is weighted highest because adequate protein is the most common gap in Indian vegetarian meals and the brief prioritises it. Energy is evaluated conservatively.

## D5. Algorithm (deterministic, no black box)

```
solvePortions(foods, mealTargets):
  g = initial portions (default serving, scaled so conservative kcal ≈ E_m)
  repeat 4 times:
    for each food i:
      g_i = argmin over [min_i, max_i] of J(g)   # golden-section search, 1D
      g_i = round to 5 g
  return g
```

Cost: ~4 foods × 4 passes × ~20 evaluations = ~320 cheap evaluations per meal. A 7-day plan with 4 meals/day solves 28 meals → well under the 2 s budget.

Why not an LP/ILP solver: the objective is non-linear (squared relative errors, one-sided floors) and the problem is tiny. Coordinate descent is deterministic, easy to explain, easy to bound, and easy to test. Optimisation is a means, not the product.

## D6. Invariants

- Every portion is within `[min_i, max_i]` for generated plans.
- Portions are multiples of 5 g.
- No negative or zero portions.
- Totals equal the sum of item contributions within rounding.
- Same inputs + same seed → identical output.

---

# E. Meal planning algorithm

## E1. Inputs

- Person profile (targets, allergies, dietary preference, dislikes, goal)
- Planning settings (meal structure, allowance, variety, preparation time)
- Food library (approved foods, categories, tags, servings, allergens)
- Plan period and start date
- Seed (for reproducible randomness)

## E2. Hard filters (never negotiable)

A food is excluded if any is true:

1. Archived, or no approved current nutrition profile.
2. Contains an allergen in the person's allergy list.
3. Person has allergies and the food's `allergens_reviewed = 0` (unknown is not safe).
4. Violates dietary preference (see §2 of the data model).
5. Disliked by this person.
6. Exceeds a configured prep-time limit (if set).

If filtering leaves too few foods, the planner does **not** relax 1–5. It relaxes only soft constraints (category fit, variety) and explains the shortage.

## E3. Meal structure

From `planning_settings.meal_structure`, e.g.:

```
breakfast 25% | lunch 35% | dinner 30% | snacks 10%
```

Per-meal targets:

```
E_m = energy_target × share
P_m = protein_target × share        (a floor, not a ceiling)
Fib_m = fibre_target × share
```

No requirement that every meal has the same macro ratio. The day and week are balanced; individual meals may lean carb or protein.

## E4. Candidate meal composition

For each meal slot, infer roles from nutrient composition (not rigid cuisine rules):

```
protein_dense: protein_kcal / total_kcal ≥ 0.30 or tag high_protein
carb_base:     carb_kcal / total_kcal ≥ 0.50
fibre_rich:    fibre per 100 kcal ≥ 1 g or tag high_fibre or category vegetable
accompaniment: dairy/side/snack-like (low energy density, small serving)
```

Compose 2–4 foods:

- Aim for one base, one protein-dense item, one fibre-rich item when the library has them.
- Never two foods that are the same base (e.g., rice + roti) unless the solver proves the portion is sensible; prefer diversity.
- A food may fill multiple roles.

Candidate scoring (per meal):

```
score = 0.30 × gapFit          // how much it covers the meal's expected deficit
      + 0.20 × categoryFit    // belongs to this meal category
      + 0.15 × preference     // favourite / frequently used
      + 0.15 × variety        // penalty for repeats
      + 0.10 × proteinDensity
      + 0.05 × prepTime
      + 0.05 × seededJitter
```

Take the top K (e.g., 8), then weighted-sample without replacement using a seeded RNG, with role requirements enforced. This avoids both repetition and chaotic output.

## E5. Meal solve

Run `solvePortions` with the selected foods and meal targets. If the resulting meal is more than 10% off on conservative energy or below the 80% protein floor:

1. Try a different combination from the top-K (up to N attempts, e.g., 12).
2. If still failing, keep the best and attach a gap note ("protein is 8 g below this meal's share").
3. Never fail the whole plan for one imperfect meal.

## E6. Day balancing

After all meals for a day:

```
dayTotals = Σ mealTotals
dayConservativeKcal = Σ conservative meal kcal
```

- If conservative energy is > +10% of target: trim the largest fat/carb contributors by up to 15% within bounds, or swap one item for a lighter alternative.
- If protein is > 10% below target: raise protein-dense portions within bounds, or add a small protein side to the lowest-protein meal.
- If fibre is below target: add a fruit/veg/snack item if a snack slot exists.
- Limit automatic day adjustments to **2 changes** to avoid churn. Then stop, even if imperfect.
- Show an honest day summary: on target / over / under, with reasons.

## E7. Variety across the plan

```
repeatPenalty(food, dayIndex) = 0.15 × max(0, usesInLast(repeatWindow) − 1)
```

- Default `avoid_repeats_days = 2`; the same food should not appear twice in the same meal on consecutive days.
- Soft cap: a food appears at most 3 times in a 7-day plan when the eligible library has ≥ 15 foods.
- If the library is small, variety yields to the "no weird plan" rule and the UI explains it.
- Favourites get a bonus but cannot monopolise a plan.

## E8. Alternatives

Two kinds:

**Food alternative** (replace one item, keep the rest):
- Candidates: eligible foods in a compatible category/role.
- Estimate the portion that replaces the removed item's nutrient contribution.
- Rank by weighted nutrient distance, preference, and variety.
- Show deltas: kcal, protein, fibre; label "higher protein", "lower energy", "more fibre".
- Do not call two options "interchangeable" if portions or nutrients differ materially; show the difference.

**Meal alternative** (replace the whole meal):
- Compose and solve 3–5 full alternative meals.
- Rank by target fit (the same objective as generation).
- Show the top 3 with their portions and totals.

## E9. Replacement and recalculation

When the user replaces one food:

1. Remove the old item; insert the new one.
2. Keep every other food's grams **fixed** (predictability first).
3. Choose the new food's grams to best match the removed item's contribution within bounds.
4. Recompute the meal, then the day, then the plan summary for that day.
5. If the meal drifts beyond thresholds, show a one-tap "Rebalance this meal" suggestion (re-solves all foods in that meal). Do not auto-change other foods.
6. Increment the plan revision; mark grocery data stale.
7. **Do not touch any other planned meal.** This is asserted in tests.

When the user adjusts a portion:
- Recompute immediately; show the delta and the remaining day budget.
- Keep the user's grams even if outside the planner's preferred bounds; warn only.

## E10. Explanations

Template-based, from computed deltas. Examples:

- "Adds 12 g protein while keeping this meal within 5% of its energy target."
- "Similar energy, 3 g more fibre than the current option."
- "This portion brings the day closer to your protein target."
- "Chosen because your day was low in fibre."

Never claim insulin effects, detox, inflammation, or other unsupported health outcomes. AI may optionally rephrase a template, but the numbers come from the engine.

## E11. Determinism and performance

- A plan generation call takes a `seed`. Same profile + library + settings + seed → same plan.
- "Shuffle" gives a new seed; "Regenerate" is explicit.
- All randomness is seeded; no `Math.random()` in the planner.
- Complexity is bounded: at most 4 foods/meal, 12 combination attempts, 4 solver passes.

## E12. Edge cases

| Case | Behaviour |
|---|---|
| Empty library | Explain; link to add food. No empty plan. |
| < 5 eligible foods | Generate but warn; relax category fit before variety. |
| No protein-dense food | Plan with a visible protein-gap note and suggest adding one. |
| All foods estimated | Banner: portions use the 20% planning buffer; user can lower it. |
| Allergy filter removes everything | Show excluded foods and why; ask to review allergen data. Do not silently relax. |
| Profile lacks age/sex/height/weight | Require manual targets or ask for the missing field. |
| Target outside typical range | Warn and suggest professional guidance; do not clamp silently. |
| Meal structure shares don't sum to 1 | Normalise and explain, or reject at settings save. |
| User portion is extreme | Accept, warn, show impact. |
| Food archived after plan creation | Existing plan keeps its snapshot; replacement search excludes it. |
| Nutrition updated after plan creation | Plan keeps its snapshot until the user refreshes. |

## E13. Pseudocode

```ts
function generatePlan(input): Plan {
  const eligible = filterEligible(input.foods, input.profile, input.settings)
  if (eligible.length === 0) throw new EmptyLibraryError(...)

  const rng = seededRng(input.seed)
  const meals = []
  for (const date of days(input.startDate, input.durationDays)) {
    for (const slot of input.settings.mealStructure) {
      const targets = mealTargets(input.profile.targets, slot.share)
      const picks = composeMeal(eligible, slot, targets, rng, input.history)
      const solved = solvePortions(picks, targets)
      meals.push({ date, slot, foods: solved })
    }
    rebalanceDay(mealsFor(date), input.profile.targets, input.settings)
  }
  return persistPlan(meals)
}

function replaceFood(plan, mealId, oldFoodId, newFoodId) {
  const meal = plan.meal(mealId)
  const removed = meal.food(oldFoodId)
  const added = matchContribution(newFoodId, removed)   // keep others fixed
  meal.foods = meal.foods.filter(f => f.id !== oldFoodId).concat(added)
  recomputeMeal(meal); recomputeDay(meal.date); plan.revision++
  return plan                                         // other meals untouched
}
```

---

# F. Worked examples

## F1. Same breakfast, two people

Foods (illustrative, all `estimated`): poha 160 kcal / 4.2 P / 24 C / 5.8 F / 2.5 fibre per 100 g; curd 60 / 3.5 / 4.7 / 3.3 / 0; boiled egg 155 / 13 / 1.1 / 11 / 0.

Breakfast = 25% of daily targets.

| | Meera (1660 kcal, 109 P) | Arjun (3270 kcal, 137 P) |
|---|---|---|
| Breakfast energy | 415 kcal | 817.5 kcal |
| Protein floor (25%) | 27.3 g | 34.3 g |
| Poha | **120 g** | **300 g** |
| Curd | **150 g** | **200 g** |
| Boiled egg | **100 g** (2 eggs) | **150 g** (3 eggs) |
| Meal energy | 437 kcal (+5%) | 832.5 kcal (+2%) |
| Meal protein | 23.3 g (85% of floor) | 39.1 g (114% of floor) |
| Fibre | 3.0 g | 7.5 g |

Same three foods, different grams: 2.5×, 1.33×, 1.5×. That is the core personalisation claim, demonstrated numerically.

## F2. Uncertainty, without double counting

| Item | Confidence | Displayed | Planning |
|---|---|---|---|
| Poha 120 g | estimated | 192 kcal | 230.4 kcal |
| Curd 150 g | verified | 90 kcal | 90 kcal |
| Egg 100 g | estimated | 155 kcal | 186 kcal |
| **Meal** | | **437 kcal** | **506.4 kcal** |

Uplift = 38.4 + 31 = 69.4 kcal = 20% of (192 + 155), not 20% of 437.

If the user sets the allowance to 0%, both columns equal 437.

## F3. Replacing one food

Lunch before: dal tadka 200 g, rice 150 g, mixed-veg sabzi 150 g.

```
dal   280 kcal / 13.0 P / 36 C / 9.0 F / 8.0 fibre
rice  195 kcal /  4.1 P / 42 C / 0.5 F / 0.6 fibre
sabzi 135 kcal /  3.8 P / 12 C / 7.5 F / 4.5 fibre
total 610 kcal / 20.8 P / 90 C / 17.0 F / 13.1 fibre
```

User replaces rice with roti. Other grams stay fixed by default; the new roti portion is chosen to best match the removed rice contribution within bounds, say 100 g:

```
roti  110 kcal / 3.0 P / 20 C / 1.5 F / 2.0 fibre
dal   280 kcal / 13.0 P / 36 C / 9.0 F / 8.0 fibre
sabzi 135 kcal /  3.8 P / 12 C / 7.5 F / 4.5 fibre
total 525 kcal / 19.8 P / 68 C / 18.0 F / 14.5 fibre
```

Deltas: −85 kcal, −1.1 P, −22 C, +1.0 F, +1.4 fibre. The meal is now under its energy share, so the UI offers **"Rebalance this meal"** (which may raise dal/sabzi and add a small protein side) instead of silently changing the other foods. Dinner and all other meals are untouched.

---

# G. Testable invariants

These become unit tests before the UI exists.

1. `scale(per100, g) == per100 × g / 100` for arbitrary values; null stays null.
2. A missing nutrient never renders or sums as 0.
3. Display rounding does not affect stored or subsequent calculations.
4. `conservative(meal) = Σ kcal + Σ uplift`, and uplift is 0 for verified foods (default settings).
5. Mixed verified/estimated meal: uplift equals 20% of the estimated calories only.
6. Setting the allowance to 0 makes conservative equal displayed.
7. The saved food profile is never mutated by planning.
8. Target equations reproduce the two worked examples within 1 kcal/1 g.
9. Portions from the solver are within bounds and multiples of 5 g.
10. Meal totals equal the sum of their foods within display rounding.
11. An allergy-matching food never appears in any generated plan or alternative.
12. A food with unknown allergens is never used for a person with allergies.
13. Replacing one food leaves every other planned meal's food ids and grams unchanged.
14. Same seed → identical plan; different seed may differ.
15. A 7-day plan for a 500-food library generates in under 2 s in the test environment.
16. The planner never queries the AI or the network.
