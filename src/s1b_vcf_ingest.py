"""步驟 1b：匯入 G2F 官方自交系高密度基因型（PHG 437k SNP，B73 v5 座標）
1. 只保留出現在雜交種名單中的親本（parent1 與測交種），名稱不分大小寫並參照別名表
2. 標記 QC：親本間缺失率 ≤ 20%、MAF ≥ 5%、雙對偶
3. 以親本基因型合成雜交種劑量：hybrid = (g_parent1 + g_parent2) / 2（自交系 0/2 編碼 → 雜交種 0/1/2）
   這樣也能為「從未配過的新組合」產生基因型 → 預測未測試組合
4. 為了 GBLUP 運算量，另依 LD 修剪（每 50 kb 留 1 個）產出預測用子集；GWAS 用全部通過 QC 的標記
"""
import sys, sqlite3, json, re
import numpy as np, pandas as pd

VCF, KEY, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
db = sqlite3.connect(f"{OUT}/breeding.db")
germ = pd.read_sql("select * from germplasm", db)
parents = pd.unique(pd.concat([germ.parent1, germ.parent2]))
norm = lambda s: re.sub(r"[^A-Z0-9]", "", str(s).upper())
key = pd.read_csv(KEY, sep="\t", dtype=str)
alias = {}
for _, r in key.iterrows():
    alias[norm(r.Cultivar)] = r.Cultivar
    if isinstance(r.get("Alternative name"), str):
        for a in re.split(r"[;,/]", r["Alternative name"]):
            if a.strip(): alias.setdefault(norm(a), r.Cultivar)

with open(VCF) as f:
    for line in f:
        if line.startswith("#CHROM"):
            samples = line.rstrip("\n").split("\t")[9:]; break
    s_norm = {norm(s): i for i, s in enumerate(samples)}
    pmap = {}
    for p in parents:
        n = norm(p)
        if n in s_norm: pmap[p] = s_norm[n]
        elif n in alias and norm(alias[n]) in s_norm: pmap[p] = s_norm[norm(alias[n])]
    cols = np.array(sorted(set(pmap.values())))
    print("parents", len(parents), "matched", len(pmap), "unique samples", len(cols), flush=True)
    lut = {"0/0": 0, "1/1": 2, "0/1": 1, "1/0": 1, "0|0": 0, "1|1": 2, "0|1": 1, "1|0": 1}
    chrom, pos, ids, rows = [], [], [], []
    n = 0
    for line in f:
        n += 1
        parts = line.split("\t", 9)
        if "," in parts[4]: continue
        gts = parts[9].rstrip("\n").split("\t")
        g = np.fromiter((lut.get(gts[i][:3], -1) for i in cols), dtype=np.int8, count=len(cols))
        chrom.append(parts[0]); pos.append(int(parts[1])); ids.append(parts[2]); rows.append(g)
        if n % 50000 == 0: print(n, flush=True)
M = np.vstack(rows).T  # 親本 × 標記
chrom = np.array(chrom); pos = np.array(pos); ids = np.array(ids)
miss = (M < 0).mean(0)
Mf = np.where(M < 0, np.nan, M).astype(np.float32)
p = np.nanmean(Mf, 0) / 2
maf = np.minimum(p, 1 - p)
het = (M == 1).mean(0)
keep = (miss <= 0.2) & (maf >= 0.05) & np.isin(chrom, [str(i) for i in range(1, 11)])
rep = {"vcf_sites": int(n), "biallelic_sites": int(len(ids)), "parents_total": int(len(parents)), "parents_matched": int(len(pmap)),
       "unmatched_examples": [p for p in parents if p not in pmap][:15],
       "removed_missing>20%": int((miss > 0.2).sum()), "removed_maf<5%": int(((miss <= 0.2) & (maf < 0.05)).sum()),
       "markers_after_qc": int(keep.sum()), "median_parent_het_rate": round(float(np.median((M == 1).mean(1))), 4)}
M = M[:, keep]; chrom = chrom[keep].astype(int); pos = pos[keep]; ids = ids[keep]; p = p[keep]
# 缺失以等位基因頻率平均插補
Mi = np.where(M < 0, np.round(2 * p)[None, :], M).astype(np.int8)
# 合成雜交種
inv = {s: k for k, s in enumerate(cols)}
germ["i1"] = germ.parent1.map(lambda x: inv.get(pmap.get(x, -9), -1))
germ["i2"] = germ.parent2.map(lambda x: inv.get(pmap.get(x, -9), -1))
gh = germ[(germ.i1 >= 0) & (germ.i2 >= 0)]
H = ((Mi[gh.i1.values].astype(np.int16) + Mi[gh.i2.values]) // 2).astype(np.int8)  # 0/1/2（雜合位點 1 → 取整）
rep["hybrids_with_both_parents"] = int(len(gh)); rep["hybrids_total"] = int(len(germ))
# LD 修剪：每 50 kb 視窗保留 MAF 最高的一個標記
win = chrom * 10_000 + pos // 50_000
dfm = pd.DataFrame({"win": win, "maf": np.minimum(p, 1 - p)})
pr = dfm.sort_values("maf", ascending=False).drop_duplicates("win").index.sort_values().values
rep["markers_pruned_50kb"] = int(len(pr))
pname = np.array([samples[c] for c in cols], dtype="U")
np.savez_compressed(f"{OUT}/hd_parents.npz", X=Mi, ids=pname, chrom=chrom, pos=pos, markers=ids.astype("U"))
np.savez_compressed(f"{OUT}/hd_hybrids_pruned.npz", X=H[:, pr], ids=np.array(gh.germplasm_id.astype(str).tolist(), dtype="U"),
                    chrom=chrom[pr], pos=pos[pr], markers=ids[pr].astype("U"))
np.save(f"{OUT}/hd_hybrids_full_X.npy", H)
pd.DataFrame({"germplasm_id": gh.germplasm_id.values}).to_csv(f"{OUT}/hd_hybrids_full_ids.csv", index=False)
pd.DataFrame({"marker_id": ids, "chrom": chrom, "pos": pos}).to_csv(f"{OUT}/hd_markers_full.csv", index=False)
pd.Series(pmap).rename("vcf_sample").map(lambda i: samples[i]).to_csv(f"{OUT}/parent_to_vcf_sample.csv")
json.dump(rep, open(f"{OUT}/hd_ingest_report.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(rep, ensure_ascii=False, indent=1))
