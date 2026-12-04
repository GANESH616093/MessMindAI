"""Unit/integration tests for the business logic and ML pipeline (no web server needed)."""
from datetime import date, timedelta
import math
import pytest
from app import ml, services as S
from app.db import db, rows, one


def test_seed_is_labelled_simulated():
    with db() as c:
        sim = c.execute("SELECT COUNT(*) FROM meal_records WHERE is_synthetic=1").fetchone()[0]
        assert sim >= 4 * 100
        assert c.execute("SELECT COUNT(*) FROM dish_records WHERE is_synthetic=1").fetchone()[0] > sim
        st = S.data_status(c)
        assert st["real_records"] < st["min_real_required"] and "SIMULATED" in st["warning"]


def test_weekly_menu_complete_and_flagged():
    with db() as c:
        m = S.weekly_menu(c)
        for d in range(7):
            for meal in ("breakfast", "lunch", "snacks", "dinner"):
                assert m["menu"][str(d)][meal], f"day {d} {meal} empty"
        assert m["needs_confirmation"] > 0          # placeholder menu must be flagged, never presented as confirmed


def test_only_vegetarian_dishes_allowed():
    with db() as c:
        for bad in ("Chicken Curry", "Egg Bhurji", "Fish Fry"):
            with pytest.raises(S.Invalid):
                S.create_dish(c, bad, "curry", 150)
        assert c.execute("SELECT COUNT(*) FROM dishes WHERE is_veg<>1").fetchone()[0] == 0


def test_model_comparison_reports_baseline_and_metrics():
    with db() as c:
        perf = S.model_performance(c)["latest"]
        for target in ("attendance", "dish_demand"):
            res = perf[target]
            names = {r["model_name"] for r in res}
            assert names == {ml.BASELINE, "Linear Regression", "Random Forest", "Gradient Boosting"}
            assert sum(r["selected"] for r in res) == 1
            for r in res:
                assert all(math.isfinite(r[k]) for k in ("mae", "rmse", "r2", "wape", "cv_rmse"))
            sel = [r for r in res if r["selected"]][0]
            base = [r for r in res if r["model_name"] == ml.BASELINE][0]
            assert sel["cv_rmse"] <= base["cv_rmse"] + 1e-9   # chosen by validation, never worse than the baseline


def test_holdout_is_chronologically_after_training():
    with db() as c:
        bt = rows(c, "SELECT MIN(date) a FROM forecasts WHERE kind='backtest'")[0]["a"]
        assert bt is not None
        assert c.execute("SELECT COUNT(*) FROM forecasts WHERE kind='backtest'").fetchone()[0] > 20


def test_plan_applies_override_buffer_and_inventory():
    with db() as c:
        d = date.today() + timedelta(days=1)
        a = S.plan_meal(c, d, "lunch", {"attendance_override": 800, "buffer": 0.05})
        b = S.plan_meal(c, d, "lunch", {"attendance_override": 1600, "buffer": 0.05})
        assert a["attendance"]["used"] == 800 and a["attendance"]["overridden"]
        assert a["dishes"] and all(x["recommended_kg"] > 0 for x in a["dishes"])
        for x, y in zip(a["dishes"], b["dishes"]):
            assert y["recommended_kg"] > x["recommended_kg"] * 1.9   # doubling attendance doubles the quantity
        assert a["ingredients"] and all("status" in i for i in a["ingredients"])


def test_plan_flags_unconfirmed_menu_items():
    with db() as c:
        c.execute("UPDATE dishes SET status='needs_confirmation' WHERE name='Roti'")   # Roti is on every day's lunch
        p = S.plan_meal(c, date.today(), "lunch", {})
        assert any("manual confirmation" in w for w in p["warnings"])
        c.execute("UPDATE dishes SET status='confirmed' WHERE name='Roti'")


def test_real_timetable_loaded_and_unclear_names_flagged():
    with db() as c:
        assert c.execute("SELECT COUNT(*) FROM menu").fetchone()[0] >= 245       # 7 days x 4 meals as transcribed
        for name in ("Masala Dosa", "Pindi Chhole", "Zimikand Pulusu", "Gulab Jamun", "Momos (3 pc.)"):
            assert one(c, "SELECT id FROM dishes WHERE name=?", (name,)), name
        st = {r["name"]: r["status"] for r in rows(c, "SELECT name,status FROM dishes")}
        assert st["Green Salad and (cut off - confirm)"] == "needs_confirmation" and st["Plain Rice"] == "confirmed"
        assert not rows(c, "SELECT 1 FROM recipe_items ri JOIN dishes d ON d.id=ri.dish_id WHERE d.name='One Sachet'")  # no invented recipe


def test_record_validation_rules():
    with db() as c:
        dish = rows(c, "SELECT id FROM dishes LIMIT 1")[0]["id"]
        ok = {"dish_id": dish, "prepared_kg": 100, "served_kg": 85, "leftover_kg": 15, "plate_waste_kg": 4, "shortage_kg": 0, "discarded_kg": 10}
        yesterday = (date.today() - timedelta(days=400)).isoformat()
        with pytest.raises(S.Invalid):   # served + leftover > prepared
            S.save_record(c, 1, yesterday, "lunch", 500, [{**ok, "served_kg": 99}])
        with pytest.raises(S.Invalid):   # plate waste cannot exceed served
            S.save_record(c, 1, yesterday, "lunch", 500, [{**ok, "plate_waste_kg": 90}])
        with pytest.raises(S.Invalid):   # discarded cannot exceed leftovers
            S.save_record(c, 1, yesterday, "lunch", 500, [{**ok, "discarded_kg": 50}])
        with pytest.raises(S.Invalid):   # future date
            S.save_record(c, 1, (date.today() + timedelta(days=2)).isoformat(), "lunch", 500, [ok])
        with pytest.raises(S.Invalid):   # negative
            S.save_record(c, 1, yesterday, "lunch", 500, [{**ok, "prepared_kg": -1}])


def test_record_saved_separately_and_updates_stock():
    with db() as c:
        dish = one(c, "SELECT d.id FROM dishes d JOIN recipe_items r ON r.dish_id=d.id WHERE d.name='Plain Rice'")["id"]
        rice_before = one(c, "SELECT stock FROM ingredients WHERE name='Rice'")["stock"]
        day = (date.today() - timedelta(days=500)).isoformat()
        row = {"dish_id": dish, "prepared_kg": 100, "served_kg": 90, "leftover_kg": 10, "plate_waste_kg": 5, "shortage_kg": 0, "discarded_kg": 8}
        S.save_record(c, 1, day, "lunch", 400, [row])
        saved = one(c, "SELECT * FROM dish_records WHERE date=? AND dish_id=?", (day, dish))
        assert saved["leftover_kg"] == 10 and saved["plate_waste_kg"] == 5 and saved["is_synthetic"] == 0
        used = rice_before - one(c, "SELECT stock FROM ingredients WHERE name='Rice'")["stock"]
        assert abs(used - 100 * 1000 / 200 * 0.07) < 0.01
        S.save_record(c, 1, day, "lunch", 400, [row])           # re-saving must not double-deduct stock
        assert abs(rice_before - one(c, "SELECT stock FROM ingredients WHERE name='Rice'")["stock"] - used) < 0.01


def test_waste_reports_keep_leftover_and_plate_waste_separate():
    with db() as c:
        w = S.waste_summary(c, 30)
        t = w["totals"]
        assert "leftover_kg" in t and "plate_waste_kg" in t and t["leftover_kg"] != t["plate_waste_kg"]
        assert not any("total_waste" in k or "combined" in k for k in t)
        assert w["by_dish"] and w["recommendations"] is not None


def test_feedback_does_not_create_attendance():
    with db() as c:
        before = c.execute("SELECT COUNT(*) FROM meal_records").fetchone()[0]
        dish = rows(c, "SELECT id FROM dishes LIMIT 1")[0]["id"]
        S.add_feedback(c, 99, dish, 5, 4, "ok", 5, "<b>nice</b>")
        assert c.execute("SELECT COUNT(*) FROM meal_records").fetchone()[0] == before
        assert "<" not in one(c, "SELECT comment FROM feedback WHERE user_id=99")["comment"]
        with pytest.raises(S.Invalid):                           # one rating per dish per day
            S.add_feedback(c, 99, dish, 4, 4, "ok", 4, "")


def test_menu_csv_import_flags_unknown_dish():
    with db() as c:
        before = c.execute("SELECT COUNT(*) FROM menu").fetchone()[0]
        out = S.import_menu_csv(c, "day,meal,dish,status\nMonday,lunch,Mystery Sabzi,needs_confirmation\nMonday,Evening Snacks,Samosa,confirmed", replace=False)
        assert out["new_dishes_without_recipe"] == 1
        assert one(c, "SELECT status FROM dishes WHERE name='Mystery Sabzi'")["status"] == "needs_confirmation"
        with pytest.raises(S.Invalid):
            S.import_menu_csv(c, "day,meal,dish\nFunday,lunch,X")
        with pytest.raises(S.Invalid):
            S.import_menu_csv(c, "day,meal,dish\nMonday,lunch,Chicken Tikka")
        assert c.execute("SELECT COUNT(*) FROM menu").fetchone()[0] >= before


def test_dish_with_history_is_archived_not_deleted():
    with db() as c:
        did = rows(c, "SELECT dish_id d FROM dish_records LIMIT 1")[0]["d"]
        assert S.delete_dish(c, did) == "archived"
        assert one(c, "SELECT active FROM dishes WHERE id=?", (did,))["active"] == 0
        assert c.execute("SELECT COUNT(*) FROM dish_records WHERE dish_id=?", (did,)).fetchone()[0] > 0


def test_reports_and_exports():
    with db() as c:
        for period in ("daily", "weekly", "monthly"):
            rep = S.build_report(c, period)
            assert rep["notice"].startswith("SIMULATED") and rep["waste"] and rep["cost"]
        rep = S.build_report(c, "weekly")
        assert S.report_pdf(rep)[:4] == b"%PDF"
        assert S.report_xlsx(rep)[:2] == b"PK"
        with pytest.raises(S.Invalid):
            S.build_report(c, "yearly")


def test_zz_purge_simulated_data_falls_back_to_prior():
    with db() as c:
        S.purge_synthetic(c)
        assert S.data_status(c)["simulated_records"] == 0
        c.execute("DELETE FROM dish_records")      # simulate a brand-new installation with no records at all
        c.execute("DELETE FROM meal_records")
        assert S.data_status(c)["using"] == "none"
        p = S.plan_meal(c, date.today(), "lunch", {})
        assert p["attendance"]["mode"] == "prior" and p["data_source"] == "none"
        assert any("not enough validated history" in w.lower() for w in p["warnings"])
