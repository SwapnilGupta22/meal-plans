"""Deterministic meal-planning engine.

Pure functions only: no database, no network, no AI. All numbers come from
stored per-100 g nutrition profiles and the documented formulas in
docs/05-nutrition-and-planning-engine.md.

Key honesty rules encoded here:
- A missing nutrient stays ``None``; it is never treated as zero when displayed.
- The calorie uncertainty allowance is applied per food item, once, and only
  inside planning evaluation. Displayed estimates are never inflated.
"""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

NUTRIENTS = ("calories", "protein", "carbs", "fat", "fibre")

DIETARY_RANK = {
    "vegan": 0,
    "vegetarian": 1,
    "ovo_vegetarian": 2,
    "non_vegetarian": 3,
}

DEFAULT_WEIGHTS = {"energy": 2.0, "protein": 3.0, "fat": 1.0, "carbs": 0.5,
                   "fibre": 1.0, "serving": 0.5}


class PlanningError(Exception):
    """Raised when a plan cannot be generated for an explained reason."""


# ---------------------------------------------------------------------------
# Nutrition scaling and totals
# ---------------------------------------------------------------------------

def _value(mapping, key):
    if not mapping:
        return None
    value = mapping.get(key)
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def scale(per100: dict, grams: float) -> dict:
    """Scale a per-100 g nutrition mapping to a portion. None stays None."""
    factor = float(grams) / 100.0
    return {field: (_value(per100, field) * factor if _value(per100, field) is not None else None)
            for field in NUTRIENTS}


def conservative_kcal_item(kcal_per_100g, grams, confidence, allowance, applies_to):
    """Conservative planning kcal for one item. Uplift applied once, here."""
    if kcal_per_100g is None:
        return None
    kcal = kcal_per_100g * grams / 100.0
    if confidence in applies_to:
        return kcal * (1 + allowance)
    return kcal


def item_totals(items, allowance=0.20, applies_to=("estimated",)) -> dict:
    """Totals for a list of items: {nutrition: per100, grams: g}.

    Returns summed known values, a ``missing`` list for fields where at least
    one item has an unknown value, and conservative calorie figures. A field is
    None only when no item contributed a known value.
    """
    items = list(items)
    totals = {field: 0.0 for field in NUTRIENTS}
    seen = {field: False for field in NUTRIENTS}
    missing = set()
    conservative = 0.0
    displayed = 0.0
    for item in items:
        nutrition = item.get("nutrition") or {}
        grams = float(item.get("grams") or 0)
        scaled = scale(nutrition, grams)
        for field in NUTRIENTS:
            value = scaled[field]
            if value is None:
                missing.add(field)
            else:
                totals[field] += value
                seen[field] = True
        kcal = _value(nutrition, "calories")
        confidence = nutrition.get("confidence")
        cons = conservative_kcal_item(kcal, grams, confidence, allowance, applies_to)
        if cons is not None:
            conservative += cons
        if kcal is not None:
            displayed += kcal * grams / 100.0
    result = {field: (totals[field] if seen[field] else None) for field in NUTRIENTS}
    result["missing"] = sorted(missing)
    result["conservative_calories"] = conservative
    result["uplift_calories"] = conservative - displayed
    return result


def atwater_kcal(protein, carbs, fat):
    """Energy derived from macros, labelled separately - never overwrites source energy."""
    values = [v for v in (protein, carbs, fat)]
    if any(v is None for v in values):
        return None
    return protein * 4 + carbs * 4 + fat * 9


# ---------------------------------------------------------------------------
# Eligibility (hard filters)
# ---------------------------------------------------------------------------

def dietary_accepts(profile_preference: str, food_dietary_type: str) -> bool:
    profile_rank = DIETARY_RANK.get(profile_preference or "non_vegetarian", 3)
    food_rank = DIETARY_RANK.get(food_dietary_type or "non_vegetarian", 3)
    return food_rank <= profile_rank


def eligibility_reason(food: dict, profile: dict) -> str | None:
    """Return why a food is excluded, or None if it is eligible."""
    if food.get("is_archived"):
        return "archived"
    nutrition = food.get("nutrition") or {}
    if not nutrition or nutrition.get("approved") is False:
        return "no approved nutrition"
    allergies = set(profile.get("allergies") or [])
    if allergies:
        if not food.get("allergens_reviewed"):
            return "allergen content not reviewed"
        if allergies & set(food.get("allergens") or []):
            return "contains an allergen for this person"
    if not dietary_accepts(profile.get("dietary_preference"), food.get("dietary_type")):
        return "does not match dietary preference"
    if food.get("id") in set(profile.get("disliked_food_ids") or []):
        return "disliked by this person"
    return None


def eligible_foods(foods, profile) -> list[dict]:
    return [f for f in foods if eligibility_reason(f, profile) is None]


def excluded_summary(foods, profile) -> dict:
    counts: dict[str, int] = {}
    for food in foods:
        reason = eligibility_reason(food, profile)
        if reason:
            counts[reason] = counts.get(reason, 0) + 1
    return counts


# ---------------------------------------------------------------------------
# Portion bounds and solver
# ---------------------------------------------------------------------------

def default_serving(food: dict) -> float:
    value = food.get("default_serving_grams")
    if value:
        return float(value)
    servings = food.get("servings") or []
    if servings:
        return float(servings[0]["grams"])
    return 100.0


def portion_bounds(food: dict) -> tuple[float, float]:
    serving = default_serving(food)
    min_g = max(20.0, 0.5 * serving)
    max_g = min(600.0, 3.0 * serving)
    if max_g < min_g + 5:
        max_g = min_g + 5
    return min_g, max_g


def quantise(grams: float, step: float = 5.0) -> float:
    return max(step, round(float(grams) / step) * step)


def _objective(grams, foods, targets, allowance, applies_to, weights):
    items = [{"nutrition": f["nutrition"], "grams": g} for f, g in zip(foods, grams)]
    totals = item_totals(items, allowance, applies_to)
    energy = totals["conservative_calories"]
    protein = totals["protein"] or 0.0
    fat = totals["fat"] or 0.0
    carbs = totals["carbs"] or 0.0
    fibre = totals["fibre"] or 0.0
    e_m = targets.get("energy") or 0
    p_m = targets.get("protein") or 0
    f_m = targets.get("fat") or 0
    c_m = targets.get("carbs") or 0
    fib_m = targets.get("fibre") or 0
    j = 0.0
    if e_m > 0:
        j += weights["energy"] * ((energy - e_m) / e_m) ** 2
    if p_m > 0:
        j += weights["protein"] * (max(0.0, p_m - protein) / p_m) ** 2
    if f_m > 0:
        j += weights["fat"] * ((fat - f_m) / f_m) ** 2
    if c_m > 0:
        j += weights["carbs"] * ((carbs - c_m) / c_m) ** 2
    if fib_m > 0:
        j += weights["fibre"] * (max(0.0, fib_m - fibre) / fib_m) ** 2
    for food, g in zip(foods, grams):
        s = default_serving(food)
        j += weights["serving"] * ((g - s) / s) ** 2
    return j


def _golden_min(fn, lo, hi, iterations=24):
    phi = (math.sqrt(5) - 1) / 2
    a, b = lo, hi
    c = b - phi * (b - a)
    d = a + phi * (b - a)
    fc, fd = fn(c), fn(d)
    for _ in range(iterations):
        if fc < fd:
            b, d, fd = d, c, fc
            c = b - phi * (b - a)
            fc = fn(c)
        else:
            a, c, fc = c, d, fd
            d = a + phi * (b - a)
            fd = fn(d)
    return (a + b) / 2


def solve_portions(foods, meal_targets, allowance=0.20, applies_to=("estimated",),
                   passes=4, weights=None) -> list[float]:
    """Coordinate-descent portion solver. Deterministic, bounded, 5 g steps."""
    weights = weights or DEFAULT_WEIGHTS
    if not foods:
        return []
    grams = [quantise(default_serving(f)) for f in foods]
    bounds = [portion_bounds(f) for f in foods]
    # Scale initial portions so conservative energy is near the meal target.
    target_energy = meal_targets.get("energy") or 0
    initial = item_totals(
        [{"nutrition": f["nutrition"], "grams": g} for f, g in zip(foods, grams)],
        allowance, applies_to,
    )["conservative_calories"]
    if target_energy > 0 and initial > 0:
        factor = target_energy / initial
        grams = [quantise(min(bounds[i][1], max(bounds[i][0], grams[i] * factor)))
                 for i in range(len(foods))]
    for _ in range(passes):
        for i in range(len(foods)):
            lo, hi = bounds[i]

            def objective_one(g, i=i):
                trial = list(grams)
                trial[i] = g
                return _objective(trial, foods, meal_targets, allowance, applies_to, weights)

            best = _golden_min(objective_one, lo, hi)
            candidates = {quantise(best), quantise(best - 5), quantise(best + 5)}
            candidates = {min(hi, max(lo, c)) for c in candidates if c > 0}
            grams[i] = min(candidates, key=objective_one)
    return [round(g, 1) for g in grams]


# ---------------------------------------------------------------------------
# Meal composition
# ---------------------------------------------------------------------------

def food_roles(food: dict) -> set[str]:
    n = food.get("nutrition") or {}
    kcal = _value(n, "calories") or 0
    protein = _value(n, "protein") or 0
    carbs = _value(n, "carbs") or 0
    fibre = _value(n, "fibre") or 0
    tags = set(food.get("tags") or [])
    roles = set()
    if kcal > 0:
        if protein * 4 / kcal >= 0.30 or "high_protein" in tags:
            roles.add("protein_dense")
        if carbs * 4 / kcal >= 0.50:
            roles.add("carb_base")
        if fibre / (kcal / 100) >= 1.0 or "high_fibre" in tags:
            roles.add("fibre_rich")
    if not roles:
        roles.add("accompaniment")
    return roles


def _repeat_uses(food_id, usage, day_index, avoid_days) -> int:
    uses = usage.get(food_id) or []
    return sum(1 for d in uses if day_index - d <= avoid_days)


def _score_food(food, slot_category, targets, usage, day_index, avoid_days, rng, variety):
    n = food.get("nutrition") or {}
    kcal = _value(n, "calories") or 0
    protein = _value(n, "protein") or 0
    fibre = _value(n, "fibre") or 0
    p_m = targets.get("protein") or 0
    fib_m = targets.get("fibre") or 0
    protein_fit = min(1.0, protein / max(5.0, p_m / 2)) if p_m else 0
    fibre_fit = min(1.0, fibre / max(2.0, fib_m / 2)) if fib_m else 0
    gap_fit = 0.6 * protein_fit + 0.4 * fibre_fit
    category_fit = 1.0 if slot_category in (food.get("categories") or []) else 0.0
    preference = 1.0 if food.get("favourite") else 0.0
    protein_density = min(1.0, (protein * 4 / kcal) if kcal else 0)
    fibre_density = min(1.0, (fibre / (kcal / 100)) if kcal else 0)
    prep = 1.0 if "quick_prep" in (food.get("tags") or []) else 0.5
    recent = _repeat_uses(food["id"], usage, day_index, avoid_days)
    repeat_penalty = 0.15 * min(1.0, recent / 2) * {"low": 0.5, "balanced": 1.0, "high": 2.0}.get(variety, 1.0)
    return (0.30 * gap_fit + 0.20 * category_fit + 0.15 * preference
            + 0.10 * protein_density + 0.05 * fibre_density + 0.05 * prep
            + 0.05 * rng.random() - repeat_penalty)


def _weighted_pick(options, rng):
    weights = [max(0.05, o["score"]) for o in options]
    return rng.choices(options, weights=weights, k=1)[0]


def compose_meal(candidates, slot_category, targets, rng, usage, day_index,
                 avoid_days=2, variety="balanced") -> list[dict]:
    """Pick 2-4 foods for a meal, favouring role diversity and variety."""
    if not candidates:
        return []
    in_category = [f for f in candidates if slot_category in (f.get("categories") or [])]
    pool = in_category if len(in_category) >= 3 else list(candidates)
    scored = [{
        "food": f,
        "score": _score_food(f, slot_category, targets, usage, day_index, avoid_days, rng, variety),
        "roles": food_roles(f),
    } for f in pool]
    scored.sort(key=lambda o: o["score"], reverse=True)
    picks: list[dict] = []
    carb_bases = 0
    desired = min(3, len(pool)) if len(pool) >= 3 else len(pool)
    role_order = ["protein_dense", "fibre_rich", "carb_base"]
    for role in role_order:
        if len(picks) >= desired:
            break
        options = [o for o in scored[:8] if o["food"] not in picks and role in o["roles"]]
        if not options:
            continue
        choice = _weighted_pick(options[:5], rng)
        if "carb_base" in choice["roles"] and carb_bases >= 1 and len(pool) > 4:
            continue
        picks.append(choice["food"])
        if "carb_base" in choice["roles"]:
            carb_bases += 1
    while len(picks) < desired:
        remaining = [o for o in scored if o["food"] not in picks]
        if not remaining:
            break
        choice = _weighted_pick(remaining[:5], rng)
        if "carb_base" in choice["roles"] and carb_bases >= 1 and len(pool) > 4:
            remaining = [o for o in remaining if "carb_base" not in o["roles"]]
            if not remaining:
                break
            choice = _weighted_pick(remaining[:5], rng)
        picks.append(choice["food"])
        if "carb_base" in choice["roles"]:
            carb_bases += 1
    return picks


# ---------------------------------------------------------------------------
# Meal building and day balancing
# ---------------------------------------------------------------------------

def meal_targets(profile_targets: dict, share: float) -> dict:
    return {
        "energy": (profile_targets.get("energy") or 0) * share,
        "protein": (profile_targets.get("protein") or 0) * share,
        "fat": (profile_targets.get("fat") or 0) * share,
        "carbs": (profile_targets.get("carbs") or 0) * share,
        "fibre": (profile_targets.get("fibre") or 0) * share,
    }


def _meal_items(food_grams):
    return [{"nutrition": pair[0]["nutrition"], "grams": pair[1]} for pair in food_grams]


def build_meal(candidates, slot_category, targets, rng, usage, day_index,
               avoid_days, allowance, applies_to, variety, attempts=12):
    best = None
    for _ in range(attempts):
        picks = compose_meal(candidates, slot_category, targets, rng, usage,
                             day_index, avoid_days, variety)
        if not picks:
            continue
        grams = solve_portions(picks, targets, allowance, applies_to)
        pairs = list(zip(picks, grams))
        totals = item_totals(_meal_items(pairs), allowance, applies_to)
        energy = totals["conservative_calories"]
        protein = totals["protein"] or 0
        e_m = targets.get("energy") or 0
        p_m = targets.get("protein") or 0
        energy_err = abs(energy - e_m) / e_m if e_m else 0
        protein_gap = max(0.0, p_m - protein) / p_m if p_m else 0
        quality = energy_err + protein_gap
        if best is None or quality < best["quality"]:
            best = {"picks": picks, "grams": grams, "totals": totals, "quality": quality}
        if energy_err <= 0.10 and protein_gap <= 0.20:
            break
    if best is None:
        return None
    for food in best["picks"]:
        usage.setdefault(food["id"], []).append(day_index)
    return {
        "foods": [{"food": f, "grams": g} for f, g in zip(best["picks"], best["grams"])],
        "totals": best["totals"],
        "quality": best["quality"],
    }


def _recompute_meal(meal, allowance, applies_to):
    meal["totals"] = item_totals(_meal_items([(x["food"], x["grams"]) for x in meal["foods"]]),
                                 allowance, applies_to)


def rebalance_day(day_meals, profile_targets, allowance, applies_to, max_changes=2):
    """At most two bounded adjustments; never churns the whole day."""
    changes = 0
    all_foods = [(meal, item) for meal in day_meals for item in meal["foods"]]
    totals = day_totals(day_meals, allowance, applies_to)
    if not all_foods:
        return day_meals
    if (totals["protein"] or 0) < 0.9 * (profile_targets.get("protein") or 0) and changes < max_changes:
        meal, item = max(all_foods, key=lambda pair: (_value(pair[1]["food"].get("nutrition"), "protein") or 0)
                         * pair[1]["grams"] / 100)
        lo, hi = portion_bounds(item["food"])
        item["grams"] = quantise(min(hi, item["grams"] * 1.15))
        _recompute_meal(meal, allowance, applies_to)
        changes += 1
    totals = day_totals(day_meals, allowance, applies_to)
    if (totals["conservative_calories"] or 0) > 1.1 * (profile_targets.get("energy") or 0) and changes < max_changes:
        meal, item = max(all_foods, key=lambda pair: (_value(pair[1]["food"].get("nutrition"), "calories") or 0)
                         * pair[1]["grams"] / 100)
        lo, hi = portion_bounds(item["food"])
        item["grams"] = quantise(max(lo, item["grams"] * 0.85))
        _recompute_meal(meal, allowance, applies_to)
    return day_meals


def day_totals(day_meals, allowance=0.20, applies_to=("estimated",)) -> dict:
    items = []
    for meal in day_meals:
        for pair in meal["foods"]:
            items.append({"nutrition": pair["food"]["nutrition"], "grams": pair["grams"]})
    return item_totals(items, allowance, applies_to)


def day_summary(day_meals, profile_targets, allowance=0.20, applies_to=("estimated",)) -> dict:
    totals = day_totals(day_meals, allowance, applies_to)
    notes = []
    energy_target = profile_targets.get("energy") or 0
    protein_target = profile_targets.get("protein") or 0
    fibre_target = profile_targets.get("fibre") or 0
    conservative = totals["conservative_calories"]
    if energy_target:
        ratio = conservative / energy_target
        if ratio > 1.10:
            notes.append(f"Planning estimate is {round((ratio - 1) * 100)}% over your energy target.")
        elif ratio < 0.90:
            notes.append(f"Planning estimate is {round((1 - ratio) * 100)}% under your energy target.")
        else:
            notes.append("Planning estimate is within 10% of your energy target.")
    protein = totals["protein"] or 0
    if protein_target and protein < 0.9 * protein_target:
        notes.append(f"Protein is {round(protein_target - protein)} g below target.")
    fibre = totals["fibre"] or 0
    if fibre_target and fibre < 0.9 * fibre_target:
        notes.append(f"Fibre is {round(fibre_target - fibre)} g below target.")
    return {"totals": totals, "notes": notes}


# ---------------------------------------------------------------------------
# Plan generation
# ---------------------------------------------------------------------------

def generate_plan(foods, profile, settings, start_date, days, seed,
                  allowance=None, applies_to=None) -> list[dict]:
    """Generate a deterministic, personalised plan.

    ``foods`` are plannable foods with approved nutrition. ``profile`` needs
    ``targets`` plus restriction fields. Returns a flat list of meals, each:
    {date, category, share, order_index, foods:[{food, grams}], totals}.
    """
    if days not in (3, 5, 7):
        raise PlanningError("Plan duration must be 3, 5 or 7 days.")
    allowance = settings.get("calorie_uncertainty_allowance", 0.20) if allowance is None else allowance
    applies_to = tuple(settings.get("uncertainty_applies_to") or ["estimated"]) if applies_to is None else tuple(applies_to)
    eligible = eligible_foods(foods, profile)
    if not eligible:
        raise PlanningError(
            "No eligible foods. Add foods with approved nutrition, or review "
            "your allergies, dietary preference and dislikes."
        )
    structure = settings.get("meal_structure") or [
        {"category": "breakfast", "share": 0.25},
        {"category": "lunch", "share": 0.35},
        {"category": "dinner", "share": 0.30},
        {"category": "snacks", "share": 0.10},
    ]
    # Normalise shares defensively.
    total_share = sum(float(s.get("share") or 0) for s in structure) or 1.0
    structure = [{"category": s["category"], "share": float(s.get("share") or 0) / total_share}
                 for s in structure]
    targets = profile.get("targets") or {}
    rng = random.Random(seed)
    usage: dict[str, list[int]] = {}
    avoid_days = int(settings.get("avoid_repeats_days") or 2)
    variety = settings.get("variety_preference") or "balanced"
    if start_date is None:
        start_date = date.today()
    if isinstance(start_date, str):
        start_date = date.fromisoformat(start_date)
    plan_meals: list[dict] = []
    for day_index in range(days):
        current = start_date + timedelta(days=day_index)
        day_meals = []
        for slot_index, slot in enumerate(structure):
            targets_m = meal_targets(targets, slot["share"])
            meal = build_meal(
                eligible, slot["category"], targets_m, rng, usage, day_index,
                avoid_days, allowance, applies_to, variety,
            )
            if meal is None:
                continue
            meal.update({
                "date": current.isoformat(),
                "category": slot["category"],
                "share": slot["share"],
                "order_index": slot_index,
            })
            day_meals.append(meal)
        rebalance_day(day_meals, targets, allowance, applies_to)
        for meal in day_meals:
            _recompute_meal(meal, allowance, applies_to)
        plan_meals.extend(day_meals)
    if not plan_meals:
        raise PlanningError("Could not build any meals from the available foods.")
    return plan_meals


# ---------------------------------------------------------------------------
# Alternatives, replacement, portion edits
# ---------------------------------------------------------------------------

def grams_to_match(removed_nutrition, removed_grams, new_food) -> float:
    """Grams of the new food that best match the removed item's energy."""
    removed_kcal = _value(removed_nutrition, "calories")
    new_kcal = _value(new_food.get("nutrition"), "calories")
    lo, hi = portion_bounds(new_food)
    if removed_kcal and new_kcal:
        target = removed_kcal * removed_grams / 100.0
        grams = target / new_kcal * 100.0
        return quantise(min(hi, max(lo, grams)))
    return quantise(min(hi, max(lo, default_serving(new_food))))


def rank_food_alternatives(meal_foods, removed_index, candidates, allowance=0.20,
                           applies_to=("estimated",), limit=8) -> list[dict]:
    """Rank single-food replacements with honest deltas. No "interchangeable" claim."""
    removed = meal_foods[removed_index]
    removed_n = removed["food"]["nutrition"]
    removed_g = removed["grams"]
    removed_scaled = scale(removed_n, removed_g)
    existing_ids = {x["food"]["id"] for x in meal_foods}
    ranked = []
    for food in candidates:
        if food["id"] in existing_ids:
            continue
        grams = grams_to_match(removed_n, removed_g, food)
        scaled = scale(food.get("nutrition") or {}, grams)
        deltas = {}
        for field in ("calories", "protein", "fibre"):
            new, old = scaled.get(field), removed_scaled.get(field)
            deltas[field] = None if new is None or old is None else round(new - old, 1)
        distance = 0.0
        if deltas["protein"] is not None:
            distance += abs(deltas["protein"]) * 2
        if deltas["calories"] is not None:
            distance += abs(deltas["calories"]) / 100
        if deltas["fibre"] is not None:
            distance -= min(0.6, deltas["fibre"] * 0.2)
        if food.get("favourite"):
            distance -= 0.3
        ranked.append({"food": food, "grams": grams, "deltas": deltas, "score": distance})
    ranked.sort(key=lambda x: x["score"])
    return ranked[:limit]


def replace_food(meal_foods, index, new_food, allowance=0.20, applies_to=("estimated",)):
    """Replace one food, keeping every other food's grams byte-for-byte fixed."""
    removed = meal_foods[index]
    grams = grams_to_match(removed["food"]["nutrition"], removed["grams"], new_food)
    new_items = [dict(x) for x in meal_foods]
    new_items[index] = {"food": new_food, "grams": grams}
    return new_items, grams


def rebalance_meal(meal_foods, targets, allowance=0.20, applies_to=("estimated",)):
    foods = [x["food"] for x in meal_foods]
    grams = solve_portions(foods, targets, allowance, applies_to)
    return [{"food": f, "grams": g} for f, g in zip(foods, grams)]


def serving_equivalent(grams: float, servings) -> str | None:
    if not servings:
        return None
    options = []
    for serving in servings:
        weight = float(serving.get("grams") or 0)
        if weight > 0:
            options.append((weight, serving.get("name") or "serving"))
    if not options:
        return None
    under = [o for o in options if o[0] <= grams]
    weight, name = max(under) if under else min(options)
    count = grams / weight
    if count >= 1.5:
        return f"about {count:.0f} {name}s ({grams:.0f} g)"
    plural = "" if abs(count - 1) < 0.05 else "s"
    return f"about {count:.1f} {name}{plural} ({grams:.0f} g)"
