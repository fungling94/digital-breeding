"""步驟 4：基因組預測與交叉驗證（跨環境 BLUE 層級）
模型：測交種平均（基準）/ GBLUP / rrBLUP / RKHS（高斯核）/ 隨機森林 / LightGBM
CV：以 parent1（自交系）分組 5-fold × 2 次重複 → 模擬「預測尚未測試過的新自交系」
另做隨機分組 CV 以顯示資訊洩漏造成的高估。
"""
import sys, os, json, sqlite3, time
import numpy as np, pandas as pd
from sklearn.model_selection import GroupKFold, KFold
from sklearn.linear_model import RidgeCV
from sklearn.ensemble import RandomForestRegressor
import lightgbm as lgb
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import load_geno, vanraden, tester_design, gblup_predict

OUT = sys.argv[1]
db = sqlite3.connect(f"{OUT}/breeding.db")
geno = load_geno(OUT)
germ = pd.read_sql("select * from germplasm", db).set_index("germplasm_id").loc[geno.index]
blue = pd.read_csv(f"{OUT}/blue.csv", index_col=0).reindex(geno.index)
G, Z = vanraden(geno.values)
D2 = ((Z[:, None, :] - Z[None, :, :]) ** 2).sum(-1) if False else (np.sum(Z ** 2, 1)[:, None] + np.sum(Z ** 2, 1)[None] - 2 * Z @ Z.T)
K_rkhs = np.exp(-D2 / np.median(D2[D2 > 0]))
TRAITS = {"YLD": "產量", "DTA": "散粉天數", "PH": "株高", "MOI": "收穫含水量"}


def within_tester_r(y, yhat, tester):
    rs, ns = [], []
    for t in np.unique(tester):
        m = tester == t
        if m.sum() >= 20: rs.append(np.corrcoef(y[m], yhat[m])[0, 1]); ns.append(m.sum())
    return float(np.average(rs, weights=ns))


rows = []
HD = geno.shape[1] > 5000
rng_seeds = [11] if HD else [11, 22]
for t, tname in TRAITS.items():
    ok = (blue[t].notna() & (blue[t + "_nenv"] >= 2)).values
    idx = np.where(ok)[0]
    y = blue[t].values[idx]; tester = germ.parent2.values[idx]; p1 = germ.parent1.values[idx]
    T, lv = tester_design(tester)
    feats = np.column_stack([geno.values[idx], T[:, 1:]])
    for scheme in ["新自交系(分組CV)", "隨機CV(有洩漏)"]:
        for seed in rng_seeds:
            if scheme.startswith("新"):
                ug = np.unique(p1); rng = np.random.default_rng(seed); perm = dict(zip(ug, rng.permutation(len(ug))))
                splits = GroupKFold(5).split(idx, groups=[perm[g] % 5 for g in p1])
            else:
                splits = KFold(5, shuffle=True, random_state=seed).split(idx)
            preds = {m: np.full(len(idx), np.nan) for m in ["測交種平均", "GBLUP", "rrBLUP", "RKHS", "隨機森林", "LightGBM"]}
            for tr, te in splits:
                # 基準：只用測交種平均
                tm = pd.Series(y[tr]).groupby(tester[tr]).mean()
                preds["測交種平均"][te] = pd.Series(tester[te]).map(tm).fillna(y[tr].mean()).values
                gi = idx
                preds["GBLUP"][te] = gblup_predict(G[np.ix_(gi, gi)], y, T, tr, te)[0]
                if scheme.startswith("新"):
                    preds["RKHS"][te] = gblup_predict(K_rkhs[np.ix_(gi, gi)], y, T, tr, te)[0]
                    rr = RidgeCV(alphas=np.logspace(0, 6, 25)).fit(feats[tr], y[tr]); preds["rrBLUP"][te] = rr.predict(feats[te])
                    if not HD:
                      rf = RandomForestRegressor(300, max_features=0.3, min_samples_leaf=3, n_jobs=-1, random_state=seed).fit(feats[tr], y[tr])
                      preds["隨機森林"][te] = rf.predict(feats[te])
                    gb = lgb.LGBMRegressor(n_estimators=600, learning_rate=0.03, num_leaves=15, subsample=0.8, subsample_freq=1,
                                           colsample_bytree=0.05 if HD else 0.3, min_child_samples=10, verbose=-1, random_state=seed).fit(feats[tr], y[tr])
                    preds["LightGBM"][te] = gb.predict(feats[te])
            for m, ph in preds.items():
                if np.isnan(ph).all(): continue
                rows.append({"trait": t, "性狀": tname, "scheme": scheme, "seed": seed, "model": m, "n": len(idx),
                             "r_overall": float(np.corrcoef(y, ph)[0, 1]),
                             "r_within_tester": within_tester_r(y, ph, tester),
                             "rmse": float(np.sqrt(np.mean((y - ph) ** 2)))})
            print(t, scheme, seed, time.strftime("%X"), flush=True)
res = pd.DataFrame(rows)
res.to_csv(f"{OUT}/gp_cv_raw.csv", index=False)
summ = res.groupby(["trait", "性狀", "scheme", "model"])[["r_overall", "r_within_tester", "rmse"]].mean().round(3).reset_index()
summ.to_csv(f"{OUT}/gp_cv_summary.csv", index=False)
print(summ.to_string())
