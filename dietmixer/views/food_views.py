"""Food library, add-food review, and nutrition provenance pages."""

from .. import ui

CATEGORY_OPTIONS = [("breakfast", "Breakfast"), ("lunch", "Lunch"),
                    ("dinner", "Dinner"), ("snacks", "Snacks")]
PREP_TYPE_OPTIONS = [("homemade", "Homemade"), ("restaurant", "Restaurant"),
                     ("packaged", "Packaged"), ("other", "Other / unknown")]
PREP_STATE_OPTIONS = [(s, s.replace("_", " ").capitalize()) for s in (
    "raw", "cooked", "boiled", "steamed", "fried", "grilled", "roasted", "baked",
    "prepared", "other")]
DIETARY_OPTIONS = [("vegan", "Vegan"), ("vegetarian", "Vegetarian"),
                   ("ovo_vegetarian", "Egg-inclusive vegetarian"),
                   ("non_vegetarian", "Non-vegetarian")]
TAG_OPTIONS = [("high_protein", "High protein"), ("high_fibre", "High fibre"),
               ("quick_prep", "Quick prep"), ("meal_prep_friendly", "Meal-prep friendly"),
               ("comfort_food", "Comfort food"), ("restaurant", "Restaurant"),
               ("packaged", "Packaged"), ("homemade", "Homemade")]
CONFIDENCE_OPTIONS = [("estimated", "Estimated - generic match or AI-assisted"),
                      ("calculated", "Calculated - from a documented recipe"),
                      ("verified", "Verified - official label or analytical source")]


def _food_meta(food) -> str:
    bits = []
    for category in food.get("categories") or []:
        bits.append(f'<span class="pill">{ui.e(ui.CATEGORY_LABEL.get(category, category))}</span>')
    bits.append(f'<span class="pill">{ui.e(ui.DIETARY_LABEL.get(food.get("dietary_type"), food.get("dietary_type")))}</span>')
    for tag in food.get("tags") or []:
        bits.append(f'<span class="pill">{ui.e(tag.replace("_", " "))}</span>')
    if food.get("favourite"):
        bits.append('<span class="pill">Favourite</span>')
    return "".join(bits)


def foods_list(session, foods, filters, notice=None) -> str:
    rows = []
    for food in foods:
        kcal = food.get("calories_per_100g")
        plannable = ('<span class="badge badge-verified">Ready to plan</span>'
                     if food.get("plannable") else
                     '<span class="badge badge-unknown">Nutrition not approved</span>')
        rows.append(f"""
<div class="food-row">
  <div>
    <a class="food-link" href="/foods/{ui.e(food['id'])}">{ui.e(food['name'])}</a>
    <div class="meta">{_food_meta(food)}</div>
    <div class="nutrition-line">{ui.fmt(kcal)} kcal / 100 g · {ui.e(food.get('source_name') or 'No source yet')}</div>
  </div>
  <div class="stack" style="align-items:flex-end">
    {ui.confidence_badge(food.get('confidence'))}
    {plannable}
  </div>
</div>""")
    dietary_select = ui.select_field("Dietary type", "dietary",
                                     [("", "Any")] + DIETARY_OPTIONS, filters.get("dietary"))
    category_select = ui.select_field("Meal", "category",
                                      [("", "Any")] + CATEGORY_OPTIONS, filters.get("category"))
    content = f"""
{ui.page_header("Foods", "The prepared foods your household actually eats.",
                '<a class="btn btn-primary" href="/foods/add">Add food</a>')}
<form method="get" action="/foods" class="card">
  <div class="grid two">
    {ui.field("Search", "q", filters.get("q"), type="search", placeholder="poha, paneer, dosa…")}
    {category_select}
    {dietary_select}
    <div class="field"><label>&nbsp;</label><label class="check"><input type="checkbox" name="favourite" value="1" {'checked' if filters.get('favourite') else ''}> Favourites only</label></div>
  </div>
  <div class="form-actions">{ui.button("Filter", "ghost")} <a class="btn btn-quiet" href="/foods">Clear</a></div>
</form>
<div class="card">{''.join(rows) if rows else '<p class="muted">Your library is empty. Add the foods you actually eat.</p>'}</div>"""
    return ui.layout("Foods", content, session, active="foods", notice=notice)


def add_food(session, notice=None, pending_count=0) -> str:
    pending = ""
    if pending_count:
        pending = (f'<div class="notice notice-info">{pending_count} food candidate(s) waiting for review. '
                   f'<a href="/foods/review">Continue review</a></div>')
    content = f"""
{ui.page_header("Add food", "Type or speak the foods you eat. Each one is reviewed separately.")}
{pending}
<div class="card">
  <form method="post" action="/foods/add">
    {ui.csrf_field(session)}
    <div class="field">
      <label for="food-text">What did you eat or cook?</label>
      <textarea id="food-text" name="food_text" rows="4" placeholder="vegetable poha, paneer bhurji and masala dosa"></textarea>
      <p class="hint">Separate foods with commas, “and”, or new lines. You can add several at once.</p>
    </div>
    <div class="row">
      <button class="btn btn-ghost voice-btn" type="button" data-voice-for="food-text">Speak instead</button>
      {ui.button("Find foods")}
    </div>
  </form>
</div>
<div class="card">
  <h2>How nutrition is handled</h2>
  <p class="small muted">We match your food against the bundled reference library and show the source.
  You can edit every value before approving. Blank means unknown - never zero. AI is optional and
  never writes nutrition without your approval.</p>
</div>"""
    return ui.layout("Add food", content, session, active="foods", notice=notice)


def _num(form, key):
    value = form.get(key)
    return "" if value is None else value


def review_page(session, candidate, matches, sources, selected_match=None,
                duplicate=None, error=None, notice=None) -> str:
    parsed = candidate["parsed"]
    match_cards = []
    for match in matches:
        selected = selected_match and selected_match.get("reference_id") == match["reference_id"]
        servings = ", ".join(f"1 {s['name']} ≈ {ui.fmt(s['grams'])} g"
                             for s in match.get("servings") or []) or "No serving presets"
        match_cards.append(f"""
<div class="match{' selected' if selected else ''}">
  <div class="row between">
    <div><strong>{ui.e(match['name'])}</strong> <span class="small muted">({int(match['match_score'] * 100)}% name match)</span></div>
    {ui.confidence_badge(match['confidence'])}
  </div>
  <div class="nutrition-line">
    {ui.fmt(match['calories_per_100g'])} kcal · P {ui.fmt(match['protein_g_per_100g'], 1)} ·
    C {ui.fmt(match['carbs_g_per_100g'], 1)} · F {ui.fmt(match['fat_g_per_100g'], 1)} ·
    Fibre {ui.fmt(match['fibre_g_per_100g'], 1)} per 100 g
  </div>
  <div class="nutrition-line">{ui.e(match.get('source_name') or 'Unknown source')} · {ui.e(match.get('preparation_state') or 'state unknown')} · {ui.e(servings)}</div>
  <div class="row mt">
    <a class="btn btn-ghost btn-small" href="/foods/review?candidate={ui.e(candidate['id'])}&match={ui.e(match['reference_id'])}">Use this match</a>
  </div>
</div>""")
    if not match_cards:
        match_cards.append('<p class="muted">No reliable match in the reference library. Enter values manually, or save a clearly labelled estimate.</p>')
    selected = selected_match or {}
    source_options = [(s["id"], f"{s['source_name']} ({s['source_type']})") for s in sources]
    prefill = {
        "name": selected.get("name") or parsed.get("name") or "",
        "description": parsed.get("description") or "",
        "cuisine": selected.get("cuisine") or "",
        "dietary_type": selected.get("dietary_type") or "vegetarian",
        "preparation_type": selected.get("preparation_type") or "homemade",
        "preparation_state": selected.get("preparation_state") or "prepared",
        "categories": selected.get("categories") or [],
        "calories": selected.get("calories_per_100g"),
        "protein": selected.get("protein_g_per_100g"),
        "carbs": selected.get("carbs_g_per_100g"),
        "fat": selected.get("fat_g_per_100g"),
        "fibre": selected.get("fibre_g_per_100g"),
        "source_id": selected.get("source_id") or (source_options[0][0] if source_options else ""),
        "confidence": selected.get("confidence") or "estimated",
        "serving_grams": selected.get("default_serving_grams") or "",
        "serving_name": (selected.get("servings") or [{"name": "bowl"}])[0].get("name") if selected.get("servings") else "bowl",
    }
    duplicate_html = ""
    if duplicate:
        duplicate_html = ui.notice_block(
            f"Heads up: “{duplicate['name']}” already exists in your library. "
            "Saving this will create a second entry.", "warn")
    match_param = "manual" if selected_match is None else selected_match.get("reference_id")
    content = f"""
{ui.page_header(f"Review: {parsed.get('name')}", "Check the identity and nutrition, then approve.",
                '<a class="btn btn-ghost btn-small" href="/foods/review">Next pending food</a>')}
{ui.notice_block(error, "error")}
{duplicate_html}
<div class="card">
  <p class="small muted">You typed: “{ui.e(candidate['raw_input'])}”{(" · " + ui.e(parsed.get('note'))) if parsed.get('note') else ""}</p>
  <h2>Possible matches</h2>
  {''.join(match_cards)}
  <a class="btn btn-quiet" href="/foods/review?candidate={ui.e(candidate['id'])}&match=manual">Enter values manually</a>
</div>
<form method="post" action="/foods/candidates/{ui.e(candidate['id'])}/approve" class="card">
  {ui.csrf_field(session)}
  <input type="hidden" name="match" value="{ui.e(match_param or 'manual')}">
  <h2>Food details</h2>
  <div class="grid two">
    {ui.field("Food name", "name", prefill['name'], required=True)}
    {ui.field("Cuisine", "cuisine", prefill['cuisine'], placeholder="Indian")}
    {ui.select_field("Dietary type", "dietary_type", DIETARY_OPTIONS, prefill['dietary_type'])}
    {ui.select_field("Preparation type", "preparation_type", PREP_TYPE_OPTIONS, prefill['preparation_type'])}
    {ui.select_field("Preparation state", "preparation_state", PREP_STATE_OPTIONS, prefill['preparation_state'])}
    {ui.field("Default serving (g)", "default_serving_grams", prefill['serving_grams'], type="number", step="1", min=1)}
  </div>
  {ui.textarea("Description (optional)", "description", prefill['description'])}
  {ui.checkbox_group("categories", CATEGORY_OPTIONS, prefill['categories'], legend="Meal categories")}
  {ui.checkbox_group("tags", TAG_OPTIONS, [], legend="Tags (optional)")}

  <h2 class="mt">Nutrition per 100 g edible portion</h2>
  <p class="hint">Blank = unknown, not zero. Values scale by grams when planning.</p>
  <div class="grid two">
    {ui.field("Calories (kcal)", "calories", prefill['calories'], type="number", step="0.1", min=0)}
    {ui.field("Protein (g)", "protein", prefill['protein'], type="number", step="0.1", min=0)}
    {ui.field("Carbohydrate (g)", "carbs", prefill['carbs'], type="number", step="0.1", min=0)}
    {ui.field("Fat (g)", "fat", prefill['fat'], type="number", step="0.1", min=0)}
    {ui.field("Fibre (g)", "fibre", prefill['fibre'], type="number", step="0.1", min=0)}
    {ui.field("Saturated fat (g)", "saturated_fat", "", type="number", step="0.1", min=0)}
    {ui.field("Sugar (g)", "sugar", "", type="number", step="0.1", min=0)}
    {ui.field("Sodium (mg)", "sodium", "", type="number", step="1", min=0)}
  </div>
  <div class="grid two">
    {ui.select_field("Source", "source_id", source_options, prefill['source_id'],
                     hint="Where these values came from. Required for a verified label.")}
    {ui.select_field("Confidence", "confidence", CONFIDENCE_OPTIONS, prefill['confidence'])}
    {ui.field("Serving name", "serving_name", prefill['serving_name'], placeholder="bowl")}
    {ui.field("Serving weight (g)", "serving_grams", prefill['serving_grams'], type="number", step="1", min=1)}
  </div>

  <h2 class="mt">Allergens</h2>
  {ui.checkbox_group("allergens", [(a, ui.ALLERGEN_LABEL[a]) for a in (
      "milk", "egg", "peanut", "tree_nut", "wheat_gluten", "soy", "fish", "shellfish",
      "sesame", "mustard", "sulphite", "other")], [], legend="Contains")}
  <label class="check"><input type="checkbox" name="allergens_reviewed" value="1"> I have reviewed the allergen list (unknown is not “safe”)</label>
  <div class="form-actions">
    {ui.button("Approve & save food")}
    <button class="btn btn-ghost" type="submit" form="skip-form">Skip this food</button>
  </div>
</form>
<form id="skip-form" method="post" action="/foods/candidates/{ui.e(candidate['id'])}/skip">
  {ui.csrf_field(session)}
</form>"""
    return ui.layout("Review food", content, session, active="foods", notice=notice)


def _nutrition_fields(nutrition) -> dict:
    n = nutrition or {}
    return {
        "calories": n.get("calories_per_100g"),
        "protein": n.get("protein_g_per_100g"),
        "carbs": n.get("carbs_g_per_100g"),
        "fat": n.get("fat_g_per_100g"),
        "fibre": n.get("fibre_g_per_100g"),
        "saturated_fat": n.get("saturated_fat_g_per_100g"),
        "sugar": n.get("sugar_g_per_100g"),
        "sodium": n.get("sodium_mg_per_100g"),
    }


def food_detail(session, food, revisions, sources, notice=None) -> str:
    nutrition = food.get("nutrition") or {}
    values = _nutrition_fields(nutrition)
    source_line = ui.e(nutrition.get("source_name") or "No source recorded")
    if nutrition.get("source_url"):
        source_line = f'<a href="{ui.e(nutrition["source_url"])}" rel="noopener" target="_blank">{source_line}</a>'
    overrides = nutrition.get("field_overrides") or {}
    override_note = (f'<p class="hint">{len(overrides)} field(s) edited by you. Original source values are preserved.</p>'
                     if overrides else "")
    revision_rows = "".join(
        f"""<tr><td>{ui.e(r['changed_at'])}</td><td>{ui.e(r.get('change_reason') or '')}</td>
        <td class="small">{ui.e(', '.join(f"{k}: {v}" for k, v in (r.get('updated_values') or {}).items()))}</td></tr>"""
        for r in revisions
    ) or '<tr><td colspan="3" class="muted">No revisions yet.</td></tr>'
    servings = "".join(
        f"""<div class="row between"><span>{ui.e(s['serving_name'])} ≈ {ui.fmt(s['estimated_weight_grams'])} g</span>
        <form method="post" action="/foods/{ui.e(food['id'])}/servings/{ui.e(s['id'])}/delete" class="inline">
          {ui.csrf_field(session)}<button class="btn btn-quiet btn-small" type="submit">Remove</button></form></div>"""
        for s in food.get("servings") or []) or '<p class="muted small">No serving presets yet.</p>'
    ingredients = "".join(
        f"""<div class="row between"><span>{ui.e(i['ingredient_name'])} {ui.e(i['quantity'] or '')} {ui.e(i['unit'] or '')}</span>
        <form method="post" action="/foods/{ui.e(food['id'])}/ingredients/{ui.e(i['id'])}/delete" class="inline">
          {ui.csrf_field(session)}<button class="btn btn-quiet btn-small" type="submit">Remove</button></form></div>"""
        for i in food.get("ingredients") or []) or '<p class="muted small">No ingredients recorded. Ingredients are optional.</p>'
    source_options = [(s["id"], s["source_name"]) for s in sources]
    plannable = food.get("plannable")
    content = f"""
{ui.page_header(food['name'],
                ' · '.join(x for x in [
                    ", ".join(ui.CATEGORY_LABEL.get(c, c) for c in food.get('categories') or []),
                    ui.DIETARY_LABEL.get(food.get('dietary_type'), ''),
                    (food.get('preparation_type') or '').capitalize(),
                ] if x),
                '<a class="btn btn-ghost" href="/foods">Back to foods</a>')}
<div class="row" style="margin-bottom:1rem">
  {ui.confidence_badge(nutrition.get('confidence'))}
  {'<span class="badge badge-verified">Approved for planning</span>' if plannable else '<span class="badge badge-unknown">Not plannable yet</span>'}
  {''.join(ui.allergen_badge(a) for a in food.get('allergens') or [])}
  {'' if food.get('allergens_reviewed') else '<span class="pill pill-warn">Allergens not reviewed</span>'}
</div>
<section class="card">
  <div class="row between"><h2>Nutrition (per 100 g)</h2>{ui.confidence_badge(nutrition.get('confidence'))}</div>
  <div class="summary-bar">
    <span class="kcal">{ui.fmt(values['calories'])} kcal</span>
    <span>P {ui.fmt(values['protein'], 1)} g</span><span>C {ui.fmt(values['carbs'], 1)} g</span>
    <span>F {ui.fmt(values['fat'], 1)} g</span><span>Fibre {ui.fmt(values['fibre'], 1)} g</span>
  </div>
  <p class="small muted">Source: {source_line} · Basis: {ui.e(nutrition.get('serving_basis') or '100 g edible portion')} ·
     State: {ui.e(nutrition.get('source_prep_state') or food.get('preparation_state'))} ·
     Status: {ui.e(nutrition.get('data_status') or 'none')}</p>
  {override_note}
  <details>
    <summary>Edit values</summary>
    <form method="post" action="/foods/{ui.e(food['id'])}/nutrition">
      {ui.csrf_field(session)}
      <div class="grid two">
        {ui.field("Calories (kcal)", "calories", values['calories'], type="number", step="0.1", min=0)}
        {ui.field("Protein (g)", "protein", values['protein'], type="number", step="0.1", min=0)}
        {ui.field("Carbohydrate (g)", "carbs", values['carbs'], type="number", step="0.1", min=0)}
        {ui.field("Fat (g)", "fat", values['fat'], type="number", step="0.1", min=0)}
        {ui.field("Fibre (g)", "fibre", values['fibre'], type="number", step="0.1", min=0)}
        {ui.field("Saturated fat (g)", "saturated_fat", values['saturated_fat'], type="number", step="0.1", min=0)}
        {ui.field("Sugar (g)", "sugar", values['sugar'], type="number", step="0.1", min=0)}
        {ui.field("Sodium (mg)", "sodium", values['sodium'], type="number", step="1", min=0)}
      </div>
      {ui.field("Why are you changing it?", "reason", "", hint="Recorded in the revision history.")}
      {ui.button("Save nutrition changes", "ghost")}
    </form>
  </details>
</section>
<section class="card">
  <h2>Food details</h2>
  <form method="post" action="/foods/{ui.e(food['id'])}/edit">
    {ui.csrf_field(session)}
    <div class="grid two">
      {ui.field("Name", "name", food['name'], required=True)}
      {ui.field("Cuisine", "cuisine", food.get('cuisine'))}
      {ui.select_field("Dietary type", "dietary_type", DIETARY_OPTIONS, food.get('dietary_type'))}
      {ui.select_field("Preparation type", "preparation_type", PREP_TYPE_OPTIONS, food.get('preparation_type'))}
      {ui.select_field("Preparation state", "preparation_state", PREP_STATE_OPTIONS, food.get('preparation_state'))}
      {ui.field("Default serving (g)", "default_serving_grams", food.get('default_serving_grams'), type="number", step="1", min=1)}
      {ui.field("Brand / restaurant", "brand_or_restaurant", food.get('brand_or_restaurant'))}
    </div>
    {ui.checkbox_group("categories", CATEGORY_OPTIONS, food.get('categories'), legend="Meal categories")}
    {ui.checkbox_group("tags", TAG_OPTIONS, food.get('tags'), legend="Tags")}
    {ui.checkbox_group("allergens", [(a, ui.ALLERGEN_LABEL[a]) for a in (
        "milk", "egg", "peanut", "tree_nut", "wheat_gluten", "soy", "fish", "shellfish",
        "sesame", "mustard", "sulphite", "other")], food.get('allergens'), legend="Contains")}
    <label class="check"><input type="checkbox" name="allergens_reviewed" value="1" {'checked' if food.get('allergens_reviewed') else ''}> Allergen list reviewed</label>
    <label class="check"><input type="checkbox" name="favourite" value="1" {'checked' if food.get('favourite') else ''}> Favourite</label>
    <div class="form-actions">{ui.button("Save details", "ghost")}</div>
  </form>
</section>
<div class="grid two">
  <section class="card">
    <h2>Serving presets</h2>
    {servings}
    <form method="post" action="/foods/{ui.e(food['id'])}/servings" class="row mt">
      {ui.csrf_field(session)}
      <div class="field" style="margin:0"><label for="serving_name">Name</label><input id="serving_name" name="serving_name" placeholder="bowl"></div>
      <div class="field" style="margin:0"><label for="serving_grams">Grams</label><input id="serving_grams" name="serving_grams" type="number" step="1" min="1"></div>
      {ui.button("Add", "ghost")}
    </form>
  </section>
  <section class="card">
    <h2>Ingredients (optional)</h2>
    {ingredients}
    <form method="post" action="/foods/{ui.e(food['id'])}/ingredients" class="row mt">
      {ui.csrf_field(session)}
      <div class="field" style="margin:0"><label for="ingredient_name">Ingredient</label><input id="ingredient_name" name="ingredient_name"></div>
      <div class="field" style="margin:0"><label for="quantity">Qty</label><input id="quantity" name="quantity" type="number" step="0.1"></div>
      <div class="field" style="margin:0"><label for="unit">Unit</label><input id="unit" name="unit" placeholder="g"></div>
      {ui.button("Add", "ghost")}
    </form>
  </section>
</div>
<section class="card">
  <h2>Revision history</h2>
  <div class="table-wrap"><table><thead><tr><th>When</th><th>Reason</th><th>Change</th></tr></thead>
  <tbody>{revision_rows}</tbody></table></div>
</section>
<section class="card">
  <h2>Archive</h2>
  <p class="small muted">Archived foods stay in existing plans but cannot be used in new ones.</p>
  <form method="post" action="/foods/{ui.e(food['id'])}/archive">
    {ui.csrf_field(session)}
    {ui.button("Unarchive" if food.get('is_archived') else "Archive food", "ghost")}
  </form>
</section>"""
    return ui.layout(food['name'], content, session, active="foods", notice=notice)
