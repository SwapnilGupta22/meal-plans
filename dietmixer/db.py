"""SQLite access, schema initialisation and reference-data seeding."""

from __future__ import annotations

import datetime as _dt
import json
import pathlib
import sqlite3
import uuid

from . import seed_data

SCHEMA_PATH = pathlib.Path(__file__).with_name("schema.sql")


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def today_iso() -> str:
    return _dt.date.today().isoformat()


def new_id() -> str:
    return str(uuid.uuid4())


def connect(db_path: str | pathlib.Path) -> sqlite3.Connection:
    """Open a connection configured for the app (per-thread, WAL, FKs on)."""
    con = sqlite3.connect(str(db_path), timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 5000")
    con.execute("PRAGMA journal_mode = WAL")
    return con


def init_db(db_path: str | pathlib.Path, seed: bool = True) -> None:
    path = pathlib.Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = connect(path)
    try:
        con.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        if seed:
            seed_reference(con)
        con.commit()
    finally:
        con.close()


def seed_reference(con: sqlite3.Connection) -> None:
    """Idempotently insert the shared nutrition sources and reference foods."""
    now = now_iso()
    for src in (seed_data.SEED_SOURCE, seed_data.MANUAL_SOURCE):
        con.execute(
            """INSERT OR IGNORE INTO nutrition_sources
               (id, source_name, source_type, source_url, retrieval_date,
                license_note, metadata, created_by, created_at)
               VALUES (?,?,?,?,?,?,'{}',NULL,?)""",
            (src["id"], src["name"], src["type"], src["url"], today_iso(),
             src["license"], now),
        )
    existing = {r["name"] for r in con.execute("SELECT name FROM reference_foods")}
    for index, food in enumerate(seed_data.REFERENCE_FOODS, start=1):
        if food["name"] in existing:
            continue
        con.execute(
            """INSERT INTO reference_foods
               (id, name, aliases, cuisine, categories, dietary_type,
                preparation_type, preparation_state, calories_per_100g,
                protein_g_per_100g, carbs_g_per_100g, fat_g_per_100g,
                fibre_g_per_100g, source_id, confidence,
                default_serving_grams, servings, note)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                f"ref_{index:03d}", food["name"], json.dumps(food["aliases"]),
                food["cuisine"], json.dumps(food["categories"]), food["dietary_type"],
                food["preparation_type"], food["preparation_state"],
                food["calories_per_100g"], food["protein_g_per_100g"],
                food["carbs_g_per_100g"], food["fat_g_per_100g"],
                food["fibre_g_per_100g"], seed_data.SEED_SOURCE["id"],
                "estimated", food["default_serving_grams"],
                json.dumps(food["servings"]), food["note"],
            ),
        )


def row_to_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def rows_to_dicts(rows) -> list[dict]:
    return [dict(r) for r in rows]


def json_load(value, default):
    if value is None or value == "":
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default
