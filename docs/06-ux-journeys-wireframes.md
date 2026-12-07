# User Journeys and Wireframes

**Status:** Plan v0.1. These are low-fidelity layouts to validate flow, not visual design.

---

## 1. UX principles and navigation

- **Mobile-first, not mobile-only.** 360 px is the design baseline; desktop uses the extra width for side-by-side meal/day context, not more metrics.
- **Food and portion lead.** The largest text on any plan screen is the food name and grams. Kcal is a secondary line.
- **One primary action per screen.** Add food, Generate plan, Replace, Save portion.
- **Progressive disclosure.** Details (source, micros, revision history) live behind a tap, not on the main surface.
- **No dead ends.** Every empty state explains what to do next.
- **Profile context is always visible.** A plan belongs to a person; the header says whose.

Navigation:

```
Mobile (bottom tabs)          Desktop (sidebar)
┌────┬─────┬───────┬─────┐     Plan
│Plan│Foods│People │More │     Foods
└────┴─────┴───────┴─────┘     People
                              Grocery (when a plan is open)
                              Settings
```

Five destinations maximum. Grocery appears inside a plan rather than as a fifth global tab in MVP.

---

## 2. Core user journeys

### J1 - First run (target: < 3 minutes to first plan)

1. Welcome → Create account (email, password) or Sign in.
2. "Who are we planning for?" → create first person:
   - name (required), age, sex (optional, explain why it's used), height, weight, activity, goal.
   - Dietary preference and allergies are offered but skippable; a warning explains that allergies only filter foods with reviewed allergen data.
   - "Skip for now" is available; targets then require manual entry.
3. Targets preview: "Estimated 1660 kcal/day, 109 g protein. These are estimates - edit."
4. "Add a few foods you eat" → text entry with examples.
5. Review nutrition candidates → approve at least one.
6. "Ready for a plan?" → 3-day default → Generate.
7. Plan overview with a one-line tour (replace, adjust, switch person).

Failure/empty states: no foods yet → generation blocked with an inline explanation; no targets → ask for the missing fields or manual targets.

### J2 - Add multiple foods by text

1. Foods → Add food.
2. Type: "vegetable poha, paneer bhurji and masala dosa".
3. Parse → 3 candidate cards, each independently reviewable.
4. Per candidate: name/description editable; category and dietary hints; nutrition match or manual entry.
5. Approve each → saved to library. Rejecting one never affects the others.
6. Summary: "2 added, 1 skipped."

If AI is unavailable, the rule parser still splits the list; identification and nutrition are manual.

### J3 - Add a food with no reliable match

1. "restaurant chicken burger" → match list shows only weak/generic options.
2. The app says: "No reliable match. You can save a labelled estimate or enter values."
3. Options: manual per-100 g entry, use a generic estimate (clearly `estimated`), or skip.
4. Never show a "verified" badge. The food is plannable only after approval.
5. Serving preset: "1 burger ≈ 220 g (estimated, editable)".

### J4 - Generate a 7-day plan

1. Plan → New plan.
2. Choose person (default profile preselected), 7 days, start date.
3. Optional: meals per day, variety, allowance (under "Planning settings", not in the main flow).
4. Generate → progress state (bounded, < 2 s target).
5. Overview: day tabs/cards, each meal with foods, portions, totals; day summary with on-target/over/under and gaps.
6. Actions: Replace, Adjust, Rebalance, Add food, Regenerate day.
7. Save/accept → plan becomes active.

Empty/error states: not enough eligible foods → explain which filters removed what; offer to review allergens or add foods.

### J5 - Replace one food

1. In a meal, tap a food → Replace.
2. Alternatives list with portions and deltas (kcal/protein/fibre), plus search.
3. Choose → the new portion is chosen to best match the removed contribution; other foods stay fixed.
4. Meal and day totals update; a "Rebalance this meal" prompt appears if the gap is material.
5. Other meals are visibly unchanged.

### J6 - Adjust a portion

1. Tap a food → Adjust portion.
2. Stepper ± 10 g, direct grams input, or serving preset.
3. Live: this portion's kcal/macros, meal total, remaining day budget, gap flags.
4. Save → `portion_status = user_adjusted`; the planner will not silently overwrite it on the next recalculation of that meal.

### J7 - Family portions from one library

1. People → two profiles exist.
2. Plan for Meera → generate → view breakfast.
3. Switch person (header) → plan for Arjun → same foods appear with larger portions.
4. Optional future: side-by-side family view. Not in MVP.

### J8 - Grocery list (should-have)

1. Open a plan → Grocery.
2. If foods have ingredients: aggregated list grouped by section, with quantities merged where units match.
3. Check off items; state persists.
4. If no ingredient data: explain that ingredients are optional and show what would be needed.

---

## 3. Wireframes

### W1 - Onboarding / first profile

```
┌────────────────────────────────────┐
│ Diet Mixer                         │
│                                    │
│ Plan meals for the people you      │
│ cook for.                          │
│                                    │
│  ● Shared food library             │
│  ● Personal portions              │
│  ● Honest nutrition               │
│                                    │
│ ┌────────────────────────────────┐ │
│ │ Create account                 │ │
│ └────────────────────────────────┘ │
│   Sign in                          │
└────────────────────────────────────┘
        ↓ after auth
┌────────────────────────────────────┐
│ Who are we planning for?   1 of 2   │
│                                    │
│ Name  [ Meera              ]        │
│ Age   [ 52 ]   Sex [ Female ▾ ]     │
│ Height[ 160 cm ] Weight [ 68 kg ]   │
│ Activity [ Moderate ▾ ]            │
│ Goal  [ Fat loss ▾ ]               │
│                                    │
│ Dietary pref. [ Vegetarian ▾ ]      │
│ Allergies     [ + Add ]            │
│                                    │
│ [ Continue ]      Skip for now      │
└────────────────────────────────────┘
```

Notes: sex is optional and explains why it is used (energy equation). No onboarding question without a planning purpose.

### W2 - Target preview / edit

```
┌────────────────────────────────────┐
│ Meera's daily targets      2 of 2   │
│                                    │
│ Energy   1660 kcal    [edit]       │
│ Protein  109 g        [edit]       │
│ Fat       55 g        [edit]       │
│ Carbs    182 g        [edit]       │
│ Fibre     25 g        [edit]       │
│                                    │
│ Estimated from age, size, activity │
│ and goal. Not medical advice.      │
│ [ Use these ]   [ Enter my own ]    │
└────────────────────────────────────┘
```

### W3 - Food library

```
┌────────────────────────────────────┐
│ Foods                     [+ Add]  │
│ [ Search food............ ]        │
│ (All)(Breakfast)(Lunch)(Dinner)(Snacks)
│ [Filters: Veg ▾] [Favourites]       │
├────────────────────────────────────┤
│ Vegetable poha             ★        │
│ Breakfast · Veg · ~160 kcal/100g    │
│ ● Estimated · 2 servings           │
├────────────────────────────────────┤
│ Paneer bhurji                      │
│ Lunch/Dinner · Veg · ~210 kcal/100g │
│ ● Estimated                       │
├────────────────────────────────────┤
│ Chicken tikka                      │
│ Lunch/Dinner · Non-veg             │
│ ● Calculated                      │
└────────────────────────────────────┘
Empty: "Your library is empty. Add the foods you actually eat."
```

### W4 - Add food flow

```
┌────────────────────────────────────┐
│ Add food                    [voice]│
│ ┌────────────────────────────────┐ │
│ │ vegetable poha, paneer bhurji  │ │
│ │ and masala dosa                │ │
│ └────────────────────────────────┘ │
│ Examples: "2 eggs and 1 roti"       │
│ [ Find foods ]                     │
├────────────────────────────────────┤
│ We found 3 foods      1 of 3       │
│ ┌────────────────────────────────┐ │
│ │ Vegetable poha                 │ │
│ │ Breakfast · Veg                │ │
│ │ Match: Poha, cooked     [change]│ │
│ │ Source: USDA · ● Estimated     │ │
│ │ [ Review nutrition ]  [ Skip ] │ │
│ └────────────────────────────────┘ │
│ ○ Paneer bhurji   ○ Masala dosa     │
└────────────────────────────────────┘
Voice unsupported: mic hidden, text hint shown.
```

### W5 - Nutrition approval and editing

```
┌────────────────────────────────────┐
│ Review: Vegetable poha     1 of 3   │
│                                    │
│ Match  [ Poha, cooked        ▾ ]    │
│ Source USDA FDC · link · 07 Dec 26  │
│ Basis  100 g edible · cooked       │
│ Confidence  ( ) Verified           │
│             (•) Estimated          │
│                                    │
│ Per 100 g                          │
│ Calories [ 160 ] kcal              │
│ Protein  [ 4.2 ] g                 │
│ Carbs    [ 24  ] g                 │
│ Fat      [ 5.8 ] g                 │
│ Fibre    [ 2.5 ] g                 │
│ Other nutrients           [ + ]    │
│                                    │
│ ⚠ Blank = unknown, not zero.       │
│ Serving presets: 1 bowl = [180] g   │
│                                    │
│ [ Approve & save ] [ Search again ]│
│ [ Enter manually ]                 │
└────────────────────────────────────┘
```

### W6 - Meal plan overview

```
┌────────────────────────────────────┐
│ ‹ Back   Week plan        [Meera ▾] │
│ 8-14 Dec · 7 days     [Regenerate]  │
│ Day  (Mon)(Tue)(Wed)(Thu)(Fri)...   │
├────────────────────────────────────┤
│ Mon 8 Dec   ~1660 kcal · 109 P goal │
│ ● On target · fibre low            │
│                                    │
│ BREAKFAST                       ⋮  │
│ Veg poha 120 g · curd 150 g ·      │
│ egg 100 g                          │
│ ~437 kcal · 23 g protein           │
│ [ Alternatives ]  [ Replace ]      │
│                                    │
│ LUNCH                           ⋮  │
│ Dal tadka 200 g · rice 150 g ·     │
│ sabzi 150 g                        │
│ ~610 kcal · 21 g protein           │
│ [ Alternatives ]  [ Replace ]      │
│                                    │
│ DINNER ...                         │
│ SNACKS ...                         │
│                                    │
│ [ Grocery list ]     [ Accept plan] │
└────────────────────────────────────┘
```

### W7 - Meal detail

```
┌────────────────────────────────────┐
│ ‹ Mon 8 Dec   Lunch        [Meera]  │
│ ~610 kcal · 21 P · 90 C · 17 F     │
│ Day: 1047 / 1660 kcal · 44 / 109 P  │
│ ▲ protein gap 12 g · ■ fibre ok    │
│                                    │
│ Dal tadka              200 g       │
│  1 bowl (est.) · ~280 kcal · 13 P  │
│                         [Adjust]   │
│ Rice, cooked           150 g       │
│  ~195 kcal · 4 P          [Replace]│
│ Mixed veg sabzi        150 g       │
│  ~135 kcal · 4 P          [Replace]│
│                                    │
│ [+ Add food]   [Rebalance meal]     │
│                                    │
│ Why: this meal leans carb-heavy;    │
│ adding a protein side would close  │
│ most of the gap.                   │
└────────────────────────────────────┘
```

### W8 - Food replacement

```
┌────────────────────────────────────┐
│ ‹ Replace rice            [Meera]  │
│ Current: Rice, cooked 150 g        │
│ ~195 kcal · 4 P · 0.6 fibre        │
│                                    │
│ [ Search alternatives...... ]     │
│ Recommended for this meal          │
│ ┌────────────────────────────────┐ │
│ │ Roti · 100 g (2-3)             │ │
│ │ ~110 kcal · 3 P · 2 fibre      │ │
│ │ −85 kcal · +1.4 fibre          │ │
│ │ Similar protein               │ │
│ └────────────────────────────────┘ │
│ ┌────────────────────────────────┐ │
│ │ Brown rice · 140 g            │ │
│ │ ~150 kcal · 4 P · 2 fibre     │ │
│ │ −45 kcal · +1.4 fibre         │ │
│ └────────────────────────────────┘ │
│ [ Show more ]                      │
└────────────────────────────────────┘
```

### W9 - Portion adjustment

```
┌────────────────────────────────────┐
│ ‹ Dal tadka               [Meera]  │
│                                    │
│        [ − ]   200 g   [ + ]        │
│          or  1 bowl (est. 200 g) ▾ │
│                                    │
│ This portion                       │
│  280 kcal · 13 P · 36 C · 9 F      │
│  Fibre 8 g                        │
│                                    │
│ Meal after change                  │
│  610 kcal · 21 P   (was 610)        │
│ Day after change                   │
│  1047 / 1660 kcal   ● within range │
│  Protein 44 / 109 g  ▲ gap         │
│                                    │
│ [ Save portion ]     [ Cancel ]    │
└────────────────────────────────────┘
```

### W10 - People / multiple profiles

```
┌────────────────────────────────────┐
│ People in your household  [+ Add]  │
│                                    │
│ ┌────────────────────────────────┐ │
│ │ (M) Meera          Default     │ │
│ │ 52 · 160 cm · 68 kg            │ │
│ │ Fat loss · Vegetarian          │ │
│ │ 2 allergies · targets 1660 kcal│ │
│ │ [ Open ] [ Edit ]             │ │
│ └────────────────────────────────┘ │
│ ┌────────────────────────────────┐ │
│ │ (A) Arjun                     │ │
│ │ 24 · 178 cm · 76 kg           │ │
│ │ Muscle gain · Non-veg         │ │
│ │ targets 3270 kcal             │ │
│ │ [ Open ] [ Edit ]             │ │
│ └────────────────────────────────┘ │
│                                    │
│ Same food library. Different      │
│ targets and portions.             │
└────────────────────────────────────┘
```

---

## 4. Usability test plan (before visual polish)

5 participants from the target audience (mixed cooking/nutrition literacy), moderated, 30–40 min. Use a clickable prototype or the working MVP on a phone.

Tasks:

1. Add two foods you eat regularly.
2. Correct one nutrition value you disagree with.
3. Create a second person and generate a 3-day plan for them.
4. Replace one food in lunch and explain what changed.
5. Find out how much of a dish fits your day after eating a large breakfast.

Success criteria: task completion without help, time, errors, and one-sentence comprehension checks ("what does the 20% buffer mean?", "whose plan is this?"). The last two questions are the real test of the product's honesty and personalisation.

---

## 5. Accessibility checklist

- Semantic headings and landmarks; one `h1` per page.
- Full keyboard operation; visible focus; no focus traps.
- Labels for every input; errors linked to fields.
- Contrast ≥ 4.5:1 for text; do not rely on colour alone for confidence/status (use icon + text).
- Touch targets ≥ 44×44 px.
- `prefers-reduced-motion` respected.
- Grams and serving equivalents both readable by screen readers ("120 grams, about one bowl").
- Charts (if any later) with text alternatives.

## 6. Visual direction (brief)

Warm, food-forward, calm. Avoid clinical white/blue and avoid "fitness" guilt aesthetics (no red "bad food" scores). Suggested: warm off-white background, dark ink text, one appetising accent (e.g., tomato/saffron), muted green only for "on target" status. Rounded cards, generous spacing, food names in a sturdy sans-serif. Nutrition numbers use tabular figures. No illustrative calorie rings in the MVP.
