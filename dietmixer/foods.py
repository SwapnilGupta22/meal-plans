"""Food library and nutrition provenance services.

Every function takes the session ``user_id`` and scopes reads/writes through it.
Nutrition rules enforced here:
- per-100 g storage only; blank fields stay NULL
- source_values are immutable; user edits are recorded in field_overrides and
  append-only revisions
- a food is plannable only with an approved, current nutrition profile
"""

from __future__ import annotations

import difflib
import json
import re
import sqlite3

from . import db

NUTRIENT_COLUMNS = {
    "calories": "calories_per_100g",
    "protein": "protein_g_per_100g",
    "carbs": "carbs_g_per_100g",
    "fat": "fat_g_per_100g",
    "fibre": "fibre_g_per_100g",
    "saturated_fat": "saturated_fat_g_per_100g",
    "sugar": "sugar_g_per_100g",
    "sodium": "sodium_mg_per_100g",
}


def normalise_name(name: str) -> str:
    text = (name or "").lower().strip()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ratio = difflib.SequenceMatcher(None, a, b).ratio()
    if a in b or b in a:
        ratio = max(ratio, 0.85)
    ta, tb = set(a.split()), set(b.split())
    if ta and tb:
        ratio += 0.1 * len(ta & tb) / len(ta | tb)
    return min(1.0, ratio)


def match_reference(con: sqlite3.Connection, query: str, limit: int = 4,
                    min_score: float = 0.45) -> list[dict]:
    q = normalise_name(query)
    if not q:
        return []
    results = []
    for row in con.execute(
        """SELECT r.*, s.source_name, s.source_url
           FROM reference_foods r LEFT JOIN nutrition_sources s ON s.id = r.source_id"""
    ):
        names = [row["name"]] + db.json_load(row["aliases"], [])
        best = max(_similarity(q, normalise_name(n)) for n in names)
        if best >= min_score:
            results.append({
                "reference_id": row["id"],
                "name": row["name"],
                "match_score": round(best, 3),
                "cuisine": row["cuisine"],
                "categories": db.json_load(row["categories"], []),
                "dietary_type": row["dietary_type"],
                "preparation_type": row["preparation_type"],
                "preparation_state": row["preparation_state"],
                "calories_per_100g": row["calories_per_100g"],
                "protein_g_per_100g": row["protein_g_per_100g"],
                "carbs_g_per_100g": row["carbs_g_per_100g"],
                "fat_g_per_100g": row["fat_g_per_100g"],
                "fibre_g_per_100g": row["fibre_g_per_100g"],
                "source_id": row["source_id"],
                "source_name": row["source_name"],
                "source_url": row["source_url"],
                "confidence": row["confidence"],
                "default_serving_grams": row["default_serving_grams"],
                "servings": db.json_load(row["servings"], []),
                "note": row["note"],
            })
    results.sort(key=lambda r: r["match_score"], reverse=True)
    return results[:limit]


# ---------------------------------------------------------------------------
# Candidates
# ---------------------------------------------------------------------------

def create_candidates(con, user_id, raw_input, items, input_mode="text") -> list[str]:
    ids = []
    now = db.now_iso()
    for item in items:
        candidate_id = db.new_id()
        parsed = {"name": item["name"], "description": item.get("description") or "",
                  "note": item.get("note")}
        con.execute(
            """INSERT INTO food_candidates
               (id, user_id, raw_input, input_mode, parsed, parser, status, created_at, updated_at)
               VALUES (?,?,?,?,?,'rules','pending',?,?)""",
            (candidate_id, user_id, raw_input, input_mode, json.dumps(parsed), now, now),
        )
        ids.append(candidate_id)
    return ids


def get_candidate(con, user_id, candidate_id) -> dict | None:
    row = con.execute(
        "SELECT * FROM food_candidates WHERE id = ? AND user_id = ?", (candidate_id, user_id)
    ).fetchone()
    if not row:
        return None
    data = dict(row)
    data["parsed"] = db.json_load(data["parsed"], {})
    return data


def pending_candidates(con, user_id) -> list[dict]:
    rows = con.execute(
        "SELECT * FROM food_candidates WHERE user_id = ? AND status = 'pending' ORDER BY created_at",
        (user_id,),
    )
    result = []
    for row in rows:
        data = dict(row)
        data["parsed"] = db.json_load(data["parsed"], {})
        result.append(data)
    return result


def set_candidate_status(con, user_id, candidate_id, status, accepted_food_id=None) -> None:
    con.execute(
        """UPDATE food_candidates SET status = ?, accepted_food_id = ?, updated_at = ?
           WHERE id = ? AND user_id = ?""",
        (status, accepted_food_id, db.now_iso(), candidate_id, user_id),
    )


# ---------------------------------------------------------------------------
# Library reads
# ---------------------------------------------------------------------------

FOOD_SELECT = """
SELECT f.*,
       np.id AS nutrition_id, np.calories_per_100g, np.protein_g_per_100g,
       np.carbs_g_per_100g, np.fat_g_per_100g, np.fibre_g_per_100g,
       np.confidence, np.data_status, np.approved_by_user,
       ns.source_name, ns.source_url,
       (SELECT GROUP_CONCAT(category) FROM food_categories c WHERE c.food_item_id = f.id) AS category_list,
       (SELECT GROUP_CONCAT(tag) FROM food_tags t WHERE t.food_item_id = f.id) AS tag_list
FROM food_items f
LEFT JOIN nutrition_profiles np ON np.food_item_id = f.id AND np.is_current = 1
LEFT JOIN nutrition_sources ns ON ns.id = np.source_id
"""


def _food_summary(row) -> dict:
    data = dict(row)
    data["categories"] = (data.pop("category_list") or "").split(",") if data.get("category_list") else []
    data["tags"] = (data.pop("tag_list") or "").split(",") if data.get("tag_list") else []
    data["plannable"] = bool(data.get("nutrition_id")) and data.get("data_status") == "approved"
    return data


def list_foods(con, user_id, q=None, category=None, dietary=None, favourite=False,
               include_archived=False) -> list[dict]:
    sql = FOOD_SELECT + " WHERE f.user_id = ?"
    params: list = [user_id]
    if not include_archived:
        sql += " AND f.is_archived = 0"
    if q:
        sql += " AND (f.name LIKE ? OR f.description LIKE ?)"
        params += [f"%{q}%", f"%{q}%"]
    if category:
        sql += " AND EXISTS (SELECT 1 FROM food_categories c2 WHERE c2.food_item_id = f.id AND c2.category = ?)"
        params.append(category)
    if dietary:
        sql += " AND f.dietary_type = ?"
        params.append(dietary)
    if favourite:
        sql += " AND f.favourite = 1"
    sql += " ORDER BY f.name COLLATE NOCASE"
    return [_food_summary(r) for r in con.execute(sql, params)]


def get_food(con, user_id, food_id) -> dict | None:
    row = con.execute(FOOD_SELECT + " WHERE f.id = ? AND f.user_id = ?", (food_id, user_id)).fetchone()
    if not row:
        return None
    food = _food_summary(row)
    food["allergens"] = [r["allergen"] for r in con.execute(
        "SELECT allergen FROM food_allergens WHERE food_item_id = ?", (food_id,))]
    food["servings"] = [dict(r) for r in con.execute(
        "SELECT * FROM food_servings WHERE food_item_id = ? ORDER BY sort_order, serving_name", (food_id,))]
    food["ingredients"] = [dict(r) for r in con.execute(
        "SELECT * FROM food_ingredients WHERE food_item_id = ? ORDER BY ingredient_name", (food_id,))]
    food["nutrition"] = _current_nutrition(con, food_id)
    return food


def _current_nutrition(con, food_id) -> dict | None:
    row = con.execute(
        """SELECT np.*, ns.source_name, ns.source_url, ns.source_type, ns.license_note
           FROM nutrition_profiles np LEFT JOIN nutrition_sources ns ON ns.id = np.source_id
           WHERE np.food_item_id = ? AND np.is_current = 1""",
        (food_id,),
    ).fetchone()
    if not row:
        return None
    data = dict(row)
    data["source_values"] = db.json_load(data.get("source_values"), {})
    data["field_overrides"] = db.json_load(data.get("field_overrides"), {})
    data["optional_nutrients"] = db.json_load(data.get("optional_nutrients"), {})
    return data


def nutrition_revisions(con, user_id, food_id) -> list[dict]:
    food = get_food(con, user_id, food_id)
    if not food or not food.get("nutrition"):
        return []
    rows = con.execute(
        "SELECT * FROM nutrition_revisions WHERE nutrition_profile_id = ? ORDER BY changed_at DESC",
        (food["nutrition"]["id"],),
    )
    result = []
    for row in rows:
        data = dict(row)
        data["previous_values"] = db.json_load(data["previous_values"], {})
        data["updated_values"] = db.json_load(data["updated_values"], {})
        result.append(data)
    return result


def plannable_foods(con, user_id) -> list[dict]:
    """Foods with approved current nutrition, shaped for the engine."""
    foods = list_foods(con, user_id)
    result = []
    for food in foods:
        if not food["plannable"]:
            continue
        full = get_food(con, user_id, food["id"])
        result.append(engine_food(full))
    return result


def engine_food(food: dict) -> dict:
    nutrition = food.get("nutrition") or {}
    return {
        "id": food["id"],
        "name": food["name"],
        "categories": food.get("categories") or [],
        "dietary_type": food["dietary_type"],
        "allergens": food.get("allergens") or [],
        "allergens_reviewed": bool(food.get("allergens_reviewed")),
        "tags": food.get("tags") or [],
        "favourite": bool(food.get("favourite")),
        "is_archived": bool(food.get("is_archived")),
        "preparation_type": food.get("preparation_type"),
        "preparation_state": food.get("preparation_state"),
        "default_serving_grams": food.get("default_serving_grams"),
        "servings": [{"name": s["serving_name"], "grams": s["estimated_weight_grams"]}
                     for s in food.get("servings") or []],
        "nutrition": {
            "calories": nutrition.get("calories_per_100g"),
            "protein": nutrition.get("protein_g_per_100g"),
            "carbs": nutrition.get("carbs_g_per_100g"),
            "fat": nutrition.get("fat_g_per_100g"),
            "fibre": nutrition.get("fibre_g_per_100g"),
            "confidence": nutrition.get("confidence"),
            "source_name": nutrition.get("source_name"),
            "approved": nutrition.get("data_status") == "approved",
        },
    }


# ---------------------------------------------------------------------------
# Writes
# ---------------------------------------------------------------------------

def _number(value):
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    try:
        number = float(text)
    except ValueError:
        raise ValueError(f"'{text}' is not a number")
    if number < 0:
        raise ValueError("Nutrition values cannot be negative")
    return number


def _nutrition_values(form: dict) -> dict:
    values = {}
    for key, column in NUTRIENT_COLUMNS.items():
        values[column] = _number(form.get(key))
    return values


def create_food_with_nutrition(con, user_id, data: dict, form: dict) -> str:
    """Create a food item, its relations, and an approved nutrition profile."""
    now = db.now_iso()
    food_id = db.new_id()
    con.execute(
        """INSERT INTO food_items
           (id, user_id, name, description, cuisine, preparation_type, preparation_state,
            dietary_type, brand_or_restaurant, default_serving_grams, favourite, notes,
            source_input, allergens_reviewed, is_archived, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?,?)""",
        (food_id, user_id, data["name"].strip(), data.get("description"),
         data.get("cuisine"), data.get("preparation_type") or "other",
         data.get("preparation_state") or "prepared", data["dietary_type"],
         data.get("brand_or_restaurant"), data.get("default_serving_grams"),
         1 if data.get("favourite") else 0, data.get("notes"), data.get("source_input"),
         1 if data.get("allergens_reviewed") else 0, now, now),
    )
    for category in data.get("categories") or []:
        con.execute("INSERT OR IGNORE INTO food_categories (food_item_id, category) VALUES (?,?)",
                    (food_id, category))
    for tag in data.get("tags") or []:
        con.execute("INSERT OR IGNORE INTO food_tags (food_item_id, tag) VALUES (?,?)", (food_id, tag))
    for allergen in data.get("allergens") or []:
        con.execute("INSERT OR IGNORE INTO food_allergens (food_item_id, allergen) VALUES (?,?)",
                    (food_id, allergen))
    for order, serving in enumerate(data.get("servings") or []):
        if not serving.get("name") or not serving.get("grams"):
            continue
        con.execute(
            """INSERT INTO food_servings
               (id, food_item_id, serving_name, estimated_weight_grams, confidence, is_default, sort_order)
               VALUES (?,?,?,?,'estimated',?,?)""",
            (db.new_id(), food_id, serving["name"].strip(), float(serving["grams"]),
             1 if order == 0 else 0, order),
        )
    for ingredient in data.get("ingredients") or []:
        if not ingredient.get("name"):
            continue
        con.execute(
            """INSERT INTO food_ingredients (id, food_item_id, ingredient_name, quantity, unit, note)
               VALUES (?,?,?,?,?,?)""",
            (db.new_id(), food_id, ingredient["name"], ingredient.get("quantity"),
             ingredient.get("unit"), ingredient.get("note")),
        )
    values = _nutrition_values(form)
    source_id = form.get("source_id") or None
    confidence = form.get("confidence") or "estimated"
    if confidence not in ("verified", "calculated", "estimated"):
        confidence = "estimated"
    if confidence == "verified" and not source_id:
        # Honesty rule: verified requires a recorded source.
        confidence = "estimated"
    source_values = {k: v for k, v in values.items() if v is not None}
    profile_id = db.new_id()
    con.execute(
        """INSERT INTO nutrition_profiles
           (id, food_item_id, source_id, calories_per_100g, protein_g_per_100g,
            carbs_g_per_100g, fat_g_per_100g, fibre_g_per_100g,
            saturated_fat_g_per_100g, sugar_g_per_100g, sodium_mg_per_100g,
            optional_nutrients, serving_basis, source_values, field_overrides,
            source_prep_state, confidence, data_status, approved_by_user, approved_at,
            verified_at, is_current, created_by, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,'{}','100 g edible portion',?,'{}',?,?,'approved',1,?,?,1,?,?,?)""",
        (profile_id, food_id, source_id, values["calories_per_100g"], values["protein_g_per_100g"],
         values["carbs_g_per_100g"], values["fat_g_per_100g"], values["fibre_g_per_100g"],
         values["saturated_fat_g_per_100g"], values["sugar_g_per_100g"], values["sodium_mg_per_100g"],
         json.dumps(source_values), data.get("preparation_state") or "prepared", confidence,
         now, now if confidence == "verified" else None, user_id, now, now),
    )
    con.execute(
        """INSERT INTO nutrition_revisions
           (id, nutrition_profile_id, previous_values, updated_values, change_reason, changed_by, changed_at)
           VALUES (?,?,'{}',?,?,?,?)""",
        (db.new_id(), profile_id, json.dumps(source_values),
         "Initial nutrition approval", user_id, now),
    )
    return food_id


def update_food_meta(con, user_id, food_id, data: dict) -> bool:
    owned = con.execute("SELECT id FROM food_items WHERE id = ? AND user_id = ?",
                        (food_id, user_id)).fetchone()
    if not owned:
        return False
    now = db.now_iso()
    con.execute(
        """UPDATE food_items SET name = ?, description = ?, cuisine = ?, preparation_type = ?,
           preparation_state = ?, dietary_type = ?, brand_or_restaurant = ?,
           default_serving_grams = ?, favourite = ?, notes = ?, allergens_reviewed = ?,
           updated_at = ? WHERE id = ? AND user_id = ?""",
        (data["name"].strip(), data.get("description"), data.get("cuisine"),
         data.get("preparation_type") or "other", data.get("preparation_state") or "prepared",
         data["dietary_type"], data.get("brand_or_restaurant"),
         data.get("default_serving_grams"), 1 if data.get("favourite") else 0,
         data.get("notes"), 1 if data.get("allergens_reviewed") else 0, now, food_id, user_id),
    )
    con.execute("DELETE FROM food_categories WHERE food_item_id = ?", (food_id,))
    for category in data.get("categories") or []:
        con.execute("INSERT OR IGNORE INTO food_categories (food_item_id, category) VALUES (?,?)",
                    (food_id, category))
    con.execute("DELETE FROM food_tags WHERE food_item_id = ?", (food_id,))
    for tag in data.get("tags") or []:
        con.execute("INSERT OR IGNORE INTO food_tags (food_item_id, tag) VALUES (?,?)", (food_id, tag))
    con.execute("DELETE FROM food_allergens WHERE food_item_id = ?", (food_id,))
    for allergen in data.get("allergens") or []:
        con.execute("INSERT OR IGNORE INTO food_allergens (food_item_id, allergen) VALUES (?,?)",
                    (food_id, allergen))
    return True


def update_nutrition(con, user_id, food_id, form: dict, reason: str) -> bool:
    food = get_food(con, user_id, food_id)
    if not food or not food.get("nutrition"):
        return False
    current = food["nutrition"]
    values = _nutrition_values(form)
    previous = {col: current.get(col) for col in NUTRIENT_COLUMNS.values()}
    updated = {col: values[col] for col in NUTRIENT_COLUMNS.values() if previous.get(col) != values[col]}
    if not updated:
        return True
    overrides = current.get("field_overrides") or {}
    now = db.now_iso()
    for column, value in updated.items():
        overrides[column] = {"value": value, "reason": reason or "User correction", "at": now}
    sets = ", ".join(f"{col} = ?" for col in updated)
    con.execute(
        f"UPDATE nutrition_profiles SET {sets}, field_overrides = ?, updated_at = ? WHERE id = ?",
        list(updated.values()) + [json.dumps(overrides), now, current["id"]],
    )
    con.execute(
        """INSERT INTO nutrition_revisions
           (id, nutrition_profile_id, previous_values, updated_values, change_reason, changed_by, changed_at)
           VALUES (?,?,?,?,?,?,?)""",
        (db.new_id(), current["id"],
         json.dumps({k: previous[k] for k in updated}),
         json.dumps(updated), reason or "User correction", user_id, now),
    )
    return True


def set_food_archived(con, user_id, food_id, archived: bool) -> bool:
    cursor = con.execute("UPDATE food_items SET is_archived = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                         (1 if archived else 0, db.now_iso(), food_id, user_id))
    return cursor.rowcount > 0


def add_serving(con, user_id, food_id, name, grams) -> bool:
    if not con.execute("SELECT 1 FROM food_items WHERE id = ? AND user_id = ?", (food_id, user_id)).fetchone():
        return False
    con.execute(
        """INSERT OR REPLACE INTO food_servings
           (id, food_item_id, serving_name, estimated_weight_grams, confidence, is_default, sort_order)
           VALUES (?,?,?,?,'estimated',0,99)""",
        (db.new_id(), food_id, name.strip(), float(grams)),
    )
    return True


def remove_serving(con, user_id, food_id, serving_id) -> bool:
    cursor = con.execute(
        """DELETE FROM food_servings WHERE id = ?
           AND food_item_id IN (SELECT id FROM food_items WHERE id = ? AND user_id = ?)""",
        (serving_id, food_id, user_id),
    )
    return cursor.rowcount > 0


def add_ingredient(con, user_id, food_id, name, quantity, unit) -> bool:
    if not con.execute("SELECT 1 FROM food_items WHERE id = ? AND user_id = ?", (food_id, user_id)).fetchone():
        return False
    con.execute(
        "INSERT INTO food_ingredients (id, food_item_id, ingredient_name, quantity, unit) VALUES (?,?,?,?,?)",
        (db.new_id(), food_id, name.strip(), quantity, unit),
    )
    return True


def remove_ingredient(con, user_id, food_id, ingredient_id) -> bool:
    cursor = con.execute(
        """DELETE FROM food_ingredients WHERE id = ?
           AND food_item_id IN (SELECT id FROM food_items WHERE id = ? AND user_id = ?)""",
        (ingredient_id, food_id, user_id),
    )
    return cursor.rowcount > 0


def duplicate_warning(con, user_id, name, exclude_id=None) -> dict | None:
    target = normalise_name(name)
    if not target:
        return None
    for row in con.execute("SELECT id, name FROM food_items WHERE user_id = ? AND is_archived = 0",
                           (user_id,)):
        if exclude_id and row["id"] == exclude_id:
            continue
        if _similarity(target, normalise_name(row["name"])) >= 0.85:
            return {"id": row["id"], "name": row["name"]}
    return None


def sources(con) -> list[dict]:
    return [dict(r) for r in con.execute(
        """SELECT id, source_name, source_type, source_url, license_note
           FROM nutrition_sources ORDER BY source_name""")]
