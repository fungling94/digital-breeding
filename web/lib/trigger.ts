import "server-only";
import { randomBytes } from "node:crypto";
import { db } from "./db";
import { runPipelineJob } from "./gcp";
import type { Weights } from "./data";

export type TriggerResult = { ok: true; runId: string; execution: string | null } | { ok: false; error: string };

/**
 * 觸發一次雲端預測流程：
 * 1. 確認「同一個專案」沒有正在排隊或執行中的流程（避免重複計費；超過 4 小時未結束的視為逾時）。不同專案可以同時執行
 * 2. 在 breeding.pipeline_run 新增 status='queued'，並記下所屬專案（null＝G2F 示範資料）
 * 3. 呼叫 Cloud Run Admin API 執行 Job，把 RUN_ID 帶進容器；容器依 RUN_ID 查出專案，只讀該專案的資料
 */
/** selection：玉米示範的選拔權重與散粉期上限（第 4 頁設定），以環境變數 SELECTION 傳給 s6_rank.py */
export async function triggerPipeline(projectId: string | null = null, selection?: Weights): Promise<TriggerResult> {
  const sql = await db();
  if (projectId) {
    await sql`update breeding.pipeline_run set status = 'failed', finished_at = now(), error = '超過 4 小時沒有完成，視為逾時'
              where project_id = ${projectId} and status in ('queued', 'running') and created_at <= now() - interval '4 hours'`;
  }
  const busy = await sql<{ run_id: string }[]>`
    select run_id from breeding.pipeline_run
    where project_id is not distinct from ${projectId}::text
      and status in ('queued', 'running') and created_at > now() - interval '4 hours' limit 1`;
  if (busy.length) return { ok: false, error: `已有流程在排隊或執行中（${busy[0].run_id}），請等它結束後再執行。` };

  const ts = new Date().toISOString().replace(/[-:T]/g, "").slice(0, 14);
  const runId = projectId ? `cr${ts}${randomBytes(3).toString("hex")}` : `cr${ts}`; // 兩個專案同一秒觸發也不會撞號
  try {
    await sql`insert into breeding.pipeline_run (run_id, status, triggered_by, project_id) values (${runId}, 'queued', 'web', ${projectId})`;
  } catch (e) {
    if ((e as { code?: string }).code === "23505") return { ok: false, error: "已有流程在排隊或執行中，請等它結束後再執行。" };
    throw e;
  }
  try {
    const execution = await runPipelineJob(runId, "web", selection ? { SELECTION: JSON.stringify(selection) } : {});
    await sql`update breeding.pipeline_run set execution_name = ${execution} where run_id = ${runId} and execution_name is null`;
    return { ok: true, runId, execution };
  } catch (e) {
    const msg = e instanceof Error ? e.message : String(e);
    await sql`update breeding.pipeline_run set status = 'failed', finished_at = now(), error = ${"無法啟動 Cloud Run Job：" + msg}
              where run_id = ${runId}`;
    return { ok: false, error: `無法啟動雲端運算：${msg}` };
  }
}
