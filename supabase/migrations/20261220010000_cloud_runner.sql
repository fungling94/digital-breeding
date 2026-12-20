-- =====================================================================
-- Google Cloud Run Jobs 執行預測流程所需的資料表、角色與 Storage bucket
-- 只新增 breeding schema 內的物件與一個專用登入角色，不更動其他 schema。
-- =====================================================================

-- ---------- 種原 ↔ 基因型檔案樣本名稱對照 ----------
-- 基因型矩陣檔（Storage）裡的樣本名稱與 germplasm_id 不一定相同（大小寫、別名），
-- 這張表記錄每個自交系對應到哪一個樣本，讓雲端流程能從親本基因型合成雜交種基因型。
create table if not exists breeding.genotype_sample (
  germplasm_id text not null references breeding.germplasm (germplasm_id),
  marker_set   text not null,
  sample_name  text not null,
  primary key (germplasm_id, marker_set)
);
comment on table breeding.genotype_sample is '種原與基因型檔案樣本名稱對照（例：G2F_PHG_437k 的 VCF 樣本名）';

-- ---------- 每次雲端執行的狀態 ----------
create table if not exists breeding.pipeline_run (
  run_id         text primary key,
  status         text not null default 'queued' check (status in ('queued', 'running', 'succeeded', 'failed')),
  triggered_by   text,
  execution_name text,
  image          text,
  started_at     timestamptz,
  finished_at    timestamptz,
  report_path    text,
  figure_paths   jsonb,
  summary        jsonb,
  error          text,
  created_at     timestamptz not null default now()
);
comment on table breeding.pipeline_run is '雲端預測流程（Cloud Run Job）每次執行的狀態與報告位置；報告存於 Storage bucket breeding-reports';

alter table breeding.analysis_run add column if not exists pipeline_run_id text
  references breeding.pipeline_run (run_id) on delete cascade;
create index if not exists analysis_run_pipeline_run_id_idx on breeding.analysis_run (pipeline_run_id);

alter table breeding.genotype_sample enable row level security;
alter table breeding.pipeline_run enable row level security;
create policy "authenticated read" on breeding.genotype_sample for select to authenticated using (true);
create policy "authenticated read" on breeding.pipeline_run for select to authenticated using (true);
grant select on breeding.genotype_sample, breeding.pipeline_run to authenticated;
grant all on breeding.genotype_sample, breeding.pipeline_run to service_role;

-- ---------- 雲端流程專用登入角色 ----------
-- 只能讀 breeding 全部資料、寫入分析結果表；碰不到 public 等其他 schema。
-- 密碼不寫在這裡：由使用者在 Google Cloud Shell 產生、存進 Secret Manager，
-- 再以 SCRAM 雜湊值（不是密碼本身）設定：alter role breeding_runner password 'SCRAM-SHA-256$...';
do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'breeding_runner') then
    create role breeding_runner login noinherit;
  end if;
end $$;
grant usage on schema breeding to breeding_runner;
grant select on all tables in schema breeding to breeding_runner;
grant insert, update, delete on
  breeding.pipeline_run, breeding.analysis_run, breeding.model_cv_result, breeding.germplasm_blue,
  breeding.study_heritability, breeding.gwas_region, breeding.tester_effect, breeding.prediction,
  breeding.ranking_line, breeding.ranking_hybrid, breeding.ranking_combo
  to breeding_runner;
grant usage, select on all sequences in schema breeding to breeding_runner;

do $$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname = 'breeding' loop
    execute format('create policy "runner read" on breeding.%I for select to breeding_runner using (true)', t);
  end loop;
  foreach t in array array['pipeline_run', 'analysis_run', 'model_cv_result', 'germplasm_blue', 'study_heritability',
                           'gwas_region', 'tester_effect', 'prediction', 'ranking_line', 'ranking_hybrid', 'ranking_combo'] loop
    execute format('create policy "runner write" on breeding.%I for all to breeding_runner using (true) with check (true)', t);
  end loop;
end $$;

-- ---------- Storage：分析報告（PDF 與圖） ----------
insert into storage.buckets (id, name, public, file_size_limit)
values ('breeding-reports', 'breeding-reports', false, 52428800)
on conflict (id) do nothing;

create policy "breeding reports: authenticated read"
  on storage.objects for select to authenticated
  using (bucket_id = 'breeding-reports');
