# 產生 web/public/examples/g2f_2021_example.zip 的一次性腳本（2026-12-23）。
# 輸入：原型 breeding.db、CyVerse G2F 2021／2022 field metadata、weather、soil、phenotype 檔，以及 437k VCF（stream.py 由 stdin 串流讀取）。
# 路徑為當時的暫存位置，重跑前請改成實際下載位置。
import sys, re, sqlite3, json
import pandas as pd
db = sqlite3.connect('/mnt/project-files/digital-breeding-prototype/database/breeding.db')
g = pd.read_sql("select g.* from germplasm g where germplasm_id in (select germplasm_id from observation_unit ou join study s using(study_id) where year=2021)", db)
parents = pd.unique(pd.concat([g.parent1, g.parent2]).dropna())
norm = lambda s: re.sub(r"[^A-Z0-9]", "", str(s).upper())
key = pd.read_csv('/tmp/g2fx/key.txt', sep="\t", dtype=str)
alias = {}
for _, r in key.iterrows():
    alias[norm(r.Cultivar)] = r.Cultivar
    if isinstance(r.get("Alternative name"), str):
        for a in re.split(r"[;,/]", r["Alternative name"]):
            if a.strip(): alias.setdefault(norm(a), r.Cultivar)
keep = set(open('/tmp/g2fx/markers.txt').read().split())
lut = {"0/0": "0", "1/1": "2", "0/1": "1", "1/0": "1", "0|0": "0", "1|1": "2", "0|1": "1", "1|0": "1"}
out = open('/tmp/g2fx/work/geno_long.tsv', 'w')
for line in sys.stdin:
    if line.startswith('##'): continue
    if line.startswith('#CHROM'):
        samples = line.rstrip('\n').split('\t')[9:]
        s_norm = {norm(s): i for i, s in enumerate(samples)}
        pmap = {}
        for p in parents:
            n = norm(p)
            if n in s_norm: pmap[p] = s_norm[n]
            elif n in alias and norm(alias[n]) in s_norm: pmap[p] = s_norm[norm(alias[n])]
        cols = sorted(pmap.items(), key=lambda x: x[1])
        json.dump({"parents": len(parents), "matched": len(pmap), "unmatched": [p for p in parents if p not in pmap]}, open('/tmp/g2fx/work/match.json', 'w'))
        out.write('marker\tchrom\tpos\tref\talt\t' + '\t'.join(p for p, _ in cols) + '\n')
        continue
    f = line.split('\t', 9)
    if f[2] not in keep: continue
    gts = f[9].rstrip('\n').split('\t')
    out.write('\t'.join(f[i] for i in (2, 0, 1, 3, 4)) + '\t' + '\t'.join(lut.get(gts[i][:3], '') for _, i in cols) + '\n')
out.close()
print('done')
