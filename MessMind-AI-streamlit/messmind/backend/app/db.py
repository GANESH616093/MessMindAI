"""SQLite access layer + schema. The schema is deliberately plain so real records can replace synthetic ones."""
import sqlite3
from contextlib import contextmanager
from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, full_name TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','manager','staff','student')),
  password_hash TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS dishes(
  id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, category TEXT NOT NULL DEFAULT 'other',
  serving_g REAL NOT NULL CHECK(serving_g>0), preference_score REAL DEFAULT 1.0, pref_prior REAL DEFAULT 1.0,
  status TEXT DEFAULT 'confirmed' CHECK(status IN ('confirmed','needs_confirmation')),
  is_veg INTEGER DEFAULT 1 CHECK(is_veg=1), active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS ingredients(
  id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, unit TEXT NOT NULL DEFAULT 'kg',
  stock REAL DEFAULT 0 CHECK(stock>=0), cost_per_unit REAL NOT NULL CHECK(cost_per_unit>=0), reorder_level REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS recipe_items(
  dish_id INTEGER REFERENCES dishes(id) ON DELETE CASCADE,
  ingredient_id INTEGER REFERENCES ingredients(id) ON DELETE CASCADE,
  qty_per_serving REAL NOT NULL CHECK(qty_per_serving>0), PRIMARY KEY(dish_id, ingredient_id));
CREATE TABLE IF NOT EXISTS menu(
  id INTEGER PRIMARY KEY, day_of_week INTEGER NOT NULL CHECK(day_of_week BETWEEN 0 AND 6),
  meal TEXT NOT NULL CHECK(meal IN ('breakfast','lunch','snacks','dinner')),
  dish_id INTEGER NOT NULL REFERENCES dishes(id) ON DELETE CASCADE, UNIQUE(day_of_week, meal, dish_id));
CREATE TABLE IF NOT EXISTS menu_overrides(
  id INTEGER PRIMARY KEY, date TEXT NOT NULL,
  meal TEXT NOT NULL CHECK(meal IN ('breakfast','lunch','snacks','dinner')),
  dish_id INTEGER NOT NULL REFERENCES dishes(id) ON DELETE CASCADE, note TEXT, UNIQUE(date, meal, dish_id));
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, date TEXT NOT NULL, name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('holiday','event','exam','break')), UNIQUE(date, name));
CREATE TABLE IF NOT EXISTS meal_records(
  id INTEGER PRIMARY KEY, date TEXT NOT NULL, meal TEXT NOT NULL, expected_attendance INTEGER,
  actual_attendance INTEGER NOT NULL CHECK(actual_attendance>=0), temp_c REAL, rain_mm REAL,
  is_synthetic INTEGER DEFAULT 0, recorded_by INTEGER, UNIQUE(date, meal));
CREATE TABLE IF NOT EXISTS dish_records(
  id INTEGER PRIMARY KEY, date TEXT NOT NULL, meal TEXT NOT NULL,
  dish_id INTEGER NOT NULL REFERENCES dishes(id) ON DELETE CASCADE,
  prepared_kg REAL NOT NULL, served_kg REAL NOT NULL, leftover_kg REAL NOT NULL,
  plate_waste_kg REAL DEFAULT 0, shortage_kg REAL DEFAULT 0, discarded_kg REAL DEFAULT 0,
  is_synthetic INTEGER DEFAULT 0, note TEXT, UNIQUE(date, meal, dish_id));
CREATE TABLE IF NOT EXISTS forecasts(
  date TEXT, meal TEXT, predicted_attendance REAL, low REAL, high REAL, model_name TEXT, data_source TEXT,
  kind TEXT DEFAULT 'forecast', created_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(date, meal));
CREATE TABLE IF NOT EXISTS forecast_dishes(
  date TEXT, meal TEXT, dish_id INTEGER, predicted_kg REAL, recommended_kg REAL, kind TEXT DEFAULT 'forecast',
  PRIMARY KEY(date, meal, dish_id));
CREATE TABLE IF NOT EXISTS feedback(
  id INTEGER PRIMARY KEY, user_id INTEGER, dish_id INTEGER REFERENCES dishes(id) ON DELETE CASCADE,
  date TEXT DEFAULT CURRENT_DATE, rating INTEGER CHECK(rating BETWEEN 1 AND 5),
  quality INTEGER CHECK(quality BETWEEN 1 AND 5), portion TEXT CHECK(portion IN ('small','ok','large')),
  satisfaction INTEGER CHECK(satisfaction BETWEEN 1 AND 5), comment TEXT, is_synthetic INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS purchases(
  id INTEGER PRIMARY KEY, ingredient_id INTEGER REFERENCES ingredients(id) ON DELETE CASCADE,
  date TEXT, qty REAL, cost REAL, note TEXT);
CREATE TABLE IF NOT EXISTS model_runs(
  id INTEGER PRIMARY KEY, trained_at TEXT, target TEXT, model_name TEXT, cv_rmse REAL, mae REAL, rmse REAL,
  r2 REAL, wape REAL, n_train INTEGER, n_test INTEGER, selected INTEGER, data_source TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE INDEX IF NOT EXISTS ix_dr_date ON dish_records(date);
CREATE INDEX IF NOT EXISTS ix_mr_date ON meal_records(date);
"""

DEFAULT_SETTINGS = {"default_buffer": "0.07", "hostel_capacity": "1200", "currency": "INR"}


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        c.execute("PRAGMA journal_mode=WAL")
    except sqlite3.DatabaseError:
        pass
    return c


@contextmanager
def db():
    c = connect()
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def init_db():
    with db() as c:
        c.executescript(SCHEMA)
        for k, v in DEFAULT_SETTINGS.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))


def rows(c, sql, p=()):
    return [dict(r) for r in c.execute(sql, p).fetchall()]


def one(c, sql, p=()):
    r = c.execute(sql, p).fetchone()
    return dict(r) if r else None


def setting(c, key, default=None):
    r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else default
