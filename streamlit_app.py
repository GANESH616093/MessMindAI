"""MessMind AI - Streamlit front end.

Run locally :  streamlit run streamlit_app.py
Deploy      :  Streamlit Community Cloud -> main file path = streamlit_app.py (repo root)

This file talks to the SAME business logic as the FastAPI version (backend/app/services.py, ml.py, db.py),
so no feature logic is duplicated. The first start creates the SQLite database, the demo menu, simulated data
and trains the models (~30-90 s, shown with a spinner); later starts are instant.
"""
import os
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="MessMind AI", page_icon="🍽️", layout="wide", initial_sidebar_state="expanded")

# --------------------------------------------------------------------------------------------- environment
# 1. Local time zone (cloud servers run in UTC; meal dates must follow the campus clock).
os.environ.setdefault("MESSMIND_TZ", "Asia/Kolkata")
try:
    os.environ["TZ"] = os.environ["MESSMIND_TZ"]
    time.tzset()
except (AttributeError, KeyError):   # Windows has no tzset
    pass


# 2. Secrets: Streamlit Cloud "Secrets" are exposed as st.secrets; copy simple string ones to env vars.
def _load_secrets():
    try:
        for k, v in st.secrets.items():
            if isinstance(v, (str, int, float, bool)) and k.startswith("MESSMIND_"):
                os.environ.setdefault(k, str(v))
    except Exception:   # no secrets file -> perfectly fine
        pass


_load_secrets()


# 3. Writable storage: the repo folder is writable on Streamlit Cloud (but ephemeral). Fall back to a temp dir if not.
def _writable(p: Path) -> bool:
    try:
        p.mkdir(parents=True, exist_ok=True)
        t = p / ".w"
        t.write_text("x")
        t.unlink()
        return True
    except OSError:
        return False


if "MESSMIND_DB" not in os.environ:
    if _writable(ROOT / "database") and _writable(ROOT / "ml_models"):
        os.environ["MESSMIND_DB"] = str(ROOT / "database" / "messmind.db")
        os.environ["MESSMIND_MODELS"] = str(ROOT / "ml_models")
    else:
        tmp = Path(tempfile.gettempdir()) / "messmind"
        os.environ["MESSMIND_DB"] = str(tmp / "messmind.db")
        os.environ["MESSMIND_MODELS"] = str(tmp / "models")

# 4. The backend package is imported as `app` (the pickled model files reference `app.ml`).
BACKEND = str(ROOT / "backend")
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from app import ml, services as S                       # noqa: E402
from app.config import DAYS, MEALS, MIN_REAL_RECORDS     # noqa: E402
from app.db import db, init_db, one, rows                # noqa: E402
from app.security import hash_pw, verify_pw              # noqa: E402

ADMIN, MGR, STAFF_UP, ALL = ("admin",), ("admin", "manager"), ("admin", "manager", "staff"), ("admin", "manager", "staff", "student")
MEAL_LABEL = {"breakfast": "Breakfast", "lunch": "Lunch", "snacks": "Evening snacks", "dinner": "Dinner"}
GREEN = "#166534"

st.markdown(
    """
<style>
.block-container{padding-top:2.2rem;max-width:1250px}
div[data-testid="stMetric"]{background:#f0fdf4;border:1px solid #bbf7d0;border-radius:14px;padding:12px 16px}
div[data-testid="stMetric"] label{color:#166534!important}
</style>""",
    unsafe_allow_html=True,
)


# --------------------------------------------------------------------------------------------- bootstrap
@st.cache_resource(show_spinner=False)
def _shared():
    """Process-wide state: data version (cache busting) and failed-login tracker."""
    return {"ver": 0, "fails": {}}


def bump():
    """Call after every write so cached read-models refresh."""
    _shared()["ver"] += 1
    st.cache_data.clear()


@st.cache_resource(show_spinner="First start: building database, simulated data and training models (about a minute)...")
def bootstrap():
    init_db()
    with db() as c:
        empty = c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
    if empty:
        from app.seed import seed_database
        seed_database(270, False, True, True)
    else:
        from app.config import MODEL_DIR
        with db() as c:
            has_data = c.execute("SELECT COUNT(*) FROM meal_records").fetchone()[0] > 0
        if has_data and not (MODEL_DIR / "attendance.joblib").exists():
            with db() as c:
                ml.train_all(c)
    return True


# --------------------------------------------------------------------------------------------- helpers
def run(fn, *a, **k):
    with db() as c:
        return fn(c, *a, **k)


def guarded(fn, ok_msg=None):
    """Run a write; show friendly errors instead of a stack trace. Returns (ok, result)."""
    import sqlite3
    try:
        res = fn()
        bump()
        if ok_msg:
            st.success(ok_msg)
        return True, res
    except S.Invalid as e:
        st.error(str(e))
    except sqlite3.IntegrityError as e:
        st.error(f"Database constraint failed: {e}")
    except Exception as e:   # noqa: BLE001
        st.error(f"Unexpected error: {e}")
    return False, None


def user():
    return st.session_state.get("user")


def sim_banner(status):
    if status and status.get("warning"):
        st.warning(status["warning"], icon="⚠️")


def df_(data, cols=None, rename=None):
    d = pd.DataFrame(data)
    if cols and not d.empty:
        d = d[[c for c in cols if c in d.columns]]
    if rename:
        d = d.rename(columns=rename)
    return d


def show(data, cols=None, rename=None, height=None):
    d = df_(data, cols, rename)
    if d.empty:
        st.info("No data to show yet.")
    else:
        kw = {"height": height} if height else {}
        st.dataframe(d, hide_index=True, **kw)


def page_head(title, sub=None):
    st.title(title)
    if sub:
        st.caption(sub)


def style_fig(fig, h=330):
    fig.update_layout(height=h, margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=-0.2),
                      colorway=[GREEN, "#f59e0b", "#ef4444", "#3b82f6", "#8b5cf6"])
    return fig


def csv_bytes(data):
    return pd.DataFrame(data).to_csv(index=False).encode()


# --------------------------------------------------------------------------------------------- cached read-models
@st.cache_data(ttl=300, show_spinner=False)
def c_dashboard(ver, today):
    return run(S.dashboard)


@st.cache_data(ttl=300, show_spinner=False)
def c_waste(ver, days):
    return run(S.waste_summary, days)


@st.cache_data(ttl=300, show_spinner=False)
def c_inventory(ver):
    return run(S.inventory_summary)


@st.cache_data(ttl=300, show_spinner=False)
def c_week(ver, start):
    return run(lambda c: S.forecast_week(c, S.pdate(start), store=False))


@st.cache_data(ttl=300, show_spinner=False)
def c_models(ver):
    return run(S.model_performance)


@st.cache_data(ttl=300, show_spinner=False)
def c_feedback(ver):
    return run(S.feedback_summary)


@st.cache_data(ttl=300, show_spinner=False)
def c_report(ver, period, end):
    return run(S.build_report, period, end)


def V():
    return _shared()["ver"]


# --------------------------------------------------------------------------------------------- login
def login_page():
    left, mid, right = st.columns([1, 1.4, 1])
    with mid:
        st.markdown("## 🍽️ MessMind AI")
        st.caption("Intelligent university mess food demand forecasting and waste reduction")
        tab_in, tab_up = st.tabs(["Sign in", "Student sign-up"])
        with tab_in:
            with st.form("login"):
                u = st.text_input("Username")
                p = st.text_input("Password", type="password")
                go_ = st.form_submit_button("Sign in", type="primary")
            if go_:
                fails = _shared()["fails"]
                key = u.strip().lower()
                tries = [t for t in fails.get(key, []) if time.time() - t < 300]
                if len(tries) >= 8:
                    st.error("Too many failed attempts. Try again in a few minutes.")
                else:
                    with db() as c:
                        row = one(c, "SELECT * FROM users WHERE lower(username)=lower(?)", (u.strip(),))
                    if row and verify_pw(p, row["password_hash"]):
                        fails.pop(key, None)
                        st.session_state["user"] = {k: row[k] for k in ("id", "username", "full_name", "role")}
                        st.rerun()
                    else:
                        fails[key] = tries + [time.time()]
                        st.error("Incorrect username or password")
            with st.expander("Demo accounts (simulation build)"):
                st.markdown(
                    "| Role | Username | Password |\n|---|---|---|\n| Admin | `admin` | `admin123` |\n| Manager | `manager` | `manager123` |\n"
                    "| Staff | `staff` | `staff123` |\n| Student | `student` | `student123` |")
                st.caption("Change these passwords (Admin -> Users) before any real use.")
        with tab_up:
            with st.form("signup", clear_on_submit=True):
                name = st.text_input("Full name")
                un = st.text_input("Choose a username", help="3-30 characters: letters, numbers, . _ -")
                pw = st.text_input("Password (min 6 characters)", type="password")
                ok = st.form_submit_button("Create student account")
            if ok:
                import re
                if not re.match(r"^[A-Za-z0-9_.-]{3,30}$", un or ""):
                    st.error("Username must be 3-30 characters: letters, numbers, . _ -")
                elif len((name or "").strip()) < 2 or len(pw or "") < 6 or len(pw) > 72:
                    st.error("Enter your name and a password of 6-72 characters.")
                else:
                    with db() as c:
                        taken = one(c, "SELECT id FROM users WHERE lower(username)=lower(?)", (un,))
                    if taken:
                        st.error("Username already taken")
                    else:
                        with db() as c:
                            c.execute("INSERT INTO users(username,full_name,role,password_hash) VALUES(?,?,?,?)",
                                      (un, name.strip(), "student", hash_pw(pw)))
                        st.success("Student account created. Open the 'Sign in' tab.")


# --------------------------------------------------------------------------------------------- pages
def page_dashboard():
    page_head("Dashboard", "Today's forecast, cooking recommendations, waste KPIs and alerts")
    d = c_dashboard(V(), date.today().isoformat())
    sim_banner(d["data_status"])
    a, b, c_, e = st.columns(4)
    a.metric("Expected students today", f"{d['expected_students_today']:,}")
    b.metric("Peak meal attendance", f"{d['peak_meal_attendance']:,}")
    c_.metric("Recommended food today", f"{d['recommended_kg_today']:,.0f} kg")
    e.metric("Tomorrow (total)", f"{d['tomorrow_total_kg']:,.0f} kg")
    k = d["kpis"]
    if k:
        st.subheader(f"Last 30 days (to {d['as_of']})")
        a, b, c_, e, f = st.columns(5)
        a.metric("Prepared", f"{k['prepared_kg']:,} kg")
        b.metric("Unserved leftover", f"{k['leftover_kg']:,} kg", f"{k['leftover_pct']}% of prepared", delta_color="inverse")
        c_.metric("Plate waste", f"{k['plate_waste_kg']:,} kg")
        e.metric("Waste cost", f"₹{k['waste_cost']:,}")
        f.metric("Potential savings", f"₹{k['potential_savings']:,}")

    st.subheader("Today's meals")
    t = pd.DataFrame(d["meals"])
    if not t.empty:
        t["meal"] = t["meal"].map(MEAL_LABEL)
        t["dishes"] = t["dishes"].map(lambda x: ", ".join(x))
        st.dataframe(t.rename(columns={"predicted_attendance": "predicted", "recommended_kg": "recommend kg", "actual_attendance": "actual",
                                       "prepared_kg": "prepared kg", "served_kg": "served kg", "leftover_kg": "leftover kg"}),
                     hide_index=True)

    st.subheader("Alerts")
    if not d["alerts"]:
        st.success("No alerts.")
    for al in d["alerts"][:12]:
        {"high": st.error, "medium": st.warning}.get(al["level"], st.info)(al["text"])

    c1, c2 = st.columns(2)
    with c1:
        if d["daily"]:
            dd = pd.DataFrame(d["daily"]).tail(30)
            fig = go.Figure()
            for col, nm in (("prepared_kg", "Prepared"), ("served_kg", "Served"), ("leftover_kg", "Leftover")):
                fig.add_trace(go.Scatter(x=dd["date"], y=dd[col], name=nm, mode="lines"))
            st.plotly_chart(style_fig(fig.update_layout(title="Daily food (kg)")))
    with c2:
        if d["pred_vs_actual"]:
            pv = pd.DataFrame(d["pred_vs_actual"])
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=pv["date"], y=pv["actual"], name="Actual"))
            fig.add_trace(go.Scatter(x=pv["date"], y=pv["predicted"], name="Predicted", line=dict(dash="dash")))
            st.plotly_chart(style_fig(fig.update_layout(title="Predicted vs actual attendance (all meals/day)")))
    if d["weekly"]:
        w = pd.DataFrame(d["weekly"])
        fig = px.bar(w, x="k", y=["served", "leftover", "plate"], barmode="stack", title="Weekly food: served / leftover / plate waste (kg)",
                     labels={"k": "Week starting", "value": "kg", "variable": ""})
        st.plotly_chart(style_fig(fig))


# ---- menu
def page_menu():
    u = user()
    can_edit = u["role"] in MGR
    page_head("Menu", "Weekly timetable, today's menu, dishes and special days")
    tabs = ["Weekly timetable", "Menu for a date"] + (["Edit timetable", "Dishes", "Special day", "Import / export"] if can_edit else [])
    T = st.tabs(tabs)

    with T[0]:
        wm = run(S.weekly_menu)
        if wm["needs_confirmation"]:
            st.warning(f"{wm['needs_confirmation']} dishes are flagged ⚠ (transcribed unclearly). Please verify them against the official board.")
        grid = []
        for meal in MEALS:
            r = {"Meal": MEAL_LABEL[meal]}
            for i, day in enumerate(DAYS):
                items = wm["menu"].get(str(i), {}).get(meal, [])
                r[day] = "\n".join(("⚠ " if x["status"] == "needs_confirmation" else "") + x["name"] for x in items)
            grid.append(r)
        st.dataframe(pd.DataFrame(grid), hide_index=True, row_height=170)

    with T[1]:
        d = st.date_input("Date", date.today(), key="menu_date")
        dm = run(S.day_menu, d)
        st.subheader(f"{DAYS[ml.dow_of(d)]}, {d.isoformat()}")
        cols = st.columns(4)
        for col, meal in zip(cols, MEALS):
            with col:
                st.markdown(f"**{MEAL_LABEL[meal]}**")
                items = dm[meal]
                if items and items[0].get("override"):
                    st.caption("special-day menu")
                for x in items:
                    st.write(("⚠ " if x["status"] == "needs_confirmation" else "• ") + x["name"])
                if not items:
                    st.caption("nothing scheduled")

    if not can_edit:
        return
    dishes = run(S.list_dishes)
    dname = {x["id"]: x["name"] for x in dishes}
    dby = {x["name"]: x["id"] for x in dishes}

    with T[2]:
        c1, c2 = st.columns(2)
        day = c1.selectbox("Day", range(7), format_func=lambda i: DAYS[i])
        meal = c2.selectbox("Meal", MEALS, format_func=MEAL_LABEL.get, key="edit_meal")
        cur = run(lambda c: rows(c, "SELECT id, dish_id FROM menu WHERE day_of_week=? AND meal=? ORDER BY id", (day, meal)))
        cur_names = [dname[x["dish_id"]] for x in cur if x["dish_id"] in dname]
        sel = st.multiselect("Dishes served", sorted(dby), default=cur_names, key=f"ms_{day}_{meal}")
        if st.button("Save this slot", type="primary"):
            def save():
                with db() as c:
                    for x in cur:
                        if dname.get(x["dish_id"]) not in sel:
                            c.execute("DELETE FROM menu WHERE id=?", (x["id"],))
                    for n in sel:
                        S.add_menu_entry(c, day, meal, dby[n])
            guarded(save, f"Saved {DAYS[day]} {MEAL_LABEL[meal]}.")

    with T[3]:
        dishes_tab(dishes)

    with T[4]:
        c1, c2 = st.columns(2)
        od = c1.date_input("Date", date.today() + timedelta(days=1), key="ov_date")
        om = c2.selectbox("Meal", MEALS, format_func=MEAL_LABEL.get, key="ov_meal")
        existing = run(S.menu_for, od, om)
        default = [x["name"] for x in existing]
        osel = st.multiselect("Special menu", sorted(dby), default=default, key=f"ov_{od}_{om}")
        note = st.text_input("Note (e.g. Diwali dinner)")
        b1, b2 = st.columns(2)
        if b1.button("Apply special menu", type="primary", disabled=not osel):
            guarded(lambda: run(S.set_override, od.isoformat(), om, [dby[n] for n in osel], note), "Special menu saved.")
        if b2.button("Revert to normal menu"):
            guarded(lambda: run(lambda c: c.execute("DELETE FROM menu_overrides WHERE date=? AND meal=?", (od.isoformat(), om))), "Reverted.")
        st.markdown("**Upcoming special days**")
        show(run(lambda c: rows(c, "SELECT mo.date, mo.meal, GROUP_CONCAT(d.name, ', ') AS dishes, MAX(mo.note) AS note FROM menu_overrides mo "
                                   "JOIN dishes d ON d.id=mo.dish_id WHERE mo.date>=? GROUP BY mo.date, mo.meal ORDER BY mo.date", (date.today().isoformat(),))))

    with T[5]:
        wm = run(S.weekly_menu)
        flat = [{"day": DAYS[int(dw)], "meal": m, "dish": x["name"], "status": x["status"]}
                for dw, ms in wm["menu"].items() for m, xs in ms.items() for x in xs]
        st.download_button("Download current timetable (CSV)", csv_bytes(flat), "menu_timetable.csv", "text/csv")
        st.markdown("**Import a timetable** (columns: `day, meal, dish[, status, category, serving_g]`)")
        up = st.file_uploader("CSV file", type="csv")
        replace = st.checkbox("Replace the whole weekly menu (all-or-nothing)", True)
        if up and st.button("Import timetable", type="primary"):
            ok, res = guarded(lambda: run(S.import_menu_csv, up.getvalue().decode("utf-8-sig"), replace))
            if ok:
                st.success(f"Imported {res['entries']} entries. New dishes without recipe: {res['new_dishes_without_recipe']}.")


def dishes_tab(dishes):
    ings = run(lambda c: rows(c, "SELECT id, name, unit FROM ingredients ORDER BY name"))
    iname = {i["name"]: i["id"] for i in ings}
    st.dataframe(pd.DataFrame([{"Dish": d["name"], "Category": d["category"], "Serving g": d["serving_g"], "Status": d["status"],
                                "Cost/serving ₹": d["cost_per_serving"], "Ingredients": len(d["recipe"])} for d in dishes]), hide_index=True, height=260)
    mode = st.radio("Action", ["Edit a dish", "Add a dish"], horizontal=True)
    cur = None
    if mode == "Edit a dish":
        cur = next(d for d in dishes if d["name"] == st.selectbox("Dish", [d["name"] for d in dishes]))
    key = f"dish_{cur['id'] if cur else 'new'}"
    c1, c2, c3, c4 = st.columns([3, 1.5, 1.5, 1.5])
    name = c1.text_input("Name", cur["name"] if cur else "", key=key + "n")
    cat = c2.selectbox("Category", ml.CATS, index=ml.CATS.index(cur["category"]) if cur and cur["category"] in ml.CATS else 0, key=key + "c")
    srv = c3.number_input("Serving (g)", 5.0, 1500.0, float(cur["serving_g"]) if cur else 150.0, key=key + "s")
    stat = c4.selectbox("Status", ["confirmed", "needs_confirmation"], index=0 if not cur or cur["status"] == "confirmed" else 1, key=key + "t")
    rec = pd.DataFrame([{"ingredient": r["name"], "qty_per_serving": r["qty_per_serving"]} for r in (cur["recipe"] if cur else [])],
                       columns=["ingredient", "qty_per_serving"])
    st.caption("Recipe: quantity of each ingredient per ONE serving (in the ingredient's unit)")
    edited = st.data_editor(rec, num_rows="dynamic", key=key + "r", column_config={
        "ingredient": st.column_config.SelectboxColumn("Ingredient", options=list(iname), required=True),
        "qty_per_serving": st.column_config.NumberColumn("Qty per serving", min_value=0.0001, max_value=10.0, format="%.4f", required=True)})
    recipe = [{"ingredient_id": iname[r.ingredient], "qty_per_serving": float(r.qty_per_serving)}
              for r in edited.dropna().itertuples() if r.ingredient in iname]
    b1, b2 = st.columns([1, 1])
    if b1.button("Save dish", type="primary"):
        if cur:
            guarded(lambda: run(S.update_dish, cur["id"], name, cat, srv, stat, recipe), "Dish updated.")
        else:
            guarded(lambda: run(S.create_dish, name, cat, srv, stat, recipe), "Dish added.")
    if cur and b2.button("Delete / archive dish"):
        ok, res = guarded(lambda: run(S.delete_dish, cur["id"]))
        if ok:
            st.success(f"Dish {res}.")


# ---- planner
def page_planner():
    page_head("Planner & food quantity calculator", "Dish-wise cooking quantities from predicted attendance, recipes, buffer, stock and history")
    c1, c2 = st.columns(2)
    d = c1.date_input("Date", date.today() + timedelta(days=1))
    meal = c2.selectbox("Meal", MEALS, index=1, format_func=MEAL_LABEL.get)
    with st.expander("Scenario (what-if) controls", expanded=False):
        a, b, c, e = st.columns(4)
        att = a.number_input("Override attendance (blank = AI)", 0, 20000, 0, help="0 = use the AI prediction")
        buf = b.number_input("Safety buffer %  (0 = default)", 0.0, 50.0, 0.0, step=0.5)
        use_t = c.checkbox("Set temperature")
        temp = c.number_input("Temperature °C", -10.0, 55.0, 28.0, disabled=not use_t)
        use_r = e.checkbox("Set rain")
        rain = e.number_input("Rain mm", 0.0, 500.0, 0.0, disabled=not use_r)
        f = st.columns(4)
        flags = {k: f[i].checkbox(lbl) for i, (k, lbl) in enumerate([("is_holiday", "Holiday"), ("is_event", "Campus event"),
                                                                    ("is_exam", "Exam period"), ("is_break", "Semester break")])}
    scn = {"meal": meal}
    if att:
        scn["attendance_override"] = int(att)
    if buf:
        scn["buffer"] = buf / 100
    if use_t:
        scn["temp_c"] = temp
    if use_r:
        scn["rain_mm"] = rain
    for k, v in flags.items():
        if v:
            scn[k] = True
    what_if = len(scn) > 1
    try:
        with st.spinner("Calculating..."):
            plan = run(lambda c: S.plan_day(c, d, scn, store=not what_if))
    except S.Invalid as e:
        st.error(str(e))
        return
    sim_banner(plan["data_status"])
    if what_if:
        st.info("What-if scenario active - forecasts are not stored.")
    p = next(m for m in plan["meals"] if m["meal"] == meal)
    a = p["attendance"]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Predicted attendance", f"{a['predicted']:,}", f"range {a['low']:,}-{a['high']:,}", delta_color="off")
    m2.metric("Used for calculation", f"{a['used']:,}" + (" (override)" if a["overridden"] else ""))
    m3.metric("Total food to cook", f"{p['total_recommended_kg']:,.1f} kg")
    m4.metric("Model", a["model"], a["mode"], delta_color="off")
    for w in p["warnings"]:
        st.warning(w)
    st.subheader("Dishes")
    dd = pd.DataFrame(p["dishes"])
    if dd.empty:
        st.info("No dishes scheduled for this meal.")
    else:
        view = dd[["name", "category", "grams_per_student", "predicted_demand_kg", "buffer_pct", "recommended_kg", "servings",
                   "historical_practice_kg", "potential_saving_kg", "potential_saving_inr", "waste_risk", "buffer_reason"]]
        st.dataframe(view.rename(columns={"grams_per_student": "g/student", "predicted_demand_kg": "demand kg", "buffer_pct": "buffer %",
                                          "recommended_kg": "cook kg", "historical_practice_kg": "usual kg", "potential_saving_kg": "save kg",
                                          "potential_saving_inr": "save ₹", "waste_risk": "risk", "buffer_reason": "why"}), hide_index=True)
        fig = px.bar(dd, x="name", y=["predicted_demand_kg", "recommended_kg"], barmode="group", labels={"value": "kg", "name": "", "variable": ""})
        st.plotly_chart(style_fig(fig, 300))
        with st.expander("Ingredients per dish"):
            for it in p["dishes"]:
                st.markdown(f"**{it['name']}** - {it['servings']} servings")
                show(it["ingredients"])
    st.subheader("Ingredient requirement vs stock")
    show(p["ingredients"], rename={"purchase_qty": "buy qty", "purchase_cost": "buy cost ₹", "requirement_cost": "cost ₹"})
    with st.expander(f"Whole day: {plan['day']} {plan['date']}"):
        st.metric("Total food for the day", f"{plan['total_recommended_kg']:,.1f} kg")
        show(plan["ingredients"])
    if p["ingredients"]:
        st.download_button("Download ingredient list (CSV)", csv_bytes(p["ingredients"]), f"ingredients_{d}_{meal}.csv", "text/csv")


# ---- forecast & models
def page_forecast():
    page_head("Forecast & models", "Seven-day attendance forecast and model comparison (time-based validation)")
    start = st.date_input("Forecast from", date.today())
    wk = pd.DataFrame(c_week(V(), start.isoformat()))
    if not wk.empty:
        wk["label"] = wk["day"] + " " + wk["date"].str[5:]
        fig = go.Figure()
        for meal in MEALS:
            s = wk[wk["meal"] == meal]
            fig.add_trace(go.Scatter(x=s["label"], y=s["predicted"], name=MEAL_LABEL[meal], mode="lines+markers",
                                     error_y=dict(type="data", symmetric=False, array=s["high"] - s["predicted"], arrayminus=s["predicted"] - s["low"], thickness=1)))
        st.plotly_chart(style_fig(fig.update_layout(title="Predicted attendance with 80% range"), 380))
        piv = wk.pivot(index="label", columns="meal", values="predicted")[MEALS]
        st.dataframe(piv.rename(columns=MEAL_LABEL))
        if wk["mode"].iloc[0] != "ml":
            st.warning(f"Using '{wk['model'].iloc[0]}' ({wk['mode'].iloc[0]} mode) - the ML model is not available or not enough history.")
    m = c_models(V())
    sim_banner(m["data_status"])
    st.subheader("Latest model comparison (hold-out)")
    for target, res in m["latest"].items():
        st.markdown(f"**{target.replace('_', ' ').title()}**")
        t = pd.DataFrame(res)
        t["selected"] = t["selected"].map({1: "✅ selected", 0: ""})
        st.dataframe(t[["model_name", "cv_rmse", "mae", "rmse", "r2", "wape", "n_train", "n_test", "selected", "data_source"]], hide_index=True)
    if m["live_error_by_meal"]:
        st.markdown("**Live forecast error (mean absolute error, attendance)**")
        show(m["live_error_by_meal"])
    st.caption("Models are chosen by time-series cross-validation only; the hold-out period is never used for selection. "
               "R² on simulated data only shows that the pipeline works.")
    if st.button("Retrain models now", type="primary"):
        with st.spinner("Training (about a minute)..."):
            ok, out = guarded(lambda: _retrain())
        if ok:
            st.success("Training finished." if out.get("trained") else out.get("reason", "Nothing to train."))
            st.rerun()


def _retrain():
    with db() as c:
        out = ml.train_all(c)
    ml.clear_cache()
    return out


# ---- waste
def page_waste():
    page_head("Food waste", "Unserved leftovers (kitchen side) and plate waste (consumer side) are tracked separately")
    can_import = user()["role"] in MGR
    T = st.tabs(["Summary", "Enter record", "History"] + (["Import CSV"] if can_import else []))
    with T[0]:
        days = st.select_slider("Period (days)", [7, 14, 30, 60, 90, 180, 365], 30)
        w = c_waste(V(), days)
        sim_banner(run(S.data_status))
        if not w["totals"]:
            st.info("No waste records in this period.")
        else:
            t = w["totals"]
            a, b, c, e, f = st.columns(5)
            a.metric("Prepared", f"{t['prepared_kg']:,.0f} kg")
            b.metric("Unserved leftover", f"{t['leftover_kg']:,.0f} kg", f"{t['leftover_pct']:.1f}%", delta_color="inverse")
            c.metric("Plate waste", f"{t['plate_waste_kg']:,.0f} kg", f"{t['plate_pct']:.1f}%", delta_color="inverse")
            e.metric("Shortage", f"{t['shortage_kg']:,.0f} kg")
            f.metric("Avoidable cost", f"₹{t['avoidable_cost']:,.0f}")
            st.subheader("Recommendations")
            if not w["recommendations"]:
                st.success("No dish stands out right now.")
            for r in w["recommendations"]:
                (st.error if r["severity"] == "high" else st.warning)(r["text"])
            c1, c2 = st.columns(2)
            bd = pd.DataFrame(w["by_dish"]).head(12)
            c1.plotly_chart(style_fig(px.bar(bd, x="leftover_cost", y="name", orientation="h", title="Top dishes by unserved-leftover cost (₹)",
                                             labels={"leftover_cost": "₹", "name": ""}).update_yaxes(autorange="reversed"), 380))
            bm = pd.DataFrame(w["by_meal"])
            bm["meal"] = bm["meal"].map(MEAL_LABEL)
            c2.plotly_chart(style_fig(px.bar(bm, x="meal", y=["leftover_kg", "plate_waste_kg"], barmode="group", title="By meal (kg)",
                                             labels={"value": "kg", "variable": "", "meal": ""}), 380))
            bday = pd.DataFrame(w["by_day"])
            st.plotly_chart(style_fig(px.bar(bday, x="day", y=["leftover_kg", "plate_waste_kg"], barmode="group", title="By weekday (kg)",
                                             labels={"value": "kg", "variable": "", "day": ""}), 300))
            with st.expander("All dishes"):
                show(w["by_dish"], ["name", "n", "prepared_kg", "leftover_kg", "leftover_pct", "plate_waste_kg", "plate_pct", "shortage_events", "leftover_cost"])
            st.caption(w.get("note", ""))

    with T[1]:
        record_form()

    with T[2]:
        recs = run(S.recent_records, 60)
        show(recs, rename={"actual_attendance": "attendance", "is_synthetic": "simulated"})
        if recs:
            labels = [f"{r['date']} - {MEAL_LABEL[r['meal']]}" for r in recs]
            pick = st.selectbox("Show dish detail", labels)
            r = recs[labels.index(pick)]
            show(run(S.record_detail, r["date"], r["meal"]), ["name", "prepared_kg", "served_kg", "leftover_kg", "plate_waste_kg", "shortage_kg", "discarded_kg"])

    if can_import:
        with T[3]:
            st.markdown("Columns: `date, meal, actual_attendance, dish, prepared_kg, served_kg, leftover_kg[, plate_waste_kg, shortage_kg, discarded_kg]`")
            up = st.file_uploader("Records CSV", type="csv")
            if up and st.button("Import records", type="primary"):
                ok, res = guarded(lambda: run(S.import_records_csv, user()["id"], up.getvalue().decode("utf-8-sig")))
                if ok:
                    st.success(f"Saved {res['meal_records_saved']} meal records.")
                    for e in res["errors"]:
                        st.warning(e)


def record_form():
    c1, c2, c3 = st.columns(3)
    d = c1.date_input("Date", date.today(), max_value=date.today(), key="rec_date")
    meal = c2.selectbox("Meal", MEALS, format_func=MEAL_LABEL.get, key="rec_meal")
    att = c3.number_input("Actual attendance", 0, 20000, 0, key=f"rec_att_{d}_{meal}")
    dishes = run(S.menu_for, d, meal)
    if not dishes:
        st.info("No dishes are scheduled for this meal. Add them under Menu first.")
        return
    old = {x["dish_id"]: x for x in run(S.record_detail, d.isoformat(), meal)}
    if old:
        st.info("A record already exists for this meal - saving will overwrite it.")
    base = pd.DataFrame([{"Dish": x["name"], "Prepared kg": old.get(x["id"], {}).get("prepared_kg", 0.0), "Served kg": old.get(x["id"], {}).get("served_kg", 0.0),
                          "Unserved leftover kg": old.get(x["id"], {}).get("leftover_kg", 0.0), "Plate waste kg": old.get(x["id"], {}).get("plate_waste_kg", 0.0),
                          "Shortage kg": old.get(x["id"], {}).get("shortage_kg", 0.0), "Discarded kg": old.get(x["id"], {}).get("discarded_kg", 0.0)} for x in dishes])
    num = {c: st.column_config.NumberColumn(c, min_value=0.0, max_value=5000.0, step=0.1, format="%.1f") for c in base.columns[1:]}
    ed = st.data_editor(base, hide_index=True, disabled=["Dish"], column_config=num, key=f"rec_ed_{d}_{meal}")
    st.caption("Rules: served + unserved leftover ≤ prepared; plate waste ≤ served; discarded ≤ unserved leftover.")
    w1, w2 = st.columns(2)
    temp = w1.number_input("Temperature °C (optional)", -10.0, 55.0, value=None, key=f"rec_t_{d}")
    rain = w2.number_input("Rain mm (optional)", 0.0, 500.0, value=None, key=f"rec_r_{d}")
    if st.button("Save record", type="primary"):
        rows_ = [{"dish_id": x["id"], "prepared_kg": r["Prepared kg"], "served_kg": r["Served kg"], "leftover_kg": r["Unserved leftover kg"],
                  "plate_waste_kg": r["Plate waste kg"], "shortage_kg": r["Shortage kg"], "discarded_kg": r["Discarded kg"]}
                 for x, (_, r) in zip(dishes, ed.iterrows())]
        guarded(lambda: run(lambda c: S.save_record(c, user()["id"], d, meal, att, rows_, None, temp, rain)), "Record saved. Inventory stock was updated.")


# ---- inventory
def page_inventory():
    can = user()["role"] in MGR
    page_head("Inventory & cost", "Stock, days of cover and waste cost")
    inv = c_inventory(V())
    a, b, c, e = st.columns(4)
    a.metric("Stock value", f"₹{inv['stock_value']:,}")
    b.metric("Production cost (30d)", f"₹{inv['production_cost_30d']:,}")
    c.metric("Cost per meal served", f"₹{inv['cost_per_meal_served']}" if inv["cost_per_meal_served"] else "-")
    e.metric("Avoidable waste (30d)", f"₹{inv['avoidable_waste_cost_30d']:,}")
    items = pd.DataFrame(inv["items"])
    if items.empty:
        st.info("No ingredients yet.")
        return
    low = items[items["status"] != "ok"]
    if len(low):
        st.warning("Needs attention: " + ", ".join(f"{r.name} ({r.status})" for r in low.itertuples()))
    st.dataframe(items[["name", "unit", "stock", "reorder_level", "used_30d", "avg_daily_use", "days_of_cover", "cost_per_unit", "stock_value", "status"]], hide_index=True)
    if not can:
        return
    T = st.tabs(["Restock", "Add / edit ingredient"])
    with T[0]:
        sel = st.selectbox("Ingredient", items["name"], key="rs_ing")
        row = items[items["name"] == sel].iloc[0]
        q, cst = st.columns(2)
        qty = q.number_input(f"Quantity received ({row['unit']})", 0.0, 1e6, 0.0)
        cost = cst.number_input("Total cost ₹", 0.0, 1e8, 0.0)
        note = st.text_input("Note")
        if st.button("Add stock", type="primary"):
            guarded(lambda: run(S.restock, int(row["id"]), qty, cost, note), f"Added {qty} {row['unit']} of {sel}.")
    with T[1]:
        mode = st.radio("Mode", ["Edit existing", "Add new"], horizontal=True)
        cur = items[items["name"] == st.selectbox("Ingredient", items["name"], key="ed_ing")].iloc[0] if mode == "Edit existing" else None
        k = f"ing_{cur['id'] if cur is not None else 'new'}"
        a, b, c, e, f = st.columns(5)
        n = a.text_input("Name", cur["name"] if cur is not None else "", key=k + "n")
        un = b.selectbox("Unit", ["kg", "L", "g", "pcs"], index=["kg", "L", "g", "pcs"].index(cur["unit"]) if cur is not None else 0, key=k + "u")
        stock = c.number_input("Stock", 0.0, 1e6, float(cur["stock"]) if cur is not None else 0.0, key=k + "s")
        cp = e.number_input("Cost / unit ₹", 0.0, 1e5, float(cur["cost_per_unit"]) if cur is not None else 0.0, key=k + "c")
        rl = f.number_input("Reorder level", 0.0, 1e6, float(cur["reorder_level"]) if cur is not None else 0.0, key=k + "r")
        b1, b2 = st.columns(2)
        if b1.button("Save ingredient", type="primary"):
            guarded(lambda: run(S.save_ingredient, int(cur["id"]) if cur is not None else None, n, un, stock, cp, rl), "Saved.")
        if cur is not None and b2.button("Delete ingredient"):
            def delete():
                with db() as c:
                    if c.execute("SELECT COUNT(*) FROM recipe_items WHERE ingredient_id=?", (int(cur["id"]),)).fetchone()[0]:
                        raise S.Invalid("Ingredient is used in recipes. Remove it from the recipes first.")
                    c.execute("DELETE FROM ingredients WHERE id=?", (int(cur["id"]),))
            guarded(delete, "Deleted.")


# ---- feedback
def page_feedback():
    u = user()
    page_head("Feedback", "Rate dishes - your ratings tune menu preference (they are never counted as attendance)")
    dishes = run(S.list_dishes)
    T = st.tabs(["Rate a dish", "Results"] + (["Comments"] if u["role"] in MGR else []))
    with T[0]:
        with st.form("fb", clear_on_submit=True):
            name = st.selectbox("Dish", [d["name"] for d in dishes])
            a, b, c = st.columns(3)
            rating = a.slider("Overall rating", 1, 5, 4)
            quality = b.slider("Food quality", 1, 5, 4)
            sat = c.slider("Satisfaction", 1, 5, 4)
            portion = st.radio("Portion size", ["small", "ok", "large"], index=1, horizontal=True)
            comment = st.text_area("Comment (optional)", max_chars=500)
            go_ = st.form_submit_button("Submit feedback", type="primary")
        if go_:
            did = next(d["id"] for d in dishes if d["name"] == name)
            guarded(lambda: run(S.add_feedback, u["id"], did, rating, quality, portion, sat, comment), "Thank you! Your feedback was recorded.")
    with T[1]:
        fs = c_feedback(V())
        o = fs["overall"]
        a, b, c = st.columns(3)
        a.metric("Responses", f"{o['n']:,}")
        b.metric("Average rating", o["rating"] or "-")
        c.metric("Average satisfaction", o["satisfaction"] or "-")
        if fs["by_dish"]:
            bd = pd.DataFrame(fs["by_dish"])
            c1, c2 = st.columns(2)
            c1.markdown("**Top rated**")
            c1.dataframe(bd.head(5)[["name", "rating", "n"]], hide_index=True)
            c2.markdown("**Lowest rated**")
            c2.dataframe(bd.sort_values("rating").head(5)[["name", "rating", "n"]], hide_index=True)
            with st.expander("All dishes"):
                st.dataframe(bd[["name", "n", "rating", "quality", "satisfaction", "small", "ok", "large"]], hide_index=True)
        st.caption(fs["note"])
    if u["role"] in MGR:
        with T[2]:
            show(run(lambda c: rows(c, "SELECT f.date, d.name dish, f.rating, f.portion, f.comment FROM feedback f JOIN dishes d ON d.id=f.dish_id "
                                       "WHERE f.comment IS NOT NULL AND f.comment<>'' ORDER BY f.id DESC LIMIT 50")))


# ---- reports
def page_reports():
    page_head("Reports", "Weekly / monthly summaries with PDF and Excel export")
    c1, c2 = st.columns(2)
    period = c1.selectbox("Period", ["daily", "weekly", "monthly"], index=1)
    with db() as c:
        anchor = S.anchor_date(c)
    end = c2.date_input("Period ends on", anchor)
    rep = c_report(V(), period, end.isoformat())
    (st.warning if rep["simulated_records"] else st.success)(rep["notice"])
    st.subheader(f"{rep['period'].title()} report: {rep['from']} to {rep['to']}")
    if rep["waste"]:
        w, c = rep["waste"], rep["cost"]
        a, b, c3, d, e = st.columns(5)
        a.metric("Prepared", f"{w['prepared_kg']} kg")
        b.metric("Unserved leftover", f"{w['leftover_kg']} kg", f"{w['leftover_pct']}%", delta_color="inverse")
        c3.metric("Plate waste", f"{w['plate_waste_kg']} kg", f"{w['plate_pct']}%", delta_color="inverse")
        d.metric("Production cost", f"₹{c['production_cost']:,}")
        e.metric("Cost / student meal", f"₹{c['cost_per_student_meal']}")
    else:
        st.info("No records in this period.")
    T = st.tabs(["Attendance", "Food requirement", "Most wasted", "Ingredients", "Models"])
    with T[0]:
        show(rep["attendance"])
    with T[1]:
        show(rep["requirements"])
    with T[2]:
        show(rep["most_wasted"])
    with T[3]:
        show(rep["ingredients"])
    with T[4]:
        show([{"target": t, **m} for t, ms in rep["models"].items() for m in ms])
    d1, d2 = st.columns(2)
    d1.download_button("Download PDF", S.report_pdf(rep), f"messmind_{period}_{rep['to']}.pdf", "application/pdf")
    d2.download_button("Download Excel", S.report_xlsx(rep), f"messmind_{period}_{rep['to']}.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ---- admin
def page_admin():
    me = user()
    page_head("Admin", "Users and data management")
    T = st.tabs(["Users", "Data & models"])
    with T[0]:
        us = run(lambda c: rows(c, "SELECT id, username, full_name, role, created_at FROM users ORDER BY role, username"))
        show(us)
        st.markdown("**Create user**")
        with st.form("newuser", clear_on_submit=True):
            a, b, c, d = st.columns(4)
            un, fn, pw = a.text_input("Username"), b.text_input("Full name"), c.text_input("Password", type="password")
            role = d.selectbox("Role", ["student", "staff", "manager", "admin"])
            ok = st.form_submit_button("Create", type="primary")
        if ok:
            import re

            def create():
                if not re.match(r"^[A-Za-z0-9_.-]{3,30}$", un):
                    raise S.Invalid("Username must be 3-30 characters: letters, numbers, . _ -")
                if not 6 <= len(pw) <= 72 or len(fn.strip()) < 2:
                    raise S.Invalid("Full name required and password must be 6-72 characters.")
                with db() as c:
                    c.execute("INSERT INTO users(username,full_name,role,password_hash) VALUES(?,?,?,?)", (un, fn.strip(), role, hash_pw(pw)))
            guarded(create, "User created.")
        st.markdown("**Edit / delete user**")
        pick = st.selectbox("User", [x["username"] for x in us])
        u = next(x for x in us if x["username"] == pick)
        a, b, c = st.columns(3)
        nn = a.text_input("Full name", u["full_name"], key=f"un_{u['id']}")
        nr = b.selectbox("Role", ["admin", "manager", "staff", "student"], index=["admin", "manager", "staff", "student"].index(u["role"]), key=f"ur_{u['id']}")
        npw = c.text_input("New password (blank = keep)", type="password", key=f"up_{u['id']}")
        b1, b2 = st.columns(2)
        if b1.button("Update user", type="primary"):
            def upd():
                if u["id"] == me["id"] and nr != "admin":
                    raise S.Invalid("You cannot remove your own admin role.")
                with db() as c:
                    c.execute("UPDATE users SET full_name=?, role=? WHERE id=?", (nn.strip(), nr, u["id"]))
                    if npw:
                        if not 6 <= len(npw) <= 72:
                            raise S.Invalid("Password must be 6-72 characters.")
                        c.execute("UPDATE users SET password_hash=? WHERE id=?", (hash_pw(npw), u["id"]))
            guarded(upd, "User updated.")
        if b2.button("Delete user"):
            def rm():
                if u["id"] == me["id"]:
                    raise S.Invalid("You cannot delete your own account.")
                with db() as c:
                    c.execute("DELETE FROM users WHERE id=?", (u["id"],))
            guarded(rm, "User deleted.")
    with T[1]:
        ds = run(S.data_status)
        st.json(ds)
        st.markdown(f"Models train on **real data only** once at least {MIN_REAL_RECORDS} real meal records exist.")
        st.error("Removing simulated data cannot be undone.")
        sure = st.checkbox("I understand - remove all simulated records")
        if st.button("Remove simulated data", disabled=not sure):
            ok, res = guarded(lambda: run(S.purge_synthetic))
            if ok:
                st.success(res["message"])
        if st.button("Retrain models"):
            with st.spinner("Training..."):
                ok, out = guarded(_retrain)
            if ok:
                st.success("Training finished." if out.get("trained") else out.get("reason"))


# --------------------------------------------------------------------------------------------- router
PAGES = [
    ("Dashboard", page_dashboard, "📊", STAFF_UP, "dashboard"),
    ("Menu", page_menu, "🍛", ALL, "menu"),
    ("Planner & Calculator", page_planner, "🧮", STAFF_UP, "planner"),
    ("Forecast & Models", page_forecast, "🧠", MGR, "forecast"),
    ("Food Waste", page_waste, "🗑️", STAFF_UP, "waste"),
    ("Inventory & Cost", page_inventory, "📦", STAFF_UP, "inventory"),
    ("Feedback", page_feedback, "💬", ALL, "feedback"),
    ("Reports", page_reports, "📄", MGR, "reports"),
    ("Admin", page_admin, "🛡️", ADMIN, "admin"),
]


def main():
    bootstrap()
    u = user()
    if not u:
        login_page()
        return
    with db() as c:   # session must survive only while the account exists
        row = one(c, "SELECT id, username, full_name, role FROM users WHERE id=?", (u["id"],))
    if not row:
        st.session_state.pop("user", None)
        st.rerun()
    st.session_state["user"] = u = row
    pages = [st.Page(fn, title=t, icon=i, url_path=p, default=(n == 0 and u["role"] != "student") or (u["role"] == "student" and t == "Menu"))
             for n, (t, fn, i, roles, p) in enumerate(PAGES) if u["role"] in roles]
    nav = st.navigation(pages)
    with st.sidebar:
        st.markdown(f"**{u['full_name']}**  \n`{u['role']}`")
        if st.button("Sign out"):
            st.session_state.clear()
            st.rerun()
    nav.run()


main()
