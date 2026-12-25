"""數位育種地端版：在自己的電腦上開專案、選 Excel、執行分析、看結果。

- 網頁只在本機（127.0.0.1）開放，其他電腦連不進來；程式不會連到任何外部網站。
- 資料與結果放在 %LOCALAPPDATA%\\DigitalBreeding（不放「文件」，因為該資料夾常被 OneDrive 同步到雲端）。
- 分析直接使用與雲端版相同的 src/project_analyze.py。

用法：python app.py [--no-browser] [--data 資料夾]；--quit 會結束正在執行的程式（解除安裝與更新時使用）
"""
import argparse, csv, hmac, json, os, re, secrets, shutil, subprocess, sys, tempfile, threading, time, traceback, webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit
from urllib.request import Request, urlopen

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # 內附的精簡版 Python 不會自動加入程式所在資料夾
import forecast, intake

ROOT = os.path.dirname(HERE)
first = lambda *ps: next((p for p in ps if os.path.exists(p)), ps[0])
ANALYZE = first(f"{HERE}/src/project_analyze.py", f"{ROOT}/src/project_analyze.py")  # 前者：安裝後；後者：開發時
sys.path.append(os.path.dirname(ANALYZE))  # 對答案時使用 src/locations.py
STATIC = {"/": (f"{HERE}/static/index.html", "text/html"), "/app.js": (f"{HERE}/static/app.js", "text/javascript"),
          "/style.css": (first(f"{HERE}/static/style.css", f"{ROOT}/web/app/globals.css"), "text/css"),
          "/icon.ico": (first(f"{HERE}/icon.ico", f"{HERE}/samples/icon.ico"), "image/x-icon")}
SAMPLES = {**{k: (n, f"{HERE}/samples/{k}.xlsx") for k, n in [("corn_train", "玉米訓練資料2018-2020.xlsx"), ("corn_predict", "玉米預測名單2021.xlsx"),
                                                               ("corn_answer", "玉米實測值2021.xlsx")]},
           "template": ("空白範本.xlsx", f"{HERE}/samples/template.xlsx")}
RESULTS = {"results.xlsx": "分析結果.xlsx", "predict.csv": "預測名單.csv", "ranking.csv": "完整排名.csv", "by_location.csv": "各地區排名.csv", "crosses.csv": "雜交組合.csv", "gwas_regions.csv": "GWAS區段.csv",
           "blue.csv": "平均表現BLUE.csv", "manhattan.png": "曼哈頓圖.png"}
PORTS = range(8765, 8785)
KEEP_RUNS = 5
SLOTS = {"train": "data", "predict": "predict", "answer": "answer"}  # 訓練資料、要預測的材料、事後實測值
MAX_UPLOAD = 4 * 1024 ** 3
WIN = os.name == "nt"
LOCK = threading.RLock()  # 保護專案檔案與執行狀態
now = lambda: datetime.now().isoformat(timespec="seconds")


class UserError(Exception):
    pass


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f: return json.load(f)
    except FileNotFoundError: return default


def write_json(path, obj):
    with open(path + ".tmp", "w", encoding="utf-8") as f: json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)  # 寫到一半斷電也不會留下壞檔


def total_memory():
    """這台電腦的實體記憶體（bytes）"""
    if not WIN: return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong), *((k, ctypes.c_ulonglong) for k in ("total", "avail", "a", "b", "c", "d", "e"))]
    st = Status(size=ctypes.sizeof(Status))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
    return st.total


def memory_need(have):
    """粗估分析尖峰用量（bytes）：基因型矩陣（材料 × 標記）加上各染色體的親緣關係矩陣（材料 × 材料）"""
    g = have.get("genotype")
    if not g: return 0
    lines, markers = (g["n_cols"], g["n_rows"]) if g["file_format"] == "vcf" else (g["n_rows"], g["n_cols"])
    n = max(lines, have.get("germplasm", {}).get("n_rows", 0))
    return int(5e8 + 12 * n * markers + 220 * n * n + 24 * n * min(20000, markers / 5))


# ---------- 專案 ----------
class Store:
    def __init__(self, data):
        self.data, self.projects = data, f"{data}/projects"
        os.makedirs(self.projects, exist_ok=True)
        self.proc = None  # (專案, 執行編號, Popen)

    def dir(self, pid):
        if not re.fullmatch(r"p[0-9a-f]{12}", pid) or not os.path.exists(f"{self.projects}/{pid}/meta.json"): raise UserError("找不到這個專案")
        return f"{self.projects}/{pid}"

    def run_dir(self, pid, rid):
        d = f"{self.dir(pid)}/runs/{rid}"
        if not re.fullmatch(r"r\d{14}", rid) or not os.path.isdir(d): raise UserError("找不到這次分析")
        return d

    def runs(self, pid):
        d = f"{self.dir(pid)}/runs"
        ids = sorted(os.listdir(d), reverse=True) if os.path.isdir(d) else []
        return [{"id": r, **s} for r in ids if (s := read_json(f"{d}/{r}/status.json"))]

    def list(self):
        out = []
        for pid in os.listdir(self.projects):
            m = read_json(f"{self.projects}/{pid}/meta.json")
            if not m: continue
            runs = self.runs(pid)
            out.append({"id": pid, **m, "n_datasets": len(intake.metas(f"{self.projects}/{pid}/data")), "last": runs[0] if runs else None})
        return sorted(out, key=lambda p: p["created"], reverse=True)

    def create(self, name, crop, weights=None):
        name, crop = str(name or "").strip(), str(crop or "").strip()
        if not name or len(name) > 80 or not crop or len(crop) > 60: raise UserError("請填寫專案名稱（80 字內）與作物（60 字內）")
        if any(p["name"] == name for p in self.list()): raise UserError("已有同名的專案，請換一個名稱")
        pid = "p" + secrets.token_hex(6)
        os.makedirs(f"{self.projects}/{pid}/data"); os.makedirs(f"{self.projects}/{pid}/runs")
        write_json(f"{self.projects}/{pid}/meta.json", {"name": name, "crop": crop, "weights": weights or {}, "created": now()})
        return pid

    def detail(self, pid):
        d = self.dir(pid)
        have = intake.metas(f"{d}/data")
        checks = read_json(f"{d}/checks.json", {})
        extra = {k: [{"id": ds, "file": v["file_name"], "issues": checks.get(k, {}).get(ds, [])} for ds, v in intake.metas(f"{d}/{k}").items()]
                 for k in ("predict", "answer")}
        checks = checks.get("train", {})
        traits = have.get("plots", {}).get("trait_columns", [])
        m = read_json(f"{d}/meta.json")
        w = {t: m["weights"].get(t, 0) for t in traits}
        miss, mem, ram = intake.missing(have), memory_need(have), total_memory()
        errors = [k for k in have if any(i["level"] == "error" for i in checks.get(k, []))]
        bad = [x["id"] for x in extra["predict"] if any(i["level"] == "error" for i in x["issues"])]
        block = ("還缺少：" + "、".join(map(intake.label, miss)) + "。" if miss
                 else "請先修正有錯誤的資料：" + "、".join(map(intake.label, errors)) + "。" if errors
                 else "請先修正或移除要預測的材料：" + "、".join(map(intake.label, bad)) + "。" if bad
                 else f"這份資料估計需要 {mem / 2 ** 30:.0f} GB 記憶體，這台電腦只有 {ram / 2 ** 30:.0f} GB。請先減少標記數（例如每 50 kb 留 1 個）。" if mem > 0.85 * ram
                 else "請先設定並儲存選拔目標。" if not any(w.values()) else "")
        return {"id": pid, **m, "weights": w, "missing": miss, "blocker": block, "memory_gb": round(mem / 2 ** 30, 1), **extra, "runs": self.runs(pid),
                "datasets": [{"id": k, "file": v["file_name"], "issues": checks.get(k, [])} for k, v in have.items()]}

    def forecast(self, pid, out):
        """各地區排名、預測名單前 50 名；使用者放了實測值就一併對答案"""
        if not os.path.exists(f"{out}/result.json"): return {}
        res = {}
        ans, ok = f"{self.dir(pid)}/answer", self.detail(pid)["answer"]
        ok = ok and not any(i["level"] == "error" for i in ok[0]["issues"])
        weights = read_json(f"{out}/project.json")["target"]["weights"]
        if os.path.exists(f"{out}/locations.json"):
            res["by_location"] = forecast.by_location(out, weights, ans if ok else None, [f"{self.dir(pid)}/{k}" for k in ("data", "predict")])
        if not os.path.exists(f"{out}/predict.json"): return res
        with open(f"{out}/predict.csv", encoding="utf-8-sig", newline="") as f: rows = [r for _, r in zip(range(50), csv.DictReader(f))]
        return {**res, "predict": {**read_json(f"{out}/predict.json"), "rows": rows,
                            "score": forecast.evaluate(out, ans, weights) if ok else None}}

    def busy(self, pid=None):
        return bool(self.proc) and (pid is None or self.proc[0] == pid)

    def edit(self, pid):
        d = self.dir(pid)
        if self.busy(pid): raise UserError("分析執行中，結束後才能更改這個專案")
        return d

    def recheck(self, d):
        write_json(f"{d}/checks.json", {"train": intake.check(f"{d}/data"), "predict": intake.check_predict(f"{d}/predict", f"{d}/data"),
                                        "answer": intake.check_answer(f"{d}/answer", f"{d}/data")})

    def import_file(self, pid, path, name, sheet=None, force=None, slot="train"):
        with LOCK:
            d = self.edit(pid)
            os.makedirs(f"{d}/{SLOTS[slot]}", exist_ok=True)
            found = intake.import_file(path, name, f"{d}/{SLOTS[slot]}", sheet, force, ("plots",) if slot == "answer" else None)
            self.recheck(d)
        return found

    def remove_dataset(self, pid, ds, slot):
        with LOCK:
            d = self.edit(pid)
            if ds not in intake.DATASETS or slot not in SLOTS: raise UserError("沒有這種資料集")
            for ext in ("gz", "json"):
                if os.path.exists(f := f"{d}/{SLOTS[slot]}/{ds}.{ext}"): os.remove(f)
            self.recheck(d)

    def set_weights(self, pid, weights):
        with LOCK:
            d = self.edit(pid)
            m = read_json(f"{d}/meta.json")
            try: m["weights"] = {str(t): max(-10.0, min(10.0, float(v))) for t, v in weights.items() if float(v)}
            except (TypeError, ValueError, AttributeError): raise UserError("權重必須是數字")
            write_json(f"{d}/meta.json", m)

    def delete(self, pid):
        with LOCK: shutil.rmtree(self.edit(pid))

    # ---------- 執行分析 ----------
    def start(self, pid):
        with LOCK:
            if self.busy(): raise UserError("已有分析在執行，請等它結束")
            info, d = self.detail(pid), self.dir(pid)
            if info["blocker"]: raise UserError(info["blocker"])
            rid = datetime.now().strftime("r%Y%m%d%H%M%S")
            out = f"{d}/runs/{rid}"
            if os.path.exists(out): raise UserError("請稍候一秒再執行")
            shutil.copytree(f"{d}/data", f"{out}/data")
            if info["predict"]:
                forecast.merge(f"{d}/data", f"{d}/predict", f"{out}/data")
                write_json(f"{out}/targets.json", forecast.targets(f"{d}/predict"))
            ds = {k: {**v, "path": f"{out}/data/{k}.gz"} for k, v in intake.metas(f"{out}/data").items()}
            write_json(f"{out}/project.json", {"project_id": pid, "name": info["name"], "crop": info["crop"],
                                               "target": {"weights": info["weights"]}, "datasets": ds, "by_location": True})
            write_json(f"{out}/status.json", {"status": "running", "started": now()})
            env = {**os.environ, "MPLCONFIGDIR": f"{self.data}/cache"}
            exe = re.sub(r"pythonw\.exe$", "python.exe", sys.executable, flags=re.I)
            log = open(f"{out}/log.txt", "w", encoding="utf-8")
            try:
                # -X utf8：Windows 預設用 Big5 讀寫檔案，分析程式需要 UTF-8
                p = subprocess.Popen([exe, "-X", "utf8", "-u", ANALYZE, out], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                     cwd=out, env=env, creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0)
            except OSError as e:
                write_json(f"{out}/status.json", {"status": "failed", "started": now(), "finished": now(), "error": f"無法啟動分析程式：{e}"})
                raise UserError(f"無法啟動分析程式：{e}")
            finally: log.close()
            self.proc = (pid, rid, p)
            threading.Thread(target=self.watch, args=(pid, rid, p, out), daemon=True).start()
            return rid

    def watch(self, pid, rid, p, out):
        code = p.wait()
        st = read_json(f"{out}/status.json")
        try:
            if st["status"] == "running":
                if code == 0:
                    if os.path.exists(f"{out}/targets.json"): forecast.write_list(out, read_json(f"{out}/targets.json"))
                    export_excel(out)
                    st["status"] = "succeeded"
                else:
                    st.update(status="failed", error=self.log(out)[-3000:] or f"結束代碼 {code}")
        except Exception as e:
            traceback.print_exc()
            st.update(status="failed", error=f"整理結果時發生錯誤：{e}")
        with LOCK:
            if read_json(f"{out}/status.json")["status"] == "running":  # 使用者可能在整理結果時按了停止
                write_json(f"{out}/status.json", {**st, "finished": now()})
            self.proc = None
            shutil.rmtree(f"{out}/data", ignore_errors=True)  # 輸入資料仍在專案裡，不重複保存
            ok = [r["id"] for r in self.runs(pid) if r["status"] == "succeeded"]
            stale = ok[KEEP_RUNS:] + [r["id"] for r in self.runs(pid) if r["status"] != "succeeded"][KEEP_RUNS:]
            for r in stale: shutil.rmtree(f"{self.dir(pid)}/runs/{r}", ignore_errors=True)

    def stop(self):
        with LOCK:
            if not self.proc: return
            pid, rid, p = self.proc
            f = f"{self.run_dir(pid, rid)}/status.json"
            write_json(f, {**read_json(f), "status": "failed", "finished": now(), "error": "使用者停止了這次分析"})
            p.terminate()

    def recover(self):
        """上次程式中途關閉時，把未完成的分析標成失敗"""
        for p in self.list():
            for r in self.runs(p["id"]):
                if r.pop("status") == "running":
                    write_json(f"{self.run_dir(p['id'], r['id'])}/status.json", {**r, "status": "failed", "finished": now(), "error": "程式在分析完成前關閉"})

    @staticmethod
    def log(out):
        try:
            with open(f"{out}/log.txt", encoding="utf-8", errors="replace") as f: return f.read()
        except FileNotFoundError: return ""


def location_csv(out):
    """各地點的資料量與「藏一年」檢查結果，寫成表格"""
    text = {"checked": "藏一年時當地較準", "not_better": "藏一年時沒有較準", "unchecked": "只有一年資料，無法檢查", "weather": "沒種過，用氣象推估"}
    keys = ["n_entries", "n_check", "r_overall", "r_local", "rt_overall", "rt_local"]
    with open(f"{out}/location_check.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(["location", "trait", "check", "years", *keys])
        for x in read_json(f"{out}/locations.json")["locations"]:
            for t, c in x["traits"].items():
                w.writerow([x["location"], t, text[c["status"]], "、".join(c["years"]), *("" if c[k] is None else round(c[k], 4) for k in keys)])


def export_excel(out):
    """把各個結果表合成一個 Excel 檔"""
    from openpyxl import Workbook
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    wb = Workbook(write_only=True)
    if os.path.exists(f"{out}/locations.json"): location_csv(out)
    for sheet, f in [("預測名單", "predict.csv"), ("各地區排名", "by_location.csv"), ("各地區準確度", "location_check.csv"), ("候選材料排名", "ranking.csv"), ("建議雜交組合", "crosses.csv"), ("GWAS 區段", "gwas_regions.csv"), ("平均表現 BLUE", "blue.csv")]:
        if not os.path.exists(f"{out}/{f}"): continue
        ws = wb.create_sheet(sheet); ws.freeze_panes = "A2"; n = 0
        with open(f"{out}/{f}", encoding="utf-8-sig", newline="") as fh:
            rd = csv.reader(fh); hdr = next(rd)
            text = {i for i, h in enumerate(hdr) if h in ("germplasm_id", "type", "parent1", "parent2", "trait", "marker", "chrom", "level", "tested", "location", "years", "check")}
            head = [WriteOnlyCell(ws, h) for h in hdr]
            for c in head: c.font = Font(bold=True)
            ws.append(head)
            for r in rd:
                cells = []; n += 1
                for i, v in enumerate(r):
                    if i not in text:
                        try: v = float(v) if v else None
                        except ValueError: pass
                    c = WriteOnlyCell(ws, v)
                    if isinstance(v, str): c.data_type = "s"  # 代號以 = 開頭時不當成公式
                    cells.append(c)
                ws.append(cells)
            if f == "by_location.csv": ws.auto_filter.ref = f"A1:{get_column_letter(len(hdr))}{n + 1}"  # 方便只看一個地點
    wb.save(f"{out}/results.xlsx")


# ---------- 本機網頁 ----------
class Handler(BaseHTTPRequestHandler):
    store = token = None
    protocol_version = "HTTP/1.1"

    def log_message(self, *a): pass

    def send(self, code, body, ctype="application/json", name=None, cookie=False):
        if not isinstance(body, bytes): body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text/") or ctype.endswith("json") else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        # 瀏覽器只准載入本程式自己的檔案，網頁不可能把資料送到外部網站
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if name: self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(name)}")
        if cookie: self.send_header("Set-Cookie", f"db_local={self.token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000")
        if self.close_connection: self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def send_path(self, path, ctype, name=None):
        with open(path, "rb") as f: self.send(200, f.read(), ctype, name)

    def allowed(self, url):
        """只接受本機網址，而且要帶有啟動時產生的通行碼（同一台電腦的其他 Windows 使用者也看不到資料）"""
        port = self.server.server_address[1]
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"): return False
        c = re.search(r"(?:^|;\s*)db_local=([^;]+)", self.headers.get("Cookie") or "")
        given = c[1] if c else (parse_qs(url.query).get("t") or [""])[0] if self.command == "GET" else ""
        return hmac.compare_digest(given.encode(), self.token.encode())

    def handle_request(self):
        url = urlsplit(self.path)
        size = int(self.headers.get("Content-Length") or 0)
        try:
            t = (parse_qs(url.query).get("t") or [""])[0]
            if self.command == "GET" and url.path == "/open" and hmac.compare_digest(t.encode(), self.token.encode()):
                return self.send(200, b'<!doctype html><meta http-equiv="refresh" content="0;url=/">', "text/html", cookie=True)
            if not self.allowed(url) or (self.command != "GET" and self.headers.get("X-Local") != "1"):
                self.close_connection = True
                return self.send(403, "請從桌面或開始功能表的「數位育種地端版」開啟。".encode(), "text/plain")
            if url.path == "/api/ping": return self.send(200, {"app": "digital-breeding"})
            if self.command == "GET" and url.path in STATIC: return self.send_path(*STATIC[url.path])
            parts = [unquote(x) for x in url.path.split("/")[2:]] if url.path.startswith("/api/") else None
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            r = self.route(self.command, parts, q, size) if parts else False
            if r is False: self.send(404, {"error": "找不到這個頁面"})
            elif r is not True: self.send(200, r if r is not None else {"ok": True})
        except (UserError, intake.BadFile) as e:
            self.close_connection = True  # 上傳內容可能還沒讀完
            self.send(400, {"error": str(e)})
        except (ConnectionError, TimeoutError): self.close_connection = True
        except Exception as e:
            traceback.print_exc(); self.close_connection = True
            self.send(500, {"error": f"程式發生錯誤：{e}"})

    do_GET = do_POST = do_PUT = do_DELETE = handle_request

    def body(self, size):
        if size > 1_000_000: raise UserError("內容太大")
        try: j = json.loads(self.rfile.read(size) or b"{}")
        except ValueError: raise UserError("內容格式錯誤")
        if not isinstance(j, dict): raise UserError("內容格式錯誤")
        return j

    def route(self, method, p, q, size):
        s = self.store
        match (method, *p):
            case ("GET", "info"): return {"terms": intake.SPEC["terms"], "data": os.path.normpath(s.data), "busy": s.busy(),
                                          "datasets": [{"id": k, "name": d["name"], "need": d["need"], "what": d["what"]} for k, d in intake.DATASETS.items()]}
            case ("GET", "sample", k) if k in SAMPLES:
                self.send_path(SAMPLES[k][1], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", SAMPLES[k][0]); return True
            case ("GET", "projects"): return s.list()
            case ("POST", "projects"):
                b = self.body(size); return {"id": s.create(b.get("name"), b.get("crop"))}
            case ("POST", "demo"):  # 權重與雲端版玉米示範的預設值相同
                names = {x["name"] for x in s.list()}
                name = next(n for n in (f"玉米 G2F 示範{f'（{i}）' if i else ''}" for i in range(1000)) if n not in names)
                pid = s.create(name, "玉米（美國 G2F 公開資料）", {"YLD_t_ha": 1.0, "MOI_pct": -0.5})
                for slot in ("train", "predict"): s.import_file(pid, SAMPLES[f"corn_{slot}"][1], SAMPLES[f"corn_{slot}"][0], slot=slot)
                return {"id": pid}
            case ("GET", "projects", pid): return s.detail(pid)
            case ("DELETE", "projects", pid): return s.delete(pid)
            case ("PUT", "projects", pid, "weights"): return s.set_weights(pid, self.body(size))
            case ("DELETE", "projects", pid, "data", ds): return s.remove_dataset(pid, ds, q.get("slot", "train"))
            case ("POST", "projects", pid, "files"): return self.upload(pid, q, size)
            case ("POST", "projects", pid, "run"): return {"id": s.start(pid)}
            case ("GET", "projects", pid, "runs", rid):
                d = s.run_dir(pid, rid)
                return {**read_json(f"{d}/status.json"), "log": s.log(d)[-6000:], "result": read_json(f"{d}/result.json"), **s.forecast(pid, d)}
            case ("GET", "projects", pid, "runs", rid, f) if f in RESULTS:
                path = f"{s.run_dir(pid, rid)}/{f}"
                if not os.path.exists(path): return False
                inline = f.endswith(".png") and "view" in q
                self.send_path(path, "image/png" if f.endswith(".png") else "application/octet-stream", None if inline else RESULTS[f]); return True
            case ("POST", "stop"): return s.stop()
            case ("POST", "quit"):
                if s.busy(): raise UserError("分析執行中，請先停止分析再結束程式")
                threading.Timer(0.5, self.server.shutdown).start(); return None
        return False

    def upload(self, pid, q, size):
        self.store.edit(pid)
        name, force = os.path.basename((q.get("name") or "").replace("\\", "/")), q.get("as")
        if not name or not size: raise UserError("檔案是空的")
        if size > MAX_UPLOAD: raise UserError("檔案超過 4 GB")
        if force and force not in intake.DATASETS: raise UserError("沒有這種資料集")
        slot = q.get("slot", "train")
        if slot not in SLOTS: raise UserError("沒有這個放檔位置")
        fd, tmp = tempfile.mkstemp(dir=self.store.data, suffix=".upload")
        try:
            with os.fdopen(fd, "wb") as f:
                left = size
                while left:
                    b = self.rfile.read(min(left, 1 << 20))
                    if not b: raise ConnectionError
                    f.write(b); left -= len(b)
            return {"found": self.store.import_file(pid, tmp, name, q.get("sheet"), force, slot)}
        finally: os.remove(tmp)


class Server(ThreadingHTTPServer):
    allow_reuse_address = not WIN  # Windows 的 SO_REUSEADDR 會讓兩個程式搶同一個連接埠
    daemon_threads = True


def open_browser(port, token):
    webbrowser.open(f"http://127.0.0.1:{port}/open?t={token}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--quit", action="store_true")
    ap.add_argument("--data", default=os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share"), "DigitalBreeding"))
    a = ap.parse_args()
    data = os.path.abspath(a.data).replace("\\", "/")
    os.makedirs(f"{data}/cache", exist_ok=True)
    if sys.stderr is None or WIN:  # 從捷徑啟動時沒有主控台，訊息寫到檔案
        sys.stdout = sys.stderr = open(f"{data}/app.log", "a", encoding="utf-8", buffering=1)
    inst = read_json(f"{data}/instance.json", {})
    if inst:  # 已經開著就只再開一個瀏覽器分頁
        try:
            with urlopen(f"http://127.0.0.1:{inst['port']}/api/ping?t={inst['token']}", timeout=3) as r:
                if json.load(r).get("app") == "digital-breeding":
                    if a.quit:
                        for path in ("stop", "quit"):
                            urlopen(Request(f"http://127.0.0.1:{inst['port']}/api/{path}", b"{}", {"X-Local": "1", "Cookie": f"db_local={inst['token']}"}), timeout=5).close()
                            time.sleep(1.5)
                    elif not a.no_browser: open_browser(inst["port"], inst["token"])
                    return
        except (OSError, ValueError): pass
    if a.quit: return
    for f in os.listdir(data):
        if f.endswith(".upload"): os.remove(f"{data}/{f}")
    token = inst.get("token") or secrets.token_urlsafe(24)
    for port in PORTS:
        try: srv = Server(("127.0.0.1", port), Handler); break
        except OSError: continue
    else: raise SystemExit("找不到可用的連接埠")
    Handler.store, Handler.token = Store(data), token
    Handler.store.recover()
    write_json(f"{data}/instance.json", {"port": port, "token": token})
    print(f"{now()} 啟動於 http://127.0.0.1:{port}", flush=True)
    if not a.no_browser: open_browser(port, token)
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
    finally: Handler.store.stop()


if __name__ == "__main__":
    main()
