import time
import unittest

from dietmixer import engine


def make_food(fid, name, *, kcal=150, protein=5, carbs=20, fat=5, fibre=2,
              categories=("breakfast", "lunch", "dinner", "snacks"),
              dietary="vegetarian", allergens=(), reviewed=True,
              confidence="estimated", serving=100, tags=(), favourite=False):
    return {
        "id": fid,
        "name": name,
        "categories": list(categories),
        "dietary_type": dietary,
        "allergens": list(allergens),
        "allergens_reviewed": reviewed,
        "tags": list(tags),
        "favourite": favourite,
        "default_serving_grams": serving,
        "servings": [{"name": "bowl", "grams": serving}],
        "is_archived": False,
        "nutrition": {
            "calories": kcal, "protein": protein, "carbs": carbs, "fat": fat,
            "fibre": fibre, "confidence": confidence, "approved": True,
            "source_name": "test",
        },
    }


def make_profile(**overrides):
    profile = {
        "id": "person_1",
        "dietary_preference": "non_vegetarian",
        "allergies": [],
        "disliked_food_ids": [],
        "targets": {"energy": 2000, "protein": 100, "fat": 60, "carbs": 250, "fibre": 30},
    }
    profile.update(overrides)
    return profile


SETTINGS = {
    "calorie_uncertainty_allowance": 0.20,
    "uncertainty_applies_to": ["estimated"],
    "meal_structure": [
        {"category": "breakfast", "share": 0.25},
        {"category": "lunch", "share": 0.35},
        {"category": "dinner", "share": 0.30},
        {"category": "snacks", "share": 0.10},
    ],
    "variety_preference": "balanced",
    "avoid_repeats_days": 2,
}


class ScalingTests(unittest.TestCase):
    def test_scale_basic(self):
        per100 = {"calories": 200, "protein": 10, "carbs": 20, "fat": 5, "fibre": 1}
        scaled = engine.scale(per100, 150)
        self.assertAlmostEqual(scaled["calories"], 300)
        self.assertAlmostEqual(scaled["protein"], 15)

    def test_none_stays_none(self):
        scaled = engine.scale({"calories": 200, "protein": None, "carbs": 20}, 100)
        self.assertIsNone(scaled["protein"])
        self.assertEqual(scaled["calories"], 200)

    def test_missing_never_sums_as_zero(self):
        totals = engine.item_totals(
            [{"nutrition": {"calories": 100, "protein": None, "fibre": None}, "grams": 100}]
        )
        self.assertIsNone(totals["protein"])
        self.assertIsNone(totals["fibre"])
        self.assertIn("protein", totals["missing"])

    def test_partial_total_flags_missing(self):
        totals = engine.item_totals([
            {"nutrition": {"calories": 100, "fibre": 2}, "grams": 100},
            {"nutrition": {"calories": 100, "fibre": None}, "grams": 100},
        ])
        self.assertEqual(totals["fibre"], 2)
        self.assertIn("fibre", totals["missing"])


class UncertaintyTests(unittest.TestCase):
    def test_single_estimated_food_500_to_600(self):
        item = {"nutrition": {"calories": 500, "confidence": "estimated"}, "grams": 100}
        totals = engine.item_totals([item], 0.20, ("estimated",))
        self.assertEqual(totals["calories"], 500)
        self.assertAlmostEqual(totals["conservative_calories"], 600)

    def test_mixed_meal_no_double_count(self):
        items = [
            {"nutrition": {"calories": 400, "confidence": "estimated"}, "grams": 100},
            {"nutrition": {"calories": 200, "confidence": "verified"}, "grams": 100},
        ]
        totals = engine.item_totals(items, 0.20, ("estimated",))
        self.assertEqual(totals["calories"], 600)
        self.assertAlmostEqual(totals["conservative_calories"], 680)
        self.assertAlmostEqual(totals["uplift_calories"], 80)

    def test_zero_allowance_equals_displayed(self):
        items = [{"nutrition": {"calories": 400, "confidence": "estimated"}, "grams": 100}]
        totals = engine.item_totals(items, 0.0, ("estimated",))
        self.assertAlmostEqual(totals["conservative_calories"], totals["calories"])

    def test_calculated_not_uplifted_by_default(self):
        items = [{"nutrition": {"calories": 300, "confidence": "calculated"}, "grams": 100}]
        totals = engine.item_totals(items, 0.20, ("estimated",))
        self.assertAlmostEqual(totals["conservative_calories"], 300)

    def test_uncertainty_scales_with_grams(self):
        item = {"nutrition": {"calories": 200, "confidence": "estimated"}, "grams": 150}
        totals = engine.item_totals([item], 0.20, ("estimated",))
        self.assertAlmostEqual(totals["calories"], 300)
        self.assertAlmostEqual(totals["conservative_calories"], 360)

    def test_stored_profile_not_mutated(self):
        nutrition = {"calories": 500, "confidence": "estimated"}
        engine.item_totals([{"nutrition": nutrition, "grams": 100}], 0.20, ("estimated",))
        self.assertEqual(nutrition["calories"], 500)


class EligibilityTests(unittest.TestCase):
    def test_allergy_is_hard_filter(self):
        foods = [make_food("a", "milky", allergens=["milk"]),
                 make_food("b", "safe", allergens=["peanut"])]
        result = engine.eligible_foods(foods, make_profile(allergies=["milk"]))
        self.assertEqual([f["id"] for f in result], ["b"])

    def test_unknown_allergens_excluded_for_allergic_person(self):
        foods = [make_food("a", "unknown", reviewed=False)]
        self.assertEqual(engine.eligible_foods(foods, make_profile(allergies=["milk"])), [])
        self.assertEqual(len(engine.eligible_foods(foods, make_profile())), 1)

    def test_dietary_preference(self):
        foods = [
            make_food("v", "veg", dietary="vegetarian"),
            make_food("e", "egg", dietary="ovo_vegetarian"),
            make_food("n", "chicken", dietary="non_vegetarian"),
            make_food("g", "vegan", dietary="vegan"),
        ]
        def ids(pref):
            return {f["id"] for f in engine.eligible_foods(foods, make_profile(dietary_preference=pref))}
        self.assertEqual(ids("vegan"), {"g"})
        self.assertEqual(ids("vegetarian"), {"v", "g"})
        self.assertEqual(ids("ovo_vegetarian"), {"v", "g", "e"})
        self.assertEqual(ids("non_vegetarian"), {"v", "g", "e", "n"})

    def test_disliked_excluded(self):
        foods = [make_food("a", "x")]
        self.assertEqual(engine.eligible_foods(foods, make_profile(disliked_food_ids=["a"])), [])

    def test_unapproved_nutrition_excluded(self):
        food = make_food("a", "x")
        food["nutrition"]["approved"] = False
        self.assertEqual(engine.eligible_foods([food], make_profile()), [])

    def test_exclusion_reasons_explained(self):
        foods = [make_food("a", "x", allergens=["milk"]), make_food("b", "y", categories=(), dietary="non_vegetarian")]
        summary = engine.excluded_summary(foods, make_profile(allergies=["milk"], dietary_preference="vegetarian"))
        self.assertIn("contains an allergen for this person", summary)
        self.assertIn("does not match dietary preference", summary)


class PortionSolverTests(unittest.TestCase):
    def setUp(self):
        self.foods = [
            make_food("poha", "Poha", kcal=160, protein=3.5, carbs=25, fat=5.2, fibre=2.2, serving=180),
            make_food("curd", "Curd", kcal=60, protein=3.5, carbs=4.7, fat=3.3, fibre=0, serving=200),
            make_food("egg", "Egg", kcal=155, protein=13, carbs=1.1, fat=11, fibre=0, serving=50),
        ]
        self.targets = {"energy": 415, "protein": 27.3, "fat": 14, "carbs": 45, "fibre": 7.5}

    def test_bounds_and_quantisation(self):
        grams = engine.solve_portions(self.foods, self.targets)
        self.assertEqual(len(grams), 3)
        for food, g in zip(self.foods, grams):
            lo, hi = engine.portion_bounds(food)
            self.assertGreaterEqual(g, lo)
            self.assertLessEqual(g, hi)
            self.assertEqual(g % 5, 0)

    def test_totals_equal_sum_of_parts(self):
        grams = engine.solve_portions(self.foods, self.targets)
        items = [{"nutrition": f["nutrition"], "grams": g} for f, g in zip(self.foods, grams)]
        totals = engine.item_totals(items)
        manual = sum(f["nutrition"]["calories"] * g / 100 for f, g in zip(self.foods, grams))
        self.assertAlmostEqual(totals["calories"], manual, places=6)

    def test_energy_close_to_target(self):
        grams = engine.solve_portions(self.foods, self.targets)
        items = [{"nutrition": f["nutrition"], "grams": g} for f, g in zip(self.foods, grams)]
        totals = engine.item_totals(items)
        self.assertLess(abs(totals["conservative_calories"] - self.targets["energy"]) / self.targets["energy"], 0.25)

    def test_larger_person_gets_larger_portions(self):
        small = engine.solve_portions(self.foods, self.targets)
        big_targets = {k: v * 2 for k, v in self.targets.items()}
        big = engine.solve_portions(self.foods, big_targets)
        self.assertGreater(sum(big), sum(small))

    def test_deterministic(self):
        self.assertEqual(engine.solve_portions(self.foods, self.targets),
                         engine.solve_portions(self.foods, self.targets))


def library(n=24):
    foods = []
    for i in range(n):
        foods.append(make_food(
            f"f{i}", f"Food {i}",
            kcal=80 + (i * 17) % 220, protein=2 + (i * 3) % 18,
            carbs=8 + (i * 5) % 30, fat=2 + (i * 2) % 12,
            fibre=1 + i % 5, serving=60 + (i * 10) % 140,
            categories=("breakfast", "lunch", "dinner", "snacks"),
        ))
    return foods


class PlanGenerationTests(unittest.TestCase):
    def test_generates_all_days_and_meals(self):
        meals = engine.generate_plan(library(), make_profile(), SETTINGS,
                                     "2026-12-08", 7, seed=42)
        self.assertEqual(len(meals), 7 * 4)
        dates = {m["date"] for m in meals}
        self.assertEqual(len(dates), 7)
        categories = {m["category"] for m in meals}
        self.assertEqual(categories, {"breakfast", "lunch", "dinner", "snacks"})

    def test_deterministic_same_seed(self):
        a = engine.generate_plan(library(), make_profile(), SETTINGS, "2026-12-08", 3, seed=7)
        b = engine.generate_plan(library(), make_profile(), SETTINGS, "2026-12-08", 3, seed=7)
        self.assertEqual(a, b)

    def test_allergy_never_appears_in_plan(self):
        foods = library()
        foods[0]["allergens"] = ["peanut"]
        foods[1]["allergens"] = ["milk"]
        profile = make_profile(allergies=["peanut", "milk"])
        meals = engine.generate_plan(foods, profile, SETTINGS, "2026-12-08", 5, seed=3)
        used = {pair["food"]["id"] for meal in meals for pair in meal["foods"]}
        self.assertNotIn("f0", used)
        self.assertNotIn("f1", used)

    def test_all_meals_have_bounded_portions(self):
        meals = engine.generate_plan(library(), make_profile(), SETTINGS, "2026-12-08", 3, seed=1)
        for meal in meals:
            for pair in meal["foods"]:
                lo, hi = engine.portion_bounds(pair["food"])
                self.assertGreaterEqual(pair["grams"], lo)
                self.assertLessEqual(pair["grams"], hi)
                self.assertEqual(pair["grams"] % 5, 0)

    def test_two_profiles_get_different_portions(self):
        foods = library()
        small = make_profile(targets={"energy": 1600, "protein": 90, "fat": 50, "carbs": 190, "fibre": 25})
        big = make_profile(id="person_2", targets={"energy": 3200, "protein": 140, "fat": 95, "carbs": 430, "fibre": 38})
        a = engine.generate_plan(foods, small, SETTINGS, "2026-12-08", 3, seed=11)
        b = engine.generate_plan(foods, big, SETTINGS, "2026-12-08", 3, seed=11)
        sum_a = sum(p["grams"] for m in a for p in m["foods"])
        sum_b = sum(p["grams"] for m in b for p in m["foods"])
        self.assertGreater(sum_b, sum_a * 1.3)

    def test_empty_library_raises_explained_error(self):
        with self.assertRaises(engine.PlanningError):
            engine.generate_plan([], make_profile(), SETTINGS, "2026-12-08", 3, seed=1)

    def test_all_filtered_raises_not_silently_relaxes(self):
        foods = [make_food("a", "x", allergens=["peanut"])]
        with self.assertRaises(engine.PlanningError):
            engine.generate_plan(foods, make_profile(allergies=["peanut"]), SETTINGS, "2026-12-08", 3, seed=1)

    def test_invalid_duration_rejected(self):
        with self.assertRaises(engine.PlanningError):
            engine.generate_plan(library(), make_profile(), SETTINGS, "2026-12-08", 4, seed=1)

    def test_seven_day_500_foods_under_2s(self):
        foods = library(500)
        start = time.perf_counter()
        engine.generate_plan(foods, make_profile(), SETTINGS, "2026-12-08", 7, seed=5)
        elapsed = time.perf_counter() - start
        self.assertLess(elapsed, 2.0, f"took {elapsed:.2f}s")

    def test_day_totals_equal_sum_of_meals(self):
        meals = engine.generate_plan(library(), make_profile(), SETTINGS, "2026-12-08", 3, seed=2)
        day = [m for m in meals if m["date"] == "2026-12-08"]
        totals = engine.day_totals(day)
        manual = sum(
            pair["food"]["nutrition"]["calories"] * pair["grams"] / 100
            for meal in day for pair in meal["foods"]
        )
        self.assertAlmostEqual(totals["calories"], manual, places=6)


class ReplacementTests(unittest.TestCase):
    def setUp(self):
        self.foods = library(10)
        self.meal = [{"food": self.foods[0], "grams": 100},
                     {"food": self.foods[1], "grams": 150},
                     {"food": self.foods[2], "grams": 80}]

    def test_others_fixed_after_replace(self):
        new_meal, grams = engine.replace_food(self.meal, 1, self.foods[5])
        self.assertEqual([x["food"]["id"] for x in new_meal], ["f0", "f5", "f2"])
        self.assertEqual(new_meal[0]["grams"], 100)
        self.assertEqual(new_meal[2]["grams"], 80)
        self.assertGreater(grams, 0)

    def test_alternatives_ranked_and_exclude_existing(self):
        alts = engine.rank_food_alternatives(self.meal, 1, self.foods)
        ids = [a["food"]["id"] for a in alts]
        self.assertNotIn("f0", ids)
        self.assertNotIn("f2", ids)
        self.assertLessEqual(len(alts), 8)
        for alt in alts:
            self.assertIn("deltas", alt)
            self.assertGreater(alt["grams"], 0)
            self.assertEqual(alt["grams"] % 5, 0)

    def test_rebalance_meal_keeps_same_foods(self):
        targets = {"energy": 600, "protein": 30, "fat": 20, "carbs": 70, "fibre": 8}
        rebalanced = engine.rebalance_meal(self.meal, targets)
        self.assertEqual([x["food"]["id"] for x in rebalanced], ["f0", "f1", "f2"])
        self.assertNotEqual([x["grams"] for x in rebalanced], [x["grams"] for x in self.meal])

    def test_serving_equivalent(self):
        servings = [{"name": "bowl", "grams": 180}, {"name": "cup", "grams": 200}]
        self.assertIn("bowl", engine.serving_equivalent(190, servings))
        self.assertIsNone(engine.serving_equivalent(190, []))


if __name__ == "__main__":
    unittest.main()
