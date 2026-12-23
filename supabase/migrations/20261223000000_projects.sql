-- =====================================================================
-- 多專案：每個育種專案（例：番茄）各自上傳資料、各自分析，互不干擾。專案數量不設上限。
-- 只新增 breeding schema 內的物件；既有 G2F 示範資料與結果完全不動。
--
-- 隔離方式
--   原始檔   Storage bucket「breeding-projects」，每個專案一個資料夾 <project_id>/，不寫進 G2F 用的共用資料表，
--            所以兩個專案就算用了相同的品系代號或小區代號也不會混在一起
--   檔案目錄 project_dataset（主鍵含 project_id）
--   執行紀錄 pipeline_run.project_id（null＝G2F 示範資料）
--   分析結果 project_result，以複合外鍵保證結果與執行紀錄屬於同一專案
-- =====================================================================

create table if not exists breeding.project (
  project_id  text primary key check (project_id ~ '^p[0-9a-z]{8,40}$'),
  name        text not null check (length(btrim(name)) between 1 and 80),
  crop        text not null check (length(btrim(crop)) between 1 and 60),
  description text,
  target      jsonb not null default '{}'::jsonb,
  created_at  timestamptz not null default now()
);
create unique index if not exists project_name_key on breeding.project (lower(btrim(name)));
comment on table breeding.project is '育種專案：各自上傳資料、獨立分析。target.weights＝各性狀的選拔權重';

create table if not exists breeding.project_dataset (
  project_id    text not null references breeding.project (project_id) on delete cascade,
  dataset       text not null check (dataset in ('germplasm', 'genotype', 'marker_map', 'trials', 'plots', 'traits',
                                                 'phenomics', 'weather', 'soil', 'targets')),
  file_name     text not null,
  file_format   text not null check (file_format in ('csv', 'vcf')),
  storage_path  text not null unique,
  size_bytes    bigint,
  n_rows        integer,
  column_map    jsonb not null default '{}'::jsonb,
  trait_columns jsonb not null default '[]'::jsonb,
  uploaded_at   timestamptz not null default now(),
  primary key (project_id, dataset),
  check (storage_path like project_id || '/%')
);
comment on table breeding.project_dataset is '各專案已上傳的資料檔（實體檔在 Storage bucket breeding-projects/<project_id>/）；每種資料集保留最新一份';

alter table breeding.pipeline_run add column if not exists project_id text
  references breeding.project (project_id) on delete cascade;
comment on column breeding.pipeline_run.project_id is '所屬專案；null＝G2F 示範資料';
create unique index if not exists pipeline_run_run_project_key on breeding.pipeline_run (run_id, project_id);
create index if not exists pipeline_run_project_idx on breeding.pipeline_run (project_id, created_at desc);
-- 同一專案同時只能有一個流程在排隊或執行；不同專案可以同時跑
create unique index if not exists pipeline_run_one_active_per_project on breeding.pipeline_run (project_id)
  where project_id is not null and status in ('queued', 'running');

create table if not exists breeding.project_result (
  run_id     text primary key,
  project_id text not null,
  result     jsonb not null,
  created_at timestamptz not null default now(),
  foreign key (run_id, project_id) references breeding.pipeline_run (run_id, project_id) on delete cascade
);
create index if not exists project_result_project_idx on breeding.project_result (project_id);
comment on table breeding.project_result is '專案分析結果（JSON）；完整 CSV 與圖在 bucket breeding-projects/<project_id>/results/<run_id>/';

-- 權限：只有網頁與雲端流程用的 breeding_runner（以及 service_role）能存取；同一 Supabase 專案的其他應用使用者讀不到
do $$
declare t text;
begin
  foreach t in array array['project', 'project_dataset', 'project_result'] loop
    execute format('alter table breeding.%I enable row level security', t);
    execute format('revoke all on breeding.%I from public, anon, authenticated', t);
    execute format('grant all on breeding.%I to service_role', t);
    execute format('grant select, insert, update on breeding.%I to breeding_runner', t);
    execute format('drop policy if exists "runner all" on breeding.%I', t);
    execute format('create policy "runner all" on breeding.%I for all to breeding_runner using (true) with check (true)', t);
  end loop;
end $$;
grant delete on breeding.project_dataset to breeding_runner;  -- 移除上傳錯的檔案；專案本身不開放由網頁刪除

-- 既有的「authenticated read」會讓其他應用的登入者看到所有執行紀錄；限縮為只看得到示範資料的執行
drop policy if exists "authenticated read" on breeding.pipeline_run;
create policy "authenticated read" on breeding.pipeline_run for select to authenticated using (project_id is null);

insert into storage.buckets (id, name, public, file_size_limit)
values ('breeding-projects', 'breeding-projects', false, 52428800)
on conflict (id) do nothing;
