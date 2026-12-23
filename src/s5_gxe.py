"""步驟 5：G×E 環境共變量模型 + 輔助表型（表型體學替代）模型
資料：雜交種×環境平均產量（只用有環境共變量的環境）
特徵：G = 基因體關係矩陣主成分；E = 環境共變量（APSIM 生育期 EC、土壤、生長季氣象）主成分；
      G×E = G 主成分 × E 主成分（反應規範模型 reaction norm 的低秩近似，Jarquín et al. 2014）
模型（脊迴歸）：M0 環境+測交種 / M1 +G / M2 +G×E / M3 +季中輔助性狀；ML：LightGBM
驗證：CV1 新自交系（parent1 分組 5-fold）；預測 2021：2018–2020 訓練 → 2021 新年度/新環境
評估：環境內 Pearson r（育種最在意：同一地點裡排名對不對）
"""
import sys, os, json, sqlite3, time
import numpy as np, pandas as pd
from sklearn.linear_model import RidgeCV
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.model_selection import GroupKFold
import lightgbm as lgb
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import load_geno, vanraden

OUT = sys.argv[1]
db = sqlite3.connect(f"{OUT}/breeding.db")
geno = load_geno(OUT)
germ = pd.read_sql("select * from germplasm", db).set_index("germplasm_id")
G, Z = vanraden(geno.values)
ev, evec = np.linalg.eigh(G); ev, evec = ev[::-1], evec[:, ::-1]
kG = int(np.searchsorted(np.cumsum(ev) / ev.sum(), 0.80)) + 1
GPC = pd.DataFrame(evec[:, :kG] * np.sqrt(ev[:kG]), index=geno.index).add_prefix("G")
envcov = pd.read_csv(f"{OUT}/env_covariates.csv", index_col=0)
envcov = envcov.loc[:, envcov.std() > 0].fillna(envcov.median())
EPC = pd.DataFrame(PCA(10, random_state=0).fit_transform(StandardScaler().fit_transform(envcov)), index=envcov.index).add_prefix("E")
year = pd.read_sql("select study_id, year from study", db).set_index("study_id").year

em = pd.read_csv(f"{OUT}/env_means.csv")
d = em[em.study_id.isin(EPC.index) & em.YLD.notna() & em.germplasm_id.isin(geno.index)].copy().reset_index(drop=True)
d["tester"] = germ.parent2.reindex(d.germplasm_id).values
d["parent1"] = germ.parent1.reindex(d.germplasm_id).values
d["year"] = year.reindex(d.study_id).values
SEC = ["PH", "EH", "DTA", "DTS", "STD"]
for c in SEC: d[c] = d[c].fillna(d.groupby("study_id")[c].transform("mean")).fillna(d[c].mean())
d = d.dropna(subset=["tester"]).reset_index(drop=True)
print("records", len(d), "envs", d.study_id.nunique(), "hybrids", d.germplasm_id.nunique(), "G PCs", kG, flush=True)

testers = d.tester.value_counts(); testers = testers[testers >= 200].index
Tm = np.column_stack([(d.tester == t).values for t in testers]).astype(float)
Gm = GPC.loc[d.germplasm_id].values
Em = EPC.loc[d.study_id].values
GxE = np.einsum("ij,ik->ijk", Gm[:, :20], Em).reshape(len(d), -1)
TxE = np.einsum("ij,ik->ijk", Tm, Em).reshape(len(d), -1)
blocks = {"M0 測交種×環境": [Tm, TxE],
          "M1 +基因型(G)": [Tm, TxE, Gm],
          "M2 +G×E 環境互動": [Tm, TxE, Gm, GxE],
          }
X = {k: np.column_stack(v) for k, v in blocks.items()}
y = d.YLD.values
envs = d.study_id.values
# 兩階段：環境主效應（地點×年份平均）另外處理；G、G×E 模型只學「環境內離差」
# 已試驗環境（CV1）的平均由訓練資料算出；新環境（預測 2021）的平均以 EC 主成分脊迴歸預測
S_dev = d[SEC] - d.groupby("study_id")[SEC].transform("mean")
S = StandardScaler().fit_transform(S_dev.values)
SxE = np.einsum("ij,ik->ijk", S, Em[:, :3]).reshape(len(d), -1)
X["M3 +季中輔助性狀(表型體學)"] = np.column_stack([Tm, TxE, Gm, GxE, S, SxE])


def within_env_r(yv, ph, ev_):
    rs, ns = [], []
    for e in np.unique(ev_):
        m = ev_ == e
        if m.sum() >= 20 and np.std(ph[m]) > 0: rs.append(np.corrcoef(yv[m], ph[m])[0, 1]); ns.append(m.sum())
    return float(np.average(rs, weights=ns))


def fit_predict(name, Xm, yv, tr, te, seed=0):
    if name.startswith("LightGBM"):
        m = lgb.LGBMRegressor(n_estimators=800, learning_rate=0.03, num_leaves=31, subsample=0.8, subsample_freq=1,
                              colsample_bytree=0.5, min_child_samples=20, verbose=-1, random_state=seed)
        return m.fit(Xm[tr], yv[tr]).predict(Xm[te])
    sc = StandardScaler().fit(Xm[tr])
    m = RidgeCV(alphas=np.logspace(0, 6, 25)).fit(sc.transform(Xm[tr]), yv[tr])
    return m.predict(sc.transform(Xm[te]))


def env_center(tr):
    mu = pd.Series(y[tr]).groupby(envs[tr]).mean()
    return y - pd.Series(envs).map(mu).fillna(0).values, mu


models = dict(X)
models["LightGBM（G+E，無輔助性狀）"] = np.column_stack([Em, Tm, Gm])
models["LightGBM（G+E+輔助性狀）"] = np.column_stack([Em, Tm, Gm, S_dev.values])
rows = []
ug = d.parent1.unique(); perm = dict(zip(ug, np.random.default_rng(7).permutation(len(ug)) % 5))
folds = list(GroupKFold(5).split(d, groups=d.parent1.map(perm)))
for name, Xm in models.items():
    ph = np.full(len(d), np.nan)
    for tr, te in folds:
        ydev, mu = env_center(tr)
        ph[te] = fit_predict(name, Xm, ydev, tr, te) + pd.Series(envs[te]).map(mu).values
    rows.append({"scheme": "CV1 新自交系 × 已試驗環境", "model": name, "r_within_env": within_env_r(y, ph, envs),
                 "rmse": float(np.sqrt(np.mean((y - ph) ** 2)))})
    print(rows[-1], time.strftime("%X"), flush=True)
# 預測 2021：2018–2020 → 2021
tr = np.where(d.year < 2021)[0]; te = np.where(d.year == 2021)[0]
ydev, mu = env_center(tr)
env_tr = mu.index.values
emod = RidgeCV(alphas=np.logspace(-2, 4, 25)).fit(EPC.loc[env_tr].values, mu.values)
te_envs = np.unique(envs[te])
mu_pred = pd.Series(emod.predict(EPC.loc[te_envs].values), index=te_envs)
mu_obs = pd.Series(y[te]).groupby(envs[te]).mean()
env_r = float(np.corrcoef(mu_obs.loc[te_envs], mu_pred.loc[te_envs])[0, 1])
seen = set(d.parent1.values[tr])
new_line = np.array([p not in seen for p in d.parent1.values[te]])
fwd_pred = {}
for name, Xm in models.items():
    ph = fit_predict(name, Xm, ydev, tr, te) + pd.Series(envs[te]).map(mu_pred).values
    fwd_pred[name] = ph
    yt, et = y[te], envs[te]
    rows.append({"scheme": "預測 2021（新年度、新環境）", "model": name, "r_within_env": within_env_r(yt, ph, et),
                 "rmse": float(np.sqrt(np.mean((yt - ph) ** 2))), "r_env_means": env_r})
    print(rows[-1], time.strftime("%X"), flush=True)
res = pd.DataFrame(rows).round(3)
res.to_csv(f"{OUT}/gxe_cv_summary.csv", index=False)
meta = {"records": int(len(d)), "envs": int(d.study_id.nunique()), "hybrids": int(d.germplasm_id.nunique()),
        "G_PCs_80pct": kG, "E_PCs": 10, "env_covariates_used": int(envcov.shape[1]),
        "E_PC_var_explained": PCA(10).fit(StandardScaler().fit_transform(envcov)).explained_variance_ratio_.round(3).tolist(),
        "forward_test_records": int(len(te)), "forward_test_envs": int(len(np.unique(envs[te]))),
        "forward_new_line_records": int(new_line.sum())}
json.dump(meta, open(f"{OUT}/gxe_meta.json", "w"), ensure_ascii=False, indent=1)
# 每個環境的實測 vs 預測（供報告圖表）
fw = pd.DataFrame({"study_id": envs[te], "germplasm_id": d.germplasm_id.values[te], "obs": y[te],
                   "pred_M2": fwd_pred["M2 +G×E 環境互動"], "pred_M3": fwd_pred["M3 +季中輔助性狀(表型體學)"], "new_line": new_line})
fw.to_csv(f"{OUT}/forward_2021_predictions.csv", index=False)
print(res.to_string()); print(meta)
