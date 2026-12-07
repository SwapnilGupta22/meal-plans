"""People / person profile pages."""

from .. import profiles as profile_service
from .. import targets as target_service
from .. import ui

ACTIVITY_OPTIONS = [
    ("sedentary", "Sedentary - desk work, little exercise"),
    ("light", "Lightly active"),
    ("moderate", "Moderately active"),
    ("active", "Active"),
    ("very_active", "Very active"),
]
GOAL_OPTIONS = [
    ("general_health", "General health"),
    ("maintenance", "Maintain weight"),
    ("fat_loss", "Lose fat, keep muscle"),
    ("muscle_gain", "Gain muscle"),
]
SEX_OPTIONS = [("female", "Female"), ("male", "Male"), ("other", "Other"),
               ("prefer_not_to_say", "Prefer not to say")]
DIET_OPTIONS = [
    ("non_vegetarian", "Non-vegetarian"),
    ("ovo_vegetarian", "Vegetarian + eggs"),
    ("vegetarian", "Vegetarian"),
    ("vegan", "Vegan"),
]


def _avatar(profile, size=None) -> str:
    style = f"background:{ui.e(profile.get('avatar_color') or '#c94f2d')}"
    if size:
        style += f";width:{ui.e(size)}px;height:{ui.e(size)}px"
    return (f'<span class="avatar" style="{style}" aria-hidden="true">'
            f'{ui.e((profile.get("display_name") or "?")[:1].upper())}</span>')


def people_list(session, profiles, notice=None) -> str:
    cards = []
    for profile in profiles:
        targets = profile.get("energy_target_kcal")
        target_line = (f"{ui.fmt(targets)} kcal · {ui.fmt(profile.get('protein_target_g'))} g protein"
                       if targets else "Targets not set")
        allergies = profile.get("allergens") or []
        cards.append(f"""
<article class="card">
  <div class="profile-row">
    {_avatar(profile)}
    <div class="grow">
      <div class="row between">
        <a class="food-link" href="/people/{ui.e(profile['id'])}"><strong>{ui.e(profile['display_name'])}</strong>{" <span class='pill'>Default</span>" if profile.get("is_default") else ""}</a>
        <a class="btn btn-ghost btn-small" href="/people/{ui.e(profile['id'])}/edit">Edit</a>
      </div>
      <div class="nutrition-line">
        {ui.e(profile.get("age") if profile.get("age") is not None else "Age not set")} ·
        {ui.e(profile.get("height_cm") or "?")} cm · {ui.e(profile.get("weight_kg") or "?")} kg ·
        {ui.e(dict(GOAL_OPTIONS).get(profile.get("goal"), profile.get("goal")))}
      </div>
      <div class="nutrition-line">{ui.e(target_line)} · {ui.e(dict(DIET_OPTIONS).get(profile.get("dietary_preference"), ""))}
        {(" · " + ui.e(", ".join(ui.ALLERGEN_LABEL.get(a, a) for a in allergies))) if allergies else ""}</div>
    </div>
  </div>
</article>""")
    if not cards:
        content = ui.page_header("People", "Everyone you plan meals for.") + ui.empty_state(
            "No people yet",
            "Each person in your household gets their own targets and portions from the same food library.",
            '<a class="btn btn-primary" href="/people/new">Add the first person</a>',
        )
    else:
        content = (ui.page_header("People", "One shared food library. Different needs and portions.",
                                  '<a class="btn btn-primary" href="/people/new">Add person</a>')
                   + "".join(cards))
    return ui.layout("People", content, session, active="people", notice=notice)


def person_form(session, profile=None, values=None, error=None, notice=None,
                overrides=None) -> str:
    values = values or {}
    editing = profile is not None

    def val(key, fallback=""):
        if key in values:
            return values.get(key)
        if profile:
            if key == "age":
                return profile.get("age")
            return profile.get(key, fallback)
        return fallback

    action = f"/people/{profile['id']}/edit" if editing else "/people/new"
    title = f"Edit {profile['display_name']}" if editing else "Who are we planning for?"
    allergies = values.get("allergens") or (profile.get("allergens") if profile else []) or []
    diet = val("dietary_preference", "non_vegetarian")
    target_mode = val("target_mode", "auto")
    override_values = overrides or {}
    content = f"""
{ui.page_header(title, "Only what planning needs. Everything else can wait.")}
{ui.notice_block(error, "error")}
<form method="post" action="{ui.e(action)}" class="card">
  {ui.csrf_field(session)}
  {ui.field("Name", "display_name", val("display_name"), required=True)}
  <div class="grid two">
    {ui.field("Age (years)", "age", val("age"), type="number", min=0, max=120,
              hint="Stored as an approximate birth year. Used only to estimate targets.")}
    {ui.select_field("Sex", "sex", [("", "Not specified")] + SEX_OPTIONS, val("sex"),
                     hint="Used by the energy equation; you can skip it.")}
    {ui.field("Height (cm)", "height_cm", val("height_cm"), type="number", step="0.1", min=50, max=250)}
    {ui.field("Weight (kg)", "weight_kg", val("weight_kg"), type="number", step="0.1", min=20, max=400)}
    {ui.field("Goal weight (kg)", "goal_weight_kg", val("goal_weight_kg"), type="number", step="0.1", min=20, max=400)}
    {ui.field("Exercise days per week", "exercise_days_per_week", val("exercise_days_per_week"),
              type="number", min=0, max=14)}
    {ui.select_field("Activity level", "activity_level", ACTIVITY_OPTIONS, val("activity_level", "moderate"))}
    {ui.select_field("Goal", "goal", GOAL_OPTIONS, val("goal", "general_health"))}
  </div>
  {ui.select_field("Dietary preference", "dietary_preference", DIET_OPTIONS, diet,
                   hint="Foods less strict than this are filtered out of plans.")}
  {ui.checkbox_group("allergens", [(a, ui.ALLERGEN_LABEL[a]) for a in profile_service.ALLERGENS], allergies,
                     legend="Allergies (hard restrictions)",
                     hint="Allergy matching is a hard filter. Foods without reviewed allergen data are excluded for safety.")}
  {ui.textarea("Health notes (optional)", "health_notes", val("health_notes"),
               hint="Kept with your account. Diet Mixer does not prescribe therapeutic diets.")}
  <hr class="rule">
  {ui.select_field("Targets", "target_mode",
                   [("auto", "Estimate for me"), ("manual", "Let me set or override targets")],
                   target_mode, hint="Estimates are planning numbers, not medical advice.")}
  <div class="grid two">
    {ui.field("Energy target (kcal)", "target_energy", override_values.get("energy_target_kcal"),
              type="number", step="1", hint="Leave blank to use the estimate.")}
    {ui.field("Protein target (g)", "target_protein", override_values.get("protein_target_g"),
              type="number", step="0.1")}
    {ui.field("Fat target (g)", "target_fat", override_values.get("fat_target_g"),
              type="number", step="0.1")}
    {ui.field("Carbohydrate target (g)", "target_carbs", override_values.get("carbs_target_g"),
              type="number", step="0.1")}
    {ui.field("Fibre target (g)", "target_fibre", override_values.get("fibre_target_g"),
              type="number", step="0.1")}
  </div>
  <div class="form-actions">
    {ui.button("Save person")}
    <a class="btn btn-ghost" href="/people">Cancel</a>
  </div>
</form>"""
    return ui.layout(title, content, session, active="people", notice=notice)


def _target_rows(profile) -> str:
    rows = [
        ("Energy", profile.get("energy_target_kcal"), "kcal"),
        ("Protein", profile.get("protein_target_g"), "g"),
        ("Fat", profile.get("fat_target_g"), "g"),
        ("Carbohydrate", profile.get("carbs_target_g"), "g"),
        ("Fibre", profile.get("fibre_target_g"), "g"),
    ]
    return "".join(
        f'<div class="stat"><div class="value">{ui.fmt(value, 0 if unit == "kcal" else 1)}</div>'
        f'<div class="label">{ui.e(label)} ({ui.e(unit)})</div></div>'
        for label, value, unit in rows
    )


def person_detail(session, profile, all_foods, disliked, notice=None) -> str:
    settings = profile.get("settings") or {}
    structure = settings.get("meal_structure") or profile_service.default_meal_structure()
    shares = {slot["category"]: round(slot["share"] * 100, 1) for slot in structure}
    applies = settings.get("uncertainty_applies_to") or ["estimated"]
    health = ""
    if profile.get("health_notes") or profile.get("needs_clinical_guidance"):
        health = ui.notice_block(
            "Health notes: " + (profile.get("health_notes") or "") +
            " Diet Mixer gives general planning estimates only; please follow qualified medical or dietetic guidance.",
            "warn")
    allergies = ", ".join(ui.ALLERGEN_LABEL.get(a, a) for a in profile.get("allergens") or []) or "None listed"
    disliked_rows = "".join(
        f"""<div class="row between">
          <span>{ui.e(f['name'])}</span>
          <form method="post" action="/people/{ui.e(profile['id'])}/dislike/{ui.e(f['id'])}" class="inline">
            {ui.csrf_field(session)}<button class="btn btn-quiet btn-small" type="submit">Remove</button>
          </form>
        </div>"""
        for f in disliked
    ) or '<p class="muted small">No foods excluded yet.</p>'
    food_options = [("", "Choose a food…")] + [(f["id"], f["name"]) for f in all_foods]
    content = f"""
{ui.page_header(profile["display_name"], "Targets and planning settings for this person.", f'''
  <a class="btn btn-ghost" href="/people/{ui.e(profile['id'])}/edit">Edit profile</a>
  <form method="post" action="/people/{ui.e(profile['id'])}/default" class="inline">{ui.csrf_field(session)}<button class="btn btn-ghost btn-small" type="submit">Make default</button></form>
  <a class="btn btn-primary" href="/plans/new?person={ui.e(profile['id'])}">Plan for {ui.e(profile['display_name'])}</a>''')}
{health}
<section class="grid three">{_target_rows(profile)}</section>
<section class="card mt">
  <h2>Where these targets come from</h2>
  <p class="small muted">{ui.e(profile.get("target_explanation") or "Add age, height and weight to estimate targets.")}</p>
  <p class="nutrition-line">BMR {ui.fmt(profile.get("bmr_kcal"))} kcal · TDEE {ui.fmt(profile.get("tdee_kcal"))} kcal · mode {ui.e(profile.get("target_mode"))}</p>
</section>
<section class="card">
  <h2>Planning settings</h2>
  <form method="post" action="/people/{ui.e(profile['id'])}/settings">
    {ui.csrf_field(session)}
    <div class="grid two">
      {ui.field("Calorie uncertainty allowance (%)", "calorie_uncertainty_allowance",
                round((settings.get("calorie_uncertainty_allowance") or 0.2) * 100, 1), type="number",
                step="1", min=0, max=100,
                hint="Applied only inside planning for uncertain foods. Displayed estimates never change.")}
      {ui.select_field("Variety", "variety_preference",
                       [("low", "Low - repeat familiar foods"), ("balanced", "Balanced"), ("high", "High - maximise variety")],
                       settings.get("variety_preference", "balanced"))}
      {ui.field("Breakfast share (%)", "share_breakfast", shares.get("breakfast", 0), type="number", step="1", min=0, max=100)}
      {ui.field("Lunch share (%)", "share_lunch", shares.get("lunch", 0), type="number", step="1", min=0, max=100)}
      {ui.field("Dinner share (%)", "share_dinner", shares.get("dinner", 0), type="number", step="1", min=0, max=100)}
      {ui.field("Snacks share (%)", "share_snacks", shares.get("snacks", 0), type="number", step="1", min=0, max=100)}
      {ui.field("Avoid repeats for (days)", "avoid_repeats_days", settings.get("avoid_repeats_days", 2), type="number", min=0, max=7)}
    </div>
    {ui.checkbox_group("uncertainty_applies_to",
                       [("estimated", "Apply allowance to estimated foods (recommended)"),
                        ("calculated", "Also apply to calculated foods")],
                       applies, legend="Uncertainty applies to")}
    <div class="form-actions">{ui.button("Save settings")}</div>
  </form>
</section>
<section class="card">
  <h2>Food exclusions</h2>
  <p class="small muted">Allergies ({ui.e(allergies)}) are hard filters. You can also exclude foods this person dislikes.</p>
  {disliked_rows}
  <form method="post" action="/people/{ui.e(profile['id'])}/dislike" class="row mt">
    {ui.csrf_field(session)}
    <div class="field" style="flex:1;margin:0"><label for="food_id">Exclude a food</label>
      <select name="food_id" id="food_id">{''.join(f'<option value="{ui.e(v)}">{ui.e(t)}</option>' for v, t in food_options)}</select></div>
    {ui.button("Toggle", "ghost")}
  </form>
</section>
<section class="card">
  <h2>Danger zone</h2>
  <p class="small muted">Deleting this person also deletes their meal plans. This cannot be undone.</p>
  <form method="post" action="/people/{ui.e(profile['id'])}/delete" data-confirm="Delete {ui.e(profile['display_name'])} and all their plans?">
    {ui.csrf_field(session)}
    {ui.button("Delete person", "danger")}
  </form>
</section>"""
    return ui.layout(profile["display_name"], content, session, active="people", notice=notice)
