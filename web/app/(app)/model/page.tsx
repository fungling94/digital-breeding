import Link from "next/link";
import { Explain, Guide, Terms } from "@/components/Explain";
import { RunPicker } from "@/components/RunPicker";
import { int, num, sci } from "@/components/fmt";
import { cvResults, gwasCounts, gwasRegions, resolveRunSet } from "@/lib/data";
import { TRAIT_LABEL } from "@/lib/glossary";

type SP = Promise<{ run?: string; trait?: string }>;
type CV = { variable_id: string; scheme: string; model: string; r_overall: number | null; r_within_group: number | null; rmse: number | null; r_env_means: number | null; group_definition: string | null };

function CvTable({ rows, showOverall }: { rows: CV[]; showOverall: boolean }) {
  const best = Math.max(...rows.map((r) => Number(r.r_within_group ?? -9)));
  return (
    <table>
      <thead>
        <tr>
          <th>模型</th>
          {showOverall && <th className="num">整體 r</th>}
          <th className="num">{rows[0]?.group_definition || "組內"} r</th>
          <th className="num">RMSE</th>
          {rows.some((r) => r.r_env_means !== null) && <th className="num">環境平均 r</th>}
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.model} className={Number(r.r_within_group) === best ? "hl" : ""}>
            <td>{r.model}</td>
            {showOverall && <td className="num">{num(r.r_overall)}</td>}
            <td className="num"><b>{num(r.r_within_group)}</b></td>
            <td className="num">{num(r.rmse)}</td>
            {rows.some((x) => x.r_env_means !== null) && <td className="num">{num(r.r_env_means)}</td>}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default async function ModelPage({ searchParams }: { searchParams: SP }) {
  const sp = await searchParams;
  const { sets, cur } = await resolveRunSet(sp.run);
  const trait = ["YLD", "DTA", "PH"].includes(sp.trait || "") ? sp.trait! : "DTA";
  const [gp, gxe, gwc, gw] = await Promise.all([
    cvResults(cur.ids.gp) as unknown as Promise<CV[]>,
    cvResults(cur.ids.gxe) as unknown as Promise<CV[]>,
    gwasCounts(cur.ids.gwas),
    gwasRegions(cur.ids.gwas, trait, 25),
  ]);
  const gpByTrait = new Map<string, CV[]>();
  for (const r of gp.filter((x) => x.scheme.startsWith("新自交系"))) {
    gpByTrait.set(r.variable_id, [...(gpByTrait.get(r.variable_id) || []), r]);
  }
  const leak = gp.filter((x) => x.scheme.startsWith("隨機") && x.model === "GBLUP");
  const gxeSchemes = [...new Set(gxe.map((r) => r.scheme))];
  const yld = gpByTrait.get("YLD") || [];
  const pick = (m: string) => yld.find((r) => r.model === m);
  const ex = ["測交種平均", "GBLUP", "RKHS"].map(pick).filter(Boolean) as CV[];
  const q = (t: string) => `?run=${encodeURIComponent(cur.id)}&trait=${t}`;

  return (
    <>
      <div className="head">
        <div>
          <h1>建立作物專屬之基因組預測與 G×E 模型</h1>
          <p>
            流程：表型品管與 BLUE 估計 → 高密度 SNP 全基因組關聯分析（EMMAX，LOCO）→ 基因組預測（GBLUP、RKHS、rrBLUP、LightGBM）
            → G×E 反應範數模型（M0–M3）。準確度一律以「新自交系」分組交叉驗證之 Pearson r 評估。
          </p>
        </div>
        <RunPicker sets={sets} cur={cur.id} />
      </div>
      <Explain>
        模型好不好，要看它對「從沒見過的新品系」猜得準不準。做法是把一部分品系藏起來，用其餘資料訓練模型，再預測被藏起來的品系，
        最後算預測值和實際值的相關係數 r。r 越接近 1 越準；產量這類複雜性狀，r 約 0.4–0.5 就已經能把明顯較差的組合先剔除。
      </Explain>

      <section>
        <h2>基因組預測：新自交系之預測準確度（CV1）</h2>
        {gp.length === 0 ? <p className="mut">此結果版本沒有基因組預測交叉驗證資料。</p> : (
          <div className="grid2">
            {[...gpByTrait.entries()].map(([t, rows]) => (
              <div key={t} className="card scroll">
                <h3>{TRAIT_LABEL[t] || t}</h3>
                <CvTable rows={rows} showOverall />
              </div>
            ))}
          </div>
        )}
        {gp.length > 0 && (
          <Guide>
            <table>
              <thead><tr><th>欄位</th><th>意思</th><th>怎麼看</th></tr></thead>
              <tbody>
                <tr><td>整體 r</td><td>全部雜交種一起比較預測值與實測值的相關係數</td><td>容易被「哪個測交種比較好」灌高，僅供參考</td></tr>
                <tr><td><b>同測交種內 r</b></td><td>只在配同一個測交親本的雜交種之間比較，再依各組數量加權平均（每組至少 20 個）</td><td><b>挑自交系時看這欄</b>；越接近 1 越準，0 約等於亂猜</td></tr>
                <tr><td>RMSE</td><td>預測值與實測值平均差多少（單位同性狀）</td><td>越小越好</td></tr>
              </tbody>
            </table>
            {ex.length === 3 && (
              <>
                <p>本次籽粒產量的例子：</p>
                <table>
                  <thead><tr><th>模型</th><th className="num">整體 r</th><th className="num">同測交種內 r</th></tr></thead>
                  <tbody>{ex.map((r) => <tr key={r.model}><td>{r.model}{r.model === "測交種平均" ? "（完全不用自交系基因）" : ""}</td><td className="num">{num(r.r_overall)}</td><td className="num"><b>{num(r.r_within_group)}</b></td></tr>)}</tbody>
                </table>
                <p>「測交種平均」沒用到任何基因資料，整體 r 也不低，但同一測交種內就分不出好壞，所以整體 r 高不代表會挑自交系。</p>
              </>
            )}
            <table>
              <thead><tr><th>模型</th><th>做法</th><th>特點</th></tr></thead>
              <tbody>
                <tr><td>rrBLUP</td><td>估每個 SNP 的小效應，再把「帶幾份 × 效應值」全部加總</td><td>看得到哪些 SNP 貢獻較大；與 GBLUP 數學上等價，準確度幾乎相同</td></tr>
                <tr><td>GBLUP</td><td>用全部 SNP 算材料間的親緣相似度，參考相似材料的表現</td><td>SNP 很多時計算快</td></tr>
                <tr><td>RKHS</td><td>相似度改用高斯核（各 SNP 的相似度相乘），可部分捕捉 SNP 間的非相加效應</td><td>常略優於 GBLUP，但不能指出是哪些基因在交互作用</td></tr>
                <tr><td>LightGBM</td><td>梯度提升樹，以基因組主成分等特徵學習</td><td>可處理非線性關係，需較多資料</td></tr>
              </tbody>
            </table>
            <p>預測用的是 LD 修剪後約 2.2 萬個 SNP（去除高度重複的相鄰標記）；GWAS 則用全部約 31 萬個。</p>
          </Guide>
        )}
        {leak.length > 0 && (
          <div className="card scroll" style={{ marginTop: 16 }}>
            <h3>對照：新自交系驗證（CV1）與隨機交叉驗證之 GBLUP 準確度</h3>
            <table>
              <thead>
                <tr>
                  <th>性狀</th>
                  <th className="num">新自交系 CV1（同一測交種內 r）</th>
                  <th className="num">隨機交叉驗證（同一測交種內 r）</th>
                  <th className="num">高估幅度</th>
                </tr>
              </thead>
              <tbody>
                {leak.map((l) => {
                  const cv1 = (gpByTrait.get(l.variable_id) || []).find((r) => r.model === "GBLUP");
                  const a = cv1 ? Number(cv1.r_within_group) : NaN;
                  const b = Number(l.r_within_group);
                  return (
                    <tr key={l.variable_id}>
                      <td>{TRAIT_LABEL[l.variable_id] || l.variable_id}</td>
                      <td className="num"><b>{num(a)}</b></td>
                      <td className="num">{num(b)}</td>
                      <td className="num">{Number.isFinite(a) ? `${b - a >= 0 ? "+" : ""}${num(b - a)}` : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <p className="note">
              隨機交叉驗證係隨機保留部分雜交種作為測試集；同一自交系之其他雜交組合仍留在訓練集中，造成資訊洩漏，會高估應用於新品系之準確度。
              對外報告應以新自交系 CV1 之數值為準。「測交種平均」為僅以測交種平均值預測之基準模型。
            </p>
          </div>
        )}
        {leak.length > 0 && (
          <Explain>
            CV1 是把一部分自交系「整個藏起來」（連同它配出的所有雜交種），模型完全沒看過，就像考從沒見過的新題目，最接近實際用途。
            隨機交叉驗證則是隨機藏起個別雜交種，但同一個自交系配其他測交種的資料還留著，等於模型「偷看過」這個自交系的表現，分數會偏高。
            所以對種苗公司說明時，要用 CV1 的數字。
          </Explain>
        )}
      </section>

      <section>
        <h2>基因型 × 環境交互作用（G×E）模型：籽粒產量</h2>
        {gxeSchemes.length === 0 ? <p className="mut">此結果版本沒有 G×E 模型資料。</p> : (
          <div className="grid2">
            {gxeSchemes.map((s) => (
              <div key={s} className="card scroll">
                <h3>{s}</h3>
                <CvTable rows={gxe.filter((r) => r.scheme === s)} showOverall={false} />
              </div>
            ))}
          </div>
        )}
        <p className="note">
          M0：測交種 × 環境；M1：加入基因型（G）；M2：加入 G × 環境共變量交互作用；M3：再加入季中輔助性狀（以散粉期、株高等替代表型體學資料）。
          LightGBM 為梯度提升樹模型，可同時使用基因組主成分、環境共變量與輔助性狀。
        </p>
        {gxeSchemes.length > 0 && (
          <Guide>
            <p><b>為什麼有兩種驗證？</b>兩種驗證回答不同的育種問題，只能在同一種驗證內比較模型，不要拿兩邊的數字互比。</p>
            <table>
              <thead><tr><th></th><th>CV1 新自交系 × 已試驗環境</th><th>預測 2021（新年度、新環境）</th></tr></thead>
              <tbody>
                <tr><td>回答的問題</td><td>新育成的材料，在熟悉的地點表現如何？</td><td>現有材料到新的一年、新的環境表現如何？</td></tr>
                <tr><td>怎麼驗證</td><td>自交系分 5 份，輪流藏起一份的全部資料再預測</td><td>只用 2020 年以前資料訓練，預測 2021 年</td></tr>
                <tr><td>模型沒看過</td><td>自交系</td><td>年度與環境</td></tr>
                <tr><td>限制</td><td>—</td><td>2021 年幾乎都是已試過的自交系，沒有考到「新材料 × 新環境」的最難情況</td></tr>
              </tbody>
            </table>
            <p><b>環境內 r</b>：每個試驗環境（地點 × 年）各算一次預測與實測的相關，再依資料量加權平均。這樣才不會因為「猜對哪個地點比較肥沃」而虛高；回答的是「在同一塊地上，誰比較好」。</p>
            <table>
              <thead><tr><th>指標</th><th>分組方式</th><th>排除的干擾</th></tr></thead>
              <tbody>
                <tr><td>同測交種內 r（上方基因組預測）</td><td>同一個測交親本</td><td>測交親本好壞</td></tr>
                <tr><td>環境內 r（本表）</td><td>同一個地點與年度</td><td>地點與天氣好壞</td></tr>
              </tbody>
            </table>
            <table>
              <thead><tr><th>模型</th><th>比前一級多加</th><th>回答的問題</th><th>何時能用</th></tr></thead>
              <tbody>
                <tr><td>M0</td><td>測交親本與其在各環境的表現</td><td>哪個測交親本在這裡比較好？</td><td>播種前</td></tr>
                <tr><td>M1</td><td>自交系基因型</td><td>哪個自交系整體比較好？</td><td>播種前</td></tr>
                <tr><td>M2</td><td>基因型 × 環境共變量</td><td>哪個自交系在這種環境比較好？（第 4 頁雜交種排名用此模型）</td><td>播種前</td></tr>
                <tr><td>M3</td><td>當季株高、穗位高、開花天數、株數</td><td>長到一半時，誰會高產？</td><td>開花期之後</td></tr>
              </tbody>
            </table>
            <p>每一級提高多少準確度，就代表那種資料值不值得收集。注意：M0–M2 的環境共變量使用當季實際天氣，真正在播種前使用時須以歷年平均或季節預報代替，準確度可能略低。</p>
          </Guide>
        )}
      </section>

      <section>
        <h2>全基因組關聯分析（GWAS）：關鍵染色體區段</h2>
        <div className="tabs">
          {gwc.map((g) => (
            <Link key={g.variable_id} href={q(g.variable_id)} className={g.variable_id === trait ? "on" : ""}>
              {TRAIT_LABEL[g.variable_id] || g.variable_id}：{g.n} 個區段{g.n_known ? `（${g.n_known} 個鄰近已知基因）` : ""}
            </Link>
          ))}
        </div>
        <div className="card scroll">
          <table>
            <thead>
              <tr>
                <th>領頭 SNP</th><th className="num">染色體</th><th className="num">區段（Mb）</th><th className="num">SNP 數</th>
                <th className="num">P（LOCO）</th><th className="num">FDR q</th><th className="num">效應值</th><th className="num">MAF</th>
                <th>證據等級</th><th>鄰近已知基因</th>
              </tr>
            </thead>
            <tbody>
              {gw.map((g) => (
                <tr key={String(g.lead_snp)} className={g.known_gene_nearby ? "hl" : ""}>
                  <td><code>{g.lead_snp}</code></td>
                  <td className="num">{g.chrom}</td>
                  <td className="num">{num(Number(g.start_pos) / 1e6, 1)}–{num(Number(g.end_pos) / 1e6, 1)}</td>
                  <td className="num">{int(g.n_snps)}</td>
                  <td className="num">{sci(g.p_loco)}</td>
                  <td className="num">{num(g.fdr_q_loco, 3)}</td>
                  <td className="num">{num(g.effect)}</td>
                  <td className="num">{num(g.maf)}</td>
                  <td className="small">{g.evidence_level}</td>
                  <td className="small">{g.known_gene_nearby || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="note">
            依 P 值排序之前 25 個區段。效應值單位同性狀（例：DTA 為天），正值表示次要等位基因使性狀增加。
            G2F 示範中，散粉期最強訊號位於第 8 染色體 ZmRap2.7／Vgt1 區域，與文獻一致。
          </p>
          <Guide>
            <table>
              <thead><tr><th>欄位</th><th>意思</th></tr></thead>
              <tbody>
                <tr><td>領頭 SNP</td><td>區段內最顯著的 SNP。名稱如 <code>S7_130368056</code>：第 7 染色體、第 130,368,056 個鹼基（約 130.4 Mb）</td></tr>
                <tr><td>區段（Mb）</td><td>FDR q&lt;0.01 的 SNP，以最顯著 SNP 為中心，同染色體左右各 2 Mb 內者合併為一段；最長約 4 Mb，只有一個 SNP 時長度為 0</td></tr>
                <tr><td>P（LOCO）</td><td>「其實無關卻碰巧這麼顯著」的機率，越小越不像巧合。圖上 Y 軸 −log10(P)：每增加 1，P 小 10 倍；嚴格門檻（Bonferroni）約 −log10(P)=6.8</td></tr>
                <tr><td>FDR q</td><td>多重檢定校正後的偽陽性比例估計；同時檢查約 31 萬個 SNP，必須校正</td></tr>
                <tr><td>效應值</td><td>每多帶一份次要等位基因，性狀平均增減多少（單位同性狀）；看方向用這欄，P 值只代表證據強弱</td></tr>
                <tr><td>MAF</td><td>次要等位基因頻率；太低（如 &lt;0.05）時結果較不穩定</td></tr>
                <tr><td>證據等級</td><td>強：基因組控制（GC）校正後仍 P&lt;1e-4；中：校正後 P&lt;1e-3；弱：僅未校正時顯著</td></tr>
              </tbody>
            </table>
            <p><b>為什麼一個訊號會是一整段（曼哈頓圖上一座山）？</b>染色體上靠得近的 SNP 常整段一起遺傳（連鎖不平衡，LD），只要附近有一個真正影響性狀的基因，鄰近 SNP 都會一起顯著，越近越強。因此：</p>
            <ul>
              <li>一個區段通常代表一個區域有訊號，<b>區段數不等於基因數</b>。</li>
              <li>領頭 SNP 不一定就是致因，只代表真正的基因很可能在附近。</li>
              <li>不必找到基因本身，也可用區段內的 SNP 當標籤篩選後代（分子標記輔助選拔）。</li>
              <li>要深入研究，請先看證據等級「強」的區段。</li>
            </ul>
          </Guide>
        </div>
      </section>
      <Terms keys={["snp", "ld", "blue", "gwas", "gblup", "rkhs", "gxe", "cv", "pearson"]} />
    </>
  );
}
