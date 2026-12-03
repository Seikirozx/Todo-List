"""
To-Do List App (FastAPI + Supabase) - เวอร์ชันเบื้องต้น

ฟีเจอร์ตามโจทย์ข้อ 3:
- ผู้ใช้แต่ละคนมีรายการงานของตัวเอง (สมัคร / ล็อกอิน)
- แบ่งหมวดหมู่ (category)
- เพิ่ม / ลบงาน
- ตั้งสถานะ: pending / in_progress / completed
- แท็กผู้ที่เกี่ยวข้อง (ใส่ username คั่นด้วย ,)
- ค้นหา + กรองงาน (คำค้น, สถานะ, หมวดหมู่, กำหนดส่ง, ของฉัน/ถูกแท็ก)
- Dashboard สรุปจำนวนงาน
- กำหนดวัน-เวลาครบกำหนด (due date)

ก่อนรัน: สร้างตารางใน Supabase ด้วย schema.sql แล้วใส่ค่าใน .env (ดู .env.example)
รัน:  uvicorn app:app --reload   แล้วเปิด http://127.0.0.1:8000
"""
import hashlib
import os
import re
import secrets
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from fastapi import FastAPI, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from supabase import create_client

load_dotenv()  # อ่านค่าจากไฟล์ .env

# ใช้ secret / service_role key เพราะคุยกับ Supabase จากฝั่ง server เท่านั้น (ห้ามส่ง key นี้ไปหน้าเว็บ)
supabase = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])

app = FastAPI(title="To-Do List")
# SessionMiddleware: เก็บว่าใครล็อกอินอยู่ไว้ใน cookie ที่ถูกเซ็นด้วย SECRET_KEY
app.add_middleware(SessionMiddleware, secret_key=os.environ.get("SECRET_KEY", "dev-secret-change-me"))
templates = Jinja2Templates(directory="templates")

STATUSES = ["pending", "in_progress", "completed"]
TZ = ZoneInfo("Asia/Bangkok")  # ใช้เวลาไทยตอนเช็กงานเลยกำหนด (server อาจอยู่ต่างประเทศ)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    """เข้ารหัส password ด้วย PBKDF2 (มีใน Python อยู่แล้ว) เก็บเป็น 'salt$hash'"""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()
    return secrets.compare_digest(check, digest)


def redirect(url: str) -> RedirectResponse:
    # 303 = หลัง POST ให้เบราว์เซอร์ไปหน้าใหม่ด้วย GET (กันกด refresh แล้วส่งฟอร์มซ้ำ)
    return RedirectResponse(url, status_code=303)


def flash(request: Request, message: str):
    """เก็บข้อความไว้โชว์ครั้งเดียวในหน้าถัดไป"""
    request.session["flash"] = message


def render(request: Request, name: str, **context):
    """render template พร้อมส่ง user ที่ล็อกอินอยู่ และข้อความ flash ไปด้วยทุกหน้า"""
    context["user"] = request.session.get("username")
    context["message"] = request.session.pop("flash", None)
    return templates.TemplateResponse(request, name, context)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
@app.get("/register")
def register_page(request: Request):
    return render(request, "auth.html", mode="register")


@app.post("/register")
def register(request: Request, username: str = Form(...), password: str = Form(...)):
    username = username.strip()

    # จำกัดให้ใช้แค่ a-z 0-9 _ เพราะเอาไปใช้เป็นแท็ก และใส่ใน filter ของ Supabase
    if not re.fullmatch(r"[A-Za-z0-9_]{3,30}", username):
        flash(request, "username ต้องเป็น a-z, 0-9 หรือ _ ยาว 3-30 ตัว")
        return redirect("/register")

    exists = supabase.table("users").select("id").eq("username", username).execute()
    if exists.data:
        flash(request, "username นี้มีคนใช้แล้ว")
        return redirect("/register")

    supabase.table("users").insert(
        {"username": username, "password_hash": hash_password(password)}
    ).execute()
    flash(request, "สมัครสำเร็จ ล็อกอินได้เลย")
    return redirect("/login")


@app.get("/login")
def login_page(request: Request):
    return render(request, "auth.html", mode="login")


@app.post("/login")
def login(request: Request, username: str = Form(...), password: str = Form(...)):
    res = supabase.table("users").select("*").eq("username", username.strip()).execute()
    user = res.data[0] if res.data else None

    if user is None or not verify_password(password, user["password_hash"]):
        flash(request, "username หรือ password ไม่ถูกต้อง")
        return redirect("/login")

    request.session.clear()
    request.session["user_id"] = user["id"]
    request.session["username"] = user["username"]
    return redirect("/")


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return redirect("/login")


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------
@app.get("/")
def index(
    request: Request,
    q: str = "",
    status: str = "",
    category: str = "",
    due: str = "",    # overdue / today / week / none
    owner: str = "",  # mine / tagged
):
    user_id = request.session.get("user_id")
    if not user_id:
        return redirect("/login")
    username = request.session["username"]

    # เวลาตอนนี้ (เวลาไทย) ในรูปแบบเดียวกับที่ Supabase เก็บ เช่น 2026-12-03T14:30:00
    now_dt = datetime.now(TZ).replace(tzinfo=None)
    fmt = "%Y-%m-%dT%H:%M:%S"
    now = now_dt.strftime(fmt)
    today = now_dt.replace(hour=0, minute=0, second=0, microsecond=0)

    # งานของเรา + งานที่คนอื่นแท็กเรา
    #   users(username) = join ตาราง users เพื่อเอาชื่อเจ้าของงานมาด้วย
    #   tags.cs.{bob}   = คอลัมน์ tags (array) "contains" ค่า bob
    query = (
        supabase.table("tasks")
        .select("*, users(username)")
        .or_(f"user_id.eq.{user_id},tags.cs.{{{username}}}")
    )
    if q:
        query = query.ilike("title", f"%{q}%")  # ilike = ค้นแบบไม่สนตัวพิมพ์เล็ก/ใหญ่
    if status:
        query = query.eq("status", status)
    if category:
        query = query.eq("category", category)

    # ----- กรองตามกำหนดส่ง
    #   lt = น้อยกว่า, gte = มากกว่าหรือเท่ากับ, neq = ไม่เท่ากับ
    if due == "overdue":    # เลยกำหนดแล้วแต่ยังไม่เสร็จ
        query = query.lt("due_date", now).neq("status", "completed")
    elif due == "today":    # ครบกำหนดวันนี้ (00:00 ถึงก่อนเที่ยงคืน)
        query = query.gte("due_date", today.strftime(fmt)) \
                     .lt("due_date", (today + timedelta(days=1)).strftime(fmt))
    elif due == "week":     # ครบกำหนดภายใน 7 วันข้างหน้า
        query = query.gte("due_date", now) \
                     .lt("due_date", (now_dt + timedelta(days=7)).strftime(fmt))
    elif due == "none":     # ไม่ได้ตั้งกำหนดส่ง
        query = query.is_("due_date", "null")

    # ----- กรองว่าเป็นงานของใคร
    if owner == "mine":     # งานที่เราสร้างเอง
        query = query.eq("user_id", user_id)
    elif owner == "tagged": # งานของคนอื่นที่แท็กเรา
        query = query.neq("user_id", user_id)

    # เรียงตามกำหนดส่ง (งานที่ไม่มี due date จะไปอยู่ท้าย)
    tasks = query.order("due_date").execute().data

    # ----- Dashboard (นับเฉพาะงานของเราเอง)
    my_tasks = (
        supabase.table("tasks").select("status, due_date, category")
        .eq("user_id", user_id).execute().data
    )
    stats = {
        "total": len(my_tasks),
        "pending": sum(1 for t in my_tasks if t["status"] == "pending"),
        "in_progress": sum(1 for t in my_tasks if t["status"] == "in_progress"),
        "completed": sum(1 for t in my_tasks if t["status"] == "completed"),
        "overdue": sum(
            1 for t in my_tasks
            if t["due_date"] and t["due_date"] < now and t["status"] != "completed"
        ),
    }

    # รายชื่อหมวดหมู่ทั้งหมดของเรา ไว้ทำ dropdown กรอง
    categories = sorted({t["category"] for t in my_tasks})

    return render(
        request, "index.html",
        tasks=tasks, stats=stats, categories=categories, statuses=STATUSES, now=now,
        user_id=user_id,
        filters={"q": q, "status": status, "category": category, "due": due, "owner": owner},
    )


@app.post("/tasks")
def add_task(
    request: Request,
    title: str = Form(...),
    category: str = Form(""),
    due_date: str = Form(""),
    tags: str = Form(""),
):
    user_id = request.session.get("user_id")
    if not user_id:
        return redirect("/login")

    supabase.table("tasks").insert({
        "user_id": user_id,
        "title": title.strip(),
        "category": category.strip() or "General",
        "due_date": due_date or None,  # ค่าจาก <input type="datetime-local"> เช่น 2026-12-31T17:00
        # "bob, alice" -> ["bob", "alice"]  (ตัดช่องว่าง/ค่าว่างทิ้ง)
        "tags": [t.strip() for t in tags.split(",") if t.strip()],
    }).execute()
    return redirect("/")


@app.post("/tasks/{task_id}/status")
def update_status(request: Request, task_id: int, status: str = Form(...)):
    user_id = request.session.get("user_id")
    if not user_id:
        return redirect("/login")

    if status in STATUSES:
        # .eq("user_id", ...) กันไม่ให้ไปแก้งานของคนอื่น
        supabase.table("tasks").update({"status": status}) \
            .eq("id", task_id).eq("user_id", user_id).execute()
    return redirect(request.headers.get("referer", "/"))


@app.post("/tasks/{task_id}/delete")
def delete_task(request: Request, task_id: int):
    user_id = request.session.get("user_id")
    if not user_id:
        return redirect("/login")

    supabase.table("tasks").delete().eq("id", task_id).eq("user_id", user_id).execute()
    return redirect(request.headers.get("referer", "/"))
