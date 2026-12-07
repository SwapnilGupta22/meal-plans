"""Person profile services: CRUD, allergens, targets, planning settings."""

from __future__ import annotations

import datetime as _dt
import json
import sqlite3

from . import db, targets

PROFILE_FIELDS = (
    "display_name", "date_of_birth", "dob_is_approximate", "sex", "height_cm",
    "weight_kg", "goal_weight_kg", "activity_level", "exercise_days_per_week",
    "goal", "dietary_preference", "health_notes",
)

ALLERGENS = ("milk", "egg", "peanut", "tree_nut", "wheat_gluten", "soy", "fish",
             "shellfish", "sesame", "mustard", "sulphite", "other")

AVATAR_COLORS = ("#c94f2d", "#3d6b4f", "#8a5a2b", "#4b5d8a", "#7a4b6d", "#2f6f6f")


def _float(value):
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value):
    if value in (None, ""):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def dob_from_form(form: dict) -> tuple[str | None, bool]:
    """Prefer an explicit date of birth; accept age as an approximate fallback."""
    dob = (form.get("date_of_birth") or "").strip()
    if dob:
        try:
            _dt.date.fromisoformat(dob)
            return dob, False
        except ValueError:
            pass
    age = _int(form.get("age"))
    if age is not None and 0 <= age <= 120:
        approx = _dt.date(_dt.date.today().year - age, 1, 1)
        return approx.isoformat(), True
    return None, False


def _base_profile_dict(form: dict) -> dict:
    dob, _ = dob_from_form(form)
    age = targets.age_from_dob(dob)
    return {
        "age": age,
        "sex": form.get("sex") or None,
        "height_cm": _float(form.get("height_cm")),
        "weight_kg": _float(form.get("weight_kg")),
        "activity_level": form.get("activity_level") or "moderate",
        "goal": form.get("goal") or "general_health",
        "health_notes": (form.get("health_notes") or "").strip() or None,
    }


OVERRIDE_FIELDS = {
    "energy_target_kcal": "target_energy",
    "protein_target_g": "target_protein",
    "fat_target_g": "target_fat",
    "carbs_target_g": "target_carbs",
    "fibre_target_g": "target_fibre",
}


def compute_targets(form: dict) -> dict:
    """Estimate targets and apply any manual overrides from the form."""
    base = _base_profile_dict(form)
    estimate = targets.estimate_targets(base)
    overrides = {}
    for field, form_name in OVERRIDE_FIELDS.items():
        value = _float(form.get(form_name))
        if value is not None:
            overrides[field] = value
    # Any explicitly entered target wins, even if the mode select still says
    # "auto": silently ignoring numbers the user typed would be a trap.
    if overrides:
        merged = targets.apply_manual_targets(estimate, overrides)
    else:
        merged = dict(estimate)
    merged["overrides"] = overrides
    merged["effective_mode"] = "manual" if overrides else (form.get("target_mode") or "auto")
    return merged


def _target_columns(computed: dict) -> dict:
    return {
        "bmr_kcal": computed.get("bmr_kcal"),
        "tdee_kcal": computed.get("tdee_kcal"),
        "energy_target_kcal": computed.get("energy_target_kcal"),
        "protein_target_g": computed.get("protein_target_g"),
        "fat_target_g": computed.get("fat_target_g"),
        "carbs_target_g": computed.get("carbs_target_g"),
        "fibre_target_g": computed.get("fibre_target_g"),
        "target_overrides": json.dumps(computed.get("overrides") or {}),
    }


def _target_explanation(computed: dict) -> str:
    parts = []
    if computed.get("ok"):
        parts.append(computed.get("explanation") or "")
    elif computed.get("reason"):
        parts.append(computed["reason"])
    parts.extend(computed.get("warnings") or [])
    if computed.get("manual"):
        parts.append("You overrode: " + ", ".join(computed["manual"]).replace("_", " ") + ".")
    return " ".join(p for p in parts if p).strip()


def create_profile(con, user_id, form: dict) -> str:
    name = (form.get("display_name") or "").strip()
    if not name:
        raise ValueError("A name is required.")
    computed = compute_targets(form)
    cols = _target_columns(computed)
    now = db.now_iso()
    profile_id = db.new_id()
    existing = con.execute("SELECT COUNT(*) AS n FROM person_profiles WHERE user_id = ?",
                           (user_id,)).fetchone()["n"]
    dob, approx = dob_from_form(form)
    index = existing % len(AVATAR_COLORS)
    con.execute(
        """INSERT INTO person_profiles
           (id, user_id, display_name, date_of_birth, dob_is_approximate, sex, height_cm,
            weight_kg, goal_weight_kg, activity_level, exercise_days_per_week, goal,
            dietary_preference, health_notes, needs_clinical_guidance, target_mode,
            bmr_kcal, tdee_kcal, energy_target_kcal, protein_target_g, fat_target_g,
            carbs_target_g, fibre_target_g, target_overrides, target_explanation,
            avatar_color, is_default, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (profile_id, user_id, name, dob, 1 if approx else 0, form.get("sex") or None,
         _float(form.get("height_cm")), _float(form.get("weight_kg")),
         _float(form.get("goal_weight_kg")), form.get("activity_level") or "moderate",
         _int(form.get("exercise_days_per_week")), form.get("goal") or "general_health",
         form.get("dietary_preference") or "non_vegetarian",
         (form.get("health_notes") or "").strip() or None,
         1 if (form.get("health_notes") or "").strip() else 0,
         computed.get("effective_mode") or "auto",
         cols["bmr_kcal"], cols["tdee_kcal"], cols["energy_target_kcal"],
         cols["protein_target_g"], cols["fat_target_g"], cols["carbs_target_g"],
         cols["fibre_target_g"], cols["target_overrides"], _target_explanation(computed),
         AVATAR_COLORS[index], 1 if existing == 0 else 0, now, now),
    )
    _replace_allergens(con, profile_id, form.get("allergens") or [])
    con.execute(
        """INSERT INTO planning_settings
           (id, user_id, person_profile_id, created_at, updated_at)
           VALUES (?,?,?,?,?)""",
        (db.new_id(), user_id, profile_id, now, now),
    )
    return profile_id


def update_profile(con, user_id, profile_id, form: dict) -> bool:
    row = con.execute("SELECT * FROM person_profiles WHERE id = ? AND user_id = ?",
                      (profile_id, user_id)).fetchone()
    if not row:
        return False
    name = (form.get("display_name") or "").strip()
    if not name:
        raise ValueError("A name is required.")
    computed = compute_targets(form)
    cols = _target_columns(computed)
    dob, approx = dob_from_form(form)
    con.execute(
        """UPDATE person_profiles SET display_name = ?, date_of_birth = ?, dob_is_approximate = ?,
           sex = ?, height_cm = ?, weight_kg = ?, goal_weight_kg = ?, activity_level = ?,
           exercise_days_per_week = ?, goal = ?, dietary_preference = ?, health_notes = ?,
           needs_clinical_guidance = ?, target_mode = ?, bmr_kcal = ?, tdee_kcal = ?,
           energy_target_kcal = ?, protein_target_g = ?, fat_target_g = ?, carbs_target_g = ?,
           fibre_target_g = ?, target_overrides = ?, target_explanation = ?, updated_at = ?
           WHERE id = ? AND user_id = ?""",
        (name, dob, 1 if approx else 0, form.get("sex") or None,
         _float(form.get("height_cm")), _float(form.get("weight_kg")),
         _float(form.get("goal_weight_kg")), form.get("activity_level") or "moderate",
         _int(form.get("exercise_days_per_week")), form.get("goal") or "general_health",
         form.get("dietary_preference") or "non_vegetarian",
         (form.get("health_notes") or "").strip() or None,
         1 if (form.get("health_notes") or "").strip() else 0,
         computed.get("effective_mode") or "auto",
         cols["bmr_kcal"], cols["tdee_kcal"], cols["energy_target_kcal"],
         cols["protein_target_g"], cols["fat_target_g"], cols["carbs_target_g"],
         cols["fibre_target_g"], cols["target_overrides"], _target_explanation(computed),
         db.now_iso(), profile_id, user_id),
    )
    _replace_allergens(con, profile_id, form.get("allergens") or [])
    return True


def _replace_allergens(con, profile_id, allergens) -> None:
    if isinstance(allergens, str):
        allergens = [allergens]
    con.execute("DELETE FROM profile_allergens WHERE person_profile_id = ?", (profile_id,))
    for allergen in allergens or []:
        if allergen in ALLERGENS:
            con.execute("INSERT OR IGNORE INTO profile_allergens (person_profile_id, allergen) VALUES (?,?)",
                        (profile_id, allergen))


def set_default_profile(con, user_id, profile_id) -> None:
    con.execute("UPDATE person_profiles SET is_default = 0 WHERE user_id = ?", (user_id,))
    con.execute("UPDATE person_profiles SET is_default = 1 WHERE id = ? AND user_id = ?",
                (profile_id, user_id))


def get_profile(con, user_id, profile_id) -> dict | None:
    row = con.execute("SELECT * FROM person_profiles WHERE id = ? AND user_id = ?",
                      (profile_id, user_id)).fetchone()
    if not row:
        return None
    profile = dict(row)
    profile["age"] = targets.age_from_dob(profile.get("date_of_birth"))
    profile["allergens"] = [r["allergen"] for r in con.execute(
        "SELECT allergen FROM profile_allergens WHERE person_profile_id = ? ORDER BY allergen",
        (profile_id,))]
    profile["disliked_food_ids"] = [r["food_item_id"] for r in con.execute(
        "SELECT food_item_id FROM profile_disliked_foods WHERE person_profile_id = ?",
        (profile_id,))]
    settings = con.execute("SELECT * FROM planning_settings WHERE person_profile_id = ?",
                           (profile_id,)).fetchone()
    profile["settings"] = dict(settings) if settings else None
    if profile["settings"]:
        profile["settings"]["meal_structure"] = db.json_load(
            profile["settings"]["meal_structure"], default_meal_structure())
        profile["settings"]["uncertainty_applies_to"] = db.json_load(
            profile["settings"]["uncertainty_applies_to"], ["estimated"])
    profile["targets"] = {
        "energy": profile.get("energy_target_kcal"),
        "protein": profile.get("protein_target_g"),
        "fat": profile.get("fat_target_g"),
        "carbs": profile.get("carbs_target_g"),
        "fibre": profile.get("fibre_target_g"),
    }
    return profile


def list_profiles(con, user_id) -> list[dict]:
    rows = con.execute(
        "SELECT * FROM person_profiles WHERE user_id = ? ORDER BY is_default DESC, created_at",
        (user_id,),
    )
    result = []
    for row in rows:
        profile = dict(row)
        profile["age"] = targets.age_from_dob(profile.get("date_of_birth"))
        profile["allergens"] = [r["allergen"] for r in con.execute(
            "SELECT allergen FROM profile_allergens WHERE person_profile_id = ?", (row["id"],))]
        result.append(profile)
    return result


def delete_profile(con, user_id, profile_id) -> bool:
    cursor = con.execute("DELETE FROM person_profiles WHERE id = ? AND user_id = ?",
                         (profile_id, user_id))
    return cursor.rowcount > 0


def engine_profile(con, user_id, profile_id) -> dict | None:
    profile = get_profile(con, user_id, profile_id)
    if not profile:
        return None
    return {
        "id": profile["id"],
        "display_name": profile["display_name"],
        "dietary_preference": profile["dietary_preference"],
        "allergies": profile["allergens"],
        "disliked_food_ids": profile["disliked_food_ids"],
        "targets": profile["targets"],
    }


def default_meal_structure() -> list[dict]:
    return [
        {"category": "breakfast", "share": 0.25},
        {"category": "lunch", "share": 0.35},
        {"category": "dinner", "share": 0.30},
        {"category": "snacks", "share": 0.10},
    ]


def update_planning_settings(con, user_id, profile_id, form: dict) -> bool:
    row = con.execute("SELECT id FROM planning_settings WHERE person_profile_id = ? AND user_id = ?",
                      (profile_id, user_id)).fetchone()
    if not row:
        return False
    shares = {
        "breakfast": _float(form.get("share_breakfast")) or 0,
        "lunch": _float(form.get("share_lunch")) or 0,
        "dinner": _float(form.get("share_dinner")) or 0,
        "snacks": _float(form.get("share_snacks")) or 0,
    }
    total = sum(shares.values())
    if total <= 0:
        shares = {k: v["share"] for k, v in zip(shares, default_meal_structure())}
        total = 1.0
    structure = [{"category": category, "share": round(value / total, 4)}
                 for category, value in shares.items() if value > 0]
    allowance = _float(form.get("calorie_uncertainty_allowance"))
    allowance = 0.20 if allowance is None else min(1.0, max(0.0, allowance / 100 if allowance > 1 else allowance))
    applies = form.get("uncertainty_applies_to") or ["estimated"]
    if isinstance(applies, str):
        applies = [applies]
    variety = form.get("variety_preference") or "balanced"
    if variety not in ("low", "balanced", "high"):
        variety = "balanced"
    con.execute(
        """UPDATE planning_settings SET calorie_uncertainty_allowance = ?,
           uncertainty_applies_to = ?, meal_structure = ?, variety_preference = ?,
           avoid_repeats_days = ?, updated_at = ? WHERE id = ? AND user_id = ?""",
        (allowance, json.dumps(applies), json.dumps(structure), variety,
         _int(form.get("avoid_repeats_days")) or 2, db.now_iso(), row["id"], user_id),
    )
    return True


def toggle_disliked(con, user_id, profile_id, food_id) -> bool:
    if not con.execute("SELECT 1 FROM person_profiles WHERE id = ? AND user_id = ?",
                       (profile_id, user_id)).fetchone():
        return False
    if not con.execute("SELECT 1 FROM food_items WHERE id = ? AND user_id = ?",
                       (food_id, user_id)).fetchone():
        return False
    existing = con.execute(
        "SELECT 1 FROM profile_disliked_foods WHERE person_profile_id = ? AND food_item_id = ?",
        (profile_id, food_id)).fetchone()
    if existing:
        con.execute("DELETE FROM profile_disliked_foods WHERE person_profile_id = ? AND food_item_id = ?",
                    (profile_id, food_id))
        return False
    con.execute("INSERT INTO profile_disliked_foods (person_profile_id, food_item_id) VALUES (?,?)",
                (profile_id, food_id))
    return True
