"""Machine-learning pipeline for MessMind AI.

Two targets are modelled:
  1. ATTENDANCE  - students eating each meal (one row per date x meal)
  2. DISH DEMAND - grams taken per attending student for each dish (one row per date x meal x dish)

For each target we compare a historical-average BASELINE with Linear Regression, Random Forest and Gradient Boosting.
Validation is TIME-BASED (no shuffling): TimeSeriesSplit cross-validation on the training period picks the model,
and the final 20% of dates is a untouched hold-out used for the reported MAE / RMSE / R2 / WAPE.
"""
import json
import urllib.request
from datetime import date as Date, datetime
import joblib
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin, clone
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .config import (MEALS, MODEL_DIR, MIN_REAL_RECORDS, MIN_TRAIN_ROWS, HOSTEL_CAPACITY,
                     USE_LIVE_WEATHER, UNIVERSITY_LAT, UNIVERSITY_LON)
from .db import rows

BASELINE = "Historical Average (baseline)"
KINDS = ["holiday", "event", "exam", "break"]
CATS = ["main", "bread", "rice", "dal", "curry", "snack", "sweet", "beverage", "side", "other", "tiffin", "chutney", "fruit"]
BASE_RATE = {"breakfast": 0.55, "lunch": 0.78, "snacks": 0.50, "dinner": 0.85}

MEAL_FEATS = (["dow", "meal_idx", "month", "is_holiday", "is_event", "is_exam", "is_break", "temp_c", "rain_mm",
               "appeal", "lag1", "roll4"] + [f"dow_{i}" for i in range(7)] + [f"meal_{i}" for i in range(4)])
DISH_FEATS = (["serving_g", "pref", "meal_idx", "dow", "month", "temp_c", "rain_mm", "is_holiday", "is_event",
               "is_exam", "is_break", "n_dishes", "hist10"] + [f"cat_{c}" for c in CATS] + [f"meal_{i}" for i in range(4)])


# ----------------------------------------------------------------------------- estimators
class BaselineGroup(BaseEstimator, RegressorMixin):
    """Historical average of the target for each group (e.g. weekday x meal, or dish)."""
    def __init__(self, cols=("dow", "meal_idx")):
        self.cols = cols

    def fit(self, X, y):
        df = X[list(self.cols)].copy()
        df["_y"] = np.asarray(y, dtype=float)
        self.means_ = {(k if isinstance(k, tuple) else (k,)): v
                       for k, v in df.groupby(list(self.cols))["_y"].mean().items()}
        self.global_ = float(np.mean(y))
        return self

    def predict(self, X):
        return np.array([self.means_.get(tuple(k), self.global_)
                         for k in X[list(self.cols)].itertuples(index=False, name=None)], dtype=float)


class Sel(BaseEstimator, RegressorMixin):
    """Wraps an estimator so it only sees the named feature columns."""
    def __init__(self, est=None, cols=None):
        self.est = est
        self.cols = cols

    def fit(self, X, y):
        self.est_ = clone(self.est).fit(X[self.cols], y)
        return self

    def predict(self, X):
        return self.est_.predict(X[self.cols])


def candidates(feats, base_cols):
    return {
        BASELINE: lambda: BaselineGroup(cols=base_cols),
        "Linear Regression": lambda: Sel(make_pipeline(StandardScaler(), LinearRegression()), feats),
        "Random Forest": lambda: Sel(RandomForestRegressor(n_estimators=200, max_depth=12, min_samples_leaf=3,
                                                           random_state=42, n_jobs=-1), feats),
        "Gradient Boosting": lambda: Sel(GradientBoostingRegressor(n_estimators=250, learning_rate=0.05, max_depth=3,
                                                                   subsample=0.9, random_state=42), feats),
    }


def metrics(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    return {"mae": float(mean_absolute_error(y, p)), "rmse": float(np.sqrt(mean_squared_error(y, p))),
            "r2": float(r2_score(y, p)) if len(y) > 1 else float("nan"),
            "wape": float(np.abs(y - p).sum() / max(np.abs(y).sum(), 1e-9))}


# ----------------------------------------------------------------------------- feature frames
def dow_of(d: Date) -> int:
    return (d.weekday() + 1) % 7   # Sunday = 0


def _events(c):
    ev = {}
    for r in rows(c, "SELECT date, kind FROM events"):
        ev.setdefault(r["date"], set()).add(r["kind"])
    return ev


def _onehots(df, meal=True):
    if meal:
        for i in range(4):
            df[f"meal_{i}"] = (df["meal_idx"] == i).astype(int)
    return df


def meal_frame(c, where="1=1"):
    mr = pd.DataFrame(rows(c, f"SELECT date, meal, actual_attendance AS y, temp_c, rain_mm FROM meal_records WHERE {where} ORDER BY date"))
    if mr.empty:
        return mr
    app = pd.DataFrame(rows(c, "SELECT dr.date, dr.meal, AVG(d.preference_score) AS appeal FROM dish_records dr "
                               "JOIN dishes d ON d.id=dr.dish_id GROUP BY dr.date, dr.meal"))
    mr = mr.merge(app, on=["date", "meal"], how="left") if not app.empty else mr.assign(appeal=1.0)
    mr["appeal"] = mr["appeal"].fillna(1.0)
    dt = pd.to_datetime(mr["date"])
    mr["dow"] = (dt.dt.weekday + 1) % 7
    mr["month"] = dt.dt.month
    mr["meal_idx"] = mr["meal"].map({m: i for i, m in enumerate(MEALS)})
    ev = _events(c)
    for k in KINDS:
        mr[f"is_{k}"] = mr["date"].map(lambda x, k=k: int(k in ev.get(x, ())))
    mr["temp_c"] = mr["temp_c"].fillna(mr["temp_c"].median() if mr["temp_c"].notna().any() else 25.0)
    mr["rain_mm"] = mr["rain_mm"].fillna(0.0)
    mr = mr.sort_values(["date", "meal_idx"]).reset_index(drop=True)
    g = mr.groupby(["dow", "meal_idx"])["y"]
    mr["lag1"] = g.shift(1)
    mr["roll4"] = g.transform(lambda s: s.shift(1).rolling(4, min_periods=1).mean())
    mr = mr.dropna(subset=["lag1"]).reset_index(drop=True)
    for i in range(7):
        mr[f"dow_{i}"] = (mr["dow"] == i).astype(int)
    return _onehots(mr)


def dish_frame(c, where="1=1"):
    df = pd.DataFrame(rows(c, f"""
        SELECT dr.date, dr.meal, dr.dish_id, dr.served_kg, dr.shortage_kg, mr.actual_attendance AS att, mr.temp_c, mr.rain_mm,
               d.serving_g, d.preference_score AS pref, d.category
        FROM dish_records dr JOIN meal_records mr ON mr.date=dr.date AND mr.meal=dr.meal
        JOIN dishes d ON d.id=dr.dish_id WHERE mr.actual_attendance>0 AND {where} ORDER BY dr.date"""))
    if df.empty:
        return df
    df["y"] = (df["served_kg"] + df["shortage_kg"]) * 1000.0 / df["att"]   # grams demanded per attending student
    dt = pd.to_datetime(df["date"])
    df["dow"] = (dt.dt.weekday + 1) % 7
    df["month"] = dt.dt.month
    df["meal_idx"] = df["meal"].map({m: i for i, m in enumerate(MEALS)})
    ev = _events(c)
    for k in KINDS:
        df[f"is_{k}"] = df["date"].map(lambda x, k=k: int(k in ev.get(x, ())))
    df["temp_c"] = df["temp_c"].fillna(25.0)
    df["rain_mm"] = df["rain_mm"].fillna(0.0)
    df = df.sort_values(["date", "meal_idx", "dish_id"]).reset_index(drop=True)
    df["n_dishes"] = df.groupby(["date", "meal"])["dish_id"].transform("count")
    df["hist10"] = df.groupby("dish_id")["y"].transform(lambda s: s.shift(1).rolling(10, min_periods=1).mean())
    df = df.dropna(subset=["hist10"]).reset_index(drop=True)
    for cat in CATS:
        df[f"cat_{cat}"] = (df["category"] == cat).astype(int)
    return _onehots(df)


# ----------------------------------------------------------------------------- training
def _compare(df, feats, base_cols, cutoff):
    """Time-based comparison. Returns (results, selected_name, holdout_pred, final_model)."""
    df = df.sort_values("date").reset_index(drop=True)
    tr, te = df[df["date"] < cutoff], df[df["date"] >= cutoff]
    cands = candidates(feats, base_cols)
    if len(tr) < MIN_TRAIN_ROWS or len(te) < 10:
        m = cands[BASELINE]().fit(df, df["y"])
        return ([{"model": BASELINE, "cv_rmse": None, "mae": None, "rmse": None, "r2": None, "wape": None,
                  "n_train": len(df), "n_test": 0, "selected": 1,
                  "note": "Not enough history for validation - baseline only"}], BASELINE, None, m, None)
    tscv = TimeSeriesSplit(n_splits=4)
    results, fitted = [], {}
    for name, mk in cands.items():
        cv = []
        for a, b in tscv.split(tr):
            m = mk().fit(tr.iloc[a], tr.iloc[a]["y"])
            cv.append(np.sqrt(mean_squared_error(tr.iloc[b]["y"], m.predict(tr.iloc[b]))))
        m = mk().fit(tr, tr["y"])
        fitted[name] = m
        results.append({"model": name, "cv_rmse": float(np.mean(cv)), **metrics(te["y"], m.predict(te)),
                        "n_train": len(tr), "n_test": len(te), "selected": 0, "note": ""})
    best = min(results, key=lambda r: r["cv_rmse"])        # selection uses CV only, never the hold-out
    best["selected"] = 1
    final = cands[best["model"]]().fit(df, df["y"])
    pred = pd.Series(fitted[best["model"]].predict(te), index=te.index)
    return results, best["model"], pred, final, te


def _log_runs(c, target, results, source):
    now = datetime.now().isoformat(timespec="seconds")
    for r in results:
        c.execute("INSERT INTO model_runs(trained_at,target,model_name,cv_rmse,mae,rmse,r2,wape,n_train,n_test,selected,data_source,note)"
                  " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (now, target, r["model"], r["cv_rmse"], r["mae"], r["rmse"], r["r2"], r["wape"], r["n_train"],
                   r["n_test"], r["selected"], source, r["note"]))


def train_all(c):
    """Train both targets. Uses real records only once at least MIN_REAL_RECORDS exist, otherwise falls back to
    whatever is available (and says so)."""
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    n_real = c.execute("SELECT COUNT(*) FROM meal_records WHERE is_synthetic=0").fetchone()[0]
    n_all = c.execute("SELECT COUNT(*) FROM meal_records").fetchone()[0]
    if n_all == 0:
        return {"trained": False, "reason": "No meal records available yet."}
    use_real = n_real >= MIN_REAL_RECORDS
    source = "real" if use_real else ("simulated" if n_real == 0 else "simulated+insufficient-real")
    w_mr, w_dr = ("is_synthetic=0", "mr.is_synthetic=0") if use_real else ("1=1", "1=1")

    mf = meal_frame(c, w_mr)
    if mf.empty:
        return {"trained": False, "reason": "Not enough history to build lag features."}
    dates = sorted(mf["date"].unique())
    cutoff = dates[int(len(dates) * 0.8)] if len(dates) >= 20 else "9999-12-31"
    out = {"trained": True, "data_source": source, "cutoff_date": cutoff, "targets": {}}

    c.execute("DELETE FROM forecasts WHERE kind='backtest'")
    c.execute("DELETE FROM forecast_dishes WHERE kind='backtest'")

    res, sel, pred, final, te = _compare(mf, MEAL_FEATS, ("dow", "meal_idx"), cutoff)
    rmse = next((r["rmse"] for r in res if r["model"] == sel and r["rmse"]), None)
    joblib.dump({"model": final, "feats": MEAL_FEATS, "selected": sel, "rmse": rmse, "source": source,
                 "trained_at": datetime.now().isoformat(timespec="seconds")}, MODEL_DIR / "attendance.joblib")
    _log_runs(c, "attendance", res, source)
    att_pred = {}
    if pred is not None:
        for i, p in pred.items():
            r = te.loc[i]
            att_pred[(r["date"], r["meal"])] = float(p)
            lo, hi = p - 1.28 * (rmse or 0), p + 1.28 * (rmse or 0)
            c.execute("INSERT OR IGNORE INTO forecasts(date,meal,predicted_attendance,low,high,model_name,data_source,kind)"
                      " VALUES(?,?,?,?,?,?,?,'backtest')", (r["date"], r["meal"], float(p), float(lo), float(hi), sel, source))
    out["targets"]["attendance"] = {"selected": sel, "results": res}

    df = dish_frame(c, w_dr)
    if len(df) >= 30:
        res2, sel2, pred2, final2, te2 = _compare(df, DISH_FEATS, ("dish_id",), cutoff)
        rmse2 = next((r["rmse"] for r in res2 if r["model"] == sel2 and r["rmse"]), None)
        joblib.dump({"model": final2, "feats": DISH_FEATS, "selected": sel2, "rmse": rmse2, "source": source,
                     "trained_at": datetime.now().isoformat(timespec="seconds")}, MODEL_DIR / "dish.joblib")
        _log_runs(c, "dish_demand", res2, source)
        if pred2 is not None:
            for i, p in pred2.items():
                r = te2.loc[i]
                att = att_pred.get((r["date"], r["meal"]), float(r["att"]))
                kg = max(0.0, float(p)) * att / 1000.0
                c.execute("INSERT OR IGNORE INTO forecast_dishes(date,meal,dish_id,predicted_kg,recommended_kg,kind)"
                          " VALUES(?,?,?,?,?,'backtest')", (r["date"], r["meal"], int(r["dish_id"]), kg, kg * 1.07))
        out["targets"]["dish_demand"] = {"selected": sel2, "results": res2}
    return out


# ----------------------------------------------------------------------------- inference
_cache = {}


def _load(name):
    p = MODEL_DIR / f"{name}.joblib"
    if not p.exists():
        return None
    mt = p.stat().st_mtime
    hit = _cache.get(name)
    if hit and hit[0] == mt:
        return hit[1]
    art = joblib.load(p)
    est = getattr(art["model"], "est_", None)
    if est is not None and "n_jobs" in est.get_params():
        est.set_params(n_jobs=1)
    _cache[name] = (mt, art)
    return art


def clear_cache():
    _cache.clear()


def live_weather(d: Date):
    """Optional: Open-Meteo forecast (free, no key). Returns None on any failure -> climatology is used instead."""
    if not USE_LIVE_WEATHER:
        return None
    try:
        url = (f"https://api.open-meteo.com/v1/forecast?latitude={UNIVERSITY_LAT}&longitude={UNIVERSITY_LON}"
               f"&daily=temperature_2m_mean,precipitation_sum&timezone=auto&start_date={d}&end_date={d}")
        with urllib.request.urlopen(url, timeout=4) as r:
            j = json.load(r)["daily"]
        return {"temp_c": j["temperature_2m_mean"][0], "rain_mm": j["precipitation_sum"][0]}
    except Exception:
        return None


def context_for(c, d: Date, scn: dict):
    """Calendar + weather context for a date, with optional what-if overrides."""
    iso = d.isoformat()
    kinds = {r["kind"] for r in rows(c, "SELECT kind FROM events WHERE date=?", (iso,))}
    ctx = {f"is_{k}": int(k in kinds) for k in KINDS}
    for k in KINDS:
        if scn.get(f"is_{k}") is not None:
            ctx[f"is_{k}"] = int(bool(scn[f"is_{k}"]))
    w = None
    if scn.get("temp_c") is None or scn.get("rain_mm") is None:
        w = live_weather(d)
        if w is None:
            r = c.execute("SELECT AVG(temp_c), AVG(rain_mm) FROM meal_records WHERE strftime('%m',date)=? AND temp_c IS NOT NULL",
                          (f"{d.month:02d}",)).fetchone()
            w = {"temp_c": r[0] if r and r[0] is not None else 25.0, "rain_mm": r[1] if r and r[1] is not None else 0.0}
    ctx["temp_c"] = float(scn["temp_c"]) if scn.get("temp_c") is not None else float(w["temp_c"])
    ctx["rain_mm"] = float(scn["rain_mm"]) if scn.get("rain_mm") is not None else float(w["rain_mm"])
    ctx.update(dow=dow_of(d), month=d.month)
    return ctx


def predict_attendance(c, d: Date, meal: str, scn: dict, appeal: float = 1.0):
    ctx = context_for(c, d, scn)
    last = [r["actual_attendance"] for r in rows(
        c, "SELECT actual_attendance FROM meal_records WHERE meal=? AND date<? AND CAST(strftime('%w',date) AS INTEGER)=? "
           "ORDER BY date DESC LIMIT 4", (meal, d.isoformat(), ctx["dow"]))]
    n_real = c.execute("SELECT COUNT(*) FROM meal_records WHERE is_synthetic=0").fetchone()[0]
    n_all = c.execute("SELECT COUNT(*) FROM meal_records").fetchone()[0]
    source = "real" if n_real >= MIN_REAL_RECORDS else ("simulated" if n_real == 0 else "simulated+insufficient-real")
    if n_all == 0 or not last:
        cap = int(HOSTEL_CAPACITY * BASE_RATE[meal])
        return {"value": cap, "low": int(cap * .85), "high": int(cap * 1.15), "model": "Capacity prior", "mode": "prior",
                "data_source": "none", "context": ctx}
    art = _load("attendance")
    if art is None or art["selected"] == BASELINE:
        v = float(np.mean(last))
        sd = float(np.std(last)) if len(last) > 1 else v * 0.08
        return {"value": round(v), "low": round(v - 1.28 * sd), "high": round(v + 1.28 * sd), "model": BASELINE,
                "mode": "baseline", "data_source": source, "context": ctx}
    X = pd.DataFrame([{**ctx, "meal_idx": MEALS.index(meal), "appeal": appeal, "lag1": last[0], "roll4": float(np.mean(last))}])
    for i in range(7):
        X[f"dow_{i}"] = int(ctx["dow"] == i)
    _onehots(X)
    v = float(art["model"].predict(X)[0])
    v = max(0.0, v)
    band = 1.28 * (art["rmse"] or v * 0.08)
    return {"value": round(v), "low": round(max(0, v - band)), "high": round(v + band), "model": art["selected"],
            "mode": "ml", "data_source": art["source"], "context": ctx}


def predict_dishes(c, dishes, d: Date, meal: str, scn: dict, ctx=None):
    """Grams demanded per attending student for every dish of a meal."""
    ctx = ctx or context_for(c, d, scn)
    art = _load("dish")
    out = []
    feats_rows = []
    for dish in dishes:
        h = [r["y"] for r in rows(c, """SELECT (dr.served_kg+dr.shortage_kg)*1000.0/mr.actual_attendance AS y
              FROM dish_records dr JOIN meal_records mr ON mr.date=dr.date AND mr.meal=dr.meal
              WHERE dr.dish_id=? AND dr.date<? AND mr.actual_attendance>0 ORDER BY dr.date DESC LIMIT 10""",
                                  (dish["id"], d.isoformat()))]
        hist = float(np.mean(h)) if h else None
        feats_rows.append(hist)
        out.append({"dish_id": dish["id"], "hist_gpp": hist})
    use_ml = art is not None and art["selected"] != BASELINE
    for dish, o in zip(dishes, out):
        prior = dish["serving_g"] * 0.9 * (dish.get("preference_score") or 1.0)
        base = o["hist_gpp"] if o["hist_gpp"] is not None else prior
        o.update(gpp=base, model=BASELINE if o["hist_gpp"] is not None else "Serving-size prior",
                 mode="baseline" if o["hist_gpp"] is not None else "prior")
    if use_ml:
        idx = [i for i, o in enumerate(out) if o["hist_gpp"] is not None]
        if idx:
            recs = []
            for i in idx:
                dish = dishes[i]
                recs.append({**ctx, "dish_id": dish["id"], "serving_g": dish["serving_g"],
                             "pref": dish.get("preference_score") or 1.0, "meal_idx": MEALS.index(meal),
                             "n_dishes": len(dishes), "hist10": out[i]["hist_gpp"],
                             **{f"cat_{k}": int(dish["category"] == k) for k in CATS}})
            X = pd.DataFrame(recs)
            _onehots(X)
            preds = art["model"].predict(X)
            for i, p in zip(idx, preds):
                out[i].update(gpp=max(0.0, float(p)), model=art["selected"], mode="ml")
    return out
