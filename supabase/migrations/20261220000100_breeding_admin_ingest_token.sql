-- 匯入用一次性權杖（不對 API 開放，只有後端資料庫連線讀得到）
-- 用法：匯入前 insert 一筆權杖（設定到期時間），匯入完畢後刪除。
create schema if not exists breeding_admin;
revoke all on schema breeding_admin from public, anon, authenticated;
create table breeding_admin.ingest_token (
  token text primary key,
  expires_at timestamptz not null
);
alter table breeding_admin.ingest_token enable row level security;
revoke all on breeding_admin.ingest_token from public, anon, authenticated;
