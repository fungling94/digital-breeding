-- =====================================================================
-- 數位育種資料庫（breeding schema）
-- 設計：對齊 input_template/ 欄位，並參考 BrAPI v2 的資料模型
--   germplasm（種原）→ study（試驗＝一個地點×年份）→ observation_unit（小區）
--   → observation（表型觀測值）；observation_variable（性狀定義）
-- 示範資料：美國玉米 Genomes to Fields (G2F) 公開資料
-- 基因型矩陣不進資料表，存於 Storage bucket「breeding-genotypes」，
-- 資料表 genotype_file 只記錄檔案位置與說明（免費方案資料庫上限 500 MB）。
-- 只新增 breeding schema，不更動 public 或其他既有 schema。
-- =====================================================================

create schema if not exists breeding;
comment on schema breeding is '數位育種原型（對齊 BrAPI v2）。示範資料：美國玉米 G2F 公開資料';

-- ---------- 資料來源 ----------
create table breeding.data_source (
  source_id    text primary key,
  name         text not null,
  url          text,
  license      text,
  description  text,
  retrieved_on date
);
comment on table breeding.data_source is '資料來源（示範資料為美國玉米 G2F 公開資料）';

-- ---------- 種原（BrAPI: germplasm） ----------
create table breeding.germplasm (
  germplasm_id    text primary key,
  germplasm_type  text not null check (germplasm_type in ('inbred', 'hybrid', 'population', 'other')),
  parent1_id      text references breeding.germplasm (germplasm_id),
  parent2_id      text references breeding.germplasm (germplasm_id),
  heterotic_group text,
  pedigree        text,
  crop            text not null default 'Zea mays',
  source_id       text references breeding.data_source (source_id),
  created_at      timestamptz not null default now()
);
create index on breeding.germplasm (parent1_id);
create index on breeding.germplasm (parent2_id);
comment on table breeding.germplasm is '種原：自交系（inbred）與雜交種（hybrid）。雜交種以 parent1（母本自交系）× parent2（測交種）表示';

-- ---------- 地點（BrAPI: location） ----------
create table breeding.location (
  location_id   text primary key,
  location_name text,
  admin_region  text,
  country_code  text default 'USA',
  latitude      double precision,
  longitude     double precision,
  elevation_m   double precision
);

-- ---------- 試驗（BrAPI: study；一個地點 × 一個年份 = 一個環境） ----------
create table breeding.study (
  study_id      text primary key,
  location_id   text references breeding.location (location_id),
  year          integer,
  planting_date date,
  harvest_date  date,
  management    text,
  n_plots       integer,
  source_id     text references breeding.data_source (source_id)
);
create index on breeding.study (location_id);

-- ---------- 性狀定義（BrAPI: observation variable） ----------
create table breeding.observation_variable (
  variable_id   text primary key,
  name          text not null,
  unit          text,
  method        text,
  description   text,
  source_column text
);

-- ---------- 小區（BrAPI: observation unit） ----------
create table breeding.observation_unit (
  observation_unit_db_id bigint generated always as identity primary key,
  plot_id       text not null unique,
  study_id      text not null references breeding.study (study_id),
  germplasm_id  text not null references breeding.germplasm (germplasm_id),
  rep           integer,
  block         integer,
  plot_row      double precision,
  plot_col      double precision,
  plot_area_ha  double precision
);
create index on breeding.observation_unit (study_id);
create index on breeding.observation_unit (germplasm_id);

-- ---------- 表型觀測值（BrAPI: observation；長表） ----------
create table breeding.observation (
  observation_unit_db_id bigint not null references breeding.observation_unit (observation_unit_db_id) on delete cascade,
  variable_id      text not null references breeding.observation_variable (variable_id),
  value            real,
  observation_date date,
  primary key (observation_unit_db_id, variable_id)
);
create index on breeding.observation (variable_id);

-- ---------- 表型體學（高通量表型，例：無人機影像萃取值） ----------
create table breeding.phenomics_observation (
  id                     bigint generated always as identity primary key,
  observation_unit_db_id bigint not null references breeding.observation_unit (observation_unit_db_id) on delete cascade,
  observation_date       date,
  days_after_planting    integer,
  platform               text,
  variable               text not null,
  value                  double precision
);
create index on breeding.phenomics_observation (observation_unit_db_id);

-- ---------- 環境資料 ----------
create table breeding.weather_daily (
  study_id  text not null references breeding.study (study_id) on delete cascade,
  obs_date  date not null,
  tmax_c    real,
  tmin_c    real,
  precip_mm real,
  solar_mj  real,
  rh_pct    real,
  wind_ms   real,
  source    text,
  primary key (study_id, obs_date)
);

create table breeding.soil (
  study_id text primary key references breeding.study (study_id) on delete cascade,
  soil_ph  real,
  om_pct   real,
  p_ppm    real,
  k_ppm    real,
  texture  text
);

create table breeding.env_covariate (
  study_id  text not null references breeding.study (study_id) on delete cascade,
  covariate text not null,
  value     double precision,
  primary key (study_id, covariate)
);
comment on table breeding.env_covariate is '環境共變量（長表）：生育期環境指標 EC_*、土壤 SOIL_*、生長季氣象彙總 WX_*';

-- ---------- 基因型 ----------
create table breeding.marker (
  marker_id  text primary key,
  chrom      integer not null,
  pos        bigint not null,
  ref_genome text,
  marker_set text
);
create index on breeding.marker (chrom, pos);

create table breeding.genotype_file (
  file_id        bigint generated always as identity primary key,
  name           text not null,
  marker_set     text,
  storage_bucket text not null default 'breeding-genotypes',
  storage_path   text not null,
  file_format    text,
  coding         text,
  n_samples      integer,
  n_markers      integer,
  ref_genome     text,
  source_id      text references breeding.data_source (source_id),
  description    text,
  created_at     timestamptz not null default now(),
  unique (storage_bucket, storage_path)
);
comment on table breeding.genotype_file is '基因型矩陣檔案目錄：實際矩陣存於 Supabase Storage，這裡只記錄位置與規格';

-- ---------- 育種目標 ----------
create table breeding.breeding_target (
  target_id  bigint generated always as identity primary key,
  name       text not null,
  spec       jsonb not null,
  created_at timestamptz not null default now()
);

-- ---------- 分析與模型結果 ----------
create table breeding.analysis_run (
  run_id           text primary key,
  analysis_type    text not null check (analysis_type in ('qc', 'blue', 'gwas', 'genomic_prediction', 'gxe', 'ranking')),
  method           text,
  description      text,
  genotype_file_id bigint references breeding.genotype_file (file_id),
  parameters       jsonb,
  summary          jsonb,
  created_at       timestamptz not null default now()
);

create table breeding.model_cv_result (
  id              bigint generated always as identity primary key,
  run_id          text not null references breeding.analysis_run (run_id) on delete cascade,
  variable_id     text references breeding.observation_variable (variable_id),
  scheme          text not null,
  model           text not null,
  r_overall       real,
  r_within_group  real,
  rmse            real,
  r_env_means     real,
  group_definition text
);
comment on table breeding.model_cv_result is '模型交叉驗證準確度（Pearson r）與 RMSE';

create table breeding.germplasm_blue (
  run_id       text not null references breeding.analysis_run (run_id) on delete cascade,
  germplasm_id text not null references breeding.germplasm (germplasm_id),
  variable_id  text not null references breeding.observation_variable (variable_id),
  blue         double precision,
  n_env        integer,
  primary key (run_id, germplasm_id, variable_id)
);
comment on table breeding.germplasm_blue is 'BLUE（最佳線性無偏估計）：校正環境效應後的各種原性狀表現';

create table breeding.study_heritability (
  run_id      text not null references breeding.analysis_run (run_id) on delete cascade,
  study_id    text not null references breeding.study (study_id),
  variable_id text not null references breeding.observation_variable (variable_id),
  h2          real,
  primary key (run_id, study_id, variable_id)
);
comment on table breeding.study_heritability is '各試驗環境的廣義遺傳力（H²）';

create table breeding.gwas_region (
  id                bigint generated always as identity primary key,
  run_id            text not null references breeding.analysis_run (run_id) on delete cascade,
  variable_id       text not null references breeding.observation_variable (variable_id),
  lead_snp          text not null,
  chrom             integer,
  lead_pos          bigint,
  start_pos         bigint,
  end_pos           bigint,
  n_snps            integer,
  p_loco            double precision,
  fdr_q_loco        double precision,
  p_gc              double precision,
  effect            double precision,
  maf               real,
  bonferroni        boolean,
  evidence_level    text,
  r2_approx         real,
  known_gene_nearby text
);
create index on breeding.gwas_region (variable_id, p_loco);

create table breeding.tester_effect (
  run_id             text not null references breeding.analysis_run (run_id) on delete cascade,
  tester_id          text not null references breeding.germplasm (germplasm_id),
  variable_id        text not null references breeding.observation_variable (variable_id),
  effect_vs_baseline real,
  n_hybrids          integer,
  primary key (run_id, tester_id, variable_id)
);

create table breeding.prediction (
  run_id          text not null references breeding.analysis_run (run_id) on delete cascade,
  germplasm_id    text not null references breeding.germplasm (germplasm_id),
  study_id        text not null references breeding.study (study_id),
  variable_id     text not null references breeding.observation_variable (variable_id),
  predicted_value real,
  value_type      text not null default 'deviation_from_env_mean',
  primary key (run_id, germplasm_id, study_id, variable_id)
);
comment on table breeding.prediction is '全面篩選：每個雜交種 × 每個試驗環境的預測值';

create table breeding.ranking_line (
  run_id          text not null references breeding.analysis_run (run_id) on delete cascade,
  germplasm_id    text not null references breeding.germplasm (germplasm_id),
  rank            integer not null,
  yld_g           real,
  moi_g           real,
  dta_g           real,
  ph_g            real,
  yld_reliability real,
  n_hybrids       integer,
  testers         text,
  n_env_total     integer,
  selection_index real,
  flowering_ok    boolean,
  primary key (run_id, germplasm_id)
);
comment on table breeding.ranking_line is '自交系（親本）排名：各性狀育種值與選拔指數';

create table breeding.ranking_hybrid (
  run_id                 text not null references breeding.analysis_run (run_id) on delete cascade,
  germplasm_id           text not null references breeding.germplasm (germplasm_id),
  rank                   integer not null,
  parent1_id             text references breeding.germplasm (germplasm_id),
  tester_id              text references breeding.germplasm (germplasm_id),
  pred_adv_vs_env_mean   real,
  pred_sd_across_envs    real,
  pred_worst_env_adv     real,
  yld_reliability        real,
  dta_pred               real,
  moi_pred               real,
  yld_blue_observed      real,
  n_env_observed         integer,
  stability_rank         real,
  primary key (run_id, germplasm_id)
);
comment on table breeding.ranking_hybrid is '雜交種排名（目標環境平均優勢、跨環境穩定性）';

create table breeding.ranking_combo (
  run_id          text not null references breeding.analysis_run (run_id) on delete cascade,
  parent1_id      text not null references breeding.germplasm (germplasm_id),
  tester_id       text not null references breeding.germplasm (germplasm_id),
  tested_before   boolean,
  yld_pred        real,
  dta_pred        real,
  ph_pred         real,
  moi_pred        real,
  selection_index real,
  flowering_ok    boolean,
  primary key (run_id, parent1_id, tester_id)
);
comment on table breeding.ranking_combo is '自交系 × 測交種所有組合的預測（含從未配過的新組合 tested_before = false）';

-- ---------- 便利檢視表 ----------
create view breeding.v_plot_observations with (security_invoker = true) as
select u.plot_id, u.study_id, s.year, s.location_id, u.germplasm_id, u.rep, u.block,
       max(o.value) filter (where o.variable_id = 'YLD') as yld_mg_ha,
       max(o.value) filter (where o.variable_id = 'DTA') as dta_days,
       max(o.value) filter (where o.variable_id = 'DTS') as dts_days,
       max(o.value) filter (where o.variable_id = 'PH')  as ph_cm,
       max(o.value) filter (where o.variable_id = 'EH')  as eh_cm,
       max(o.value) filter (where o.variable_id = 'MOI') as moi_pct
from breeding.observation_unit u
join breeding.study s using (study_id)
left join breeding.observation o using (observation_unit_db_id)
group by u.observation_unit_db_id, u.plot_id, u.study_id, s.year, s.location_id, u.germplasm_id, u.rep, u.block;
comment on view breeding.v_plot_observations is '小區寬表（與 input_template/plot_observations.csv 對應）';

create view breeding.v_untested_combos with (security_invoker = true) as
select * from breeding.ranking_combo
where tested_before = false and flowering_ok
order by selection_index desc;
comment on view breeding.v_untested_combos is '從未配過、且開花期符合限制的新組合，依選拔指數排序';

-- ---------- 權限與 RLS ----------
-- 原則：所有表開啟 RLS；登入使用者（authenticated）只能讀；寫入只由後端（service_role）進行。
-- 匿名（anon）不給任何權限。
revoke all on schema breeding from public, anon;
grant usage on schema breeding to authenticated, service_role;
grant select on all tables in schema breeding to authenticated;
grant all on all tables in schema breeding to service_role;
grant usage, select on all sequences in schema breeding to service_role;
alter default privileges in schema breeding grant select on tables to authenticated;
alter default privileges in schema breeding grant all on tables to service_role;

do $$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname = 'breeding' loop
    execute format('alter table breeding.%I enable row level security', t);
    execute format('create policy "authenticated read" on breeding.%I for select to authenticated using (true)', t);
  end loop;
end $$;

-- ---------- Storage：基因型矩陣檔案 ----------
insert into storage.buckets (id, name, public, file_size_limit)
values ('breeding-genotypes', 'breeding-genotypes', false, 52428800)
on conflict (id) do nothing;

create policy "breeding genotypes: authenticated read"
  on storage.objects for select to authenticated
  using (bucket_id = 'breeding-genotypes');
