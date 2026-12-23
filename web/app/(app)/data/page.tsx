import { Explain, Terms } from "@/components/Explain";
import { Validator } from "@/components/Validator";
import { int } from "@/components/fmt";
import { genotypeFiles } from "@/lib/data";
import { DATASETS, TEMPLATE } from "@/lib/templates";

export default async function DataPage() {
  const gf = await genotypeFiles();
  return (
    <>
      <div className="head">
        <div>
          <h1>資料準備與批次匯入驗證</h1>
          <p>
            建模需 6 項必要資料集（品系名錄、基因型、標記物理圖譜、試驗場次、小區觀測、性狀定義）；表型體學、氣象與土壤為選用資料集，
            可提升 G×E 模型之預測準確度。
          </p>
        </div>
      </div>
      <Explain>
        先下載下面的 CSV 模板，照欄位填入貴公司的資料，再把檔案拖進檢核區。系統會自動辨識是哪一種資料、檢查必填欄位、數值範圍、日期格式、
        代號是否重複，以及小區資料裡的品系與試驗是否都對得上名錄。有錯誤時會逐項列出，修正後再上傳即可。
      </Explain>

      <section>
        <h2>輸入模板</h2>
        <div className="scroll card">
          <table>
            <thead><tr><th>資料集</th><th>必要性</th><th>用途</th><th>說明</th><th>模板</th></tr></thead>
            <tbody>
              {DATASETS.map((d) => (
                <tr key={d.id}>
                  <td><b>{d.name}</b><br /><code className="small">{d.file}</code></td>
                  <td>
                    {d.need ? <span className="tag need">必要</span>
                      : d.auto ? <span className="tag auto">選用・可自動擷取</span>
                      : <span className="tag opt">選用</span>}
                  </td>
                  <td className="small">{d.use.join("、")}{d.gain ? <><br /><span className="mut">{d.gain}</span></> : null}</td>
                  <td className="small">
                    {d.what}
                    <details>
                      <summary className="mut">欄位定義</summary>
                      <ul style={{ margin: "4px 0", paddingLeft: 18 }}>
                        {d.cols.map((c) => <li key={c[0]}><code>{c[0]}</code>{c[1] ? "（必填）" : ""}：{c[3]}</li>)}
                      </ul>
                    </details>
                  </td>
                  <td>{TEMPLATE[d.id] && <a className="btn g sm" href={`/templates/${TEMPLATE[d.id]}`} download>下載</a>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="note">
            育種目標設定檔：<a href="/templates/target.json" download>target.json</a>（目標性狀權重、目標環境、開花期限制、候選測交種）。
          </p>
          <p className="note">
            上表每個範本只放一、兩列示範。完整的真實範例請下載{" "}
            <a href="/examples/g2f_2021_example.zip" download>G2F 2021 完整範例資料包</a>（約 1.8 MB）：
            2021 年 23 個試驗環境、1,179 個雜交種、14,581 個小區、10 個性狀，421 個親本自交系 × 22,359 個 SNP，
            以及各試驗環境的座標、每日氣象、土壤與 28 個 2022 年候選地點。各表代號互相對得上，可直接拖進下方檢核區試驗；
            壓縮檔內 README.txt 說明資料來源與取捨。
          </p>
        </div>
      </section>

      <section>
        <h2>批次匯入驗證</h2>
        <Validator />
      </section>

      <section>
        <h2>資料庫內已匯入之基因型檔案（G2F 示範）</h2>
        <div className="card scroll">
          <table>
            <thead><tr><th>檔案</th><th>標記組</th><th className="num">樣本數</th><th className="num">標記數</th><th>參考基因組</th></tr></thead>
            <tbody>
              {gf.map((g) => (
                <tr key={String(g.name)}>
                  <td>{g.name}</td><td>{g.marker_set}</td><td className="num">{int(g.n_samples)}</td>
                  <td className="num">{int(g.n_markers)}</td><td>{g.ref_genome || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="note">基因型矩陣體積大，存放於 Supabase Storage；資料表只記錄檔案位置與規格。雜交種基因型由親本基因型推算。</p>
        </div>
      </section>
      <Terms keys={["genotype", "phenotype", "phenomics", "envcov", "tester"]} />
    </>
  );
}
