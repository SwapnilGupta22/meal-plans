"""Settings / account page."""

from .. import ui


def settings(session, profiles, stats, notice=None, error=None) -> str:
    profile_rows = "".join(
        f"""<div class="row between">
          <span>{ui.e(p['display_name'])} <span class="small muted">· {ui.fmt(p.get('energy_target_kcal'))} kcal · {ui.e(p.get('dietary_preference'))}</span></span>
          <a class="btn btn-quiet btn-small" href="/people/{ui.e(p['id'])}">Planning settings</a>
        </div>""" for p in profiles) or '<p class="muted small">No profiles yet.</p>'
    content = f"""
{ui.page_header("Settings", "Account, privacy and planning defaults.")}
{ui.notice_block(error, "error")}
<section class="card">
  <h2>Account</h2>
  <p>Signed in as <strong>{ui.e(session.get('email'))}</strong>.</p>
  <form method="post" action="/settings/password" class="mt">
    {ui.csrf_field(session)}
    <div class="grid two">
      {ui.field("Current password", "current_password", type="password", autocomplete="current-password")}
      {ui.field("New password", "new_password", type="password", autocomplete="new-password", hint="At least 8 characters.")}
    </div>
    {ui.button("Change password", "ghost")}
  </form>
</section>
<section class="card">
  <h2>Planning</h2>
  <p class="small muted">Defaults live with each person so the same food can be planned differently for different people.</p>
  {profile_rows}
</section>
<section class="card">
  <h2>Your data</h2>
  <p class="small muted">
    {ui.e(stats.get('foods', 0))} foods · {ui.e(stats.get('profiles', 0))} people · {ui.e(stats.get('plans', 0))} plans.
    Health notes stay in this deployment and are never sent to an AI provider. Nutrition values
    keep their source and revision history. Backups are handled by whoever runs this server.
  </p>
  <p class="small muted">This deployment uses a local SQLite database. Export a copy with the backup
  command in the README. Deleting your account removes all of your foods, people and plans.</p>
  <form method="post" action="/settings/delete" data-confirm="Delete your account and every food, person and plan in it?">
    {ui.csrf_field(session)}
    {ui.field("Confirm password", "password", type="password", autocomplete="current-password")}
    {ui.button("Delete account", "danger")}
  </form>
</section>
<section class="card">
  <h2>About estimates</h2>
  <p class="small muted">Diet Mixer helps you plan; it does not diagnose or prescribe. Energy and macro
  targets are estimates. Prepared-food nutrition is often approximate and is labelled accordingly.
  The 20% calorie uncertainty allowance is a planning assumption, never a change to saved food data.</p>
</section>"""
    return ui.layout("Settings", content, session, active="more", notice=notice)
