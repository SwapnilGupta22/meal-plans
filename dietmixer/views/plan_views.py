"""Meal plan overview, meal detail, replacement and grocery pages."""

from .. import ui


def _day_label(iso_date: str) -> str:
    import datetime as dt
    try:
        d = dt.date.fromisoformat(iso_date)
        return d.strftime("%a %d %b")
    except ValueError:
        return iso_date


def _totals_bar(totals, targets=None, conservative=True) -> str:
    parts = [f'<span class="kcal">{ui.kcal_text(totals)}</span>',
             f'<span>P {ui.fmt(totals.get("protein"), 1)} g</span>',
             f'<span>C {ui.fmt(totals.get("carbs"), 1)} g</span>',
             f'<span>F {ui.fmt(totals.get("fat"), 1)} g</span>',
             f'<span>Fibre {ui.fmt(totals.get("fibre"), 1)} g</span>']
    if conservative and totals.get("conservative_calories") is not None:
        parts.append(f'<span class="muted small">planning buffer: '
                     f'{ui.fmt(totals.get("uplift_calories"))} kcal → '
                     f'{ui.fmt(totals.get("conservative_calories"))} kcal conservative</span>')
    if totals.get("missing"):
        parts.append(f'<span class="pill pill-warn">{ui.e(", ".join(totals["missing"]))} unknown</span>')
    return f'<div class="summary-bar">{"".join(parts)}</div>'


def plans_list(session, plans, notice=None) -> str:
    cards = "".join(
        f"""<article class="card">
          <div class="row between">
            <div>
              <a class="food-link" href="/plans/{ui.e(p['id'])}"><strong>{ui.e(p['name'])}</strong></a>
              <div class="nutrition-line">{ui.e(p['profile_name'])} · {ui.e(p['duration_days'])} days from {ui.e(p['start_date'])} · {ui.e(p['meal_count'])} meals</div>
            </div>
            <div class="row"><span class="pill">{ui.e(p['status'])}</span>
              <a class="btn btn-ghost btn-small" href="/plans/{ui.e(p['id'])}">Open</a></div>
          </div>
        </article>"""
        for p in plans)
    content = f"""
{ui.page_header("Meal plans", "Flexible plans built from your library.",
                '<a class="btn btn-primary" href="/plans/new">New plan</a>')}
{cards if cards else ui.empty_state("No plans yet",
   "Create a plan after adding a person and a few foods with approved nutrition.",
   '<a class="btn btn-primary" href="/plans/new">Generate a plan</a>')}"""
    return ui.layout("Meal plans", content, session, active="plan", notice=notice)


def new_plan(session, profiles, preselected=None, notice=None, error=None) -> str:
    if not profiles:
        content = (ui.page_header("New plan") +
                   ui.empty_state("Add a person first",
                                  "A plan belongs to one person, because portions depend on their targets.",
                                  '<a class="btn btn-primary" href="/people/new">Add person</a>'))
    else:
        options = [(p["id"], f"{p['display_name']} - {ui.fmt(p.get('energy_target_kcal'))} kcal target")
                   for p in profiles]
        selected = preselected or next((p["id"] for p in profiles if p.get("is_default")), profiles[0]["id"])
        content = f"""
{ui.page_header("New plan", "Choose who it is for and how many days to plan.")}
{ui.notice_block(error, "error")}
<form method="post" action="/plans/new" class="card">
  {ui.csrf_field(session)}
  {ui.select_field("Person", "person_profile_id", options, selected)}
  <div class="grid two">
    {ui.field("Start date", "start_date", "", type="date")}
    {ui.field("Plan name (optional)", "name", "", placeholder="Week of 8 Dec")}
  </div>
  {ui.select_field("How many days?", "duration_days",
                   [("3", "3 days"), ("5", "5 days"), ("7", "7 days")], "3")}
  <p class="small muted">Meal structure, variety and the calorie uncertainty allowance come from the person's planning settings.</p>
  <div class="form-actions">{ui.button("Generate plan")}</div>
</form>"""
    return ui.layout("New plan", content, session, active="plan", notice=notice)


def plan_detail(session, plan, notice=None) -> str:
    targets = plan["targets"]
    actions = []
    if plan["status"] == "draft":
        actions.append(f'<form method="post" action="/plans/{ui.e(plan["id"])}/status" class="inline">{ui.csrf_field(session)}<input type="hidden" name="status" value="active"><button class="btn btn-primary btn-small" type="submit">Accept plan</button></form>')
    actions.append(f'<a class="btn btn-ghost btn-small" href="/plans/{ui.e(plan["id"])}/grocery">Grocery list</a>')
    actions.append(f'<form method="post" action="/plans/{ui.e(plan["id"])}/status" class="inline">{ui.csrf_field(session)}<input type="hidden" name="status" value="archived"><button class="btn btn-ghost btn-small" type="submit">Archive</button></form>')
    days_html = []
    for day in plan["days"]:
        meals_html = []
        for meal in day["meals"]:
            food_rows = "".join(
                f"""<div class="meal-food">
                  <div><span class="food-name">{ui.e(f['food_name_snapshot'])}</span>
                    <span class="nutrition-line"> · {ui.fmt(f['nutrition'].get('calories'))} kcal/100 g</span></div>
                  <div class="grams">{ui.fmt(f['quantity_grams'])} g{f'<span class="nutrition-line"> · {ui.e(f["serving_equivalent"])}</span>' if f.get('serving_equivalent') else ''}</div>
                </div>"""
                for f in meal["foods"])
            meals_html.append(f"""
<div class="meal">
  <div class="meal-head"><span class="cat">{ui.e(ui.CATEGORY_LABEL.get(meal['meal_category'], meal['meal_category']))}</span>
    <span class="nutrition-line">{ui.kcal_text(meal['totals'])} · P {ui.fmt(meal['totals'].get('protein'), 1)} g</span></div>
  {food_rows}
  <div class="meal-actions">
    <a class="btn btn-ghost btn-small" href="/plans/{ui.e(plan['id'])}/meals/{ui.e(meal['id'])}">Adjust or replace</a>
  </div>
</div>""")
        notes_html = "".join(f'<span class="pill">{ui.e(n)}</span>' for n in day["notes"])
        days_html.append(f"""
<section class="card" id="day-{ui.e(day['date'])}">
  <div class="row between"><h2>{ui.e(_day_label(day['date']))}</h2>
    <span class="small muted">target {ui.fmt(targets.get('energy'))} kcal · {ui.fmt(targets.get('protein'))} g protein</span></div>
  {_totals_bar(day['totals'], targets)}
  <div class="chips" style="margin-bottom:.7rem">{notes_html}</div>
  {''.join(meals_html)}
</section>""")
    content = f"""
{ui.page_header(plan['name'],
                f"{ui.e(plan['profile_name'])} · {ui.e(plan['start_date'])} · {ui.e(plan['duration_days'])} days · revision {ui.e(plan['current_plan_revision'])}",
                ''.join(actions))}
<div class="card tight">
  <p class="small muted mb0">Calories shown are estimates. The <strong>planning buffer</strong> is a conservative
  assumption used to build the plan - it is not a claim that the meal contains that many calories.
  The saved food values are never inflated.</p>
</div>
<details class="card tight">
  <summary>Rename this plan</summary>
  <form method="post" action="/plans/{ui.e(plan['id'])}/rename" class="row">
    {ui.csrf_field(session)}
    <div class="field" style="flex:1;margin:0">
      <label for="plan-name">Plan name</label>
      <input id="plan-name" name="name" value="{ui.e(plan['name'])}" maxlength="120">
    </div>
    {ui.button("Rename", "ghost")}
  </form>
</details>
{''.join(days_html)}"""
    return ui.layout(plan['name'], content, session, active="plan", notice=notice)


def meal_detail(session, meal, notice=None, error=None) -> str:
    targets = meal["targets"]
    day = meal.get("day") or {}
    rows = []
    for food in meal["foods"]:
        nutrition = food["nutrition"]
        serving_options = "".join(
            f'<option value="{ui.e(s["grams"])}" data-grams="{ui.e(s["grams"])}">'
            f'1 {ui.e(s["name"])} ≈ {ui.fmt(s["grams"])} g</option>'
            for s in nutrition.get("servings") or []
        )
        serving_select = f"""<div class="field">
  <label for="serving_{ui.e(food['id'])}">Serving preset</label>
  <select id="serving_{ui.e(food['id'])}" data-serving-select="grams_{ui.e(food['id'])}">
    <option value="">Serving preset…</option>{serving_options}
  </select>
</div>"""
        rows.append(f"""
<div class="card tight">
  <div class="row between">
    <div><span class="food-name">{ui.e(food['food_name_snapshot'])}</span>
      <span class="nutrition-line"> · {ui.fmt(nutrition.get('calories'))} kcal/100 g</span>
      {ui.confidence_badge(nutrition.get('confidence'))}</div>
    <span class="grams">{ui.fmt(food['quantity_grams'])} g</span>
  </div>
  <div class="nutrition-line">{f'about {ui.e(food["serving_equivalent"])} · ' if food.get('serving_equivalent') else ''}
    ~{ui.fmt((nutrition.get('calories') or 0) * food['quantity_grams'] / 100)} kcal ·
    P {ui.fmt((nutrition.get('protein') or 0) * food['quantity_grams'] / 100, 1)} g ·
    Fibre {ui.fmt((nutrition.get('fibre') or 0) * food['quantity_grams'] / 100, 1)} g
    {f' · <span class="pill">adjusted by you</span>' if food['portion_status'] == 'user_adjusted' else ''}</div>
  <div class="grid two mt">
    <form method="post" action="/plans/{ui.e(meal['plan_id'])}/meals/{ui.e(meal['id'])}/foods/{ui.e(food['id'])}/adjust">
      {ui.csrf_field(session)}
      {serving_select}
      <div class="row">
        <div class="field" style="flex:1;margin:0">
          <label for="grams_{ui.e(food['id'])}">Portion (g)</label>
          <input id="grams_{ui.e(food['id'])}" name="grams" type="number" min="1" max="3000" step="5" value="{ui.fmt(food['quantity_grams'])}">
        </div>
        {ui.button("Save portion", "ghost")}
      </div>
    </form>
    <div>
      <a class="btn btn-ghost" href="/plans/{ui.e(meal['plan_id'])}/meals/{ui.e(meal['id'])}/foods/{ui.e(food['id'])}/replace">Replace this food</a>
    </div>
  </div>
</div>""")
    day_bar = _totals_bar(day.get("totals") or {}, targets) if day else ""
    day_notes = "".join(f'<span class="pill">{ui.e(n)}</span>' for n in (day.get("notes") or []))
    content = f"""
{ui.page_header(
    f"{ui.CATEGORY_LABEL.get(meal['meal_category'], meal['meal_category'])} · {ui.e(_day_label(meal['meal_date']))}",
    f"{meal['profile_name']} · {ui.e(meal['plan_name'])}",
    f'<a class="btn btn-ghost" href="/plans/{ui.e(meal["plan_id"])}">Back to plan</a>')}
{ui.notice_block(error, "error")}
{_totals_bar(meal['totals'], targets)}
<div class="card tight">
  <div class="row between"><strong>Day so far</strong><span class="small muted">target {ui.fmt(targets.get('energy'))} kcal · {ui.fmt(targets.get('protein'))} g protein</span></div>
  {day_bar}
  <div class="chips">{day_notes}</div>
</div>
{''.join(rows)}
<form method="post" action="/plans/{ui.e(meal['plan_id'])}/meals/{ui.e(meal['id'])}/rebalance" class="mt">
  {ui.csrf_field(session)}
  {ui.button("Rebalance this meal", "ghost")}
  <span class="small muted">Re-solves portions for this meal only. Other meals are untouched.</span>
</form>"""
    return ui.layout("Meal detail", content, session, active="plan", notice=notice)


def replace_view(session, data, notice=None, error=None) -> str:
    current = data["current"]
    nutrition = current["nutrition"]
    cards = []
    for alt in data["alternatives"]:
        deltas = alt["deltas"]
        delta_line = " · ".join(
            f"{'+' if (deltas.get(k) or 0) >= 0 else ''}{ui.fmt(deltas.get(k), 1)} {label}"
            for k, label in (("calories", "kcal"), ("protein", "g protein"), ("fibre", "g fibre"))
            if deltas.get(k) is not None
        )
        cards.append(f"""
<div class="match">
  <div class="row between">
    <strong>{ui.e(alt['food']['name'])}</strong>
    {ui.confidence_badge((alt['food'].get('nutrition') or {}).get('confidence'))}
  </div>
  <div class="nutrition-line">Suggested portion: <strong>{ui.fmt(alt['grams'])} g</strong> · {ui.e(', '.join(ui.CATEGORY_LABEL.get(c, c) for c in alt['food'].get('categories') or []))}</div>
  <div class="nutrition-line">vs current: {ui.e(delta_line or 'similar')}</div>
  <form method="post" action="/plans/{ui.e(data['meal']['meal_plan_id'])}/meals/{ui.e(data['meal']['meal_id'])}/foods/{ui.e(current['id'])}/replace" class="mt">
    {ui.csrf_field(session)}
    <input type="hidden" name="food_item_id" value="{ui.e(alt['food']['id'])}">
    {ui.button("Replace with this", "ghost btn-small")}
  </form>
</div>""")
    content = f"""
{ui.page_header(f"Replace {current['food_name_snapshot']}",
                f"{data['profile_name']} · {ui.e(_day_label(data['meal']['meal_date']))}",
                f'<a class="btn btn-ghost" href="/plans/{ui.e(data["meal"]["meal_plan_id"])}/meals/{ui.e(data["meal"]["meal_id"])}">Cancel</a>')}
{ui.notice_block(error, "error")}
<div class="card">
  <h2>Current</h2>
  <p><strong>{ui.e(current['food_name_snapshot'])}</strong> · {ui.fmt(current['quantity_grams'])} g</p>
  <p class="nutrition-line">~{ui.fmt(nutrition.get('calories'))} kcal/100 g · P {ui.fmt(nutrition.get('protein'), 1)} ·
     C {ui.fmt(nutrition.get('carbs'), 1)} · F {ui.fmt(nutrition.get('fat'), 1)} · Fibre {ui.fmt(nutrition.get('fibre'), 1)}</p>
  <p class="small muted">Replacing keeps every other food in this meal at exactly the same grams. The new portion is chosen to match the removed food's energy, not to claim the foods are interchangeable.</p>
</div>
<h2 class="mt">Alternatives for this person</h2>
{''.join(cards) if cards else '<div class="card"><p class="muted">No suitable alternatives found. Add more foods to your library or review this person\'s filters.</p></div>'}"""
    return ui.layout("Replace food", content, session, active="plan", notice=notice)


def grocery_view(session, plan, items, notice=None) -> str:
    rows = "".join(
        f"""<div class="row between" style="padding:.5rem 0;border-bottom:1px solid var(--line)">
          <div><span style="{'text-decoration:line-through;color:var(--muted)' if item['checked'] else ''}">{ui.e(item['name'])}</span>
          <span class="muted small">{ui.fmt(item['quantity'], 1) if item['quantity'] else ''} {ui.e(item['unit'] or '')}</span></div>
          <form method="post" action="/plans/{ui.e(plan['id'])}/grocery/{ui.e(item['id'])}/toggle" class="inline">
            {ui.csrf_field(session)}<button class="btn btn-quiet btn-small" type="submit">{'Uncheck' if item['checked'] else 'Got it'}</button>
          </form>
        </div>"""
        for item in items)
    content = f"""
{ui.page_header("Grocery list", plan['name'],
                f'<a class="btn btn-ghost" href="/plans/{ui.e(plan["id"])}">Back to plan</a>')}
<div class="card">
  <form method="post" action="/plans/{ui.e(plan['id'])}/grocery/generate">
    {ui.csrf_field(session)}
    {ui.button("Build list from this plan", "ghost")}
  </form>
  <p class="small muted mt">Only foods with optional ingredient data contribute. Foods without ingredients never block planning.</p>
</div>
<div class="card">
  {rows if rows else '<p class="muted">No grocery items yet. Build the list, or add ingredients to your foods first.</p>'}
</div>"""
    return ui.layout("Grocery list", content, session, active="plan", notice=notice)
