"""把 G2F 示範資料匯入 Supabase 的 breeding schema。

用法：
  INGEST_URL=https://<ref>.supabase.co/functions/v1/breeding-ingest \
  ANON_KEY=<anon 或 publishable key> INGEST_TOKEN=<一次性權杖> \
  python3 scripts/load_g2f_demo.py <原型資料夾> <高密度基因型輸出資料夾>

原型資料夾需含 database/breeding.db、results/、input_template/target.json；
高密度基因型資料夾為 src/s1b_vcf_ingest.py 的輸出（hd_parents.npz、hd_hybrids_pruned.npz）。
"""
import gzip, io, json, math, os, sqlite3, sys, time, urllib.request
from datetime import datetime
import numpy as np, pandas as pd

PROTO, HD = sys.argv[1], sys.argv[2]
URL, KEY, TOKEN = os.environ["INGEST_URL"], os.environ["ANON_KEY"], os.environ["INGEST_TOKEN"]
R = f"{PROTO}/results"
db = sqlite3.connect(f"{PROTO}/database/breeding.db")
q = lambda s: pd.read_sql(s, db)
SRC = "G2F"


def post(data: bytes, ctype: str, params: str = "") -> dict:
    for attempt in range(5):
        try:
            req = urllib.request.Request(URL + params, data=data, method="POST", headers={
                "Authorization": f"Bearer {KEY}", "apikey": KEY, "x-ingest-token": TOKEN, "Content-Type": ctype})
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:500]
            if e.code < 500 or attempt == 4:
                raise RuntimeError(f"{e.code}: {msg}")
        except Exception:
            if attempt == 4:
                raise
        time.sleep(2 ** attempt)


def clean(v):
    if v is None: return None
    if isinstance(v, (float, np.floating)):
        return None if math.isnan(v) else float(v)
    if isinstance(v, np.integer): return int(v)
    if isinstance(v, np.bool_): return bool(v)
    return v


def send(table: str, df: pd.DataFrame, batch: int = 5000):
    recs = [{k: clean(v) for k, v in r.items()} for r in df.to_dict("records")]
    total = 0
    for i in range(0, len(recs), batch):
        total += post(json.dumps({"table": table, "rows": recs[i:i + batch]}).encode(), "application/json")["inserted"]
    print(f"{table}: {total}/{len(recs)}", flush=True)


def upload(path: str, data: bytes, ctype: str):
    print("storage", post(data, ctype, f"?mode=storage&path={path}"), flush=True)


def date(s):
    try:
        return datetime.strptime(s, "%m/%d/%y").date().isoformat()
    except Exception:
        return None


# ---------- 參考資料 ----------
send("data_source", pd.DataFrame([{
    "source_id": SRC, "name": "Genomes to Fields (G2F) Initiative — 美國玉米公開資料",
    "url": "https://www.genomes2fields.org/", "license": "公開資料，使用時請引用 G2F 原始來源",
    "description": "示範資料：表型 2018–2021（GitHub nickdelkis/g2f-maize-quantitative-genetics 整理版）、"
                   "環境共變量（GitHub Thyra/g2f-maize-challenge-2022）、自交系高密度基因型 PHG 437k SNP（CyVerse Data Commons）",
    "retrieved_on": "2026-12-11"}]))

var = q("select * from trait").rename(columns={"trait_id": "variable_id", "source_col": "source_column"})
var["name"] = var["description"]
send("observation_variable", var[["variable_id", "name", "unit", "description", "source_column"]])

study = q("select * from study")
loc = pd.DataFrame({"location_id": sorted(study.location.unique())})
loc["location_name"] = loc.location_id
loc["admin_region"] = loc.location_id.str[:2]
loc["country_code"] = loc.admin_region.map({"GE": "DEU", "ON": "CAN"}).fillna("USA")
send("location", loc)
st = pd.DataFrame({"study_id": study.study_id, "location_id": study.location, "year": study.year,
                   "planting_date": study.date_planted.map(date), "harvest_date": study.date_harvested.map(date),
                   "n_plots": study.n_plots, "source_id": SRC})
send("study", st)

# ---------- 種原：先自交系，再雜交種 ----------
germ = q("select * from germplasm")
inbreds = pd.DataFrame({"germplasm_id": sorted(set(germ.parent1.dropna()) | set(germ.parent2.dropna()))})
inbreds["germplasm_type"] = "inbred"; inbreds["source_id"] = SRC
send("germplasm", inbreds)
hyb = pd.DataFrame({"germplasm_id": germ.germplasm_id, "germplasm_type": "hybrid", "parent1_id": germ.parent1,
                    "parent2_id": germ.parent2, "pedigree": germ.parent1 + "/" + germ.parent2, "source_id": SRC})
send("germplasm", hyb)

# ---------- 小區與觀測值 ----------
ou = q("select * from observation_unit").rename(columns={"Replicate": "rep", "Block": "block", "Range": "plot_row",
                                                         "Pass": "plot_col", "Plot_Area_ha": "plot_area_ha"})
send("observation_unit", ou, batch=10000)
obs = q("select plot_id, trait_id as variable_id, value from observation")
send("observation", obs, batch=20000)

# ---------- 環境 ----------
ec = q("select * from env_covariate")
send("env_covariate", ec, batch=20000)
soil = ec[ec.covariate.isin(["SOIL_P_ppm", "SOIL_K_ppm"])].pivot(index="study_id", columns="covariate", values="value")
soil = soil.rename(columns={"SOIL_P_ppm": "p_ppm", "SOIL_K_ppm": "k_ppm"}).reset_index()
send("soil", soil)

# ---------- 基因型：標記表 + Storage 檔案 ----------
hp = np.load(f"{HD}/hd_hybrids_pruned.npz")
pa = np.load(f"{HD}/hd_parents.npz")
mk = pd.DataFrame({"marker_id": hp["markers"], "chrom": hp["chrom"], "pos": hp["pos"],
                   "ref_genome": "B73 v5", "marker_set": "G2F_PHG_437k_QC_LDpruned50kb"})
send("marker", mk, batch=10000)

pruned_idx = np.searchsorted(pa["markers"], hp["markers"]) if (pa["markers"][:-1] < pa["markers"][1:]).all() else \
    pd.Index(pa["markers"]).get_indexer(hp["markers"])


def matrix_csv_gz(X, ids, markers) -> bytes:
    df = pd.DataFrame(X, index=pd.Index(ids, name="germplasm_id"), columns=markers)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=9) as gz:
        df.to_csv(io.TextIOWrapper(gz, encoding="utf-8"), lineterminator="\n")
    return buf.getvalue()


files = []
b = matrix_csv_gz(pa["X"][:, pruned_idx], pa["ids"], hp["markers"])
upload("g2f/inbreds_hd_pruned50kb.csv.gz", b, "application/gzip")
files.append(("G2F 自交系基因型（LD 修剪）", "g2f/inbreds_hd_pruned50kb.csv.gz", "csv.gz（列＝自交系，欄＝標記）",
              "0/1/2 = 非參考對偶基因劑量；缺失以頻率插補", pa["X"].shape[0], len(hp["markers"]),
              "VCF 樣本名稱；親本對照見 parent_to_vcf_sample"))
b = matrix_csv_gz(hp["X"], hp["ids"], hp["markers"])
upload("g2f/hybrids_hd_pruned50kb.csv.gz", b, "application/gzip")
files.append(("G2F 雜交種合成基因型（LD 修剪，預測模型用）", "g2f/hybrids_hd_pruned50kb.csv.gz", "csv.gz（列＝雜交種，欄＝標記）",
              "(親本1 + 親本2) / 2，0/1/2", hp["X"].shape[0], len(hp["markers"]), "germplasm_id 對應 breeding.germplasm"))
buf = io.BytesIO()
np.savez_compressed(buf, X=pa["X"], ids=pa["ids"], chrom=pa["chrom"], pos=pa["pos"], markers=pa["markers"])
if buf.tell() < 50 * 1024 * 1024:
    upload("g2f/inbreds_hd_qc_full.npz", buf.getvalue(), "application/octet-stream")
    files.append(("G2F 自交系基因型（QC 後全部標記，GWAS 用）", "g2f/inbreds_hd_qc_full.npz", "NumPy npz（X, ids, chrom, pos, markers）",
                  "int8 0/1/2", pa["X"].shape[0], pa["X"].shape[1], "MAF ≥ 5%、缺失率 ≤ 20%"))
else:
    print("full npz too large for free-plan 50MB limit:", buf.tell())
send("genotype_file", pd.DataFrame([{
    "name": n, "marker_set": "G2F_PHG_437k", "storage_path": p, "file_format": f, "coding": c, "n_samples": int(s),
    "n_markers": int(m), "ref_genome": "B73 v5", "source_id": SRC, "description": d} for n, p, f, c, s, m, d in files]))

# ---------- 分析紀錄 ----------
J = lambda f: json.load(open(f"{R}/{f}"))
target = json.load(open(f"{PROTO}/input_template/target.json"))
send("breeding_target", pd.DataFrame([{"name": "示範育種目標：產量優先、控制含水量與開花期", "spec": target}]))
runs = pd.DataFrame([
    {"run_id": "g2f_qc_blue", "analysis_type": "blue", "method": "品管（範圍、|z|>4 離群值）＋各環境遺傳力過濾＋BLUE",
     "description": "2018–2021 表型品管與跨環境 BLUE", "summary": J("qc_report.json")},
    {"run_id": "g2f_gwas_hd", "analysis_type": "gwas", "method": "EMMAX 混合線性模型（LOCO）＋基因組控制",
     "description": "高密度 SNP 全基因組關聯分析：DTA、PH、YLD", "summary": J("gwas_summary.json")},
    {"run_id": "g2f_gp_cv", "analysis_type": "genomic_prediction", "method": "GBLUP / RKHS / rrBLUP / LightGBM",
     "description": "基因組預測交叉驗證（新自交系分組 CV vs 隨機 CV）", "summary": J("hd_ingest_report.json")},
    {"run_id": "g2f_gxe_cv", "analysis_type": "gxe", "method": "反應範數模型 M0–M3、LightGBM",
     "description": "基因型×環境交互作用（G×E）與季中輔助性狀；CV1 與 2021 新年度預測", "summary": J("gxe_meta.json")},
    {"run_id": "g2f_rank_2021", "analysis_type": "ranking", "method": "GBLUP 育種值 ＋ 選拔指數",
     "description": "2021 目標環境全面篩選與親本／雜交種／新組合排名", "summary": J("ranking_meta.json"),
     "parameters": target},
])
send("analysis_run", runs)

gp = pd.read_csv(f"{R}/gp_cv_summary.csv")
send("model_cv_result", pd.DataFrame({"run_id": "g2f_gp_cv", "variable_id": gp.trait, "scheme": gp.scheme,
                                      "model": gp.model, "r_overall": gp.r_overall,
                                      "r_within_group": gp.r_within_tester, "rmse": gp.rmse,
                                      "group_definition": "同一測交種內"}))
gx = pd.read_csv(f"{R}/gxe_cv_summary.csv")
send("model_cv_result", pd.DataFrame({"run_id": "g2f_gxe_cv", "variable_id": "YLD", "scheme": gx.scheme,
                                      "model": gx.model, "r_within_group": gx.r_within_env, "rmse": gx.rmse,
                                      "r_env_means": gx.r_env_means, "group_definition": "同一試驗環境內"}))

blue = pd.read_csv(f"{R}/blue.csv")
traits = [c for c in blue.columns if c != "germplasm_id" and not c.endswith("_nenv")]
bl = pd.concat([pd.DataFrame({"germplasm_id": blue.germplasm_id, "variable_id": t, "blue": blue[t],
                              "n_env": blue[f"{t}_nenv"]}) for t in traits]).dropna(subset=["blue"])
bl["run_id"] = "g2f_qc_blue"; bl["n_env"] = bl.n_env.astype("Int64")
send("germplasm_blue", bl, batch=10000)

h2 = pd.read_csv(f"{R}/env_h2.csv").melt(id_vars="study_id", var_name="variable_id", value_name="h2").dropna()
h2["run_id"] = "g2f_qc_blue"
send("study_heritability", h2)

for t in ["DTA", "PH", "YLD"]:
    g = pd.read_csv(f"{R}/gwas_regions_{t}.csv").rename(columns={"start": "start_pos", "end": "end_pos",
                                                                  "level": "evidence_level"})
    g["run_id"] = "g2f_gwas_hd"; g["variable_id"] = t
    send("gwas_region", g)

te = pd.read_csv(f"{R}/tester_effects_YLD.csv").rename(columns={"Unnamed: 0": "tester_id"})
te["run_id"] = "g2f_rank_2021"; te["variable_id"] = "YLD"
send("tester_effect", te)

pr = pd.read_csv(f"{R}/hybrid_by_env_2021_predictions.csv").rename(columns={"Unnamed: 0": "germplasm_id"})
pr = pr.melt(id_vars="germplasm_id", var_name="study_id", value_name="predicted_value").dropna()
pr["run_id"] = "g2f_rank_2021"; pr["variable_id"] = "YLD"
send("prediction", pr, batch=10000)

rl = pd.read_csv(f"{R}/ranking_lines_all.csv").rename(columns={
    "parent1": "germplasm_id", "YLD_g": "yld_g", "MOI_g": "moi_g", "DTA_g": "dta_g", "PH_g": "ph_g",
    "YLD_rel": "yld_reliability", "index": "selection_index"})
rl["run_id"] = "g2f_rank_2021"
send("ranking_line", rl)

rh = pd.read_csv(f"{R}/ranking_hybrids_all.csv").rename(columns={
    "Unnamed: 0": "germplasm_id", "parent1": "parent1_id", "tester": "tester_id",
    "pred_adv_vs_env_mean_2021": "pred_adv_vs_env_mean", "YLD_rel": "yld_reliability", "DTA_pred": "dta_pred",
    "MOI_pred": "moi_pred", "YLD_blue_observed": "yld_blue_observed"})
rh["run_id"] = "g2f_rank_2021"
send("ranking_hybrid", rh)

rc = pd.read_csv(f"{R}/ranking_all_line_x_tester_combos.csv").rename(columns={
    "parent1": "parent1_id", "tester": "tester_id", "YLD_pred": "yld_pred", "DTA_pred": "dta_pred",
    "PH_pred": "ph_pred", "MOI_pred": "moi_pred", "index": "selection_index"})
rc["run_id"] = "g2f_rank_2021"
send("ranking_combo", rc)
print("done")
