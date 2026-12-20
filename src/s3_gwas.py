"""步驟 3：GWAS（混合線性模型，EMMAX / P3D）
y_BLUE = 截距 + 測交種 + PC1..3 + SNP + g + e,  g ~ N(0, σg² G)
顯著門檻：Bonferroni 0.05/m；並以 FDR(BH) 5% 列出建議區段。顯著 SNP 以 ±2 Mb 合併成候選區段。
"""
import sys, json, sqlite3
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import load_geno, vanraden, tester_design, EigenMM

import logging; logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
plt.rcParams.update({"font.family": "WenQuanYi Zen Hei", "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#666666", "axes.labelcolor": "#191919", "xtick.color": "#666666", "ytick.color": "#666666"})
OUT = sys.argv[1]
db = sqlite3.connect(f"{OUT}/breeding.db")
geno = load_geno(OUT)
mk = geno.attrs["map"] if "map" in geno.attrs else pd.read_sql("select * from marker", db).set_index("marker_id").loc[geno.columns]
germ = pd.read_sql("select * from germplasm", db).set_index("germplasm_id").loc[geno.index]
blue = pd.read_csv(f"{OUT}/blue.csv", index_col=0).reindex(geno.index)
G, Z = vanraden(geno.values)
# 檢定用標記：若有高密度全標記檔就用全部（親緣矩陣仍用修剪後子集）
if os.path.exists(f"{OUT}/hd_hybrids_full_X.npy"):
    ids_full = pd.read_csv(f"{OUT}/hd_hybrids_full_ids.csv").germplasm_id.values
    Xfull = np.load(f"{OUT}/hd_hybrids_full_X.npy", mmap_mode="r")
    pos_idx = pd.Series(np.arange(len(ids_full)), index=ids_full).loc[geno.index].values
    mk_test = pd.read_csv(f"{OUT}/hd_markers_full.csv").set_index("marker_id")
    get_test = lambda on: np.asarray(Xfull[:, on][pos_idx], dtype=np.float32)
else:
    mk_test = None
ev, evec = np.linalg.eigh(G)
pcs = evec[:, ::-1][:, :3]
pd.DataFrame({"PC1": pcs[:, 0], "PC2": pcs[:, 1], "tester": germ.parent2.values}, index=geno.index).to_csv(f"{OUT}/pca.csv")

# 已知基因（B73 v5 座標）：第三方整理自 MaizeGDB 的玉米重要基因表；僅高密度版本座標系統相符
KG_PATH = os.environ.get("KNOWN_GENES", "")
KG = pd.read_csv(KG_PATH) if KG_PATH and os.path.exists(KG_PATH) else None
if KG is not None:
    KG = KG.dropna(subset=["start"]); KG["chrom"] = KG.chrom.str.replace("chr", "").astype(int)
WIN = 1_000_000
TRAITS = {"DTA": "散粉天數", "YLD": "產量", "PH": "株高"}
CHR_COL = ["#257de0", "#84b9f3"]
summary = {}
fig, axes = plt.subplots(len(TRAITS), 2, figsize=(14, 3.2 * len(TRAITS)), gridspec_kw={"width_ratios": [4, 1]})
# 共同樣本（三個性狀都有資料），讓每條染色體的特徵分解只做一次
ok = np.all([blue[t].notna().values for t in TRAITS], axis=0)
T, _ = tester_design(germ.parent2.values[ok])
T = T[:, np.r_[True, T[:, 1:].sum(0) >= 5]]  # 測交種至少 5 個組合才當固定效應
C = np.column_stack([T, pcs[ok]])
MK = mk_test if mk_test is not None else mk
df = int(ok.sum()) - C.shape[1] - 1
B = {t: np.zeros(len(MK)) for t in TRAITS}; SE = {t: np.zeros(len(MK)) for t in TRAITS}
mafv = np.zeros(len(MK)); varv = np.zeros(len(MK))
for c in range(1, 11):
    # LOCO：檢定某條染色體上的 SNP 時，親緣矩陣只用其他染色體，避免把訊號一起吸收掉
    on_k = (mk.chrom.values == c)
    Zo = Z[ok][:, ~on_k]; Gc = Zo @ Zo.T / (Zo.var(0).sum() + 1e-12)
    on = (MK.chrom.values == c)
    Xc = get_test(np.where(on)[0])[ok] if mk_test is not None else geno.values[ok][:, on]
    pc_ = Xc.mean(0) / 2; mafv[on] = np.minimum(pc_, 1 - pc_); varv[on] = Xc.var(0)
    Zc = Xc - Xc.mean(0)
    base = EigenMM(Gc, C)
    Xt = base.U.T @ Zc
    for t in TRAITS:
        mm = base.fit(blue[t].values[ok])
        w = mm.w; Ct = mm.Ct; yt = mm.yt
        CtW = Ct.T * w; A_inv = np.linalg.inv(CtW @ Ct)
        yr = yt - Ct @ (A_inv @ (CtW @ yt))
        Xr = Xt - Ct @ (A_inv @ (CtW @ Xt))
        sxx = (Xr * w[:, None] * Xr).sum(0); sxy = (Xr * (w * yr)[:, None]).sum(0)
        bb = sxy / np.where(sxx > 0, sxx, np.nan); rss = (yr * w * yr).sum() - bb * sxy
        B[t][on] = bb; SE[t][on] = np.sqrt(rss / df / np.where(sxx > 0, sxx, np.nan))
    print("chr", c, int(on.sum()), "markers done", flush=True)
for row, (t, name) in enumerate(TRAITS.items()):
    y = blue[t].values[ok]; beta = B[t]; se = SE[t]
    mm = EigenMM(G[np.ix_(ok, ok)], C).fit(y)
    p_raw = 2 * stats.t.sf(np.abs(beta / se), df)
    lam = np.median(stats.chi2.isf(np.nan_to_num(p_raw, nan=1.0), 1)) / stats.chi2.ppf(0.5, 1)
    # 基因組控制（GC）校正：LOCO 在標記少、多基因性高時膨脹明顯，保守起見以 λ 縮放卡方值
    p = stats.chi2.sf(stats.chi2.isf(p_raw, 1) / max(lam, 1), 1)
    p_raw = np.nan_to_num(p_raw, nan=1.0); p = np.nan_to_num(p, nan=1.0)
    res = MK.copy(); res["beta"] = beta; res["se"] = se; res["p_raw"] = p_raw; res["p"] = p
    m = len(p); bonf = 0.05 / m
    order = np.argsort(p_raw); q = np.empty(m); q[order] = np.minimum.accumulate((p_raw[order] * m / np.arange(1, m + 1))[::-1])[::-1]
    res["fdr_q_raw"] = np.minimum(q, 1)
    res["maf"] = mafv
    # 方差解釋比例（近似）
    res["r2_approx"] = (beta ** 2) * varv / np.var(y)
    res[res.p_raw < 0.01].to_csv(f"{OUT}/gwas_{t}_p01.csv")
    # 候選區段：FDR<0.05 的 SNP，同染色體 ±2 Mb 合併
    sig = res[res.fdr_q_raw < 0.01].sort_values("p_raw").head(5000)
    regions = []
    for sid, r in sig.iterrows():
        hit = next((g for g in regions if g["chrom"] == r.chrom and abs(g["lead_pos"] - r.pos) <= 2e6), None)
        if hit: hit["n_snps"] += 1; hit["start"] = int(min(hit["start"], r.pos)); hit["end"] = int(max(hit["end"], r.pos))
        else:
            regions.append({"lead_snp": sid, "chrom": int(r.chrom), "lead_pos": int(r.pos), "start": int(r.pos), "end": int(r.pos),
                            "n_snps": 1, "p_loco": float(r.p_raw), "fdr_q_loco": float(r.fdr_q_raw), "p_gc": float(r.p), "effect": float(r.beta), "maf": float(r.maf),
                            "bonferroni": bool(r.p < bonf), "level": "強（GC 校正後仍 P<1e-4）" if r.p < 1e-4 else ("中（GC 校正後 P<1e-3）" if r.p < 1e-3 else "弱（僅未校正顯著）"), "r2_approx": float(r.r2_approx)})
    for g in regions:
        if KG is not None:
            near = KG[(KG.chrom == g["chrom"]) & (KG.end >= g["start"] - WIN) & (KG.start <= g["end"] + WIN)]
            g["known_gene_nearby"] = "; ".join(f"{r.symbol}（{r.protein_or_function}）" for r in near.itertuples())
        else:
            g["known_gene_nearby"] = ""
    pd.DataFrame(regions).to_csv(f"{OUT}/gwas_regions_{t}.csv", index=False)
    summary[t] = {"trait": name, "n": int(len(y)), "h2_snp": round(float(mm.h2), 3), "lambda_raw": round(float(lam), 3),
                  "n_bonferroni_gc": int((p < bonf).sum()), "n_bonferroni_loco_raw": int((p_raw < bonf).sum()), "n_fdr01_loco_raw": int((res.fdr_q_raw < 0.01).sum()), "n_regions": len(regions), "known_gene_checks": ({r.symbol: float(res[(res.chrom == r.chrom) & res.pos.between(r.start - WIN, r.end + WIN)].p_raw.min()) for r in KG.itertuples() if r.symbol in ("ZmRap2.7", "ZmCCT", "d8", "br2", "d3")} if KG is not None else {}),
                  "top_regions": regions[:10]}
    # Manhattan
    ax = axes[row, 0]
    res = res.sort_values(["chrom", "pos"])
    off = 0; ticks = []
    for c in range(1, 11):
        d = res[res.chrom == c]
        d = d[(d.p_raw < 0.01) | (np.arange(len(d)) % max(1, len(d) // 3000) == 0)]  # 降低繪圖點數
        ax.scatter(d.pos + off, -np.log10(d.p_raw), s=6, color=CHR_COL[c % 2], linewidths=0)
        ticks.append(off + d.pos.max() / 2); off += d.pos.max() + 5e6
    ax.axhline(-np.log10(bonf), color="#dc3c3d", lw=1, ls="--")
    ax.set_xticks(ticks, [str(c) for c in range(1, 11)]); ax.set_xlabel("染色體"); ax.set_ylabel("-log10(P)")
    ax.set_title(f"{name}（{t}）GWAS（LOCO 混合模型）：SNP 遺傳率 h²={mm.h2:.2f}", loc="left", fontsize=11)
    ax = axes[row, 1]
    e = -np.log10((np.arange(1, m + 1) - 0.5) / m); o = np.sort(-np.log10(p_raw))[::-1]
    ax.scatter(e, o, s=8, color="#257de0", linewidths=0); mx = max(e.max(), 1); ax.plot([0, mx], [0, mx], color="#666666", lw=1)
    ax.set_xlabel("期望 -log10(P)"); ax.set_ylabel("觀察 -log10(P)"); ax.set_title("QQ 圖", loc="left", fontsize=11)
fig.text(0.01, 0.002, "紅虛線：Bonferroni 0.05 門檻（未經 GC 校正）。QQ 圖偏離對角線反映多基因效應與殘餘族群結構。資料：G2F 2018–2021，2,420 個雜交種 × 2,060 SNP。", color="#666666", fontsize=9)
fig.tight_layout(rect=(0, 0.02, 1, 1)); fig.savefig(f"{OUT}/figs/gwas_manhattan_qq.png", dpi=130)
json.dump(summary, open(f"{OUT}/gwas_summary.json", "w"), ensure_ascii=False, indent=1)
for t, s in summary.items():
    print(t, {k: v for k, v in s.items() if k != "top_regions"})
    for r in s["top_regions"][:6]: print("   ", r)
