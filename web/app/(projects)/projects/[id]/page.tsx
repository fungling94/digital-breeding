import Link from "next/link";
import { notFound } from "next/navigation";
import { Explain } from "@/components/Explain";
import { dt, int } from "@/components/fmt";
import { RemoveDataset } from "@/components/RemoveDataset";
import { Validator } from "@/components/Validator";
import { getProject, isBusy, missingDatasets, projectDatasets, projectRuns, STORED_ONLY } from "@/lib/projects";
import { requireSignIn } from "@/lib/session";
import { DATASETS, TEMPLATE } from "@/lib/templates";

export default async function UploadPage({ params }: { params: Promise<{ id: string }> }) {
  await requireSignIn();
  const p = await getProject((await params).id);
  if (!p) notFound();
  const [ds, runs] = await Promise.all([projectDatasets(p.project_id), projectRuns(p.project_id)]);
  const by = new Map(ds.map((d) => [d.dataset, d]));
  const miss = missingDatasets(ds), busy = isBusy(runs);
  const vcf = by.get("genotype")?.file_format === "vcf";
  return (
    <>
      <Explain>
        下載範本、填入自己的資料，再把檔案拖進下面的框。範本裡的範例列是玉米，請整列刪掉換成您的作物；性狀欄位可以自由命名，例如糖度、單果重。
        第一次使用可以先下載<a href="/examples/tomato_practice.zip" download>番茄練習資料</a>（電腦模擬，不是真實品種），解壓縮後選取全部 6 個檔案試一遍。
      </Explain>

      <section>
        <h2>選擇檔案</h2>
        <Validator project={{ id: p.project_id, busy, existing: ds.map((d) => ({ dataset: d.dataset, format: d.file_format })) }} />
      </section>

      <section>
        <h2>本專案的資料</h2>
        <div className="card scroll">
          <table>
            <thead><tr><th>資料集</th><th>必要性</th><th>目前檔案</th><th className="num">資料列</th><th>上傳時間</th><th>範本</th><th></th></tr></thead>
            <tbody>
              {DATASETS.map((d) => {
                const f = by.get(d.id);
                return (
                  <tr key={d.id}>
                    <td><b>{d.name}</b>
                      <details><summary className="mut small">欄位說明</summary>
                        <div className="small">{d.what}</div>
                        <ul className="small" style={{ margin: "4px 0", paddingLeft: 18 }}>
                          {d.cols.map((c) => <li key={c[0]}><code>{c[0]}</code>{c[1] ? "（必填）" : ""}：{c[3]}</li>)}
                        </ul>
                      </details>
                    </td>
                    <td>{d.id === "marker_map" && vcf ? <span className="tag opt">VCF 已內含</span>
                      : d.need ? <span className="tag need">必要</span> : <span className="tag opt">選用</span>}
                      {STORED_ONLY.includes(d.id) && <div className="small mut">僅存檔，分析尚未使用</div>}</td>
                    <td>{f ? <code>{f.file_name}</code> : <span className="mut">尚未上傳</span>}</td>
                    <td className="num">{f ? int(f.n_rows) : "—"}</td>
                    <td className="small">{f ? dt(f.uploaded_at) : "—"}</td>
                    <td>{TEMPLATE[d.id] && <a className="btn g sm" href={`/templates/${TEMPLATE[d.id]}`} download>下載</a>}</td>
                    <td>{f && <RemoveDataset project={p.project_id} dataset={d.id} disabled={busy} />}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p>
          {miss.length ? <>還缺少：{miss.map((m) => DATASETS.find((d) => d.id === m)!.name).join("、")}。</>
            : <Link className="btn" href={`/projects/${p.project_id}/analysis`}>資料齊了，下一步：設定選拔目標</Link>}
        </p>
      </section>
    </>
  );
}
