"""Welcome, sign-up and sign-in pages."""

from .. import ui


def landing(session=None, notice=None) -> str:
    content = f"""
<section class="hero">
  <h1>Plan meals for the people you cook for.</h1>
  <p>Diet Mixer turns the foods your household already eats into flexible meal plans,
     with portions sized for each person - not one plate for everyone.</p>
  <div class="hero-points">
    <span>Shared food library</span><span>Personal portions</span><span>Honest nutrition</span>
  </div>
  <div class="row">
    <a class="btn btn-primary" href="/signup">Create account</a>
    <a class="btn btn-ghost" href="/login">Sign in</a>
  </div>
</section>
<section class="grid two">
  <div class="card"><h2>Food first</h2><p class="muted">Choose dishes, portions and plans.
    Calories support the decision - they are not the score.</p></div>
  <div class="card"><h2>One library, different people</h2><p class="muted">The same dal and rice can be
    200 g for one person and 350 g for another.</p></div>
  <div class="card"><h2>Honest numbers</h2><p class="muted">Every nutrition profile shows its source and
    whether it is verified, calculated or estimated.</p></div>
  <div class="card"><h2>No diary, no streaks</h2><p class="muted">We plan forward. We do not police what
    you ate.</p></div>
</section>"""
    return ui.layout("Welcome", content, session, active="plan", notice=notice)


def _auth_card(title, body, footer) -> str:
    return f"""<div class="auth-card card">
  <h1>{ui.e(title)}</h1>
  {body}
  <p class="small muted">{footer}</p>
</div>"""


def login(csrf, email="", error=None, notice=None) -> str:
    body = f"""
{ui.notice_block(error, "error")}
<form method="post" action="/login">
  {ui.csrf_field(csrf)}
  {ui.field("Email", "email", email, type="email", required=True, autocomplete="email")}
  {ui.field("Password", "password", type="password", required=True, autocomplete="current-password")}
  <div class="form-actions">{ui.button("Sign in")}</div>
</form>"""
    content = _auth_card("Welcome back", body,
                         'New here? <a href="/signup">Create an account</a>.')
    return ui.layout("Sign in", content, None, active="plan", notice=notice)


def signup(csrf, email="", error=None, notice=None) -> str:
    body = f"""
{ui.notice_block(error, "error")}
<form method="post" action="/signup">
  {ui.csrf_field(csrf)}
  {ui.field("Email", "email", email, type="email", required=True, autocomplete="email")}
  {ui.field("Password", "password", type="password", required=True,
            hint="At least 8 characters.", autocomplete="new-password")}
  {ui.field("Confirm password", "password2", type="password", required=True,
            autocomplete="new-password")}
  <div class="form-actions">{ui.button("Create account")}</div>
</form>"""
    content = _auth_card("Create your account", body,
                         'Already have an account? <a href="/login">Sign in</a>.')
    return ui.layout("Create account", content, None, active="plan", notice=notice)


def dashboard(session, profiles, plans, stats, notice=None) -> str:
    profile_cards = "".join(
        f"""<div class="card tight">
          <div class="profile-row">
            <span class="avatar" style="background:{ui.e(p.get('avatar_color') or '#c94f2d')}" aria-hidden="true">{ui.e((p['display_name'] or '?')[:1].upper())}</span>
            <div class="grow">
              <a class="food-link" href="/people/{ui.e(p['id'])}"><strong>{ui.e(p['display_name'])}</strong></a>
              <div class="nutrition-line">{ui.fmt(p.get('energy_target_kcal'))} kcal target · {ui.fmt(p.get('protein_target_g'))} g protein</div>
            </div>
          </div>
        </div>"""
        for p in profiles
    ) or '<p class="muted">No people yet. <a href="/people/new">Add the first person</a>.</p>'
    plan_cards = "".join(
        f"""<div class="card tight">
          <div class="row between">
            <div><a class="food-link" href="/plans/{ui.e(p['id'])}"><strong>{ui.e(p['name'])}</strong></a>
              <div class="nutrition-line">{ui.e(p['profile_name'])} · {ui.e(p['duration_days'])} days · {ui.e(p['status'])}</div></div>
            <a class="btn btn-ghost btn-small" href="/plans/{ui.e(p['id'])}">Open</a>
          </div>
        </div>"""
        for p in plans[:5]
    ) or '<p class="muted">No plans yet. <a href="/plans/new">Generate one</a>.</p>'
    content = f"""
{ui.page_header("Your household", "Plan from the food you actually eat.")}
<section class="grid three">
  <div class="stat"><div class="value">{ui.e(stats['foods'])}</div><div class="label">foods in your library</div></div>
  <div class="stat"><div class="value">{ui.e(stats['plannable'])}</div><div class="label">ready to plan</div></div>
  <div class="stat"><div class="value">{ui.e(stats['profiles'])}</div><div class="label">people</div></div>
</section>
<div class="grid two mt">
  <section>
    <div class="row between"><h2>People</h2><a class="btn btn-ghost btn-small" href="/people/new">Add person</a></div>
    {profile_cards}
  </section>
  <section>
    <div class="row between"><h2>Recent plans</h2><a class="btn btn-ghost btn-small" href="/plans">All plans</a></div>
    {plan_cards}
    <a class="btn btn-primary mt" href="/plans/new">Generate a plan</a>
  </section>
</div>
<section class="mt">
  <div class="row between"><h2>Your food library</h2><a class="btn btn-ghost btn-small" href="/foods">Open foods</a></div>
  <div class="card">
    <p class="muted">Add foods by text or voice, review their nutrition honestly, and reuse them in every plan.</p>
    <a class="btn btn-primary" href="/foods/add">Add food</a>
  </div>
</section>"""
    return ui.layout("Home", content, session, active="plan", notice=notice)
