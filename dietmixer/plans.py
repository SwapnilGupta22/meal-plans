"""Meal plan persistence and editing.

Plans are snapshots: editing a food's nutrition later never silently rewrites an
existing plan. Every mutation is owner-scoped through meal_plans.user_id and
increments the plan revision. Replacing one food never touches other meals.
"""

from __future__ import annotations

import json
import random
import sqlite3
from datetime import date, timedelta

from . import db, engine, foods as food_service, profiles as profile_service


class PlanError(Exception):
    pass


def _plan_row(con, user_id, plan_id):
    return con.execute(
        """SELECT p.*, pp.display_name AS profile_name
           FROM meal_plans p JOIN person_profiles pp ON pp.id = p.person_profile_id
           WHERE p.id = ? AND p.user_id = ?""",
        (plan_id, user_id),
    ).fetchone()


def _plan_settings(plan_row) -> dict:
    settings = db.json_load(plan_row["settings_snapshot"], {})
    settings.setdefault("calorie_uncertainty_allowance", 0.20)
    settings.setdefault("uncertainty_applies_to", ["estimated"])
    settings.setdefault("meal_structure", profile_service.default_meal_structure())
    settings.setdefault("variety_preference", "balanced")
    settings.setdefault("avoid_repeats_days", 2)
    return settings


def _plan_targets(plan_row) -> dict:
    return db.json_load(plan_row["target_snapshot"], {})


def _nutrition_snapshot(full_food: dict) -> dict:
    n = full_food.get("nutrition") or {}
    return {
        "calories": n.get("calories_per_100g"),
        "protein": n.get("protein_g_per_100g"),
        "carbs": n.get("carbs_g_per_100g"),
        "fat": n.get("fat_g_per_100g"),
        "fibre": n.get("fibre_g_per_100g"),
        "confidence": n.get("confidence"),
        "source_name": n.get("source_name"),
        "source_url": n.get("source_url"),
        "preparation_state": full_food.get("preparation_state"),
        "servings": [{"name": s["serving_name"], "grams": s["estimated_weight_grams"]}
                     for s in full_food.get("servings") or []],
        "default_serving_grams": full_food.get("default_serving_grams"),
        "approved": n.get("data_status") == "approved",
    }


def create_plan(con, user_id, profile_id, days, start_date=None, name=None, seed=None) -> str:
    profile = profile_service.get_profile(con, user_id, profile_id)
    if not profile:
        raise PlanError("That profile was not found.")
    target_values = profile["targets"]
    if not target_values.get("energy") or not target_values.get("protein"):
        raise PlanError("This profile needs an energy and protein target first. "
                        "Add body details or enter targets manually.")
    if days not in (3, 5, 7):
        raise PlanError("Choose a 3, 5 or 7 day plan.")
    start = date.fromisoformat(start_date) if start_date else date.today()
    settings_row = profile.get("settings") or {}
    settings = {
        "calorie_uncertainty_allowance": settings_row.get("calorie_uncertainty_allowance", 0.20),
        "uncertainty_applies_to": settings_row.get("uncertainty_applies_to", ["estimated"]),
        "meal_structure": settings_row.get("meal_structure") or profile_service.default_meal_structure(),
        "variety_preference": settings_row.get("variety_preference", "balanced"),
        "avoid_repeats_days": settings_row.get("avoid_repeats_days", 2),
    }
    available = food_service.plannable_foods(con, user_id)
    if not available:
        raise PlanError("Your food library has no foods with approved nutrition yet.")
    eng_profile = profile_service.engine_profile(con, user_id, profile_id)
    seed = seed if seed is not None else random.SystemRandom().randrange(1, 2 ** 31)
    settings["seed"] = seed
    meals = engine.generate_plan(available, eng_profile, settings, start, days, seed)
    plan_id = db.new_id()
    now = db.now_iso()
    plan_name = (name or "").strip() or f"{profile['display_name']} · {days}-day plan"
    try:
        con.execute(
            """INSERT INTO meal_plans
               (id, user_id, person_profile_id, name, start_date, duration_days, status,
                settings_snapshot, target_snapshot, current_plan_revision, created_at, updated_at)
               VALUES (?,?,?,?,?,?,'draft',?,?,1,?,?)""",
            (plan_id, user_id, profile_id, plan_name, start.isoformat(), days,
             json.dumps(settings), json.dumps(target_values), now, now),
        )
        for meal in meals:
            meal_id = db.new_id()
            con.execute(
                """INSERT INTO planned_meals
                   (id, meal_plan_id, meal_date, meal_category, order_index, share)
                   VALUES (?,?,?,?,?,?)""",
                (meal_id, plan_id, meal["date"], meal["category"], meal["order_index"],
                 meal["share"]),
            )
            for order, pair in enumerate(meal["foods"]):
                full = food_service.get_food(con, user_id, pair["food"]["id"])
                snapshot = _nutrition_snapshot(full)
                serving = _serving_for(pair["grams"], snapshot.get("servings"))
                con.execute(
                    """INSERT INTO planned_foods
                       (id, planned_meal_id, food_item_id, food_name_snapshot, quantity_grams,
                        serving_name, serving_quantity, portion_status, nutrition_snapshot,
                        snapshot_at, sort_order)
                       VALUES (?,?,?,?,?,?,?,'calculated',?,?,?)""",
                    (db.new_id(), meal_id, pair["food"]["id"], pair["food"]["name"],
                     pair["grams"], serving[0], serving[1], json.dumps(snapshot), now, order),
                )
        con.commit()
    except Exception:
        con.rollback()
        raise
    return plan_id


def _serving_for(grams, servings):
    if not servings:
        return None, None
    options = [(float(s["grams"]), s["name"]) for s in servings if s.get("grams")]
    if not options:
        return None, None
    under = [o for o in options if o[0] <= grams]
    weight, name = max(under) if under else min(options)
    return name, round(grams / weight, 2)


def list_plans(con, user_id) -> list[dict]:
    rows = con.execute(
        """SELECT p.*, pp.display_name AS profile_name,
                  (SELECT COUNT(*) FROM planned_meals m WHERE m.meal_plan_id = p.id) AS meal_count
           FROM meal_plans p JOIN person_profiles pp ON pp.id = p.person_profile_id
           WHERE p.user_id = ? AND p.status != 'archived'
           ORDER BY p.created_at DESC""",
        (user_id,),
    )
    return [dict(r) for r in rows]


def get_plan(con, user_id, plan_id) -> dict | None:
    row = _plan_row(con, user_id, plan_id)
    if not row:
        return None
    plan = dict(row)
    settings = _plan_settings(row)
    target_values = _plan_targets(row)
    plan["settings"] = settings
    plan["targets"] = target_values
    meal_rows = con.execute(
        "SELECT * FROM planned_meals WHERE meal_plan_id = ? ORDER BY meal_date, order_index",
        (plan_id,),
    )
    meals = []
    for meal in meal_rows:
        foods = _planned_foods(con, meal["id"])
        items = [{"nutrition": f["nutrition"], "grams": f["quantity_grams"]} for f in foods]
        totals = engine.item_totals(items, settings["calorie_uncertainty_allowance"],
                                    settings["uncertainty_applies_to"])
        meals.append({**dict(meal), "foods": foods, "totals": totals})
    days: dict[str, list] = {}
    for meal in meals:
        days.setdefault(meal["meal_date"], []).append(meal)
    plan["days"] = []
    for day_date, day_meals in days.items():
        engine_meals = [{
            "foods": [{"food": {"nutrition": f["nutrition"]}, "grams": f["quantity_grams"]}
                      for f in meal["foods"]],
        } for meal in day_meals]
        summary = engine.day_summary(engine_meals, target_values,
                                     settings["calorie_uncertainty_allowance"],
                                     settings["uncertainty_applies_to"])
        plan["days"].append({"date": day_date, "meals": day_meals,
                             "totals": summary["totals"], "notes": summary["notes"]})
    plan["meal_count"] = len(meals)
    return plan


def _planned_foods(con, meal_id) -> list[dict]:
    result = []
    for row in con.execute("SELECT * FROM planned_foods WHERE planned_meal_id = ? ORDER BY sort_order, id",
                           (meal_id,)):
        data = dict(row)
        data["nutrition"] = db.json_load(data["nutrition_snapshot"], {})
        data["serving_equivalent"] = engine.serving_equivalent(
            data["quantity_grams"], data["nutrition"].get("servings")
        )
        result.append(data)
    return result


def get_meal(con, user_id, meal_id) -> dict | None:
    row = con.execute(
        """SELECT m.*, p.id AS plan_id, p.name AS plan_name, p.user_id,
                  p.settings_snapshot, p.target_snapshot, p.person_profile_id,
                  pp.display_name AS profile_name
           FROM planned_meals m
           JOIN meal_plans p ON p.id = m.meal_plan_id
           JOIN person_profiles pp ON pp.id = p.person_profile_id
           WHERE m.id = ? AND p.user_id = ?""",
        (meal_id, user_id),
    ).fetchone()
    if not row:
        return None
    meal = dict(row)
    settings = _plan_settings(row)
    meal["settings"] = settings
    meal["targets"] = _plan_targets(row)
    meal["foods"] = _planned_foods(con, meal_id)
    meal["totals"] = engine.item_totals(
        [{"nutrition": f["nutrition"], "grams": f["quantity_grams"]} for f in meal["foods"]],
        settings["calorie_uncertainty_allowance"], settings["uncertainty_applies_to"],
    )
    full_plan = get_plan(con, user_id, meal["plan_id"])
    day = next((d for d in full_plan["days"] if d["date"] == meal["meal_date"]), None)
    meal["day"] = day
    return meal


def _owned_food_meal(con, user_id, planned_food_id):
    return con.execute(
        """SELECT pf.*, m.id AS meal_id, m.meal_plan_id, m.meal_date, m.meal_category, m.share,
                  p.settings_snapshot, p.target_snapshot, p.person_profile_id,
                  p.current_plan_revision
           FROM planned_foods pf
           JOIN planned_meals m ON m.id = pf.planned_meal_id
           JOIN meal_plans p ON p.id = m.meal_plan_id
           WHERE pf.id = ? AND p.user_id = ?""",
        (planned_food_id, user_id),
    ).fetchone()


def _bump_revision(con, plan_id, current) -> None:
    con.execute("UPDATE meal_plans SET current_plan_revision = ?, updated_at = ? WHERE id = ?",
                (current + 1, db.now_iso(), plan_id))


def _invalidate_grocery(con, plan_id) -> None:
    con.execute("DELETE FROM grocery_items WHERE meal_plan_id = ?", (plan_id,))


def adjust_portion(con, user_id, planned_food_id, grams) -> float:
    try:
        grams = float(grams)
    except (TypeError, ValueError):
        raise PlanError("Enter a gram amount.")
    if grams <= 0 or grams > 3000:
        raise PlanError("Enter a portion between 1 and 3000 grams.")
    row = _owned_food_meal(con, user_id, planned_food_id)
    if not row:
        raise PlanError("That food was not found in your plan.")
    con.execute(
        "UPDATE planned_foods SET quantity_grams = ?, portion_status = 'user_adjusted' WHERE id = ?",
        (grams, planned_food_id),
    )
    _bump_revision(con, row["meal_plan_id"], row["current_plan_revision"])
    _invalidate_grocery(con, row["meal_plan_id"])
    con.commit()
    return grams


def meal_alternatives(con, user_id, planned_food_id) -> dict | None:
    row = _owned_food_meal(con, user_id, planned_food_id)
    if not row:
        return None
    settings = _plan_settings(row)
    meal_foods = _planned_foods(con, row["meal_id"])
    index = next((i for i, f in enumerate(meal_foods) if f["id"] == planned_food_id), None)
    if index is None:
        return None
    profile = profile_service.engine_profile(con, user_id, row["person_profile_id"])
    candidates = engine.eligible_foods(food_service.plannable_foods(con, user_id), profile)
    # Shape for the engine: only id/nutrition/grams relevant.
    shaped = [{"food": {"id": f["food_item_id"], "nutrition": f["nutrition"]}, "grams": f["quantity_grams"]}
              for f in meal_foods]
    ranked = engine.rank_food_alternatives(
        shaped, index, candidates,
        settings["calorie_uncertainty_allowance"], settings["uncertainty_applies_to"],
    )
    return {
        "current": meal_foods[index],
        "meal": row,
        "alternatives": ranked,
        "settings": settings,
        "targets": _plan_targets(row),
        "profile_name": con.execute("SELECT display_name FROM person_profiles WHERE id = ?",
                                    (row["person_profile_id"],)).fetchone()["display_name"],
    }


def replace_food(con, user_id, planned_food_id, new_food_item_id) -> float:
    row = _owned_food_meal(con, user_id, planned_food_id)
    if not row:
        raise PlanError("That food was not found in your plan.")
    settings = _plan_settings(row)
    profile = profile_service.engine_profile(con, user_id, row["person_profile_id"])
    new_full = food_service.get_food(con, user_id, new_food_item_id)
    if not new_full:
        raise PlanError("That replacement food was not found.")
    new_engine = food_service.engine_food(new_full)
    if engine.eligibility_reason(new_engine, profile):
        raise PlanError("That food does not suit this person's allergies, dietary preference or dislikes.")
    meal_foods = _planned_foods(con, row["meal_id"])
    index = next((i for i, f in enumerate(meal_foods) if f["id"] == planned_food_id), None)
    if index is None:
        raise PlanError("That food was not found in this meal.")
    shaped = [{"food": {"id": f["food_item_id"], "nutrition": f["nutrition"]}, "grams": f["quantity_grams"]}
              for f in meal_foods]
    new_items, grams = engine.replace_food(
        shaped, index, new_engine,
        settings["calorie_uncertainty_allowance"], settings["uncertainty_applies_to"],
    )
    snapshot = _nutrition_snapshot(new_full)
    serving = _serving_for(grams, snapshot.get("servings"))
    con.execute(
        """UPDATE planned_foods SET food_item_id = ?, food_name_snapshot = ?, quantity_grams = ?,
           serving_name = ?, serving_quantity = ?, portion_status = 'calculated',
           nutrition_snapshot = ?, snapshot_at = ? WHERE id = ?""",
        (new_full["id"], new_full["name"], grams, serving[0], serving[1],
         json.dumps(snapshot), db.now_iso(), planned_food_id),
    )
    _bump_revision(con, row["meal_plan_id"], row["current_plan_revision"])
    _invalidate_grocery(con, row["meal_plan_id"])
    con.commit()
    return grams


def rebalance_meal(con, user_id, meal_id) -> bool:
    meal = get_meal(con, user_id, meal_id)
    if not meal:
        return False
    settings = meal["settings"]
    share = meal["share"] or 0
    m_targets = engine.meal_targets(meal["targets"], share)
    shaped = [{"food": {"id": f["food_item_id"], "nutrition": f["nutrition"],
                        "default_serving_grams": f["nutrition"].get("default_serving_grams"),
                        "servings": f["nutrition"].get("servings") or []},
               "grams": f["quantity_grams"]} for f in meal["foods"]]
    rebalanced = engine.rebalance_meal(shaped, m_targets,
                                      settings["calorie_uncertainty_allowance"],
                                      settings["uncertainty_applies_to"])
    plan_row = _plan_row(con, user_id, meal["plan_id"])
    for original, updated in zip(meal["foods"], rebalanced):
        serving = _serving_for(updated["grams"], original["nutrition"].get("servings"))
        con.execute(
            """UPDATE planned_foods SET quantity_grams = ?, serving_name = ?, serving_quantity = ?,
               portion_status = 'calculated' WHERE id = ?""",
            (updated["grams"], serving[0], serving[1], original["id"]),
        )
    _bump_revision(con, meal["plan_id"], plan_row["current_plan_revision"])
    _invalidate_grocery(con, meal["plan_id"])
    con.commit()
    return True


def set_plan_status(con, user_id, plan_id, status) -> bool:
    if status not in ("draft", "active", "completed", "archived"):
        return False
    cursor = con.execute("UPDATE meal_plans SET status = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                         (status, db.now_iso(), plan_id, user_id))
    con.commit()
    return cursor.rowcount > 0


def delete_plan(con, user_id, plan_id) -> bool:
    cursor = con.execute("DELETE FROM meal_plans WHERE id = ? AND user_id = ?", (plan_id, user_id))
    con.commit()
    return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# Grocery
# ---------------------------------------------------------------------------

def generate_grocery(con, user_id, plan_id) -> int:
    if not _plan_row(con, user_id, plan_id):
        raise PlanError("Plan not found.")
    rows = con.execute(
        """SELECT pf.food_item_id, fi.ingredient_name, fi.quantity, fi.unit
           FROM planned_foods pf
           JOIN planned_meals m ON m.id = pf.planned_meal_id
           LEFT JOIN food_ingredients fi ON fi.food_item_id = pf.food_item_id
           WHERE m.meal_plan_id = ?""",
        (plan_id,),
    )
    aggregated: dict[tuple, dict] = {}
    for row in rows:
        if not row["ingredient_name"]:
            continue
        key = (row["ingredient_name"].strip().lower(), (row["unit"] or "").strip().lower())
        entry = aggregated.setdefault(key, {"name": row["ingredient_name"].strip(),
                                            "unit": row["unit"], "quantity": 0.0,
                                            "food_ids": set()})
        if row["quantity"] is not None:
            entry["quantity"] += float(row["quantity"])
        if row["food_item_id"]:
            entry["food_ids"].add(row["food_item_id"])
    con.execute("DELETE FROM grocery_items WHERE meal_plan_id = ?", (plan_id,))
    for entry in aggregated.values():
        con.execute(
            """INSERT INTO grocery_items
               (id, meal_plan_id, name, quantity, unit, checked, source_food_ids)
               VALUES (?,?,?,?,?,0,?)""",
            (db.new_id(), plan_id, entry["name"], entry["quantity"] or None,
             entry["unit"], json.dumps(sorted(entry["food_ids"]))),
        )
    con.commit()
    return len(aggregated)


def get_grocery(con, user_id, plan_id) -> list[dict]:
    if not _plan_row(con, user_id, plan_id):
        return []
    return [dict(r) for r in con.execute(
        "SELECT * FROM grocery_items WHERE meal_plan_id = ? ORDER BY checked, name", (plan_id,))]


def toggle_grocery(con, user_id, item_id) -> bool:
    row = con.execute(
        """SELECT g.id, g.checked FROM grocery_items g
           JOIN meal_plans p ON p.id = g.meal_plan_id
           WHERE g.id = ? AND p.user_id = ?""",
        (item_id, user_id),
    ).fetchone()
    if not row:
        return False
    con.execute("UPDATE grocery_items SET checked = ? WHERE id = ?",
                (0 if row["checked"] else 1, item_id))
    con.commit()
    return True
