-- Creates every table the app needs. Run once on an empty database:
-- Supabase Dashboard -> SQL Editor -> New query -> paste all of this -> Run

create extension if not exists pgcrypto;

-- งวด: one row per lottery draw. The app creates the next draw by itself when the current one closes.
create table if not exists draws (
    id          uuid primary key default gen_random_uuid(),
    draw_date   date not null unique,     -- วันหวยออกของงวดนี้
    created_at  timestamptz not null default now()
);

create table if not exists purchases (
    id          uuid primary key default gen_random_uuid(),
    draw_id     uuid not null references draws (id) on delete cascade,
    batch_id    uuid not null,          -- same for every number expanded from one โต๊ด entry
    buyer_name  text not null check (length(trim(buyer_name)) > 0),
    number      text not null check (number ~ '^[0-9]{2,3}$'),
    amount      integer not null check (amount > 0),
    type        text not null check (type in ('บน', 'ล่าง')),
    pattern     text not null check (pattern in ('ตรง', 'โต๊ด')),
    created_at  timestamptz not null default now(),
    -- โต๊ดซื้อได้เฉพาะ 3 ตัวบน
    constraint tod_only_3_top check (pattern = 'ตรง' or (length(number) = 3 and type = 'บน'))
);

create index if not exists purchases_draw_idx on purchases (draw_id, created_at);
create index if not exists purchases_batch_idx on purchases (batch_id);

-- Thresholds belong to a draw. A new draw starts with a copy of the previous draw's values.
-- "limit" is a reserved word in SQL, so the column is called limit_amount
create table if not exists thresholds (
    id            uuid primary key default gen_random_uuid(),
    draw_id       uuid not null references draws (id) on delete cascade,
    digit_length  integer not null check (digit_length in (2, 3)),
    type          text not null check (type in ('บน', 'ล่าง')),
    pattern       text not null check (pattern in ('ตรง', 'โต๊ด')),
    limit_amount  integer not null check (limit_amount > 0),
    unique (draw_id, digit_length, type, pattern),
    constraint tod_only_3_top check (pattern = 'ตรง' or (digit_length = 3 and type = 'บน'))
);

-- Lock the tables to the public (anon) key. The app uses the service_role key,
-- which bypasses RLS and stays on the server in Streamlit secrets.
alter table draws      enable row level security;
alter table purchases  enable row level security;
alter table thresholds enable row level security;
