"""Individual nutritional target estimation.

Pure functions: no database, no framework. These are planning estimates, not
medical prescriptions. The UI must present them as estimates and allow manual
overrides.
"""

from __future__ import annotations

import datetime as _dt

ACTIVITY_FACTORS = {
    "sedentary": 1.20,
    "light": 1.375,
    "moderate": 1.55,
    "active": 1.725,
    "very_active": 1.90,
}

GOAL_ADJUSTMENT = {
    "fat_loss": -0.15,
    "maintenance": 0.0,
    "muscle_gain": 0.08,
    "general_health": 0.0,
}

PROTEIN_FACTORS = {
    "general_health": 1.2,
    "maintenance": 1.2,
    "fat_loss": 1.6,
    "muscle_gain": 1.8,
}

FAT_SHARE = {
    "general_health": 0.28,
    "maintenance": 0.28,
    "fat_loss": 0.30,
    "muscle_gain": 0.27,
}


def age_from_dob(dob: str | None, on_date: _dt.date | None = None) -> int | None:
    if not dob:
        return None
    on_date = on_date or _dt.date.today()
    try:
        born = _dt.date.fromisoformat(dob)
    except ValueError:
        return None
    years = on_date.year - born.year
    if (on_date.month, on_date.day) < (born.month, born.day):
        years -= 1
    return max(0, years)


def bmr_mifflin(weight_kg: float, height_cm: float, age: int,
                sex: str | None) -> tuple[float, str | None]:
    """Return (BMR, note). For other/unknown sex we average the two equations."""
    male = 10 * weight_kg + 6.25 * height_cm - 5 * age + 5
    female = 10 * weight_kg + 6.25 * height_cm - 5 * age - 161
    if sex == "male":
        return male, None
    if sex == "female":
        return female, None
    return (male + female) / 2, (
        "Sex was not provided, so the estimate averages the male and female "
        "equations. This is a rough estimate."
    )


def estimate_targets(profile: dict) -> dict:
    """Estimate daily energy and macro targets from a profile.

    Returns a dict with keys: ok, bmr_kcal, tdee_kcal, energy_target_kcal,
    protein_target_g, fat_target_g, carbs_target_g, fibre_target_g,
    warnings (list), explanation, bmi.
    Missing required inputs return ok=False with a reason; the user can then
    enter targets manually.
    """
    age = profile.get("age")
    height = profile.get("height_cm")
    weight = profile.get("weight_kg")
    sex = profile.get("sex")
    if age is None or height is None or weight is None:
        return {
            "ok": False,
            "reason": "Age, height and weight are needed to estimate targets. "
                      "Add them, or enter targets manually.",
            "warnings": [],
        }
    age = int(age)
    activity = profile.get("activity_level") or "moderate"
    goal = profile.get("goal") or "general_health"
    factor = ACTIVITY_FACTORS.get(activity, 1.55)
    adjustment = GOAL_ADJUSTMENT.get(goal, 0.0)

    bmr, sex_note = bmr_mifflin(float(weight), float(height), age, sex)
    tdee = bmr * factor
    energy = tdee * (1 + adjustment)

    protein = float(weight) * PROTEIN_FACTORS.get(goal, 1.2)
    fat = energy * FAT_SHARE.get(goal, 0.28) / 9
    carbs = (energy - protein * 4 - fat * 9) / 4
    fibre = min(40.0, max(25.0, 14 * energy / 1000))

    warnings: list[str] = []
    if sex_note:
        warnings.append(sex_note)
    low = 1500 if sex == "male" else 1200
    if energy < low:
        warnings.append(
            "This estimate is below a typical minimum. Please consider "
            "speaking with a health professional before planning to eat this little."
        )
    if energy > 4000:
        warnings.append(
            "This estimate is unusually high. Check the activity level and inputs, "
            "and consider professional guidance."
        )
    if carbs < 0:
        warnings.append(
            "The protein and fat targets do not fit within the energy target. "
            "The energy estimate is invalid; reduce the protein or fat target."
        )
    height_m = float(height) / 100
    bmi = float(weight) / (height_m * height_m) if height_m > 0 else None
    if bmi is not None and (bmi < 18.5 or bmi > 30):
        warnings.append(
            "Your BMI is outside the typical range. This app only gives general "
            "planning estimates; consider guidance from a qualified professional."
        )
    if profile.get("health_notes"):
        warnings.append(
            "You have health notes on your profile. Diet Mixer does not prescribe "
            "therapeutic diets - please follow qualified medical or dietetic guidance."
        )

    return {
        "ok": True,
        "bmr_kcal": round(bmr, 1),
        "tdee_kcal": round(tdee, 1),
        "energy_target_kcal": round(energy, 1),
        "protein_target_g": round(protein, 1),
        "fat_target_g": round(fat, 1),
        "carbs_target_g": round(carbs, 1) if carbs >= 0 else None,
        "fibre_target_g": round(fibre, 1),
        "bmi": round(bmi, 1) if bmi is not None else None,
        "warnings": warnings,
        "explanation": (
            "Estimated from age, sex, height, weight, activity and goal using the "
            "Mifflin-St Jeor equation. These are planning estimates, not medical advice."
        ),
    }


TARGET_FIELDS = (
    "energy_target_kcal",
    "protein_target_g",
    "fat_target_g",
    "carbs_target_g",
    "fibre_target_g",
)


def apply_manual_targets(estimate: dict, overrides: dict) -> dict:
    """Layer user overrides on top of an estimate. Overrides win field by field."""
    result = dict(estimate)
    for field in TARGET_FIELDS:
        value = overrides.get(field)
        if value not in (None, ""):
            try:
                result[field] = float(value)
            except (TypeError, ValueError):
                continue
    result["ok"] = all(result.get(f) is not None for f in ("energy_target_kcal", "protein_target_g"))
    result["manual"] = sorted(k for k in TARGET_FIELDS if overrides.get(k) not in (None, ""))
    return result


def targets_summary(targets: dict) -> dict:
    """Small display helper with rounded values and range hints."""
    energy = targets.get("energy_target_kcal")
    return {
        "energy": round(energy) if energy is not None else None,
        "energy_range": [round(energy * 0.95), round(energy * 1.05)] if energy else None,
        "protein": round(targets["protein_target_g"]) if targets.get("protein_target_g") else None,
        "fat": round(targets["fat_target_g"]) if targets.get("fat_target_g") else None,
        "carbs": round(targets["carbs_target_g"]) if targets.get("carbs_target_g") is not None else None,
        "fibre": round(targets["fibre_target_g"]) if targets.get("fibre_target_g") else None,
    }
