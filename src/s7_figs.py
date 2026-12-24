"""步驟 7：報告用圖（Manhattan、交叉驗證準確度、G×E 模型比較）

每張圖輸出兩種格式：
  figs/<名稱>.svg  向量圖，放進 PDF 報告，放大不模糊、圖上文字可選取（Manhattan 的散點為 400 dpi 點陣，避免數萬個向量點拖慢開檔）
  figs/<名稱>.png  300 dpi，供網頁下載
圖寬＝A4 內文寬度（180 mm），報告以 1:1 放入，字級即為實際印出的大小。
"""
import sys, json, logging
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
plt.rcParams.update({"font.family": ["Noto Sans CJK TC", "Noto Sans CJK JP", "WenQuanYi Zen Hei"], "font.size": 8.5,
                     "axes.titlesize": 9.5, "axes.titleweight": "bold", "axes.labelsize": 8.5, "legend.fontsize": 8.5,
                     "xtick.labelsize": 8.5, "ytick.labelsize": 8.5, "axes.unicode_minus": False, "svg.fonttype": "none",
                     "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#666666",
                     "axes.labelcolor": "#191919", "xtick.color": "#444444", "ytick.color": "#444444", "axes.titlecolor": "#191919"})
OUT = sys.argv[1]
W = 180 / 25.4  # 圖寬（英吋）
INK = "#191919"; INK2 = "#444444"; BLUE = "#257de0"; BLUE_L = "#84b9f3"; ORANGE = "#f47230"; AQUA = "#00b894"; RED = "#dc3c3d"


def save(fig, name):
    fig.savefig(f"{OUT}/figs/{name}.svg", dpi=400)
    fig.savefig(f"{OUT}/figs/{name}.png", dpi=300)
    plt.close(fig)


# ---------- 圖 1 Manhattan ----------
summ = json.load(open(f"{OUT}/gwas_summary.json"))
mk = pd.read_csv(f"{OUT}/hd_markers_full.csv")
chr_len = mk.groupby("chrom").pos.max()
offs = (chr_len + 5e6).cumsum().shift(fill_value=0)
total = offs.iloc[-1] + chr_len.iloc[-1]
names = {"DTA": "散粉天數", "YLD": "產量", "PH": "株高"}

fig, axes = plt.subplots(3, 1, figsize=(W, 7.2), sharex=True)
for ax, t in zip(axes, names):
    d = pd.read_csv(f"{OUT}/gwas_{t}_p01.csv")
    for c in chr_len.index:
        e = d[d.chrom == c]
        ax.scatter(e.pos + offs[c], -np.log10(e.p_raw), s=4, color=BLUE if c % 2 else BLUE_L, linewidths=0, rasterized=True)
    bonf = -np.log10(0.05 / len(mk))
    line = ax.axhline(bonf, color=RED, lw=1, ls="--", label="Bonferroni 0.05 顯著門檻")
    s = summ[t]
    top = -np.log10(min([r["p_loco"] for r in s["top_regions"]] + [0.05 / len(mk)]))
    ax.set_ylim(2, top + (top - 2) * 0.12)
    ax.set_xlim(-0.01 * total, 1.01 * total)
    placed = []  # 已放的標註（x, y），太近時往上錯開
    for r in s["top_regions"][:3]:
        lab = r["known_gene_nearby"].split("（")[0] if r["known_gene_nearby"] else f"chr{r['chrom']}:{r['lead_pos'] / 1e6:.1f} Mb"
        x, y = r["lead_pos"] + offs[r["chrom"]], -np.log10(r["p_loco"])
        left = x > 0.82 * total  # 靠右邊界時標在點的左側，避免超出圖框
        ty = y
        while any(abs(x - px) < 0.2 * total and abs(ty - py) < (top - 2) * 0.09 for px, py in placed):
            ty -= (top - 2) * 0.03
        placed.append((x, ty))
        ax.annotate(lab, (x, y), xytext=(x + (-1 if left else 1) * 0.008 * total, ty), textcoords="data", va="center",
                    ha="right" if left else "left", fontsize=8.5, color=INK,
                    bbox=dict(boxstyle="square,pad=0.1", fc="white", ec="none", alpha=0.8))
    ax.set_ylabel("-log10(P)")
    ax.set_title(f"{names[t]}（{t}）：SNP 遺傳率 {s['h2_snp']:.2f}，FDR 1% 下 {s['n_regions']} 個候選區段", loc="left")
axes[0].legend(handles=[line], frameon=False, loc="lower right", bbox_to_anchor=(1, 0.99), borderaxespad=0)
axes[-1].set_xticks([offs[c] + chr_len[c] / 2 for c in chr_len.index], [str(c) for c in chr_len.index])
axes[-1].set_xlabel("染色體（B73 v5 座標）")
fig.tight_layout(h_pad=1.2); save(fig, "fig1_gwas_manhattan")

# ---------- 圖 2 交叉驗證：各性狀 × 模型（新自交系分組 CV，同測交種內 r） ----------
cv = pd.read_csv(f"{OUT}/gp_cv_summary.csv")
g = cv[cv.scheme.str.startswith("新")]
order_m = [m for m in ["GBLUP", "rrBLUP", "RKHS", "隨機森林", "LightGBM"] if m in set(g.model)]
traits = ["YLD", "DTA", "PH", "MOI"]; tnames = ["產量", "散粉天數", "株高", "收穫含水量"]
fig, ax = plt.subplots(figsize=(W, 2.35))
cols = [BLUE, BLUE_L, AQUA, "#6a4ce2", "#f2a600"]
w = 0.84 / len(order_m)
for i, m in enumerate(order_m):
    v = [g[(g.trait == t) & (g.model == m)].r_within_tester.mean() for t in traits]
    xs = np.arange(len(traits)) + (i - (len(order_m) - 1) / 2) * w
    ax.bar(xs, v, width=w - 0.02, color=cols[i % len(cols)], label=m)
    for x, val in zip(xs, v): ax.text(x, max(val, 0) + 0.01, f"{val:.2f}", ha="center", fontsize=8, color=INK2)
ax.set_xticks(range(len(traits)), tnames); ax.axhline(0, color=INK2, lw=0.8)
ax.set_ylabel("預測準確度（Pearson r）")
ax.legend(ncol=len(order_m), frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0))
fig.tight_layout(); save(fig, "fig2_gp_accuracy")

# ---------- 圖 3 G×E 模型比較 ----------
gx = pd.read_csv(f"{OUT}/gxe_cv_summary.csv")
fig, axes = plt.subplots(1, 2, figsize=(W, 2.9), sharey=True)
for ax, sch in zip(axes, gx.scheme.unique()):
    e = gx[gx.scheme == sch]
    aux = ["+輔助" in m or "季中" in m for m in e.model]
    ax.barh(range(len(e)), e.r_within_env, color=[ORANGE if a else BLUE for a in aux])
    for i, v in enumerate(e.r_within_env): ax.text(max(v, 0) + 0.006, i, f"{v:.2f}", va="center", fontsize=8.5, color=INK2)
    ax.axvline(0, color=INK2, lw=0.8)
    ax.set_xlim(min(0, e.r_within_env.min() * 1.3), max(gx.r_within_env.max() * 1.18, 0.1))
    ax.set_yticks(range(len(e)), e.model); ax.set_title(sch, loc="left", fontsize=8.5)
    ax.set_xlabel("環境內產量預測準確度（Pearson r）")
axes[0].invert_yaxis()
h = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (BLUE, ORANGE)]
fig.legend(h, ["只用基因型＋環境資料", "再加入季中輔助性狀（表型體學）"], ncol=2, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.0))
fig.tight_layout(rect=(0, 0, 1, 0.92)); save(fig, "fig3_gxe_models")
print("figs done")
