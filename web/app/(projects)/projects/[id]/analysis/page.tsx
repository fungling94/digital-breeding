import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { Explain } from "@/components/Explain";
import { dt } from "@/components/fmt";
import { RunTrigger } from "@/components/RunTrigger";
import { getProject, isBusy, missingDatasets, projectDatasets, projectRuns, saveWeights } from "@/lib/projects";
import { requireSignIn } from "@/lib/session";
import { STATUS } from "@/lib/status";
import { DATASETS } from "@/lib/templates";

const traitsOf = async (id: string) => (await projectDatasets(id)).find((d) => d.dataset === "plots")?.trait_columns ?? [];

async function save(id: string, form: FormData) {
  "use server";
  await requireSignIn();
  const p = await getProject(id);
  if (!p) notFound();
  const w: Record<string, number> = {};
  (await traitsOf(id)).forEach((t, i) => {
    const v = Number(form.get(`w${i}`));
    if (Number.isFinite(v) && v !== 0) w[t] = Math.max(-10, Math.min(10, v));
  });
  await saveWeights(id, w);
  redirect(`/projects/${id}/analysis?saved=1`);
}

export default async function AnalysisPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ saved?: string }> }) {
  await requireSignIn();
  const p = await getProject((await params).id);
  if (!p) notFound();
  const [ds, runs, { saved }] = await Promise.all([projectDatasets(p.project_id), projectRuns(p.project_id), searchParams]);
  const traits = ds.find((d) => d.dataset === "plots")?.trait_columns ?? [];
  const w = p.target.weights ?? {};
  const miss = missingDatasets(ds), hasW = traits.some((t) => w[t]);
  const blocker = miss.length ? `還缺少：${miss.map((m) => DATASETS.find((d) => d.id === m)!.name).join("、")}。`
    : !hasW ? "請先在上方設定並儲存選拔目標。" : "";
  return (
    <>
      <section>
        <h2>選拔目標</h2>
        <Explain>
          告訴系統您重視哪些性狀。越高越好填正數，越低越好填負數，不列入選拔填 0；數字越大代表越重要。例如產量 1、糖度 0.5，代表產量的重要性是糖度的兩倍。
        </Explain>
        {traits.length === 0 ? (
          <p className="mut">上傳「小區觀測」後，這裡會列出您的性狀。<Link href={`/projects/${p.project_id}`}>前往上傳</Link></p>
        ) : (
          <form action={save.bind(null, p.project_id)} className="card form">
            <div className="weights">
              {traits.map((t, i) => (
                <label key={t}>{t}<input name={`w${i}`} type="number" step="0.1" min={-10} max={10} defaultValue={w[t] ?? 0} /></label>
              ))}
            </div>
            <button className="btn g" type="submit">儲存選拔目標</button>
            {saved && hasW && <span className="ok" role="status"> 已儲存。</span>}
          </form>
        )}
      </section>

      <section>
        <h2>執行分析</h2>
        <p>只使用「{p.name}」上傳的資料：品管 → 跨環境平均表現（BLUE）→ GWAS → 基因組預測（GBLUP 與貝氏模型比較，採用較準者）→ 排名與建議雜交組合。</p>
        <RunTrigger busy={isBusy(runs)} disabled={!!blocker} url={`/api/projects/${p.project_id}/run`} label="開始分析" eta="數分鐘；材料、標記或性狀很多時可能要半小時以上" />
        {blocker && <p className="note">{blocker}</p>}
      </section>

      <section>
        <h2>執行紀錄</h2>
        {runs.length === 0 ? <p className="mut">這個專案還沒有執行過分析。</p> : (
          <div className="card scroll">
            <table>
              <thead><tr><th>建立時間（台北）</th><th>狀態</th><th>執行編號</th><th></th></tr></thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.run_id}>
                    <td className="small">{dt(r.created_at)}</td>
                    <td><span className={`tag st-${r.status}`}>{STATUS[r.status]}</span>
                      {r.error && <details open={r === runs[0]}><summary className="small mut">錯誤訊息</summary><pre className="log">{r.error}</pre></details>}</td>
                    <td><code>{r.run_id}</code></td>
                    <td>{r.status === "succeeded" && <Link href={`/projects/${p.project_id}/results?run=${r.run_id}`}>看結果</Link>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="note">每個專案保留最近 5 次成功的分析。</p>
          </div>
        )}
      </section>
    </>
  );
}
