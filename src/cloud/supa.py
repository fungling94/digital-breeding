"""Supabase 連線工具：Postgres（資料表）與 Storage（檔案）。

需要的環境變數（Cloud Run Job 會自動帶入，密碼與金鑰來自 Secret Manager）：
  SUPABASE_URL           例：https://icgvetfwqquehztmlodw.supabase.co
  SUPABASE_DB_PASSWORD   breeding_runner 角色的密碼（Secret Manager）
  SUPABASE_SECRET_KEY    Supabase 的 secret / service_role 金鑰（Secret Manager；只用來讀寫 Storage）
選填：
  SUPABASE_DB_USER       預設 breeding_runner
  SUPABASE_POOLER_HOST   預設依序嘗試 aws-1 / aws-0 的 ap-southeast-1 連線池
"""
import io, json, os, time, urllib.parse, urllib.request
import pandas as pd
import psycopg

URL = os.environ.get("SUPABASE_URL", "https://icgvetfwqquehztmlodw.supabase.co").rstrip("/")
REF = urllib.parse.urlparse(URL).hostname.split(".")[0]
REGION = os.environ.get("SUPABASE_REGION", "ap-southeast-1")


def connect():
    """經由 Supabase 連線池（Supavisor，session 模式，IPv4）連線；Cloud Run 預設沒有 IPv6 對外連線。"""
    user = os.environ.get("SUPABASE_DB_USER", "breeding_runner")
    pw = os.environ["SUPABASE_DB_PASSWORD"]
    hosts = [os.environ["SUPABASE_POOLER_HOST"]] if os.environ.get("SUPABASE_POOLER_HOST") else \
        [f"aws-1-{REGION}.pooler.supabase.com", f"aws-0-{REGION}.pooler.supabase.com"]
    err = None
    for h in hosts:
        try:
            conn = psycopg.connect(host=h, port=5432, dbname="postgres", user=f"{user}.{REF}", password=pw,
                                   sslmode="require", connect_timeout=20, autocommit=True)
            print(f"[db] connected via {h}", flush=True)
            return conn
        except psycopg.OperationalError as e:
            err = e
            print(f"[db] {h}: {str(e).strip()[:200]}", flush=True)
    raise err


def read_sql(conn, sql, params=None) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        cols = [d.name for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def _clean(v):
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, float) and v.is_integer():
        return int(v)  # 例：1234.0 → 1234，才能寫進 integer 欄位
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return v


def copy_df(conn, table: str, df: pd.DataFrame, batch: int = 5000):
    """大量寫入。breeding 的表都開了 RLS，Postgres 不允許 COPY，所以改用批次 INSERT（psycopg 會以 pipeline 送出）。"""
    cols = list(df.columns)
    sql = f"insert into breeding.{table} ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))})"
    rows = [[_clean(v) for v in row] for row in df.itertuples(index=False, name=None)]
    with conn.cursor() as cur:
        for i in range(0, len(rows), batch):
            cur.executemany(sql, rows[i:i + batch])
    print(f"[db] {table}: {len(df)} rows", flush=True)


# ---------------- Storage ----------------
def _headers(extra=None):
    key = os.environ["SUPABASE_SECRET_KEY"]
    # apikey 與 Authorization 都要帶：只帶 apikey 時 Storage 會把請求當成匿名，私有 bucket 會回「Bucket not found」。
    # 新版 sb_secret_ 金鑰放在 Authorization 時，Supabase 閘道會換成 service_role 身分；舊版 service_role 本身就是 JWT。
    h = {"apikey": key, "Authorization": f"Bearer {key}"}
    h.update(extra or {})
    return h


def _req(method, path, data=None, headers=None, timeout=600):
    for attempt in range(5):
        try:
            req = urllib.request.Request(f"{URL}/storage/v1/{path}", data=data, method=method, headers=_headers(headers))
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:300]
            if e.code < 500 or attempt == 4:
                raise RuntimeError(f"storage {method} {path}: {e.code} {msg}") from None
        except OSError:
            if attempt == 4:
                raise
        time.sleep(2 ** attempt)


def download(bucket: str, path: str) -> bytes:
    b = _req("GET", f"object/{bucket}/{urllib.parse.quote(path)}")
    print(f"[storage] downloaded {bucket}/{path} ({len(b)/1e6:.1f} MB)", flush=True)
    return b


def upload(bucket: str, path: str, data: bytes, content_type: str):
    _req("POST", f"object/{bucket}/{urllib.parse.quote(path)}", data=data,
         headers={"Content-Type": content_type, "x-upsert": "true"})
    print(f"[storage] uploaded {bucket}/{path} ({len(data)/1e6:.2f} MB)", flush=True)


def remove(bucket: str, paths: list):
    if paths:
        _req("DELETE", f"object/{bucket}", data=json.dumps({"prefixes": paths}).encode(),
             headers={"Content-Type": "application/json"})
