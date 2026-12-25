"""各地區排名：讓每個種過試驗的地點有自己的預測值與名次（只在 project.json 設定 by_location 時執行；目前由地端版使用）。

當地預測值 = 整體預測值 + 當地偏差 + 當地平均水準
  整體預測值：project_analyze.py 用全部地點算出的預測
  當地偏差  ：某材料在這個地點「長年」比整體預測好或差多少。用當地的田間資料估計，並經由基因型向親緣相近的材料借用資訊
模型：r = 當年平均 + u（地點，σ²_u K）+ v（地點 × 年份，σ²_v K）+ e，r 是小區平均減去整體預測。
v 把「只在某一年出現」的差異分出去，只有 u 會用在排名。σ²_u、σ²_v 由所有地點合併以 REML 估計，資料少的地點會自動往整體預測靠攏。
沒有使用氣象或土壤，所以不能預測沒種過試驗的地點，也不能預測某一年的特殊天候。

檢查：輪流藏起一整年，用其他年份預測該年各地點，比較「當地預測」和「整體預測」誰的 r 高。
輸出：by_location.csv（每個地點 × 材料）、locations.json（每個地點的資料量與檢查結果）
"""
import json, os
import numpy as np, pandas as pd
from scipy.linalg import cho_factor, cho_solve, solve_triangular
from scipy.optimize import minimize
from lib import EigenMM, env_blue

MIN_ENTRIES = 20   # 一場試驗至少要有這麼多材料，才用來估計當地偏差與檢查
MAX_REML = 1500    # 估變方時每個地點最多用這麼多筆（隨機抽，固定亂數種子）；預測仍用全部資料


def blocks(d, K):
    """d：loc、study_id、i（材料編號）、r。每個地點一組 (材料編號, r, 年份設計矩陣)"""
    d = d[d.groupby("study_id").i.transform("size") >= MIN_ENTRIES]
    out = {}
    for l, k in d.groupby("loc"):
        s = pd.factorize(k.study_id)[0]
        out[l] = (k.i.values, k.r.values, np.eye(s.max() + 1)[s])
    return out


def cov(K, i, Z, a, b):
    V = K[np.ix_(i, i)] * (a + b * (Z @ Z.T))
    V[np.diag_indices(len(i))] += 1
    return V


def variances(B, K):
    """各地點合併的 REML：回傳 σ²_u/σ²_e、σ²_v/σ²_e"""
    rng, S = np.random.default_rng(0), []
    for i, r, Z in B.values():
        if len(i) > MAX_REML:
            p = np.sort(rng.choice(len(i), MAX_REML, replace=False)); i, r, Z = i[p], r[p], Z[p]
            Z = Z[:, Z.any(0)]
        S.append((i, r, Z))

    def nll(p):
        a, b = np.exp(p); q = n = ld = 0
        for i, r, Z in S:
            c = np.linalg.cholesky(cov(K, i, Z, a, b))
            w = solve_triangular(c, np.column_stack([Z, r]), lower=True, check_finite=False)
            Zw, rw = w[:, :-1], w[:, -1]; A = Zw.T @ Zw; h = Zw.T @ rw
            q += rw @ rw - h @ np.linalg.solve(A, h); n += len(i) - Z.shape[1]
            ld += 2 * np.log(np.diag(c)).sum() + np.linalg.slogdet(A)[1]
        return 0.5 * (n * np.log(q / n) + ld)

    x = minimize(nll, [-2, -2], method="Nelder-Mead", bounds=[(-9, 3)] * 2, options={"xatol": 0.15, "fatol": 0.3, "maxfev": 45}).x
    return np.exp(x)


def deviations(B, K, a, b):
    """每個地點對全部材料的長年偏差 u，以及當地各年的平均水準"""
    out = {}
    for l, (i, r, Z) in B.items():
        V = cho_factor(cov(K, i, Z, a, b), overwrite_a=True)
        ViZ = cho_solve(V, Z)
        m = np.linalg.solve(Z.T @ ViZ, ViZ.T @ r)
        out[l] = (a * K[:, i] @ cho_solve(V, r - Z @ m), float(m.mean()))
    return out


def overall(d, K, C):
    """只用 d 的資料重算整體預測（GBLUP），供藏年份檢查"""
    b, _ = env_blue(d, "y")
    ok = np.asarray(b.index); y = b.values
    use = np.r_[True, [3 <= C[ok, 1].sum() <= len(ok) - 3]] if C.shape[1] > 1 else np.array([True])
    mm = EigenMM(K[np.ix_(ok, ok)], C[ok][:, use]).fit(y)
    return C[:, use] @ mm.beta + K[:, ok] @ (mm.U @ ((mm.yt - mm.Ct @ mm.beta) / (mm.S + mm.delta)))


def corr(a, b):
    return float(np.corrcoef(a, b)[0, 1]) if len(a) >= 3 and np.std(a) > 0 and np.std(b) > 0 else None


def scores(y, base, local, tester):
    """一場試驗的 r：整場一起算，以及同一測交種（至少 10 個材料）內計算再平均"""
    out = {"n": len(y), "r_overall": corr(y, base), "r_local": corr(y, local)}
    g = [tester == t for t in pd.unique(tester) if t and (tester == t).sum() >= 10]
    for k, p in [("overall", base), ("local", local)]:
        r = [(c, s.sum()) for s in g if (c := corr(y[s], p[s])) is not None]
        out[f"rt_{k}"] = float(np.average([a for a, _ in r], weights=[b for _, b in r])) if r else None
    return out


def average(rows):
    """多場試驗的 r 依材料數加權平均"""
    out = {"n_check": len(rows)}
    for k in ("r_overall", "r_local", "rt_overall", "rt_local"):
        v = [(x[k], x["n"]) for x in rows if x[k] is not None]
        out[k] = float(np.average([a for a, _ in v], weights=[b for _, b in v])) if v else None
    return out


def status(c):
    """checked：藏年份檢查中，當地預測比整體預測準；not_better：沒有比較準；unchecked：只有一年資料，無法檢查"""
    if not c["n_check"] or c["r_local"] is None or c["r_overall"] is None: return "unchecked"
    return "checked" if c["r_local"] > max(c["r_overall"], 0) else "not_better"


def run(out, plots, trials, ids, info, K, C, rank, used, note):
    """rank：project_analyze 的排名表（以材料代號為索引）；used：{性狀: 選拔權重}"""
    ix = pd.Series(np.arange(len(ids)), index=ids)
    d0 = plots[plots.germplasm_id.isin(ids)]
    d0 = d0.assign(i=ix[d0.germplasm_id].values, loc=trials.location[d0.study_id].values, year=trials.year[d0.study_id].values)
    d0 = d0[d0["loc"] != ""]
    tester = np.where(info.type == "hybrid", info.parent2, "")
    # 只排名田間試驗種過的類型（例如玉米只種雜交種，就不替自交系親本排各地名次）
    kinds = info.type.iloc[np.unique(d0.i)].value_counts()
    show = info.type.isin(kinds[kinds >= MIN_ENTRIES].index).values
    if os.path.exists(f"{out}/targets.json"):  # 有指定要預測的材料時，只排名這些材料
        show &= ids.isin(json.load(open(f"{out}/targets.json", encoding="utf-8")))
    locs, pred, index = {}, {}, {}
    for t, w in used.items():
        d = d0[["study_id", "loc", "year", "i"]].assign(y=d0[t]).dropna().groupby(["study_id", "loc", "year", "i"], as_index=False).y.mean()
        base = rank[f"{t}_pred"].loc[ids].values
        B = blocks(d.assign(r=d.y - base[d.i.values]), K)
        if not B: continue
        a, b = variances(B, K)
        dev = deviations(B, K, a, b)
        check = {l: [] for l in B}
        years = sorted(d.year.unique())
        for yr in years if len(years) > 1 else []:  # 變方比沿用全部資料的估計值（只有兩個數字，由所有地點共用）
            tr, te = d[d.year != yr], d[d.year == yr]
            if tr.i.nunique() < MIN_ENTRIES: continue
            m = overall(tr, K, C)
            past = blocks(tr.assign(r=tr.y - m[tr.i.values]), K)
            u = deviations({l: v for l, v in past.items() if l in set(te["loc"])}, K, a, b)
            for _, k in te.groupby("study_id"):
                l = k["loc"].iloc[0]
                if l in u and len(k) >= MIN_ENTRIES:
                    i = k.i.values; check[l].append(scores(k.y.values, m[i], (m + u[l][0])[i], tester[i]))
        sd = base.std() or 1
        for l, (u, level) in dev.items():
            k = d[d["loc"] == l]; c = average(check[l])
            locs.setdefault(l, {})[t] = {"years": sorted(k.year.unique()), "n_entries": int(k.i.nunique()), "status": status(c), **c}
            pred.setdefault(l, {})[t] = base + u + level
            index[l] = index.get(l, 0) + w * (base + u - base.mean()) / sd  # 與整體選拔指數同一把尺，才能直接比較
        print(f"各地區 {t}：{len(B)} 個地點；變方比 地點 {a:.2f}、地點×年份 {b:.2f}", flush=True)
    full = [l for l in locs if len(locs[l]) == len(used)]
    lost = sorted(set(d0["loc"]) - set(full))
    if lost: note(f"{len(lost)} 個地點的選拔性狀資料太少（每場試驗至少需 {MIN_ENTRIES} 個材料），沒有各地區排名：{'、'.join(lost)}")
    if not full or not show.any(): return False
    names = ids[show]
    whole = rank.selection_index.loc[names].rank(ascending=False, method="first").astype(int).values
    grown = d0.groupby(["loc", "i"]).study_id.nunique()
    rows = []
    for l in sorted(full):
        x = pd.DataFrame({"location": l, "germplasm_id": names, "parent1": info.parent1.values[show], "parent2": info.parent2.values[show],
                          "local_index": index[l][show], "overall_rank": whole,
                          "n_local_trials": grown[l].reindex(np.where(show)[0]).fillna(0).astype(int).values})
        for t in used: x[f"{t}_local"] = pred[l][t][show]
        x = x.sort_values("local_index", ascending=False); x.insert(1, "local_rank", np.arange(1, len(x) + 1))
        rows.append(x)
    pd.concat(rows).round(4).to_csv(f"{out}/by_location.csv", index=False, encoding="utf-8-sig")
    json.dump({"locations": [{"location": l, "traits": locs[l]} for l in sorted(full)]},
              open(f"{out}/locations.json", "w", encoding="utf-8"), ensure_ascii=False, allow_nan=False)
    return True
