"""HTTP-level tests: authentication, role-based access control and validation. Run with: pytest -q"""
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def token(user, pw):
    r = client.post("/api/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_health_and_auth_required():
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/dashboard").status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": "wrong"}).status_code == 401


def test_roles_admin_manager_staff_student():
    adm, mgr, stf, stu = (token("admin", "admin123"), token("manager", "manager123"), token("staff", "staff123"), token("student", "student123"))
    assert client.get("/api/dashboard", headers=adm).status_code == 200
    assert client.get("/api/dashboard", headers=stf).status_code == 200
    assert client.get("/api/dashboard", headers=stu).status_code == 403         # students never see production data
    assert client.get("/api/users", headers=mgr).status_code == 403             # admin only
    assert client.get("/api/users", headers=adm).status_code == 200
    assert client.post("/api/menu", headers=stf, json={"day_of_week": 1, "meal": "lunch", "dish_id": 1}).status_code == 403
    assert client.get("/api/menu/weekly", headers=stu).status_code == 200         # everyone can read the menu
    assert client.get("/api/reports", headers=stf).status_code == 403
    assert client.get("/api/reports", headers=mgr).status_code == 200
    assert client.delete("/api/admin/synthetic", headers=mgr).status_code == 403


def test_student_cannot_modify_production_records():
    stu = token("student", "student123")
    body = {"date": "2026-01-01", "meal": "lunch", "actual_attendance": 100,
            "dishes": [{"dish_id": 1, "prepared_kg": 10, "served_kg": 9, "leftover_kg": 1}]}
    assert client.post("/api/records", headers=stu, json=body).status_code == 403
    assert client.post("/api/inventory/1/restock", headers=stu, json={"qty": 5}).status_code == 403
    assert client.post("/api/models/train", headers=stu).status_code == 403


def test_input_validation():
    stf = token("staff", "staff123")
    bad = {"date": "2026-01-01", "meal": "lunch", "actual_attendance": -5,
           "dishes": [{"dish_id": 1, "prepared_kg": 10, "served_kg": 9, "leftover_kg": 1}]}
    assert client.post("/api/records", headers=stf, json=bad).status_code == 422
    over = {**bad, "actual_attendance": 100, "dishes": [{"dish_id": 1, "prepared_kg": 10, "served_kg": 12, "leftover_kg": 1}]}
    assert client.post("/api/records", headers=stf, json=over).status_code == 422
    mgr = token("manager", "manager123")
    assert client.post("/api/dishes", headers=mgr, json={"name": "Chicken Biryani", "category": "rice", "serving_g": 200}).status_code == 422
    assert client.post("/api/auth/register", json={"username": "x", "full_name": "Test User", "password": "secret1"}).status_code == 422


def test_register_student_and_submit_feedback():
    r = client.post("/api/auth/register", json={"username": "new_student", "full_name": "New Student", "password": "secret12"})
    assert r.status_code == 201
    h = token("new_student", "secret12")
    assert client.get("/api/auth/me", headers=h).json()["role"] == "student"
    dish = client.get("/api/dishes", headers=h).json()[0]["id"]
    fb = {"dish_id": dish, "rating": 5, "quality": 4, "portion": "ok", "satisfaction": 5, "comment": "Great"}
    assert client.post("/api/feedback", headers=h, json=fb).status_code == 201
    assert client.post("/api/feedback", headers=h, json=fb).status_code == 422   # duplicate same day


def test_plan_and_exports():
    mgr = token("manager", "manager123")
    p = client.post("/api/plan", headers=mgr, json={"meal": "lunch", "attendance_override": 800})
    assert p.status_code == 200 and len(p.json()["meals"]) == 4
    assert client.get("/api/reports/export?period=weekly&fmt=pdf", headers=mgr).content[:4] == b"%PDF"
    assert client.get("/api/reports/export?period=weekly&fmt=xlsx", headers=mgr).content[:2] == b"PK"
