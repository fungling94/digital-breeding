import Link from "next/link";
import { Explain, Terms } from "@/components/Explain";
import { RunPicker } from "@/components/RunPicker";
import { day, int, num } from "@/components/fmt";
import { ENV_COLS, resolveRunSet, studiesWithEnv, studyYears } from "@/lib/data";

type SP = Promise<{ run?: string; year?: string }>;

export default async function EnvironmentPage({ searchParams }: { searchParams: SP }) {
  const sp = await searchParams;
  const [{ sets, cur }, years] = await Promise.all([resolveRunSet(sp.run), studyYears()]);
  const year = Number(sp.year) || years[0];
  const rows = await studiesWithEnv(year, cur.ids.blue);
  const q = (y: number) => `?run=${encodeURIComponent(cur.id)}&year=${y}`;
  return (
    <>
      <div className="head">
        <div>
          <h1>環境資料整合：氣象、土壤與生育期環境共變量</h1>
          <p>
            每一試驗環境（地點 × 年份）以生育期為單位彙整氣象與土壤資料，作為 G×E 模型之環境共變量。
            示範資料之氣象來自 NASA POWER，土壤為 G2F 實測值；客戶亦可介接自有氣象資料庫。
          </p>
        </div>
        <RunPicker sets={sets} cur={cur.id} />
      </div>
      <Explain>
        同一基因型（例如同一個雜交種）在德州和威斯康辛的產量可能差很多，原因是溫度、雨量、日照、土壤不同。系統把每個試驗點的這些條件整理成數字（環境共變量），
        模型就能學到「哪種基因型適合哪種環境」，也能預測尚未種過的新地點。廣義遺傳力（H²）越高，代表該試驗越能分辨基因型優劣。
      </Explain>

      <div className="tabs" role="tablist" aria-label="年份">
        {years.map((y) => <Link key={y} href={q(y)} className={y === year ? "on" : ""}>{y}</Link>)}
      </div>

      <div className="card scroll">
        <table>
          <thead>
            <tr>
              <th>試驗環境</th><th>州</th><th>播種日</th><th>收穫日</th><th className="num">小區數</th>
              <th className="num">產量 H²</th>
              {ENV_COLS.map((c) => <th key={c.k} className="num">{c.label}<br /><span className="mut">{c.unit}</span></th>)}
              <th className="num">生育期共變量數</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const cov = (r.cov || {}) as Record<string, number>;
              return (
                <tr key={r.study_id}>
                  <td><code>{r.study_id}</code></td><td>{r.admin_region || "—"}</td>
                  <td>{day(r.planting_date)}</td><td>{day(r.harvest_date)}</td>
                  <td className="num">{int(r.n_plots)}</td>
                  <td className="num">{num(r.h2_yld)}</td>
                  {ENV_COLS.map((c) => <td key={c.k} className="num">{num(cov[c.k], c.k.includes("PREC") ? 0 : 1)}</td>)}
                  <td className="num">{int(r.n_ec)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <p className="note">
          {year} 年共 {rows.length} 個試驗環境。「—」表示該環境無此資料（例如 G2F 未提供土壤檢測，或該試驗因遺傳力過低未納入 BLUE 估計）。
          生育期共變量（EC_*）依作物生長模型劃分之各生育期（出苗、拔節、開花、充實、成熟）計算積溫、生物量、水分逆境等指標。
        </p>
      </div>
      <Terms keys={["envcov", "h2", "gxe"]} />
    </>
  );
}
