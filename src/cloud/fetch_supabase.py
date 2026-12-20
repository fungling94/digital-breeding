"""步驟 0（雲端版）：從 Supabase 讀出資料，整理成 s2–s7 需要的本機檔案。

取代原型的 s1_ingest.py（公開 CSV → SQLite）與 s1b_vcf_ingest.py（VCF → npz）：
  表型、試驗、性狀、環境共變量 ← Supabase Postgres（schema breeding）
  自交系高密度基因型（QC 後全部標記）← Supabase Storage（bucket breeding-genotypes）
  再以親本基因型合成雜交種基因型：hybrid = (g_parent1 + g_parent2) // 2（同 s1b）

用法：python3 fetch_supabase.py <輸出資料夾>
"""
import io, json, os, re, sqlite3, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import supa

OUT = sys.argv[1]
# G2F 官方樣本對照表（key_inbreds_G2F_2014-2023.txt）中「別名 → VCF 樣本名」且名稱正規化後不同者
G2F_ALIAS = {"3IIH6": "DK3IIH6", "78010": "DK78010", "787": "NK787", "ARPAW22X17EA": "W22", "B47": "PHB47",
             "CML442CML343": "TX150", "PPHP38": "PHP38", "REDEAR": "TX951", "REDEARB": "TX951",
             "W22UNIFORMMUSTRAIN": "W22"}
os.makedirs(f"{OUT}/figs", exist_ok=True)
conn = supa.connect()
q = lambda s, p=None: supa.read_sql(conn, s, p)
db = sqlite3.connect(f"{OUT}/breeding.db")

# ---------- 種原（只放雜交種，欄位同原型 s1） ----------
germ = q("""select germplasm_id, parent1_id as parent1, parent2_id as parent2, 'F1 hybrid' as type
            from breeding.germplasm where germplasm_type = 'hybrid' order by germplasm_id""")
germ.to_sql("germplasm", db, if_exists="replace", index=False)

study = q("""select study_id, year, location_id as location, planting_date::text as date_planted,
                    harvest_date::text as date_harvested, n_plots from breeding.study order by study_id""")
study.to_sql("study", db, if_exists="replace", index=False)

ou = q("""select plot_id, study_id, germplasm_id, rep as "Replicate", block as "Block", plot_row as "Range",
                 plot_col as "Pass", plot_area_ha as "Plot_Area_ha" from breeding.observation_unit""")
ou.to_sql("observation_unit", db, if_exists="replace", index=False)

obs = q("""select u.plot_id, o.variable_id as trait_id, o.value
           from breeding.observation o join breeding.observation_unit u using (observation_unit_db_id)""")
obs.to_sql("observation", db, if_exists="replace", index=False)

q("""select variable_id as trait_id, source_column as source_col, unit, description
     from breeding.observation_variable""").to_sql("trait", db, if_exists="replace", index=False)

gf = q("select name, storage_bucket, storage_path, marker_set, file_format from breeding.genotype_file")
mk_pruned = q("""select marker_id, chrom, pos from breeding.marker
                 where marker_set = 'G2F_PHG_437k_QC_LDpruned50kb' order by chrom, pos""")
mk_pruned.to_sql("marker", db, if_exists="replace", index=False)

bt = q("select spec from breeding.breeding_target order by created_at desc limit 1")
if len(bt):
    json.dump(bt.spec.iloc[0], open(f"{OUT}/target.json", "w"), ensure_ascii=False, indent=1)

# ---------- 環境共變量（長表 → 寬表） ----------
ec = q("select study_id, covariate, value from breeding.env_covariate")
envcov = ec.pivot(index="study_id", columns="covariate", values="value")
envcov = envcov.loc[envcov.index.isin(study.study_id)]
envcov.index.name = "study_id"
envcov.to_csv(f"{OUT}/env_covariates.csv")

# ---------- 基因型 ----------
full = gf[gf.storage_path.str.endswith(".npz")].iloc[0]
z = np.load(io.BytesIO(supa.download(full.storage_bucket, full.storage_path)), allow_pickle=False)
P, sids = z["X"], z["ids"].astype(str)
chrom, pos, markers = z["chrom"], z["pos"], z["markers"].astype(str)
np.savez(f"{OUT}/hd_parents.npz", X=P, ids=sids, chrom=chrom, pos=pos, markers=markers)

# 親本 → 基因型樣本名稱：先以名稱正規化（大寫、去符號）比對，再套 G2F 樣本對照表中的別名；
# breeding.genotype_sample 有資料時以它為準（客戶資料可在匯入時直接填這張表）。
norm = lambda s: re.sub(r"[^A-Z0-9]", "", str(s).upper())
s_norm = {norm(s): s for s in sids}
inbreds = q("select germplasm_id from breeding.germplasm where germplasm_type = 'inbred'").germplasm_id
smap = {}
for g in inbreds:
    n = norm(g)
    if n in s_norm: smap[g] = s_norm[n]
    elif n in G2F_ALIAS and norm(G2F_ALIAS[n]) in s_norm: smap[g] = s_norm[norm(G2F_ALIAS[n])]
tbl = q("select germplasm_id, sample_name from breeding.genotype_sample where marker_set = 'G2F_PHG_437k'")
smap.update(dict(zip(tbl.germplasm_id, tbl.sample_name)))
smap = pd.Series(smap, dtype=str); smap = smap[smap.isin(sids)]
smap.index.name = "germplasm_id"
smap.rename("vcf_sample").to_csv(f"{OUT}/parent_to_vcf_sample.csv")
sidx = pd.Series(np.arange(len(sids)), index=sids)
germ["i1"] = germ.parent1.map(smap).map(sidx)
germ["i2"] = germ.parent2.map(smap).map(sidx)
gh = germ.dropna(subset=["i1", "i2"])
i1, i2 = gh.i1.astype(int).values, gh.i2.astype(int).values
H = np.empty((len(gh), P.shape[1]), dtype=np.int8)
for s in range(0, P.shape[1], 20000):  # 分段合成，避免一次佔用太多記憶體
    e = s + 20000
    H[:, s:e] = ((P[i1, s:e].astype(np.int16) + P[i2, s:e]) // 2).astype(np.int8)
np.save(f"{OUT}/hd_hybrids_full_X.npy", H)
pd.DataFrame({"germplasm_id": gh.germplasm_id.values}).to_csv(f"{OUT}/hd_hybrids_full_ids.csv", index=False)
pd.DataFrame({"marker_id": markers, "chrom": chrom, "pos": pos}).to_csv(f"{OUT}/hd_markers_full.csv", index=False)

pr = pd.Index(markers).get_indexer(mk_pruned.marker_id)
if (pr < 0).any():
    raise SystemExit(f"{(pr < 0).sum()} 個修剪標記不在完整基因型檔裡")
np.savez_compressed(f"{OUT}/genotypes.npz", X=H[:, pr], ids=np.array(gh.germplasm_id.tolist(), dtype="U"),
                    chrom=chrom[pr], pos=pos[pr], markers=markers[pr].astype("U"))

summary = {"germplasm_hybrids": len(germ), "studies": len(study), "observation_units": len(ou),
           "observations": len(obs), "env_covariate_studies": int(envcov.shape[0]),
           "env_covariates": int(envcov.shape[1]), "parents_genotyped": int(len(sids)),
           "parents_mapped": int(len(smap)), "hybrids_with_genotype": int(len(gh)),
           "markers_full": int(len(markers)), "markers_pruned": int(len(pr))}
json.dump(summary, open(f"{OUT}/ingest_summary.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(summary, ensure_ascii=False), flush=True)
if len(gh) < 100:
    raise SystemExit("有基因型的雜交種太少，請檢查 breeding.genotype_sample 對照表")
