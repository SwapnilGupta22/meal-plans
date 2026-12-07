"""HTTP-level integration tests against a real server and SQLite database.

Covers the core acceptance flows plus the two-account isolation and CSRF
boundaries required by the council conditions. No browser is needed.
"""

import http.cookiejar
import json
import re
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from dietmixer import db
from dietmixer.web import make_server


class Client:
    def __init__(self, base):
        self.base = base
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar))
        self.last_url = None
        self.last_html = None

    def csrf(self):
        for cookie in self.jar:
            if cookie.name == "dm_csrf":
                return cookie.value
        return ""

    def get(self, path):
        try:
            response = self.opener.open(self.base + path)
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode(), exc.geturl()
        body = response.read().decode()
        self.last_url, self.last_html = response.geturl(), body
        return response.status, body, self.last_url

    def post(self, path, data, include_csrf=True):
        payload = {k: v for k, v in data.items()}
        if include_csrf:
            payload["csrf"] = self.csrf()
        request = urllib.request.Request(
            self.base + path,
            data=urllib.parse.urlencode(payload, doseq=True).encode(),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        try:
            response = self.opener.open(request)
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode(), exc.geturl()
        body = response.read().decode()
        self.last_url, self.last_html = response.geturl(), body
        return response.status, body, self.last_url


class WebFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="dietmixer-test-")
        cls.db_path = str(Path(cls.tmp) / "test.db")
        db.init_db(cls.db_path)
        cls.server = make_server(cls.db_path, "127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def new_client(self):
        return Client(self.base)

    def signup(self, client, email=None):
        email = email or f"user-{uuid.uuid4().hex[:8]}@example.com"
        client.get("/signup")
        status, body, url = client.post("/signup", {
            "email": email, "password": "correct-horse", "password2": "correct-horse"})
        self.assertEqual(status, 200, body[:500])
        self.assertIn("/people/new", url)
        return email

    def create_person(self, client, name="Meera", **overrides):
        data = {
            "display_name": name, "age": "52", "sex": "female",
            "height_cm": "160", "weight_kg": "68", "activity_level": "moderate",
            "goal": "fat_loss", "dietary_preference": "vegetarian", "target_mode": "auto",
        }
        data.update(overrides)
        status, body, url = client.post("/people/new", data)
        self.assertEqual(status, 200, body[:800])
        match = re.search(r"/people/([0-9a-f-]{36})", url)
        self.assertIsNotNone(match, url)
        return match.group(1)

    def add_food_text(self, client, text):
        client.get("/foods/add")
        status, body, url = client.post("/foods/add", {"food_text": text})
        self.assertEqual(status, 200, body[:500])
        self.assertIn("/foods/review", url)

    def approve_next(self, client, name, kcal="160", protein="3.5", carbs="25",
                     fat="5.2", fibre="2.2", categories=("breakfast",),
                     dietary="vegetarian", serving_name="bowl", serving_grams="180"):
        status, body, url = client.get("/foods/review")
        self.assertEqual(status, 200)
        match = re.search(r'action="/foods/candidates/([0-9a-f-]+)/approve"', body)
        self.assertIsNotNone(match, "no pending candidate form found")
        candidate_id = match.group(1)
        status, body, url = client.post(f"/foods/candidates/{candidate_id}/approve", {
            "name": name, "calories": kcal, "protein": protein, "carbs": carbs,
            "fat": fat, "fibre": fibre, "categories": list(categories),
            "dietary_type": dietary, "preparation_type": "homemade",
            "preparation_state": "cooked", "source_id": "src_seed_estimate",
            "confidence": "estimated", "serving_name": serving_name,
            "serving_grams": serving_grams, "default_serving_grams": serving_grams,
            "allergens_reviewed": "1",
        })
        self.assertEqual(status, 200, body[:800])
        return candidate_id

    def make_full_plan(self, client, person_id, days=3):
        status, body, url = client.post("/plans/new", {
            "person_profile_id": person_id, "duration_days": str(days),
            "start_date": "2026-12-08", "name": "Test plan",
        })
        self.assertEqual(status, 200, body[:800])
        match = re.search(r"/plans/([0-9a-f-]{36})", url)
        self.assertIsNotNone(match, url)
        return match.group(1)

    def test_full_acceptance_flow_and_isolation(self):
        alice = self.new_client()
        email_a = self.signup(alice)
        person_a = self.create_person(alice, "Meera")

        # Targets were estimated from the profile.
        _, body, _ = alice.get(f"/people/{person_a}")
        self.assertIn("Energy", body)
        self.assertIn("Protein", body)

        # Add two foods in one text entry, review each independently.
        self.add_food_text(alice, "vegetable poha and boiled egg")
        self.approve_next(alice, "Vegetable poha")
        self.approve_next(alice, "Boiled egg", kcal="155", protein="13", carbs="1.1",
                          fat="11", fibre="0", dietary="ovo_vegetarian",
                          serving_name="piece", serving_grams="50")

        _, foods_page, _ = alice.get("/foods")
        self.assertIn("Vegetable poha", foods_page)
        self.assertIn("Boiled egg", foods_page)

        plan_a = self.make_full_plan(alice, person_a, days=3)
        _, plan_page, _ = alice.get(f"/plans/{plan_a}")
        self.assertIn("Breakfast", plan_page)
        self.assertIn("planning buffer", plan_page)
        self.assertIn("conservative", plan_page)

        # Open the first meal and adjust a portion.
        meal_match = re.search(rf'href="(/plans/{plan_a}/meals/[0-9a-f-]+)"', plan_page)
        self.assertIsNotNone(meal_match)
        meal_url = meal_match.group(1)
        _, meal_page, _ = alice.get(meal_url)
        adjust_match = re.search(r'action="([^"]+/adjust)"', meal_page)
        self.assertIsNotNone(adjust_match)
        adjust_action = adjust_match.group(1)
        pf_id = re.search(r"/foods/([0-9a-f-]+)/adjust", adjust_action).group(1)

        # Record every other planned food's grams before editing.
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        others_before = {r["id"]: r["quantity_grams"] for r in con.execute(
            "SELECT id, quantity_grams FROM planned_foods WHERE id != ?", (pf_id,))}
        con.close()

        status, body, url = alice.post(adjust_action, {"grams": "125"})
        self.assertEqual(status, 200, body[:400])
        self.assertIn("Portion saved", body)

        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        updated = con.execute("SELECT quantity_grams, portion_status FROM planned_foods WHERE id = ?",
                              (pf_id,)).fetchone()
        self.assertEqual(updated["quantity_grams"], 125)
        self.assertEqual(updated["portion_status"], "user_adjusted")
        others_after = {r["id"]: r["quantity_grams"] for r in con.execute(
            "SELECT id, quantity_grams FROM planned_foods WHERE id != ?", (pf_id,))}
        con.close()
        self.assertEqual(others_before, others_after, "adjusting one portion changed others")

        # Replace a different food; all other planned foods must remain identical.
        _, meal_page, _ = alice.get(meal_url)
        replace_match = re.search(r'href="([^"]+/replace)"', meal_page)
        self.assertIsNotNone(replace_match)
        _, replace_page, _ = alice.get(replace_match.group(1))
        replace_form = re.search(
            r'action="([^"]+/replace)"[^>]*>\s*<input type="hidden" name="food_item_id" value="([0-9a-f-]+)"',
            replace_page, re.S)
        if replace_form:
            target = re.search(r"/foods/([0-9a-f-]+)/replace", replace_form.group(1)).group(1)
            con = sqlite3.connect(self.db_path)
            con.row_factory = sqlite3.Row
            before = {r["id"]: (r["food_item_id"], r["quantity_grams"]) for r in con.execute(
                "SELECT id, food_item_id, quantity_grams FROM planned_foods WHERE id != ?", (target,))}
            con.close()
            status, body, url = alice.post(replace_form.group(1),
                                           {"food_item_id": replace_form.group(2)})
            self.assertEqual(status, 200, body[:400])
            self.assertIn("Food replaced", body)
            con = sqlite3.connect(self.db_path)
            con.row_factory = sqlite3.Row
            after = {r["id"]: (r["food_item_id"], r["quantity_grams"]) for r in con.execute(
                "SELECT id, food_item_id, quantity_grams FROM planned_foods WHERE id != ?", (target,))}
            con.close()
            self.assertEqual(before, after, "replacing one food changed other foods")

        # A second person gets different targets from the same library.
        person_b = self.create_person(alice, "Arjun", sex="male", age="24",
                                      height_cm="178", weight_kg="76",
                                      activity_level="active", goal="muscle_gain",
                                      dietary_preference="non_vegetarian")
        _, profile_b, _ = alice.get(f"/people/{person_b}")
        self.assertIn("Energy", profile_b)
        plan_b = self.make_full_plan(alice, person_b, days=3)
        self.assertNotEqual(plan_a, plan_b)
        _, plan_b_page, _ = alice.get(f"/plans/{plan_b}")
        self.assertIn("Arjun", plan_b_page)

        # Another account cannot read any of Alice's data.
        bob = self.new_client()
        self.signup(bob)
        for path in (f"/plans/{plan_a}", f"/people/{person_a}", "/foods"):
            status, body, _ = bob.get(path)
            if path == "/foods":
                self.assertEqual(status, 200)
                self.assertNotIn("Vegetable poha", body)
            else:
                self.assertEqual(status, 404, f"{path} leaked to another account")

        # CSRF: a POST without the token is rejected.
        _, _, _ = alice.get("/foods/add")
        status, body, _ = alice.post("/foods/add", {"food_text": "poha"},
                                     include_csrf=False)
        self.assertEqual(status, 403)

        # Unauthenticated pages redirect to login.
        anonymous = self.new_client()
        _, _, url = anonymous.get("/plans")
        self.assertIn("/login", url)


if __name__ == "__main__":
    unittest.main()
