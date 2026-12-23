import Link from "next/link";
import { Explain, Terms } from "@/components/Explain";
import { RunPicker } from "@/components/RunPicker";
import { int, num } from "@/components/fmt";

const STATE: Record<string, string> = {
  AR: "阿肯色", CO: "科羅拉多", DE: "德拉瓦", GA: "喬治亞", IA: "愛荷華", IL: "伊利諾", IN: "印第安納", KS: "堪薩斯",
  MI: "密西根", MN: "明尼蘇達", MO: "密蘇里", NC: "北卡羅來納", NE: "內布拉斯加", NY: "紐約", OH: "俄亥俄",
  SC: "南卡羅來納", TX: "德州", WI: "威斯康辛", ON: "加拿大安大略", GE: "德國",
};
import {
  analysisSummary, DEFAULT_WEIGHTS, gxeMatrix, isDefaultWeights, parseWeights, rankingRows, resolveRunSet, testerEffects, testerList,
  WEIGHT_KEYS, type RankKind, type Weights,
} from "@/lib/data";

type SP = Promise<Record<string, string | undefined>>;

const W_FIELDS: { k: keyof Weights; label: string; hint: string; step: string }[] = [
  { k: "yld", label: "籽粒產量", hint: "越高越好填正數", step: "0.1" },
  { k: "moi", label: "收穫含水量", hint: "越低越好填負數", step: "0.1" },
  { k: "dta", label: "散粉期", hint: "希望早熟填負數", step: "0.1" },
  { k: "ph", label: "株高", hint: "希望矮稈填負數", step: "0.1" },
];
const wText = (w: Weights) =>
  `${W_FIELDS.filter((f) => w[f.k] !== 0).map((f) => `${f.label} ${w[f.k]}`).join("、") || "全部為 0"}；散粉期不晚於族群中位數 + ${w.dtaMax} 天`;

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
  const wq: Record<string, string> = custom
    ? Object.fromEntries((Object.entries(WEIGHT_KEYS) as [keyof Weights, string][]).map(([k, q]) => [q, String(w[k])])) : {};
  const wqs = new URLSearchParams(wq).toString();
  const [rows, testers, te, meta, gxe] = await Promise.all([
    rankingRows(kind, rr, { tester, untestedOnly: untested, floweringOk: fok, limit: 50, weights: w }),
    testerList(rr),
    testerEffects(rr),
    analysisSummary(rr),
    gxeMatrix(rr, 20),
  ]);
  const summ = (meta?.summary || {}) as { h2?: Record<string, number>; n_lines?: number; n_lines_flowering_ok?: number; target_envs_2021?: string[] };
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
              <tr><th>PDF 報告使用</th><td>{wText(DEFAULT_WEIGHTS)}（雲端流程固定設定）</td></tr>
              {summ.target_envs_2021 && <tr><th>目標環境</th><td>2021 年 {summ.target_envs_2021.length} 個試驗環境</td></tr>}
              {summ.h2 && <tr><th>廣義遺傳力 H²</th><td>{Object.entries(summ.h2).map(([k, v]) => `${k} ${num(v)}`).join("、")}</td></tr>}
            </tbody>
          </table>
          <p className="note">
            選拔條件只影響「自交系排名」與「全部組合」兩個分頁；「雜交種排名」依 G×E 模型預測之產量優勢排序，不使用權重。
            {custom && " 目前網頁上的名次與 PDF 報告不同，屬正常現象。"}
          </p>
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
              <thead><tr><th className="num">排名</th><th>雜交種</th><th>測交種</th><th className="num">目標環境預測優勢</th><th className="num">跨環境標準差</th><th className="num">最差環境優勢</th><th className="num">信賴度</th><th className="num">預測散粉期</th><th className="num">預測含水量</th><th className="num">實測 BLUE</th><th className="num">已試驗環境數</th></tr></thead>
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
              <thead><tr><th className="num">排名</th><th>自交系</th><th className="num">選拔指數</th><th className="num">產量育種值</th><th className="num">含水量育種值</th><th className="num">散粉期育種值</th><th className="num">株高育種值</th><th className="num">信賴度</th><th>已配測交種</th><th className="num">試驗環境數</th><th>開花期</th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={String(r.germplasm_id)}>
                    <td className="num">{r.rank}</td><td><code>{r.germplasm_id}</code></td><td className="num"><b>{num(r.selection_index)}</b></td>
                    <td className="num">{num(r.yld_g)}</td><td className="num">{num(r.moi_g)}</td><td className="num">{num(r.dta_g)}</td><td className="num">{num(r.ph_g, 1)}</td>
                    <td className="num">{num(r.yld_reliability)}</td><td className="small">{r.testers}</td><td className="num">{int(r.n_env_total)}</td>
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
      <Terms keys={["gblup", "gxe", "si", "reliability", "tester", "blue"]} />
    </>
  );
}
