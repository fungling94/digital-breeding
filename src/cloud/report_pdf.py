"""步驟 8（雲端版）：產生 PDF 分析報告（摘要表、名詞解釋表、三張報告圖與準確度表、三張排名表）。

以 HTML 排版後用 WeasyPrint 轉成 PDF：表格是真正的文字（中文可選取、複製到 Excel），圖為向量 SVG，放大不模糊。

用法：python3 report_pdf.py <輸出資料夾> <pipeline_run_id>
"""
import json, math, os, re, sys
from datetime import datetime, timezone, timedelta
from html import escape
import pandas as pd
from weasyprint import HTML

OUT, PRID = sys.argv[1], sys.argv[2]
TW = timezone(timedelta(hours=8))
J = lambda f: json.load(open(f"{OUT}/{f}"))
TOP = 25  # 排名表列數上限

CSS = """
@page { size: A4; margin: 16mm 15mm 18mm;
  @bottom-left { content: "示範資料：美國玉米 Genomes to Fields（G2F）公開資料　｜　執行編號 %s"; font-size: 7.5pt; color: #666; white-space: nowrap }
  @bottom-right { content: counter(page) " / " counter(pages); font-size: 7.5pt; color: #666 } }
html { font-family: "Noto Sans CJK TC", "WenQuanYi Zen Hei", sans-serif; font-size: 9.5pt; line-height: 1.5; color: #191919 }
body { margin: 0 }
h1 { font-size: 18pt; margin: 0 0 1mm; line-height: 1.3 }
h2 { font-size: 12.5pt; color: #1f66b8; margin: 6mm 0 1.5mm; break-after: avoid }
section { break-before: page }
section > h2:first-child { margin-top: 0; font-size: 15pt; color: #191919 }
p { margin: 0 0 2mm } .sub { color: #555; font-size: 9pt }
table { width: 100%%; border-collapse: collapse; margin: 1mm 0 3mm; font-size: 9pt; line-height: 1.4 }
caption { caption-side: top; text-align: left; font-weight: bold; padding: 2mm 0 1.2mm; break-after: avoid }
th { background: #eaf2fc; font-weight: bold; border-bottom: 1pt solid #257de0 }
th, td { padding: 1.15mm 2mm; text-align: left; vertical-align: top; border-bottom: .5pt solid #ddd }
tr { break-inside: avoid } tbody tr:nth-child(even) td { background: #f8fafc }
.n { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap }
.wide th { white-space: nowrap } .wide { font-size: 8pt } .wide th, .wide td { padding-left: 1.3mm; padding-right: 1.3mm }
.k { font-weight: bold; white-space: nowrap }
.guide { background: #fff8ec; border-left: 3pt solid #f2a600; padding: 1.8mm 3.5mm 1.6mm; margin: 1mm 0 3mm; font-size: 9pt; break-inside: avoid }
.guide b.t { color: #9a5b00; font-size: 10pt } .guide ol { margin: .6mm 0 0; padding-left: 5mm } .guide p { margin: 1mm 0 0; color: #555 }
.tight th, .tight td { padding-top: .72mm; padding-bottom: .72mm }
.best td { font-weight: bold }
img { display: block; width: 180mm; margin: 2mm 0 3mm }
""" % PRID


def table(df, caption=None, fmt=None, num=(), key=(), widths=None, best=(), wide=False, tight=False):
    """DataFrame → HTML 表格。fmt：欄 → 小數位數；num：靠右的欄；key：粗體不換行的欄；best：要標粗體的列號"""
    fmt = fmt or {}
    cls = lambda c: ' class="n"' if c in num or c in fmt else (' class="k"' if c in key else "")
    def cell(c, v):
        if pd.isna(v): return "—"
        return f"{v:.{fmt[c]}f}" if c in fmt else (f"{v:,}" if isinstance(v, int) else escape(str(v)))
    cg = "<colgroup>" + "".join(f'<col style="width:{w}%">' for w in widths) + "</colgroup>" if widths else ""
    # 寬表的長欄名在詞界換行，避免斷在單字中間
    label = lambda c: re.sub(r"(?<=.)(育種值|標準差|優勢|雜交種|（自交系，親本 2）|（親本 1）)$", r"<br>\1", escape(c)) if wide else escape(c)
    head = "".join(f"<th{cls(c)}>{label(c)}</th>" for c in df.columns)
    rows = "".join(f'<tr{" class=best" if i in best else ""}>'
                   + "".join(f"<td{cls(c)}>{cell(c, v)}</td>" for c, v in zip(df.columns, r)) + "</tr>"
                   for i, r in enumerate(df.astype(object).values.tolist()))
    cap = f"<caption>{escape(caption)}</caption>" if caption else ""
    return f"<table class='{'wide' if wide else ''} {'tight' if tight else ''}'>{cap}{cg}<thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>"


def guide(steps, plain=None):
    """每頁的「建議看法」。內容須通用，不寫死特定品系或數值；需要數值時由結果檔帶入"""
    return ('<div class="guide"><b class="t">建議看法</b><ol>' + "".join(f"<li>{x}</li>" for x in steps if x) + "</ol>"
            + (f"<p><b>白話說明：</b>{plain}</p>" if plain else "") + "</div>")


def figure(name, alt):
    p = f"{OUT}/figs/{name}.svg"
    return f'<img src="figs/{name}.svg" alt="{escape(alt)}">' if os.path.exists(p) else "<p>（本次執行未產生此圖）</p>"


ing = J("ingest_summary.json"); gw = J("gwas_summary.json"); rk = J("ranking_meta.json"); gxm = J("gxe_meta.json")
gp = pd.read_csv(f"{OUT}/gp_cv_summary.csv"); gx = pd.read_csv(f"{OUT}/gxe_cv_summary.csv")
newcv = gp[gp.scheme.str.startswith("新")]
lines = pd.read_csv(f"{OUT}/ranking_lines_top30.csv").head(TOP)
hyb = pd.read_csv(f"{OUT}/ranking_hybrids_top30.csv").rename(columns={"Unnamed: 0": "germplasm_id"}).head(TOP)
combo_f = f"{OUT}/ranking_untested_combos_top30.csv"
combos = pd.read_csv(combo_f).head(TOP) if os.path.exists(combo_f) else pd.DataFrame()

# ---- 選拔條件：由 s6_rank.py 寫入 ranking_meta.json；舊結果沒有這個鍵時用預設值 ----
sel = {"yld": 1, "moi": -0.5, "dta": 0, "ph": 0, "dtaMax": 2, **(rk.get("selection") or {})}
SEL_TRAITS = [("yld", "YLD", "產量"), ("moi", "MOI", "含水量"), ("dta", "DTA", "散粉期"), ("ph", "PH", "株高")]
used = [(float(sel[k]), t, n) for k, t, n in SEL_TRAITS if sel[k]]  # 權重不為 0 的性狀
num_s = lambda v: f"{v:+.2f}".replace("-", "−")
def formula(name):
    """選拔指數公式，例如 z(產量育種值) − 0.5·z(含水量育種值)"""
    out = ""
    for w, _, n in used:
        sign = " − " if w < 0 else (" ＋ " if out else "")
        out += sign + (f"{abs(w):g}·" if abs(w) != 1 else "") + f"z({n}{name})"
    return out.strip()
prefer = "、".join(f"{n}越{'高' if w > 0 else '低'}" for w, _, n in used)  # 例如「產量越高、含水量越低」
dta_rule = f"散粉期不比全體中位數晚超過 {sel['dtaMax']:g} 天" if sel["dtaMax"] is not None else "不限制散粉期"
sel_line = f'<p class="sub"><b>本報告選拔條件：</b>選拔指數＝{formula("育種值")}；{dta_rule}。</p>'

# ---- 摘要 ----
scale = table(pd.DataFrame([
    ("雜交種", ing["germplasm_hybrids"], f"其中 {ing['hybrids_with_genotype']:,} 個具基因型，可用於預測"),
    ("試驗環境", ing["studies"], "一個環境＝一個地點 × 一個年度"),
    ("小區", ing["observation_units"], "田間試驗的最小種植單位"),
    ("表型觀測值", ing["observations"], "所有小區、所有性狀的量測筆數"),
    ("SNP 標記（全部）", ing["markers_full"], "自交系高密度標記，用於 GWAS"),
    ("SNP 標記（修剪後）", ing["markers_pruned"], "依連鎖不平衡（LD）修剪，用於預測模型"),
    ("環境共變量", ing["env_covariates"], "氣象、土壤等描述環境的變數")],
    columns=["項目", "數量", "說明"]), "表 1　本次分析資料規模", num=["數量"], key=["項目"], widths=[24, 16, 60], tight=True)

rows = []
for t, s in gw.items():
    genes = [r["known_gene_nearby"].split("（")[0] for r in s["top_regions"][:5] if r.get("known_gene_nearby")]
    rows.append((f"{s['trait']}（{t}）", s["h2_snp"], s["n_regions"], "、".join(dict.fromkeys(genes)) or None))
t_gwas = table(pd.DataFrame(rows, columns=["性狀", "SNP 遺傳率", "候選區段數", "前 5 大區段鄰近的已知基因"]),
               "表 2　關鍵基因區段（GWAS）", fmt={"SNP 遺傳率": 2}, num=["候選區段數"], key=["性狀"], widths=[24, 18, 18, 40], tight=True)

rows = []
for t in ["YLD", "DTA", "PH", "MOI"]:
    d = newcv[newcv.trait == t]
    if d.empty: continue
    gb = d[d.model == "GBLUP"].r_within_tester
    b = d.loc[d.r_within_tester.idxmax()]
    rows.append((f"{b['性狀']}（{t}）", float(gb.iloc[0]) if len(gb) else None, b.model, b.r_within_tester))
t_gp = table(pd.DataFrame(rows, columns=["性狀", "GBLUP 準確度 r", "最佳模型", "最佳模型準確度 r"]),
             "表 3　新自交系的預測準確度（同測交種內 Pearson r）", fmt={"GBLUP 準確度 r": 2, "最佳模型準確度 r": 2},
             key=["性狀"], widths=[24, 22, 27, 27], tight=True)

cv1 = gx[gx.scheme.str.startswith("CV1")].set_index("model").r_within_env
rows = [(label, cv1[m]) for m, label in [("M2 +G×E 環境互動", "基因型＋環境互動（M2）"),
                                         ("M3 +季中輔助性狀(表型體學)", "再加入季中輔助性狀（M3）")] if m in cv1]
t_gxe = table(pd.DataFrame(rows, columns=["使用的資料", "環境內準確度 r"]), "表 4　加入環境與季中性狀後的產量預測準確度（新自交系 × 已試驗環境）",
              fmt={"環境內準確度 r": 2}, widths=[70, 30], tight=True) if rows else ""

ENV_COLS = {"pred_adv_target_env": "預測優勢", "pred_sd_across_envs": "跨環境標準差", "pred_worst_env_adv": "最差環境優勢"}
has_env = lambda d: all(c in d for c in ENV_COLS)
env_note = lambda d: f"；{len(rk['target_envs_2021'])} 個目標環境" if has_env(d) else ""
env_cols = lambda d: {v: d[k] for k, v in ENV_COLS.items()} if has_env(d) else {}
env_fmt = {"預測優勢": 2, "跨環境標準差": 2, "最差環境優勢": 2}
rank_rows = [("自交系", f"{rk['n_lines']:,} 個，其中 {rk['n_lines_flowering_ok']:,} 個符合「{dta_rule}」{env_note(lines)}", f"表 8，前 {len(lines)} 名"),
             ("雜交種", f"在 {len(rk['target_envs_2021'])} 個目標環境預測", f"表 9，前 {len(hyb)} 名")]
if len(combos): rank_rows.append(("從未配過的新組合", f"兩個自交系親本的基因型合成後預測{env_note(combos)}", f"表 10，前 {len(combos)} 名"))
t_rank = table(pd.DataFrame(rank_rows, columns=["候選類型", "評估範圍", "排名結果"]), "表 5　候選排名", key=["候選類型"], widths=[22, 58, 20], tight=True)

# ---- 名詞解釋 ----
terms = [("SNP", "單一核苷酸多型性：DNA 某個固定位置上，不同品系的鹼基不同。SNP 是位置標記，不等於基因。"),
         ("基因型", "每個品系在所有 SNP 上的組成；本報告以 0／1／2 表示帶有幾份非參考對偶基因。"),
         ("表型／表型體學", "表型為田間實際量測的性狀：籽粒產量（YLD，Mg/ha）、散粉期（DTA，播種至散粉天數）、株高（PH，cm）、收穫籽粒含水量（MOI，%）。表型體學指大量量測表型；本示範以季中性狀代替。"),
         ("自交系／測交種／雜交種", "自交系為雜交用的親本；測交種是固定搭配的親本，本示範中也是自交系；兩者的後代為雜交種。詳見說明表 A。"),
         ("BLUE", "最佳線性無偏估計：扣除環境效應後，各雜交種的平均表現。"),
         ("GWAS", "全基因組關聯分析：逐一檢定每個 SNP 與性狀的關聯，找出候選基因區段。"),
         ("連鎖不平衡（LD）", "染色體上位置相近的 SNP 常一起遺傳，因此會同時呈現關聯。詳見說明表 E。"),
         ("SNP 遺傳率", "遺傳變異 ÷（遺傳變異＋殘差變異）。先扣除測交種與族群結構的影響，再以 REML 估計；使用跨環境 BLUE，因此高於單一小區的遺傳率。"),
         ("SNP 效應值", "每多帶一份對偶基因，性狀平均增減多少。由已有田間資料的材料估計，不是人工設定；只適用於相近的材料與環境。"),
         ("育種值", "由基因型推算的遺傳潛力，為相對值：正值高於基準，負值低於基準。"),
         ("G×E", "基因型×環境交互作用：同一品種在不同地點的表現排名可能不同。"),
         ("環境共變量", "描述試驗環境的數值，例如生育期氣象、土壤磷鉀含量。"),
         ("預測準確度 r", "預測值與實測值的 Pearson 相關係數，越接近 1 越準，0 代表沒有預測力。分組算法見說明表 G。"),
         ("RMSE", "均方根誤差：預測誤差的典型大小，單位與性狀相同，越小越準。"),
         ("交叉驗證", "把資料分成數份，輪流留一份不參與訓練當作考題，以估計模型對新材料的準確度。"),
         ("選拔指數", f"多性狀綜合分數＝{formula('')}，並設定「{dta_rule}」。z 為標準化分數，計算範例見說明表 M。"),
         ("可靠度", "育種值估計有多少資料支持（0–1），不是成功機率。算法見說明表 N。")]
t_terms = table(pd.DataFrame(terms, columns=["名詞", "說明"]), key=["名詞"], widths=[27, 73], tight=True)

# ---- 準確度表（每組最準的模型以粗體標示） ----
best = lambda d, g, v: {i for i, k in enumerate(d.index) if k in set(d.groupby(g)[v].idxmax())}
t1 = newcv[["性狀", "model", "r_within_tester", "r_overall", "rmse"]]
b1 = best(t1, "性狀", "r_within_tester")
t1 = table(t1.set_axis(["性狀", "模型", "同測交種內 r", "整體 r", "RMSE"], axis=1), "表 6　基因組預測準確度（粗體＝該性狀最準的模型）",
           fmt={"同測交種內 r": 3, "整體 r": 3, "RMSE": 3}, best=b1, widths=[22, 24, 20, 17, 17], tight=True)
t2 = gx[["scheme", "model", "r_within_env", "rmse"]]
b2 = best(t2, "scheme", "r_within_env")
t2 = table(t2.set_axis(["驗證方式", "模型", "環境內 r", "RMSE"], axis=1), "表 7　G×E 模型準確度（粗體＝該驗證方式最準的模型）",
           fmt={"環境內 r": 3, "RMSE": 3}, best=b2, widths=[38, 36, 13, 13])

# ---- 排名表 ----
t_line = table(pd.DataFrame({"名次": lines["rank"], "自交系": lines.parent1, "產量育種值": lines.YLD_g, "含水量育種值": lines.MOI_g,
                             "散粉期育種值": lines.DTA_g, "可靠度": lines.YLD_rel, "選拔指數": lines["index"], "已試雜交種": lines.n_hybrids, **env_cols(lines)}),
               fmt={"產量育種值": 3, "含水量育種值": 2, "散粉期育種值": 2, "可靠度": 2, "選拔指數": 2, **env_fmt}, num=["名次", "已試雜交種"], key=["自交系"], wide=True)
n_env = len(rk["target_envs_2021"])
line_note = f"""<p class="sub"><b>右側三欄（{n_env} 個目標環境）為參考值，不影響名次。</b>讓每個自交系與同一組測交種虛擬配對後預測，排除測交種強弱的影響。預測優勢＝比全部自交系平均多幾 Mg/ha（各目標環境平均）；最差環境優勢＝表現最差的環境中的優勢。比較基準與表 9 不同，兩表數值不可直接互比。</p>""" if has_env(lines) else ""
t_hyb = table(pd.DataFrame({"名次": hyb["rank"], "雜交種": hyb.germplasm_id, "預測優勢": hyb.pred_adv_vs_env_mean_2021,
                            "跨環境標準差": hyb.pred_sd_across_envs, "最差環境優勢": hyb.pred_worst_env_adv,
                            "實測 BLUE": hyb.YLD_blue_observed, "可靠度": hyb.YLD_rel}),
              fmt={"預測優勢": 3, "跨環境標準差": 3, "最差環境優勢": 3, "實測 BLUE": 2, "可靠度": 2}, num=["名次"], key=["雜交種"], tight=True)
s_combo = ""
if len(combos):
    t = table(pd.DataFrame({"名次": range(1, len(combos) + 1), "自交系（親本 1）": combos.parent1, "測交種（自交系，親本 2）": combos.tester, "預測產量": combos.YLD_pred,
                            "預測含水量": combos.MOI_pred, "預測散粉期": combos.DTA_pred, "選拔指數": combos["index"], **env_cols(combos)}),
              fmt={"預測產量": 2, "預測含水量": 2, "預測散粉期": 1, "選拔指數": 2, **env_fmt}, num=["名次"], key=["自交系（親本 1）", "測交種（自交系，親本 2）"], wide=True)
    note = ""; no_obs = []
    if has_env(combos):
        m2 = cv1.get("M2 +G×E 環境互動")
        no_obs = sorted(set(combos.tester[combos.tester_n_target_envs == 0]))
        note = (f'<p class="sub"><b>右側三欄（{n_env} 個目標環境）是參考值，不影響名次：</b>定義與表 9 相同，但這些組合從未種過，沒有田間資料可以校正。'
                + (f"以新自交系驗證時，此模型的環境內準確度 r 為 {m2:.2f}（表 7 的 M2）。" if m2 is not None else "")
                + "</p>")
    g = guide(["先看<b>選拔指數</b>，優先考慮前 5 名左右；接近 0 或負值代表未優於平均，不建議列入。",
               "看<b>預測優勢</b>是否為正值，正值代表預期高於目標環境的雜交種平均。" if has_env(combos) else "",
               "看<b>最差環境優勢</b>與<b>跨環境標準差</b>，排除在部分環境明顯偏低或起伏過大的組合。" if has_env(combos) else "",
               f"測交種 <b>{escape('、'.join(no_obs))}</b> 在目標環境沒有試驗資料，右側三欄為外推值，請勿據以淘汰該組合。" if no_obs else "",
               "先以小規模、多地點試種確認，再決定是否擴大。"],
              "這些組合從未種過，完全由兩個親本的基因型推算，是三份名單中不確定性最高的一份。選拔指數的比較對象與表 8 不同，兩表分數不可互比。")
    s_combo = f"""<section><h2>表 10　從未配過、最值得嘗試的新組合（前 {len(combos)} 名）</h2>{g}{t}
<p class="sub">兩個親本都是自交系：「自交系」為待評估的親本，「測交種」為固定搭配的自交系親本。以兩者的基因型合成雜交種基因型後預測；只在同一家系曾配過的測交種中尋找，避免跨雜種優勢群外推。單位：產量 Mg/ha、含水量 %、散粉期為天數。</p>{note}__ACC__</section>"""

m2 = cv1.get("M2 +G×E 環境互動")
g_sum = guide(["<b>表 1</b>：先確認資料規模。雜交種與試驗環境越多，預測的依據越充足。",
               "<b>表 2</b>：SNP 遺傳率越高的性狀，越適合以基因型預測；偏低者需要更多田間資料佐證。",
               "<b>表 3</b>：r 越接近 1 越準。表 8、表 10 的名單以 GBLUP 計算，可信度請看 GBLUP 欄。",
               "<b>表 4</b>：比較兩列的差距，即為加入季中量測後的改善幅度。" if t_gxe else "",
               "<b>表 5</b>：依目的選名單。選親本看表 8、選現有雜交種看表 9" + ("、找新組合看表 10。" if len(combos) else "。") + "名單為模型預測，須以田間試驗驗證。"])
g_terms = guide(["先讀<b>預測準確度</b>、<b>選拔指數</b>、<b>可靠度</b>三項，這是判讀排名表的關鍵。", "其餘名詞在閱讀圖表遇到時，再回到本頁查詢。"],
                "可靠度表示估計值有多少資料支持，不是該品系成功的機率。")
g_f1 = guide(["先確認<b>性狀</b>：每一列圖各代表一個性狀。",
              "找<b>超過紅色虛線的高峰</b>：多個點成排升高，比單獨一個點更可信。",
              "對照<b>橫軸與標註</b>，確認高峰所在的染色體位置或鄰近的已知基因。",
              "高峰代表關聯的證據強，<b>不代表效應大</b>；各圖縱軸刻度不同，不可直接比較高度。"],
             "本圖如同 DNA 地圖，橫軸是位置，縱軸是與性狀有關的證據強度；縱軸每增加 1，「若無真實關聯、僅因巧合出現」的機率（P 值）就縮小為十分之一。")
g_f2 = guide(["以<b>同測交種內 r</b> 為準。整體 r 含有測交種之間的差異，數值會偏高。",
              "在<b>同一性狀內</b>比較長條高低；表 6 的粗體列為該性狀最準的模型。",
              "評估表 8、表 10 名單的可信度時，請看 <b>GBLUP</b> 列，因為名單以 GBLUP 計算。",
              "RMSE 越小越準，但單位隨性狀而異，只能在同一性狀內比較。"],
             "r 表示預測與實測的高低順序有多一致，1 為完全一致，0 為沒有關聯。")
g_f3 = guide(["依問題選圖：評估<b>新材料</b>看左圖，評估<b>新年度、新環境</b>看右圖。兩者考題不同，數值不可互比。",
              "依時間點選模型：<b>藍色</b>用於播種前挑選材料，<b>橘色</b>須等季中性狀量測後才能使用。",
              "評估表 9 名單的可信度時，請看表 7 的 <b>M2</b> 列，因為名單以 M2 計算。"],
             "環境內 r 只比較同一地點、同一年度內的高低順序，排除地點本身好壞的影響。")
g_line = guide(["先用<b>選拔指數</b>選出前 10 名左右。"]
               + (["看<b>預測優勢</b>是否夠高，正值代表高於全部自交系平均。",
                   "看<b>最差環境優勢</b>，正值或接近 0 比較安全。",
                   "兩個自交系差不多時，選<b>跨環境標準差</b>小的。"] if has_env(lines) else
                  ["看<b>產量育種值</b>與<b>含水量育種值</b>，確認高分來自哪個性狀。", "兩個自交系差不多時，選<b>可靠度</b>高的。"]),
               f"選拔指數是多個性狀合計的總分；{prefer}，分數越高。散粉期育種值為負代表較早開花。")
g_hyb = guide(["先用<b>預測優勢</b>選出前 10 名左右。",
               "看<b>最差環境優勢</b>，正值代表在每個目標環境都預期高於平均。",
               "看<b>跨環境標準差</b>，數值小的適合廣泛推廣，數值大的只適合特定地點。",
               "以<b>實測 BLUE</b> 佐證，預測與實測都高的優先。"],
              "名次相近的雜交種差距很小，不必計較前後"
              + (f"；此模型對新自交系的環境內準確度 r 為 {m2:.2f}，適合用來縮小試驗名單。" if m2 is not None else "。"))


# ---- 圖表解讀（說明表 A–P）：緊接在對應的圖表後面。標「示意」者為虛構數字，其餘由結果檔計算 ----
def info(letter, title, columns, rows, widths, **kw):
    return table(pd.DataFrame(rows, columns=columns), f"說明表 {letter}　{title}", key=[columns[0]], widths=widths, **kw)


m_yld = newcv[newcv.trait == "YLD"].set_index("model")
gx21 = gx[~gx.scheme.str.startswith("CV1")].set_index("model").r_within_env
f2 = lambda s, k: num_s(s[k]).lstrip("+") if k in s else "—"
ex_line, ex_tester = (hyb.parent1.iloc[0], hyb.tester.iloc[0]) if len(hyb) else ("（自交系）", "（測交種）")

i_a = info("A", "材料名稱與用途", ["名稱", "定義", "用途", "本報告的例子"], [
    ("自交系", "經多代自交，成對的染色體幾乎相同", "作為親本。植株較弱、產量低，通常不直接量產", ex_line),
    ("親本", "指「角色」：用來雜交的父本或母本", "本報告的兩個親本都是自交系", f"{ex_line}、{ex_tester}"),
    ("測交種", "固定與許多自交系雜交的親本，本身也是自交系", "讓各自交系在相同條件下比較", ex_tester),
    ("雜交種（F1）", "兩個自交系雜交的後代", "農民種植、收穫的商業種子", f"{ex_line}/{ex_tester}")], [16, 33, 31, 20])
lead = next((r for t in ["YLD", "DTA", "PH"] for r in gw.get(t, {}).get("top_regions", [])[:1]), None)
i_b = info("B", "SNP 的判讀", ["項目", "說明"], [
    ("外觀（示意）", "品系甲 …CTAGTCA…；品系乙 …CTAATCA…。只有第 4 個鹼基不同（G 與 A），該位置就是一個 SNP。"),
    *([("名稱", f"{lead['lead_snp']} 表示第 {lead['chrom']} 號染色體、第 {lead['lead_pos']:,} 個鹼基，約 {lead['lead_pos'] / 1e6:.1f} Mb（1 Mb＝100 萬個鹼基）。")] if lead else []),
    ("0／1／2", "帶有幾份非參考對偶基因。例如參考為 A、非參考為 G：AA＝0、AG＝1、GG＝2。"),
    ("與基因的關係", "基因是一段有功能的 DNA；SNP 只是一個位置，可能在基因內或基因外，用來指出附近可能有重要基因。"),
    ("用途", "比較親緣關係、尋找基因位置（圖 1）、預測未試驗材料的表現（圖 2、圖 3）。")], [18, 82])
i_c = info("C", "以親本基因型合成雜交種（示意）", ["位置", "自交系（親本 1）", "測交種（親本 2）", "計算", "雜交種"], [
    ("SNP 1", "GG＝2", "AA＝0", "(2＋0)÷2", "AG＝1"), ("SNP 2", "GG＝2", "GG＝2", "(2＋2)÷2", "GG＝2"), ("SNP 3", "AA＝0", "AA＝0", "(0＋0)÷2", "AA＝0")],
    [14, 23, 23, 20, 20])
p_basic = f"""<section><h2>閱讀基礎　材料名稱與基因型</h2>
{guide(["看到材料代號時，用<b>說明表 A</b> 分辨它是親本還是雜交種；代號中的「/」前後為兩個親本。", "看到 SNP 編號時，用<b>說明表 B</b> 換算染色體位置。", "想了解表 10 的新組合如何產生，看<b>說明表 C</b>。"])}
{i_a}{i_b}{i_c}<p class="sub">自交系成對的染色體相同，傳給後代的內容固定，因此能準確算出雜交種的基因型。若以雜交種作為親本，每株後代都不同，此算法不適用，目前流程也不支援。</p></section>"""

m = ing["markers_full"]; bonf = -math.log10(.05 / m)
i_d = info("D", "座標軸與門檻", ["位置", "代表什麼", "如何判讀"], [
    ("橫軸（X）", "SNP 在染色體上的位置", "1–10 為玉米的 10 條染色體；同一條內越往右，位置編號越大"),
    ("縱軸（Y）", "−log10(P)，即關聯的證據強度", "越高越不像巧合；每增加 1，P 值縮小為十分之一"),
    ("縱軸＝2", "P＝0.01", "若無真實關聯，平均每 100 次檢定仍會出現 1 次；圖上從此值開始畫"),
    ("縱軸＝4", "P＝0.0001", "平均每 1 萬次檢定出現 1 次"),
    (f"紅色虛線＝{bonf:.1f}", f"P＝0.05 ÷ {m:,}（Bonferroni 門檻）", f"同時檢定 {m:,} 個 SNP，單靠巧合也會出現許多高點，因此門檻須非常嚴格")], [18, 34, 48])
i_e = info("E", "為何高峰會成排出現：連鎖不平衡（示意）", ["品系", "鄰近 SNP 1", "鄰近 SNP 2", "真正影響株高的基因", "鄰近 SNP 3", "遠處 SNP", "株高"], [
    ("甲", "G", "T", "高", "C", "A", "高"), ("乙", "G", "T", "高", "C", "G", "高"), ("丙", "A", "C", "矮", "T", "A", "矮"), ("丁", "A", "C", "矮", "T", "G", "矮")],
    [10, 14, 14, 22, 14, 13, 13], tight=True)
rows = []
for t, s in gw.items():
    f = f"{OUT}/gwas_regions_{t}.csv"
    if not os.path.exists(f): continue
    r = pd.read_csv(f)
    if r.empty: continue
    L = (r.end - r.start) / 1e6
    rows.append((s["trait"], len(r), f"{L.median():.2f} Mb", f"{L.max():.1f} Mb", int((L == 0).sum()), int(r.level.str.startswith("強").sum())))
i_f = info("F", "候選區段的大小與證據", ["性狀", "區段數", "大小中位數", "最大", "僅含單一位置", "證據強的區段"], rows, [18, 14, 18, 14, 18, 18],
           num=["區段數", "大小中位數", "最大", "僅含單一位置", "證據強的區段"]) if rows else ""
p_f1 = f"""<section><h2>圖 1 的解讀</h2>
{guide(["先用<b>說明表 D</b> 確認縱軸數值代表的證據強度。", "看到成排的高峰時，視為<b>一個區域的訊號</b>，不是許多個基因。", "要深入研究時，優先查看<b>說明表 F</b> 中「證據強的區段」。" if i_f else ""])}
{i_d}{i_e}<p class="sub">位置相近的 SNP 通常整段一起遺傳。鄰近的 SNP 1–3 本身不影響株高，但與真正的基因一起傳遞，因此同樣呈現關聯；遠處的 SNP 則沒有。距離基因越近，關聯通常越強，所以排成高峰。<b>最高點不一定就是真正的基因</b>，只表示基因可能在附近。</p>
{i_f}{'<p class="sub">合併方式：以最顯著的 SNP 為中心，左右各 2 Mb 內達標（FDR &lt; 1%）的 SNP 併為一段，因此一段最大約 4 Mb。FDR 門檻較紅線寬鬆，所以部分區段的點低於紅線。「證據強」指經基因組控制（GC）校正後 P 值仍小於 0.0001。區段數不等於基因數。</p>' if i_f else ''}</section>"""

rows = [(k, d, m_yld.r_overall[k], m_yld.r_within_tester[k]) for k, d in [
    ("測交種平均", "只看測交種，完全不用自交系的基因型"), ("GBLUP", "加入基因型"), ("RKHS", "加入基因型，並考慮非線性關係")] if k in m_yld.index]
i_g = info("G", "整體 r 與同測交種內 r 的差別（產量）", ["模型", "使用的資訊", "整體 r", "同測交種內 r"], rows, [22, 42, 16, 20], fmt={"整體 r": 2, "同測交種內 r": 2})
i_h = info("H", "各預測模型的差別", ["模型", "如何預測", "特性"], [
    ("測交種平均", "以同一測交種的平均值作為預測", "比較基準，無法區分自交系"),
    ("rrBLUP", "估計每個 SNP 的效應值，再依基因型加總", "可看出各 SNP 的貢獻；效應值會往 0 壓縮，避免把巧合當成規律"),
    ("GBLUP", "依品系間的基因體相似度，參考相近材料的表現", "理論上與 rrBLUP 等價，計算較快；表 8、表 10 採用"),
    ("RKHS", "同樣依相似度預測，但相似度以非線性方式計算", "可部分反映 SNP 之間的組合效應，但無法指出是哪些基因"),
    ("LightGBM", "以許多決策樹逐步修正預測誤差", "可學習非線性關係，較難解釋原因")], [17, 41, 42])
p_f2 = f"""<section><h2>圖 2 的解讀</h2>
{guide(["選自交系時，看<b>同測交種內 r</b>，不要引用整體 r。", "用<b>說明表 G</b> 比較「測交種平均」與其他模型，差距就是基因型帶來的預測力。", "名單以 GBLUP 計算，請以 <b>GBLUP</b> 的 r 判斷可信度，不要引用較高的 RKHS。"])}
{i_g}<p class="sub"><b>同測交種內 r</b>：只在配同一個測交種的雜交種之間，比較預測與實測的一致程度。每組至少 20 個雜交種，各組分別計算後依數量加權平均。測交種本身的強弱會影響產量，混在一起計算的整體 r 可能只反映「哪個測交種較好」，不代表能分辨自交系的優劣。</p>
{i_h}</section>"""

has21 = lambda k: f"{f2(cv1, k)}／{f2(gx21, k)}"
i_i = info("I", "藍色與橘色模型的差別", ["顏色", "使用的資料", "最早可預測的時間", "用途"], [
    ("藍色", "基因型＋環境（含當季天氣）", "播種前，但天氣須改用歷年平均或季節預報", "決定要種哪些材料"),
    ("橘色", "再加入當季的株高、穗位高、開花天數、株數", "開花期、完成季中量測之後", "收穫前更新產量預測，決定優先保留的材料")], [12, 34, 30, 24])
i_j = info("J", "兩種驗證方式的差別", ["項目", "左圖：CV1（新自交系 × 已試驗環境）", "右圖：預測 2021（新年度、新環境）"], [
    ("回答的問題", "新育成的材料，在已試驗過的環境表現如何？", "現有材料到了新年度、新環境，表現如何？"),
    ("驗證方法", "自交系分 5 份，輪流保留一份的全部資料作為考題", "以 2018–2020 年訓練，預測 2021 年，再與實測比較"),
    ("模型未見過", "自交系", "年度與環境"),
    ("對應決策", "哪些新材料值得試種", "下一年度推廣哪些材料")], [16, 42, 42])
i_k = info("K", "M0–M3：逐級加入資料", ["模型", "加入的資料", "可回答的問題", "環境內 r（左圖／右圖）"], [
    ("M0", "測交種＋測交種 × 環境", "哪個測交種在此環境較好", has21("M0 測交種×環境")),
    ("M1", "＋基因型", "哪個自交系整體較好", has21("M1 +基因型(G)")),
    ("M2", "＋基因型 × 環境（G×E）", "哪個自交系在這種環境較好；表 9 採用", has21("M2 +G×E 環境互動")),
    ("M3", "＋季中輔助性狀", "依當季生長狀況，哪個材料較可能高產", has21("M3 +季中輔助性狀(表型體學)"))], [10, 28, 38, 24], num=["環境內 r（左圖／右圖）"])
p_f3 = f"""<section><h2>圖 3 的解讀</h2>
{guide(["先用<b>說明表 J</b> 確認要回答的問題，決定看左圖或右圖。", "再用<b>說明表 I</b> 確認目前時間點能使用的模型。", "用<b>說明表 K</b> 看每加入一種資料後 r 增加多少，判斷該資料是否值得收集。"])}
{i_i}{i_j}{i_k}<p class="sub"><b>環境內 r</b>：只在同一地點、同一年度內，比較預測與實測的一致程度，各環境計算後依資料量加權平均。肥沃地點的產量原本就高，若混在一起計算，只要猜對地點好壞 r 就會偏高，對選材料沒有幫助。2021 年的實測產量只用來驗證，沒有用於訓練。</p></section>"""

def read_cols(d, base):
    """目標環境三欄的說明"""
    return [("預測優勢", f"{n_env} 個目標環境平均，比{base}平均多幾 Mg/ha", "越高越好；負值代表低於平均"),
            ("跨環境標準差", "優勢在各環境之間的起伏", "越小越穩定"),
            ("最差環境優勢", "表現最差的那一個環境中的優勢", "正值代表每個環境都預期高於平均")] if has_env(d) else []


i_col8 = info("L", "表 8 各欄位的意思", ["欄位", "意思", "如何判斷"], [
    ("產量育種值", "遺傳潛力比基準多或少幾 Mg/ha", "越高越好"),
    ("含水量育種值", "收穫時比基準濕或乾幾個百分點", "越低越好，可節省烘乾成本"),
    ("散粉期育種值", "比基準晚或早幾天散粉", "負值為較早，依當地生長季判斷"),
    ("可靠度", "產量育種值有多少資料支持（0–1）", "越高越可信，但不是成功機率"),
    ("選拔指數", "多個性狀合計的總分，決定名次", "越高越好"),
    ("已試雜交種", "以此自交系為親本、實際在田間種過的雜交種數", "越多，資料越充足"),
    *read_cols(lines, "全部自交系")], [19, 47, 34], tight=True)
allf = f"{OUT}/ranking_lines_all.csv"; i_idx = ""
if os.path.exists(allf) and used and len(lines) >= 2:
    al = pd.read_csv(allf).set_index("parent1"); ex = lines.parent1.head(2)
    zs = {t: (al[f"{t}_g"] - al[f"{t}_g"].mean()) / al[f"{t}_g"].std() for _, t, _ in used}
    signed = lambda v: ("−" if v < 0 else "") + f"{abs(v):.2f}"
    calc = lambda x: " ＋ ".join(f"({w:g})×({zs[t][x]:.2f})".replace("-", "−") for w, t, _ in used)
    i_idx = info("M", "選拔指數計算範例（前兩名）", ["自交系", *[f"z({n})" for _, _, n in used], "計算", "選拔指數"],
                 [(x, *[signed(zs[t][x]) for _, t, _ in used], calc(x), signed(sum(w * zs[t][x] for w, t, _ in used))) for x in ex],
                 [24, *[36 / len(used) / 1.5] * len(used), 52 - 24 / len(used) * (len(used) - 1) / 2, 14], num=[f"z({n})" for _, _, n in used] + ["選拔指數"])
    i_idx += ('<p class="sub">各性狀單位不同，須先換算為 z（比全部自交系平均高或低幾個標準差）才能相加。權重的正負代表越高或越低越好，數字大小代表重要性，'
              '由育種人員依市場需求在網站上設定，不在 Excel 資料檔中填寫；Excel 只需提供性狀的實測值。</p>')
rel = lines.YLD_rel.iloc[0] if len(lines) else None
i_rel = info("N", "可靠度如何計算", ["項目", "說明"], [
    ("公式", "可靠度＝1 −（估計誤差的變異 ÷ 遺傳變異）"),
    *([("例子", f"第 1 名 {lines.parent1.iloc[0]}：估計誤差約占遺傳變異的 {1 - rel:.2f}，可靠度＝1 − {1 - rel:.2f}＝{rel:.2f}")] if rel is not None and not pd.isna(rel) else []),
    ("提高的因素", "遺傳率較高、本身的雜交種有田間資料、親緣相近的材料也有田間資料"),
    ("與 r 的差別", "可靠度是模型自行估計的把握；r 是與實測比較的結果。判斷模型準不準，請看 r"),
    ("注意", "取該自交系各雜交種中最高的可靠度，數值可能略為偏高")], [18, 82], tight=True)
p_line = f"""<section><h2>表 8 的解讀</h2>
{guide(["用<b>說明表 L</b> 確認欄位的好壞方向；含水量是越低越好。", "比較前幾名時，用<b>說明表 M</b> 看高分來自哪個性狀。" if i_idx else "", "<b>已試雜交種</b>為真實田間試驗；" + ("<b>右側三欄</b>為電腦配對的預測，沒有實際種植。" if has_env(lines) else "其餘為模型估計。")])}
{i_col8}{i_idx}{i_rel}</section>"""
i_col9 = info("O", "表 9 各欄位的意思", ["欄位", "意思", "如何判斷"], [
    ("預測優勢", f"{n_env} 個目標環境平均，比該環境所有雜交種平均多幾 Mg/ha", "越高越好"),
    ("跨環境標準差", "優勢在各環境之間的起伏", "越小越穩定"),
    ("最差環境優勢", "表現最差的那一個環境中的優勢", "正值較安全；負值代表在該環境低於平均"),
    ("實測 BLUE", "實際種植並扣除環境影響後的平均產量", "與預測優勢都高時最有把握"),
    ("可靠度", "估計有多少資料支持（0–1）", "越高越可信，但不是成功機率")], [19, 49, 32], tight=True)
gb = m_yld.r_within_tester.get("GBLUP")
i_acc = info("P", "三份名單的依據與可信度", ["名單", "本身有無田間資料", "決定名次的方式", "目標環境預測", "相關驗證準確度 r（產量）"], [
    ("表 8 自交系", "有（其雜交種）", "GBLUP 選拔指數", "參考欄" if has_env(lines) else "無", f"同測交種內 {gb:.2f}" if gb is not None else "—"),
    ("表 9 雜交種", "有", "M2 預測優勢", "決定名次", f"環境內 {f2(cv1, 'M2 +G×E 環境互動')}；新年度 {f2(gx21, 'M2 +G×E 環境互動')}"),
    ("表 10 新組合", "沒有，只由親本推算", "GBLUP 選拔指數", "參考欄" if has_env(combos) else "無",
     (f"同測交種內 {gb:.2f}；" if gb is not None else "") + f"參考欄：環境內 {f2(cv1, 'M2 +G×E 環境互動')}")], [16, 20, 20, 15, 29], tight=True) if len(combos) else ""


html = f"""<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><title>數位育種預測分析報告 {escape(PRID)}</title><style>{CSS}</style></head><body>
<h1>數位育種預測分析報告</h1>
<p class="sub">產出時間 {datetime.now(TW):%Y-%m-%d %H:%M}（台灣時間）　｜　由 Google Cloud Run Job 自動執行</p>
{g_sum}{scale}{t_gwas}{t_gp}{t_gxe}{t_rank}
<section><h2>名詞解釋</h2>{g_terms}{t_terms}</section>
{p_basic}
<section><h2>圖 1　全基因組關聯分析（GWAS）</h2>{g_f1}{figure("fig1_gwas_manhattan", "三個性狀的 GWAS Manhattan 圖")}
<p class="sub">每一點為一個 SNP；紅色虛線為 Bonferroni 顯著門檻。標註為訊號最強的 3 個區段：附近有已知基因時標基因名稱，否則標染色體位置。深淺藍色只用來區分相鄰染色體。LOCO 混合模型；{ing['markers_full']:,} 個 SNP × {max(s['n'] for s in gw.values()):,} 個雜交種，只畫 P &lt; 0.01 的點。</p></section>
{p_f1}
<section><h2>圖 2　基因組預測準確度</h2>{g_f2}{figure("fig2_gp_accuracy", "各性狀與模型的預測準確度長條圖")}
<p class="sub">以自交系分組的 5 折交叉驗證，模擬預測從未試驗過的新自交系。「測交種平均」為只用測交種平均值的基準模型，無法區分同測交種內的品系，因此只列在表中。</p>{t1}</section>
{p_f2}
<section><h2>圖 3　基因型×環境交互作用（G×E）模型比較</h2>{g_f3}{figure("fig3_gxe_models", "G×E 模型準確度比較長條圖")}
<p class="sub">M0–M3 為脊迴歸，逐步加入各層資料；橘色加入季中輔助性狀（株高、穗位高、開花天數、株數）。<b>使用限制：</b>(1) 藍色模型的環境資料包含當季實際天氣，播種前使用時須改用歷年平均或天氣預報，準確度可能較低。(2) 右圖的 {gxm['forward_test_records']:,} 筆測試資料中，只有 {gxm['forward_new_line_records']:,} 筆來自訓練資料沒有的新自交系，因此不能代表「新材料種在新環境」的準確度。</p>{t2}</section>
{p_f3}
<section><h2>表 8　建議優先試驗的自交系（前 {len(lines)} 名）</h2>{g_line}{sel_line}{t_line}
<p class="sub">育種值為相對值，單位：產量 Mg/ha、含水量 %、散粉期為天數。名次為全部自交系的排序，散粉期過晚者不列出，因此名次可能跳號。</p>{line_note}</section>
{p_line}
<section><h2>表 9　目標環境預測表現最佳的雜交種（前 {len(hyb)} 名）</h2>{g_hyb}{t_hyb}{i_col9}</section>
{s_combo.replace("__ACC__", i_acc)}</body></html>"""
HTML(string=html, base_url=f"{OUT}/").write_pdf(f"{OUT}/report.pdf", pdf_tags=True)
print("report done", os.path.getsize(f"{OUT}/report.pdf"), flush=True)
