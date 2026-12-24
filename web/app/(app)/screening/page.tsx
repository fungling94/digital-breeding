import Link from "next/link";
import { Explain, Guide, Terms } from "@/components/Explain";
import { RunPicker } from "@/components/RunPicker";
import { int, num } from "@/components/fmt";

const STATE: Record<string, string> = {
  AR: "阿肯色", CO: "科羅拉多", DE: "德拉瓦", GA: "喬治亞", IA: "愛荷華", IL: "伊利諾", IN: "印第安納", KS: "堪薩斯",
  MI: "密西根", MN: "明尼蘇達", MO: "密蘇里", NC: "北卡羅來納", NE: "內布拉斯加", NY: "紐約", OH: "俄亥俄",
  SC: "南卡羅來納", TX: "德州", WI: "威斯康辛", ON: "加拿大安大略", GE: "德國",
};
import {
  analysisSummary, DEFAULT_WEIGHTS, gxeMatrix, selectionText, weightQuery, isDefaultWeights, parseWeights, rankingRows, resolveRunSet, testerEffects, testerList,
  WEIGHT_KEYS, type RankKind, type Weights,
} from "@/lib/data";

type SP = Promise<Record<string, string | undefined>>;

const W_FIELDS: { k: keyof Weights; label: string; hint: string; step: string }[] = [
  { k: "yld", label: "籽粒產量", hint: "越高越好填正數", step: "0.1" },
  { k: "moi", label: "收穫含水量", hint: "越低越好填負數", step: "0.1" },
  { k: "dta", label: "散粉期", hint: "希望早熟填負數", step: "0.1" },
  { k: "ph", label: "株高", hint: "希望矮稈填負數", step: "0.1" },
];
const wText = selectionText;

const KINDS: { k: RankKind; label: string }[] = [
  { k: "hybrid", label: "雜交種排名" },
  { k: "line", label: "自交系（親本）排名" },
  { k: "combo", label: "全部組合（含未配過之新組合）" },
];

function heatColor(v: number, max: number) {
  const t = Math.max(-1, Math.min(1, v / (max || 1)));
  return t >= 0 ? `rgba(79,157,71,${0.15 + 0.75 * t})` : `rgba(154,100,52,${0.15 + 0.75 * -t})`;
}

export default async function ScreeningPage({ searchParams }: { searchParams: SP }) {
  const sp = await searchParams;
  const { sets, cur } = await resolveRunSet(sp.run);
  const kind = (KINDS.find((x) => x.k === sp.kind)?.k || "hybrid") as RankKind;
  const tester = sp.tester || "";
  const untested = sp.untested === "1";
  const fok = sp.fok === "1";
  const rr = cur.ids.rank;
  const w = parseWeights((k) => sp[k]);
  const custom = !isDefaultWeights(w);
  const wq: Record<string, string> = custom ? weightQuery(w) : {};
  const wqs = new URLSearchParams(wq).toString();
  const [rows, testers, te, meta, gxe] = await Promise.all([
    rankingRows(kind, rr, { tester, untestedOnly: untested, floweringOk: fok, limit: 50, weights: w }),
    testerList(rr),
    testerEffects(rr),
    analysisSummary(rr),
    gxeMatrix(rr, 20),
  ]);
  const summ = (meta?.summary || {}) as { selection?: Partial<Weights>; n_env_distinct?: boolean; h2?: Record<string, number>; n_lines?: number; n_lines_flowering_ok?: number; target_envs_2021?: string[] };
  const pdfW: Weights = { ...DEFAULT_WEIGHTS, ...(summ.selection || {}) };
  const sameAsPdf = (Object.keys(DEFAULT_WEIGHTS) as (keyof Weights)[]).every((k) => Number(pdfW[k]) === w[k]);
  const base = `run=${encodeURIComponent(cur.id)}`;
  const qs = new URLSearchParams({ run: cur.id, kind, ...(tester ? { tester } : {}), ...(untested ? { untested: "1" } : {}), ...(fok ? { fok: "1" } : {}), ...wq });
  const cellMap = new Map(gxe.cells.map((c) => [`${c.g}|${c.s}`, Number(c.v)]));
  const maxAbs = Math.max(0.01, ...gxe.cells.map((c) => Math.abs(Number(c.v))));

  return (
    <>
      <div className="head">
        <div>
          <h1>全基因型 × 環境篩選：先預測全部組合，再依育種目標選拔</h1>
          <p>
            以 GBLUP 育種值與 G×E 模型預測每一雜交種於每一目標環境之表現，再依選拔指數（目標性狀加權）與開花期限制排序親本、
            雜交種與從未配過之新組合。
          </p>
        </div>
        <RunPicker sets={sets} cur={cur.id} />
      </div>
      <Explain>
        系統先把所有「自交系 × 測交種」的組合都預測一遍（包括從來沒配過的），再依您設定的育種目標打分數排名。
        例如「產量權重 1、收穫含水量權重 −0.5、散粉期不晚於族群中位數 2 天」。下方「選拔條件」可以自己改數字，按「重新排名」後，
        自交系排名與全部組合排名會立刻依新條件重排，不需要重跑雲端分析。田間只需要種排名前面的組合，其餘可以先不試。
      </Explain>

      <section className="grid2">
        <div className="card">
          <h2>選拔條件（可自行修改）</h2>
          <form method="get" className="form">
            <input type="hidden" name="run" value={cur.id} />
            <input type="hidden" name="kind" value={kind === "hybrid" ? "line" : kind} />
            <div className="weights">
              {W_FIELDS.map((f) => (
                <label key={f.k}>{f.label}權重
                  <input name={WEIGHT_KEYS[f.k]} type="number" step={f.step} min={-10} max={10} defaultValue={w[f.k]} />
                  <span className="small mut">{f.hint}</span>
                </label>
              ))}
              <label>散粉期上限（比族群中位數晚幾天以內）
                <input name={WEIGHT_KEYS.dtaMax} type="number" step="0.5" min={-30} max={30} defaultValue={w.dtaMax} />
                <span className="small mut">超過者標示「過晚」</span>
              </label>
            </div>
            <button className="btn g sm" type="submit">重新排名</button>{" "}
            {custom && <a className="btn sm" href={`?${base}&kind=${kind}`}>恢復預設</a>}
          </form>
          <Explain>
            正數代表越高越好，負數代表越低越好，0 代表不列入；數字大小代表重要性。各性狀會先換算成標準分數（z 分數）再加權相加，
            所以單位不同的性狀可以直接比較。例如產量 1、含水量 −0.5，代表產量的重要性是含水量的兩倍。
          </Explain>
          <table>
            <tbody>
              <tr><th>目前網頁排名使用</th><td>{wText(w)}{custom ? "（自訂）" : "（預設）"}</td></tr>
              <tr><th>這次 PDF 報告使用</th><td>{wText(pdfW)}</td></tr>
              {summ.target_envs_2021 && <tr><th>目標環境</th><td>2021 年 {summ.target_envs_2021.length} 個試驗環境</td></tr>}
              {summ.h2 && <tr><th>SNP 遺傳率 h²</th><td>{Object.entries(summ.h2).map(([k, v]) => `${k} ${num(v)}`).join("、")}</td></tr>}
            </tbody>
          </table>
          <p className="note">
            選拔條件只影響「自交系排名」與「全部組合」兩個分頁；「雜交種排名」依 G×E 模型預測之產量優勢排序，不使用權重。
            {!sameAsPdf && " 目前網頁上的名次與這次的 PDF 報告不同，屬正常現象。"}
          </p>
          {!sameAsPdf && (
            <p><a className="btn sm" href={`/reports?${new URLSearchParams(weightQuery(w)).toString()}`}>用這組條件產生新的 PDF 報告 →</a></p>
          )}
        </div>
        <div className="card scroll">
          <h2>測交種效應（籽粒產量，Mg/ha）</h2>
          <table>
            <thead><tr><th>測交種</th><th className="num">相對基準之效應</th><th className="num">雜交種數</th></tr></thead>
            <tbody>
              {te.map((t) => (
                <tr key={String(t.tester_id)}><td>{t.tester_id}</td><td className="num">{num(t.effect_vs_baseline)}</td><td className="num">{int(t.n_hybrids)}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section>
        <h2>候選排名</h2>
        <div className="tabs">
          {KINDS.map((k) => <Link key={k.k} href={`?${base}&kind=${k.k}${wqs ? `&${wqs}` : ""}`} className={k.k === kind ? "on" : ""}>{k.label}</Link>)}
        </div>
        <form className="filters" method="get">
          <input type="hidden" name="run" value={cur.id} />
          <input type="hidden" name="kind" value={kind} />
          {Object.entries(wq).map(([k, v]) => <input key={k} type="hidden" name={k} value={v} />)}
          {kind !== "line" && (
            <label>測交種
              <select name="tester" defaultValue={tester}>
                <option value="">全部</option>
                {testers.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </label>
          )}
          {kind === "combo" && <label><input type="checkbox" name="untested" value="1" defaultChecked={untested} />只看未配過之新組合</label>}
          {kind !== "hybrid" && <label><input type="checkbox" name="fok" value="1" defaultChecked={fok} />只看符合開花期限制</label>}
          <button className="btn g sm" type="submit">套用</button>
          <a className="btn sm" href={`/api/export?${qs.toString()}`}>下載完整 CSV</a>
        </form>
        <div className="card scroll">
          {kind === "hybrid" && (
            <table>
              <thead><tr><th className="num">排名</th><th>雜交種</th><th>測交種</th><th className="num">預測優勢</th><th className="num">跨環境標準差</th><th className="num">最差環境優勢</th><th className="num">可靠度</th><th className="num">預測散粉期</th><th className="num">預測含水量</th><th className="num">實測 BLUE</th><th className="num">已試驗環境數</th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={String(r.germplasm_id)}>
                    <td className="num">{r.rank}</td><td><code>{r.germplasm_id}</code></td><td>{r.tester_id}</td>
                    <td className="num"><b>{num(r.pred_adv_vs_env_mean)}</b></td><td className="num">{num(r.pred_sd_across_envs)}</td>
                    <td className="num">{num(r.pred_worst_env_adv)}</td><td className="num">{num(r.yld_reliability)}</td>
                    <td className="num">{num(r.dta_pred, 1)}</td><td className="num">{num(r.moi_pred, 1)}</td>
                    <td className="num">{num(r.yld_blue_observed)}</td><td className="num">{int(r.n_env_observed)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {kind === "line" && (
            <table>
              <thead><tr><th className="num">排名</th><th>自交系</th><th className="num">選拔指數</th><th className="num">產量育種值</th><th className="num">含水量育種值</th><th className="num">散粉期育種值</th><th className="num">株高育種值</th><th className="num">可靠度</th><th className="num">已試雜交種</th><th>已配測交種</th><th className="num">{summ.n_env_distinct ? "試驗環境數" : "子代試驗環境數（累加）"}</th><th>開花期</th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={String(r.germplasm_id)}>
                    <td className="num">{r.rank}</td><td><code>{r.germplasm_id}</code></td><td className="num"><b>{num(r.selection_index)}</b></td>
                    <td className="num">{num(r.yld_g)}</td><td className="num">{num(r.moi_g)}</td><td className="num">{num(r.dta_g)}</td><td className="num">{num(r.ph_g, 1)}</td>
                    <td className="num">{num(r.yld_reliability)}</td><td className="num">{int(r.n_hybrids)}</td><td className="small">{r.testers}</td><td className="num">{int(r.n_env_total)}</td>
                    <td className={r.flowering_ok ? "ok" : "bad"}>{r.flowering_ok ? "符合" : "過晚"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {kind === "combo" && (
            <table>
              <thead><tr><th className="num">排名</th><th>自交系</th><th>測交種</th><th>狀態</th><th className="num">選拔指數</th><th className="num">預測產量</th><th className="num">預測散粉期</th><th className="num">預測株高</th><th className="num">預測含水量</th><th>開花期</th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={`${r.parent1_id}|${r.tester_id}`} className={r.tested_before ? "" : "hl"}>
                    <td className="num">{r.rank}</td><td><code>{r.parent1_id}</code></td><td>{r.tester_id}</td>
                    <td>{r.tested_before ? "已試驗" : <span className="tag auto">新組合</span>}</td>
                    <td className="num"><b>{num(r.selection_index)}</b></td><td className="num">{num(r.yld_pred)}</td>
                    <td className="num">{num(r.dta_pred, 1)}</td><td className="num">{num(r.ph_pred, 0)}</td><td className="num">{num(r.moi_pred, 1)}</td>
                    <td className={r.flowering_ok ? "ok" : "bad"}>{r.flowering_ok ? "符合" : "過晚"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {rows.length === 0 && <p className="mut">沒有符合條件的資料。</p>}
          {kind === "hybrid" && (
            <Guide>
              <p>這些雜交種都真的種過（至少 2 個環境有實測），排名依 M2 G×E 模型預測它們在 2021 年各試驗環境的表現，不使用選拔權重。</p>
              <table>
                <thead><tr><th>欄位</th><th>意思</th><th>怎樣算好</th></tr></thead>
                <tbody>
                  <tr><td>預測優勢</td><td>各環境預測產量比該環境平均多幾 Mg/ha，再取平均</td><td>越高越好</td></tr>
                  <tr><td>跨環境標準差</td><td>優勢在各環境之間的起伏</td><td>越小越穩定</td></tr>
                  <tr><td>最差環境優勢</td><td>表現最差那個環境的優勢</td><td>越高越好；負值代表在那裡低於平均</td></tr>
                  <tr><td>可靠度</td><td>模型對產量育種值估計的把握（0–1）</td><td>越高越可信，不是成功機率</td></tr>
                  <tr><td>實測 BLUE／已試驗環境數</td><td>扣除環境效應後的實測產量與種過的環境數</td><td>可對照預測是否合理</td></tr>
                </tbody>
              </table>
              <p>建議看法：先看預測優勢，再看最差環境優勢（正值或接近 0 較安全）；兩個差不多時，選跨環境標準差小的。地點別預測的準確度較低（環境內 r 約 0.25），宜作縮小名單之用。</p>
            </Guide>
          )}
          {kind === "line" && (
            <Guide>
              <table>
                <thead><tr><th>欄位</th><th>意思</th><th>怎樣算好</th></tr></thead>
                <tbody>
                  <tr><td>選拔指數</td><td>依上方選拔條件，把各性狀育種值換成 z 分數（比平均高幾個標準差）後加權相加；決定名次</td><td>越高越好</td></tr>
                  <tr><td>產量育種值</td><td>遺傳上比族群平均多或少幾 Mg/ha</td><td>越高越好</td></tr>
                  <tr><td>含水量育種值</td><td>收穫時比平均濕或乾幾 %</td><td>通常越低越好，可省烘乾費</td></tr>
                  <tr><td>散粉期育種值</td><td>比平均晚或早幾天開花</td><td>負值是早開花，依當地生長季決定</td></tr>
                  <tr><td>可靠度</td><td>1 −（估計的不確定程度 ÷ 原本的遺傳差異）；取該自交系後代中最高者，略偏樂觀</td><td>越高越可信，不是成功機率</td></tr>
                  <tr><td>已試雜交種</td><td>這個自交系在 G2F 資料中真的種過、有田間實測的雜交組合數</td><td>越多，資料越充足</td></tr>
                  <tr><td>{summ.n_env_distinct ? "試驗環境數" : "子代試驗環境數（累加）"}</td><td>{summ.n_env_distinct
                    ? "這個自交系的雜交後代合計種過幾個不同的試驗環境（地點 × 年，已排除品管剔除的環境）"
                    : "把各雜交後代種過的環境數相加；同一環境若有兩個後代都種過會算兩次，所以不等於不同環境的個數。下一次執行分析後會改為不重複的環境數"}</td><td>越多，育種值越有依據</td></tr>
                  <tr><td>開花期</td><td>散粉期育種值是否超過「族群中位數 + 上限天數」；過晚者可能來不及在霜害前成熟、收穫偏濕</td><td>「符合」者才列入建議</td></tr>
                </tbody>
              </table>
              <p>
                自交系就是親本：「自交系」是材料類型（多代自交、兩條染色體幾乎一樣），「親本」是它在雜交中的角色。
                田間量到產量的是雜交種，自交系的育種值是由它的雜交後代推算的整體遺傳潛力，不針對特定地點；地點別表現請看「雜交種排名」。
              </p>
            </Guide>
          )}
          {kind === "combo" && (
            <Guide>
              <p>「自交系」與「測交種」兩欄都是自交系；測交種只是固定拿來和很多自交系配，方便比較誰比較好。兩者配出的後代才是雜交種，例如 W10004_0014 × PHP02 ＝ 雜交種 W10004_0014/PHP02。</p>
              <p><b>沒配過的新組合怎麼預測？</b>自交系的兩條染色體相同，傳給後代的那一份是固定的，所以把兩個親本在每個 SNP 的份數相加除以 2，就是後代的基因型，不必真的雜交：</p>
              <table>
                <thead><tr><th>SNP</th><th className="num">自交系</th><th className="num">測交種</th><th className="num">雜交種</th></tr></thead>
                <tbody>
                  <tr><td>SNP1</td><td className="num">2（GG）</td><td className="num">0（AA）</td><td className="num"><b>1（AG）</b></td></tr>
                  <tr><td>SNP2</td><td className="num">2（GG）</td><td className="num">2（GG）</td><td className="num"><b>2（GG）</b></td></tr>
                  <tr><td>SNP3</td><td className="num">0（AA）</td><td className="num">0（AA）</td><td className="num"><b>0（AA）</b></td></tr>
                </tbody>
              </table>
              <p>再把算出的基因型放進模型，預測產量、含水量、散粉期與株高。新組合沒有田間資料，只能靠親本基因推算，準確度低於已種過的雜交種，請以選拔指數挑候選後再試種確認。</p>
              <p>這個算法以兩個親本都是自交系為前提；以雜交種當親本（三系或雙雜交）時，後代每株不同，只能預測整批平均，目前平台不支援。</p>
            </Guide>
          )}
          <p className="note">
            顯示前 50 名，完整清單請下載 CSV。產量單位 Mg/ha（＝t/ha）；「預測優勢」為相對於各環境平均之差值；育種值為相對於族群平均之偏差。
          </p>
        </div>
      </section>

      {gxe.hybrids.length > 0 && (
        <section>
          <h2>前 20 名雜交種於 2021 年各試驗環境之預測產量離差（G×E 熱圖，Mg/ha）</h2>
          <Explain>
            每一格不是產量本身，而是「這個雜交種在這個地點，預測產量比該地點所有雜交種的平均高（或低）多少 Mg/ha」。
            例如 2.0 代表比當地平均多 2.0 Mg/ha，-0.3 代表略低於平均。橫向看一列：顏色越一致，代表越穩定；
            某些地點特別綠、某些地點變淡，就是基因型 × 環境交互作用（G×E）。極端偏高的數值可能是模型外推，選拔前宜以田間資料確認。
          </Explain>
          <div className="card scroll">
            <table className="heat">
              <thead>
                <tr><th>雜交種</th>{gxe.studies.map((s) => <th key={s}>{s.replace(/_\d{4}$/, "")}</th>)}</tr>
              </thead>
              <tbody>
                {gxe.hybrids.map((g) => (
                  <tr key={g}>
                    <th style={{ textAlign: "left" }}><code>{g}</code></th>
                    {gxe.studies.map((s) => {
                      const v = cellMap.get(`${g}|${s}`);
                      return <td key={s} style={{ background: v === undefined ? undefined : heatColor(v, maxAbs) }}>{v === undefined ? "" : v.toFixed(1)}</td>;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="note">
              數值為反應範數 G×E 模型（脊迴歸：測交種效應、基因組主成分、環境共變量主成分及其交互作用）以 2020 年以前資料訓練後，
              預測之籽粒產量相對於該環境平均之離差（Mg/ha）；綠色高於平均、褐色低於平均。排名依各環境平均離差排序。
            </p>
            <p className="note">
              地點代號：前兩碼為美國州別（{[...new Set(gxe.studies.map((s) => s.slice(0, 2)))].map((c) => `${c} ${STATE[c] || c}`).join("、")}），
              第三碼為 G2F 試驗類別，末碼為同州試驗序號；年份皆為 2021。
            </p>
          </div>
        </section>
      )}
      <Terms keys={["h2snp", "gblup", "gxe", "si", "reliability", "tester", "blue"]} />
    </>
  );
}
