#!/usr/bin/env python3
"""Create a demo household so the app can be tried immediately.

Usage: python3 scripts/demo_data.py [--db data/dietmixer.db]
Credentials: demo@example.com / demo-password
"""

from __future__ import annotations

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from dietmixer import auth, db  # noqa: E402
from dietmixer import foods as food_service  # noqa: E402
from dietmixer import plans as plan_service  # noqa: E402
from dietmixer import profiles as profile_service  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Create a demo Diet Mixer household")
    parser.add_argument("--db", default="data/dietmixer.db")
    parser.add_argument("--email", default="demo@example.com")
    parser.add_argument("--password", default="demo-password")
    args = parser.parse_args(argv)

    db.init_db(args.db)
    con = db.connect(args.db)
    try:
        existing = con.execute("SELECT id FROM users WHERE email = ?", (args.email,)).fetchone()
        if existing:
            print(f"Account {args.email} already exists - nothing to do.")
            return 0
        now = db.now_iso()
        user_id = db.new_id()
        con.execute(
            "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (?,?,?,?,?)",
            (user_id, args.email, auth.hash_password(args.password), now, now),
        )

        meera = profile_service.create_profile(con, user_id, {
            "display_name": "Meera", "age": "52", "sex": "female", "height_cm": "160",
            "weight_kg": "68", "activity_level": "moderate", "goal": "fat_loss",
            "dietary_preference": "vegetarian", "target_mode": "auto", "health_notes": "",
        })
        arjun = profile_service.create_profile(con, user_id, {
            "display_name": "Arjun", "age": "24", "sex": "male", "height_cm": "178",
            "weight_kg": "76", "activity_level": "active", "goal": "muscle_gain",
            "dietary_preference": "non_vegetarian", "target_mode": "auto", "health_notes": "",
        })

        reference_rows = con.execute("SELECT * FROM reference_foods ORDER BY id LIMIT 12").fetchall()
        for row in reference_rows:
            servings = db.json_load(row["servings"], [])
            data = {
                "name": row["name"],
                "description": row["note"],
                "cuisine": row["cuisine"],
                "preparation_type": row["preparation_type"],
                "preparation_state": row["preparation_state"],
                "dietary_type": row["dietary_type"],
                "default_serving_grams": row["default_serving_grams"],
                "categories": db.json_load(row["categories"], []),
                "tags": [],
                "allergens": [],
                "allergens_reviewed": False,
                "servings": servings,
                "ingredients": [],
                "source_input": f"Demo seed: {row['name']}",
                "notes": None,
                "favourite": False,
                "brand_or_restaurant": None,
            }
            nutrition = {
                "calories": row["calories_per_100g"],
                "protein": row["protein_g_per_100g"],
                "carbs": row["carbs_g_per_100g"],
                "fat": row["fat_g_per_100g"],
                "fibre": row["fibre_g_per_100g"],
                "source_id": row["source_id"],
                "confidence": row["confidence"],
            }
            food_service.create_food_with_nutrition(con, user_id, data, nutrition)
        con.commit()

        plan_service.create_plan(con, user_id, meera, 7,
                                 name="Demo week - Meera", seed=101)
        plan_service.create_plan(con, user_id, arjun, 3,
                                 name="Demo 3 days - Arjun", seed=202)
    finally:
        con.close()

    print("Demo household created.")
    print(f"  Sign in: {args.email} / {args.password}")
    print("  Two people, 12 foods, a 7-day and a 3-day plan.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
