"""Cloud Run Job 進入點：從 Supabase 讀資料 → 跑 s2–s7 → 產生 PDF → 結果寫回 Supabase。

依 pipeline_run.project_id 決定跑哪一套：null＝G2F 示範資料（s2–s7）；有值＝該專案自己上傳的資料（project_*），只讀該專案的檔案。
每次執行在 breeding.pipeline_run 留一筆紀錄（running → succeeded / failed），網頁可據此顯示進度。
環境變數：
  RUN_ID        選填。網頁可先在 pipeline_run 插入 status='queued' 的一筆，再把 run_id 帶進來執行
  TRIGGERED_BY  選填，記錄是誰／什麼觸發（預設 manual）
  STEPS         選填，只跑部分步驟（除錯用），例：fetch,s2
"""
import json, os, subprocess, sys, time
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import supa

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
OUT = os.environ.get("WORK_DIR", "/tmp/out")
PRID = os.environ.get("RUN_ID") or "cr" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
os.makedirs(f"{OUT}/figs", exist_ok=True)

STEPS = [("fetch", f"{HERE}/fetch_supabase.py", [OUT], "從 Supabase 讀取資料與基因型"),
         ("s2", f"{SRC}/s2_qc.py", [OUT], "品管與 BLUE"),
         ("s3", f"{SRC}/s3_gwas.py", [OUT], "GWAS"),
         ("s4", f"{SRC}/s4_gp.py", [OUT], "基因組預測交叉驗證"),
         ("s5", f"{SRC}/s5_gxe.py", [OUT], "G×E 模型"),
         ("s6", f"{SRC}/s6_rank.py", [OUT], "候選排名"),
         ("s7", f"{SRC}/s7_figs.py", [OUT], "報告圖"),
         ("report", f"{HERE}/report_pdf.py", [OUT, PRID], "PDF 報告"),
         ("publish", f"{HERE}/publish_supabase.py", [OUT, PRID], "寫回 Supabase")]
# 使用者自建專案：不限作物、性狀與染色體數
PROJECT_STEPS = [("fetch", f"{HERE}/project_fetch.py", [OUT, PRID], "讀取本專案上傳的資料"),
                 ("analyze", f"{SRC}/project_analyze.py", [OUT], "品管、BLUE、GWAS、基因組預測與排名"),
                 ("publish", f"{HERE}/project_publish.py", [OUT, PRID], "寫回本專案結果")]
only = [s for s in os.environ.get("STEPS", "").split(",") if s]


def set_status(**kw):
    conn = supa.connect()
    cols = ", ".join(f"{k} = %({k})s" for k in kw)
    with conn.cursor() as cur:
        cur.execute(f"update breeding.pipeline_run set {cols} where run_id = %(run_id)s", {**kw, "run_id": PRID})
    conn.close()


conn = supa.connect()
with conn.cursor() as cur:
    cur.execute("""insert into breeding.pipeline_run (run_id, status, triggered_by, execution_name, image, started_at)
                   values (%s, 'running', %s, %s, %s, now())
                   on conflict (run_id) do update set status = 'running', started_at = now(), error = null,
                     execution_name = excluded.execution_name, image = excluded.image""",
                (PRID, os.environ.get("TRIGGERED_BY", "manual"), os.environ.get("CLOUD_RUN_EXECUTION"),
                 os.environ.get("IMAGE")))
    cur.execute("select project_id from breeding.pipeline_run where run_id = %s", (PRID,))
    project_id = cur.fetchone()[0]
conn.close()
if project_id:
    STEPS = PROJECT_STEPS
print(f"=== pipeline run {PRID}（{'專案 ' + project_id if project_id else 'G2F 示範資料'}）===", flush=True)

timing, tail = {}, []
try:
    for name, script, args, label in STEPS:
        if only and name not in only:
            continue
        t0 = time.time()
        print(f"\n=== [{name}] {label} ===", flush=True)
        env = dict(os.environ, KNOWN_GENES=os.environ.get("KNOWN_GENES", "/app/ref/key_gene_B73v5.csv"))
        p = subprocess.Popen([sys.executable, script, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, env=env, cwd=OUT)
        tail = []
        for line in p.stdout:
            print(line, end="", flush=True)
            tail = (tail + [line])[-40:]
        if p.wait() != 0:
            raise RuntimeError(f"步驟 {name}（{label}）失敗，結束代碼 {p.returncode}")
        timing[name] = round(time.time() - t0, 1)
        print(f"=== [{name}] done in {timing[name]} s ===", flush=True)
    summary = {"step_seconds": timing}
    for f in ["ingest_summary.json", "ranking_meta.json"]:
        if os.path.exists(f"{OUT}/{f}"):
            summary[f.replace(".json", "")] = json.load(open(f"{OUT}/{f}"))
    set_status(status="succeeded", finished_at=datetime.now(timezone.utc), summary=json.dumps(summary, ensure_ascii=False))
    print(f"\n=== pipeline run {PRID} succeeded ===", flush=True)
except Exception as e:
    err = f"{e}\n" + "".join(tail)[-3000:]
    print(err, file=sys.stderr, flush=True)
    try:
        set_status(status="failed", finished_at=datetime.now(timezone.utc), error=err,
                   summary=json.dumps({"step_seconds": timing}, ensure_ascii=False))
    finally:
        sys.exit(1)
