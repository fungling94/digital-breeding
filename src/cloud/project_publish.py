"""專案流程步驟 3：把結果寫回「這個專案」。

資料表 breeding.project_result；檔案 breeding-projects/<project_id>/results/<run_id>/（CSV 與圖）。
每個專案各自保留最近 KEEP_PROJECT_RUNS 次成功的執行（預設 5），不影響其他專案。
用法：python3 project_publish.py <輸出資料夾> <pipeline_run_id>
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import supa

OUT, PRID = sys.argv[1], sys.argv[2]
BUCKET = "breeding-projects"
KEEP = int(os.environ.get("KEEP_PROJECT_RUNS", "5"))
FILES = {"ranking.csv": "text/csv", "crosses.csv": "text/csv", "gwas_regions.csv": "text/csv", "blue.csv": "text/csv",
         "manhattan.png": "image/png"}
pid = json.load(open(f"{OUT}/project.json"))["project_id"]
result = json.load(open(f"{OUT}/result.json"))
conn = supa.connect()
base = f"{pid}/results/{PRID}"
result["files"] = [f for f in FILES if os.path.exists(f"{OUT}/{f}")]
for f in result["files"]:
    supa.upload(BUCKET, f"{base}/{f}", open(f"{OUT}/{f}", "rb").read(), FILES[f])
with conn.cursor() as cur:
    cur.execute("""insert into breeding.project_result (run_id, project_id, result) values (%s, %s, %s)
                   on conflict (run_id) do update set result = excluded.result, created_at = now()""",
                (PRID, pid, json.dumps(result, ensure_ascii=False)))

old = supa.read_sql(conn, """select run_id from breeding.pipeline_run
                             where project_id = %s and status = 'succeeded' and run_id <> %s
                             order by started_at desc offset %s""", (pid, PRID, max(KEEP - 1, 0)))
for r in old.run_id:
    try:
        supa.remove(BUCKET, [f"{pid}/results/{r}/{f}" for f in FILES])
    except Exception as e:
        print("[cleanup] storage:", e, flush=True)
    with conn.cursor() as cur:
        cur.execute("delete from breeding.pipeline_run where run_id = %s and project_id = %s", (r, pid))
print("published", pid, PRID, flush=True)
