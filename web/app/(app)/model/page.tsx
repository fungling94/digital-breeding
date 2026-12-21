import Link from "next/link";
import { Explain, Terms } from "@/components/Explain";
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
        </div>
      </section>
      <Terms keys={["blue", "gwas", "gblup", "rkhs", "gxe", "cv", "pearson"]} />
    </>
  );
}
