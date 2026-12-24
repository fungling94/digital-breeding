"""步驟 6：候選排名輸出（給育種人員做下一輪實驗）
1. 以全部資料訓練 GBLUP（測交種固定 + 自交系標記效應），得到每個性狀的育種值與可靠度
2. 自交系（parent1）排名：多性狀選拔指數 = Σ 權重 × z(性狀)，並限制散粉期不比全體中位數晚超過 N 天
   權重與 N 由網站設定，以環境變數 SELECTION（JSON：yld/moi/dta/ph/dtaMax）傳入；未設定時用預設 1／−0.5／0／0／2
3. 雜交種排名：G×E 模型（M2）預測其在 2021 年各目標環境的產量 → 平均與穩定性（跨環境標準差）
4. 同一模型也用於自交系與未測試的新組合，補上目標環境的優勢與穩定性（只作參考欄位，不影響 2 的名次）
"""
import sys, os, json, sqlite3
import numpy as np, pandas as pd
from sklearn.linear_model import RidgeCV
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import load_geno, vanraden, tester_design, EigenMM

OUT = sys.argv[1]
db = sqlite3.connect(f"{OUT}/breeding.db")
geno = load_geno(OUT)
germ = pd.read_sql("select * from germplasm", db).set_index("germplasm_id").loc[geno.index]
blue = pd.read_csv(f"{OUT}/blue.csv", index_col=0).reindex(geno.index)
G, Z = vanraden(geno.values)

# 選拔條件（網站第 4 頁設定 → 觸發時帶入）
SEL = {"yld": 1.0, "moi": -0.5, "dta": 0.0, "ph": 0.0, "dtaMax": 2.0}
try:
    SEL.update({k: float(v) for k, v in json.loads(os.environ.get("SELECTION") or "{}").items() if k in SEL and np.isfinite(float(v))})
except (ValueError, TypeError) as e:
    print("SELECTION 格式錯誤，改用預設值：", e)
SEL_TRAIT = {"yld": "YLD", "moi": "MOI", "dta": "DTA", "ph": "PH"}
print("選拔條件", SEL)


def sel_index(df, sfx):
    """Σ 權重 × z(性狀)；sfx 為欄位後綴（_g 育種值、_pred 預測值）"""
    idx = pd.Series(0.0, index=df.index)
    for k, t in SEL_TRAIT.items():
        if SEL[k]:
            c = df[t + sfx]; sd = c.std()
            if sd > 0: idx += SEL[k] * (c - c.mean()) / sd
    return idx


gebv = pd.DataFrame(index=geno.index)
marker_eff, tester_beta = {}, {}
for t in ["YLD", "DTA", "PH", "MOI"]:
    ok = (blue[t].notna() & (blue[t + "_nenv"] >= 2)).values
    T, lv = tester_design(germ.parent2.values)
    kp = np.r_[True, T[ok][:, 1:].sum(0) >= 3]; T = T[:, kp]; lv = [l for l, k in zip(lv, kp) if k]
    mm = EigenMM(G[np.ix_(ok, ok)], T[ok]).fit(blue[t].values[ok])
    alpha = mm.U @ ((mm.U.T @ (blue[t].values[ok] - T[ok] @ mm.beta)) / (mm.S + mm.delta))
    g = G[:, ok] @ alpha
    gebv[t + "_g"] = g  # 自交系的標記育種值（相對值）
    gebv[t + "_pred"] = T @ mm.beta + g  # 雜交種預測值（含測交種效應）
    # 可靠度（只對有資料者以特徵分解精確計算，其餘近似）：rel = 1 - PEV/(σg² K_ii)
    rel = np.full(len(g), np.nan)
    kk = np.einsum("ij,j,ij->i", mm.U, mm.S ** 2 / (mm.S + mm.delta), mm.U)
    rel[ok] = np.clip(kk / np.clip(np.diag(G)[ok], 1e-6, None), 0, 1)
    gebv[t + "_rel"] = rel
    gebv[t + "_h2"] = mm.h2
    # 標記效應（GBLUP ⇔ rrBLUP 等價）：â = Z_train' α / k，可用來預測任何新基因型
    pfreq = geno.values.mean(0) / 2; kden = 2 * (pfreq * (1 - pfreq)).sum()
    marker_eff[t] = (Z[ok].T @ alpha) / kden
    tester_beta[t] = pd.Series(mm.beta, index=lv)
gebv["parent1"] = germ.parent1; gebv["tester"] = germ.parent2
for t in ["YLD", "DTA", "MOI", "PH"]: gebv[t + "_blue"] = blue[t]
gebv["n_env"] = blue["YLD_nenv"]
# 自交系的試驗環境數＝其雜交後代合計種過的「不同」環境數（品管後、有產量者；同一環境不重複計算）
_em = pd.read_csv(f"{OUT}/env_means.csv", usecols=["study_id", "germplasm_id", "YLD"]).dropna()
_em = _em[_em.germplasm_id.isin(geno.index)]
n_env_distinct = _em.assign(p1=germ.parent1.reindex(_em.germplasm_id).values).groupby("p1").study_id.nunique()

# 自交系排名
line = gebv.groupby("parent1").agg(YLD_g=("YLD_g", "mean"), MOI_g=("MOI_g", "mean"), DTA_g=("DTA_g", "mean"), PH_g=("PH_g", "mean"),
                                   YLD_rel=("YLD_rel", "max"), n_hybrids=("YLD_g", "size"), testers=("tester", lambda s: "、".join(sorted(set(s)))),
                                   n_env_total=("n_env", "sum"))
line["n_env_total"] = n_env_distinct.reindex(line.index).fillna(0).astype(int)
z = lambda s: (s - s.mean()) / s.std()
line["index"] = sel_index(line, "_g")
dta_limit = line.DTA_g.median() + SEL["dtaMax"]
line["flowering_ok"] = line.DTA_g <= dta_limit
line = line.sort_values("index", ascending=False)
line["rank"] = np.arange(1, len(line) + 1)
line.to_csv(f"{OUT}/ranking_lines_all.csv")
top_lines = line[line.flowering_ok].head(30)
top_lines.to_csv(f"{OUT}/ranking_lines_top30.csv")

# 測交種效應
T, lv = tester_design(germ.parent2.values)
ok = blue.YLD.notna().values
kp = np.r_[True, T[ok][:, 1:].sum(0) >= 3]; T = T[:, kp]; lv = [l for l, k in zip(lv, kp) if k]
mm = EigenMM(G[np.ix_(ok, ok)], T[ok]).fit(blue.YLD.values[ok])
tester_eff = pd.Series(mm.beta, index=["基準(其他)"] + lv[1:]).iloc[1:] + 0
tester_eff = pd.DataFrame({"effect_vs_baseline": tester_eff.round(3),
                           "n_hybrids": pd.Series(germ.parent2.values).value_counts().reindex(tester_eff.index).values})
tester_eff.sort_values("effect_vs_baseline", ascending=False).to_csv(f"{OUT}/tester_effects_YLD.csv")

# 未測試的新組合：用親本基因型合成（只有高密度版本有親本基因型）
if os.path.exists(f"{OUT}/hd_parents.npz") or os.path.exists(f"{OUT}/../out/hd_parents.npz"):
    zp = np.load(f"{OUT}/hd_parents.npz" if os.path.exists(f"{OUT}/hd_parents.npz") else f"{OUT}/../out/hd_parents.npz")
    pm = pd.Series(np.arange(len(zp["markers"])), index=zp["markers"]).loc[geno.columns].values
    Pg = zp["X"][:, pm].astype(np.int16)
    p2v = pd.read_csv(f"{OUT}/parent_to_vcf_sample.csv", index_col=0).iloc[:, 0] if os.path.exists(f"{OUT}/parent_to_vcf_sample.csv") else pd.read_csv(f"{OUT}/../out/parent_to_vcf_sample.csv", index_col=0).iloc[:, 0]
    sidx = pd.Series(np.arange(len(zp["ids"])), index=zp["ids"])
    main_testers = germ.parent2.value_counts().head(5).index.tolist()
    lines_ = [l for l in germ.parent1.unique() if l in p2v.index]
    tested = set(zip(germ.parent1, germ.parent2))
    # 只在「同一家系曾經配過的測交種」裡找新組合，避免跨雜種優勢群外推
    fam = lambda x: x.rsplit("_", 1)[0] if "_" in x and x.rsplit("_", 1)[1].isdigit() else x
    fam_testers = germ.assign(f=germ.parent1.map(fam)).groupby("f").parent2.agg(set)
    pfreq = geno.values.mean(0) / 2
    out_rows = []
    for tst in main_testers:
        if tst not in p2v.index: continue
        gt = Pg[sidx[p2v[tst]]]
        L = np.array([sidx[p2v[l]] for l in lines_])
        Hg = (Pg[L] + gt) // 2
        Zn = Hg - 2 * pfreq
        pred = {t: Zn @ marker_eff[t] + tester_beta[t].iloc[0] + (tester_beta[t][tst] if tst in tester_beta[t].index[1:] else 0.0)
                for t in marker_eff}
        for i, l in enumerate(lines_):
            if tst not in fam_testers.get(fam(l), set()): continue
            out_rows.append({"parent1": l, "tester": tst, "tested_before": (l, tst) in tested,
                             **{f"{t}_pred": float(pred[t][i]) for t in pred}})
    combos = pd.DataFrame(out_rows)
    combos["index"] = sel_index(combos, "_pred")
    combos["flowering_ok"] = combos.DTA_pred <= combos.DTA_pred.median() + SEL["dtaMax"]
    combos = combos.sort_values("index", ascending=False)
    combos.to_csv(f"{OUT}/ranking_all_line_x_tester_combos.csv", index=False)
    new_top = combos[~combos.tested_before & combos.flowering_ok].head(30)
    new_top.to_csv(f"{OUT}/ranking_untested_combos_top30.csv", index=False)
    per_tester = combos[~combos.tested_before & combos.flowering_ok].groupby("tester").head(5)
    per_tester.to_csv(f"{OUT}/ranking_untested_combos_top5_per_tester.csv", index=False)
    print("untested combos", int((~combos.tested_before).sum())); print(new_top.head(10).round(3).to_string())

# 雜交種在 2021 目標環境的 G×E 預測
ev, evec = np.linalg.eigh(G); ev, evec = ev[::-1], evec[:, ::-1]
kG = int(np.searchsorted(np.cumsum(ev) / ev.sum(), 0.80)) + 1
GPC = pd.DataFrame(evec[:, :kG] * np.sqrt(ev[:kG]), index=geno.index)
envcov = pd.read_csv(f"{OUT}/env_covariates.csv", index_col=0)
envcov = envcov.loc[:, envcov.std() > 0].fillna(envcov.median())
EPC = pd.DataFrame(PCA(10, random_state=0).fit_transform(StandardScaler().fit_transform(envcov)), index=envcov.index)
year = pd.read_sql("select study_id, year from study", db).set_index("study_id").year
em = pd.read_csv(f"{OUT}/env_means.csv")
d = em[em.study_id.isin(EPC.index) & em.YLD.notna() & em.germplasm_id.isin(geno.index)].reset_index(drop=True)
testers = germ.parent2.value_counts(); testers = testers[testers >= 100].index


def design_from(tt, Gm, Em):
    """tt：測交種名稱；Gm：基因型主成分；Em：環境主成分（三者逐列對應）"""
    Tm = np.column_stack([(tt == t) for t in testers]).astype(float)
    return np.column_stack([Tm, np.einsum("ij,ik->ijk", Tm, Em).reshape(len(tt), -1), Gm,
                            np.einsum("ij,ik->ijk", Gm[:, :20], Em).reshape(len(tt), -1)])


def design(hyb, env):
    return design_from(germ.parent2.reindex(hyb).values, GPC.loc[hyb].values, EPC.loc[env].values)


# 只學「環境內離差」：預測值＝比該環境平均多（少）幾 Mg/ha
Xd = design(d.germplasm_id.values, d.study_id.values)
ydev = d.YLD.values - d.groupby("study_id").YLD.transform("mean").values
sc = StandardScaler().fit(Xd)
model = RidgeCV(alphas=np.logspace(0, 6, 25)).fit(sc.transform(Xd), ydev)
targets = [e for e in EPC.index if year.get(e) == 2021]
H = geno.index.values
P = np.column_stack([model.predict(sc.transform(design(H, np.repeat(e, len(H))))) for e in targets])


def predict_new(l1, tst):
    """自交系 × 測交種的任意組合（不必種過）在各目標環境的預測優勢，回傳 組合 × 環境"""
    g1, g2 = (Pg[sidx[p2v[x]].values] for x in (l1, tst))
    Zn = (g1 + g2) // 2 - 2 * pfreq
    # 投影到訓練用的基因型主成分：Zn·Z'·U / √λ（對訓練集內的雜交種，結果等於 GPC）
    Gm = Zn @ (Z.T @ evec[:, :kG]) / (2 * (pfreq * (1 - pfreq)).sum()) / np.sqrt(ev[:kG])
    return np.column_stack([model.predict(sc.transform(design_from(np.asarray(tst), Gm, np.repeat(EPC.loc[[e]].values, len(Gm), 0))))
                            for e in targets])


ENV_COLS = ["pred_adv_target_env", "pred_sd_across_envs", "pred_worst_env_adv"]
env_stats = lambda A: np.column_stack([A.mean(1), A.std(1), A.min(1)])
if os.path.exists(f"{OUT}/ranking_untested_combos_top30.csv") and "Pg" in globals():
    # 新組合：與表 9 相同的定義（比該環境所有雜交種平均多幾 Mg/ha）
    if len(new_top):
        new_top = new_top.copy(); new_top[ENV_COLS] = env_stats(predict_new(new_top.parent1.values, new_top.tester.values))
        # 測交種在幾個目標環境有實際試驗（≥5 個雜交種）；0 代表測交種×環境的部分完全是外推
        n_obs = d[d.study_id.isin(targets)].assign(t=lambda x: germ.parent2.reindex(x.germplasm_id).values).groupby(["t", "study_id"]).size()
        new_top["tester_n_target_envs"] = new_top.tester.map(n_obs[n_obs >= 5].groupby("t").size()).fillna(0).astype(int)
        new_top.to_csv(f"{OUT}/ranking_untested_combos_top30.csv", index=False)
    # 自交系：現有雜交種配到的測交種不同，直接平均會讓配到強測交種者占便宜。
    # 因此讓每個自交系都與同一組測交種虛擬配對、取平均，再減去全部自交系在該環境的平均。
    common = [t for t in main_testers if t in testers and t in p2v.index]
    if common:
        A = np.mean([predict_new(np.array(lines_), np.repeat(t, len(lines_))) for t in common], axis=0)
        top_lines = top_lines.join(pd.DataFrame(env_stats(A - A.mean(0)), index=lines_, columns=ENV_COLS))
        top_lines.to_csv(f"{OUT}/ranking_lines_top30.csv", index_label="parent1")
hyb = pd.DataFrame({"parent1": germ.parent1.values, "tester": germ.parent2.values,
                    "pred_adv_vs_env_mean_2021": P.mean(1), "pred_sd_across_envs": P.std(1),
                    "pred_worst_env_adv": P.min(1), "YLD_rel": gebv.YLD_rel.values,
                    "DTA_pred": gebv.DTA_pred.values, "MOI_pred": gebv.MOI_pred.values,
                    "YLD_blue_observed": blue.YLD.values, "n_env_observed": blue.YLD_nenv.values}, index=H)
hyb["stability_rank"] = hyb.pred_sd_across_envs.rank()
hyb = hyb[hyb.YLD_rel.notna()]  # 只排有 ≥2 個環境資料、可靠度可估的雜交種
hyb = hyb.sort_values("pred_adv_vs_env_mean_2021", ascending=False)
hyb["rank"] = np.arange(1, len(hyb) + 1)
hyb.to_csv(f"{OUT}/ranking_hybrids_all.csv")
hyb.head(30).to_csv(f"{OUT}/ranking_hybrids_top30.csv")
pd.DataFrame(P, index=H, columns=targets).round(3).to_csv(f"{OUT}/hybrid_by_env_2021_predictions.csv")
json.dump({"h2": {t: round(float(gebv[t + "_h2"].iloc[0]), 3) for t in ["YLD", "DTA", "PH", "MOI"]},
           "dta_limit_g": round(float(dta_limit), 3), "n_lines": int(len(line)), "n_lines_flowering_ok": int(line.flowering_ok.sum()),
           "target_envs_2021": targets, "corr_top_line_index_vs_obs": None,
           "selection": SEL, "n_env_distinct": True},
          open(f"{OUT}/ranking_meta.json", "w"), ensure_ascii=False, indent=1)
print(top_lines.head(15).round(3).to_string()); print(hyb.head(15).round(3).to_string()); print(tester_eff)
