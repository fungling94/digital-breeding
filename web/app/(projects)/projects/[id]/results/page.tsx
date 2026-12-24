import Link from "next/link";
import { notFound } from "next/navigation";
import { Explain, Terms } from "@/components/Explain";
import { dt, int, num, sci } from "@/components/fmt";
import { RunPicker } from "@/components/RunPicker";
import { getProject, projectDatasets, projectResult, projectResults } from "@/lib/projects";
import { requireSignIn } from "@/lib/session";

const TYPE: Record<string, string> = { inbred: "自交系", hybrid: "雜交種" };

export default async function ResultsPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ run?: string | string[] }> }) {
  await requireSignIn();
  const p = await getProject((await params).id);
  if (!p) notFound();
  const [list, ds, { run }] = await Promise.all([projectResults(p.project_id), projectDatasets(p.project_id), searchParams]);
  const cur = list.find((r) => r.run_id === run) ?? list[0];
  const res = cur && (await projectResult(p.project_id, cur.run_id));
  if (!res) return <p className="mut">這個專案還沒有分析結果。<Link href={`/projects/${p.project_id}/analysis`}>前往執行分析</Link></p>;

  const changed = ds.some((d) => new Date(d.uploaded_at) > new Date(cur.created_at));
  const file = (f: string) => `/api/projects/${p.project_id}/file?run=${cur.run_id}&file=${f}`;
  const has = (f: string) => res.files.includes(f);
  const main = res.traits.filter((t) => res.weights[t.id] !== undefined);
  const label = (id: string) => { const t = res.traits.find((x) => x.id === id); return t ? `${t.name}${t.unit ? `（${t.unit}）` : ""}` : id; };
  const d = res.data;
  const compared = res.traits.filter((t) => t.models && t.models.length > 1);
  const models = [...new Set(compared.flatMap((t) => t.models!.map((m) => m.model)))];
  const reps = compared[0]?.cv_reps ?? 4;
  return (
    <>
      <div className="filters">
        <RunPicker sets={list.map((r) => ({ id: r.run_id, label: dt(r.created_at) }))} cur={cur.run_id} />
      </div>
      {changed && <p className="explain">這份結果產生之後，專案資料又更新過。要納入新資料，請<Link href={`/projects/${p.project_id}/analysis`}>重新執行分析</Link>。</p>}
      {res.warnings.length > 0 && (
        <div className="card"><h3>請留意</h3><ul style={{ margin: 0, paddingLeft: 20 }}>{res.warnings.map((w) => <li key={w}>{w.replaceAll("信賴度", "可靠度")}</li>)}</ul></div>
      )}

      <section>
        <h2>候選材料排名</h2>
        <Explain>
          依您設定的選拔目標排序（{main.map((t) => `${t.name} ${res.weights[t.id]}`).join("、")}）。「未種過」代表只靠基因型預測，還沒有田間資料；
          可靠度越接近 1 越可信。建議挑前幾名進入下一輪田間試驗驗證。
        </Explain>
        <div className="card scroll">
          <table>
            <thead><tr><th className="num">排名</th><th>品系</th><th>類型</th><th>田間資料</th><th className="num">選拔指數</th>
              {main.map((t) => <th key={t.id} className="num">{label(t.id)}<br />預測（可靠度）</th>)}</tr></thead>
            <tbody>
              {res.ranking.slice(0, 50).map((r) => (
                <tr key={String(r.germplasm_id)}>
                  <td className="num">{r.rank}</td><td><b>{r.germplasm_id}</b></td><td>{TYPE[String(r.type)] ?? r.type}</td>
                  <td>{r.tested ? `${r.n_env} 個試驗` : <span className="tag auto">未種過</span>}</td>
                  <td className="num">{num(r.selection_index)}</td>
                  {main.map((t) => <td key={t.id} className="num">{num(r[`${t.id}_pred`])}（{num(r[`${t.id}_rel`])}）</td>)}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="note">顯示前 {Math.min(50, res.n_ranked)} 名，共 {int(res.n_ranked)} 個材料。</p>
        </div>
        <p style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {has("ranking.csv") && <a className="btn" href={file("ranking.csv")}>下載完整排名</a>}
          {has("blue.csv") && <a className="btn g" href={file("blue.csv")}>下載各材料平均表現（BLUE）</a>}
        </p>
      </section>

      <section>
        <h2>各性狀的預測準確度</h2>
        <div className="card scroll">
          <table>
            <thead><tr><th>性狀</th><th className="num">訓練材料</th><th className="num">試驗數</th><th className="num">基因組遺傳率</th><th>採用模型</th><th className="num">預測準確度 r</th><th className="num">顯著標記數</th></tr></thead>
            <tbody>
              {res.traits.map((t) => (
                <tr key={t.id}>
                  <td><b>{label(t.id)}</b>{t.skipped && <div className="small bad">{t.skipped}</div>}</td>
                  <td className="num">{int(t.n)}</td><td className="num">{t.n_env}</td><td className="num">{num(t.h2)}</td>
                  <td>{t.skipped ? "—" : t.model ?? "GBLUP"}</td>
                  <td className="num">{t.cv_r === null ? "—" : `${num(t.cv_r)}${t.cv_sd === null ? "" : ` ± ${num(t.cv_sd)}`}`}</td><td className="num">{t.n_sig === null ? "—" : int(t.n_sig)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="note">
            預測準確度：5 折交叉驗證{reps > 1 ? `重複 ${reps} 次` : ""}，同一母本的材料整組藏起來再預測（模擬從未種過的新材料）。{reps > 1 && "± 為重複間的標準差。"}
            {res.traits.some((t) => t.cv_testers) && "有共同父本（測交種）時，r 是在同一測交種內計算再平均，不含測交種之間的差異。"}
          </p>
        </div>
        {compared.length > 0 && (
          <>
            <h3 style={{ marginTop: 20 }}>模型比較：GBLUP 與貝氏模型</h3>
            <Explain>
              同一個性狀用四種模型各預測一次，r 越接近 1 越準；底色為實際用來排名的模型。GBLUP 假設所有標記都只有小效應，是標準做法；
              貝氏模型允許少數標記有大效應，適合由少數主效基因控制的性狀，例如某些抗病性或果實品質。
            </Explain>
            <div className="card scroll">
              <table>
                <thead><tr><th>性狀</th>{models.map((m) => <th key={m} className="num">{m}</th>)}</tr></thead>
                <tbody>
                  {compared.map((t) => (
                    <tr key={t.id}>
                      <td><b>{label(t.id)}</b></td>
                      {models.map((m) => {
                        const x = t.models!.find((y) => y.model === m);
                        return <td key={m} className={`num${t.model === m ? " hl" : ""}`}>{x ? num(x.r) : "—"}{t.model === m && <span className="small">（採用）</span>}</td>;
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="note">
                四種模型使用完全相同的交叉驗證分組。貝氏模型的 r 比 GBLUP 高至少 0.02{reps > 1 && "，且每次重複都較高"}，排名才會改用貝氏模型；差距更小時沿用 GBLUP。
                可靠度一律以 GBLUP 的親緣關係計算。
                {d.markers_bayes !== undefined && d.markers_bayes < d.markers_used && `為控制運算時間，貝氏模型只使用沿染色體平均抽取的 ${int(d.markers_bayes)} 個標記，GBLUP 使用全部標記。`}
              </p>
            </div>
          </>
        )}
      </section>

      <section>
        <h2>關鍵基因區段（GWAS）</h2>
        {main.concat(res.traits.filter((t) => !main.includes(t))).filter((t) => t.regions.length > 0).map((t) => (
          <details key={t.id} className="card" open={main.includes(t)} style={{ marginBottom: 12 }}>
            <summary><b>{label(t.id)}</b> <span className="mut small">膨脹係數 λ {num(t.lambda)}{t.lambda !== null && t.lambda > 1.2 ? "，偏高，顯著結果請保守看待" : ""}</span></summary>
            <div className="scroll"><table>
              <thead><tr><th>代表標記</th><th>染色體</th><th className="num">位置（Mb）</th><th className="num">P 值</th><th className="num">FDR q</th><th className="num">效應</th><th>證據強度</th></tr></thead>
              <tbody>{t.regions.slice(0, 10).map((r) => (
                <tr key={r.marker}><td><code>{r.marker}</code></td><td>{r.chrom}</td><td className="num">{num(r.pos / 1e6)}</td><td className="num">{sci(r.p)}</td>
                  <td className="num">{sci(r.q)}</td><td className="num">{num(r.effect)}</td><td>{r.level}</td></tr>
              ))}</tbody>
            </table></div>
          </details>
        ))}
        {res.traits.every((t) => !t.regions.length) && <p className="mut">材料數不足，這次沒有進行 GWAS。</p>}
        <p style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {has("manhattan.png") && <a className="btn g" href={file("manhattan.png")} target="_blank" rel="noreferrer">開啟曼哈頓圖</a>}
          {has("gwas_regions.csv") && <a className="btn g" href={file("gwas_regions.csv")}>下載全部區段</a>}
        </p>
      </section>

      {res.crosses.length > 0 && (
        <section>
          <h2>建議雜交組合</h2>
          <Explain>把排名前 20 的自交系兩兩配對，以雙親平均估計後代水準。遺傳距離越大，後代變異通常越大。這裡沒有估計雜種優勢。</Explain>
          <div className="card scroll"><table>
            <thead><tr><th>親本 1</th><th>親本 2</th><th className="num">雙親平均指數</th><th className="num">遺傳距離</th><th>是否配過</th></tr></thead>
            <tbody>{res.crosses.slice(0, 15).map((c) => (
              <tr key={`${c.parent1}|${c.parent2}`}><td>{c.parent1}</td><td>{c.parent2}</td><td className="num">{num(c.mid_parent_index)}</td>
                <td className="num">{num(c.genetic_distance)}</td><td>{c.made_before ? "配過" : "新組合"}</td></tr>
            ))}</tbody>
          </table></div>
          {has("crosses.csv") && <p><a className="btn g" href={file("crosses.csv")}>下載全部組合</a></p>}
        </section>
      )}

      <section>
        <h2>本次使用的資料</h2>
        <div className="card">
          <p style={{ marginTop: 0 }}>
            品系名錄 {int(d.germplasm)} 筆；有基因型 {int(d.genotyped)} 個，另由雙親推算 {int(d.hybrids_inferred)} 個雜交種；
            標記 {int(d.markers_in)} 個，品管後使用 {int(d.markers_used)} 個（{d.chromosomes} 條染色體）；試驗 {d.studies} 場、小區 {int(d.plots)} 個。
          </p>
          <div className="scroll"><table>
            <thead><tr><th>試驗</th><th>性狀</th><th className="num">小區</th><th className="num">材料</th><th className="num">平均</th><th className="num">遺傳力 H²</th></tr></thead>
            <tbody>{res.environments.filter((e) => res.weights[e.trait] !== undefined).map((e) => (
              <tr key={`${e.study_id}|${e.trait}`}><td>{e.study_id}</td><td>{label(e.trait)}</td><td className="num">{int(e.n_plots)}</td><td className="num">{int(e.n_entries)}</td>
                <td className="num">{num(e.mean)}</td><td className="num">{num(e.h2)}</td></tr>
            ))}</tbody>
          </table></div>
          <p className="small mut">檔案：{Object.values(res.input_files).join("、")}</p>
        </div>
      </section>
      <Terms keys={["blue", "h2", "gwas", "gblup", "bayes", "cv", "pearson", "reliability", "si"]} />
    </>
  );
}
