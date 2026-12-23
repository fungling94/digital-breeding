"""專案流程步驟 1：只下載「這次執行所屬專案」上傳的檔案。

用法：python3 project_fetch.py <輸出資料夾> <pipeline_run_id>
輸出：<輸出資料夾>/project.json、<輸出資料夾>/data/<資料集>.gz
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import supa

OUT, PRID = sys.argv[1], sys.argv[2]
BUCKET = "breeding-projects"
conn = supa.connect()
pj = supa.read_sql(conn, """select p.project_id, p.name, p.crop, p.target from breeding.project p
                            join breeding.pipeline_run r using (project_id) where r.run_id = %s""", (PRID,))
if pj.empty:
    raise SystemExit("找不到這次執行所屬的專案")
pj = pj.iloc[0].to_dict()
ds = supa.read_sql(conn, """select dataset, file_name, file_format, storage_path, column_map, trait_columns
                            from breeding.project_dataset where project_id = %s""", (pj["project_id"],))
os.makedirs(f"{OUT}/data", exist_ok=True)
pj["datasets"] = {}
for d in ds.to_dict("records"):
    if not d["storage_path"].startswith(pj["project_id"] + "/"):  # 資料庫也有同樣的限制；這裡再確認一次
        raise SystemExit("檔案不屬於這個專案，停止分析")
    path = f"{OUT}/data/{d['dataset']}.gz"
    with open(path, "wb") as f:
        f.write(supa.download(BUCKET, d["storage_path"]))
    pj["datasets"][d["dataset"]] = {**d, "path": path}
json.dump(pj, open(f"{OUT}/project.json", "w"), ensure_ascii=False, indent=1)
print("project", pj["project_id"], pj["name"], "datasets:", ", ".join(pj["datasets"]), flush=True)
