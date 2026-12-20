"""步驟 2：品質控管 + 跨環境 BLUE
表型 QC：合理範圍 → 環境內穩健 z 分數離群值 → 環境重複力（遺傳率）門檻
基因型 QC：MAF、缺失、個體異質結合率、重複基因型
輸出：qc_report.json、pheno_clean.csv（小區層級）、env_means.csv（雜交種×環境平均）、blue.csv（跨環境 BLUE）
"""
import sys, sqlite3, json
import numpy as np, pandas as pd
from scipy.sparse import csr_matrix, hstack
from scipy.sparse.linalg import lsqr

OUT = sys.argv[1]
db = sqlite3.connect(f"{OUT}/breeding.db")
rep = {}

obs = pd.read_sql("""select o.plot_id, o.trait_id, o.value, u.study_id, u.germplasm_id, u.Replicate
                     from observation o join observation_unit u using(plot_id)""", db)
TR = ["YLD", "DTA", "DTS", "PH", "EH", "MOI", "STD"]
obs = obs[obs.trait_id.isin(TR)]
RANGE = {"YLD": (0.5, 25), "DTA": (35, 110), "DTS": (35, 115), "PH": (50, 450), "EH": (20, 250), "MOI": (5, 45), "STD": (5, 150)}
n0 = len(obs)
lo = obs.trait_id.map(lambda t: RANGE[t][0]); hi = obs.trait_id.map(lambda t: RANGE[t][1])
bad_range = ~obs.value.between(lo, hi)
obs = obs[~bad_range]
g = obs.groupby(["study_id", "trait_id"]).value
med = g.transform("median"); mad = g.transform(lambda v: (v - v.median()).abs().median()) * 1.4826
z = (obs.value - med) / mad.replace(0, np.nan)
bad_out = z.abs() > 4
obs = obs[~bad_out.fillna(False)]
rep["phenotype"] = {"records_in": int(n0), "removed_out_of_range": int(bad_range.sum()),
                    "removed_outliers_|z|>4": int(bad_out.sum())}

# 環境重複力：單環境 one-way ANOVA，H2 = σg² / (σg² + σe²/r)
def env_h2(d):
    k = d.groupby("germplasm_id").value
    n = k.size(); d2 = d[d.germplasm_id.isin(n[n >= 2].index)]
    if d2.germplasm_id.nunique() < 20: return np.nan
    k = d2.groupby("germplasm_id").value
    r = k.size().mean(); grand = d2.value.mean()
    msg = (k.size() * (k.mean() - grand) ** 2).sum() / (k.ngroups - 1)
    mse = ((d2.value - k.transform("mean")) ** 2).sum() / (len(d2) - k.ngroups)
    sg = max((msg - mse) / r, 0)
    return sg / (sg + mse / r) if sg + mse > 0 else np.nan

h2 = obs.groupby(["study_id", "trait_id"]).apply(env_h2).unstack()
h2.to_csv(f"{OUT}/env_h2.csv")
ngen = obs.groupby(["study_id", "trait_id"]).germplasm_id.nunique().unstack()
keep = {}
for t in TR:
    ok = ((h2[t] >= 0.2) | h2[t].isna()) & (ngen[t] >= 30)
    keep[t] = set(ok[ok].index)
obs = obs[[s in keep[t] for s, t in zip(obs.study_id, obs.trait_id)]]
rep["environments"] = {t: {"kept": len(keep[t]), "dropped_low_h2_or_small": int(ngen[t].notna().sum() - len(keep[t])),
                           "median_h2": round(float(h2[t].median()), 3)} for t in TR}

wide = obs.pivot_table(index=["plot_id", "study_id", "germplasm_id"], columns="trait_id", values="value").reset_index()
wide.to_csv(f"{OUT}/pheno_clean.csv", index=False)
em = wide.groupby(["study_id", "germplasm_id"])[TR].mean().reset_index()
em.to_csv(f"{OUT}/env_means.csv", index=False)

# 跨環境 BLUE：y = μ + hybrid + env（固定效應、非平衡，以稀疏最小平方解）
blue = {}
for t in TR:
    d = em[["study_id", "germplasm_id", t]].dropna()
    hi_, hcat = pd.factorize(d.germplasm_id); ei, ecat = pd.factorize(d.study_id)
    n = len(d)
    Xh = csr_matrix((np.ones(n), (np.arange(n), hi_)), shape=(n, len(hcat)))
    Xe = csr_matrix((np.ones(n), (np.arange(n), ei)), shape=(n, len(ecat)))[:, 1:]
    sol = lsqr(hstack([Xh, Xe]).tocsr(), d[t].values, atol=1e-10, btol=1e-10, iter_lim=20000)[0]
    env_eff = np.r_[0.0, sol[len(hcat):]]
    blue[t] = pd.Series(sol[:len(hcat)] + env_eff.mean(), index=hcat)  # 加回平均環境效應，使 BLUE 回到原尺度
    blue[t + "_nenv"] = d.groupby("germplasm_id").size().reindex(hcat)
blue = pd.DataFrame(blue)
blue.index.name = "germplasm_id"
blue.to_csv(f"{OUT}/blue.csv")

# 基因型 QC
z = np.load(f"{OUT}/genotypes.npz", allow_pickle=False)
X = z["X"].astype(float); ids = z["ids"]
p = X.mean(0) / 2; maf = np.minimum(p, 1 - p)
het = (X == 1).mean(1)
_, inv, cnt = np.unique(X, axis=0, return_inverse=True, return_counts=True)
germ = pd.read_sql('select * from germplasm', db).set_index('germplasm_id').loc[ids]
germ['grp'] = inv.ravel(); germ['cnt'] = cnt[inv.ravel()]
dup = germ[germ.cnt > 1].groupby('grp').agg(np1=('parent1', 'nunique'))
rep["genotype"] = {"n_individuals": int(X.shape[0]), "n_markers": int(X.shape[1]),
                   "markers_maf<0.05": int((maf < 0.05).sum()), "maf_median": round(float(np.median(maf)), 3),
                   "individual_het_rate_median": round(float(np.median(het)), 3),
                   "individuals_het<0.05(疑似非雜交種)": int((het < 0.05).sum()),
                   "duplicate_genotype_groups": int((cnt > 1).sum()),
                   "individuals_in_duplicate_groups": int((cnt[inv.ravel()] > 1).sum()),
                   "duplicate_groups_sharing_parent1": int((dup.np1 == 1).sum()),
                   "finding": "同一非測交親本(parent1)配不同測交種(parent2)的雜交種，基因型完全相同 → 基因型矩陣實際只反映 parent1 自交系；模型改為 測交種固定效應 + 自交系標記效應，交叉驗證須以 parent1 分組避免資訊洩漏",
                   "n_parent1": int(germ.parent1.nunique()), "n_parent2_testers": int(germ.parent2.nunique()),
                   "note": "上游已做缺失率>10%、MAF<5% 過濾與平均值插補（四捨五入為整數）"}
if X.shape[1] > 5000:  # 高密度（以親本合成）基因型：上面的 finding／note 只適用於低密度原始檔
    rep["genotype"].pop("finding"); rep["genotype"]["note"] = "以親本高密度基因型合成雜交種：(parent1 + parent2) // 2"
rep["blue"] = {t: {"n_hybrids": int(blue[t].notna().sum()), "mean": round(float(blue[t].mean()), 2),
                   "sd": round(float(blue[t].std()), 2)} for t in TR}
json.dump(rep, open(f"{OUT}/qc_report.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(rep, ensure_ascii=False, indent=1))
