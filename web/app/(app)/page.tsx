import Link from "next/link";
import { Explain, Terms } from "@/components/Explain";
import { dt, int } from "@/components/fmt";
import { dataSource, listPipelineRuns, overviewCounts } from "@/lib/data";

const STATUS: Record<string, string> = { queued: "排隊中", running: "執行中", succeeded: "完成", failed: "失敗" };

export default async function Overview() {
  const [c, ds, runs] = await Promise.all([overviewCounts(), dataSource(), listPipelineRuns(1)]);
  const last = runs[0];
  return (
    <>
      <div className="head">
        <div>
          <h1>以基因型、表型與環境共變量預測候選基因型於各目標環境之表現</h1>
          <p>
            本平台整合基因型、多環境表型與環境共變量，以基因組預測（GBLUP／RKHS）與基因型×環境交互作用（G×E）模型，
            對全部候選組合進行全面篩選，並依育種目標排序親本、雜交種與未配過之新組合。
          </p>
        </div>
      </div>

      <Explain>
        把公司歷年的田間試驗成績、品系的 DNA 資料、試驗地點的氣象土壤資料放進來，電腦就能先「預測」每個組合在每個地點會表現如何，
        只把預測最好的那一批拿去田間驗證，省下大量試驗小區。目前畫面上的數字全部來自美國玉米 G2F 公開資料，用來示範整個流程。
      </Explain>

      <section>
        <h2>資料庫內容</h2>
        <div className="grid4">
          <div className="kpi"><b>{int(c.inbred)}</b><span>自交系（親本）</span></div>
          <div className="kpi"><b>{int(c.hybrid)}</b><span>雜交種</span></div>
          <div className="kpi"><b>{int(c.study)}</b><span>試驗環境（地點×年份，{c.y0}–{c.y1}）</span></div>
          <div className="kpi"><b>{int(c.plots)}</b><span>田間小區</span></div>
          <div className="kpi"><b>{int(c.obs)}</b><span>表型觀測值</span></div>
          <div className="kpi"><b>{int(c.n_cov)}</b><span>環境共變量種類（{int(c.ec)} 筆）</span></div>
          <div className="kpi"><b>{int(c.markers_full)}</b><span>SNP 標記（品管後；預測用 LD 修剪 {int(c.markers_pruned)}）</span></div>
          <div className="kpi">
            <b style={{ fontSize: 20 }}>{last ? STATUS[last.status] : "尚未執行"}</b>
            <span>最近一次雲端執行{last ? `：${dt(last.created_at)}` : ""}</span>
          </div>
        </div>
      </section>

      <section className="grid2">
        <div className="card">
          <h2>作業流程</h2>
          <ol style={{ margin: 0, paddingLeft: 20 }}>
            <li><Link href="/data">資料準備與匯入驗證</Link>：下載輸入模板，上傳前先在瀏覽器檢核欄位與格式。</li>
            <li><Link href="/environment">環境資料</Link>：檢視各試驗環境之氣象、土壤與生育期環境共變量。</li>
            <li><Link href="/model">建模與驗證</Link>：GWAS 關鍵區段、基因組預測與 G×E 模型之交叉驗證準確度。</li>
            <li><Link href="/screening">全面篩選</Link>：依選拔指數排序親本、雜交種與新組合，並下載 CSV。</li>
            <li><Link href="/reports">雲端執行與報告</Link>：啟動 Google Cloud 運算、追蹤進度、下載 PDF 報告。</li>
          </ol>
        </div>
        <div className="card">
          <h2>示範資料來源</h2>
          {ds ? (
            <>
              <p style={{ marginTop: 0 }}><b>{ds.name}</b></p>
              <p className="small mut">{ds.description}</p>
              <p className="small">授權：{ds.license}　<a href={ds.url} target="_blank" rel="noreferrer">G2F 官方網站</a></p>
            </>
          ) : <p className="mut">（未找到資料來源紀錄）</p>}
        </div>
      </section>

      <Terms keys={["genotype", "phenotype", "envcov", "gblup", "gxe", "blue", "pearson"]} />
    </>
  );
}
