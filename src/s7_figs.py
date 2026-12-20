"""步驟 7：報告用圖（Manhattan、交叉驗證準確度、G×E 模型比較）"""
import sys, json, os, logging
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
plt.rcParams.update({"font.family": "WenQuanYi Zen Hei", "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#666666", "axes.labelcolor": "#191919", "xtick.color": "#666666",
                     "ytick.color": "#666666", "axes.titlecolor": "#191919"})
OUT = sys.argv[1]
INK2 = "#666666"; BLUE = "#257de0"; BLUE_L = "#84b9f3"; ORANGE = "#f47230"; AQUA = "#00b894"
summ = json.load(open(f"{OUT}/gwas_summary.json"))
mk = pd.read_csv(f"{OUT}/hd_markers_full.csv")
chr_len = mk.groupby("chrom").pos.max()
offs = (chr_len + 5e6).cumsum().shift(fill_value=0)
names = {"DTA": "散粉天數", "YLD": "產量", "PH": "株高"}

fig, axes = plt.subplots(3, 1, figsize=(13, 9.5), sharex=True)
for ax, t in zip(axes, ["DTA", "YLD", "PH"]):
    d = pd.read_csv(f"{OUT}/gwas_{t}_p01.csv")
    for c in range(1, 11):
        e = d[d.chrom == c]
        ax.scatter(e.pos + offs[c], -np.log10(e.p_raw), s=5, color=BLUE if c % 2 else BLUE_L, linewidths=0, rasterized=True)
    m = len(mk)
    ax.axhline(-np.log10(0.05 / m), color="#dc3c3d", lw=1, ls="--")
    s = summ[t]
    for k, r in enumerate(s["top_regions"][:3]):
        lab = r["known_gene_nearby"].split("（")[0] if r["known_gene_nearby"] else f"chr{r['chrom']}:{r['lead_pos']/1e6:.1f} Mb"
        ax.annotate(lab, (r["lead_pos"] + offs[r["chrom"]], -np.log10(r["p_loco"])), xytext=(6, 2 - 12 * k if t == "YLD" else 2), textcoords="offset points",
                    fontsize=9, color="#191919")
    ax.set_ylabel("-log10(P)")
    ax.set_ylim(2, None)
    ax.set_title(f"{names[t]}：SNP 遺傳率 {s['h2_snp']:.2f}，FDR 1% 下 {s['n_regions']} 個候選區段", loc="left", fontsize=11)
axes[-1].set_xticks([offs[c] + chr_len[c] / 2 for c in range(1, 11)], [str(c) for c in range(1, 11)])
axes[-1].set_xlabel("染色體（B73 v5 座標）")
fig.text(0.01, 0.005, f"LOCO 混合模型 GWAS；{len(mk):,} 個 SNP × 2,403 個雜交種；只畫 P<0.01 的點。紅虛線：Bonferroni 0.05。資料：G2F 2018–2021。",
         color=INK2, fontsize=9)
fig.tight_layout(rect=(0, 0.02, 1, 1)); fig.savefig(f"{OUT}/figs/fig1_gwas_manhattan.png", dpi=140)

# 交叉驗證：各性狀 × 模型（新自交系分組 CV，環境內測交種內 r）
cv = pd.read_csv(f"{OUT}/gp_cv_summary.csv")
g = cv[cv.scheme.str.startswith("新")]
order_m = ["GBLUP", "rrBLUP", "RKHS", "隨機森林", "LightGBM"]
order_m = [m for m in order_m if m in set(g.model)]
traits = ["YLD", "DTA", "PH", "MOI"]; tnames = ["產量", "散粉天數", "株高", "收穫含水量"]
fig, ax = plt.subplots(figsize=(10, 4.2))
cols = [BLUE, BLUE_L, AQUA, "#6a4ce2", "#f2a600"]
w = 0.8 / len(order_m)
for i, m in enumerate(order_m):
    v = [g[(g.trait == t) & (g.model == m)].r_within_tester.mean() for t in traits]
    xs = np.arange(len(traits)) + (i - (len(order_m) - 1) / 2) * w
    ax.bar(xs, v, width=w - 0.02, color=cols[i % len(cols)], label=m)
    for x, val in zip(xs, v): ax.text(x, max(val, 0) + 0.01, f"{val:.2f}", ha="center", fontsize=7.5, color=INK2)
ax.set_xticks(range(len(traits)), tnames); ax.axhline(0, color=INK2, lw=0.8)
ax.set_ylabel("預測準確度（同測交種內 Pearson r）")
ax.legend(ncol=len(order_m), frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.13), fontsize=9)
fig.text(0.01, 0.01, "5-fold 交叉驗證，以自交系（parent1）分組 → 模擬預測從未試驗過的新自交系。只用測交種平均的基準模型在同測交種內無法區分（r≈0），未畫出。", color=INK2, fontsize=9)
fig.tight_layout(rect=(0, 0.04, 1, 1)); fig.savefig(f"{OUT}/figs/fig2_gp_accuracy.png", dpi=140)

# G×E 模型比較
gx = pd.read_csv(f"{OUT}/gxe_cv_summary.csv")
fig, axes = plt.subplots(1, 2, figsize=(12, 4.2), sharey=True)
for ax, sch in zip(axes, gx.scheme.unique()):
    e = gx[gx.scheme == sch]
    c = [ORANGE if ("+輔助" in m or "季中" in m) else BLUE for m in e.model]
    ax.barh(range(len(e)), e.r_within_env, color=c)
    for i, v in enumerate(e.r_within_env): ax.text(max(v, 0) + 0.005, i, f"{v:.2f}", va="center", fontsize=9, color=INK2)
    ax.set_yticks(range(len(e)), e.model); ax.invert_yaxis(); ax.set_title(sch, loc="left", fontsize=11)
    ax.set_xlabel("環境內產量預測準確度（Pearson r）")
fig.text(0.01, 0.01, "藍：只用基因型＋環境資料；橘：再加入季中量測的輔助性狀（株高、穗位高、開花天數、株數，模擬表型體學）。M0–M3 為脊迴歸，逐步加入各層資料。", color=INK2, fontsize=9)
fig.tight_layout(rect=(0, 0.04, 1, 1)); fig.savefig(f"{OUT}/figs/fig3_gxe_models.png", dpi=140)
print("figs done")
