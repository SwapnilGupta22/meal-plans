"""HTTP application for Diet Mixer (Python standard library).

Single-process, threaded server. Each request gets its own SQLite connection.
Authentication uses HttpOnly session cookies; CSRF uses a double-submit cookie
whose value is rendered into every form server-side.
"""

from __future__ import annotations

import argparse
import hmac
import http.cookies
import os
import pathlib
import re
import secrets
import sys
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import auth, db
from . import entry as entry_service
from . import foods as food_service
from . import plans as plan_service
from . import profiles as profile_service
from . import ui
from .views import (auth_views, food_views, people_views, plan_views,
                    settings_views)

STATIC_DIR = pathlib.Path(__file__).with_name("static")
SECURE_COOKIES = os.environ.get("DIETMIXER_SECURE_COOKIES") == "1"
MAX_BODY = 1_000_000


# ---------------------------------------------------------------------------
# Plumbing
# ---------------------------------------------------------------------------

class Redirect:
    def __init__(self, location: str):
        self.location = location


class Response:
    def __init__(self, body: str, status: int = 200,
                 content_type: str = "text/html; charset=utf-8"):
        self.body = body
        self.status = status
        self.content_type = content_type


def redirect(location: str) -> Redirect:
    return Redirect(location)


def redirect_notice(path: str, notice: str) -> Redirect:
    sep = "&" if "?" in path else "?"
    return Redirect(f"{path}{sep}{urllib.parse.urlencode({'notice': notice})}")


def first(mapping, key, default=None):
    values = mapping.get(key)
    return values[0] if values else default


ROUTES = []


def route(method: str, pattern: str):
    regex = re.compile("^" + pattern + "$")

    def decorator(fn):
        ROUTES.append((method, regex, fn))
        return fn
    return decorator


def find_route(method: str, path: str):
    path_matched = False
    for m, regex, fn in ROUTES:
        match = regex.match(path)
        if match:
            path_matched = True
            if m == method:
                return fn, match.groupdict()
    return (None, path_matched)


class Request:
    def __init__(self, handler, method, path, query, form, session, con, csrf):
        self.handler = handler
        self.method = method
        self.path = path
        self.query = query
        self.form = form
        self.session = session
        self.con = con
        self.csrf = csrf
        self._cookies: list[str] = []

    def first(self, key, default=None):
        for source in (self.form, self.query):
            values = source.get(key)
            if values:
                return values[0]
        return default

    def values(self, key):
        return list(self.form.get(key) or []) + list(self.query.get(key) or [])

    def flat_form(self):
        """Single-value fields as strings; repeated fields stay lists."""
        return {k: (v[0] if len(v) == 1 else list(v)) for k, v in self.form.items()}

    def notice(self):
        return self.first("notice")

    def add_cookie(self, header: str):
        self._cookies.append(header)
        self.handler._pending_cookies.append(header)

    @property
    def user_id(self):
        return self.session.get("user_id") if self.session else None


def _cookie(name, value, max_age=None, http_only=True):
    parts = [f"{name}={value}", "Path=/", "SameSite=Lax"]
    if http_only:
        parts.append("HttpOnly")
    if SECURE_COOKIES:
        parts.append("Secure")
    if max_age is not None:
        parts.append(f"Max-Age={max_age}")
    return "; ".join(parts)


CONTENT_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json",
    ".webmanifest": "application/manifest+json",
    ".html": "text/html; charset=utf-8",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "DietMixer/0.1"
    protocol_version = "HTTP/1.1"

    # -- lifecycle ---------------------------------------------------------
    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def log_message(self, fmt, *args):
        sys.stderr.write("dietmixer %s %s\n" % (self.address_string(), fmt % args))

    # -- dispatch ----------------------------------------------------------
    def _dispatch(self, method):
        self._pending_cookies = []
        self._csrf = None
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)

        if method == "GET" and path.startswith("/static/"):
            return self._serve_static(path)
        if method == "GET" and path == "/sw.js":
            return self._serve_static("/static/sw.js", extra_headers=[("Service-Worker-Allowed", "/")])
        if method == "GET" and path == "/favicon.ico":
            return self._serve_static("/static/icon.svg")

        body = b""
        if method == "POST":
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length > MAX_BODY:
                return self._send(413, "text/plain; charset=utf-8", b"Request too large")
            body = self.rfile.read(length)
        form = (urllib.parse.parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True)
                if method == "POST" else {})

        cookies = http.cookies.SimpleCookie(self.headers.get("Cookie") or "")
        csrf_cookie = cookies["dm_csrf"].value if "dm_csrf" in cookies else None
        csrf = csrf_cookie or secrets.token_urlsafe(24)
        self._csrf = csrf
        session_token = cookies["dm_session"].value if "dm_session" in cookies else None

        con = db.connect(self.server.db_path)
        try:
            session = auth.get_session(con, session_token)
            if session:
                session["csrf_token"] = csrf

            if method == "POST":
                submitted = first(form, "csrf")
                if not csrf_cookie or not submitted or not hmac.compare_digest(csrf_cookie, submitted):
                    return self._send(403, "text/html; charset=utf-8",
                                      ui.layout("Form expired", """<div class="card">
    <h1>That form expired</h1>
    <p>Your security token was missing or stale. Go back, reload the page and try again.</p>
    <p><a class="btn btn-primary" href="/">Back to Diet Mixer</a></p>
  </div>""").encode("utf-8"))

            fn, params = find_route(method, path)
            if fn is None:
                if params:  # path exists, wrong method
                    return self._send(405, "text/html; charset=utf-8", self._not_found("Method not allowed").encode())
                return self._send(404, "text/html; charset=utf-8", self._not_found().encode())

            req = Request(self, method, path, query, form, session, con, csrf)
            result = fn(req, **params)
            if isinstance(result, Redirect):
                return self._send(303, "text/plain; charset=utf-8", b"",
                                  extra_headers=[("Location", result.location)])
            if isinstance(result, Response):
                return self._send(result.status, result.content_type, result.body.encode("utf-8"))
            if result is None:
                return self._send(204, "text/plain; charset=utf-8", b"")
            return self._send(200, "text/html; charset=utf-8", str(result).encode("utf-8"))
        except Exception:
            traceback.print_exc()
            try:
                body_html = ui.layout("Something went wrong", """<div class="card">
  <h1>Something went wrong</h1>
  <p>The error was logged. Nothing was saved unless the page said it was.</p>
  <p><a class="btn btn-primary" href="/">Back to Diet Mixer</a></p>
</div>""")
                self._send(500, "text/html; charset=utf-8", body_html.encode("utf-8"))
            except Exception:
                pass
        finally:
            con.close()

    def _not_found(self, title="Page not found"):
        return ui.layout(title, f"""<div class="card">
  <h1>{ui.e(title)}</h1>
  <p>That page does not exist. Check the address, or head back home.</p>
  <p><a class="btn btn-primary" href="/">Back to Diet Mixer</a></p>
</div>""")

    # -- responses ---------------------------------------------------------
    def _send(self, status, content_type, body, extra_headers=()):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "script-src 'self'; manifest-src 'self'; worker-src 'self'; frame-ancestors 'none'",
        )
        for key, value in extra_headers:
            self.send_header(key, value)
        for cookie in getattr(self, "_pending_cookies", []):
            self.send_header("Set-Cookie", cookie)
        if getattr(self, "_csrf", None):
            self.send_header("Set-Cookie", _cookie("dm_csrf", self._csrf, max_age=31536000))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _serve_static(self, path, extra_headers=()):
        relative = path[len("/static/"):] if path.startswith("/static/") else path
        try:
            target = (STATIC_DIR / relative).resolve()
            if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
                return self._send(404, "text/plain; charset=utf-8", b"Not found")
        except (OSError, ValueError):
            return self._send(404, "text/plain; charset=utf-8", b"Not found")
        data = target.read_bytes()
        ctype = CONTENT_TYPES.get(target.suffix, "application/octet-stream")
        self._send(200, ctype, data,
                   extra_headers=[("Cache-Control", "public, max-age=3600")] + list(extra_headers))


def make_server(db_path, host="127.0.0.1", port=8000):
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.db_path = str(db_path)
    server.throttle = auth.LoginThrottle()
    return server


# ---------------------------------------------------------------------------
# Helpers used by handlers
# ---------------------------------------------------------------------------

def _require(req):
    if not req.session:
        return redirect("/login")
    return None


def _stats(con, user_id):
    foods = con.execute("SELECT COUNT(*) AS n FROM food_items WHERE user_id = ? AND is_archived = 0",
                        (user_id,)).fetchone()["n"]
    plannable = con.execute(
        """SELECT COUNT(*) AS n FROM food_items f
           JOIN nutrition_profiles np ON np.food_item_id = f.id AND np.is_current = 1
           WHERE f.user_id = ? AND f.is_archived = 0 AND np.data_status = 'approved'""",
        (user_id,)).fetchone()["n"]
    profiles = con.execute("SELECT COUNT(*) AS n FROM person_profiles WHERE user_id = ?",
                           (user_id,)).fetchone()["n"]
    plans = con.execute("SELECT COUNT(*) AS n FROM meal_plans WHERE user_id = ? AND status != 'archived'",
                        (user_id,)).fetchone()["n"]
    return {"foods": foods, "plannable": plannable, "profiles": profiles, "plans": plans}


def _num(value):
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Auth routes
# ---------------------------------------------------------------------------

@route("GET", r"/")
def home(req):
    if not req.session:
        return auth_views.landing(notice=req.notice())
    profiles = profile_service.list_profiles(req.con, req.user_id)
    plans = plan_service.list_plans(req.con, req.user_id)
    return auth_views.dashboard(req.session, profiles, plans,
                               _stats(req.con, req.user_id), notice=req.notice())


@route("GET", r"/signup")
def signup_page(req):
    if req.session:
        return redirect("/")
    return auth_views.signup(req.csrf, notice=req.notice())


@route("GET", r"/login")
def login_page(req):
    if req.session:
        return redirect("/")
    return auth_views.login(req.csrf, notice=req.notice())


@route("POST", r"/signup")
def signup_submit(req):
    email = auth.normalise_email(req.first("email"))
    password = req.first("password") or ""
    password2 = req.first("password2") or ""
    error = None
    if not auth.valid_email(email):
        error = "Enter a valid email address."
    elif auth.password_problem(password):
        error = auth.password_problem(password)
    elif password != password2:
        error = "The two passwords do not match."
    elif req.con.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
        error = "An account with that email already exists. Try signing in."
    if error:
        return Response(auth_views.signup(req.csrf, email, error), 400)
    user_id = db.new_id()
    now = db.now_iso()
    req.con.execute("INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (?,?,?,?,?)",
                    (user_id, email, auth.hash_password(password), now, now))
    token, _ = auth.create_session(req.con, user_id)
    req.con.commit()
    req.add_cookie(_cookie(auth.COOKIE_NAME, token, max_age=auth.SESSION_DAYS * 86400))
    return redirect_notice("/people/new", "Account created. Who are we planning for?")


@route("POST", r"/login")
def login_submit(req):
    email = auth.normalise_email(req.first("email"))
    password = req.first("password") or ""
    key = f"{req.handler.client_address[0]}:{email}"
    throttle = req.handler.server.throttle
    if throttle.blocked(key):
        return Response(auth_views.login(req.csrf, email,
                                         "Too many attempts. Wait a few minutes and try again."), 429)
    row = req.con.execute("SELECT id, password_hash FROM users WHERE email = ?", (email,)).fetchone()
    if not row or not auth.verify_password(password, row["password_hash"]):
        throttle.fail(key)
        return Response(auth_views.login(req.csrf, email, "Email or password is incorrect."), 400)
    throttle.reset(key)
    token, _ = auth.create_session(req.con, row["id"])
    req.con.commit()
    req.add_cookie(_cookie(auth.COOKIE_NAME, token, max_age=auth.SESSION_DAYS * 86400))
    return redirect("/")


@route("POST", r"/logout")
def logout(req):
    token_cookie = req.handler.headers.get("Cookie") or ""
    cookies = http.cookies.SimpleCookie(token_cookie)
    if "dm_session" in cookies:
        auth.delete_session(req.con, cookies["dm_session"].value)
        req.con.commit()
    req.add_cookie(_cookie(auth.COOKIE_NAME, "", max_age=0))
    return redirect("/login")


# ---------------------------------------------------------------------------
# People routes
# ---------------------------------------------------------------------------

@route("GET", r"/people")
def people(req):
    if (r := _require(req)):
        return r
    profiles = profile_service.list_profiles(req.con, req.user_id)
    return people_views.people_list(req.session, profiles, notice=req.notice())


@route("GET", r"/people/new")
def person_new_page(req):
    if (r := _require(req)):
        return r
    return people_views.person_form(req.session, notice=req.notice())


@route("POST", r"/people/new")
def person_new_submit(req):
    if (r := _require(req)):
        return r
    try:
        profile_id = profile_service.create_profile(req.con, req.user_id, req.flat_form())
        req.con.commit()
    except ValueError as exc:
        return Response(people_views.person_form(req.session, values={
            k: req.first(k) for k in ("display_name", "age", "sex", "height_cm", "weight_kg",
                                      "goal_weight_kg", "exercise_days_per_week", "activity_level",
                                      "goal", "dietary_preference", "health_notes", "target_mode")
        } | {"allergens": req.values("allergens")}, error=str(exc)), 400)
    return redirect_notice(f"/people/{profile_id}", "Person saved.")


@route("GET", r"/people/(?P<profile_id>[0-9a-f-]+)")
def person_detail(req, profile_id):
    if (r := _require(req)):
        return r
    profile = profile_service.get_profile(req.con, req.user_id, profile_id)
    if not profile:
        return Response(Handler._not_found(req.handler), 404)
    all_foods = food_service.list_foods(req.con, req.user_id)
    disliked = [f for f in all_foods if f["id"] in (profile.get("disliked_food_ids") or [])]
    return people_views.person_detail(req.session, profile, all_foods, disliked, notice=req.notice())


@route("GET", r"/people/(?P<profile_id>[0-9a-f-]+)/edit")
def person_edit_page(req, profile_id):
    if (r := _require(req)):
        return r
    profile = profile_service.get_profile(req.con, req.user_id, profile_id)
    if not profile:
        return Response(Handler._not_found(req.handler), 404)
    import json
    overrides = db.json_load(profile.get("target_overrides"), {})
    return people_views.person_form(req.session, profile=profile, overrides=overrides, notice=req.notice())


@route("POST", r"/people/(?P<profile_id>[0-9a-f-]+)/edit")
def person_edit_submit(req, profile_id):
    if (r := _require(req)):
        return r
    try:
        ok = profile_service.update_profile(req.con, req.user_id, profile_id, req.flat_form())
        req.con.commit()
    except ValueError as exc:
        profile = profile_service.get_profile(req.con, req.user_id, profile_id)
        return Response(people_views.person_form(req.session, profile=profile, error=str(exc)), 400)
    if not ok:
        return Response(Handler._not_found(req.handler), 404)
    return redirect_notice(f"/people/{profile_id}", "Profile updated.")


@route("POST", r"/people/(?P<profile_id>[0-9a-f-]+)/settings")
def person_settings(req, profile_id):
    if (r := _require(req)):
        return r
    profile_service.update_planning_settings(req.con, req.user_id, profile_id, req.flat_form())
    req.con.commit()
    return redirect_notice(f"/people/{profile_id}", "Planning settings saved.")


@route("POST", r"/people/(?P<profile_id>[0-9a-f-]+)/default")
def person_default(req, profile_id):
    if (r := _require(req)):
        return r
    profile_service.set_default_profile(req.con, req.user_id, profile_id)
    req.con.commit()
    return redirect_notice(f"/people/{profile_id}", "Default person updated.")


@route("POST", r"/people/(?P<profile_id>[0-9a-f-]+)/delete")
def person_delete(req, profile_id):
    if (r := _require(req)):
        return r
    profile_service.delete_profile(req.con, req.user_id, profile_id)
    req.con.commit()
    return redirect_notice("/people", "Person deleted.")


@route("POST", r"/people/(?P<profile_id>[0-9a-f-]+)/dislike")
def person_dislike_form(req, profile_id):
    if (r := _require(req)):
        return r
    food_id = req.first("food_id")
    if food_id:
        profile_service.toggle_disliked(req.con, req.user_id, profile_id, food_id)
        req.con.commit()
    return redirect(f"/people/{profile_id}")


@route("POST", r"/people/(?P<profile_id>[0-9a-f-]+)/dislike/(?P<food_id>[0-9a-f-]+)")
def person_dislike_toggle(req, profile_id, food_id):
    if (r := _require(req)):
        return r
    profile_service.toggle_disliked(req.con, req.user_id, profile_id, food_id)
    req.con.commit()
    return redirect(f"/people/{profile_id}")


# ---------------------------------------------------------------------------
# Food routes
# ---------------------------------------------------------------------------

@route("GET", r"/foods")
def foods(req):
    if (r := _require(req)):
        return r
    filters = {
        "q": req.first("q") or "",
        "category": req.first("category") or "",
        "dietary": req.first("dietary") or "",
        "favourite": bool(req.first("favourite")),
    }
    items = food_service.list_foods(req.con, req.user_id, q=filters["q"] or None,
                                    category=filters["category"] or None,
                                    dietary=filters["dietary"] or None,
                                    favourite=filters["favourite"])
    return food_views.foods_list(req.session, items, filters, notice=req.notice())


@route("GET", r"/foods/add")
def add_food_page(req):
    if (r := _require(req)):
        return r
    pending = len(food_service.pending_candidates(req.con, req.user_id))
    return food_views.add_food(req.session, notice=req.notice(), pending_count=pending)


@route("POST", r"/foods/add")
def add_food_submit(req):
    if (r := _require(req)):
        return r
    text = (req.first("food_text") or "").strip()
    items = entry_service.parse_food_text(text)
    if not items:
        return Response(food_views.add_food(req.session, notice="Type at least one food to add."), 400)
    food_service.create_candidates(req.con, req.user_id, text, items,
                                   input_mode="text")
    req.con.commit()
    return redirect("/foods/review")


def _render_review(req, candidate, error=None):
    matches = food_service.match_reference(req.con, candidate["parsed"].get("name") or "")
    match_param = req.first("match")
    if match_param == "manual":
        selected = None
    elif match_param:
        selected = next((m for m in matches if m["reference_id"] == match_param), None)
    else:
        selected = matches[0] if matches else None
    duplicate = food_service.duplicate_warning(
        req.con, req.user_id, (selected or {}).get("name") or candidate["parsed"].get("name") or "")
    return food_views.review_page(
        req.session, candidate, matches, food_service.sources(req.con),
        selected_match=selected, duplicate=duplicate, error=error,
        notice=req.notice(),
    )


@route("GET", r"/foods/review")
def review_food(req):
    if (r := _require(req)):
        return r
    pending = food_service.pending_candidates(req.con, req.user_id)
    if not pending:
        return redirect_notice("/foods/add", "No foods waiting for review.")
    candidate_id = req.first("candidate")
    candidate = next((c for c in pending if c["id"] == candidate_id), pending[0])
    return _render_review(req, candidate)


@route("POST", r"/foods/candidates/(?P<candidate_id>[0-9a-f-]+)/approve")
def approve_candidate(req, candidate_id):
    if (r := _require(req)):
        return r
    candidate = food_service.get_candidate(req.con, req.user_id, candidate_id)
    if not candidate or candidate["status"] != "pending":
        return Response(Handler._not_found(req.handler, "Candidate not found"), 404)
    name = (req.first("name") or "").strip()
    calories = req.first("calories")
    if not name:
        return Response(_render_review(req, candidate, "A food name is required."), 400)
    if calories in (None, ""):
        return Response(_render_review(req, candidate,
                                       "Enter at least an energy value, or skip this food. "
                                       "A food without nutrition cannot be planned."), 400)
    try:
        default_serving = _num(req.first("default_serving_grams"))
        servings = []
        if req.first("serving_name") and _num(req.first("serving_grams")):
            servings.append({"name": req.first("serving_name"),
                             "grams": _num(req.first("serving_grams"))})
        data = {
            "name": name,
            "description": (req.first("description") or "").strip() or None,
            "cuisine": (req.first("cuisine") or "").strip() or None,
            "preparation_type": req.first("preparation_type") or "other",
            "preparation_state": req.first("preparation_state") or "prepared",
            "dietary_type": req.first("dietary_type") or "vegetarian",
            "default_serving_grams": default_serving,
            "allergens_reviewed": bool(req.first("allergens_reviewed")),
            "categories": req.values("categories"),
            "tags": req.values("tags"),
            "allergens": req.values("allergens"),
            "servings": servings,
            "ingredients": [],
            "source_input": candidate["raw_input"],
            "notes": None,
            "favourite": False,
            "brand_or_restaurant": None,
        }
        nutrition_form = {
            "calories": req.first("calories"), "protein": req.first("protein"),
            "carbs": req.first("carbs"), "fat": req.first("fat"),
            "fibre": req.first("fibre"), "saturated_fat": req.first("saturated_fat"),
            "sugar": req.first("sugar"), "sodium": req.first("sodium"),
            "source_id": req.first("source_id"), "confidence": req.first("confidence"),
        }
        food_id = food_service.create_food_with_nutrition(req.con, req.user_id, data, nutrition_form)
        food_service.set_candidate_status(req.con, req.user_id, candidate_id, "accepted", food_id)
        req.con.commit()
    except ValueError as exc:
        return Response(_render_review(req, candidate, str(exc)), 400)
    pending = food_service.pending_candidates(req.con, req.user_id)
    if pending:
        return redirect_notice("/foods/review", f"Saved {name}.")
    return redirect_notice("/foods", f"Saved {name}. That was the last one waiting.")


@route("POST", r"/foods/candidates/(?P<candidate_id>[0-9a-f-]+)/skip")
def skip_candidate(req, candidate_id):
    if (r := _require(req)):
        return r
    candidate = food_service.get_candidate(req.con, req.user_id, candidate_id)
    if not candidate:
        return Response(Handler._not_found(req.handler, "Candidate not found"), 404)
    food_service.set_candidate_status(req.con, req.user_id, candidate_id, "rejected")
    req.con.commit()
    pending = food_service.pending_candidates(req.con, req.user_id)
    if pending:
        return redirect("/foods/review")
    return redirect_notice("/foods", "Skipped. No foods waiting for review.")


@route("GET", r"/foods/(?P<food_id>[0-9a-f-]+)")
def food_detail(req, food_id):
    if (r := _require(req)):
        return r
    food = food_service.get_food(req.con, req.user_id, food_id)
    if not food:
        return Response(Handler._not_found(req.handler), 404)
    revisions = food_service.nutrition_revisions(req.con, req.user_id, food_id)
    return food_views.food_detail(req.session, food, revisions,
                                  food_service.sources(req.con), notice=req.notice())


@route("POST", r"/foods/(?P<food_id>[0-9a-f-]+)/edit")
def food_edit(req, food_id):
    if (r := _require(req)):
        return r
    data = {
        "name": (req.first("name") or "").strip(),
        "description": req.first("description"),
        "cuisine": req.first("cuisine"),
        "preparation_type": req.first("preparation_type"),
        "preparation_state": req.first("preparation_state"),
        "dietary_type": req.first("dietary_type") or "vegetarian",
        "brand_or_restaurant": req.first("brand_or_restaurant"),
        "default_serving_grams": _num(req.first("default_serving_grams")),
        "favourite": bool(req.first("favourite")),
        "notes": req.first("notes"),
        "allergens_reviewed": bool(req.first("allergens_reviewed")),
        "categories": req.values("categories"),
        "tags": req.values("tags"),
        "allergens": req.values("allergens"),
    }
    if not data["name"]:
        return redirect_notice(f"/foods/{food_id}", "A name is required.")
    food_service.update_food_meta(req.con, req.user_id, food_id, data)
    req.con.commit()
    return redirect_notice(f"/foods/{food_id}", "Food details saved.")


@route("POST", r"/foods/(?P<food_id>[0-9a-f-]+)/nutrition")
def food_nutrition_edit(req, food_id):
    if (r := _require(req)):
        return r
    try:
        food_service.update_nutrition(req.con, req.user_id, food_id, req.flat_form(),
                                      req.first("reason") or "User correction")
        req.con.commit()
    except ValueError as exc:
        return redirect_notice(f"/foods/{food_id}", f"Could not save: {exc}")
    return redirect_notice(f"/foods/{food_id}", "Nutrition updated. A revision was recorded.")


@route("POST", r"/foods/(?P<food_id>[0-9a-f-]+)/servings")
def food_serving_add(req, food_id):
    if (r := _require(req)):
        return r
    name = (req.first("serving_name") or "").strip()
    grams = _num(req.first("serving_grams"))
    if name and grams:
        food_service.add_serving(req.con, req.user_id, food_id, name, grams)
        req.con.commit()
    return redirect(f"/foods/{food_id}")


@route("POST", r"/foods/(?P<food_id>[0-9a-f-]+)/servings/(?P<serving_id>[0-9a-f-]+)/delete")
def food_serving_delete(req, food_id, serving_id):
    if (r := _require(req)):
        return r
    food_service.remove_serving(req.con, req.user_id, food_id, serving_id)
    req.con.commit()
    return redirect(f"/foods/{food_id}")


@route("POST", r"/foods/(?P<food_id>[0-9a-f-]+)/ingredients")
def food_ingredient_add(req, food_id):
    if (r := _require(req)):
        return r
    name = (req.first("ingredient_name") or "").strip()
    if name:
        food_service.add_ingredient(req.con, req.user_id, food_id, name,
                                    _num(req.first("quantity")), req.first("unit"))
        req.con.commit()
    return redirect(f"/foods/{food_id}")


@route("POST", r"/foods/(?P<food_id>[0-9a-f-]+)/ingredients/(?P<ingredient_id>[0-9a-f-]+)/delete")
def food_ingredient_delete(req, food_id, ingredient_id):
    if (r := _require(req)):
        return r
    food_service.remove_ingredient(req.con, req.user_id, food_id, ingredient_id)
    req.con.commit()
    return redirect(f"/foods/{food_id}")


@route("POST", r"/foods/(?P<food_id>[0-9a-f-]+)/archive")
def food_archive(req, food_id):
    if (r := _require(req)):
        return r
    food = food_service.get_food(req.con, req.user_id, food_id)
    if not food:
        return Response(Handler._not_found(req.handler), 404)
    food_service.set_food_archived(req.con, req.user_id, food_id, not food.get("is_archived"))
    req.con.commit()
    return redirect_notice(f"/foods/{food_id}",
                           "Food archived." if not food.get("is_archived") else "Food restored.")


# ---------------------------------------------------------------------------
# Plan routes
# ---------------------------------------------------------------------------

@route("GET", r"/plans")
def plans(req):
    if (r := _require(req)):
        return r
    return plan_views.plans_list(req.session, plan_service.list_plans(req.con, req.user_id),
                                 notice=req.notice())


@route("GET", r"/plans/new")
def plan_new_page(req):
    if (r := _require(req)):
        return r
    profiles = profile_service.list_profiles(req.con, req.user_id)
    return plan_views.new_plan(req.session, profiles, preselected=req.first("person"),
                               notice=req.notice())


@route("POST", r"/plans/new")
def plan_new_submit(req):
    if (r := _require(req)):
        return r
    profiles = profile_service.list_profiles(req.con, req.user_id)
    profile_id = req.first("person_profile_id")
    try:
        days = int(req.first("duration_days") or 3)
        plan_id = plan_service.create_plan(req.con, req.user_id, profile_id, days,
                                           start_date=req.first("start_date") or None,
                                           name=req.first("name"))
    except (plan_service.PlanError, ValueError) as exc:
        return Response(plan_views.new_plan(req.session, profiles, preselected=profile_id,
                                            error=str(exc), notice=req.notice()), 400)
    return redirect_notice(f"/plans/{plan_id}", "Plan generated. Review and accept it when you are happy.")


@route("GET", r"/plans/(?P<plan_id>[0-9a-f-]+)")
def plan_detail(req, plan_id):
    if (r := _require(req)):
        return r
    plan = plan_service.get_plan(req.con, req.user_id, plan_id)
    if not plan:
        return Response(Handler._not_found(req.handler), 404)
    return plan_views.plan_detail(req.session, plan, notice=req.notice())


@route("POST", r"/plans/(?P<plan_id>[0-9a-f-]+)/status")
def plan_status(req, plan_id):
    if (r := _require(req)):
        return r
    status = req.first("status")
    plan_service.set_plan_status(req.con, req.user_id, plan_id, status)
    return redirect_notice(f"/plans/{plan_id}",
                           "Plan accepted." if status == "active" else "Plan updated.")


@route("POST", r"/plans/(?P<plan_id>[0-9a-f-]+)/delete")
def plan_delete(req, plan_id):
    if (r := _require(req)):
        return r
    plan_service.delete_plan(req.con, req.user_id, plan_id)
    return redirect_notice("/plans", "Plan deleted.")


@route("GET", r"/plans/(?P<plan_id>[0-9a-f-]+)/grocery")
def grocery(req, plan_id):
    if (r := _require(req)):
        return r
    plan = plan_service.get_plan(req.con, req.user_id, plan_id)
    if not plan:
        return Response(Handler._not_found(req.handler), 404)
    items = plan_service.get_grocery(req.con, req.user_id, plan_id)
    return plan_views.grocery_view(req.session, plan, items, notice=req.notice())


@route("POST", r"/plans/(?P<plan_id>[0-9a-f-]+)/grocery/generate")
def grocery_generate(req, plan_id):
    if (r := _require(req)):
        return r
    try:
        count = plan_service.generate_grocery(req.con, req.user_id, plan_id)
    except plan_service.PlanError as exc:
        return redirect_notice(f"/plans/{plan_id}/grocery", str(exc))
    message = (f"{count} grocery item(s) built." if count else
               "No ingredients found. Ingredients are optional - add them to foods to build a list.")
    return redirect_notice(f"/plans/{plan_id}/grocery", message)


@route("POST", r"/plans/(?P<plan_id>[0-9a-f-]+)/grocery/(?P<item_id>[0-9a-f-]+)/toggle")
def grocery_toggle(req, plan_id, item_id):
    if (r := _require(req)):
        return r
    plan_service.toggle_grocery(req.con, req.user_id, item_id)
    return redirect(f"/plans/{plan_id}/grocery")


@route("GET", r"/plans/(?P<plan_id>[0-9a-f-]+)/meals/(?P<meal_id>[0-9a-f-]+)")
def meal_detail(req, plan_id, meal_id):
    if (r := _require(req)):
        return r
    meal = plan_service.get_meal(req.con, req.user_id, meal_id)
    if not meal or meal["plan_id"] != plan_id:
        return Response(Handler._not_found(req.handler), 404)
    return plan_views.meal_detail(req.session, meal, notice=req.notice())


@route("POST", r"/plans/(?P<plan_id>[0-9a-f-]+)/meals/(?P<meal_id>[0-9a-f-]+)/foods/(?P<planned_food_id>[0-9a-f-]+)/adjust")
def meal_food_adjust(req, plan_id, meal_id, planned_food_id):
    if (r := _require(req)):
        return r
    try:
        plan_service.adjust_portion(req.con, req.user_id, planned_food_id, req.first("grams"))
    except plan_service.PlanError as exc:
        meal = plan_service.get_meal(req.con, req.user_id, meal_id)
        if not meal:
            return Response(Handler._not_found(req.handler), 404)
        return Response(plan_views.meal_detail(req.session, meal, error=str(exc)), 400)
    return redirect_notice(f"/plans/{plan_id}/meals/{meal_id}", "Portion saved.")


@route("GET", r"/plans/(?P<plan_id>[0-9a-f-]+)/meals/(?P<meal_id>[0-9a-f-]+)/foods/(?P<planned_food_id>[0-9a-f-]+)/replace")
def replace_food_page(req, plan_id, meal_id, planned_food_id):
    if (r := _require(req)):
        return r
    data = plan_service.meal_alternatives(req.con, req.user_id, planned_food_id)
    if not data:
        return Response(Handler._not_found(req.handler), 404)
    return plan_views.replace_view(req.session, data, notice=req.notice())


@route("POST", r"/plans/(?P<plan_id>[0-9a-f-]+)/meals/(?P<meal_id>[0-9a-f-]+)/foods/(?P<planned_food_id>[0-9a-f-]+)/replace")
def replace_food_submit(req, plan_id, meal_id, planned_food_id):
    if (r := _require(req)):
        return r
    try:
        plan_service.replace_food(req.con, req.user_id, planned_food_id, req.first("food_item_id"))
    except plan_service.PlanError as exc:
        data = plan_service.meal_alternatives(req.con, req.user_id, planned_food_id)
        if not data:
            return Response(Handler._not_found(req.handler), 404)
        return Response(plan_views.replace_view(req.session, data, error=str(exc)), 400)
    return redirect_notice(f"/plans/{plan_id}/meals/{meal_id}", "Food replaced. Other foods kept their portions.")


@route("POST", r"/plans/(?P<plan_id>[0-9a-f-]+)/meals/(?P<meal_id>[0-9a-f-]+)/rebalance")
def meal_rebalance(req, plan_id, meal_id):
    if (r := _require(req)):
        return r
    if not plan_service.rebalance_meal(req.con, req.user_id, meal_id):
        return Response(Handler._not_found(req.handler), 404)
    return redirect_notice(f"/plans/{plan_id}/meals/{meal_id}", "Meal rebalanced.")


@route("POST", r"/plans/(?P<plan_id>[0-9a-f-]+)/rename")
def plan_rename(req, plan_id):
    if (r := _require(req)):
        return r
    name = (req.first("name") or "").strip()
    if name:
        req.con.execute("UPDATE meal_plans SET name = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                        (name[:120], db.now_iso(), plan_id, req.user_id))
        req.con.commit()
    return redirect_notice(f"/plans/{plan_id}", "Plan renamed.")


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

@route("GET", r"/settings")
def settings_page(req):
    if (r := _require(req)):
        return r
    profiles = profile_service.list_profiles(req.con, req.user_id)
    return settings_views.settings(req.session, profiles, _stats(req.con, req.user_id),
                                   notice=req.notice())


@route("POST", r"/settings/password")
def settings_password(req):
    if (r := _require(req)):
        return r
    current = req.first("current_password") or ""
    new = req.first("new_password") or ""
    row = req.con.execute("SELECT password_hash FROM users WHERE id = ?", (req.user_id,)).fetchone()
    error = None
    if not row or not auth.verify_password(current, row["password_hash"]):
        error = "Current password is incorrect."
    elif auth.password_problem(new):
        error = auth.password_problem(new)
    if error:
        profiles = profile_service.list_profiles(req.con, req.user_id)
        return Response(settings_views.settings(req.session, profiles,
                                                _stats(req.con, req.user_id), error=error), 400)
    req.con.execute("UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                    (auth.hash_password(new), db.now_iso(), req.user_id))
    req.con.execute("DELETE FROM sessions WHERE user_id = ?", (req.user_id,))
    req.con.commit()
    req.add_cookie(_cookie(auth.COOKIE_NAME, "", max_age=0))
    return redirect_notice("/login", "Password changed. Sign in again.")


@route("POST", r"/settings/delete")
def settings_delete(req):
    if (r := _require(req)):
        return r
    password = req.first("password") or ""
    row = req.con.execute("SELECT password_hash FROM users WHERE id = ?", (req.user_id,)).fetchone()
    if not row or not auth.verify_password(password, row["password_hash"]):
        profiles = profile_service.list_profiles(req.con, req.user_id)
        return Response(settings_views.settings(req.session, profiles,
                                                _stats(req.con, req.user_id),
                                                error="Password is incorrect; account not deleted."), 400)
    req.con.execute("DELETE FROM users WHERE id = ?", (req.user_id,))
    req.con.commit()
    req.add_cookie(_cookie(auth.COOKIE_NAME, "", max_age=0))
    return redirect_notice("/signup", "Account deleted.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Diet Mixer web server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", default="data/dietmixer.db")
    args = parser.parse_args(argv)
    db.init_db(args.db)
    server = make_server(args.db, args.host, args.port)
    server.throttle = auth.LoginThrottle()
    print(f"Diet Mixer running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
