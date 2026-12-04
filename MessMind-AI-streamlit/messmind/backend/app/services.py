"""Business logic (framework-independent so it can be unit-tested without a web server)."""
import csv, io, math, re
from datetime import date as Date, timedelta
import numpy as np
import pandas as pd
from . import ml
from .config import MEALS, DAYS, MIN_REAL_RECORDS, MODEL_DIR
from .db import rows, one, setting

NONVEG = re.compile(r"\b(chicken|mutton|fish|egg|eggs|meat|prawn|prawns|keema|lamb|beef|pork|omelette|omelet|bacon|ham)\b", re.I)
SAFE_BUFFER = 0.07


class Invalid(ValueError):
    """Raised for invalid user input (mapped to HTTP 422)."""


def pdate(s) -> Date:
    if isinstance(s, Date):
        return s
    try:
        return Date.fromisoformat(str(s)[:10])
    except Exception:
        raise Invalid(f"Invalid date '{s}'. Use YYYY-MM-DD.")


def check_meal(m):
    if m not in MEALS:
        raise Invalid(f"Meal must be one of {MEALS}")
    return m


def anchor_date(c) -> Date:
    r = c.execute("SELECT MAX(date) FROM meal_records").fetchone()[0]
    return Date.fromisoformat(r) if r else Date.today()


def data_status(c):
    n_all = c.execute("SELECT COUNT(*) FROM meal_records").fetchone()[0]
    n_syn = c.execute("SELECT COUNT(*) FROM meal_records WHERE is_synthetic=1").fetchone()[0]
    n_real = n_all - n_syn
    return {"total_records": n_all, "simulated_records": n_syn, "real_records": n_real, "min_real_required": MIN_REAL_RECORDS,
            "using": "real" if n_real >= MIN_REAL_RECORDS else ("simulated" if n_all else "none"),
            "warning": ("All forecasts are generated from SIMULATED data and must not be presented as real university results."
                        if n_real < MIN_REAL_RECORDS and n_all else
                        ("No records yet - capacity-based prior in use." if not n_all else None))}


# ------------------------------------------------------------------ dishes & recipes
def validate_dish(name, category, serving_g):
    name = (name or "").strip()
    if not 2 <= len(name) <= 60:
        raise Invalid("Dish name must be 2-60 characters.")
    if NONVEG.search(name):
        raise Invalid("Only vegetarian dishes are allowed (no meat, fish or eggs).")
    if category not in ml.CATS:
        raise Invalid(f"Category must be one of {ml.CATS}")
    if not 5 <= float(serving_g) <= 1500:
        raise Invalid("Serving size must be between 5 and 1500 g.")
    return name


def set_recipe(c, dish_id, recipe):
    c.execute("DELETE FROM recipe_items WHERE dish_id=?", (dish_id,))
    for it in recipe or []:
        if not one(c, "SELECT id FROM ingredients WHERE id=?", (it["ingredient_id"],)):
            raise Invalid(f"Unknown ingredient id {it['ingredient_id']}")
        if float(it["qty_per_serving"]) <= 0:
            raise Invalid("Recipe quantities must be positive.")
        c.execute("INSERT OR REPLACE INTO recipe_items VALUES(?,?,?)", (dish_id, it["ingredient_id"], float(it["qty_per_serving"])))


def create_dish(c, name, category, serving_g, status="confirmed", recipe=None, pref=1.0):
    name = validate_dish(name, category, serving_g)
    if one(c, "SELECT id FROM dishes WHERE lower(name)=lower(?)", (name,)):
        raise Invalid("A dish with this name already exists.")
    cur = c.execute("INSERT INTO dishes(name,category,serving_g,status,preference_score,pref_prior) VALUES(?,?,?,?,?,?)",
                    (name, category, float(serving_g), status, pref, pref))
    set_recipe(c, cur.lastrowid, recipe)
    return cur.lastrowid


def update_dish(c, dish_id, name, category, serving_g, status, recipe=None):
    if not one(c, "SELECT id FROM dishes WHERE id=?", (dish_id,)):
        raise Invalid("Dish not found.")
    name = validate_dish(name, category, serving_g)
    dup = one(c, "SELECT id FROM dishes WHERE lower(name)=lower(?) AND id<>?", (name, dish_id))
    if dup:
        raise Invalid("Another dish already uses this name.")
    c.execute("UPDATE dishes SET name=?,category=?,serving_g=?,status=? WHERE id=?", (name, category, float(serving_g), status, dish_id))
    if recipe is not None:
        set_recipe(c, dish_id, recipe)


def delete_dish(c, dish_id):
    if not one(c, "SELECT id FROM dishes WHERE id=?", (dish_id,)):
        raise Invalid("Dish not found.")
    used = c.execute("SELECT COUNT(*) FROM dish_records WHERE dish_id=?", (dish_id,)).fetchone()[0]
    if used:   # keep history intact: archive instead of deleting
        c.execute("UPDATE dishes SET active=0 WHERE id=?", (dish_id,))
        c.execute("DELETE FROM menu WHERE dish_id=?", (dish_id,))
        c.execute("DELETE FROM menu_overrides WHERE dish_id=?", (dish_id,))
        return "archived"
    c.execute("DELETE FROM dishes WHERE id=?", (dish_id,))
    return "deleted"


def list_dishes(c):
    ds = rows(c, "SELECT * FROM dishes WHERE active=1 ORDER BY name")
    rec = rows(c, "SELECT ri.dish_id, ri.ingredient_id, i.name, i.unit, ri.qty_per_serving FROM recipe_items ri JOIN ingredients i ON i.id=ri.ingredient_id")
    by = {}
    for r in rec:
        by.setdefault(r["dish_id"], []).append(r)
    for d in ds:
        d["recipe"] = by.get(d["id"], [])
        d["cost_per_serving"] = round(sum(r["qty_per_serving"] * _cost(c, r["ingredient_id"]) for r in d["recipe"]), 2)
    return ds


_cost_cache = {}


def _cost(c, ing_id):
    r = c.execute("SELECT cost_per_unit FROM ingredients WHERE id=?", (ing_id,)).fetchone()
    return r[0] if r else 0.0


def recipe_of(c, dish_id):
    return rows(c, "SELECT ri.ingredient_id, ri.qty_per_serving, i.name, i.unit, i.cost_per_unit FROM recipe_items ri "
                   "JOIN ingredients i ON i.id=ri.ingredient_id WHERE ri.dish_id=?", (dish_id,))


# ------------------------------------------------------------------ menu
def menu_for(c, d: Date, meal: str):
    ov = rows(c, "SELECT dish_id FROM menu_overrides WHERE date=? AND meal=?", (d.isoformat(), meal))
    if ov:
        q = "SELECT d.* FROM menu_overrides m JOIN dishes d ON d.id=m.dish_id WHERE m.date=? AND m.meal=? AND d.active=1 ORDER BY d.id"
        res = rows(c, q, (d.isoformat(), meal))
        for r in res:
            r["override"] = True
        return res
    res = rows(c, "SELECT d.* FROM menu m JOIN dishes d ON d.id=m.dish_id WHERE m.day_of_week=? AND m.meal=? AND d.active=1 ORDER BY m.id",
               (ml.dow_of(d), meal))
    for r in res:
        r["override"] = False
    return res


def day_menu(c, d: Date):
    return {m: menu_for(c, d, m) for m in MEALS}


def weekly_menu(c):
    out = {}
    for r in rows(c, "SELECT m.id AS entry_id, m.day_of_week, m.meal, d.id AS dish_id, d.name, d.category, d.status FROM menu m "
                     "JOIN dishes d ON d.id=m.dish_id WHERE d.active=1 ORDER BY m.day_of_week, m.id"):
        out.setdefault(str(r["day_of_week"]), {}).setdefault(r["meal"], []).append(r)
    return {"days": DAYS, "meals": MEALS, "menu": out,
            "needs_confirmation": c.execute("SELECT COUNT(DISTINCT m.dish_id) FROM menu m JOIN dishes d ON d.id=m.dish_id WHERE d.status='needs_confirmation'").fetchone()[0]}


def add_menu_entry(c, dow, meal, dish_id):
    check_meal(meal)
    if not 0 <= int(dow) <= 6:
        raise Invalid("day_of_week must be 0 (Sunday) to 6 (Saturday).")
    if not one(c, "SELECT id FROM dishes WHERE id=? AND active=1", (dish_id,)):
        raise Invalid("Dish not found.")
    c.execute("INSERT OR IGNORE INTO menu(day_of_week,meal,dish_id) VALUES(?,?,?)", (dow, meal, dish_id))


def set_override(c, d, meal, dish_ids, note=None):
    check_meal(meal)
    d = pdate(d).isoformat()
    c.execute("DELETE FROM menu_overrides WHERE date=? AND meal=?", (d, meal))
    for did in dish_ids:
        if not one(c, "SELECT id FROM dishes WHERE id=? AND active=1", (did,)):
            raise Invalid(f"Dish {did} not found.")
        c.execute("INSERT INTO menu_overrides(date,meal,dish_id,note) VALUES(?,?,?,?)", (d, meal, did, (note or "")[:200]))


def import_menu_csv(c, text, replace=True):
    """CSV columns: day,meal,dish[,status][,category][,serving_g]. day = Sunday..Saturday or 0..6.
    Unknown dishes are created with status 'needs_confirmation' so nothing is silently invented."""
    rd = csv.DictReader(io.StringIO(text.strip()))
    need = {"day", "meal", "dish"}
    if not rd.fieldnames or not need <= {f.strip().lower() for f in rd.fieldnames}:
        raise Invalid("CSV must have columns: day, meal, dish (optional: status, category, serving_g).")
    parsed, errors = [], []
    names = {n.lower(): i for i, n in enumerate(DAYS)}
    for ln, raw in enumerate(rd, start=2):
        r = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        day = r["day"].lower()
        dow = names.get(day) if day in names else (int(day) if day.isdigit() and 0 <= int(day) <= 6 else None)
        meal = r["meal"].lower().replace("evening snacks", "snacks").replace("evening snack", "snacks")
        if dow is None or meal not in MEALS or not r["dish"]:
            errors.append(f"line {ln}: invalid day/meal/dish")
            continue
        parsed.append((dow, meal, r))
    if errors:
        raise Invalid("; ".join(errors[:5]))
    c.execute("SAVEPOINT menu_import")      # all-or-nothing: a bad row must never leave a half-imported menu
    try:
        return _apply_menu(c, parsed, replace)
    except Exception:
        c.execute("ROLLBACK TO menu_import")
        c.execute("RELEASE menu_import")
        raise


def _apply_menu(c, parsed, replace):
    created = 0
    if replace:
        c.execute("DELETE FROM menu")
    for dow, meal, r in parsed:
        status = r.get("status") or "confirmed"
        if status not in ("confirmed", "needs_confirmation"):
            status = "needs_confirmation"
        d = one(c, "SELECT id FROM dishes WHERE lower(name)=lower(?)", (r["dish"],))
        if d:
            did = d["id"]
            if status == "needs_confirmation":
                c.execute("UPDATE dishes SET status=? WHERE id=?", (status, did))
        else:
            did = create_dish(c, r["dish"], r.get("category") or "other", float(r.get("serving_g") or 150), status)
            created += 1
        c.execute("INSERT OR IGNORE INTO menu(day_of_week,meal,dish_id) VALUES(?,?,?)", (dow, meal, did))
    c.execute("RELEASE menu_import")
    return {"entries": len(parsed), "new_dishes_without_recipe": created}


# ------------------------------------------------------------------ planning / calculator
def dish_stats(c, dish_id, d: Date, limit=30):
    r = rows(c, """SELECT dr.prepared_kg p, dr.leftover_kg l, dr.shortage_kg s, dr.plate_waste_kg pw, dr.served_kg sv, mr.actual_attendance att
        FROM dish_records dr JOIN meal_records mr ON mr.date=dr.date AND mr.meal=dr.meal
        WHERE dr.dish_id=? AND dr.date<? ORDER BY dr.date DESC LIMIT ?""", (dish_id, d.isoformat(), limit))
    n = len(r)
    if not n:
        return {"n": 0, "leftover_frac": 0, "plate_frac": 0, "shortage_freq": 0, "prepared_per_student": None}
    P = sum(x["p"] for x in r) or 1e-9
    return {"n": n, "leftover_frac": sum(x["l"] for x in r) / P,
            "plate_frac": sum(x["pw"] for x in r) / (sum(x["sv"] for x in r) or 1e-9),
            "shortage_freq": sum(1 for x in r if x["s"] > 0.05) / n,
            "prepared_per_student": P / (sum(x["att"] for x in r) or 1)}


def ingredient_table(c, needs):
    """needs: {ingredient_id: qty}. Compares requirement with stock and proposes purchases."""
    out = []
    for iid, need in needs.items():
        i = one(c, "SELECT * FROM ingredients WHERE id=?", (iid,))
        if not i:
            continue
        short = max(0.0, need - i["stock"])
        buy = math.ceil((need + i["reorder_level"] - i["stock"]) * 10) / 10 if need + i["reorder_level"] > i["stock"] else 0.0
        status = "short" if short > 0 else ("low" if i["stock"] - need < i["reorder_level"] else "ok")
        out.append({"ingredient_id": iid, "name": i["name"], "unit": i["unit"], "required": round(need, 2), "stock": round(i["stock"], 2),
                    "shortfall": round(short, 2), "purchase_qty": round(buy, 1), "purchase_cost": round(buy * i["cost_per_unit"], 2),
                    "requirement_cost": round(need * i["cost_per_unit"], 2), "status": status})
    return sorted(out, key=lambda x: ({"short": 0, "low": 1, "ok": 2}[x["status"]], x["name"]))


def plan_meal(c, d: Date, meal: str, scn=None, store=False):
    scn = scn or {}
    check_meal(meal)
    dishes = menu_for(c, d, meal)
    appeal = float(np.mean([x["preference_score"] or 1.0 for x in dishes])) if dishes else 1.0
    att = ml.predict_attendance(c, d, meal, scn, appeal)
    override = scn.get("attendance_override")
    attendance = int(override) if override else att["value"]
    preds = ml.predict_dishes(c, dishes, d, meal, scn, att["context"])
    base_buf = scn.get("buffer") if scn.get("buffer") is not None else float(setting(c, "default_buffer", str(SAFE_BUFFER)))
    items, needs, warnings = [], {}, []
    for dish, p in zip(dishes, preds):
        st = dish_stats(c, dish["id"], d)
        adj, why = 0.0, []
        if st["n"] >= 5:
            if st["leftover_frac"] > 0.10:
                adj -= 0.03
                why.append("recent leftovers >10% (buffer reduced)")
            if st["shortage_freq"] > 0.15:
                adj += 0.05
                why.append("frequent shortages (buffer increased)")
        buf = min(max(base_buf + adj, 0.0), 0.25)
        demand = attendance * p["gpp"] / 1000.0
        rec = demand * (1 + buf)
        servings = rec * 1000.0 / dish["serving_g"]
        recipe = recipe_of(c, dish["id"])
        ing, cps = [], 0.0
        for r in recipe:
            q = servings * r["qty_per_serving"]
            needs[r["ingredient_id"]] = needs.get(r["ingredient_id"], 0.0) + q
            cps += r["qty_per_serving"] * r["cost_per_unit"]
            ing.append({"name": r["name"], "unit": r["unit"], "qty": round(q, 2)})
        if not recipe:
            warnings.append(f"'{dish['name']}' has no recipe - ingredient needs are incomplete.")
        if dish["status"] == "needs_confirmation":
            warnings.append(f"'{dish['name']}' is flagged for manual confirmation against the official timetable.")
        practice = att_pp = None
        saving_kg = saving_inr = 0.0
        if st["prepared_per_student"]:
            practice = attendance * st["prepared_per_student"]
            saving_kg = max(0.0, practice - rec)
            saving_inr = saving_kg * 1000.0 / dish["serving_g"] * cps
        lf = st["leftover_frac"]
        risk = "unknown" if st["n"] < 5 else ("high" if lf > 0.12 else "medium" if lf > 0.07 else "low")
        items.append({"dish_id": dish["id"], "name": dish["name"], "category": dish["category"], "serving_g": dish["serving_g"],
                      "grams_per_student": round(p["gpp"], 1), "predicted_demand_kg": round(demand, 1), "buffer_pct": round(buf * 100, 1),
                      "buffer_reason": "; ".join(why), "recommended_kg": round(rec, 1), "servings": int(round(servings)),
                      "historical_practice_kg": round(practice, 1) if practice else None, "potential_saving_kg": round(saving_kg, 1),
                      "potential_saving_inr": round(saving_inr, 0), "waste_risk": risk, "avg_leftover_pct": round(lf * 100, 1),
                      "shortage_freq_pct": round(st["shortage_freq"] * 100, 1), "model": p["model"], "mode": p["mode"],
                      "ingredients": ing, "needs_confirmation": dish["status"] == "needs_confirmation"})
    if att["mode"] != "ml":
        warnings.append(f"Attendance uses '{att['model']}' ({att['mode']} mode) - not enough validated history for ML.")
    plan = {"date": d.isoformat(), "day": DAYS[ml.dow_of(d)], "meal": meal, "menu_override": any(x.get("override") for x in dishes),
            "attendance": {"predicted": att["value"], "low": att["low"], "high": att["high"], "used": attendance,
                           "overridden": bool(override), "model": att["model"], "mode": att["mode"]},
            "context": {k: att["context"][k] for k in att["context"] if k.startswith("is_") or k in ("temp_c", "rain_mm")},
            "data_source": att["data_source"], "dishes": items, "total_recommended_kg": round(sum(i["recommended_kg"] for i in items), 1),
            "ingredients": ingredient_table(c, needs), "needs": needs, "warnings": warnings}
    if store and not override and d >= Date.today():
        c.execute("INSERT OR REPLACE INTO forecasts(date,meal,predicted_attendance,low,high,model_name,data_source,kind) VALUES(?,?,?,?,?,?,?,'forecast')",
                  (d.isoformat(), meal, att["value"], att["low"], att["high"], att["model"], att["data_source"]))
        for it in items:
            c.execute("INSERT OR REPLACE INTO forecast_dishes VALUES(?,?,?,?,?,'forecast')", (d.isoformat(), meal, it["dish_id"], it["predicted_demand_kg"], it["recommended_kg"]))
    return plan


def plan_day(c, d: Date, scn=None, store=False):
    scn = scn or {}
    plans, needs = [], {}
    for m in MEALS:
        s = dict(scn)
        if s.get("meal") != m:
            s.pop("attendance_override", None)
        p = plan_meal(c, d, m, s, store=store)
        for k, v in p.pop("needs").items():
            needs[k] = needs.get(k, 0.0) + v
        plans.append(p)
    return {"date": d.isoformat(), "day": DAYS[ml.dow_of(d)], "meals": plans, "ingredients": ingredient_table(c, needs),
            "total_recommended_kg": round(sum(p["total_recommended_kg"] for p in plans), 1),
            "total_attendance": sum(p["attendance"]["used"] for p in plans), "data_status": data_status(c)}


def forecast_week(c, start: Date, store=True):
    out = []
    for i in range(7):
        d = start + timedelta(days=i)
        for m in MEALS:
            dishes = menu_for(c, d, m)
            appeal = float(np.mean([x["preference_score"] or 1.0 for x in dishes])) if dishes else 1.0
            a = ml.predict_attendance(c, d, m, {}, appeal)
            out.append({"date": d.isoformat(), "day": DAYS[ml.dow_of(d)][:3], "meal": m, "predicted": a["value"], "low": a["low"],
                        "high": a["high"], "model": a["model"], "mode": a["mode"]})
            if store and d >= Date.today():
                c.execute("INSERT OR REPLACE INTO forecasts(date,meal,predicted_attendance,low,high,model_name,data_source,kind) VALUES(?,?,?,?,?,?,?,'forecast')",
                          (d.isoformat(), m, a["value"], a["low"], a["high"], a["model"], a["data_source"]))
    return out


# ------------------------------------------------------------------ records (waste monitoring)
def _num(v, name, hi=5000.0):
    try:
        v = float(v)
    except Exception:
        raise Invalid(f"{name} must be a number.")
    if v < 0 or v > hi or math.isnan(v):
        raise Invalid(f"{name} must be between 0 and {hi:g}.")
    return v


def save_record(c, user_id, d, meal, attendance, dishes, expected=None, temp_c=None, rain_mm=None, synthetic=0):
    """Save/overwrite one meal and its dish rows. Unserved leftovers and plate waste are stored separately."""
    d, meal = pdate(d), check_meal(meal)
    if d > Date.today():
        raise Invalid("Cannot record data for a future date.")
    attendance = int(_num(attendance, "Attendance", 20000))
    if not dishes:
        raise Invalid("At least one dish row is required.")
    clean = []
    for r in dishes:
        dish = one(c, "SELECT id,name FROM dishes WHERE id=?", (r["dish_id"],))
        if not dish:
            raise Invalid(f"Unknown dish id {r['dish_id']}.")
        p, sv, lo = _num(r["prepared_kg"], "Prepared"), _num(r["served_kg"], "Served"), _num(r["leftover_kg"], "Leftover")
        pw, sh, dc = _num(r.get("plate_waste_kg", 0), "Plate waste"), _num(r.get("shortage_kg", 0), "Shortage"), _num(r.get("discarded_kg", 0), "Discarded")
        if sv + lo > p * 1.05 + 0.2:
            raise Invalid(f"{dish['name']}: served + unserved leftover ({sv + lo:.1f} kg) exceeds prepared ({p:.1f} kg).")
        if pw > sv + 0.01:
            raise Invalid(f"{dish['name']}: plate waste cannot exceed food served.")
        if dc > lo + 0.01:
            raise Invalid(f"{dish['name']}: discarded food cannot exceed unserved leftovers.")
        clean.append((dish["id"], p, sv, lo, pw, sh, dc, (r.get("note") or "")[:200]))
    c.execute("INSERT INTO meal_records(date,meal,expected_attendance,actual_attendance,temp_c,rain_mm,is_synthetic,recorded_by) VALUES(?,?,?,?,?,?,?,?) "
              "ON CONFLICT(date,meal) DO UPDATE SET actual_attendance=excluded.actual_attendance, expected_attendance=excluded.expected_attendance, "
              "temp_c=COALESCE(excluded.temp_c, temp_c), rain_mm=COALESCE(excluded.rain_mm, rain_mm), recorded_by=excluded.recorded_by, is_synthetic=excluded.is_synthetic",
              (d.isoformat(), meal, expected, attendance, temp_c, rain_mm, synthetic, user_id))
    for did, p, sv, lo, pw, sh, dc, note in clean:
        old = one(c, "SELECT prepared_kg FROM dish_records WHERE date=? AND meal=? AND dish_id=?", (d.isoformat(), meal, did))
        c.execute("INSERT INTO dish_records(date,meal,dish_id,prepared_kg,served_kg,leftover_kg,plate_waste_kg,shortage_kg,discarded_kg,is_synthetic,note) "
                  "VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(date,meal,dish_id) DO UPDATE SET prepared_kg=excluded.prepared_kg, served_kg=excluded.served_kg, "
                  "leftover_kg=excluded.leftover_kg, plate_waste_kg=excluded.plate_waste_kg, shortage_kg=excluded.shortage_kg, discarded_kg=excluded.discarded_kg, note=excluded.note",
                  (d.isoformat(), meal, did, p, sv, lo, pw, sh, dc, synthetic, note))
        if not synthetic:   # keep inventory in sync (only the change versus any earlier entry)
            delta = p - (old["prepared_kg"] if old else 0.0)
            serv = delta * 1000.0 / one(c, "SELECT serving_g FROM dishes WHERE id=?", (did,))["serving_g"]
            for ri in recipe_of(c, did):
                c.execute("UPDATE ingredients SET stock=MAX(0, stock-?) WHERE id=?", (serv * ri["qty_per_serving"], ri["ingredient_id"]))
    return {"saved_dishes": len(clean)}


def import_records_csv(c, user_id, text):
    """CSV: date,meal,actual_attendance,dish,prepared_kg,served_kg,leftover_kg[,plate_waste_kg,shortage_kg,discarded_kg]"""
    rd = csv.DictReader(io.StringIO(text.strip()))
    groups, errors = {}, []
    for ln, raw in enumerate(rd, start=2):
        r = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        dish = one(c, "SELECT id FROM dishes WHERE lower(name)=lower(?)", (r.get("dish", ""),))
        if not dish:
            errors.append(f"line {ln}: unknown dish '{r.get('dish')}'")
            continue
        groups.setdefault((r.get("date"), r.get("meal"), r.get("actual_attendance")), []).append({
            "dish_id": dish["id"], "prepared_kg": r.get("prepared_kg"), "served_kg": r.get("served_kg"), "leftover_kg": r.get("leftover_kg"),
            "plate_waste_kg": r.get("plate_waste_kg") or 0, "shortage_kg": r.get("shortage_kg") or 0, "discarded_kg": r.get("discarded_kg") or 0})
    n = 0
    for (d, m, a), ds in groups.items():
        try:
            save_record(c, user_id, d, m, a, ds)
            n += 1
        except Invalid as e:
            errors.append(f"{d} {m}: {e}")
    return {"meal_records_saved": n, "errors": errors[:10]}


def recent_records(c, limit=40):
    return rows(c, """SELECT mr.date, mr.meal, mr.actual_attendance, mr.is_synthetic, ROUND(SUM(dr.prepared_kg),1) prepared_kg, ROUND(SUM(dr.served_kg),1) served_kg,
        ROUND(SUM(dr.leftover_kg),1) leftover_kg, ROUND(SUM(dr.plate_waste_kg),1) plate_waste_kg, ROUND(SUM(dr.shortage_kg),1) shortage_kg
        FROM meal_records mr JOIN dish_records dr ON dr.date=mr.date AND dr.meal=mr.meal GROUP BY mr.date, mr.meal
        ORDER BY mr.date DESC, CASE mr.meal WHEN 'breakfast' THEN 0 WHEN 'lunch' THEN 1 WHEN 'snacks' THEN 2 ELSE 3 END LIMIT ?""", (limit,))


def record_detail(c, d, meal):
    return rows(c, "SELECT dr.*, di.name FROM dish_records dr JOIN dishes di ON di.id=dr.dish_id WHERE dr.date=? AND dr.meal=?", (d, meal))


def period_rows(c, start: Date, end: Date):
    return rows(c, """SELECT dr.date, dr.meal, dr.dish_id, d.name, d.serving_g, dr.prepared_kg, dr.served_kg, dr.leftover_kg, dr.plate_waste_kg,
        dr.shortage_kg, dr.discarded_kg, dr.is_synthetic, mr.actual_attendance att,
        (SELECT COALESCE(SUM(ri.qty_per_serving*i.cost_per_unit),0) FROM recipe_items ri JOIN ingredients i ON i.id=ri.ingredient_id WHERE ri.dish_id=dr.dish_id)*1000.0/d.serving_g AS cost_per_kg
        FROM dish_records dr JOIN dishes d ON d.id=dr.dish_id JOIN meal_records mr ON mr.date=dr.date AND mr.meal=dr.meal
        WHERE dr.date BETWEEN ? AND ?""", (start.isoformat(), end.isoformat()))


def _enrich(df):
    if df.empty:
        return df
    df["demand_kg"] = df["served_kg"] + df["shortage_kg"]
    df["leftover_cost"] = df["leftover_kg"] * df["cost_per_kg"]
    df["plate_cost"] = df["plate_waste_kg"] * df["cost_per_kg"]
    df["avoidable_kg"] = (df["prepared_kg"] - df["demand_kg"] * (1 + SAFE_BUFFER)).clip(lower=0)
    df["avoidable_cost"] = df["avoidable_kg"] * df["cost_per_kg"]
    df["prep_cost"] = df["prepared_kg"] * df["cost_per_kg"]
    return df


def waste_summary(c, days=30):
    end = anchor_date(c)
    start = end - timedelta(days=days - 1)
    df = _enrich(pd.DataFrame(period_rows(c, start, end)))
    if df.empty:
        return {"from": start.isoformat(), "to": end.isoformat(), "totals": {}, "by_dish": [], "by_meal": [], "by_day": [], "daily": [], "recommendations": []}
    df["dow"] = pd.to_datetime(df["date"]).dt.dayofweek.map(lambda x: (x + 1) % 7)
    agg = {"prepared_kg": "sum", "served_kg": "sum", "leftover_kg": "sum", "plate_waste_kg": "sum", "shortage_kg": "sum", "discarded_kg": "sum",
           "leftover_cost": "sum", "plate_cost": "sum", "avoidable_cost": "sum", "avoidable_kg": "sum"}
    by_dish = df.groupby(["dish_id", "name"]).agg(**{k: (k, v) for k, v in agg.items()}, n=("date", "count"),
                                                  shortage_events=("shortage_kg", lambda s: int((s > 0.05).sum()))).reset_index()
    by_dish["leftover_pct"] = by_dish["leftover_kg"] / by_dish["prepared_kg"] * 100
    by_dish["plate_pct"] = by_dish["plate_waste_kg"] / by_dish["served_kg"].replace(0, np.nan) * 100
    by_dish = by_dish.fillna(0).sort_values("leftover_cost", ascending=False)
    by_meal = df.groupby("meal").agg(**{k: (k, v) for k, v in agg.items()}).reset_index()
    by_day = df.groupby("dow").agg(**{k: (k, v) for k, v in agg.items()}).reset_index()
    by_day["day"] = by_day["dow"].map(lambda i: DAYS[int(i)])
    daily = df.groupby("date").agg(**{k: (k, v) for k, v in agg.items()}).reset_index()
    recs = []
    for r in by_dish.itertuples():
        if r.n < 5:
            continue
        if r.leftover_pct > 10:
            cut = min(15, round(r.leftover_pct * 0.7))
            recs.append({"type": "reduce", "severity": "high" if r.leftover_pct > 15 else "medium", "dish": r.name,
                         "text": f"{r.name}: {r.leftover_pct:.1f}% of prepared food was left unserved. Cook about {cut}% less (saves roughly Rs {r.leftover_cost / days * 30:,.0f}/month)."})
        if r.shortage_events / r.n > 0.15:
            recs.append({"type": "increase", "severity": "medium", "dish": r.name,
                         "text": f"{r.name} ran short on {r.shortage_events} of {r.n} services. Increase quantity by 5-8% or add a backup dish."})
        if r.plate_pct > 10:
            recs.append({"type": "quality", "severity": "medium", "dish": r.name,
                         "text": f"{r.name}: plate waste is {r.plate_pct:.1f}% of food served. Review taste/portion with student feedback - cooking less will not fix this."})
    order = {"high": 0, "medium": 1}
    recs.sort(key=lambda x: order[x["severity"]])
    tot = df[list(agg)].sum().to_dict()
    tot["leftover_pct"] = tot["leftover_kg"] / tot["prepared_kg"] * 100
    tot["plate_pct"] = tot["plate_waste_kg"] / tot["served_kg"] * 100
    rnd = lambda frame: [{k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()} for r in frame.to_dict("records")]
    return {"from": start.isoformat(), "to": end.isoformat(), "totals": {k: round(float(v), 2) for k, v in tot.items()},
            "by_dish": rnd(by_dish), "by_meal": rnd(by_meal), "by_day": rnd(by_day), "daily": rnd(daily), "recommendations": recs[:12],
            "note": "Unserved leftovers (kitchen side) and plate waste (consumer side) are reported separately and are never combined."}


# ------------------------------------------------------------------ inventory
def inventory_summary(c):
    end = anchor_date(c)
    df = pd.DataFrame(rows(c, """SELECT dr.date, ri.ingredient_id, dr.prepared_kg*1000.0/d.serving_g*ri.qty_per_serving AS used
        FROM dish_records dr JOIN dishes d ON d.id=dr.dish_id JOIN recipe_items ri ON ri.dish_id=dr.dish_id WHERE dr.date BETWEEN ? AND ?""",
                           ((end - timedelta(days=29)).isoformat(), end.isoformat())))
    used30 = df.groupby("ingredient_id")["used"].sum().to_dict() if not df.empty else {}
    items = rows(c, "SELECT * FROM ingredients ORDER BY name")
    for i in items:
        u = used30.get(i["id"], 0.0)
        i["used_30d"] = round(u, 1)
        i["avg_daily_use"] = round(u / 30, 2)
        i["days_of_cover"] = round(i["stock"] / (u / 30), 1) if u > 0 else None
        i["stock_value"] = round(i["stock"] * i["cost_per_unit"], 0)
        i["status"] = "low" if i["stock"] <= i["reorder_level"] else ("watch" if i["days_of_cover"] is not None and i["days_of_cover"] < 4 else "ok")
    w = waste_summary(c, 30)
    t = w.get("totals", {})
    att = c.execute("SELECT COALESCE(SUM(actual_attendance),0) FROM meal_records WHERE date BETWEEN ? AND ?", ((end - timedelta(days=29)).isoformat(), end.isoformat())).fetchone()[0]
    prep_cost = float(_enrich(pd.DataFrame(period_rows(c, end - timedelta(days=29), end)))["prep_cost"].sum()) if t else 0.0
    return {"items": items, "stock_value": round(sum(i["stock_value"] for i in items)), "production_cost_30d": round(prep_cost),
            "cost_per_meal_served": round(prep_cost / att, 2) if att else None,
            "avoidable_waste_cost_30d": round(t.get("avoidable_cost", 0)), "unserved_leftover_cost_30d": round(t.get("leftover_cost", 0)),
            "plate_waste_cost_30d": round(t.get("plate_cost", 0)), "as_of": end.isoformat()}


def save_ingredient(c, iid, name, unit, stock, cost, reorder):
    name = (name or "").strip()
    if not 2 <= len(name) <= 50:
        raise Invalid("Ingredient name must be 2-50 characters.")
    if unit not in ("kg", "L", "g", "pcs"):
        raise Invalid("Unit must be kg, L, g or pcs.")
    stock, cost, reorder = _num(stock, "Stock", 1e6), _num(cost, "Cost", 1e5), _num(reorder, "Reorder level", 1e6)
    if iid:
        c.execute("UPDATE ingredients SET name=?,unit=?,stock=?,cost_per_unit=?,reorder_level=? WHERE id=?", (name, unit, stock, cost, reorder, iid))
        return iid
    if one(c, "SELECT id FROM ingredients WHERE lower(name)=lower(?)", (name,)):
        raise Invalid("Ingredient already exists.")
    return c.execute("INSERT INTO ingredients(name,unit,stock,cost_per_unit,reorder_level) VALUES(?,?,?,?,?)", (name, unit, stock, cost, reorder)).lastrowid


def restock(c, iid, qty, cost, note=""):
    qty = _num(qty, "Quantity", 1e6)
    if qty <= 0:
        raise Invalid("Quantity must be positive.")
    if not one(c, "SELECT id FROM ingredients WHERE id=?", (iid,)):
        raise Invalid("Ingredient not found.")
    cost = _num(cost, "Cost", 1e8)
    c.execute("UPDATE ingredients SET stock=stock+? WHERE id=?", (qty, iid))
    c.execute("INSERT INTO purchases(ingredient_id,date,qty,cost,note) VALUES(?,?,?,?,?)", (iid, Date.today().isoformat(), qty, cost, (note or "")[:200]))


# ------------------------------------------------------------------ feedback
def add_feedback(c, user_id, dish_id, rating, quality, portion, satisfaction, comment):
    if not one(c, "SELECT id FROM dishes WHERE id=? AND active=1", (dish_id,)):
        raise Invalid("Dish not found.")
    if portion not in ("small", "ok", "large"):
        raise Invalid("Portion must be small, ok or large.")
    for n, v in (("rating", rating), ("quality", quality), ("satisfaction", satisfaction)):
        if not 1 <= int(v) <= 5:
            raise Invalid(f"{n} must be 1-5.")
    if one(c, "SELECT id FROM feedback WHERE user_id=? AND dish_id=? AND date=? AND is_synthetic=0", (user_id, dish_id, Date.today().isoformat())):
        raise Invalid("You already rated this dish today.")
    comment = re.sub(r"[<>]", "", (comment or ""))[:500]
    c.execute("INSERT INTO feedback(user_id,dish_id,date,rating,quality,portion,satisfaction,comment) VALUES(?,?,?,?,?,?,?,?)",
              (user_id, dish_id, Date.today().isoformat(), rating, quality, portion, satisfaction, comment))
    r = one(c, "SELECT COUNT(*) n, AVG(rating) a FROM feedback WHERE dish_id=?", (dish_id,))
    if r["n"] >= 5:   # preference score = prior blended with survey rating; feedback is NOT treated as attendance
        d = one(c, "SELECT pref_prior FROM dishes WHERE id=?", (dish_id,))
        score = min(1.5, max(0.5, 0.5 * d["pref_prior"] + 0.5 * r["a"] / 3.5))
        c.execute("UPDATE dishes SET preference_score=? WHERE id=?", (round(score, 3), dish_id))


def feedback_summary(c):
    by = rows(c, """SELECT d.id dish_id, d.name, COUNT(f.id) n, ROUND(AVG(f.rating),2) rating, ROUND(AVG(f.quality),2) quality, ROUND(AVG(f.satisfaction),2) satisfaction,
        SUM(f.portion='small') small, SUM(f.portion='ok') ok, SUM(f.portion='large') large FROM feedback f JOIN dishes d ON d.id=f.dish_id
        WHERE d.active=1 GROUP BY d.id ORDER BY rating DESC, n DESC""")
    tot = one(c, "SELECT COUNT(*) n, ROUND(AVG(rating),2) rating, ROUND(AVG(satisfaction),2) satisfaction, SUM(is_synthetic) simulated FROM feedback")
    return {"overall": tot, "by_dish": by, "top": by[:5], "bottom": list(reversed(by[-5:])) if len(by) > 5 else [],
            "note": "Survey responses are optional and self-selected. They inform menu preference but are never used as attendance counts."}


# ------------------------------------------------------------------ dashboard / alerts
def _series(df, freq):
    if df.empty:
        return []
    dt = pd.to_datetime(df["date"])
    key = (dt - pd.to_timedelta(dt.dt.weekday, unit="D")).dt.strftime("%Y-%m-%d") if freq == "week" else dt.dt.strftime("%Y-%m")
    g = df.assign(k=key).groupby("k").agg(prepared=("prepared_kg", "sum"), served=("served_kg", "sum"), leftover=("leftover_kg", "sum"),
                                         plate=("plate_waste_kg", "sum"), waste_cost=("leftover_cost", "sum"), avoidable_cost=("avoidable_cost", "sum")).reset_index()
    return [{k: (round(v, 1) if isinstance(v, float) else v) for k, v in r.items()} for r in g.tail(12 if freq != "day" else 30).to_dict("records")]


def alerts_for(c, plans_days, today: Date):
    al = []
    for pd_ in plans_days:
        for ing in pd_["ingredients"]:
            if ing["status"] == "short":
                al.append({"level": "high", "kind": "shortage", "text": f"Possible shortage on {pd_['date']}: {ing['name']} needs {ing['required']} {ing['unit']} but only {ing['stock']} in stock (buy about {ing['purchase_qty']} {ing['unit']})."})
            elif ing["status"] == "low":
                al.append({"level": "medium", "kind": "low_stock", "text": f"{ing['name']} will fall below its reorder level after {pd_['date']}."})
    w = waste_summary(c, 14)
    for r in w.get("recommendations", [])[:4]:
        al.append({"level": "medium" if r["type"] != "reduce" else "high", "kind": "excess" if r["type"] == "reduce" else "shortage_risk", "text": r["text"]})
    ds = data_status(c)
    if ds["warning"]:
        al.append({"level": "info", "kind": "data", "text": ds["warning"]})
    n = c.execute("SELECT COUNT(*) FROM dishes WHERE status='needs_confirmation' AND active=1 AND id IN (SELECT dish_id FROM menu)").fetchone()[0]
    if n:
        al.append({"level": "info", "kind": "menu", "text": f"{n} menu dishes are flagged 'needs confirmation' - verify them against the official timetable (Menu page)."})
    lt = one(c, "SELECT MAX(trained_at) t FROM model_runs")
    if not lt or not lt["t"]:
        al.append({"level": "medium", "kind": "model", "text": "No model has been trained yet. Open Forecast & Models and press 'Retrain'."})
    elif (Date.today() - Date.fromisoformat(lt["t"][:10])).days > 30:
        al.append({"level": "medium", "kind": "model", "text": f"Models were last trained on {lt['t'][:10]} - consider retraining."})
    return al


def dashboard(c):
    today = Date.today()
    days = [plan_day(c, today + timedelta(days=i), store=True) for i in (0, 1)]
    anchor = anchor_date(c)
    actual = {r["meal"]: r for r in rows(c, "SELECT meal, actual_attendance FROM meal_records WHERE date=?", (today.isoformat(),))}
    t_rows = {r["meal"]: r for r in rows(c, "SELECT meal, SUM(prepared_kg) p, SUM(served_kg) s, SUM(leftover_kg) l, SUM(plate_waste_kg) pw FROM dish_records WHERE date=? GROUP BY meal", (today.isoformat(),))}
    meals = []
    for p in days[0]["meals"]:
        a, tr = actual.get(p["meal"]), t_rows.get(p["meal"])
        meals.append({"meal": p["meal"], "dishes": [x["name"] for x in p["dishes"]], "predicted_attendance": p["attendance"]["predicted"],
                      "low": p["attendance"]["low"], "high": p["attendance"]["high"], "recommended_kg": p["total_recommended_kg"],
                      "actual_attendance": a["actual_attendance"] if a else None, "prepared_kg": round(tr["p"], 1) if tr else None,
                      "served_kg": round(tr["s"], 1) if tr else None, "leftover_kg": round(tr["l"], 1) if tr else None, "mode": p["attendance"]["mode"]})
    yr = _enrich(pd.DataFrame(period_rows(c, anchor - timedelta(days=364), anchor)))
    last30 = yr[yr["date"] >= (anchor - timedelta(days=29)).isoformat()] if not yr.empty else yr
    k = {}
    if not last30.empty:
        att = c.execute("SELECT SUM(actual_attendance) FROM meal_records WHERE date BETWEEN ? AND ?", ((anchor - timedelta(days=29)).isoformat(), anchor.isoformat())).fetchone()[0] or 0
        k = {"prepared_kg": round(last30["prepared_kg"].sum()), "served_kg": round(last30["served_kg"].sum()), "leftover_kg": round(last30["leftover_kg"].sum()),
             "plate_waste_kg": round(last30["plate_waste_kg"].sum()), "shortage_kg": round(last30["shortage_kg"].sum()),
             "leftover_pct": round(float(last30["leftover_kg"].sum() / last30["prepared_kg"].sum() * 100), 1),
             "waste_cost": round(last30["leftover_cost"].sum() + last30["plate_cost"].sum()), "potential_savings": round(last30["avoidable_cost"].sum()),
             "avg_meal_attendance": round(att / max(1, c.execute("SELECT COUNT(*) FROM meal_records WHERE date BETWEEN ? AND ?", ((anchor - timedelta(days=29)).isoformat(), anchor.isoformat())).fetchone()[0]))}
    pva = rows(c, """SELECT f.date, SUM(f.predicted_attendance) predicted, SUM(m.actual_attendance) actual FROM forecasts f JOIN meal_records m ON m.date=f.date AND m.meal=f.meal
                     WHERE f.date BETWEEN ? AND ? GROUP BY f.date ORDER BY f.date""", ((anchor - timedelta(days=20)).isoformat(), anchor.isoformat()))
    return {"today": today.isoformat(), "as_of": anchor.isoformat(), "data_status": data_status(c), "meals": meals, "tomorrow_total_kg": days[1]["total_recommended_kg"],
            "expected_students_today": sum(m["predicted_attendance"] for m in meals), "peak_meal_attendance": max(m["predicted_attendance"] for m in meals), "recommended_kg_today": days[0]["total_recommended_kg"],
            "kpis": k, "daily": waste_summary(c, 30).get("daily", []),
            "weekly": _series(yr, "week"), "monthly": _series(yr, "month"), "pred_vs_actual": [{**r, "predicted": round(r["predicted"]), "actual": round(r["actual"])} for r in pva],
            "alerts": alerts_for(c, days, today)}


# ------------------------------------------------------------------ models / admin
def model_performance(c):
    latest = rows(c, "SELECT target, MAX(trained_at) t FROM model_runs GROUP BY target")
    out = {}
    for l in latest:
        out[l["target"]] = rows(c, "SELECT model_name, cv_rmse, mae, rmse, r2, wape, n_train, n_test, selected, data_source, note, trained_at FROM model_runs WHERE target=? AND trained_at=? ORDER BY cv_rmse",
                                (l["target"], l["t"]))
    hist = rows(c, "SELECT trained_at, target, model_name, rmse, mae, data_source FROM model_runs WHERE selected=1 ORDER BY trained_at DESC LIMIT 20")
    ab = rows(c, """SELECT f.meal, ROUND(AVG(ABS(f.predicted_attendance - m.actual_attendance)),1) mae, COUNT(*) n FROM forecasts f JOIN meal_records m ON m.date=f.date AND m.meal=f.meal GROUP BY f.meal""")
    return {"latest": out, "history": hist, "live_error_by_meal": ab, "data_status": data_status(c)}


def purge_synthetic(c):
    for t in ("dish_records", "meal_records", "feedback"):
        c.execute(f"DELETE FROM {t} WHERE is_synthetic=1")
    c.execute("DELETE FROM forecasts WHERE kind='backtest'")
    c.execute("DELETE FROM forecast_dishes WHERE kind='backtest'")
    c.execute("UPDATE dishes SET preference_score=pref_prior")
    for f in ("attendance.joblib", "dish.joblib"):
        p = MODEL_DIR / f
        if p.exists():
            p.unlink()
    ml.clear_cache()
    return {"message": "Simulated records removed. Forecasts use a capacity prior until real records are entered."}


# ------------------------------------------------------------------ reports
def build_report(c, period="weekly", end=None):
    end = pdate(end) if end else anchor_date(c)
    span = {"daily": 1, "weekly": 7, "monthly": 30}.get(period)
    if not span:
        raise Invalid("period must be daily, weekly or monthly")
    start = end - timedelta(days=span - 1)
    s, e = start.isoformat(), end.isoformat()
    df = _enrich(pd.DataFrame(period_rows(c, start, end)))
    att = rows(c, """SELECT m.date, m.meal, f.predicted_attendance predicted, m.actual_attendance actual, ROUND(f.predicted_attendance - m.actual_attendance) error
                     FROM meal_records m LEFT JOIN forecasts f ON f.date=m.date AND f.meal=m.meal WHERE m.date BETWEEN ? AND ? ORDER BY m.date,
                     CASE m.meal WHEN 'breakfast' THEN 0 WHEN 'lunch' THEN 1 WHEN 'snacks' THEN 2 ELSE 3 END""", (s, e))
    req = rows(c, """SELECT d.name dish, ROUND(SUM(fd.predicted_kg),1) predicted_kg, ROUND(SUM(dr.served_kg+dr.shortage_kg),1) actual_demand_kg,
                     ROUND(SUM(dr.prepared_kg),1) prepared_kg FROM dish_records dr JOIN dishes d ON d.id=dr.dish_id
                     LEFT JOIN forecast_dishes fd ON fd.date=dr.date AND fd.meal=dr.meal AND fd.dish_id=dr.dish_id WHERE dr.date BETWEEN ? AND ? GROUP BY d.id ORDER BY d.name""", (s, e))
    ing = rows(c, """SELECT i.name, i.unit, ROUND(SUM(dr.prepared_kg*1000.0/d.serving_g*ri.qty_per_serving),1) used, ROUND(SUM(dr.prepared_kg*1000.0/d.serving_g*ri.qty_per_serving*i.cost_per_unit)) cost
                   FROM dish_records dr JOIN dishes d ON d.id=dr.dish_id JOIN recipe_items ri ON ri.dish_id=dr.dish_id JOIN ingredients i ON i.id=ri.ingredient_id
                   WHERE dr.date BETWEEN ? AND ? GROUP BY i.id ORDER BY cost DESC""", (s, e))
    waste, cost, dishes = {}, {}, []
    if not df.empty:
        waste = {k: round(float(df[k].sum()), 1) for k in ("prepared_kg", "served_kg", "leftover_kg", "plate_waste_kg", "shortage_kg", "discarded_kg")}
        waste["leftover_pct"] = round(waste["leftover_kg"] / waste["prepared_kg"] * 100, 1)
        waste["plate_pct"] = round(waste["plate_waste_kg"] / waste["served_kg"] * 100, 1)
        g = df.groupby("name").agg(prepared_kg=("prepared_kg", "sum"), leftover_kg=("leftover_kg", "sum"), plate_waste_kg=("plate_waste_kg", "sum"),
                                   leftover_cost=("leftover_cost", "sum")).reset_index()
        g["leftover_pct"] = g["leftover_kg"] / g["prepared_kg"] * 100
        dishes = [{k: (round(v, 1) if isinstance(v, float) else v) for k, v in r.items()} for r in g.sort_values("leftover_cost", ascending=False).head(10).to_dict("records")]
        tot_att = c.execute("SELECT SUM(actual_attendance) FROM meal_records WHERE date BETWEEN ? AND ?", (s, e)).fetchone()[0] or 1
        cost = {"production_cost": round(float(df["prep_cost"].sum())), "unserved_leftover_cost": round(float(df["leftover_cost"].sum())),
                "plate_waste_cost": round(float(df["plate_cost"].sum())), "avoidable_waste_cost": round(float(df["avoidable_cost"].sum())),
                "cost_per_student_meal": round(float(df["prep_cost"].sum()) / tot_att, 2)}
    syn = c.execute("SELECT COUNT(*), SUM(is_synthetic) FROM meal_records WHERE date BETWEEN ? AND ?", (s, e)).fetchone()
    mp = model_performance(c)["latest"]
    return {"period": period, "from": s, "to": e, "generated": Date.today().isoformat(), "meal_records": syn[0], "simulated_records": int(syn[1] or 0),
            "notice": ("SIMULATED DATA - figures in this report come from synthetic records and are not real university results." if (syn[1] or 0) > 0 else "Real recorded data."),
            "attendance": att, "requirements": req, "waste": waste, "most_wasted": dishes, "ingredients": ing, "cost": cost, "models": mp}


def report_xlsx(rep) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.append([f"MessMind AI - {rep['period'].title()} Report ({rep['from']} to {rep['to']})"])
    ws["A1"].font = Font(bold=True, size=14, color="166534")
    ws.append([rep["notice"]])
    ws.append([])
    for sect in ("waste", "cost"):
        ws.append([sect.title()])
        ws.cell(ws.max_row, 1).font = Font(bold=True)
        for k, v in rep[sect].items():
            ws.append([k.replace("_", " ").title(), v])
        ws.append([])
    ws.column_dimensions["A"].width = 34

    def sheet(title, data):
        w = wb.create_sheet(title)
        if not data:
            w.append(["No data in this period"])
            return
        w.append(list(data[0].keys()))
        for cell in w[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="166534")
        for r in data:
            w.append(list(r.values()))
        for i, col in enumerate(w.columns, 1):
            w.column_dimensions[chr(64 + i)].width = max(12, min(30, max(len(str(c.value or "")) for c in col) + 2))
    sheet("Attendance", rep["attendance"])
    sheet("Requirements", rep["requirements"])
    sheet("Most wasted", rep["most_wasted"])
    sheet("Ingredients", rep["ingredients"])
    sheet("Models", [{"target": t, **m} for t, ms in rep["models"].items() for m in ms])
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def report_pdf(rep) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    bio = io.BytesIO()
    doc = SimpleDocTemplate(bio, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
    st = getSampleStyleSheet()
    G = colors.HexColor("#166534")
    story = [Paragraph(f"MessMind AI - {rep['period'].title()} Report", st["Title"]), Paragraph(f"{rep['from']} to {rep['to']}", st["Normal"]),
             Spacer(1, 6), Paragraph(f"<b>{rep['notice']}</b>", st["Normal"]), Spacer(1, 10)]

    def table(title, data, cols, limit=25):
        story.append(Paragraph(title, st["Heading2"]))
        if not data:
            story.append(Paragraph("No data in this period.", st["Normal"]))
            return
        body = [cols] + [[(f"{r.get(k):.1f}" if isinstance(r.get(k), float) else str(r.get(k, ""))) for k in cols] for r in data[:limit]]
        t = Table(body, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), G), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, -1), 8),
                               ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f0fdf4")])]))
        story.extend([t, Spacer(1, 8)])
    table("Waste summary (unserved leftovers and plate waste are reported separately)", [rep["waste"]] if rep["waste"] else [], list(rep["waste"].keys()) if rep["waste"] else [])
    table("Cost analysis (INR)", [rep["cost"]] if rep["cost"] else [], list(rep["cost"].keys()) if rep["cost"] else [])
    table("Predicted vs actual attendance", rep["attendance"], ["date", "meal", "predicted", "actual", "error"], 28)
    table("Predicted vs actual food requirement (kg)", rep["requirements"], ["dish", "predicted_kg", "actual_demand_kg", "prepared_kg"])
    table("Most wasted dishes", rep["most_wasted"], ["name", "prepared_kg", "leftover_kg", "leftover_pct", "plate_waste_kg", "leftover_cost"])
    table("Ingredient consumption", rep["ingredients"], ["name", "unit", "used", "cost"])
    sel = [{"target": t, **m} for t, ms in rep["models"].items() for m in ms]
    table("Model performance (hold-out)", sel, ["target", "model_name", "mae", "rmse", "r2", "wape", "selected"])
    doc.build(story)
    return bio.getvalue()
