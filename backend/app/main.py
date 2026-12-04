"""MessMind AI - FastAPI application (REST API + serves the built React frontend)."""
import asyncio, os, re, sqlite3, time
from contextlib import asynccontextmanager
from datetime import date, timedelta
from typing import List, Optional

import jwt as pyjwt
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ml, services as S
from .config import CORS_ORIGINS, FRONTEND_DIST, MEALS, DAYS
from .db import connect, db, init_db, one, rows
from .security import decode_token, hash_pw, make_token, verify_pw

ADMIN, MGR, STAFF_UP, ANY = ("admin",), ("admin", "manager"), ("admin", "manager", "staff"), ("admin", "manager", "staff", "student")


def run_forecasts():
    with db() as c:
        today = date.today()
        S.forecast_week(c, today, store=True)
        for i in range(3):
            S.plan_day(c, today + timedelta(days=i), store=True)


async def forecast_loop():
    while True:
        try:
            await asyncio.to_thread(run_forecasts)
        except Exception as e:  # never kill the scheduler
            print("[forecast job] failed:", e)
        await asyncio.sleep(6 * 3600)


@asynccontextmanager
async def lifespan(app):
    init_db()
    with db() as c:
        empty = c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
    if empty and os.getenv("MESSMIND_AUTOSEED", "1") == "1":
        from .seed import seed_database
        await asyncio.to_thread(seed_database, 270, False, True, True)
    task = asyncio.create_task(forecast_loop())
    yield
    task.cancel()


app = FastAPI(title="MessMind AI", version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin"})
    return resp


@app.exception_handler(S.Invalid)
async def invalid_handler(_, e: S.Invalid):
    return JSONResponse({"detail": str(e)}, status_code=422)


@app.exception_handler(sqlite3.IntegrityError)
async def integrity_handler(_, e):
    return JSONResponse({"detail": f"Database constraint failed: {e}"}, status_code=409)


# ----------------------------------------------------------------------------- dependencies
def get_db():
    c = connect()
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


bearer = HTTPBearer(auto_error=False)


def current_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer), c=Depends(get_db)):
    if not creds:
        raise HTTPException(401, "Not authenticated")
    try:
        payload = decode_token(creds.credentials)
    except pyjwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired session - please sign in again")
    u = one(c, "SELECT id, username, full_name, role FROM users WHERE id=?", (int(payload["sub"]),))
    if not u:
        raise HTTPException(401, "Account no longer exists")
    return u


def require(*roles):
    def dep(u=Depends(current_user)):
        if u["role"] not in roles:
            raise HTTPException(403, "Your role does not allow this action")
        return u
    return dep


# ----------------------------------------------------------------------------- schemas
USERNAME = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=100)


class RegisterIn(BaseModel):
    username: str
    full_name: str = Field(min_length=2, max_length=60)
    password: str = Field(min_length=6, max_length=72)


class UserIn(RegisterIn):
    role: str = Field(pattern="^(admin|manager|staff|student)$")


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=60)
    role: Optional[str] = Field(None, pattern="^(admin|manager|staff|student)$")
    password: Optional[str] = Field(None, min_length=6, max_length=72)


class RecipeItem(BaseModel):
    ingredient_id: int
    qty_per_serving: float = Field(gt=0, le=10)


class DishIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    category: str = "other"
    serving_g: float = Field(gt=0, le=1500)
    status: str = Field("confirmed", pattern="^(confirmed|needs_confirmation)$")
    recipe: Optional[List[RecipeItem]] = None


class MenuEntryIn(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    meal: str
    dish_id: int


class OverrideIn(BaseModel):
    date: str
    meal: str
    dish_ids: List[int] = Field(min_length=1, max_length=12)
    note: Optional[str] = Field(None, max_length=200)


class CsvIn(BaseModel):
    csv: str = Field(min_length=10, max_length=500_000)
    replace: bool = True


class PlanIn(BaseModel):
    date: Optional[str] = None
    meal: Optional[str] = None
    attendance_override: Optional[int] = Field(None, ge=1, le=20000)
    buffer: Optional[float] = Field(None, ge=0, le=0.5)
    temp_c: Optional[float] = Field(None, ge=-10, le=55)
    rain_mm: Optional[float] = Field(None, ge=0, le=500)
    is_holiday: Optional[bool] = None
    is_event: Optional[bool] = None
    is_exam: Optional[bool] = None
    is_break: Optional[bool] = None


class DishRow(BaseModel):
    dish_id: int
    prepared_kg: float = Field(ge=0, le=5000)
    served_kg: float = Field(ge=0, le=5000)
    leftover_kg: float = Field(ge=0, le=5000)
    plate_waste_kg: float = Field(0, ge=0, le=5000)
    shortage_kg: float = Field(0, ge=0, le=5000)
    discarded_kg: float = Field(0, ge=0, le=5000)
    note: Optional[str] = Field(None, max_length=200)


class RecordIn(BaseModel):
    date: str
    meal: str
    actual_attendance: int = Field(ge=0, le=20000)
    expected_attendance: Optional[int] = Field(None, ge=0, le=20000)
    temp_c: Optional[float] = Field(None, ge=-10, le=55)
    rain_mm: Optional[float] = Field(None, ge=0, le=500)
    dishes: List[DishRow] = Field(min_length=1, max_length=20)


class IngredientIn(BaseModel):
    name: str = Field(min_length=2, max_length=50)
    unit: str = "kg"
    stock: float = Field(0, ge=0)
    cost_per_unit: float = Field(ge=0)
    reorder_level: float = Field(0, ge=0)


class RestockIn(BaseModel):
    qty: float = Field(gt=0, le=1e6)
    cost: float = Field(0, ge=0, le=1e8)
    note: Optional[str] = Field(None, max_length=200)


class FeedbackIn(BaseModel):
    dish_id: int
    rating: int = Field(ge=1, le=5)
    quality: int = Field(ge=1, le=5)
    portion: str = Field(pattern="^(small|ok|large)$")
    satisfaction: int = Field(ge=1, le=5)
    comment: Optional[str] = Field(None, max_length=500)


# ----------------------------------------------------------------------------- auth
_fails = {}


@app.post("/api/auth/login")
def login(body: LoginIn, request: Request, c=Depends(get_db)):
    key = f"{request.client.host if request.client else '?'}:{body.username.lower()}"
    tries = [t for t in _fails.get(key, []) if time.time() - t < 300]
    if len(tries) >= 8:
        raise HTTPException(429, "Too many failed attempts. Try again in a few minutes.")
    u = one(c, "SELECT * FROM users WHERE lower(username)=lower(?)", (body.username.strip(),))
    if not u or not verify_pw(body.password, u["password_hash"]):
        _fails[key] = tries + [time.time()]
        raise HTTPException(401, "Incorrect username or password")
    _fails.pop(key, None)
    return {"token": make_token(u), "user": {k: u[k] for k in ("id", "username", "full_name", "role")}}


@app.post("/api/auth/register", status_code=201)
def register(body: RegisterIn, c=Depends(get_db)):
    if not USERNAME.match(body.username):
        raise HTTPException(422, "Username must be 3-30 characters: letters, numbers, . _ -")
    if one(c, "SELECT id FROM users WHERE lower(username)=lower(?)", (body.username,)):
        raise HTTPException(409, "Username already taken")
    c.execute("INSERT INTO users(username,full_name,role,password_hash) VALUES(?,?,?,?)", (body.username, body.full_name.strip(), "student", hash_pw(body.password)))
    return {"message": "Student account created. You can sign in now."}


@app.get("/api/auth/me")
def me(u=Depends(current_user)):
    return u


@app.get("/api/users")
def users(c=Depends(get_db), _=Depends(require(*ADMIN))):
    return rows(c, "SELECT id, username, full_name, role, created_at FROM users ORDER BY role, username")


@app.post("/api/users", status_code=201)
def create_user(body: UserIn, c=Depends(get_db), _=Depends(require(*ADMIN))):
    if not USERNAME.match(body.username):
        raise HTTPException(422, "Username must be 3-30 characters: letters, numbers, . _ -")
    if one(c, "SELECT id FROM users WHERE lower(username)=lower(?)", (body.username,)):
        raise HTTPException(409, "Username already taken")
    c.execute("INSERT INTO users(username,full_name,role,password_hash) VALUES(?,?,?,?)", (body.username, body.full_name.strip(), body.role, hash_pw(body.password)))
    return {"ok": True}


@app.put("/api/users/{uid}")
def update_user(uid: int, body: UserUpdate, c=Depends(get_db), me=Depends(require(*ADMIN))):
    if uid == me["id"] and body.role and body.role != "admin":
        raise HTTPException(400, "You cannot remove your own admin role")
    if body.full_name:
        c.execute("UPDATE users SET full_name=? WHERE id=?", (body.full_name.strip(), uid))
    if body.role:
        c.execute("UPDATE users SET role=? WHERE id=?", (body.role, uid))
    if body.password:
        c.execute("UPDATE users SET password_hash=? WHERE id=?", (hash_pw(body.password), uid))
    return {"ok": True}


@app.delete("/api/users/{uid}")
def delete_user(uid: int, c=Depends(get_db), me=Depends(require(*ADMIN))):
    if uid == me["id"]:
        raise HTTPException(400, "You cannot delete your own account")
    c.execute("DELETE FROM users WHERE id=?", (uid,))
    return {"ok": True}


# ----------------------------------------------------------------------------- meta / dishes / menu
@app.get("/api/health")
def health():
    return {"status": "ok", "time": time.time()}


@app.get("/api/meta")
def meta(c=Depends(get_db), _=Depends(current_user)):
    return {"meals": MEALS, "days": DAYS, "categories": ml.CATS, "data_status": S.data_status(c), "today": date.today().isoformat(),
            "ingredients": rows(c, "SELECT id, name, unit FROM ingredients ORDER BY name")}


@app.get("/api/dishes")
def dishes(c=Depends(get_db), _=Depends(current_user)):
    return S.list_dishes(c)


@app.post("/api/dishes", status_code=201)
def add_dish(b: DishIn, c=Depends(get_db), _=Depends(require(*MGR))):
    return {"id": S.create_dish(c, b.name, b.category, b.serving_g, b.status, [r.model_dump() for r in b.recipe] if b.recipe else None)}


@app.put("/api/dishes/{did}")
def edit_dish(did: int, b: DishIn, c=Depends(get_db), _=Depends(require(*MGR))):
    S.update_dish(c, did, b.name, b.category, b.serving_g, b.status, [r.model_dump() for r in b.recipe] if b.recipe is not None else None)
    return {"ok": True}


@app.delete("/api/dishes/{did}")
def remove_dish(did: int, c=Depends(get_db), _=Depends(require(*MGR))):
    return {"result": S.delete_dish(c, did)}


@app.get("/api/menu/weekly")
def menu_weekly(c=Depends(get_db), _=Depends(current_user)):
    return S.weekly_menu(c)


@app.get("/api/menu/day")
def menu_day(date_: Optional[str] = Query(None, alias="date"), c=Depends(get_db), _=Depends(current_user)):
    d = S.pdate(date_) if date_ else date.today()
    return {"date": d.isoformat(), "day": DAYS[ml.dow_of(d)], "menu": S.day_menu(c, d)}


@app.post("/api/menu", status_code=201)
def menu_add(b: MenuEntryIn, c=Depends(get_db), _=Depends(require(*MGR))):
    S.add_menu_entry(c, b.day_of_week, b.meal, b.dish_id)
    return {"ok": True}


@app.delete("/api/menu/entry/{eid}")
def menu_del(eid: int, c=Depends(get_db), _=Depends(require(*MGR))):
    c.execute("DELETE FROM menu WHERE id=?", (eid,))
    return {"ok": True}


@app.post("/api/menu/override")
def menu_override(b: OverrideIn, c=Depends(get_db), _=Depends(require(*MGR))):
    S.set_override(c, b.date, b.meal, b.dish_ids, b.note)
    return {"ok": True}


@app.delete("/api/menu/override")
def menu_override_del(date_: str = Query(..., alias="date"), meal: str = Query(...), c=Depends(get_db), _=Depends(require(*MGR))):
    c.execute("DELETE FROM menu_overrides WHERE date=? AND meal=?", (S.pdate(date_).isoformat(), S.check_meal(meal)))
    return {"ok": True}


@app.post("/api/menu/import")
def menu_import(b: CsvIn, c=Depends(get_db), _=Depends(require(*MGR))):
    return S.import_menu_csv(c, b.csv, b.replace)


# ----------------------------------------------------------------------------- planning & dashboard
@app.post("/api/plan")
def plan(b: PlanIn, c=Depends(get_db), _=Depends(require(*STAFF_UP))):
    d = S.pdate(b.date) if b.date else date.today()
    scn = {k: v for k, v in b.model_dump().items() if v is not None and k not in ("date",)}
    what_if = any(k in scn for k in ("attendance_override", "buffer", "temp_c", "rain_mm", "is_holiday", "is_event", "is_exam", "is_break"))
    if b.meal:
        S.check_meal(b.meal)
    return S.plan_day(c, d, scn, store=not what_if)


@app.get("/api/forecast/week")
def forecast_week(start: Optional[str] = None, c=Depends(get_db), _=Depends(require(*STAFF_UP))):
    return S.forecast_week(c, S.pdate(start) if start else date.today())


@app.get("/api/dashboard")
def dashboard(c=Depends(get_db), _=Depends(require(*STAFF_UP))):
    return S.dashboard(c)


# ----------------------------------------------------------------------------- records / waste / inventory
@app.post("/api/records", status_code=201)
def add_record(b: RecordIn, c=Depends(get_db), u=Depends(require(*STAFF_UP))):
    return S.save_record(c, u["id"], b.date, b.meal, b.actual_attendance, [r.model_dump() for r in b.dishes], b.expected_attendance, b.temp_c, b.rain_mm)


@app.get("/api/records")
def records(limit: int = Query(40, ge=1, le=200), c=Depends(get_db), _=Depends(require(*STAFF_UP))):
    return S.recent_records(c, limit)


@app.get("/api/records/detail")
def record_detail(date_: str = Query(..., alias="date"), meal: str = Query(...), c=Depends(get_db), _=Depends(require(*STAFF_UP))):
    return S.record_detail(c, S.pdate(date_).isoformat(), S.check_meal(meal))


@app.post("/api/records/import")
def records_import(b: CsvIn, c=Depends(get_db), u=Depends(require(*MGR))):
    return S.import_records_csv(c, u["id"], b.csv)


@app.get("/api/waste/summary")
def waste(days: int = Query(30, ge=7, le=365), c=Depends(get_db), _=Depends(require(*STAFF_UP))):
    return S.waste_summary(c, days)


@app.get("/api/inventory")
def inventory(c=Depends(get_db), _=Depends(require(*STAFF_UP))):
    return S.inventory_summary(c)


@app.post("/api/inventory", status_code=201)
def inv_add(b: IngredientIn, c=Depends(get_db), _=Depends(require(*MGR))):
    return {"id": S.save_ingredient(c, None, b.name, b.unit, b.stock, b.cost_per_unit, b.reorder_level)}


@app.put("/api/inventory/{iid}")
def inv_edit(iid: int, b: IngredientIn, c=Depends(get_db), _=Depends(require(*MGR))):
    S.save_ingredient(c, iid, b.name, b.unit, b.stock, b.cost_per_unit, b.reorder_level)
    return {"ok": True}


@app.delete("/api/inventory/{iid}")
def inv_del(iid: int, c=Depends(get_db), _=Depends(require(*MGR))):
    if c.execute("SELECT COUNT(*) FROM recipe_items WHERE ingredient_id=?", (iid,)).fetchone()[0]:
        raise HTTPException(409, "Ingredient is used in recipes. Remove it from the recipes first.")
    c.execute("DELETE FROM ingredients WHERE id=?", (iid,))
    return {"ok": True}


@app.post("/api/inventory/{iid}/restock")
def inv_restock(iid: int, b: RestockIn, c=Depends(get_db), _=Depends(require(*MGR))):
    S.restock(c, iid, b.qty, b.cost, b.note)
    return {"ok": True}


# ----------------------------------------------------------------------------- feedback
@app.post("/api/feedback", status_code=201)
def feedback_add(b: FeedbackIn, c=Depends(get_db), u=Depends(current_user)):
    S.add_feedback(c, u["id"], b.dish_id, b.rating, b.quality, b.portion, b.satisfaction, b.comment)
    return {"message": "Thank you! Your feedback was recorded."}


@app.get("/api/feedback/summary")
def feedback_summary(c=Depends(get_db), _=Depends(current_user)):
    return S.feedback_summary(c)


@app.get("/api/feedback/comments")
def feedback_comments(c=Depends(get_db), _=Depends(require(*MGR))):
    return rows(c, "SELECT f.date, d.name dish, f.rating, f.portion, f.comment FROM feedback f JOIN dishes d ON d.id=f.dish_id WHERE f.comment IS NOT NULL AND f.comment<>'' ORDER BY f.id DESC LIMIT 50")


# ----------------------------------------------------------------------------- models / reports / admin
@app.get("/api/models")
def models(c=Depends(get_db), _=Depends(require(*MGR))):
    return S.model_performance(c)


@app.post("/api/models/train")
def train(c=Depends(get_db), _=Depends(require(*MGR))):
    out = ml.train_all(c)
    ml.clear_cache()
    return out


@app.get("/api/reports")
def report(period: str = "weekly", date_: Optional[str] = Query(None, alias="date"), c=Depends(get_db), _=Depends(require(*MGR))):
    return S.build_report(c, period, date_)


@app.get("/api/reports/export")
def report_export(period: str = "weekly", fmt: str = Query("pdf", pattern="^(pdf|xlsx)$"), date_: Optional[str] = Query(None, alias="date"),
                  c=Depends(get_db), _=Depends(require(*MGR))):
    rep = S.build_report(c, period, date_)
    name = f"messmind_{period}_{rep['to']}.{fmt}"
    if fmt == "pdf":
        data, mt = S.report_pdf(rep), "application/pdf"
    else:
        data, mt = S.report_xlsx(rep), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(data, media_type=mt, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.delete("/api/admin/synthetic")
def purge(c=Depends(get_db), _=Depends(require(*ADMIN))):
    return S.purge_synthetic(c)


# ----------------------------------------------------------------------------- frontend (single-service deployment)
if FRONTEND_DIST.exists() and (FRONTEND_DIST / "index.html").exists():
    if (FRONTEND_DIST / "assets").exists():
        app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api"):
            raise HTTPException(404, "Not found")
        f = (FRONTEND_DIST / full_path).resolve()
        if full_path and f.is_file() and str(f).startswith(str(FRONTEND_DIST.resolve())):
            return FileResponse(f)
        return FileResponse(FRONTEND_DIST / "index.html")
