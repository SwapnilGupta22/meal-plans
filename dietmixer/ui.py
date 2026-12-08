"""HTML rendering helpers.

Small, dependency-free templating. Every dynamic value must pass through
``e()``. No user data is ever inserted as raw HTML.
"""

from __future__ import annotations

import html

CONFIDENCE_LABEL = {
    "verified": "Verified",
    "calculated": "Calculated",
    "estimated": "Estimated",
}

ALLERGEN_LABEL = {
    "milk": "Milk", "egg": "Egg", "peanut": "Peanut", "tree_nut": "Tree nut",
    "wheat_gluten": "Wheat / gluten", "soy": "Soy", "fish": "Fish",
    "shellfish": "Shellfish", "sesame": "Sesame", "mustard": "Mustard",
    "sulphite": "Sulphite", "other": "Other",
}

CATEGORY_LABEL = {"breakfast": "Breakfast", "lunch": "Lunch",
                  "dinner": "Dinner", "snacks": "Snacks"}

DIETARY_LABEL = {
    "vegan": "Vegan", "vegetarian": "Vegetarian",
    "ovo_vegetarian": "Egg-inclusive vegetarian", "non_vegetarian": "Non-vegetarian",
}


def e(value) -> str:
    return html.escape("" if value is None else str(value))


def fmt(value, digits: int = 0) -> str:
    if value is None:
        return "—"
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def kcal_text(totals: dict) -> str:
    prefix = "≥ " if "calories" in (totals.get("missing") or []) else "~"
    return f"{prefix}{fmt(totals.get('calories'))} kcal"


def macro_text(totals: dict) -> str:
    return (f"P {fmt(totals.get('protein'), 1)} g · "
            f"C {fmt(totals.get('carbs'), 1)} g · "
            f"F {fmt(totals.get('fat'), 1)} g · "
            f"Fibre {fmt(totals.get('fibre'), 1)} g")


def confidence_badge(confidence: str | None) -> str:
    label = CONFIDENCE_LABEL.get(confidence or "", "Unknown")
    return f'<span class="badge badge-{e(confidence or "unknown")}">{e(label)}</span>'


def allergen_badge(allergen: str) -> str:
    return f'<span class="pill pill-warn">{e(ALLERGEN_LABEL.get(allergen, allergen))}</span>'


def notice_block(notice: str | None, kind: str = "info") -> str:
    if not notice:
        return ""
    return f'<div class="notice notice-{e(kind)}" role="status">{e(notice)}</div>'


def csrf_field(session_or_token) -> str:
    """Accept a session dict or a raw CSRF token string."""
    if isinstance(session_or_token, str):
        token = session_or_token
    else:
        token = session_or_token.get("csrf_token") if session_or_token else ""
    return f'<input type="hidden" name="csrf" value="{e(token)}">'


def field(label, name, value=None, *, type="text", required=False, hint=None,
          placeholder=None, step=None, min=None, max=None, autocomplete=None,
          input_id=None) -> str:
    input_id = input_id or name
    attrs = [f'name="{e(name)}"', f'id="{e(input_id)}"', f'type="{e(type)}"']
    if required:
        attrs.append("required")
    if hint:
        attrs.append(f'aria-describedby="{e(input_id)}-hint"')
    if placeholder:
        attrs.append(f'placeholder="{e(placeholder)}"')
    if step is not None:
        attrs.append(f'step="{e(step)}"')
    if min is not None:
        attrs.append(f'min="{e(min)}"')
    if max is not None:
        attrs.append(f'max="{e(max)}"')
    if autocomplete:
        attrs.append(f'autocomplete="{e(autocomplete)}"')
    hint_html = f'<p class="hint" id="{e(input_id)}-hint">{e(hint)}</p>' if hint else ""
    return f"""<div class="field">
  <label for="{e(input_id)}">{e(label)}{' <span class="req">*</span>' if required else ''}</label>
  <input {' '.join(attrs)} value="{e(value if value is not None else '')}">
  {hint_html}
</div>"""


def select_field(label, name, options, selected=None, *, hint=None, input_id=None,
                 required=False) -> str:
    input_id = input_id or name
    opts = []
    for value, text in options:
        sel = " selected" if str(value) == str(selected) else ""
        opts.append(f'<option value="{e(value)}"{sel}>{e(text)}</option>')
    hint_html = f'<p class="hint" id="{e(input_id)}-hint">{e(hint)}</p>' if hint else ""
    return f"""<div class="field">
  <label for="{e(input_id)}">{e(label)}</label>
  <select name="{e(name)}" id="{e(input_id)}"{' required' if required else ''}>
    {''.join(opts)}
  </select>
  {hint_html}
</div>"""


def checkbox_group(name, options, selected=(), *, legend=None, hint=None) -> str:
    selected = {str(s) for s in selected or ()}
    boxes = []
    for value, text in options:
        checked = " checked" if str(value) in selected else ""
        boxes.append(
            f'<label class="check"><input type="checkbox" name="{e(name)}" value="{e(value)}"{checked}> '
            f'<span>{e(text)}</span></label>'
        )
    legend_html = f"<legend>{e(legend)}</legend>" if legend else ""
    hint_html = f'<p class="hint">{e(hint)}</p>' if hint else ""
    return f"""<fieldset class="field">
  {legend_html}
  <div class="checks">{''.join(boxes)}</div>
  {hint_html}
</fieldset>"""


def textarea(label, name, value="", *, rows=3, hint=None, placeholder=None) -> str:
    hint_html = f'<p class="hint">{e(hint)}</p>' if hint else ""
    return f"""<div class="field">
  <label for="{e(name)}">{e(label)}</label>
  <textarea name="{e(name)}" id="{e(name)}" rows="{e(rows)}" placeholder="{e(placeholder or '')}">{e(value)}</textarea>
  {hint_html}
</div>"""


def button(label, kind="primary", *, name=None, value=None, attrs="") -> str:
    extra = ""
    if name:
        extra += f' name="{e(name)}" value="{e(value or "")}"'
    return f'<button class="btn btn-{e(kind)}" type="submit"{extra} {attrs}>{e(label)}</button>'


NAV = (
    ("plan", "Plan", "/"),
    ("foods", "Foods", "/foods"),
    ("people", "People", "/people"),
    ("more", "More", "/settings"),
)

# One consistent icon family: 24px viewBox, 1.8 stroke, round caps, currentColor.
NAV_ICONS = {
    "plan": (
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<rect x="3.5" y="5" width="17" height="15.5" rx="3"/>'
        '<path d="M8 3v4M16 3v4M3.5 10h17M8 14.5h3.5"/></svg>'
    ),
    "foods": (
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="M4 11.5h16a8 8 0 0 1-16 0Z"/><path d="M9 7c0-1.4 1-1.8 1-3M13.5 7c0-1.4 1-1.8 1-3"/>'
        '<path d="M3 20.5h18"/></svg>'
    ),
    "people": (
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<circle cx="9" cy="8" r="3.2"/><path d="M3.2 20c0-3.6 2.6-6 5.8-6s5.8 2.4 5.8 6"/>'
        '<circle cx="17.2" cy="9.2" r="2.3"/><path d="M16.4 14.2c2.7.1 4.4 2.1 4.4 5.8"/></svg>'
    ),
    "more": (
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" aria-hidden="true">'
        '<circle cx="5" cy="12" r="1.8"/><circle cx="12" cy="12" r="1.8"/>'
        '<circle cx="19" cy="12" r="1.8"/></svg>'
    ),
}


def layout(title, content, session=None, active="plan", notice=None) -> str:
    nav_desktop = []
    nav_mobile = []
    if session:
        for key, label, href in NAV:
            cls = " active" if key == active else ""
            icon = NAV_ICONS[key]
            nav_desktop.append(f'<a class="nav-link{cls}" href="{href}">{icon} <span>{e(label)}</span></a>')
            nav_mobile.append(f'<a class="tab{cls}" href="{href}">{icon}<span>{e(label)}</span></a>')
    tabbar = (f'<nav class="tabbar" aria-label="Main">{"".join(nav_mobile)}</nav>'
              if session else "")
    user_block = ""
    if session:
        user_block = f"""
        <div class="userbox">
          <span class="user-email" title="{e(session.get('email'))}">{e(session.get('email'))}</span>
          <form method="post" action="/logout" class="inline">
            {csrf_field(session)}
            <button class="linkbtn" type="submit">Sign out</button>
          </form>
        </div>"""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#f7f2ea">
<title>{e(title)} · Diet Mixer</title>
<link rel="stylesheet" href="/static/app.css">
<link rel="manifest" href="/static/manifest.webmanifest">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<div class="shell">
  <aside class="sidebar">
    <a class="brand" href="/">Diet<span>Mixer</span></a>
    <nav aria-label="Main">{''.join(nav_desktop)}</nav>
    {user_block}
  </aside>
  <div class="main-wrap">
    <header class="topbar">
      <a class="brand" href="/">Diet<span>Mixer</span></a>
      {user_block}
    </header>
    <main id="main" class="main">
      {notice_block(notice)}
      {content}
    </main>
  </div>
  {tabbar}
</div>
<script src="/static/app.js" defer></script>
</body>
</html>"""


def page_header(title, subtitle=None, actions="") -> str:
    sub = f'<p class="subtitle">{e(subtitle)}</p>' if subtitle else ""
    return f"""<div class="page-head">
  <div><h1>{e(title)}</h1>{sub}</div>
  <div class="head-actions">{actions}</div>
</div>"""


def empty_state(title, body, action="") -> str:
    return f"""<div class="empty card">
  <h2>{e(title)}</h2>
  <p>{e(body)}</p>
  {action}
</div>"""
