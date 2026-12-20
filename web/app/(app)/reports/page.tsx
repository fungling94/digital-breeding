import { Explain } from "@/components/Explain";
import { RunTrigger } from "@/components/RunTrigger";
import { dt } from "@/components/fmt";
import { listPipelineRuns } from "@/lib/data";
import { GCP } from "@/lib/config";

const STATUS: Record<string, string> = { queued: "排隊中", running: "執行中", succeeded: "完成", failed: "失敗" };
const STEP_LABEL: Record<string, string> = {
  fetch: "讀取資料", s2: "品管與 BLUE", s3: "GWAS", s4: "基因組預測", s5: "G×E", s6: "排名", s7: "繪圖", report: "PDF", publish: "寫回",
};
const FIG_LABEL: Record<string, string> = {
  fig1_gwas_manhattan: "GWAS 曼哈頓圖", fig2_gp_accuracy: "基因組預測準確度", fig3_gxe_models: "G×E 模型比較",
};

function duration(a: Date | null, b: Date | null) {
  if (!a) return "—";
  const s = Math.round(((b ? new Date(b) : new Date()).getTime() - new Date(a).getTime()) / 1000);
  return s >= 3600 ? `${Math.floor(s / 3600)} 小時 ${Math.round((s % 3600) / 60)} 分` : `${Math.floor(s / 60)} 分 ${s % 60} 秒`;
}

export default async function ReportsPage() {
  const runs = await listPipelineRuns(20);
  const busy = runs.some((r) => (r.status === "queued" || r.status === "running") && Date.now() - new Date(r.created_at).getTime() < 4 * 3600e3);
  return (
    <>
      <div className="head">
        <div>
          <h1>雲端執行與分析報告</h1>
          <p>
            模型於 Google Cloud Run（{GCP.region}，4 vCPU／16 GiB）執行：自 Supabase 讀取資料 → 品管與 BLUE → GWAS → 基因組預測交叉驗證
            → G×E 模型 → 候選排名 → 產生 PDF 報告並寫回 Supabase。每次執行保留最近 3 次結果。
          </p>
        </div>
        <RunTrigger busy={busy} />
      </div>
      <Explain>
        按下按鈕後，網頁會請 Google 的雲端主機開機、跑完整套分析，跑完自動關機，只按實際運算時間計費（免費額度每月約可跑 7 次）。
        網頁本身不做計算。完成後可在下表下載 PDF 報告，並在各頁上方的「分析結果版本」選單切換到這次的結果。
      </Explain>

      <section>
        <h2>執行紀錄</h2>
        <div className="card scroll">
          {runs.length === 0 ? <p className="mut">尚無雲端執行紀錄。</p> : (
            <table>
              <thead>
                <tr><th>執行編號</th><th>狀態</th><th>觸發來源</th><th>建立時間（台北）</th><th>耗時</th><th>各步驟秒數</th><th>報告與圖</th></tr>
              </thead>
              <tbody>
                {runs.map((r) => {
                  const steps = (r.summary?.step_seconds || {}) as Record<string, number>;
                  return (
                    <tr key={r.run_id}>
                      <td><code>{r.run_id}</code>{r.execution_name && <><br /><span className="mut small">{r.execution_name}</span></>}</td>
                      <td>
                        <span className={`tag st-${r.status}`}>{STATUS[r.status] || r.status}</span>
                        {r.error && (
                          <details><summary className="small mut">錯誤訊息</summary><pre className="log">{r.error}</pre></details>
                        )}
                      </td>
                      <td className="small">{r.triggered_by === "web" ? "網頁" : r.triggered_by || "—"}</td>
                      <td className="small">{dt(r.created_at)}</td>
                      <td className="small">{duration(r.started_at, r.finished_at)}</td>
                      <td className="small">{Object.entries(steps).map(([k, v]) => `${STEP_LABEL[k] || k} ${Math.round(v)}`).join("、") || "—"}</td>
                      <td className="small">
                        {r.report_path ? (
                          <>
                            <a className="btn sm" href={`/api/report?run=${r.run_id}&file=report.pdf`}>下載 PDF 報告</a>
                            <div style={{ marginTop: 6 }}>
                              {(r.figure_paths || []).map((p) => {
                                const f = p.split("/").pop()!;
                                return <div key={p}><a href={`/api/report?run=${r.run_id}&file=figs/${f}`} target="_blank" rel="noreferrer">{FIG_LABEL[f.replace(".png", "")] || f}</a></div>;
                              })}
                            </div>
                            {r.status === "succeeded" && <div style={{ marginTop: 6 }}><a href={`/screening?run=${r.run_id}`}>檢視本次篩選結果 →</a></div>}
                          </>
                        ) : "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
          <p className="note">
            「排隊中」表示已送出、雲端容器尚未開始；若超過 10 分鐘仍未轉為「執行中」，請到 Google Cloud 主控台 → Cloud Run → 工作 → {GCP.job} 查看紀錄。
          </p>
        </div>
      </section>
    </>
  );
}
