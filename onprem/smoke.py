"""安裝後的完整試跑：啟動程式 → 開專案 → 放入 Excel → 執行分析 → 檢查結果。只用標準函式庫。

用法：python smoke.py <要測的 python 執行檔> <app.py 路徑> <訓練用 Excel> <應有的材料數> <存放結果的資料夾> [預測用 Excel 實測值 Excel]
"""
import io, json, os, subprocess, sys, tempfile, time, urllib.error, urllib.request, zipfile

exe, app, book, n_ranked = sys.argv[1:5]
save, extra = sys.argv[5], sys.argv[6:8]
data = tempfile.mkdtemp(prefix="育種 測試")  # 刻意使用含中文與空白的路徑
p = subprocess.Popen([exe, "-X", "utf8", app, "--no-browser", "--data", data])


def call(method, path, body=None, cookie=True, headers=None):
    inst = json.load(open(f"{data}/instance.json", encoding="utf-8"))
    h = {"X-Local": "1", **({"Cookie": f"db_local={inst['token']}"} if cookie else {}), **(headers or {})}
    if isinstance(body, dict): body = json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{inst['port']}{path}", body, h, method=method), timeout=120) as r: return r.status, r.read()
    except urllib.error.HTTPError as e: return e.code, e.read()


def ok(method, path, body=None):
    s, b = call(method, path, body)
    assert s == 200, (method, path, s, b.decode("utf-8", "replace"))
    return json.loads(b)


def step(msg): print("✓", msg, flush=True)


try:
    for _ in range(120):
        try:
            if os.path.exists(f"{data}/instance.json") and call("GET", "/api/ping")[0] == 200: break
        except OSError: pass
        assert p.poll() is None, "程式啟動後就結束了"
        time.sleep(0.5)
    else: raise AssertionError("程式沒有啟動")
    step("啟動")
    assert call("GET", "/api/projects", cookie=False)[0] == 403
    assert call("GET", "/api/projects", headers={"Host": "evil.example"})[0] == 403
    assert call("POST", "/api/projects", {"name": "x", "crop": "x"}, headers={"X-Local": "0"})[0] == 403
    step("沒有通行碼、外部網址、跨站請求都被拒絕")
    pid = ok("POST", "/api/projects", {"name": "安裝測試", "crop": "番茄"})["id"]
    xlsx = open(book, "rb").read()
    assert call("GET", "/api/sample/template")[0] == 200
    s, b = call("POST", f"/api/projects/{pid}/files?name=photo.jpg", b"x"); assert s == 400, b
    s, b = call("POST", f"/api/projects/{pid}/files?name=broken.xlsx", b"not excel"); assert s == 400, b
    found = ok("POST", f"/api/projects/{pid}/files?name=practice.xlsx", xlsx)["found"]
    assert len([f for f in found if f["dataset"]]) >= 6, found
    d = ok("GET", f"/api/projects/{pid}")
    assert not any(i["level"] == "error" for x in d["datasets"] for i in x["issues"]), d
    for slot, f in zip(("predict", "answer"), extra): ok("POST", f"/api/projects/{pid}/files?slot={slot}&name={slot}.xlsx", open(f, "rb").read())
    s, b = call("POST", f"/api/projects/{pid}/run"); assert s == 400 and "選拔目標" in b.decode(), b
    ok("PUT", f"/api/projects/{pid}/weights", {"YLD_t_ha": 1})
    step("讀取 Excel 並檢核")
    t0 = time.time(); rid = ok("POST", f"/api/projects/{pid}/run")["id"]
    assert call("POST", f"/api/projects/{pid}/run")[0] == 400  # 執行中不能重複執行
    while (r := ok("GET", f"/api/projects/{pid}/runs/{rid}"))["status"] == "running":
        assert time.time() - t0 < 3600, "分析超過 60 分鐘"
        time.sleep(1)
    print(r["log"]); assert r["status"] == "succeeded", r
    res = r["result"]
    assert res["n_ranked"] == int(n_ranked), res["data"]
    assert all(t["cv_r"] > 0.3 for t in res["traits"]), res["traits"]
    assert res["ranking"][0]["selection_index"] >= res["ranking"][-1]["selection_index"]
    step(f"分析完成，{time.time() - t0:.0f} 秒；前 5 名：{'、'.join(x['germplasm_id'] for x in res['ranking'][:5])}")
    if extra:
        f = r["predict"]; print(json.dumps({k: v for k, v in f.items() if k != "rows"}, ensure_ascii=False))
        assert f["n_predicted"] and len(f["rows"]) == 50 and all(x["r"] > 0.2 for x in f["score"] if x["group"] == "all"), f["score"]
        step("預測名單與對答案")
        L = r["by_location"]["locations"]; tested = [x["traits"]["YLD_t_ha"] for x in L if x["traits"]["YLD_t_ha"].get("answer")]
        assert len(L) >= 20 and len(tested) >= 10 and all(len(x["top"]) == 20 and x["top"][0]["local_rank"] == 1 for x in L), L
        mean = lambda k: sum(c["answer"][k] for c in tested) / len(tested)
        print(f"各地區：{len(L)} 個地點；2021 實測 r 整體 {mean('r_overall'):.3f}、當地 {mean('r_local'):.3f}")
        assert mean("r_local") > 0.2
        step("各地區排名與對答案")
    for f in ["results.xlsx", "ranking.csv", "crosses.csv", "gwas_regions.csv", "blue.csv", "manhattan.png", "by_location.csv", *(["predict.csv"] if extra else [])]:
        s, b = call("GET", f"/api/projects/{pid}/runs/{rid}/{f}"); assert s == 200 and len(b) > 200, f
        if f == "results.xlsx": assert zipfile.ZipFile(io.BytesIO(b)).testzip() is None
        os.makedirs(save, exist_ok=True); open(f"{save}/{f}", "wb").write(b)
    assert call("GET", f"/api/projects/{pid}/runs/{rid}/project.json")[0] == 404
    step("結果檔都能下載")
    time.sleep(1.1); rid = ok("POST", f"/api/projects/{pid}/run")["id"]; ok("POST", "/api/stop")
    for _ in range(30):
        if not ok("GET", "/api/info")["busy"]: break
        time.sleep(0.5)
    assert ok("GET", f"/api/projects/{pid}/runs/{rid}")["status"] == "failed"
    step("可以停止分析")
    ok("DELETE", f"/api/projects/{pid}"); assert ok("GET", "/api/projects") == []
    ok("POST", "/api/quit"); p.wait(20)
    step("刪除專案、結束程式")
finally:
    if p.poll() is None: p.kill()
    if os.path.exists(f"{data}/app.log"): print(open(f"{data}/app.log", encoding="utf-8").read())
