import Link from "next/link";
import { Explain, Terms } from "@/components/Explain";
import { RunPicker } from "@/components/RunPicker";
import { int, num } from "@/components/fmt";
import { analysisSummary, gxeMatrix, rankingRows, resolveRunSet, testerEffects, testerList, type RankKind } from "@/lib/data";

type SP = Promise<{ run?: string; kind?: string; tester?: string; untested?: string; fok?: string }>;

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
  const [rows, testers, te, meta, gxe] = await Promise.all([
    rankingRows(kind, rr, { tester, untestedOnly: untested, floweringOk: fok, limit: 50 }),
    testerList(rr),
    testerEffects(rr),
    analysisSummary(rr),
    gxeMatrix(rr, 20),
  ]);
  const target = (meta?.parameters || {}) as {
    target_traits?: Record<string, number>; target_envs?: string[]; constraints?: Record<string, number>;
    candidates?: { testers?: string[] };
  };
  const summ = (meta?.summary || {}) as { h2?: Record<string, number>; n_lines?: number; n_lines_flowering_ok?: number; target_envs_2021?: string[] };
  const base = `run=${encodeURIComponent(cur.id)}`;
  const qs = new URLSearchParams({ run: cur.id, kind, ...(tester ? { tester } : {}), ...(untested ? { untested: "1" } : {}), ...(fok ? { fok: "1" } : {}) });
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
        例如「產量權重 1、收穫含水量權重 −0.3、散粉期不可比區域平均晚 2.3 天以上」。田間只需要種排名前面的組合，其餘可以先不試。
      </Explain>

      <section className="grid2">
        <div className="card">
          <h2>本次選拔條件（育種目標）</h2>
          <table>
            <tbody>
              <tr><th>目標性狀權重</th><td>{Object.entries(target.target_traits || {}).map(([k, v]) => `${k}：${v}`).join("、") || "—"}</td></tr>
              <tr><th>目標環境</th><td>{(target.target_envs || []).join("、") || "—"}{summ.target_envs_2021 ? `（預測 ${summ.target_envs_2021.length} 個 2021 年試驗環境）` : ""}</td></tr>
              <tr><th>開花期限制</th><td>{target.constraints?.DTA_days_max_over_regional_mean !== undefined ? `散粉期不晚於區域平均 + ${target.constraints.DTA_days_max_over_regional_mean} 天` : "—"}</td></tr>
              <tr><th>候選測交種</th><td>{(target.candidates?.testers || []).join("、") || "—"}</td></tr>
              {summ.h2 && <tr><th>廣義遺傳力 H²</th><td>{Object.entries(summ.h2).map(([k, v]) => `${k} ${num(v)}`).join("、")}</td></tr>}
              {summ.n_lines !== undefined && <tr><th>自交系</th><td>{int(summ.n_lines)} 個，其中 {int(summ.n_lines_flowering_ok)} 個符合開花期限制</td></tr>}
            </tbody>
          </table>
          <p className="note">育種目標存於資料表 breeding.breeding_target；修改後重新執行雲端流程即可得到新排名。</p>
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
          {KINDS.map((k) => <Link key={k.k} href={`?${base}&kind=${k.k}`} className={k.k === kind ? "on" : ""}>{k.label}</Link>)}
        </div>
        <form className="filters" method="get">
          <input type="hidden" name="run" value={cur.id} />
          <input type="hidden" name="kind" value={kind} />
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
          <h2>前 20 名雜交種之環境別預測值（G×E 熱圖）</h2>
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
            <p className="note">數值為預測籽粒產量相對於該環境平均之差值（Mg/ha）；綠色高於平均、褐色低於平均。同一雜交種在不同環境的顏色變化即 G×E。</p>
          </div>
        </section>
      )}
      <Terms keys={["gblup", "gxe", "si", "reliability", "tester", "blue"]} />
    </>
  );
}
