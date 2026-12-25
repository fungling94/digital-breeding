"""各地區排名：讓每個種過試驗的地點有自己的預測值與名次（只在 project.json 設定 by_location 時執行；目前由地端版使用）。

當地預測值 = 整體預測值 + 當地偏差 + 當地平均水準
  整體預測值：project_analyze.py 用全部地點算出的預測
  當地偏差  ：某材料在這個地點「長年」比整體預測好或差多少。用當地的田間資料估計，並經由基因型向親緣相近的材料借用資訊
模型：r = 當年平均 + u（地點，σ²_u K）+ v（地點 × 年份，σ²_v K）+ e，r 是小區平均減去整體預測。
v 把「只在某一年出現」的差異分出去，只有 u 會用在排名。σ²_u、σ²_v 由所有地點合併以 REML 估計，資料少的地點會自動往整體預測靠攏。
種過試驗的地點不使用氣象：G2F 玉米實測加入每日氣象或土壤後，2021 年各地的 r 沒有提高（產量 0.300 → 0.296）。

沒種過試驗、但有每日氣象的地點，改用氣象推估當地偏差：
  r = 當年平均 + u（地點）+ w（氣象相似度 × K）+ v（地點 × 年份）+ e，氣象越像的試驗，基因型的表現型態越像。

檢查：輪流藏起一整年，用其他年份預測該年各地點，比較「當地預測」和「整體預測」誰的 r 高。
輸出：by_location.csv（每個地點 × 材料）、locations.json（每個地點的資料量與檢查結果）
"""
import json, os
import numpy as np, pandas as pd
from scipy.linalg import cho_factor, cho_solve, solve_triangular
from scipy.optimize import minimize
from lib import EigenMM, env_blue

MIN_ENTRIES = 20   # 一場試驗至少要有這麼多材料，才用來估計當地偏差與檢查
MIN_SITES = 8      # 至少要有這麼多個「有氣象又有試驗」的地點，才用氣象推估沒種過的地點
SOLVE_DIM = 4000   # 氣象模型的方程式大小上限（試驗數 × 基因型主成分數）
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


# ---------- 沒種過試驗的地點：每日氣象 ----------
def season(k):
    """一場試驗的每日氣象 → 指標。依累積有效積溫（10–30°C）把生長季分成四段，各段計算溫度、高溫日、雨量、日射等"""
    k = k.sort_values("date").reset_index(drop=True)
    if len(k) < 30 or k.tmax_c.isna().all() or k.tmin_c.isna().all(): return None
    t = k[["tmax_c", "tmin_c"]].interpolate(limit_direction="both")
    heat = (t.clip(10, 30).mean(axis=1) - 10).cumsum().values
    part = np.minimum((heat / heat[-1] if heat[-1] > 0 else np.arange(1, len(k) + 1) / len(k)) * 4, 3).astype(int)
    m = t.mean(axis=1); vpd = 0.6108 * np.exp(17.27 * m / (m + 237.3)) * (1 - k.rh_pct / 100)
    day = pd.DataFrame({"tmax": t.tmax_c, "tmin": t.tmin_c, "hot": (t.tmax_c > 32) * 1.0, "dry": (k.precip_mm < 1).where(k.precip_mm.notna()) * 1.0,
                        "solar": k.solar_mj, "vpd": vpd}).astype(float)
    f = day.groupby(part).mean()
    f["rain"] = np.log1p(k.precip_mm.groupby(part).sum(min_count=1)); f["days"] = pd.Series(part).value_counts()
    return {f"{c}{q}": f[c].get(q, np.nan) for c in f for q in range(4)}


def seasons(weather):
    w = weather.copy()
    for c in ("tmax_c", "tmin_c", "precip_mm", "solar_mj", "rh_pct"):
        w[c] = pd.to_numeric(w[c], errors="coerce") if c in w else np.nan
    f = {s: season(k) for s, k in w.groupby("study_id")}
    return pd.DataFrame({s: x for s, x in f.items() if x}).T.astype(float)


def similarity(F, train):
    """氣象相似度矩陣；標準化只用訓練試驗的平均與標準差"""
    a = F.loc[train]
    Z = ((F - a.mean()) / a.std().replace(0, np.nan)).clip(-3, 3).dropna(axis=1, how="all").fillna(0).values
    return Z @ Z.T / Z.shape[1]


class Joint:
    """所有試驗一起解。基因型以 K 的主成分 P 表示，每場試驗的偏差係數 β_e ~ N(0, S ⊗ I)，S 是試驗之間的共變方（以 σ²_e 為單位）"""

    def __init__(self, d, envs, P):
        k = P.shape[1]
        self.D, self.h, self.yy, self.n = np.zeros((len(envs), k, k)), np.zeros((len(envs), k)), 0.0, 0
        for j, e in enumerate(envs):
            x = d[d.study_id == e]
            A = P[x.i.values]; A = A - A.mean(0); y = x.r.values - x.r.mean()
            self.D[j], self.h[j] = A.T @ A, A.T @ y
            self.yy += y @ y; self.n += len(x) - 1

    def solve(self, S):
        L = np.linalg.cholesky(S + 1e-8 * np.eye(len(S)))
        E, k = self.h.shape
        LD = np.einsum("ea,eij->eaij", L, self.D)
        M = np.einsum("eaij,eb->aibj", LD, L, optimize=True).reshape(E * k, E * k)
        M[np.diag_indices(E * k)] += 1
        c = cho_factor(M, lower=True, overwrite_a=True, check_finite=False)
        h = (L.T @ self.h).ravel(); g = cho_solve(c, h)
        return np.linalg.solve(L.T, g.reshape(E, k)), 0.5 * (self.n * np.log((self.yy - h @ g) / self.n) + 2 * np.log(np.diag(c[0])).sum())


class Weather:
    """用氣象相似度推估沒種過的地點。d 只含有氣象的試驗；F 每列一場試驗，或一個沒種過的地點"""

    def __init__(self, d, F, K):
        k = max(10, min(60, SOLVE_DIM // d.study_id.nunique()))
        ev, U = np.linalg.eigh(K)
        self.d, self.F, self.K = d, F, K
        self.P = U[:, ::-1][:, :k] * np.sqrt(np.clip(ev[::-1][:k], 0, None))
        self.loc = d.groupby("study_id")["loc"].first()

    def parts(self, envs):
        l = self.loc[envs].values
        return (l[:, None] == l[None]).astype(float), np.eye(len(envs))

    def fit(self, base):
        envs = sorted(self.d.study_id.unique())
        J = Joint(self.d.assign(r=self.d.y - base[self.d.i.values]), envs, self.P)
        (L, I), W = self.parts(envs), similarity(self.F.loc[envs], envs)
        f = lambda p: J.solve(np.exp(p[0]) * L + np.exp(p[1]) * I + np.exp(p[2]) * W)[1]
        self.v = np.exp(minimize(f, [-2, -2, -2], method="Nelder-Mead", bounds=[(-9, 3)] * 3, options={"xatol": 0.2, "fatol": 0.3, "maxfev": 45}).x)
        return self

    def predict(self, d, base, to):
        """用 d 的試驗估計，推估 to（F 的列名）的當地偏差，回傳 {列名: 每個材料的偏差}"""
        envs = sorted(d.study_id.unique()); n = len(envs)
        L, I = self.parts(envs); W = similarity(self.F.loc[envs + to], envs)
        b, _ = Joint(d.assign(r=d.y - base[d.i.values]), envs, self.P).solve(self.v[0] * L + self.v[1] * I + self.v[2] * W[:n, :n])
        return dict(zip(to, (self.v[2] * W[n:, :n] @ b) @ self.P.T))

    def check(self, C, tester):
        """模擬「新地點、新年份」：同時藏起一年與一部分地點，用其餘試驗預測藏起來的試驗"""
        d, out = self.d, []
        locs = sorted(d["loc"].unique()); fold = dict(zip(locs, np.random.default_rng(0).permutation(len(locs)) % 5))
        q, years = d["loc"].map(fold), sorted(d.year.unique())
        for yr in years:
            for f in range(5):
                hide = (q == f) & (d.year == yr)
                tr = d[(q != f) & ((d.year != yr) | (len(years) == 1))]
                if not hide.any() or tr["loc"].nunique() < 4 or tr.i.nunique() < MIN_ENTRIES: continue
                te = d[hide]; m = overall(tr[["study_id", "i", "y"]], self.K, C)
                u = self.predict(tr, m, sorted(te.study_id.unique()))
                for s, k in te.groupby("study_id"):
                    i = k.i.values; out.append(scores(k.y.values, m[i], (m + u[s])[i], tester[i]))
        return average(out)


def new_sites(trials, weather, d):
    """沒有田間資料、但有每日氣象的地點。回傳（指標表, 沒種過的地點）；同一地點有多年氣象時取平均"""
    F = seasons(weather[weather.study_id.isin(trials.index)])
    if F.empty: return F, []
    l = trials.location[F.index]
    sites = sorted(set(l[l != ""]) - set(d["loc"]))
    if sites: F = pd.concat([F, F[l.isin(sites).values].groupby(l[l.isin(sites)].values).mean().rename(index=lambda x: ("地點", x))])
    return F, sites


def status(c):
    """checked：藏年份檢查中，當地預測比整體預測準；not_better：沒有比較準；unchecked：只有一年資料，無法檢查；weather：沒種過，用氣象推估"""
    if not c["n_check"] or c["r_local"] is None or c["r_overall"] is None: return "unchecked"
    return "checked" if c["r_local"] > max(c["r_overall"], 0) else "not_better"


def run(out, plots, trials, ids, info, K, C, rank, used, note, weather=None):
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
    locs, pred, index, hidden = {}, {}, {}, {}
    F, sites = new_sites(trials, weather, d0) if weather is not None else (None, [])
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
        if sites:
            dw = d[d.study_id.isin(F.index) & (d.groupby("study_id").i.transform("size") >= MIN_ENTRIES)]
            if dw["loc"].nunique() >= MIN_SITES:
                M = Weather(dw, F, K).fit(base); u = M.predict(dw, base, [("地點", l) for l in sites])
                hidden[t] = M.check(C, tester)
                for l in sites:
                    v = u["地點", l]
                    locs.setdefault(l, {})[t] = {"years": [], "n_entries": 0, "status": "weather", **average([])}
                    pred.setdefault(l, {})[t] = base + v
                    index[l] = index.get(l, 0) + w * (base + v - base.mean()) / sd
                print(f"氣象推估 {t}：{len(sites)} 個沒種過的地點；變方比 地點 {M.v[0]:.2f}、地點×年份 {M.v[1]:.2f}、氣象 {M.v[2]:.2f}", flush=True)
            else: note(f"有氣象又有試驗的地點不到 {MIN_SITES} 個，沒有用氣象推估沒種過的地點")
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
                          "n_local_trials": grown[l].reindex(np.where(show)[0]).fillna(0).astype(int).values if l in grown else 0})
        for t in used: x[f"{t}_local"] = pred[l][t][show]
        x = x.sort_values("local_index", ascending=False); x.insert(1, "local_rank", np.arange(1, len(x) + 1))
        rows.append(x)
    pd.concat(rows).round(4).to_csv(f"{out}/by_location.csv", index=False, encoding="utf-8-sig")
    json.dump({"locations": [{"location": l, "traits": locs[l]} for l in sorted(full)], "weather_check": hidden},
              open(f"{out}/locations.json", "w", encoding="utf-8"), ensure_ascii=False, allow_nan=False)
    return True
