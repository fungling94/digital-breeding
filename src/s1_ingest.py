"""步驟 1：資料入庫
把公開 G2F 資料整理成仿 BrAPI v2 的關聯式結構，存進 SQLite（平台正式版可換成 PostgreSQL）。
表：germplasm / study(環境) / observation_unit(小區) / observation(長表) / marker / env_covariate
基因型矩陣另存 npz（大型矩陣不適合放關聯表，正式版可用 HDF5/Zarr）。
"""
import sys, sqlite3, json
import numpy as np, pandas as pd

RAW, OUT = sys.argv[1], sys.argv[2]
db = sqlite3.connect(f"{OUT}/breeding.db")

TRAITS = {  # 欄位 -> (trait_id, 單位, 說明)
    "Yield_Mg_ha": ("YLD", "Mg/ha", "籽粒產量（15.5% 含水量校正）"),
    "Pollen_DAP_days": ("DTA", "天", "播種到散粉天數（開花期）"),
    "Silk_DAP_days": ("DTS", "天", "播種到吐絲天數"),
    "Plant_Height_cm": ("PH", "cm", "株高"),
    "Ear_Height_cm": ("EH", "cm", "穗位高"),
    "Grain_Moisture": ("MOI", "%", "收穫籽粒含水量"),
    "Stand_Count_plants": ("STD", "株", "小區株數"),
    "Root_Lodging_plants": ("RL", "株", "根倒伏株數"),
    "Stalk_Lodging_plants": ("SL", "株", "莖倒伏株數"),
    "Twt_kg_m3": ("TWT", "kg/m3", "容重"),
}

ph = pd.read_csv(f"{RAW}/gwas_phenotypes_2018-2021.csv")
ph["plot_id"] = ph["Env"] + "_" + ph["Plot"].astype(str) + "_" + ph.groupby(["Env", "Plot"]).cumcount().astype(str)

germ = (ph[["Hybrid", "Hybrid_Parent1", "Hybrid_Parent2"]].drop_duplicates("Hybrid")
        .rename(columns={"Hybrid": "germplasm_id", "Hybrid_Parent1": "parent1", "Hybrid_Parent2": "parent2"}))
germ["type"] = "F1 hybrid"
germ.to_sql("germplasm", db, if_exists="replace", index=False)

study = (ph.groupby("Env").agg(year=("Year", "first"), location=("Field_Location", "first"),
                                date_planted=("Date_Planted", "first"), date_harvested=("Date_Harvested", "first"),
                                n_plots=("Plot", "size")).reset_index().rename(columns={"Env": "study_id"}))
study.to_sql("study", db, if_exists="replace", index=False)

ou = ph[["plot_id", "Env", "Hybrid", "Replicate", "Block", "Range", "Pass", "Plot_Area_ha"]].rename(
    columns={"Env": "study_id", "Hybrid": "germplasm_id"})
ou.to_sql("observation_unit", db, if_exists="replace", index=False)

obs = ph.melt(id_vars=["plot_id"], value_vars=list(TRAITS), var_name="col", value_name="value").dropna()
obs["trait_id"] = obs["col"].map(lambda c: TRAITS[c][0])
obs[["plot_id", "trait_id", "value"]].to_sql("observation", db, if_exists="replace", index=False)
pd.DataFrame([(v[0], k, v[1], v[2]) for k, v in TRAITS.items()],
             columns=["trait_id", "source_col", "unit", "description"]).to_sql("trait", db, if_exists="replace", index=False)

mk = pd.read_csv(f"{RAW}/SNP_map_for_GWAS.csv").rename(columns={"SNP": "marker_id", "Chromosome": "chrom", "Position": "pos"})
mk.to_sql("marker", db, if_exists="replace", index=False)
geno = pd.read_csv(f"{RAW}/genotypes_for_GWAS.csv", index_col=0)
geno = geno[mk["marker_id"]]
np.savez_compressed(f"{OUT}/genotypes.npz", X=geno.values.astype(np.int8),
                    ids=np.array(geno.index.astype(str).tolist(), dtype="U"), markers=np.array(geno.columns.astype(str).tolist(), dtype="U"))

# 環境共變量：APSIM 生育期 EC（765 項）+ 土壤 P/K + 生長季（5–9 月）氣象彙總
cm = pd.read_csv(f"{RAW}/combined_mat.csv.xz", low_memory=False)
env = cm.groupby("Env").first()
ec = env[[c for c in env.columns if c.startswith("ec_dta_")]].select_dtypes("number")
ec.columns = [c.replace("ec_dta_", "EC_") for c in ec.columns]
soil = env[["sl_dta_Mehlich P-III ppm P", "sl_dta_Potassium ppm K"]].apply(pd.to_numeric, errors="coerce")
soil.columns = ["SOIL_P_ppm", "SOIL_K_ppm"]
wt = env[[c for c in env.columns if c.startswith("wt_dta_") and c[-4:].isdigit()]].apply(pd.to_numeric, errors="coerce")
months = wt.columns.str[-4:-2].astype(int)
season = wt.loc[:, (months >= 5) & (months <= 9)]
var = season.columns.str.replace("wt_dta_", "").str[:-5]
wagg = season.T.groupby(var.values).mean().T.add_prefix("WX_")
wagg_sum = season.T.groupby(var.values).sum().T
if "PRECTOTCORR" in wagg_sum.columns:
    wagg["WX_PRECTOTCORR_season_total"] = wagg_sum["PRECTOTCORR"]
envcov = pd.concat([ec, soil, wagg], axis=1)
envcov.index.name = "study_id"
envcov = envcov.loc[envcov.index.isin(study.study_id)]
envcov.reset_index().melt(id_vars="study_id", var_name="covariate", value_name="value").to_sql(
    "env_covariate", db, if_exists="replace", index=False)
envcov.to_parquet(f"{OUT}/env_covariates.parquet") if False else envcov.to_csv(f"{OUT}/env_covariates.csv")

summary = {t: int(pd.read_sql(f"select count(*) n from {t}", db).n[0]) for t in
           ["germplasm", "study", "observation_unit", "observation", "trait", "marker", "env_covariate"]}
summary["genotype_matrix"] = list(geno.shape)
summary["envs_with_covariates"] = int(envcov.shape[0])
summary["n_env_covariates"] = int(envcov.shape[1])
summary["weather_vars"] = sorted(set(var))
json.dump(summary, open(f"{OUT}/ingest_summary.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(summary, ensure_ascii=False))
