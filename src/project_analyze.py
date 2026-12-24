"""專案流程步驟 2：通用分析（不限作物、性狀、染色體數；自交系、族群個體或雜交種皆可）。

輸入：project_fetch.py 產生的 project.json 與 data/*.gz（只有本專案的資料）
流程：基因型品管 → 各試驗遺傳力 → 跨環境 BLUE → GWAS（LOCO 混合模型）→ GBLUP 與貝氏模型（BayesA／B／Cπ）交叉驗證比較 → 全部材料排名 → 建議雜交組合
輸出：result.json（網頁顯示用）、ranking.csv、crosses.csv、gwas_regions.csv、blue.csv、manhattan.png
用法：python3 project_analyze.py <輸出資料夾>
"""
import csv, gzip, io, itertools, json, logging, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd
from scipy import stats
from scipy.sparse import csr_matrix, hstack
from scipy.sparse.linalg import lsqr
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bayes
from lib import EigenMM, gblup_predict

OUT = sys.argv[1]
MIN_TRAIN, MIN_CV, MIN_GWAS = 20, 30, 50
REGION_BP = 2_000_000
CV_REPS, CV_ITER = 4, 3000
BAYES_MARKERS = 5000    # 貝氏模型的標記上限；超過時依物理位置等距抽稀（GBLUP 與 GWAS 仍用全部標記）
BAYES_BUDGET = 2.5e12   # 貝氏交叉驗證的總運算量上限（材料 × 標記 × 取樣次數），4 核心約 10–15 分鐘（實測 1.7e12 約 7 分鐘）；超過時先減少重複次數，再減少標記
MIN_GAIN = 0.02         # 貝氏模型的 r 至少要比 GBLUP 高這麼多、且每次重複都較高，排名才改用貝氏模型
pj = json.load(open(f"{OUT}/project.json"))
DS = pj["datasets"]
warn = []


def stop(msg):
    print("分析停止：" + msg, flush=True)
    raise SystemExit(1)


def note(msg):
    warn.append(msg); print("注意：" + msg, flush=True)


need = {"germplasm": "品系名錄", "genotype": "基因型", "trials": "試驗場次", "plots": "小區觀測", "traits": "性狀定義"}
if "genotype" in DS and DS["genotype"]["file_format"] == "csv":
    need["marker_map"] = "標記物理圖譜"
miss = [v for k, v in need.items() if k not in DS]
if miss:
    stop("缺少必要資料集：" + "、".join(miss))


def open_text(name):
    return io.TextIOWrapper(gzip.open(DS[name]["path"], "rb"), encoding="utf-8-sig", newline="")


def csv_reader(name):
    f = open_text(name)
    first = f.readline(); f.seek(0)
    return csv.reader(f, delimiter="\t" if first.count("\t") > first.count(",") else ",")


def table(name):
    """讀 CSV，依上傳時的欄位對照改成標準欄名；全部先當文字，再各自轉型"""
    rows = [r for r in csv_reader(name) if any(c.strip() for c in r)]
    hdr = [h.strip() for h in rows[0]]
    df = pd.DataFrame([(r + [""] * len(hdr))[:len(hdr)] for r in rows[1:]], columns=hdr)
    df = df.apply(lambda s: s.str.strip())
    ren = {src: std for std, src in DS[name]["column_map"].items()}
    return df.rename(columns=ren)


# ---------- 品系、試驗、小區 ----------
germ = table("germplasm").drop_duplicates("germplasm_id").set_index("germplasm_id")
for c in ["type", "parent1", "parent2"]:
    if c not in germ: germ[c] = ""
germ["type"] = germ.type.str.lower()
trials = table("trials").drop_duplicates("study_id").set_index("study_id")
plots = table("plots")
traits_def = table("traits").drop_duplicates("trait_id").set_index("trait_id")
TR = []
for t in DS["plots"]["trait_columns"]:
    if t not in plots: continue
    plots[t] = pd.to_numeric(plots[t], errors="coerce")
    if plots[t].notna().any(): TR.append(t)
if not TR:
    stop("小區觀測表沒有可用的數值性狀")
bad = ~plots.study_id.isin(trials.index)
if bad.any(): note(f"{int(bad.sum())} 個小區的試驗代號不在試驗場次表，已略過")
bad_g = ~plots.germplasm_id.isin(germ.index)
if bad_g.any(): note(f"{int(bad_g.sum())} 個小區的品系代號不在品系名錄，已略過")
plots = plots[~bad & ~bad_g]
if plots.empty:
    stop("沒有任何小區能同時對上試驗場次與品系名錄，請檢查代號是否一致")

# ---------- 基因型 ----------
if DS["genotype"]["file_format"] == "vcf":
    LUT = {a + s + b: int(a) + int(b) for a in "01" for b in "01" for s in "/|"}
    chrom, pos, mid, rows, multi = [], [], [], [], 0
    samples = None
    with open_text("genotype") as f:
        for line in f:
            if line.startswith("##") or not line.strip(): continue
            p = line.rstrip("\r\n").split("\t")
            if line.startswith("#CHROM"):
                samples = [s.strip() for s in p[9:]]; continue
            if samples is None: stop("VCF 缺少 #CHROM 標題列")
            if "," in p[4]: multi += 1; continue
            rows.append(np.fromiter((LUT.get(g[:3], -1) for g in p[9:]), dtype=np.int8, count=len(samples)))
            chrom.append(p[0]); pos.append(int(p[1])); mid.append(p[2] if p[2] not in ("", ".") else f"{p[0]}_{p[1]}")
    if not rows: stop("VCF 沒有可用的雙對偶位點")
    M = np.vstack(rows).T; del rows
    if multi: note(f"VCF 有 {multi:,} 個多對偶位點，已略過")
    chrom, pos, mid = np.array(chrom, dtype=str), np.array(pos, dtype=np.int64), np.array(mid, dtype=str)
else:
    rd = csv_reader("genotype")
    mid = np.array([h.strip() for h in next(rd)[1:]], dtype=str)
    LUT = {"0": 0, "1": 1, "2": 2}
    samples, rows = [], []
    for r in rd:
        if not any(r): continue
        samples.append(r[0].strip())
        g = np.full(len(mid), -1, dtype=np.int8)
        v = r[1:len(mid) + 1]
        g[:len(v)] = [LUT.get(x.strip(), -1) for x in v]
        rows.append(g)
    if not rows: stop("基因型檔沒有資料列")
    M = np.vstack(rows); del rows
    mm = table("marker_map").drop_duplicates("marker_id").set_index("marker_id")
    known = np.isin(mid, mm.index)
    if not known.all(): note(f"{int((~known).sum()):,} 個標記在標記物理圖譜中找不到位置，已略過")
    M, mid = M[:, known], mid[known]
    if not len(mid): stop("沒有任何標記能對上標記物理圖譜")
    chrom = mm.chrom.loc[mid].values.astype(str)
    pos = pd.to_numeric(mm.pos.loc[mid], errors="coerce").fillna(0).astype(np.int64).values

samples = pd.Index(samples)
if samples.duplicated().any():
    note(f"基因型檔有 {int(samples.duplicated().sum())} 個重複樣本，只保留第一筆")
    M, samples = M[~samples.duplicated()], samples[~samples.duplicated()]
inreg = samples.isin(germ.index)
if not inreg.all(): note(f"{int((~inreg).sum())} 個基因型樣本不在品系名錄，已略過")
M, samples = M[inreg], samples[inreg]
if not len(samples): stop("基因型檔的樣本名稱都對不上品系名錄，請檢查代號是否一致")
n_marker_in = M.shape[1]
smiss = (M < 0).mean(1)
if (smiss > 0.5).any():
    note(f"{int((smiss > 0.5).sum())} 個樣本缺值超過 50%，已略過：" + "、".join(samples[smiss > 0.5][:5]))
    M, samples = M[smiss <= 0.5], samples[smiss <= 0.5]
if not len(samples): stop("所有樣本的基因型缺值都超過 50%")
cnt = (M >= 0).sum(0)
p = np.where(M < 0, 0, M).sum(0) / np.maximum(cnt, 1) / 2
maf = np.minimum(p, 1 - p)
keep = (cnt >= 0.8 * len(samples)) & (maf >= 0.05)
if keep.sum() < 50:
    stop(f"品管後只剩 {int(keep.sum())} 個標記（門檻：缺失率 ≤ 20%、次要對偶基因頻率 ≥ 5%），至少需要 50 個")
M, chrom, pos, mid, p = M[:, keep], chrom[keep], pos[keep], mid[keep], p[keep]
X = M.astype(np.float32)
for s in range(0, X.shape[1], 20000):
    b = X[:, s:s + 20000]; m = b < 0
    b[m] = np.broadcast_to(2 * p[s:s + 20000], b.shape)[m]
del M
# 雜交種若沒有自己的基因型、但雙親都有，就以雙親平均推算
sidx = pd.Series(np.arange(len(samples)), index=samples)
hy = germ[(germ.type == "hybrid") & ~germ.index.isin(samples) & germ.parent1.isin(samples) & germ.parent2.isin(samples)]
if len(hy):
    X = np.vstack([X, (X[sidx[hy.parent1].values] + X[sidx[hy.parent2].values]) / 2])
ids = samples.append(pd.Index(hy.index))
info = germ.loc[ids]
n, m = X.shape
print(f"基因型：{n} 個材料 × {m} 個標記（原始 {n_marker_in}）", flush=True)

natural = lambda s: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s)]
CHR = sorted(set(chrom), key=lambda c: [(0, x) if isinstance(x, int) else (1, x) for x in natural(c)])
X -= X.mean(0)  # 之後 X 皆為置中矩陣
ZZ = {c: X[:, chrom == c] @ X[:, chrom == c].T for c in CHR}
ZZ = {c: v.astype(np.float64) for c, v in ZZ.items()}
ZZ_all = sum(ZZ.values())
scale = np.trace(ZZ_all) / n  # 對角線平均為 1，變方比例即可直接解讀為遺傳率
G = ZZ_all / scale
is_h = (info.type == "hybrid").values.astype(float)
group = np.where(is_h == 1, info.parent1.values, ids.values)  # 交叉驗證分組：同一母本的材料放同一組，避免資訊洩漏

# ---------- 各試驗遺傳力、BLUE ----------


def env_h2(d):
    k = d.groupby("germplasm_id")[d.columns[-1]]
    d = d[k.transform("size") >= 2]
    if d.germplasm_id.nunique() < 10: return None
    v = d.columns[-1]; k = d.groupby("germplasm_id")[v]
    r = k.size().mean()
    msg = (k.size() * (k.mean() - d[v].mean()) ** 2).sum() / (k.ngroups - 1)
    mse = ((d[v] - k.transform("mean")) ** 2).sum() / (len(d) - k.ngroups)
    sg = max((msg - mse) / r, 0)
    return float(sg / (sg + mse / r)) if sg + mse > 0 else None


blue, envs = {}, []
for t in TR:
    d = plots[["study_id", "germplasm_id", t]].dropna()
    for e, de in d.groupby("study_id"):
        mad = (de[t] - de[t].median()).abs().median() * 1.4826
        odd = int(((de[t] - de[t].median()).abs() > 6 * mad).sum()) if mad > 0 and len(de) >= 20 else 0
        envs.append({"study_id": e, "trait": t, "n_plots": int(len(de)), "n_entries": int(de.germplasm_id.nunique()),
                     "mean": float(de[t].mean()), "h2": env_h2(de), "n_extreme": odd})
    em = d.groupby(["study_id", "germplasm_id"])[t].mean().reset_index()
    gi, gc = pd.factorize(em.germplasm_id); ei, ec = pd.factorize(em.study_id)
    k = np.arange(len(em)); one = np.ones(len(em))
    A = hstack([csr_matrix((one, (k, gi)), shape=(len(em), len(gc))),
                csr_matrix((one, (k, ei)), shape=(len(em), len(ec)))[:, 1:]]).tocsr()
    sol = lsqr(A, em[t].values, atol=1e-10, btol=1e-10, iter_lim=20000)[0]
    blue[t] = pd.Series(sol[:len(gc)] + np.r_[0.0, sol[len(gc):]].mean(), index=gc)
    blue[t + "_nenv"] = em.groupby("germplasm_id").size().reindex(gc)
nx = sum(e["n_extreme"] for e in envs)
if nx: note(f"{nx} 筆觀測值與同試驗中位數差距極大（穩健 z > 6）。系統沒有刪除，請確認是否為輸入錯誤")
blue = pd.DataFrame(blue)
blue.index.name = "germplasm_id"
blue.to_csv(f"{OUT}/blue.csv", encoding="utf-8-sig")
B = blue.reindex(ids)
no_geno = int((~blue.index.isin(ids)).sum())
if no_geno: note(f"{no_geno} 個有田間資料的材料沒有基因型（本身或雙親），不納入模型訓練")

# ---------- 各性狀：GWAS、交叉驗證、預測 ----------
weights = {t: float(w) for t, w in (pj["target"].get("weights") or {}).items() if t in TR and float(w) != 0}
if not weights:
    weights = {TR[0]: 1.0}; note(f"沒有設定選拔權重，暫以 {TR[0]} 越高越好排名")
name = lambda t: (traits_def.name.get(t) or t) if "name" in traits_def else t
unit = lambda t: (traits_def.unit.get(t) or "") if "unit" in traits_def else ""
undefd = [t for t in TR if t not in traits_def.index]
if undefd: note("下列性狀未在性狀定義表中定義：" + "、".join(undefd))
rank = pd.DataFrame({"type": info.type.values, "parent1": info.parent1.values, "parent2": info.parent2.values}, index=ids)
rank.index.name = "germplasm_id"
trait_out, regions_all, scan = [], [], {}
eig = {}


def mm_for(mask, C, c=None):
    """同一組樣本、同一條染色體的特徵分解只做一次"""
    k = (mask.tobytes(), c)
    if eig and next(iter(eig))[0] != k[0]: eig.clear()  # 樣本組合換了就釋放記憶體
    if k not in eig:
        K = ZZ_all if c is None else ZZ_all - ZZ[c]
        K = K[np.ix_(mask, mask)]
        eig[k] = EigenMM(K / (np.trace(K) / mask.sum()), C)
    eig[k].C = C
    return eig[k]


def cv_strata(h, tester):
    """準確度的分群：自交系一群；同一父本（測交種）配出至少 10 個雜交種時各自一群，其餘雜交種一群。
    分群計算 r 再加權平均，避免把自交系與雜交種、或不同測交種之間的平均差異算成準確度"""
    size = pd.Series(tester[h == 1]).value_counts()
    return np.array(["自交系" if not a else f"測交種 {b}" if b and size[b] >= 10 else "雜交種" for a, b in zip(h, tester)])


def cv_score(y, ph, strata):
    r = [(np.corrcoef(y[s], ph[s])[0, 1], s.sum()) for s in (strata == g for g in np.unique(strata))
         if s.sum() >= 10 and np.std(ph[s]) > 0 and np.std(y[s]) > 0]
    return float(np.average([a for a, _ in r], weights=[b for _, b in r])) if r else None


pcs = np.linalg.eigh(G)[1][:, ::-1][:, :3]
# 貝氏模型的運算量安排：由資料大小決定（不看實際秒數），同一份資料每次執行的結果才會相同
n_ok = [int(k) for k in B[TR].notna().sum() if k >= MIN_CV]
unit_cost = max(sum(n_ok), 1) * 0.8 * CV_ITER * 5 * len(bayes.MODELS)  # 每個標記、每次重複
m_bayes = max(min(m, BAYES_MARKERS, int(BAYES_BUDGET / unit_cost)), min(m, 1000))
reps = int(np.clip(BAYES_BUDGET / (unit_cost * m_bayes), 1, CV_REPS))
bk = bayes.thin_markers(chrom, pos, np.minimum(p, 1 - p), m_bayes)
Zb = np.ascontiguousarray(X[:, bk].T)
print(f"貝氏模型使用 {len(bk)} 個標記；交叉驗證重複 {reps} 次", flush=True)
pool = ThreadPoolExecutor(os.cpu_count() or 1)
for t in TR:
    y_all = B[t].values.astype(float)
    ok = ~np.isnan(y_all)
    o = {"id": t, "name": name(t), "unit": unit(t), "weight": weights.get(t, 0), "n": int(ok.sum()),
         "n_env": int(plots.loc[plots[t].notna(), "study_id"].nunique()), "h2": None, "cv_r": None, "cv_sd": None,
         "model": "GBLUP", "models": [], "cv_reps": reps, "cv_testers": 0,
         "lambda": None, "n_sig": None, "regions": []}
    trait_out.append(o)
    if ok.sum() < MIN_TRAIN or np.nanstd(y_all) == 0:
        o["skipped"] = f"同時有基因型與田間資料的材料只有 {int(ok.sum())} 個，至少需要 {MIN_TRAIN} 個" if ok.sum() < MIN_TRAIN else "所有材料數值相同"
        note(f"{name(t)}：{o['skipped']}，未建模")
        continue
    y = y_all[ok]
    both = 3 <= is_h[ok].sum() <= ok.sum() - 3  # 自交系與雜交種並存時，以固定效應吸收平均雜種優勢
    Call = np.column_stack([np.ones(n), is_h]) if both else np.ones((n, 1))
    # GBLUP：訓練於全部有資料的材料，預測所有有基因型的材料
    mm = mm_for(ok, Call[ok]).fit(y)
    ratio = np.trace(ZZ_all[np.ix_(ok, ok)]) / ok.sum()
    Kto = ZZ_all[:, ok] / ratio
    Ua = Kto @ mm.U
    g = Ua @ ((mm.yt - mm.Ct @ mm.beta) / (mm.S + mm.delta))
    rel = np.clip((Ua ** 2 / (mm.S + mm.delta)).sum(1) / np.clip(np.diag(ZZ_all) / ratio, 1e-9, None), 0, 1)
    rank[f"{t}_pred"] = Call @ mm.beta + g
    rank[f"{t}_rel"] = rel
    rank[f"{t}_blue"] = y_all
    rank[f"_{t}_g"] = rank[f"{t}_pred"]
    o["h2"] = float(mm.h2)
    # 交叉驗證：5 折、以母本分組、重複數次；所有模型用完全相同的分組
    ug = np.unique(group[ok])
    if ok.sum() >= MIN_CV and len(ug) >= 5:
        t0 = time.time()
        Co, Ko, Zo = Call[ok], G[np.ix_(ok, ok)], Zb[:, ok]
        strata = cv_strata(is_h[ok], info.parent2.values[ok]) if both or is_h[ok].all() else np.full(len(y), "全部")
        jobs = []
        ph = {k: np.empty((reps, len(y))) for k in ["GBLUP", *bayes.MODELS]}
        for rep in range(reps):
            fold = dict(zip(ug, np.random.default_rng(rep).permutation(len(ug)) % 5))
            f = np.array([fold[x] for x in group[ok]])
            for k in range(5):
                tr, te = np.where(f != k)[0], np.where(f == k)[0]
                ph["GBLUP"][rep, te] = gblup_predict(Ko, y, Co, tr, te)[0]
                jobs += [(b, rep, te, pool.submit(bayes.predict, b, Zo, y, Co, tr, te, n_iter=CV_ITER, seed=rep * 5 + k + 1))
                         for b in bayes.MODELS]
        for b, rep, te, job in jobs:
            ph[b][rep, te] = job.result()
        score = {k: [cv_score(y, v[i], strata) for i in range(reps)] for k, v in ph.items()}
        score = {k: v for k, v in score.items() if None not in v}
        o["cv_testers"] = int(sum(g.startswith("測交種") for g in np.unique(strata)))
        o["models"] = [{"model": k, "r": float(np.mean(v)), "sd": float(np.std(v)) if reps > 1 else None} for k, v in score.items()]
        if "GBLUP" in score:
            better = [k for k in score if k != "GBLUP" and np.mean(score[k]) - np.mean(score["GBLUP"]) >= MIN_GAIN
                      and all(np.greater(score[k], score["GBLUP"]))]
            if better: o["model"] = max(better, key=lambda k: np.mean(score[k]))
            o["cv_r"], o["cv_sd"] = next((x["r"], x["sd"]) for x in o["models"] if x["model"] == o["model"])
        if o["model"] != "GBLUP":  # 排名改用較準的貝氏模型；可靠度仍以 GBLUP 的親緣關係計算
            eff, fix, _, _ = bayes.fit(o["model"], Zo, y, Co, n_iter=3 * CV_ITER, burn=CV_ITER, seed=1)
            rank[f"{t}_pred"] = Call @ fix + eff @ Zb
            rank[f"_{t}_g"] = rank[f"{t}_pred"]
        print(f"{t} 模型比較（{time.time() - t0:.0f} 秒）：" + "、".join(f"{x['model']} {x['r']:.3f}" for x in o["models"])
              + f" → 採用 {o['model']}", flush=True)
    else:
        note(f"{name(t)}：材料少於 {MIN_CV} 個，無法可靠估計預測準確度")
    if ok.sum() < MIN_GWAS:
        note(f"{name(t)}：訓練材料只有 {int(ok.sum())} 個，遺傳率、可靠度與未種過材料的排名都不穩定，請勿單獨作為選拔依據")
    # GWAS
    if ok.sum() >= MIN_GWAS and len(CHR) >= 2:
        C = np.column_stack([Call, pcs])[ok]
        beta, pv = np.full(m, np.nan), np.ones(m)
        df = int(ok.sum()) - C.shape[1] - 1
        for c in CHR:
            on = np.where(chrom == c)[0]
            e = mm_for(ok, C, c).fit(y)
            A = np.linalg.pinv((e.Ct.T * e.w) @ e.Ct); CtW = e.Ct.T * e.w
            yr = e.yt - e.Ct @ (A @ (CtW @ e.yt))
            for s in range(0, len(on), 20000):
                j = on[s:s + 20000]
                Xt = e.U.T @ (X[np.ix_(ok, j)] - X[np.ix_(ok, j)].mean(0))
                Xr = Xt - e.Ct @ (A @ (CtW @ Xt))
                sxx = (Xr ** 2 * e.w[:, None]).sum(0); sxy = (Xr * (e.w * yr)[:, None]).sum(0)
                good = sxx > 1e-8 * ok.sum() / np.median(e.S + e.delta)
                bb = np.where(good, sxy / np.where(good, sxx, 1), np.nan)
                se = np.sqrt(np.clip((yr * e.w * yr).sum() - bb * sxy, 1e-300, None) / df / np.where(good, sxx, 1))
                beta[j] = bb; pv[j] = np.nan_to_num(2 * stats.t.sf(np.abs(bb / se), df), nan=1.0)
        o["lambda"] = float(np.median(stats.chi2.isf(np.clip(pv, 1e-300, 1), 1)) / stats.chi2.ppf(0.5, 1))
        order = np.argsort(pv); q = np.empty(m)
        q[order] = np.minimum(np.minimum.accumulate((pv[order] * m / np.arange(1, m + 1))[::-1])[::-1], 1)
        o["n_sig"] = int((q < 0.05).sum())
        scan[t] = pv
        regs = []
        for j in order[:max(o["n_sig"], 5)]:
            hit = next((r for r in regs if r["chrom"] == chrom[j] and abs(r["pos"] - pos[j]) <= REGION_BP), None)
            if hit:
                hit["n_snps"] += 1; hit["start"] = min(hit["start"], int(pos[j])); hit["end"] = max(hit["end"], int(pos[j]))
            else:
                regs.append({"marker": str(mid[j]), "chrom": str(chrom[j]), "pos": int(pos[j]), "start": int(pos[j]), "end": int(pos[j]),
                             "n_snps": 1, "p": float(pv[j]), "q": float(q[j]), "effect": float(np.nan_to_num(beta[j])),
                             "maf": float(min(p[j], 1 - p[j])),
                             "level": "強（Bonferroni）" if pv[j] < 0.05 / m else "中（FDR 5%）" if q[j] < 0.05 else "未達顯著，僅供參考"})
        o["regions"] = regs[:30]
        regions_all += [{"trait": t, **r} for r in regs]
    else:
        note(f"{name(t)}：材料少於 {MIN_GWAS} 個（或只有一條染色體），未進行 GWAS")
    print(f"{t}: n={o['n']} h2={o['h2']:.2f} cv_r={o['cv_r']} n_sig={o['n_sig']}", flush=True)

used = {t: w for t, w in weights.items() if f"_{t}_g" in rank}
if not used:
    stop("選拔目標的性狀都沒有足夠資料可以建模。" + "；".join(f"{o['name']}：{o['skipped']}" for o in trait_out if o.get("skipped")))
z = lambda s: (s - s.mean()) / (s.std() or 1)
rank["selection_index"] = sum(w * z(rank[f"_{t}_g"]) for t, w in used.items())
rank["n_env"] = B[[f"{t}_nenv" for t in used]].max(axis=1).fillna(0).astype(int).values
rank["tested"] = rank.n_env > 0
rank = rank.drop(columns=[c for c in rank if c.startswith("_")]).sort_values("selection_index", ascending=False)
rank.insert(0, "rank", np.arange(1, len(rank) + 1))
rank.round(4).to_csv(f"{OUT}/ranking.csv", encoding="utf-8-sig")
pd.DataFrame(regions_all, columns=["trait", "marker", "chrom", "pos", "start", "end", "n_snps", "p", "q", "effect", "maf", "level"]).to_csv(
    f"{OUT}/gwas_regions.csv", index=False, encoding="utf-8-sig")

# ---------- 建議雜交組合：前 20 名非雜交種兩兩組合，以雙親平均（加性）預測 ----------
par = rank[rank.type != "hybrid"].head(20)
ix = pd.Series(np.arange(n), index=ids)
made = {frozenset(x) for x in germ.loc[germ.type == "hybrid", ["parent1", "parent2"]].values}
dg = np.diag(G)
cr = pd.DataFrame([{"parent1": a, "parent2": b, "mid_parent_index": (par.selection_index[a] + par.selection_index[b]) / 2,
                    "genetic_distance": float(np.sqrt(max(dg[ix[a]] + dg[ix[b]] - 2 * G[ix[a], ix[b]], 0))),
                    "made_before": frozenset((a, b)) in made} for a, b in itertools.combinations(par.index, 2)],
                  columns=["parent1", "parent2", "mid_parent_index", "genetic_distance", "made_before"])
cr = cr.sort_values("mid_parent_index", ascending=False)
cr.round(4).to_csv(f"{OUT}/crosses.csv", index=False, encoding="utf-8-sig")

# ---------- 曼哈頓圖 ----------
if scan:
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
    plt.rcParams.update({"font.family": ["WenQuanYi Zen Hei", "Microsoft JhengHei", "DejaVu Sans"], "axes.spines.top": False, "axes.spines.right": False})
    show = sorted(scan, key=lambda t: -abs(weights.get(t, 0)))[:6]
    fig, axes = plt.subplots(len(show), 1, figsize=(12, 2.9 * len(show)), squeeze=False)
    for ax, t in zip(axes[:, 0], show):
        off, ticks = 0, []
        for i, c in enumerate(CHR):
            on = chrom == c
            ax.scatter(pos[on] + off, -np.log10(np.clip(scan[t][on], 1e-300, 1)), s=7, color=["#257de0", "#84b9f3"][i % 2], linewidths=0)
            ticks.append(off + (pos[on].min() + pos[on].max()) / 2); off += pos[on].max() * 1.02 + 1
        ax.axhline(-np.log10(0.05 / m), color="#dc3c3d", lw=1, ls="--")
        ax.set_xticks(ticks, CHR, fontsize=8, rotation=45 if max(map(len, CHR)) > 4 else 0)
        ax.set_ylabel("-log10(P)"); ax.set_title(f"{name(t)}（{t}）", loc="left", fontsize=11)
    axes[-1, 0].set_xlabel("染色體")
    fig.text(0.01, 0.004, f"專案：{pj['name']}。LOCO 混合模型，{m:,} 個標記。紅虛線：Bonferroni 0.05 門檻。", fontsize=8.5, color="#666666")
    fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(f"{OUT}/manhattan.png", dpi=130)

clean = lambda df: json.loads(df.to_json(orient="records", double_precision=5, force_ascii=False))
result = {"project": {"id": pj["project_id"], "name": pj["name"], "crop": pj["crop"]}, "weights": used,
          "data": {"germplasm": int(len(germ)), "genotyped": int(len(samples)), "hybrids_inferred": int(len(hy)),
                   "markers_in": int(n_marker_in), "markers_used": int(m), "markers_bayes": int(len(bk)), "chromosomes": len(CHR),
                   "studies": int(plots.study_id.nunique()), "plots": int(len(plots)),
                   "tested_and_genotyped": int((B[TR].notna().any(axis=1)).sum()), "untested_genotyped": int((~rank.tested).sum())},
          "input_files": {k: v["file_name"] for k, v in DS.items()},
          "traits": trait_out, "environments": envs, "ranking": clean(rank.head(200).reset_index()), "n_ranked": int(len(rank)),
          "crosses": clean(cr.head(30)), "warnings": warn}
json.dump(result, open(f"{OUT}/result.json", "w"), ensure_ascii=False, allow_nan=False)
print(f"完成：{len(rank)} 個材料排名，前 5 名 {', '.join(map(str, rank.index[:5]))}", flush=True)
