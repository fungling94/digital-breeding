"""步驟 8（雲端版）：產生 PDF 分析報告（封面摘要、名詞解釋、三張報告圖、三張排名表）。

用法：python3 report_pdf.py <輸出資料夾> <pipeline_run_id>
"""
import json, logging, os, sys, textwrap
from datetime import datetime, timezone, timedelta
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import matplotlib.image as mpimg

logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
plt.rcParams.update({"font.family": "WenQuanYi Zen Hei", "axes.unicode_minus": False})
OUT, PRID = sys.argv[1], sys.argv[2]
INK, INK2, BLUE = "#191919", "#666666", "#257de0"
A4 = (8.27, 11.69)
TW = timezone(timedelta(hours=8))
J = lambda f: json.load(open(f"{OUT}/{f}"))


def page(pdf, title, sub=None):
    fig = plt.figure(figsize=A4)
    fig.text(0.07, 0.95, title, fontsize=17, color=INK, weight="bold")
    if sub:
        fig.text(0.07, 0.925, sub, fontsize=9.5, color=INK2)
    fig.text(0.07, 0.025, f"示範資料：美國玉米 Genomes to Fields（G2F）公開資料　｜　執行編號 {PRID}", fontsize=7.5, color=INK2)
    fig.text(0.93, 0.025, str(pdf.get_pagecount() + 1), fontsize=7.5, color=INK2, ha="right")
    return fig


def para(fig, y, text, size=10, width=46, color=INK, gap=1.55):
    for line in sum((textwrap.wrap(t, width) or [""] for t in text.split("\n")), []):
        fig.text(0.07, y, line, fontsize=size, color=color)
        y -= size * gap / 11.69 / 72
    return y


def table(fig, rect, df, col_w=None, size=7.5):
    ax = fig.add_axes(rect); ax.axis("off")
    t = ax.table(cellText=df.values, colLabels=df.columns, loc="upper center", cellLoc="center", colWidths=col_w)
    t.auto_set_font_size(False); t.set_fontsize(size); t.scale(1, 1.32)
    for (r, c), cell in t.get_celld().items():
        cell.set_edgecolor("#dddddd")
        if r == 0:
            cell.set_facecolor("#eef4fc"); cell.set_text_props(weight="bold", color=INK)


ing = J("ingest_summary.json"); gw = J("gwas_summary.json"); gxm = J("gxe_meta.json"); rk = J("ranking_meta.json")
gp = pd.read_csv(f"{OUT}/gp_cv_summary.csv"); gx = pd.read_csv(f"{OUT}/gxe_cv_summary.csv")
newcv = gp[gp.scheme.str.startswith("新")]
def r_of(trait, model):
    v = newcv[(newcv.trait == trait) & (newcv.model == model)].r_within_tester
    return float(v.iloc[0]) if len(v) else float("nan")
best_gp = newcv[newcv.trait == "YLD"].sort_values("r_within_tester", ascending=False).iloc[0]
cv1 = gx[gx.scheme.str.startswith("CV1")].set_index("model").r_within_env
lines = pd.read_csv(f"{OUT}/ranking_lines_top30.csv")
hyb = pd.read_csv(f"{OUT}/ranking_hybrids_top30.csv").rename(columns={"Unnamed: 0": "germplasm_id"})
combo_f = f"{OUT}/ranking_untested_combos_top30.csv"
combos = pd.read_csv(combo_f) if os.path.exists(combo_f) else None

with PdfPages(f"{OUT}/report.pdf") as pdf:
    # ---- 1 封面與摘要 ----
    fig = page(pdf, "數位育種預測分析報告",
               f"產出時間 {datetime.now(TW):%Y-%m-%d %H:%M}（台灣時間）　｜　由 Google Cloud Run Job 自動執行")
    y = 0.87
    y = para(fig, y, "本次分析資料規模", 12.5, color=BLUE)
    y = para(fig, y - 0.005,
             f"雜交種 {ing['germplasm_hybrids']:,} 個（具基因型 {ing['hybrids_with_genotype']:,} 個）；試驗環境 {ing['studies']} 個；"
             f"小區 {ing['observation_units']:,} 個；表型觀測值 {ing['observations']:,} 筆；"
             f"自交系高密度 SNP 標記 {ing['markers_full']:,} 個（預測模型用 LD 修剪後 {ing['markers_pruned']:,} 個）；"
             f"環境共變量 {ing['env_covariates']} 項。")
    y = para(fig, y - 0.02, "主要結果", 12.5, color=BLUE)
    items = []
    for t, s in gw.items():
        genes = [r["known_gene_nearby"].split("（")[0] for r in s["top_regions"][:5] if r.get("known_gene_nearby")]
        items.append(f"・GWAS {s['trait']}（{t}）：SNP 遺傳率 {s['h2_snp']:.2f}，候選區段 {s['n_regions']} 個"
                     + (f"；鄰近已知基因：{'、'.join(dict.fromkeys(genes))}" if genes else "") + "。")
    items.append(f"・基因組預測（新自交系分組交叉驗證，同測交種內 Pearson r）：籽粒產量 GBLUP {r_of('YLD','GBLUP'):.2f}、"
                 f"散粉期 {r_of('DTA','GBLUP'):.2f}、株高 {r_of('PH','GBLUP'):.2f}；產量最佳模型為 {best_gp.model}（{best_gp.r_within_tester:.2f}）。")
    if len(cv1):
        m2 = cv1.get("M2 +G×E 環境互動", np.nan); m3 = cv1.get("M3 +季中輔助性狀(表型體學)", np.nan)
        items.append(f"・G×E 模型（新自交系 × 已試驗環境，環境內 Pearson r）：基因型＋環境互動 {m2:.2f}；"
                     f"再加入季中輔助性狀 {m3:.2f}。")
    items.append(f"・候選排名：自交系 {rk['n_lines']} 個（開花期符合限制 {rk['n_lines_flowering_ok']} 個）；"
                 f"目標環境 {len(rk['target_envs_2021'])} 個；詳見第 7–9 頁排名表。")
    for it in items:
        y = para(fig, y - 0.004, it, 10, width=44)
    y = para(fig, y - 0.02, "如何閱讀本報告", 12.5, color=BLUE)
    para(fig, y - 0.005, "第 2 頁為名詞解釋；第 3–5 頁為報告圖與說明；第 6 頁為模型準確度表；第 7–9 頁為建議優先試驗的"
                        "自交系、雜交種與從未配過的新組合。排名為模型預測，建議以田間試驗驗證前幾名候選。", 10, width=44)
    pdf.savefig(fig); plt.close(fig)

    # ---- 2 名詞解釋 ----
    fig = page(pdf, "名詞解釋")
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
             ("交叉驗證", "把資料分成數份，輪流留一份不參與訓練當作考題，以估計模型對新品系的真實準確度。"),
             ("選拔指數", "多性狀綜合分數＝標準化產量 - 0.5 × 標準化收穫含水量，並限制散粉期不晚於族群中位數 2 天以上。"),
             ("可靠度", "育種值估計的可信程度（0–1），田間資料與親緣資訊越多越高。")]
    y = 0.89
    for k, v in terms:
        fig.text(0.07, y, k, fontsize=10.5, color=BLUE, weight="bold")
        y = para(fig, y - 0.02, v, 9.5, width=48, color=INK) - 0.012
    pdf.savefig(fig); plt.close(fig)

    # ---- 3–5 報告圖 ----
    figs = [("fig1_gwas_manhattan.png", "圖 1　全基因組關聯分析（GWAS）",
             "每一點為一個 SNP，橫軸為染色體位置，縱軸越高代表與性狀關聯越強。紅色虛線為 Bonferroni 顯著門檻。"
             "標註文字為候選區段附近的已知基因（若有）。"),
            ("fig2_gp_accuracy.png", "圖 2　基因組預測準確度",
             "以自交系分組的 5 折交叉驗證，模擬預測從未試驗過的新自交系。長條為同一測交種內預測值與 BLUE 的 Pearson r。"),
            ("fig3_gxe_models.png", "圖 3　基因型×環境交互作用（G×E）模型比較",
             "左：新自交系在已試驗環境；右：以前幾年資料預測新年度、新環境。橘色為加入季中輔助性狀（表型體學）的模型。")]
    for f, title, note in figs:
        p = f"{OUT}/figs/{f}"
        if not os.path.exists(p):
            continue
        fig = page(pdf, title)
        img = mpimg.imread(p); h, w = img.shape[:2]
        ax_w = 0.86; ax_h = min(ax_w * h / w * A4[0] / A4[1], 0.62)
        ax = fig.add_axes([0.07, 0.9 - ax_h, ax_w, ax_h]); ax.imshow(img); ax.axis("off")
        para(fig, 0.86 - ax_h, "說明：" + note, 10, width=46)
        pdf.savefig(fig); plt.close(fig)

    # ---- 6 模型準確度表 ----
    fig = page(pdf, "表 1　模型準確度", "基因組預測：新自交系分組交叉驗證；G×E：環境內產量預測準確度")
    t1 = newcv[["性狀", "model", "r_within_tester", "r_overall", "rmse"]].copy()
    t1.columns = ["性狀", "模型", "同測交種內 r", "整體 r", "RMSE"]
    table(fig, [0.07, 0.48, 0.86, 0.42], t1.round(3))
    t2 = gx[["scheme", "model", "r_within_env", "rmse"]].copy(); t2.columns = ["驗證方式", "模型", "環境內 r", "RMSE"]
    table(fig, [0.07, 0.07, 0.86, 0.36], t2.round(3), col_w=[0.38, 0.38, 0.12, 0.12], size=7)
    pdf.savefig(fig); plt.close(fig)

    # ---- 7 自交系排名 ----
    fig = page(pdf, "表 2　建議優先試驗的自交系（前 25 名）",
               "選拔指數＝z(產量育種值) - 0.5·z(含水量育種值)；已排除開花過晚者。育種值為相對值（Mg/ha、%、天）。")
    d = lines.head(25)
    t = pd.DataFrame({"名次": d["rank"], "自交系": d.parent1, "產量育種值": d.YLD_g.round(3), "含水量育種值": d.MOI_g.round(2),
                      "散粉期育種值": d.DTA_g.round(2), "可靠度": d.YLD_rel.round(2), "選拔指數": d["index"].round(2),
                      "已試雜交種數": d.n_hybrids})
    table(fig, [0.07, 0.08, 0.86, 0.82], t, col_w=[0.07, 0.22, 0.12, 0.12, 0.12, 0.09, 0.11, 0.12])
    pdf.savefig(fig); plt.close(fig)

    # ---- 8 雜交種排名 ----
    fig = page(pdf, "表 3　目標環境預測表現最佳的雜交種（前 25 名）",
               "預測優勢＝比該環境所有雜交種平均多幾 Mg/ha（各目標環境平均）；跨環境標準差越小越穩定。")
    d = hyb.head(25)
    t = pd.DataFrame({"名次": d["rank"], "雜交種": d.germplasm_id, "預測優勢": d.pred_adv_vs_env_mean_2021.round(3),
                      "跨環境標準差": d.pred_sd_across_envs.round(3), "最差環境優勢": d.pred_worst_env_adv.round(3),
                      "實測 BLUE": d.YLD_blue_observed.round(2), "可靠度": d.YLD_rel.round(2)})
    table(fig, [0.07, 0.08, 0.86, 0.82], t, col_w=[0.07, 0.31, 0.11, 0.13, 0.13, 0.12, 0.10], size=7)
    pdf.savefig(fig); plt.close(fig)

    # ---- 9 新組合 ----
    if combos is not None and len(combos):
        fig = page(pdf, "表 4　從未配過、最值得嘗試的新組合（前 25 名）",
                   "以親本基因型合成雜交種基因型後預測；只在同一家系曾配過的測交種中尋找，避免跨雜種優勢群外推。")
        d = combos.head(25)
        t = pd.DataFrame({"自交系": d.parent1, "測交種": d.tester, "預測產量": d.YLD_pred.round(2),
                          "預測含水量": d.MOI_pred.round(2), "預測散粉期": d.DTA_pred.round(1), "選拔指數": d["index"].round(2)})
        table(fig, [0.07, 0.08, 0.86, 0.82], t, col_w=[0.28, 0.14, 0.14, 0.14, 0.14, 0.14])
        pdf.savefig(fig); plt.close(fig)
print("report done", os.path.getsize(f"{OUT}/report.pdf"), flush=True)
