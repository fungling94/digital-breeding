"""步驟 9（雲端版）：把本次分析結果寫回 Supabase。

資料表（schema breeding）：analysis_run、model_cv_result、germplasm_blue、study_heritability、gwas_region、
  tester_effect、prediction、ranking_line、ranking_hybrid、ranking_combo；run_id = <pipeline_run_id>_<分析類型>
Storage（bucket breeding-reports）：<pipeline_run_id>/report.pdf 與 figs/*.png
並只保留最近 KEEP_RUNS 次成功的雲端執行（預設 3），舊的結果與報告自動刪除，避免免費方案 500 MB 資料庫額度用完。

用法：python3 publish_supabase.py <輸出資料夾> <pipeline_run_id>
"""
import glob, json, os, sys
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import supa

OUT, PRID = sys.argv[1], sys.argv[2]
BUCKET = "breeding-reports"
KEEP = int(os.environ.get("KEEP_RUNS", "3"))
conn = supa.connect()
J = lambda f: json.load(open(f"{OUT}/{f}"))
rid = lambda t: f"{PRID}_{t}"
target = J("target.json") if os.path.exists(f"{OUT}/target.json") else None

# ---------- 報告與圖 ----------
report_path = f"{PRID}/report.pdf"
supa.upload(BUCKET, report_path, open(f"{OUT}/report.pdf", "rb").read(), "application/pdf")
figs = []
for f in sorted(glob.glob(f"{OUT}/figs/fig*.png")):
    p = f"{PRID}/figs/{os.path.basename(f)}"
    supa.upload(BUCKET, p, open(f, "rb").read(), "image/png")
    figs.append(p)

with conn.transaction():
    with conn.cursor() as cur:
        cur.execute("delete from breeding.analysis_run where pipeline_run_id = %s", (PRID,))  # 重跑同一 run 時先清掉
    runs = pd.DataFrame([
        {"run_id": rid("blue"), "analysis_type": "blue", "method": "品管（範圍、|z|>4 離群值）＋各環境遺傳力過濾＋BLUE",
         "description": "表型品管與跨環境 BLUE", "summary": J("qc_report.json")},
        {"run_id": rid("gwas"), "analysis_type": "gwas", "method": "EMMAX 混合線性模型（LOCO）＋基因組控制",
         "description": "高密度 SNP 全基因組關聯分析：DTA、PH、YLD", "summary": J("gwas_summary.json")},
        {"run_id": rid("gp"), "analysis_type": "genomic_prediction", "method": "GBLUP / RKHS / rrBLUP / LightGBM",
         "description": "基因組預測交叉驗證（新自交系分組 CV vs 隨機 CV）", "summary": J("ingest_summary.json")},
        {"run_id": rid("gxe"), "analysis_type": "gxe", "method": "反應範數模型 M0–M3、LightGBM",
         "description": "基因型×環境交互作用（G×E）與季中輔助性狀", "summary": J("gxe_meta.json")},
        {"run_id": rid("rank"), "analysis_type": "ranking", "method": "GBLUP 育種值 ＋ 選拔指數",
         "description": "目標環境全面篩選與親本／雜交種／新組合排名", "summary": J("ranking_meta.json"),
         "parameters": target},
    ])
    runs["pipeline_run_id"] = PRID
    supa.copy_df(conn, "analysis_run", runs)

    gp = pd.read_csv(f"{OUT}/gp_cv_summary.csv")
    supa.copy_df(conn, "model_cv_result", pd.DataFrame({
        "run_id": rid("gp"), "variable_id": gp.trait, "scheme": gp.scheme, "model": gp.model, "r_overall": gp.r_overall,
        "r_within_group": gp.r_within_tester, "rmse": gp.rmse, "group_definition": "同一測交種內"}))
    gx = pd.read_csv(f"{OUT}/gxe_cv_summary.csv")
    supa.copy_df(conn, "model_cv_result", pd.DataFrame({
        "run_id": rid("gxe"), "variable_id": "YLD", "scheme": gx.scheme, "model": gx.model,
        "r_within_group": gx.r_within_env, "rmse": gx.rmse,
        "r_env_means": gx["r_env_means"] if "r_env_means" in gx else None, "group_definition": "同一試驗環境內"}))

    blue = pd.read_csv(f"{OUT}/blue.csv")
    traits = [c for c in blue.columns if c != "germplasm_id" and not c.endswith("_nenv")]
    bl = pd.concat([pd.DataFrame({"germplasm_id": blue.germplasm_id, "variable_id": t, "blue": blue[t],
                                  "n_env": blue[f"{t}_nenv"]}) for t in traits]).dropna(subset=["blue"])
    bl["n_env"] = bl.n_env.astype("Int64")
    bl.insert(0, "run_id", rid("blue"))
    supa.copy_df(conn, "germplasm_blue", bl)

    h2 = pd.read_csv(f"{OUT}/env_h2.csv").melt(id_vars="study_id", var_name="variable_id", value_name="h2").dropna()
    h2.insert(0, "run_id", rid("blue"))
    supa.copy_df(conn, "study_heritability", h2)

    cols = ["lead_snp", "chrom", "lead_pos", "start_pos", "end_pos", "n_snps", "p_loco", "fdr_q_loco", "p_gc", "effect",
            "maf", "bonferroni", "evidence_level", "r2_approx", "known_gene_nearby"]
    for t in ["DTA", "PH", "YLD"]:
        f = f"{OUT}/gwas_regions_{t}.csv"
        if os.path.getsize(f) < 5:  # 沒有任何候選區段
            continue
        g = pd.read_csv(f).rename(columns={"start": "start_pos", "end": "end_pos", "level": "evidence_level"})
        g = g[[c for c in cols if c in g.columns]]
        g.insert(0, "variable_id", t); g.insert(0, "run_id", rid("gwas"))
        supa.copy_df(conn, "gwas_region", g)

    te = pd.read_csv(f"{OUT}/tester_effects_YLD.csv").rename(columns={"Unnamed: 0": "tester_id"})
    te.insert(0, "variable_id", "YLD"); te.insert(0, "run_id", rid("rank"))
    supa.copy_df(conn, "tester_effect", te[["run_id", "tester_id", "variable_id", "effect_vs_baseline", "n_hybrids"]])

    pr = pd.read_csv(f"{OUT}/hybrid_by_env_2021_predictions.csv").rename(columns={"Unnamed: 0": "germplasm_id"})
    pr = pr.melt(id_vars="germplasm_id", var_name="study_id", value_name="predicted_value").dropna()
    pr.insert(0, "run_id", rid("rank")); pr["variable_id"] = "YLD"
    supa.copy_df(conn, "prediction", pr[["run_id", "germplasm_id", "study_id", "variable_id", "predicted_value"]])

    rl = pd.read_csv(f"{OUT}/ranking_lines_all.csv").rename(columns={
        "parent1": "germplasm_id", "YLD_g": "yld_g", "MOI_g": "moi_g", "DTA_g": "dta_g", "PH_g": "ph_g",
        "YLD_rel": "yld_reliability", "index": "selection_index"})
    rl.insert(0, "run_id", rid("rank"))
    supa.copy_df(conn, "ranking_line", rl)

    rh = pd.read_csv(f"{OUT}/ranking_hybrids_all.csv").rename(columns={
        "Unnamed: 0": "germplasm_id", "parent1": "parent1_id", "tester": "tester_id",
        "pred_adv_vs_env_mean_2021": "pred_adv_vs_env_mean", "YLD_rel": "yld_reliability", "DTA_pred": "dta_pred",
        "MOI_pred": "moi_pred", "YLD_blue_observed": "yld_blue_observed"})
    rh["n_env_observed"] = rh.n_env_observed.astype("Int64")
    rh.insert(0, "run_id", rid("rank"))
    supa.copy_df(conn, "ranking_hybrid", rh)

    if os.path.exists(f"{OUT}/ranking_all_line_x_tester_combos.csv"):
        rc = pd.read_csv(f"{OUT}/ranking_all_line_x_tester_combos.csv").rename(columns={
            "parent1": "parent1_id", "tester": "tester_id", "YLD_pred": "yld_pred", "DTA_pred": "dta_pred",
            "PH_pred": "ph_pred", "MOI_pred": "moi_pred", "index": "selection_index"})
        rc.insert(0, "run_id", rid("rank"))
        supa.copy_df(conn, "ranking_combo", rc)

    with conn.cursor() as cur:
        cur.execute("update breeding.pipeline_run set report_path = %s, figure_paths = %s where run_id = %s",
                    (f"{BUCKET}/{report_path}", json.dumps(figs), PRID))

# ---------- 只保留最近 KEEP 次成功執行 ----------
old = supa.read_sql(conn, """select run_id from breeding.pipeline_run where status = 'succeeded' and project_id is null and run_id <> %s
                             order by started_at desc offset %s""", (PRID, max(KEEP - 1, 0)))
for r in old.run_id:
    try:
        objs = [f"{r}/report.pdf"] + [f"{r}/figs/{os.path.basename(p)}" for p in figs]
        supa.remove(BUCKET, objs)
    except Exception as e:
        print("[cleanup] storage:", e, flush=True)
    with conn.cursor() as cur:
        cur.execute("delete from breeding.pipeline_run where run_id = %s", (r,))  # 連帶刪除該次所有結果
    print("[cleanup] removed old run", r, flush=True)
print("published", PRID, flush=True)
