-- รันไฟล์นี้ใน Supabase Dashboard -> SQL Editor -> New query -> Run

create table if not exists users (
  id            bigint generated always as identity primary key,
  username      text unique not null,
  password_hash text not null
);

create table if not exists tasks (
  id         bigint generated always as identity primary key,
  user_id    bigint not null references users (id) on delete cascade,
  title      text not null,
  category   text not null default 'General',
  status     text not null default 'pending'
             check (status in ('pending', 'in_progress', 'completed')),
  due_date   timestamp,                      -- วัน+เวลาครบกำหนด (เวลาไทย)
  tags       text[] not null default '{}',   -- username ที่ถูกแท็ก เช่น {bob,alice}
  created_at timestamptz not null default now()
);

-- เปิด Row Level Security แต่ไม่สร้าง policy
-- = คนที่ถือ anon key (เช่นจากหน้าเว็บ) อ่าน/เขียนตารางตรงๆ ไม่ได้
-- backend ของเราใช้ service_role key ซึ่งข้าม RLS ได้ จึงยังใช้งานได้ปกติ
alter table users enable row level security;
alter table tasks enable row level security;
