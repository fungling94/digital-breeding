"""共用函式：基因體關係矩陣、以特徵分解做 REML 的混合模型（GBLUP / EMMAX）"""
import numpy as np, pandas as pd
from scipy.optimize import minimize_scalar
from scipy.sparse import csr_matrix, hstack
from scipy.sparse.linalg import lsqr


def env_blue(em, v):
    """跨環境 BLUE：y = 材料 + 試驗 + 誤差。em 每列為一個試驗 × 材料的平均，材料欄為 germplasm_id 或 i（編號）。回傳 (BLUE, 試驗數)"""
    key = "germplasm_id" if "germplasm_id" in em else "i"
    gi, gc = pd.factorize(em[key]); ei, ec = pd.factorize(em.study_id)
    k = np.arange(len(em)); one = np.ones(len(em))
    A = hstack([csr_matrix((one, (k, gi)), shape=(len(em), len(gc))),
                csr_matrix((one, (k, ei)), shape=(len(em), len(ec)))[:, 1:]]).tocsr()
    sol = lsqr(A, em[v].values, atol=1e-10, btol=1e-10, iter_lim=20000)[0]
    return pd.Series(sol[:len(gc)] + np.r_[0.0, sol[len(gc):]].mean(), index=gc), em.groupby(key).size().reindex(gc)


def load_geno(out):
    z = np.load(f"{out}/genotypes.npz", allow_pickle=False)
    df = pd.DataFrame(z["X"].astype(np.float32), index=z["ids"], columns=z["markers"])
    if "chrom" in z.files:  # 高密度版本自帶染色體位置
        df.attrs["map"] = pd.DataFrame({"chrom": z["chrom"], "pos": z["pos"]}, index=z["markers"])
    return df


def vanraden(X):
    """VanRaden (2008) 方法一：G = ZZ'/2Σp(1-p)；本資料為 0/1 編碼，仍以頻率中心化"""
    p = X.mean(0) / 2
    Z = X - 2 * p
    return Z @ Z.T / (2 * (p * (1 - p)).sum()), Z


def tester_design(parent2, levels=None, min_n=10):
    if levels is None:
        vc = pd.Series(parent2).value_counts()
        lv = ["其他"] + sorted(vc[vc >= min_n].index)  # 第一個為基準（含少見測交種）
    else:
        lv = levels
    D = np.column_stack([np.ones(len(parent2))] + [(np.asarray(parent2) == l).astype(float) for l in lv[1:]])
    return D, lv


class EigenMM:
    """y = Cb + g + e, g~N(0, σg² K), e~N(0, σe² I)。以 K 的特徵分解快速做 REML（Kang et al. 2008）"""

    def __init__(self, K, C):
        self.S, self.U = np.linalg.eigh(K)
        self.S = np.clip(self.S, 0, None)
        self.C = C

    def _reml(self, logd, yt, Ct):
        d = np.exp(logd); w = 1 / (self.S + d)
        CtW = Ct.T * w
        A = CtW @ Ct; b = np.linalg.solve(A, CtW @ yt)
        r = yt - Ct @ b
        n, q = Ct.shape
        s2 = (r * w * r).sum() / (n - q)
        return 0.5 * ((n - q) * np.log(s2) + np.log(self.S + d).sum() + np.linalg.slogdet(A)[1])

    def fit(self, y):
        yt = self.U.T @ y; Ct = self.U.T @ self.C
        res = minimize_scalar(self._reml, bounds=(-10, 10), method="bounded", args=(yt, Ct))
        self.delta = np.exp(res.x)
        w = 1 / (self.S + self.delta)
        CtW = Ct.T * w
        self.beta = np.linalg.solve(CtW @ Ct, CtW @ yt)
        r = yt - Ct @ self.beta
        n, q = Ct.shape
        self.sg2 = (r * w * r).sum() / (n - q)
        self.se2 = self.sg2 * self.delta
        self.h2 = self.sg2 / (self.sg2 + self.se2)
        self.yt, self.Ct, self.w = yt, Ct, w
        return self


def gblup_predict(K_all, y, C_all, train, test):
    """在訓練集以 REML 估變方，再以 BLUP 預測測試集：ĝ_test = K_tr,te' (K_tr + δI)^-1 (y - Cb)"""
    Ktr = K_all[np.ix_(train, train)]
    keep = np.r_[True, C_all[train][:, 1:].sum(0) >= 3]  # 訓練集中樣本太少的測交種併入基準
    C_all = C_all[:, keep]
    mm = EigenMM(Ktr, C_all[train]).fit(y[train])
    alpha = mm.U @ ((mm.U.T @ (y[train] - C_all[train] @ mm.beta)) / (mm.S + mm.delta))
    g_test = K_all[np.ix_(test, train)] @ alpha
    return C_all[test] @ mm.beta + g_test, g_test, mm
