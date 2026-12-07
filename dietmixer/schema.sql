-- Diet Mixer MVP schema (SQLite).
-- Mirrors docs/04-data-model.md, with a self-contained auth table set and a
-- shared reference_foods table for the bundled nutrition seed library.
-- All timestamps are UTC ISO-8601 text. All ids are app-generated UUIDs.

CREATE TABLE IF NOT EXISTS users (
  id            TEXT PRIMARY KEY,
  email         TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  created_at    TEXT NOT NULL,
  updated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  csrf_token TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_user_idx ON sessions(user_id);
CREATE INDEX IF NOT EXISTS sessions_expiry_idx ON sessions(expires_at);

CREATE TABLE IF NOT EXISTS person_profiles (
  id                     TEXT PRIMARY KEY,
  user_id                TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  display_name           TEXT NOT NULL,
  date_of_birth          TEXT,
  dob_is_approximate     INTEGER NOT NULL DEFAULT 0,
  sex                    TEXT CHECK (sex IN ('male','female','other','prefer_not_to_say')),
  height_cm              REAL CHECK (height_cm BETWEEN 50 AND 250),
  weight_kg              REAL CHECK (weight_kg BETWEEN 20 AND 400),
  goal_weight_kg         REAL CHECK (goal_weight_kg BETWEEN 20 AND 400),
  activity_level         TEXT NOT NULL DEFAULT 'moderate'
                         CHECK (activity_level IN ('sedentary','light','moderate','active','very_active')),
  exercise_days_per_week INTEGER CHECK (exercise_days_per_week BETWEEN 0 AND 14),
  goal                   TEXT NOT NULL DEFAULT 'general_health'
                         CHECK (goal IN ('fat_loss','maintenance','muscle_gain','general_health')),
  dietary_preference     TEXT NOT NULL DEFAULT 'non_vegetarian'
                         CHECK (dietary_preference IN ('vegan','vegetarian','ovo_vegetarian','non_vegetarian')),
  health_notes           TEXT,
  needs_clinical_guidance INTEGER NOT NULL DEFAULT 0,
  target_mode            TEXT NOT NULL DEFAULT 'auto' CHECK (target_mode IN ('auto','manual')),
  bmr_kcal               REAL,
  tdee_kcal              REAL,
  energy_target_kcal     REAL,
  protein_target_g       REAL,
  fat_target_g           REAL,
  carbs_target_g         REAL,
  fibre_target_g         REAL,
  target_overrides       TEXT NOT NULL DEFAULT '{}',
  target_explanation     TEXT,
  avatar_color           TEXT,
  is_default             INTEGER NOT NULL DEFAULT 0,
  created_at             TEXT NOT NULL,
  updated_at             TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS person_profiles_user_idx ON person_profiles(user_id);

CREATE TABLE IF NOT EXISTS profile_allergens (
  person_profile_id TEXT NOT NULL REFERENCES person_profiles(id) ON DELETE CASCADE,
  allergen          TEXT NOT NULL,
  PRIMARY KEY (person_profile_id, allergen)
);

CREATE TABLE IF NOT EXISTS profile_disliked_foods (
  person_profile_id TEXT NOT NULL REFERENCES person_profiles(id) ON DELETE CASCADE,
  food_item_id      TEXT NOT NULL REFERENCES food_items(id) ON DELETE CASCADE,
  PRIMARY KEY (person_profile_id, food_item_id)
);

CREATE TABLE IF NOT EXISTS planning_settings (
  id                            TEXT PRIMARY KEY,
  user_id                       TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  person_profile_id             TEXT NOT NULL UNIQUE REFERENCES person_profiles(id) ON DELETE CASCADE,
  calorie_uncertainty_allowance REAL NOT NULL DEFAULT 0.20
                                CHECK (calorie_uncertainty_allowance BETWEEN 0 AND 1),
  uncertainty_applies_to        TEXT NOT NULL DEFAULT '["estimated"]',
  meal_structure                TEXT NOT NULL DEFAULT
    '[{"category":"breakfast","share":0.25},{"category":"lunch","share":0.35},{"category":"dinner","share":0.30},{"category":"snacks","share":0.10}]',
  variety_preference            TEXT NOT NULL DEFAULT 'balanced'
                                CHECK (variety_preference IN ('low','balanced','high')),
  max_prep_minutes              INTEGER,
  avoid_repeats_days            INTEGER NOT NULL DEFAULT 2,
  created_at                    TEXT NOT NULL,
  updated_at                    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS food_items (
  id                    TEXT PRIMARY KEY,
  user_id               TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name                  TEXT NOT NULL,
  description           TEXT,
  cuisine               TEXT,
  preparation_type      TEXT NOT NULL DEFAULT 'other'
                        CHECK (preparation_type IN ('homemade','restaurant','packaged','other')),
  preparation_state     TEXT NOT NULL DEFAULT 'prepared'
                        CHECK (preparation_state IN ('raw','cooked','boiled','steamed','fried','grilled','roasted','baked','prepared','other')),
  dietary_type          TEXT NOT NULL
                        CHECK (dietary_type IN ('vegan','vegetarian','ovo_vegetarian','non_vegetarian')),
  brand_or_restaurant   TEXT,
  default_serving_grams REAL CHECK (default_serving_grams > 0),
  favourite             INTEGER NOT NULL DEFAULT 0,
  notes                 TEXT,
  source_input          TEXT,
  allergens_reviewed    INTEGER NOT NULL DEFAULT 0,
  is_archived           INTEGER NOT NULL DEFAULT 0,
  created_at            TEXT NOT NULL,
  updated_at            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS food_items_user_idx ON food_items(user_id, is_archived);

CREATE TABLE IF NOT EXISTS food_categories (
  food_item_id TEXT NOT NULL REFERENCES food_items(id) ON DELETE CASCADE,
  category     TEXT NOT NULL CHECK (category IN ('breakfast','lunch','dinner','snacks')),
  PRIMARY KEY (food_item_id, category)
);
CREATE INDEX IF NOT EXISTS food_categories_category_idx ON food_categories(category);

CREATE TABLE IF NOT EXISTS food_tags (
  food_item_id TEXT NOT NULL REFERENCES food_items(id) ON DELETE CASCADE,
  tag          TEXT NOT NULL,
  PRIMARY KEY (food_item_id, tag)
);

CREATE TABLE IF NOT EXISTS food_allergens (
  food_item_id TEXT NOT NULL REFERENCES food_items(id) ON DELETE CASCADE,
  allergen     TEXT NOT NULL,
  PRIMARY KEY (food_item_id, allergen)
);

CREATE TABLE IF NOT EXISTS food_servings (
  id                     TEXT PRIMARY KEY,
  food_item_id           TEXT NOT NULL REFERENCES food_items(id) ON DELETE CASCADE,
  serving_name           TEXT NOT NULL,
  estimated_weight_grams REAL NOT NULL CHECK (estimated_weight_grams > 0),
  confidence             TEXT NOT NULL DEFAULT 'estimated' CHECK (confidence IN ('verified','estimated')),
  is_default             INTEGER NOT NULL DEFAULT 0,
  sort_order             INTEGER NOT NULL DEFAULT 0,
  UNIQUE (food_item_id, serving_name)
);

CREATE TABLE IF NOT EXISTS food_ingredients (
  id              TEXT PRIMARY KEY,
  food_item_id    TEXT NOT NULL REFERENCES food_items(id) ON DELETE CASCADE,
  ingredient_name TEXT NOT NULL,
  quantity        REAL,
  unit            TEXT,
  note            TEXT
);

CREATE TABLE IF NOT EXISTS nutrition_sources (
  id             TEXT PRIMARY KEY,
  source_name    TEXT NOT NULL,
  source_type    TEXT NOT NULL,
  source_url     TEXT,
  retrieval_date TEXT,
  license_note   TEXT,
  metadata       TEXT NOT NULL DEFAULT '{}',
  created_by     TEXT REFERENCES users(id) ON DELETE SET NULL,
  created_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS nutrition_profiles (
  id                       TEXT PRIMARY KEY,
  food_item_id             TEXT NOT NULL REFERENCES food_items(id) ON DELETE CASCADE,
  source_id                TEXT REFERENCES nutrition_sources(id) ON DELETE RESTRICT,
  calories_per_100g        REAL CHECK (calories_per_100g >= 0),
  protein_g_per_100g       REAL CHECK (protein_g_per_100g >= 0),
  carbs_g_per_100g         REAL CHECK (carbs_g_per_100g >= 0),
  fat_g_per_100g           REAL CHECK (fat_g_per_100g >= 0),
  fibre_g_per_100g         REAL CHECK (fibre_g_per_100g >= 0),
  saturated_fat_g_per_100g REAL,
  sugar_g_per_100g         REAL,
  sodium_mg_per_100g       REAL,
  optional_nutrients       TEXT NOT NULL DEFAULT '{}',
  serving_basis            TEXT NOT NULL DEFAULT '100 g edible portion',
  source_values            TEXT NOT NULL,
  field_overrides          TEXT NOT NULL DEFAULT '{}',
  source_prep_state        TEXT,
  confidence               TEXT NOT NULL CHECK (confidence IN ('verified','calculated','estimated')),
  data_status              TEXT NOT NULL DEFAULT 'pending_approval'
                           CHECK (data_status IN ('draft','pending_approval','approved','rejected','superseded')),
  approved_by_user         INTEGER NOT NULL DEFAULT 0,
  approved_at              TEXT,
  verified_at              TEXT,
  is_current               INTEGER NOT NULL DEFAULT 1,
  created_by               TEXT REFERENCES users(id) ON DELETE SET NULL,
  created_at               TEXT NOT NULL,
  updated_at               TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS nutrition_profiles_one_current
  ON nutrition_profiles(food_item_id) WHERE is_current = 1;

CREATE TABLE IF NOT EXISTS nutrition_revisions (
  id                   TEXT PRIMARY KEY,
  nutrition_profile_id TEXT NOT NULL REFERENCES nutrition_profiles(id) ON DELETE CASCADE,
  previous_values      TEXT NOT NULL,
  updated_values       TEXT NOT NULL,
  change_reason        TEXT,
  changed_by           TEXT REFERENCES users(id) ON DELETE SET NULL,
  changed_at           TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS nutrition_revisions_profile_idx
  ON nutrition_revisions(nutrition_profile_id, changed_at);

CREATE TABLE IF NOT EXISTS food_candidates (
  id               TEXT PRIMARY KEY,
  user_id          TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  raw_input        TEXT NOT NULL,
  input_mode       TEXT NOT NULL DEFAULT 'text' CHECK (input_mode IN ('text','voice')),
  parsed           TEXT NOT NULL,
  parser           TEXT NOT NULL,
  status           TEXT NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending','accepted','rejected','merged')),
  accepted_food_id TEXT REFERENCES food_items(id) ON DELETE SET NULL,
  created_at       TEXT NOT NULL,
  updated_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS food_candidates_user_idx ON food_candidates(user_id, status);

CREATE TABLE IF NOT EXISTS meal_plans (
  id                    TEXT PRIMARY KEY,
  user_id               TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  person_profile_id     TEXT NOT NULL REFERENCES person_profiles(id) ON DELETE CASCADE,
  name                  TEXT NOT NULL,
  start_date            TEXT NOT NULL,
  duration_days         INTEGER NOT NULL CHECK (duration_days IN (3,5,7)),
  status                TEXT NOT NULL DEFAULT 'draft'
                        CHECK (status IN ('draft','active','completed','archived')),
  settings_snapshot     TEXT NOT NULL,
  target_snapshot       TEXT NOT NULL,
  current_plan_revision INTEGER NOT NULL DEFAULT 1,
  created_at            TEXT NOT NULL,
  updated_at            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS meal_plans_user_idx ON meal_plans(user_id, status);
CREATE INDEX IF NOT EXISTS meal_plans_profile_idx ON meal_plans(person_profile_id);

CREATE TABLE IF NOT EXISTS planned_meals (
  id            TEXT PRIMARY KEY,
  meal_plan_id  TEXT NOT NULL REFERENCES meal_plans(id) ON DELETE CASCADE,
  meal_date     TEXT NOT NULL,
  meal_category TEXT NOT NULL CHECK (meal_category IN ('breakfast','lunch','dinner','snacks')),
  order_index   INTEGER NOT NULL DEFAULT 0,
  share         REAL NOT NULL DEFAULT 0,
  notes         TEXT,
  UNIQUE (meal_plan_id, meal_date, meal_category, order_index)
);
CREATE INDEX IF NOT EXISTS planned_meals_plan_date_idx ON planned_meals(meal_plan_id, meal_date);

CREATE TABLE IF NOT EXISTS planned_foods (
  id                 TEXT PRIMARY KEY,
  planned_meal_id    TEXT NOT NULL REFERENCES planned_meals(id) ON DELETE CASCADE,
  food_item_id       TEXT REFERENCES food_items(id) ON DELETE SET NULL,
  food_name_snapshot TEXT NOT NULL,
  quantity_grams     REAL NOT NULL CHECK (quantity_grams > 0),
  serving_name       TEXT,
  serving_quantity   REAL,
  portion_status     TEXT NOT NULL DEFAULT 'calculated'
                     CHECK (portion_status IN ('calculated','user_adjusted')),
  nutrition_snapshot TEXT NOT NULL,
  snapshot_at        TEXT NOT NULL,
  sort_order         INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS planned_foods_meal_idx ON planned_foods(planned_meal_id);

CREATE TABLE IF NOT EXISTS grocery_items (
  id              TEXT PRIMARY KEY,
  meal_plan_id    TEXT NOT NULL REFERENCES meal_plans(id) ON DELETE CASCADE,
  name            TEXT NOT NULL,
  quantity        REAL,
  unit            TEXT,
  category        TEXT,
  checked         INTEGER NOT NULL DEFAULT 0,
  source_food_ids TEXT NOT NULL DEFAULT '[]',
  UNIQUE (meal_plan_id, name, unit)
);

-- Shared, bundled reference library used for food matching. Users approve a
-- match into their own food_items + nutrition_profiles; they never plan
-- directly from this table.
CREATE TABLE IF NOT EXISTS reference_foods (
  id                    TEXT PRIMARY KEY,
  name                  TEXT NOT NULL,
  aliases               TEXT NOT NULL DEFAULT '[]',
  cuisine               TEXT,
  categories            TEXT NOT NULL DEFAULT '[]',
  dietary_type          TEXT NOT NULL,
  preparation_type      TEXT NOT NULL DEFAULT 'other',
  preparation_state     TEXT NOT NULL DEFAULT 'prepared',
  calories_per_100g     REAL,
  protein_g_per_100g    REAL,
  carbs_g_per_100g      REAL,
  fat_g_per_100g        REAL,
  fibre_g_per_100g      REAL,
  source_id             TEXT REFERENCES nutrition_sources(id) ON DELETE SET NULL,
  confidence            TEXT NOT NULL DEFAULT 'estimated'
                        CHECK (confidence IN ('verified','calculated','estimated')),
  default_serving_grams REAL,
  servings              TEXT NOT NULL DEFAULT '[]',
  note                  TEXT,
  UNIQUE (name)
);
