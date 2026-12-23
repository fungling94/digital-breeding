"""產生「番茄練習資料」：完全由電腦模擬，不是真實品種或田間數據，只用來練習上傳與測試流程。

用法：python3 scripts/make_tomato_example.py <輸出資料夾> [亂數種子]
12 條染色體、1,200 個標記；160 個自交系（其中 40 個沒有田間資料，模擬「還沒種過的新品系」）＋30 個 F1（基因型由雙親推算）；
2 個地點 × 2 重複；性狀：產量、糖度、單果重。
"""
import csv, os, sys
import numpy as np

out, seed = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 2026
os.makedirs(out, exist_ok=True)
rng = np.random.default_rng(seed)
NC, PER, NL, NT, NF1 = 12, 100, 160, 120, 30
LEN = [98, 55, 65, 66, 66, 47, 68, 66, 69, 65, 56, 67]  # 各染色體約略長度（Mb）
chrom = np.repeat(np.arange(1, NC + 1), PER)
pos = np.concatenate([np.sort(rng.choice(L * 1_000_000, PER, replace=False)) + 1 for L in LEN])
mk = [f"SL{c:02d}_{p}" for c, p in zip(chrom, pos)]
founders = rng.binomial(1, rng.beta(1.2, 1.2, NC * PER), (12, NC * PER)) * 2
G = np.empty((NL, NC * PER), dtype=int)
for i in range(NL):  # 每個自交系是數個祖先的鑲嵌，產生接近真實的連鎖不平衡
    for c in range(NC):
        s = slice(c * PER, (c + 1) * PER)
        cuts = np.sort(rng.integers(1, PER, rng.poisson(2)))
        G[i, s] = np.concatenate([founders[rng.integers(12), s][a:b] for a, b in zip(np.r_[0, cuts], np.r_[cuts, PER])])
lines = [f"TL{i + 1:03d}" for i in range(NL)]
f1 = [(int(a), int(b)) for a, b in (rng.choice(NT, 2, replace=False) for _ in range(NF1))]
f1 = list(dict.fromkeys(f1))
Gall = np.vstack([G, [(G[a] + G[b]) / 2 for a, b in f1]])
names = lines + [f"F1_{lines[a]}x{lines[b]}" for a, b in f1]
hyb = np.r_[np.zeros(NL), np.ones(len(f1))]


def genetic(n_qtl, big):
    q = rng.choice(NC * PER, n_qtl, replace=False); e = rng.normal(0, 1, n_qtl); e[0] = big
    g = Gall[:, q] @ e
    return (g - g.mean()) / g.std()


TR = [("YLD_t_ha", "產量", "t/ha", 85, 12, 6, genetic(60, 2)), ("BRIX", "糖度", "°Brix", 5.5, 0.8, 0, genetic(40, 5)),
      ("FW_g", "單果重", "g", 120, 30, 8, genetic(40, 4))]


def write(name, hdr, rows):
    with open(f"{out}/{name}", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(hdr); w.writerows(rows)


write("germplasm.csv", ["germplasm_id", "type", "parent1", "parent2", "pedigree"],
      [[l, "inbred", "", "", "模擬資料"] for l in lines] + [[names[NL + k], "hybrid", lines[a], lines[b], "模擬資料"] for k, (a, b) in enumerate(f1)])
Gs = G.astype(object); Gs[rng.random(G.shape) < 0.01] = ""
write("genotype_matrix.csv", ["germplasm_id"] + mk, [[l, *g] for l, g in zip(lines, Gs)])
write("marker_map.csv", ["marker_id", "chrom", "pos"], zip(mk, chrom, pos))
write("trials.csv", ["study_id", "year", "location", "lat", "lon", "planting_date", "harvest_date", "management"],
      [["TN_2025", 2025, "台南（模擬）", 23.0, 120.2, "2025-10-05", "2026-02-10", "溫室"],
       ["CY_2025", 2025, "嘉義（模擬）", 23.5, 120.4, "2025-10-12", "2026-02-20", "露地"]])
write("traits.csv", ["trait_id", "name", "unit", "method"], [[t[0], t[1], t[2], "模擬資料"] for t in TR])
rows = []
tested = list(range(NT)) + list(range(NL, len(names)))
for e, shift in (("TN_2025", 0.4), ("CY_2025", -0.4)):
    ge = [rng.normal(0, 0.4, len(names)) for _ in TR]
    k = 0
    for rep in (1, 2):
        for i in rng.permutation(tested):
            k += 1
            rows.append([e, f"{e}_{k:04d}", names[i], rep] + [
                round(mu + sd * (g[i] + shift + x[i] + rng.normal(0, 0.6)) + het * hyb[i], 2)
                for (_, _, _, mu, sd, het, g), x in zip(TR, ge)])
write("plot_observations.csv", ["study_id", "plot_id", "germplasm_id", "rep"] + [t[0] for t in TR], rows)
print(out, len(names), "materials", len(rows), "plots")
