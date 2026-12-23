"""貝氏全基因組迴歸：BayesA、BayesB、BayesCπ（Gibbs 取樣，numba 編譯）

模型：y = Cb + Σ z_j a_j + e，差別只在標記效應 a_j 的事前分布：
  BayesA   每個標記都有效應，變方各自不同（重尾分布，容許少數大效應）
  BayesB   只有一部分標記有效應，且變方各自不同
  BayesCπ  只有一部分標記有效應，有效應者共用同一個變方；有效應的比例由資料估計
超參數事前分布採 BGLR（Pérez & de los Campos 2014）的規則：df=5、標記預期解釋一半的表型變方，尺度與比例由資料更新。
"""
import numpy as np
from numba import njit

MODELS = ["BayesA", "BayesB", "BayesCπ"]
DF = 5.0


@njit(nogil=True, fastmath={"reassoc", "contract", "nsz"})
def _dot(a, b):
    s = 0.0
    for i in range(a.shape[0]): s += a[i] * b[i]
    return s


@njit(nogil=True)
def _axpy(k, a, b):
    for i in range(a.shape[0]): b[i] += k * a[i]


@njit(nogil=True)
def _gibbs(Z, y, C, kind, n_iter, burn, seed):
    """Z：標記 × 個體（每列一個標記，記憶體連續）。kind：0=BayesA、1=BayesB、2=BayesCπ"""
    np.random.seed(seed)
    m, n = Z.shape; q = C.shape[1]
    zz = np.empty(m)
    for j in range(m): zz[j] = _dot(Z[j], Z[j])
    cc = np.array([(C[:, k] ** 2).sum() for k in range(q)])
    b = np.zeros(q); a = np.zeros(m); r = y.copy()
    for _ in range(50):  # 固定效應先以最小平方起始
        for k in range(q):
            d = (C[:, k] * r).sum() / cc[k]; b[k] += d; r -= C[:, k] * d
    vy = r.var(); msx = zz.sum() / n
    pin = 1.0 if kind == 0 else 0.5
    Se = vy * 0.5 * (DF + 2); S0 = vy * 0.5 * (DF + 2) / (msx * pin); S = S0
    ve = vy * 0.5
    va = np.full(m, S0 / (DF + 2))
    a_sum = np.zeros(m); b_sum = np.zeros(q); pin_sum = 0.0; ve_sum = 0.0; kept = 0
    for it in range(n_iter):
        for k in range(q):
            old = b[k]
            b[k] = old + (C[:, k] * r).sum() / cc[k] + np.random.normal() * np.sqrt(ve / cc[k])
            r -= C[:, k] * (b[k] - old)
        lo = np.log(pin / (1 - pin)) if kind else 0.0
        n_in = 0; ss = 0.0
        for j in range(m):
            old = a[j]
            if zz[j] <= 1e-9: continue
            rhs = _dot(Z[j], r) + zz[j] * old
            c = zz[j] + ve / va[j]
            new = 0.0; take = True
            if kind:
                # 積分掉 a_j 之後，「有效應」對「無效應」的對數勝算
                lg = lo + 0.5 * np.log(ve / (va[j] * c)) + 0.5 * rhs * rhs / (c * ve)
                take = np.log(1 / np.random.random() - 1) < lg
            if take:
                new = rhs / c + np.random.normal() * np.sqrt(ve / c); n_in += 1; ss += new * new
            if new != old:
                _axpy(old - new, Z[j], r); a[j] = new
            if kind < 2:
                va[j] = (S + new * new) / np.random.chisquare(DF + 1) if take else S / np.random.chisquare(DF)
        if kind == 2:
            va[:] = (S0 + ss) / np.random.chisquare(DF + n_in)
        else:  # 尺度 S 的事前分布：Gamma(1.1)，眾數為 S0
            S = np.random.gamma(1.1 + m * DF / 2, 1 / (0.1 / S0 + 0.5 * (1 / va).sum()))
        if kind:
            pin = min(max(np.random.beta(1.0 + n_in, 1.0 + m - n_in), 1e-6), 1 - 1e-6)
        ve = (Se + (r * r).sum()) / np.random.chisquare(DF + n)
        if it >= burn:
            a_sum += a; b_sum += b; pin_sum += pin; ve_sum += ve; kept += 1
    return a_sum / kept, b_sum / kept, pin_sum / kept, ve_sum / kept


def fit(model, Z, y, C, n_iter=3000, burn=1000, seed=1):
    """Z：標記 × 個體（已置中）。回傳標記效應、固定效應、有效應標記比例、殘差變方（皆為事後平均）"""
    return _gibbs(np.ascontiguousarray(Z, dtype=np.float32), np.ascontiguousarray(y, dtype=np.float64),
                  np.ascontiguousarray(C, dtype=np.float64), MODELS.index(model), n_iter, burn, seed)


def predict(model, Z, y, C, train, test, **kw):
    """以 train 訓練、預測 test；固定效應的處理與 lib.gblup_predict 相同"""
    keep = np.r_[True, C[train][:, 1:].sum(0) >= 3]
    a, b, _, _ = fit(model, Z[:, train], y[train], C[train][:, keep], **kw)
    return C[test][:, keep] @ b + a @ Z[:, test]


def thin_markers(chrom, pos, maf, limit):
    """標記太多時，每條染色體依物理位置等分成小段，每段留次要對偶基因頻率最高的一個，總數不超過 limit"""
    m = len(pos)
    if m <= limit: return np.arange(m)
    chs, size = np.unique(chrom, return_counts=True)
    out = []
    for c, k in zip(chs, size):
        on = np.where(chrom == c)[0]; on = on[np.argsort(pos[on], kind="stable")]
        for part in np.array_split(on, min(max(int(limit * k / m), 1), k)):
            out.append(part[np.argmax(maf[part])])
    return np.sort(np.array(out))
