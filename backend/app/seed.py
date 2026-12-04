"""Database initialisation + SIMULATED dataset generator.

    python -m app.seed --reset            # create DB, demo users, demo menu, ~9 months of simulated records, train models
    python -m app.seed --reset --no-synthetic   # clean DB (use this when loading real university records)

IMPORTANT: every generated attendance / consumption / waste row has is_synthetic=1 and the UI labels it as simulated.
The weekly menu in data/menu_timetable.csv was transcribed from the university's timetable photograph; unclear names are
flagged status=needs_confirmation. Serving sizes and recipes (catalog.py) are estimates.
"""
import argparse, csv, math
from datetime import date, timedelta
import numpy as np
from . import ml, services
from .config import DATA_DIR, DB_PATH, MEALS, DAYS, HOSTEL_CAPACITY, MODEL_DIR
from .db import init_db, db, rows
from .security import hash_pw
from .catalog import ARCH, CATALOG, INGREDIENTS, UNCLEAR, take_of

USERS = [("admin", "System Admin", "admin", "admin123"), ("manager", "Mess Manager", "manager", "manager123"),
         ("staff", "Kitchen Staff", "staff", "staff123"), ("student", "Demo Student", "student", "student123")]

def _events(c, start, end, rng):
    n = (end - start).days + 1
    at = lambda f: start + timedelta(days=int(n * f))
    ev = []
    for y in {start.year, end.year}:
        for (m, d, name) in [(1, 26, "Republic Day"), (8, 15, "Independence Day"), (10, 2, "Gandhi Jayanti"), (12, 25, "Christmas")]:
            ev.append((date(y, m, d), name + " (holiday)", "holiday"))
    for i in rng.choice(n, size=max(2, n // 45), replace=False):
        ev.append((start + timedelta(days=int(i)), "Festival holiday (simulated)", "holiday"))
    for f, k in ((0.22, 14), (0.68, 14)):
        for j in range(k):
            ev.append((at(f) + timedelta(days=j), "Exam period (simulated)", "exam"))
    for j in range(10):
        ev.append((at(0.45) + timedelta(days=j), "Semester break (simulated)", "break"))
    for f in (0.12, 0.36, 0.58, 0.83):
        for j in range(2):
            ev.append((at(f) + timedelta(days=j), "Campus fest (simulated)", "event"))
    for d, name, kind in ev:
        if start <= d <= end:
            c.execute("INSERT OR IGNORE INTO events(date,name,kind) VALUES(?,?,?)", (d.isoformat(), name, kind))


def generate_synthetic(c, days=270, seed=42):
    """Simulated records: attendance depends on weekday, meal, events, weather and menu appeal, with autocorrelated noise;
    the 'manager' cooks from a simple rule-of-thumb so realistic leftovers and shortages appear."""
    rng = np.random.default_rng(seed)
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    _events(c, start, end, rng)
    ev = {}
    for r in rows(c, "SELECT date, kind FROM events"):
        ev.setdefault(r["date"], set()).add(r["kind"])
    dishes = {r["name"]: r for r in rows(c, "SELECT * FROM dishes")}
    cat_discard = {"beverage": .9, "curry": .65, "dal": .65, "rice": .6, "side": .7, "main": .6, "bread": .3, "snack": .5, "sweet": .4, "other": .5, "tiffin": .6, "chutney": .5, "fruit": .3}
    dow_mult = {"breakfast": {0: .82, 6: .9}, "lunch": {0: .93, 6: .95}, "snacks": {0: .9, 5: 1.05}, "dinner": {5: .93, 6: .96, 0: 1.03}}
    hist = {m: [] for m in MEALS}
    err = {m: 0.0 for m in MEALS}
    for i in range(days):
        d = start + timedelta(days=i)
        iso, dow = d.isoformat(), ml.dow_of(d)
        doy = d.timetuple().tm_yday
        temp = 24 + 12 * math.sin(2 * math.pi * (doy - 75) / 365) + rng.normal(0, 2.5)
        monsoon = d.month in (7, 8, 9)
        rain = float(rng.exponential(12)) if rng.random() < (0.35 if monsoon else 0.07) else 0.0
        kinds = ev.get(iso, set())
        for meal in MEALS:
            names = [r["name"] for r in rows(c, "SELECT d.name FROM menu m JOIN dishes d ON d.id=m.dish_id WHERE m.day_of_week=? AND m.meal=? AND d.active=1", (dow, meal))]
            appeal = float(np.mean([dishes[n]["pref_prior"] for n in names]))
            mult = dow_mult[meal].get(dow, 1.0) * (1 + 0.6 * (appeal - 1))
            if "holiday" in kinds: mult *= 0.7 if meal == "breakfast" else 0.8
            if "exam" in kinds: mult *= 1.10 if meal == "breakfast" else 1.06
            if "break" in kinds: mult *= 0.45
            if "event" in kinds: mult *= 1.1 if meal == "snacks" else 0.88
            if rain > 1: mult *= 1.04
            if temp > 38 and meal == "lunch": mult *= 0.96
            if temp < 10 and meal == "breakfast": mult *= 0.95
            err[meal] = 0.5 * err[meal] + rng.normal(0, 0.025)
            att = int(min(HOSTEL_CAPACITY, round(HOSTEL_CAPACITY * ml.BASE_RATE[meal] * mult * (1 + err[meal]))))
            h = hist[meal][-7:]
            exp = int(round((np.mean(h) if len(h) >= 7 else HOSTEL_CAPACITY * ml.BASE_RATE[meal]) * (1 + rng.normal(0, 0.02))))
            hist[meal].append(att)
            c.execute("INSERT OR REPLACE INTO meal_records(date,meal,expected_attendance,actual_attendance,temp_c,rain_mm,is_synthetic) VALUES(?,?,?,?,?,?,1)",
                      (iso, meal, exp, att, round(temp, 1), round(rain, 1)))
            for n in names:
                dish = dishes[n]
                pop = dish["pref_prior"]
                take = take_of(n)
                u = take * (pop ** 0.8) * float(np.exp(rng.normal(0, 0.06)))
                if "Tea" in n or n == "Coffee": u *= 1.25 if temp < 15 else (0.8 if temp > 35 else 1.0)
                if n in ("Lemon Water", "Rooh Afza", "Aam Panna"): u *= 1.3 if temp > 32 else 0.8
                if rain > 1 and dish["category"] == "snack": u *= 1.15
                if "holiday" in kinds: u *= 1.05
                demand = att * dish["serving_g"] * u / 1000.0
                prepared = exp * dish["serving_g"] * take * 0.95 / 1000.0 * (1 + max(0.0, rng.normal(0.10, 0.05)))
                served, short = min(prepared, demand), max(0.0, demand - prepared)
                left = prepared - served
                disc = left * min(1.0, max(0.0, cat_discard[dish["category"]] + rng.normal(0, 0.1)))
                plate = served * float(np.clip(0.13 - 0.07 * pop + rng.normal(0, 0.015), 0.01, 0.2))
                c.execute("INSERT OR REPLACE INTO dish_records(date,meal,dish_id,prepared_kg,served_kg,leftover_kg,plate_waste_kg,shortage_kg,discarded_kg,is_synthetic) VALUES(?,?,?,?,?,?,?,?,?,1)",
                          (iso, meal, dish["id"], *(round(x, 2) for x in (prepared, served, left, plate, short, disc))))
    # simulated survey feedback
    for n, dish in dishes.items():
        pop = dish["pref_prior"]
        for _ in range(int(rng.integers(8, 15))):
            r = int(np.clip(round(rng.normal(3.2 + 2.0 * (pop - 1), 0.9)), 1, 5))
            c.execute("INSERT INTO feedback(user_id,dish_id,date,rating,quality,portion,satisfaction,comment,is_synthetic) VALUES(NULL,?,?,?,?,?,?,?,1)",
                      (dish["id"], (end - timedelta(days=int(rng.integers(0, 60)))).isoformat(), r, int(np.clip(r + rng.integers(-1, 2), 1, 5)),
                       str(rng.choice(["small", "ok", "ok", "ok", "large"])), int(np.clip(r + rng.integers(-1, 2), 1, 5)), None))
    # demo stock levels from average daily use (Paneer deliberately low to demonstrate a shortage alert)
    use = rows(c, """SELECT ri.ingredient_id id, SUM(dr.prepared_kg*1000.0/d.serving_g*ri.qty_per_serving)/14.0 daily FROM dish_records dr
                     JOIN dishes d ON d.id=dr.dish_id JOIN recipe_items ri ON ri.dish_id=dr.dish_id WHERE dr.date>=? GROUP BY ri.ingredient_id""",
               ((end - timedelta(days=13)).isoformat(),))
    names = {r["id"]: r["name"] for r in rows(c, "SELECT id,name FROM ingredients")}
    for u in use:
        days_cover = 1.1 if names[u["id"]] == "Paneer" else float(rng.uniform(2.5, 5.0))
        c.execute("UPDATE ingredients SET stock=?, reorder_level=? WHERE id=?", (round(u["daily"] * days_cover, 1), round(u["daily"] * 1.0, 1), u["id"]))


def seed_database(days=270, reset=True, synthetic=True, train=True):
    if reset and DB_PATH.exists():
        DB_PATH.unlink()
    for f in ("attendance.joblib", "dish.joblib"):
        if reset and (MODEL_DIR / f).exists():
            (MODEL_DIR / f).unlink()
    ml.clear_cache()
    init_db()
    csv_path = DATA_DIR / "menu_timetable.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"{csv_path} is missing - it holds the weekly timetable.")
    with db() as c:
        for u, n, r, p in USERS:
            c.execute("INSERT OR IGNORE INTO users(username,full_name,role,password_hash) VALUES(?,?,?,?)", (u, n, r, hash_pw(p)))
        for n, unit, cost, rl in INGREDIENTS:
            c.execute("INSERT OR IGNORE INTO ingredients(name,unit,stock,cost_per_unit,reorder_level) VALUES(?,?,?,?,?)", (n, unit, 0, cost, rl))
        ing = {r["name"]: r["id"] for r in rows(c, "SELECT id,name FROM ingredients")}
        for name, (arch, pop) in CATALOG.items():
            cat, g, _take, rec = ARCH[arch]
            services.create_dish(c, name, cat, g, "needs_confirmation" if name in UNCLEAR else "confirmed",
                                 [{"ingredient_id": ing[k], "qty_per_serving": v} for k, v in rec.items()], pref=pop)
        services.import_menu_csv(c, csv_path.read_text())
        if synthetic:
            generate_synthetic(c, days)
    info = {"users": [u[0] + " / " + u[3] for u in USERS], "synthetic": synthetic}
    if train and synthetic:
        with db() as c:
            info["training"] = ml.train_all(c)
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--days", type=int, default=270)
    ap.add_argument("--no-synthetic", action="store_true")
    ap.add_argument("--no-train", action="store_true")
    a = ap.parse_args()
    out = seed_database(a.days, a.reset, not a.no_synthetic, not a.no_train)
    tr = out.get("training", {})
    print("Seeded database at", DB_PATH)
    print("Demo logins:", ", ".join(out["users"]))
    for t, v in tr.get("targets", {}).items():
        print(f"\n[{t}] selected: {v['selected']}")
        for r in v["results"]:
            if r["rmse"] is not None:
                print(f"  {r['model']:<32} CV-RMSE {r['cv_rmse']:.2f} | hold-out MAE {r['mae']:.2f} RMSE {r['rmse']:.2f} R2 {r['r2']:.3f} WAPE {r['wape']*100:.1f}%")
