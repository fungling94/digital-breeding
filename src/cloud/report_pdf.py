"""步驟 8（雲端版）：產生 PDF 分析報告（摘要表、名詞解釋表、三張報告圖與準確度表、三張排名表）。

以 HTML 排版後用 WeasyPrint 轉成 PDF：表格是真正的文字（中文可選取、複製到 Excel），圖為向量 SVG，放大不模糊。

用法：python3 report_pdf.py <輸出資料夾> <pipeline_run_id>
"""
import json, os, re, sys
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
rank_rows = [("自交系", f"{rk['n_lines']:,} 個（散粉期符合限制 {rk['n_lines_flowering_ok']:,} 個）{env_note(lines)}", f"表 8，前 {len(lines)} 名"),
             ("雜交種", f"在 {len(rk['target_envs_2021'])} 個目標環境預測", f"表 9，前 {len(hyb)} 名")]
if len(combos): rank_rows.append(("從未配過的新組合", f"兩個自交系親本的基因型合成後預測{env_note(combos)}", f"表 10，前 {len(combos)} 名"))
t_rank = table(pd.DataFrame(rank_rows, columns=["候選類型", "評估範圍", "排名結果"]), "表 5　候選排名", key=["候選類型"], widths=[22, 58, 20], tight=True)

# ---- 名詞解釋 ----
terms = [("基因型", "每個品系在 DNA 標記（SNP）上的組成；本報告以 0／1／2 表示非參考對偶基因劑量。"),
         ("表型", "田間實際量測的性狀，如籽粒產量（YLD，Mg/ha）、散粉期（DTA，播種至散粉天數）、株高（PH，cm）、收穫籽粒含水量（MOI，%）。"),
         ("表型體學", "以高通量方式量測的大量表型；本示範以季中性狀（株高、穗位高、開花期、株數）作為輔助性狀。"),
         ("環境共變量", "描述試驗環境的數值，例如生育期氣象、土壤磷鉀含量。"),
         ("BLUE", "最佳線性無偏估計：扣除環境效應後，各雜交種的平均表現。"),
         ("GWAS", "全基因組關聯分析：逐一檢定每個 SNP 與性狀的關聯，找出關鍵基因區段。"),
         ("SNP 遺傳率", "性狀變異中可由全基因組標記解釋的比例，越高代表越能以基因型預測。"),
         ("GBLUP／RKHS", "兩種基因組預測模型：以基因體親緣關係預測未經田間測試品系的表現。"),
         ("G×E", "基因型×環境交互作用：同一品種在不同地點的表現排名可能不同。"),
         ("預測準確度（Pearson r）", "預測值與實測值的相關係數，越接近 1 越準；育種上看同一測交種或同一地點內的排名是否正確。"),
         ("RMSE", "均方根誤差：預測值與實測值的平均差距，單位與性狀相同，越小越準。"),
         ("交叉驗證", "把資料分成數份，輪流留一份不參與訓練當作考題，以估計模型對新品系的真實準確度。"),
         ("測交種", "與自交系雜交、用來評估自交系配合表現的固定親本；本示範的測交種本身也是自交系。"),
         ("選拔指數", "多性狀綜合分數＝標準化產量 - 0.5 × 標準化收穫含水量，並限制散粉期不晚於族群中位數 2 天以上。"),
         ("可靠度", "育種值估計的可信程度（0–1），田間資料與親緣資訊越多越高。")]
t_terms = table(pd.DataFrame(terms, columns=["名詞", "說明"]), key=["名詞"], widths=[29, 71])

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
              fmt={"預測優勢": 3, "跨環境標準差": 3, "最差環境優勢": 3, "實測 BLUE": 2, "可靠度": 2}, num=["名次"], key=["雜交種"])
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
<p class="sub">兩個親本都是自交系：「自交系」為待評估的親本，「測交種」為固定搭配的自交系親本。以兩者的基因型合成雜交種基因型後預測；只在同一家系曾配過的測交種中尋找，避免跨雜種優勢群外推。單位：產量 Mg/ha、含水量 %、散粉期為天數。</p>{note}</section>"""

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
                  ["看<b>產量育種值</b>與<b>含水量育種值</b>，確認高分來自高產或低含水量。", "兩個自交系差不多時，選<b>可靠度</b>高的。"]),
               "選拔指數是產量與含水量合計的總分；產量越高、含水量越低，分數越高。散粉期育種值為負代表較早開花。")
g_hyb = guide(["先用<b>預測優勢</b>選出前 10 名左右。",
               "看<b>最差環境優勢</b>，正值代表在每個目標環境都預期高於平均。",
               "看<b>跨環境標準差</b>，數值小的適合廣泛推廣，數值大的只適合特定地點。",
               "以<b>實測 BLUE</b> 佐證，預測與實測都高的優先。"],
              "名次相近的雜交種差距很小，不必計較前後"
              + (f"；此模型對新自交系的環境內準確度 r 為 {m2:.2f}，適合用來縮小試驗名單。" if m2 is not None else "。"))

html = f"""<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><title>數位育種預測分析報告 {escape(PRID)}</title><style>{CSS}</style></head><body>
<h1>數位育種預測分析報告</h1>
<p class="sub">產出時間 {datetime.now(TW):%Y-%m-%d %H:%M}（台灣時間）　｜　由 Google Cloud Run Job 自動執行</p>
{g_sum}{scale}{t_gwas}{t_gp}{t_gxe}{t_rank}
<section><h2>名詞解釋</h2>{g_terms}{t_terms}</section>
<section><h2>圖 1　全基因組關聯分析（GWAS）</h2>{g_f1}{figure("fig1_gwas_manhattan", "三個性狀的 GWAS Manhattan 圖")}
<p class="sub">每一點為一個 SNP；紅色虛線為 Bonferroni 顯著門檻。標註為訊號最強的 3 個區段：附近有已知基因時標基因名稱，否則標染色體位置。深淺藍色只用來區分相鄰染色體。LOCO 混合模型；{ing['markers_full']:,} 個 SNP × {max(s['n'] for s in gw.values()):,} 個雜交種，只畫 P &lt; 0.01 的點。</p></section>
<section><h2>圖 2　基因組預測準確度</h2>{g_f2}{figure("fig2_gp_accuracy", "各性狀與模型的預測準確度長條圖")}
<p class="sub">以自交系分組的 5 折交叉驗證，模擬預測從未試驗過的新自交系。「測交種平均」為只用測交種平均值的基準模型，無法區分同測交種內的品系，因此只列在表中。</p>{t1}</section>
<section><h2>圖 3　基因型×環境交互作用（G×E）模型比較</h2>{g_f3}{figure("fig3_gxe_models", "G×E 模型準確度比較長條圖")}
<p class="sub">M0–M3 為脊迴歸，逐步加入各層資料；橘色加入季中輔助性狀（株高、穗位高、開花天數、株數）。<b>使用限制：</b>(1) 藍色模型的環境資料包含當季實際天氣，播種前使用時須改用歷年平均或天氣預報，準確度可能較低。(2) 右圖的 {gxm['forward_test_records']:,} 筆測試資料中，只有 {gxm['forward_new_line_records']:,} 筆來自訓練資料沒有的新自交系，因此不能代表「新材料種在新環境」的準確度。</p>{t2}</section>
<section><h2>表 8　建議優先試驗的自交系（前 {len(lines)} 名）</h2>{g_line}{t_line}
<p class="sub">選拔指數＝z(產量育種值) - 0.5·z(含水量育種值)。育種值為相對值，單位：產量 Mg/ha、含水量 %、散粉期為天數。名次為全部自交系的排序，散粉期過晚者不列出，因此名次可能跳號。</p>{line_note}</section>
<section><h2>表 9　目標環境預測表現最佳的雜交種（前 {len(hyb)} 名）</h2>{g_hyb}{t_hyb}
<p class="sub">預測優勢＝比該環境所有雜交種平均多幾 Mg/ha（{len(rk['target_envs_2021'])} 個目標環境平均）；最差環境優勢＝表現最差的環境中的優勢。</p></section>
{s_combo}</body></html>"""
HTML(string=html, base_url=f"{OUT}/").write_pdf(f"{OUT}/report.pdf", pdf_tags=True)
print("report done", os.path.getsize(f"{OUT}/report.pdf"), flush=True)
