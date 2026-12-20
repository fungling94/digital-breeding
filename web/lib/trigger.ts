import "server-only";
import { db } from "./db";
import { runPipelineJob } from "./gcp";

export type TriggerResult = { ok: true; runId: string; execution: string | null } | { ok: false; error: string };

/**
 * 觸發一次雲端預測流程：
 * 1. 確認沒有正在排隊或執行中的流程（避免重複計費；超過 4 小時未結束的視為逾時）
 * 2. 在 breeding.pipeline_run 新增 status='queued'
 * 3. 呼叫 Cloud Run Admin API 執行 Job，把 RUN_ID 帶進容器；容器啟動後會把狀態改為 running → succeeded / failed
 */
export async function triggerPipeline(): Promise<TriggerResult> {
  const sql = await db();
  const busy = await sql<{ run_id: string }[]>`
    select run_id from breeding.pipeline_run
    where status in ('queued', 'running') and created_at > now() - interval '4 hours' limit 1`;
  if (busy.length) return { ok: false, error: `已有流程在排隊或執行中（${busy[0].run_id}），請等它結束後再執行。` };

  const ts = new Date().toISOString().replace(/[-:T]/g, "").slice(0, 14);
  const runId = `cr${ts}`;
  await sql`insert into breeding.pipeline_run (run_id, status, triggered_by) values (${runId}, 'queued', 'web')`;
  try {
    const execution = await runPipelineJob(runId, "web");
    await sql`update breeding.pipeline_run set execution_name = ${execution} where run_id = ${runId} and execution_name is null`;
    return { ok: true, runId, execution };
  } catch (e) {
    const msg = e instanceof Error ? e.message : String(e);
    await sql`update breeding.pipeline_run set status = 'failed', finished_at = now(), error = ${"無法啟動 Cloud Run Job：" + msg}
              where run_id = ${runId}`;
    return { ok: false, error: `無法啟動雲端運算：${msg}` };
  }
}
