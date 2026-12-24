import "server-only";
import { randomBytes } from "node:crypto";
import { db } from "./db";
import type { PipelineRun } from "./data";

// 使用者自建專案。每個查詢都帶 project_id，只會讀寫該專案的資料。
export type Project = {
  project_id: string; name: string; crop: string; description: string | null;
  target: { weights?: Record<string, number> }; created_at: Date;
};
export type ProjectDataset = {
  dataset: string; file_name: string; file_format: "csv" | "vcf"; storage_path: string; size_bytes: string | null;
  n_rows: number | null; column_map: Record<string, string>; trait_columns: string[]; uploaded_at: Date;
};
export type Region = {
  marker: string; chrom: string; pos: number; start: number; end: number; n_snps: number; p: number; q: number;
  effect: number; maf: number; level: string;
};
export type ProjectResult = {
  weights: Record<string, number>;
  data: Record<"germplasm" | "genotyped" | "hybrids_inferred" | "markers_in" | "markers_used" | "chromosomes" | "studies" | "plots"
    | "tested_and_genotyped" | "untested_genotyped", number> & { markers_bayes?: number };
  input_files: Record<string, string>;
  traits: {
    id: string; name: string; unit: string; weight: number; n: number; n_env: number; h2: number | null; cv_r: number | null;
    cv_sd: number | null; lambda: number | null; n_sig: number | null; regions: Region[]; skipped?: string;
    /** 以下各項在加入貝氏模型之前的舊結果沒有 */
    model?: string; models?: { model: string; r: number; sd: number | null }[]; cv_reps?: number; cv_testers?: number;
  }[];
  environments: { study_id: string; trait: string; n_plots: number; n_entries: number; mean: number; h2: number | null }[];
  ranking: Record<string, string | number | boolean | null>[];
  n_ranked: number;
  crosses: { parent1: string; parent2: string; mid_parent_index: number; genetic_distance: number; made_before: boolean }[];
  warnings: string[];
  files: string[];
};

export const PROJECT_ID = /^p[0-9a-z]{8,40}$/;
export const RESULT_FILES = ["ranking.csv", "crosses.csv", "gwas_regions.csv", "blue.csv", "manhattan.png"];
/** 專案分析目前不會用到、只存檔的資料集 */
export const STORED_ONLY = ["phenomics", "weather", "soil", "targets"];

export async function listProjects() {
  const sql = await db();
  return sql<(Project & { n_datasets: number; last_status: PipelineRun["status"] | null; last_run_at: Date | null })[]>`
    select p.*, (select count(*) from breeding.project_dataset d where d.project_id = p.project_id)::int as n_datasets,
           r.status as last_status, r.created_at as last_run_at
    from breeding.project p
    left join lateral (select status, created_at from breeding.pipeline_run r where r.project_id = p.project_id
                       order by created_at desc limit 1) r on true
    order by p.created_at desc`;
}

export async function createProject(name: string, crop: string, description: string): Promise<{ id?: string; error?: "name" | "dup" }> {
  name = name.trim(); crop = crop.trim();
  if (!name || name.length > 80 || !crop || crop.length > 60) return { error: "name" };
  const sql = await db();
  const id = `p${randomBytes(6).toString("hex")}`;
  try {
    await sql`insert into breeding.project (project_id, name, crop, description)
              values (${id}, ${name}, ${crop}, ${description.trim().slice(0, 500) || null})`;
  } catch (e) {
    if ((e as { code?: string }).code === "23505") return { error: "dup" };
    throw e;
  }
  return { id };
}

export async function getProject(id: string): Promise<Project | null> {
  if (!PROJECT_ID.test(id)) return null;
  const sql = await db();
  const [r] = await sql<Project[]>`select * from breeding.project where project_id = ${id}`;
  return r ?? null;
}

export async function projectDatasets(id: string) {
  const sql = await db();
  return sql<ProjectDataset[]>`select * from breeding.project_dataset where project_id = ${id} order by uploaded_at`;
}

export async function saveDataset(id: string, d: Omit<ProjectDataset, "uploaded_at" | "size_bytes"> & { size_bytes: number }): Promise<string | null> {
  const sql = await db();
  const [old] = await sql<{ storage_path: string }[]>`
    select storage_path from breeding.project_dataset where project_id = ${id} and dataset = ${d.dataset}`;
  await sql`
    insert into breeding.project_dataset (project_id, dataset, file_name, file_format, storage_path, size_bytes, n_rows, column_map, trait_columns)
    values (${id}, ${d.dataset}, ${d.file_name}, ${d.file_format}, ${d.storage_path}, ${d.size_bytes}, ${d.n_rows},
            ${sql.json(d.column_map)}, ${sql.json(d.trait_columns)})
    on conflict (project_id, dataset) do update set file_name = excluded.file_name, file_format = excluded.file_format,
      storage_path = excluded.storage_path, size_bytes = excluded.size_bytes, n_rows = excluded.n_rows,
      column_map = excluded.column_map, trait_columns = excluded.trait_columns, uploaded_at = now()`;
  return old && old.storage_path !== d.storage_path ? old.storage_path : null;
}

export async function deleteDataset(id: string, dataset: string): Promise<string | null> {
  const sql = await db();
  const [r] = await sql<{ storage_path: string }[]>`
    delete from breeding.project_dataset where project_id = ${id} and dataset = ${dataset} returning storage_path`;
  return r?.storage_path ?? null;
}

export async function saveWeights(id: string, weights: Record<string, number>) {
  const sql = await db();
  await sql`update breeding.project set target = ${sql.json({ weights })} where project_id = ${id}`;
}

export async function projectRuns(id: string) {
  const sql = await db();
  return sql<PipelineRun[]>`
    select run_id, status, triggered_by, execution_name, started_at, finished_at, created_at, report_path, figure_paths, summary,
           left(error, 4000) as error
    from breeding.pipeline_run where project_id = ${id} order by created_at desc limit 20`;
}

export const isBusy = (runs: PipelineRun[]) =>
  runs.some((r) => (r.status === "queued" || r.status === "running") && Date.now() - new Date(r.created_at).getTime() < 4 * 3600e3);

export async function projectResults(id: string) {
  const sql = await db();
  return sql<{ run_id: string; created_at: Date }[]>`
    select s.run_id, r.created_at from breeding.project_result s join breeding.pipeline_run r using (run_id, project_id)
    where s.project_id = ${id} and r.status = 'succeeded' order by r.created_at desc`;
}

export async function projectResult(id: string, runId: string): Promise<ProjectResult | null> {
  const sql = await db();
  const [r] = await sql<{ result: ProjectResult }[]>`
    select result from breeding.project_result where project_id = ${id} and run_id = ${runId}`;
  return r?.result ?? null;
}

/** 還缺哪些必要資料集；VCF 已含標記位置，不需標記物理圖譜 */
export function missingDatasets(ds: ProjectDataset[]): string[] {
  const have = new Set(ds.map((d) => d.dataset));
  const vcf = ds.some((d) => d.dataset === "genotype" && d.file_format === "vcf");
  return ["germplasm", "genotype", ...(vcf ? [] : ["marker_map"]), "trials", "plots", "traits"].filter((x) => !have.has(x));
}
