import "server-only";
import { db } from "./db";

export type RunSet = {
  id: string; // "g2f" 或 pipeline_run.run_id
  label: string;
  kind: "demo" | "cloud";
  createdAt?: string;
  reportPath?: string | null;
  ids: { blue: string; gwas: string; gp: string; gxe: string; rank: string };
};

const DEMO: RunSet = {
  id: "g2f",
  label: "G2F 示範結果（原型分析匯入）",
  kind: "demo",
  ids: { blue: "g2f_qc_blue", gwas: "g2f_gwas_hd", gp: "g2f_gp_cv", gxe: "g2f_gxe_cv", rank: "g2f_rank_2021" },
};

const TPE = (d: Date) => new Date(d.getTime() + 8 * 3600e3).toISOString(); // 台北時間（UTC+8）
const dayLabel = (d: Date) => TPE(d).slice(0, 10).replaceAll("-", "/");

const cloudSet = (r: { run_id: string; created_at: Date; report_path: string | null }, sameDay: boolean): RunSet => ({
  id: r.run_id,
  // 顯示「日期＋分析」；同一天有多次時加上時間（台北時間）區分
  label: `${dayLabel(r.created_at)}${sameDay ? ` ${TPE(r.created_at).slice(11, 16)}` : ""} 分析`,
  kind: "cloud",
  createdAt: r.created_at.toISOString(),
  reportPath: r.report_path,
  ids: {
    blue: `${r.run_id}_blue`, gwas: `${r.run_id}_gwas`, gp: `${r.run_id}_gp`, gxe: `${r.run_id}_gxe`, rank: `${r.run_id}_rank`,
  },
});

/** 可選的結果版本：成功的雲端執行（新到舊）。原型匯入的示範結果不列在選單（資料仍保留，?run=g2f 仍可開啟）；
 *  只有在還沒有任何雲端執行時才以它作為預設。 */
export async function listRunSets(): Promise<RunSet[]> {
  const sql = await db();
  const rows = await sql<{ run_id: string; created_at: Date; report_path: string | null }[]>`
    select p.run_id, p.created_at, p.report_path from breeding.pipeline_run p
    where p.status = 'succeeded' and p.project_id is null
      and exists (select 1 from breeding.analysis_run a where a.pipeline_run_id = p.run_id)
    order by p.created_at desc limit 10`;
  const perDay = new Map<string, number>();
  for (const r of rows) perDay.set(dayLabel(r.created_at), (perDay.get(dayLabel(r.created_at)) || 0) + 1);
  const sets = rows.map((r) => cloudSet(r, (perDay.get(dayLabel(r.created_at)) || 0) > 1));
  return sets.length ? sets : [DEMO];
}

export async function resolveRunSet(param?: string | string[]): Promise<{ sets: RunSet[]; cur: RunSet }> {
  const sets = await listRunSets();
  const want = Array.isArray(param) ? param[0] : param;
  // 舊網址或書籤（例如 ?run=g2f）指到已隱藏的版本時，一律改顯示最新一次分析
  return { sets, cur: sets.find((s) => s.id === want) || sets[0] };
}

export type PipelineRun = {
  run_id: string; status: "queued" | "running" | "succeeded" | "failed"; triggered_by: string | null;
  execution_name: string | null; started_at: Date | null; finished_at: Date | null; created_at: Date;
  report_path: string | null; figure_paths: string[] | null; summary: Record<string, unknown> | null; error: string | null;
};

export async function listPipelineRuns(limit = 20): Promise<PipelineRun[]> {
  const sql = await db();
  return sql<PipelineRun[]>`
    select run_id, status, triggered_by, execution_name, started_at, finished_at, created_at,
           report_path, figure_paths, summary, left(error, 4000) as error
    from breeding.pipeline_run where project_id is null order by created_at desc limit ${limit}`;
}

export async function overviewCounts() {
  const sql = await db();
  const [r] = await sql`
    select
      (select count(*) from breeding.germplasm where germplasm_type = 'inbred')::int as inbred,
      (select count(*) from breeding.germplasm where germplasm_type = 'hybrid')::int as hybrid,
      (select count(*) from breeding.study)::int as study,
      (select min(year) from breeding.study)::int as y0,
      (select max(year) from breeding.study)::int as y1,
      (select count(*) from breeding.observation_unit)::int as plots,
      (select count(*) from breeding.observation)::int as obs,
      (select count(*) from breeding.env_covariate)::int as ec,
      (select count(distinct covariate) from breeding.env_covariate)::int as n_cov,
      (select max(n_markers) from breeding.genotype_file)::int as markers_full,
      (select min(n_markers) from breeding.genotype_file)::int as markers_pruned`;
  return r as Record<string, number>;
}

export async function dataSource() {
  const sql = await db();
  const [r] = await sql`select name, url, license, description, retrieved_on from breeding.data_source where source_id = 'G2F'`;
  return r as { name: string; url: string; license: string; description: string; retrieved_on: Date } | undefined;
}

export async function genotypeFiles() {
  const sql = await db();
  return sql`select name, marker_set, n_samples, n_markers, file_format, ref_genome from breeding.genotype_file order by file_id`;
}

export async function latestTarget() {
  const sql = await db();
  const [r] = await sql`select name, spec, created_at from breeding.breeding_target order by created_at desc limit 1`;
  return r as { name: string; spec: Record<string, unknown>; created_at: Date } | undefined;
}

export const ENV_COLS = [
  { k: "WX_T2M", label: "平均氣溫", unit: "°C" },
  { k: "WX_T2M_MAX", label: "平均最高溫", unit: "°C" },
  { k: "WX_PRECTOTCORR_season_total", label: "生長季降雨", unit: "mm" },
  { k: "WX_ALLSKY_SFC_SW_DWN", label: "日射量", unit: "MJ/m²/d" },
  { k: "WX_RH2M", label: "相對濕度", unit: "%" },
  { k: "SOIL_P_ppm", label: "土壤 P", unit: "ppm" },
  { k: "SOIL_K_ppm", label: "土壤 K", unit: "ppm" },
] as const;

export async function studiesWithEnv(year: number, blueRun: string) {
  const sql = await db();
  const keys = ENV_COLS.map((c) => c.k);
  return sql`
    select s.study_id, s.year, s.location_id, l.admin_region, s.planting_date, s.harvest_date, s.n_plots,
           (select h2 from breeding.study_heritability h
             where h.run_id = ${blueRun} and h.study_id = s.study_id and h.variable_id = 'YLD') as h2_yld,
           (select count(*) from breeding.env_covariate e where e.study_id = s.study_id and e.covariate like 'EC\\_%')::int as n_ec,
           (select jsonb_object_agg(covariate, value) from breeding.env_covariate e
             where e.study_id = s.study_id and e.covariate = any(${sql.array(keys, 25)})) as cov
    from breeding.study s left join breeding.location l using (location_id)
    where s.year = ${year}
    order by s.study_id`;
}

export async function studyYears(): Promise<number[]> {
  const sql = await db();
  const r = await sql<{ year: number }[]>`select distinct year from breeding.study where year is not null order by year desc`;
  return r.map((x) => x.year);
}

export async function cvResults(runId: string) {
  const sql = await db();
  return sql`
    select variable_id, replace(scheme, '向前預測', '預測') as scheme, model, r_overall, r_within_group, rmse, r_env_means, group_definition
    from breeding.model_cv_result where run_id = ${runId} order by variable_id, scheme, model`;
}

export async function gwasRegions(runId: string, trait: string, limit = 30) {
  const sql = await db();
  return sql`
    select variable_id, lead_snp, chrom, lead_pos, start_pos, end_pos, n_snps, p_loco, fdr_q_loco, effect, maf,
           evidence_level, known_gene_nearby
    from breeding.gwas_region where run_id = ${runId} and variable_id = ${trait}
    order by p_loco limit ${limit}`;
}

export async function gwasCounts(runId: string) {
  const sql = await db();
  return sql<{ variable_id: string; n: number; n_known: number }[]>`
    select variable_id, count(*)::int as n, count(known_gene_nearby)::int as n_known
    from breeding.gwas_region where run_id = ${runId} group by 1 order by 1`;
}

export async function analysisSummary(runId: string) {
  const sql = await db();
  const [r] = await sql`select method, description, parameters, summary, created_at from breeding.analysis_run where run_id = ${runId}`;
  return r as { method: string; description: string; parameters: unknown; summary: Record<string, unknown>; created_at: Date } | undefined;
}

export async function testerList(rankRun: string): Promise<string[]> {
  const sql = await db();
  const r = await sql<{ tester_id: string }[]>`
    select distinct tester_id from breeding.ranking_hybrid where run_id = ${rankRun} and tester_id is not null order by 1`;
  return r.map((x) => x.tester_id);
}

export async function testerEffects(rankRun: string) {
  const sql = await db();
  return sql`select tester_id, effect_vs_baseline, n_hybrids from breeding.tester_effect
             where run_id = ${rankRun} and variable_id = 'YLD' order by effect_vs_baseline desc`;
}

export type RankKind = "hybrid" | "line" | "combo";

/** 選拔指數權重：與雲端流程 src/s6_rank.py 相同算法——各性狀先標準化（z 分數）再加權相加；
 *  開花期限制＝散粉期不晚於族群中位數 + dtaMax 天。預設值即雲端流程（與 PDF 報告）使用的設定。 */
export type Weights = { yld: number; moi: number; dta: number; ph: number; dtaMax: number };
export const DEFAULT_WEIGHTS: Weights = { yld: 1, moi: -0.5, dta: 0, ph: 0, dtaMax: 2 };
export const WEIGHT_KEYS = { yld: "wy", moi: "wm", dta: "wd", ph: "wp", dtaMax: "dmax" } as const;

export function parseWeights(get: (k: string) => string | null | undefined): Weights {
  const w = { ...DEFAULT_WEIGHTS };
  for (const [k, q] of Object.entries(WEIGHT_KEYS) as [keyof Weights, string][]) {
    const raw = get(q);
    if (raw === null || raw === undefined || raw === "") continue;
    const v = Number(raw);
    if (Number.isFinite(v)) w[k] = Math.max(-30, Math.min(30, v));
  }
  return w;
}

const W_LABEL: [keyof Weights, string][] = [["yld", "籽粒產量"], ["moi", "收穫含水量"], ["dta", "散粉期"], ["ph", "株高"]];
/** 例：「籽粒產量 1、收穫含水量 -0.5；散粉期不比全體中位數晚超過 2 天」 */
export const selectionText = (w: Weights) =>
  `${W_LABEL.filter(([k]) => w[k] !== 0).map(([k, l]) => `${l} ${w[k]}`).join("、") || "全部為 0"}；散粉期不比全體中位數晚超過 ${w.dtaMax} 天`;
/** 網址參數（只放與預設不同時才需要） */
export const weightQuery = (w: Weights): Record<string, string> =>
  Object.fromEntries((Object.entries(WEIGHT_KEYS) as [keyof Weights, string][]).map(([k, q]) => [q, String(w[k])]));

export const isDefaultWeights = (w: Weights) =>
  (Object.keys(DEFAULT_WEIGHTS) as (keyof Weights)[]).every((k) => w[k] === DEFAULT_WEIGHTS[k]);

export async function rankingRows(kind: RankKind, rankRun: string,
  opts: { tester?: string; untestedOnly?: boolean; floweringOk?: boolean; limit?: number; weights?: Weights }) {
  const sql = await db();
  const lim = opts.limit ?? 50;
  const tester = opts.tester || null;
  const w = opts.weights ?? DEFAULT_WEIGHTS;
  if (kind === "hybrid") {
    return sql`
      select rank, germplasm_id, parent1_id, tester_id, pred_adv_vs_env_mean, pred_sd_across_envs, pred_worst_env_adv,
             yld_reliability, dta_pred, moi_pred, yld_blue_observed, n_env_observed, stability_rank
      from breeding.ranking_hybrid where run_id = ${rankRun}
        and (${tester}::text is null or tester_id = ${tester})
      order by rank limit ${lim}`;
  }
  if (kind === "line") {
    // 名次以全部自交系計算（與雲端流程相同），再依篩選條件顯示
    return sql`
      with b as (select * from breeding.ranking_line where run_id = ${rankRun}),
      s as (select avg(yld_g) my, stddev_samp(yld_g) sy, avg(moi_g) mm, stddev_samp(moi_g) sm,
                   avg(dta_g) md, stddev_samp(dta_g) sd, avg(ph_g) mp, stddev_samp(ph_g) sp,
                   percentile_cont(0.5) within group (order by dta_g) dmed from b),
      x as (
        select b.*, (${w.yld}::float8 * (yld_g - my) / nullif(sy, 0) + ${w.moi}::float8 * (moi_g - mm) / nullif(sm, 0)
                   + ${w.dta}::float8 * (dta_g - md) / nullif(sd, 0) + ${w.ph}::float8 * (ph_g - mp) / nullif(sp, 0)) as idx,
               dta_g <= dmed + ${w.dtaMax}::float8 as fok
        from b, s),
      r as (select x.*, row_number() over (order by idx desc nulls last, germplasm_id)::int as rk from x)
      select rk as rank, germplasm_id, idx as selection_index, yld_g, moi_g, dta_g, ph_g, yld_reliability, n_hybrids, testers,
             n_env_total, fok as flowering_ok
      from r where (${!opts.floweringOk} or fok)
      order by rk limit ${lim}`;
  }
  return sql`
    with b as (select * from breeding.ranking_combo where run_id = ${rankRun}),
    s as (select avg(yld_pred) my, stddev_samp(yld_pred) sy, avg(moi_pred) mm, stddev_samp(moi_pred) sm,
                 avg(dta_pred) md, stddev_samp(dta_pred) sd, avg(ph_pred) mp, stddev_samp(ph_pred) sp,
                 percentile_cont(0.5) within group (order by dta_pred) dmed from b),
    x as (
      select b.*, (${w.yld}::float8 * (yld_pred - my) / nullif(sy, 0) + ${w.moi}::float8 * (moi_pred - mm) / nullif(sm, 0)
                 + ${w.dta}::float8 * (dta_pred - md) / nullif(sd, 0) + ${w.ph}::float8 * (ph_pred - mp) / nullif(sp, 0)) as idx,
             dta_pred <= dmed + ${w.dtaMax}::float8 as fok
      from b, s)
    select row_number() over (order by idx desc nulls last, parent1_id, tester_id)::int as rank, parent1_id, tester_id, tested_before,
           idx as selection_index, yld_pred, dta_pred, ph_pred, moi_pred, fok as flowering_ok
    from x
    where (${tester}::text is null or tester_id = ${tester})
      and (${!opts.untestedOnly} or tested_before = false)
      and (${!opts.floweringOk} or fok)
    order by idx desc nulls last, parent1_id, tester_id limit ${lim}`;
}

/** 前 N 名雜交種 × 各目標環境的預測值（G×E 熱圖用） */
export async function gxeMatrix(rankRun: string, topN = 20) {
  const sql = await db();
  const top = await sql<{ germplasm_id: string }[]>`
    select germplasm_id from breeding.ranking_hybrid where run_id = ${rankRun} order by rank limit ${topN}`;
  const ids = top.map((t) => t.germplasm_id);
  if (!ids.length) return { hybrids: [], studies: [], cells: [] as { g: string; s: string; v: number }[] };
  const cells = await sql<{ g: string; s: string; v: number }[]>`
    select germplasm_id as g, study_id as s, predicted_value as v from breeding.prediction
    where run_id = ${rankRun} and variable_id = 'YLD' and germplasm_id = any(${sql.array(ids, 25)})`;
  const studies = [...new Set(cells.map((c) => c.s))].sort();
  return { hybrids: ids, studies, cells };
}
