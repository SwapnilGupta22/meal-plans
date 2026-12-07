import datetime
import unittest

from dietmixer import targets


class TargetEstimationTests(unittest.TestCase):
    def setUp(self):
        self.on = datetime.date(2026, 12, 7)

    def test_age_from_dob(self):
        self.assertEqual(targets.age_from_dob("1974-06-01", self.on), 52)
        self.assertEqual(targets.age_from_dob("1974-12-08", self.on), 51)
        self.assertIsNone(targets.age_from_dob(None))
        self.assertIsNone(targets.age_from_dob("not-a-date"))

    def test_worked_example_meera(self):
        profile = {"age": 52, "sex": "female", "height_cm": 160, "weight_kg": 68,
                   "activity_level": "moderate", "goal": "fat_loss"}
        t = targets.estimate_targets(profile)
        self.assertTrue(t["ok"])
        self.assertAlmostEqual(t["bmr_kcal"], 1259.0, delta=1)
        self.assertAlmostEqual(t["tdee_kcal"], 1951.5, delta=1)
        self.assertAlmostEqual(t["energy_target_kcal"], 1658.7, delta=1)
        self.assertAlmostEqual(t["protein_target_g"], 108.8, delta=1)
        self.assertAlmostEqual(t["fat_target_g"], 55.3, delta=1)
        self.assertAlmostEqual(t["carbs_target_g"], 182.25, delta=1)
        self.assertAlmostEqual(t["fibre_target_g"], 25.0, delta=0.1)

    def test_worked_example_arjun(self):
        profile = {"age": 24, "sex": "male", "height_cm": 178, "weight_kg": 76,
                   "activity_level": "active", "goal": "muscle_gain"}
        t = targets.estimate_targets(profile)
        self.assertTrue(t["ok"])
        self.assertAlmostEqual(t["bmr_kcal"], 1757.5, delta=1)
        self.assertAlmostEqual(t["tdee_kcal"], 3031.7, delta=1)
        self.assertAlmostEqual(t["energy_target_kcal"], 3274.2, delta=1)
        self.assertAlmostEqual(t["protein_target_g"], 136.8, delta=1)
        self.assertAlmostEqual(t["fat_target_g"], 98.2, delta=1)
        self.assertAlmostEqual(t["carbs_target_g"], 460.0, delta=1)
        self.assertAlmostEqual(t["fibre_target_g"], 40.0, delta=0.1)

    def test_missing_inputs_returns_not_ok(self):
        t = targets.estimate_targets({"age": 30})
        self.assertFalse(t["ok"])
        self.assertIn("reason", t)

    def test_unknown_sex_averages_and_warns(self):
        base = {"age": 30, "height_cm": 170, "weight_kg": 70,
                "activity_level": "moderate", "goal": "maintenance"}
        male = targets.estimate_targets({**base, "sex": "male"})
        female = targets.estimate_targets({**base, "sex": "female"})
        other = targets.estimate_targets({**base, "sex": "prefer_not_to_say"})
        self.assertAlmostEqual(other["bmr_kcal"], (male["bmr_kcal"] + female["bmr_kcal"]) / 2, delta=0.2)
        self.assertTrue(any("averages" in w for w in other["warnings"]))

    def test_low_energy_warning_not_clamped(self):
        profile = {"age": 70, "sex": "female", "height_cm": 145, "weight_kg": 38,
                   "activity_level": "sedentary", "goal": "fat_loss"}
        t = targets.estimate_targets(profile)
        self.assertTrue(t["ok"])
        self.assertLess(t["energy_target_kcal"], 1200)
        self.assertTrue(any("below a typical minimum" in w for w in t["warnings"]))

    def test_manual_overrides_win(self):
        profile = {"age": 30, "sex": "male", "height_cm": 175, "weight_kg": 75,
                   "activity_level": "moderate", "goal": "maintenance"}
        est = targets.estimate_targets(profile)
        merged = targets.apply_manual_targets(est, {"energy_target_kcal": 1800, "protein_target_g": 120})
        self.assertEqual(merged["energy_target_kcal"], 1800)
        self.assertEqual(merged["protein_target_g"], 120)
        self.assertEqual(merged["fat_target_g"], est["fat_target_g"])
        self.assertIn("energy_target_kcal", merged["manual"])

    def test_negative_carbs_warns(self):
        # Extreme but valid-range inputs: high weight + very low BMR terms makes
        # the protein/fat targets exceed the energy target.
        profile = {"age": 100, "sex": "female", "height_cm": 50, "weight_kg": 100,
                   "activity_level": "sedentary", "goal": "muscle_gain"}
        t = targets.estimate_targets(profile)
        self.assertIsNone(t["carbs_target_g"])
        self.assertTrue(any("do not fit" in w for w in t["warnings"]))


if __name__ == "__main__":
    unittest.main()
