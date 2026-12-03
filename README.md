# To-Do List (FastAPI + Supabase)

โปรเจกต์สำหรับ Skill Test ข้อ 3 — To-Do List ที่แยกงานตามผู้ใช้แต่ละคน

## ฟีเจอร์
| โจทย์ | ทำที่ไหน |
|---|---|
| ผู้ใช้แต่ละคนมีงานของตัวเอง | `/register` `/login` + `tasks.user_id` |
| แบ่งหมวดหมู่ | คอลัมน์ `category` |
| เพิ่ม / ลบงาน | `add_task`, `delete_task` |
| ตั้งสถานะ | `update_status` (pending / in_progress / completed) |
| แท็กผู้เกี่ยวข้อง | คอลัมน์ `tags` (text[]) — คนที่ถูกแท็กจะเห็นงานนั้นด้วย |
| ค้นหา / กรอง | query string `?q=&status=&category=&due=&owner=` ใน `index` |
| Dashboard | ตัวเลขสรุปตามสถานะ + งานเลยกำหนด |
| กำหนดเวลา | คอลัมน์ `due_date` (วัน + เวลา) |

## โครงสร้าง
```
todo-app/
├── app.py              # backend ทั้งหมด (FastAPI routes + เรียก Supabase)
├── schema.sql          # สร้างตารางใน Supabase
├── requirements.txt
├── .env.example        # ตัวอย่างค่า config
└── templates/
    ├── base.html       # layout หลัก
    ├── auth.html       # หน้า login / register
    └── index.html      # dashboard + ฟอร์มเพิ่มงาน + ตาราง
```

## Flow การทำงาน
```
Browser --(form POST / GET)--> FastAPI (app.py) --(supabase-py)--> Supabase (Postgres)
   ^                                |
   +------- HTML (Jinja2) ----------+
```
- หน้าเว็บไม่คุยกับ Supabase ตรงๆ ทุกอย่างผ่าน backend
- รู้ว่าใครล็อกอินจาก session cookie (`SessionMiddleware`)

## ตั้งค่า Supabase (ต้องใช้ 2 ค่า: URL + key)
1. สร้างโปรเจกต์ที่ https://supabase.com
2. SQL Editor → วางโค้ดจาก `schema.sql` → Run
3. คัดลอก `Project URL` (ปุ่ม Connect หรือ Project Settings → Data API)
   และ **secret key** `sb_secret_...` (Project Settings → API Keys)
4. ใส่ใน `.env` (ดูตัวอย่างใน `.env.example`)

## รันในเครื่อง
```powershell
cd D:\todo-app
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env     # แล้วแก้ค่าใน .env
uvicorn app:app --reload
```
เปิด http://127.0.0.1:8000 → สมัครสมาชิก → ใช้งาน
(มีหน้า API docs อัตโนมัติที่ http://127.0.0.1:8000/docs ด้วย)

## Deploy (ตัวอย่าง Render.com)
1. push โฟลเดอร์นี้ขึ้น GitHub (`.env` ถูก ignore ไว้แล้ว)
2. Render → New → Web Service → เลือก repo
3. Build command: `pip install -r requirements.txt`
4. Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
5. Environment: ใส่ `SUPABASE_URL`, `SUPABASE_KEY`, `SECRET_KEY`

ข้อมูลอยู่บน Supabase จึงไม่หายตอน server restart

## ไอเดียต่อยอด (ถ้ามีเวลา)
- แก้ไขงาน (edit title / due date)
- ให้คนที่ถูกแท็กเปลี่ยนสถานะได้
- ค้นหาจากแท็กด้วย
- กราฟ dashboard (Chart.js)
- ตรวจว่า username ที่แท็กมีอยู่จริง
- เปลี่ยนไปใช้ Supabase Auth แทนตาราง users ที่ทำเอง
