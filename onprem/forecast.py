"""訓練與預測分開放檔：合併基因型供模型計算、整理預測名單、用事後實測值對答案。

預測用檔案裡的實測性狀值一律不使用；訓練只看「訓練資料」的小區觀測。
"""
import csv, gzip, json, os, re
import numpy as np, pandas as pd
import intake


def table(folder, ds):
    """讀資料集並改成標準欄名；全部是文字"""
    m = json.load(open(f"{folder}/{ds}.json", encoding="utf-8"))
    df = pd.read_csv(f"{folder}/{ds}.gz", dtype=str, keep_default_na=False, compression="gzip", encoding="utf-8")
    df = df.rename(columns={src: std for std, src in m["column_map"].items()})
    return df.apply(lambda s: s.str.strip())


def targets(folder):
    """要預測的材料：有「小區觀測」就用裡面出現的材料，否則用整份品系名錄"""
    have = intake.metas(folder)
    ds = "plots" if "plots" in have else "germplasm"
    return list(dict.fromkeys(x for x in table(folder, ds).germplasm_id if x))


def merge(train, predict, out):
    """把預測用的品系與基因型併入訓練資料的副本 out；小區觀測維持只有訓練資料"""
    have = intake.metas(predict)
    if "germplasm" in have:
        df = pd.concat([table(train, "germplasm"), table(predict, "germplasm")]).drop_duplicates("germplasm_id").fillna("")
        intake.save_table("germplasm", "品系名錄（訓練＋預測）", list(df.columns), df.values.tolist(), out)
    # 預測檔的試驗場次與每日氣象：只用來推估沒種過試驗的地點
    if {"trials", "weather"} <= set(have) and os.path.exists(f"{train}/weather.gz"):
        for ds, key in (("trials", ["study_id"]), ("weather", ["study_id", "date"])):
            df = pd.concat([table(train, ds), table(predict, ds)]).drop_duplicates(key).fillna("")
            intake.save_table(ds, f"{intake.label(ds)}（訓練＋預測）", list(df.columns), df.values.tolist(), out)
    if "genotype" in have:
        with gzip.open(f"{train}/genotype.gz", "rt", encoding="utf-8", newline="") as f, \
             gzip.open(f"{predict}/genotype.gz", "rt", encoding="utf-8", newline="") as g, \
             gzip.open(f"{out}/genotype.tmp", "wt", encoding="utf-8", newline="", compresslevel=3) as w:
            a, b, w = csv.reader(f), csv.reader(g), csv.writer(w)
            hdr = next(a); w.writerow(hdr); seen, n = set(), 0
            for r in a: seen.add(r[0].strip()); w.writerow(r); n += 1
            at = {h.strip(): i for i, h in enumerate(next(b))}
            pick = [at.get(h.strip()) for h in hdr[1:]]
            for r in b:
                if r[0].strip() in seen: continue
                w.writerow([r[0]] + ["" if i is None else r[i] for i in pick]); n += 1
        os.replace(f"{out}/genotype.tmp", f"{out}/genotype.gz")
        m = json.load(open(f"{out}/genotype.json", encoding="utf-8"))
        intake.write_meta(out, "genotype", {**m, "file_name": f"{m['file_name']}＋{have['genotype']['file_name']}", "n_rows": n})


def write_list(out, ids):
    """分析完成後，從完整排名取出要預測的材料。tested：訓練資料裡有這個材料自己的田間資料"""
    r = pd.read_csv(f"{out}/ranking.csv", encoding="utf-8-sig", dtype={"germplasm_id": str, "parent1": str, "parent2": str})
    p = r[r.germplasm_id.isin(ids)].copy()
    p["rank"] = np.arange(1, len(p) + 1)
    p.drop(columns=[c for c in p if c.endswith("_blue")]).to_csv(f"{out}/predict.csv", index=False, encoding="utf-8-sig")
    json.dump({"n_target": len(ids), "n_predicted": len(p), "n_new": int((~p.tested).sum())}, open(f"{out}/predict.json", "w", encoding="utf-8"))


def evaluate(out, answer, weights):
    """預測值對事後實測值。

    r：在「同一試驗、同一測交種」內計算，再依材料數加權平均，不含試驗之間與測交種之間的差異。
    gain：每個試驗裡，預測最好的前 20% 材料的實測平均，減去該試驗全部材料的平均。
    """
    p = pd.read_csv(f"{out}/predict.csv", encoding="utf-8-sig", dtype={"germplasm_id": str, "parent1": str, "parent2": str}).set_index("germplasm_id")
    obs = table(answer, "plots")
    rows = []
    for t in json.load(open(f"{answer}/plots.json", encoding="utf-8"))["trait_columns"]:
        if f"{t}_pred" not in p: continue
        d = obs[["study_id", "germplasm_id"]].assign(y=pd.to_numeric(obs[t], errors="coerce")).dropna()
        d = d.groupby(["study_id", "germplasm_id"], as_index=False).y.mean()
        d = d[d.germplasm_id.isin(p.index)]
        d = d.assign(pred=p[f"{t}_pred"].loc[d.germplasm_id].values, tester=p.parent2.fillna("").loc[d.germplasm_id].values,
                     tested=p.tested.loc[d.germplasm_id].values)
        sign = -1 if weights.get(t, 0) < 0 else 1
        for group, g in [("all", d), ("new", d[~d.tested]), ("known", d[d.tested])]:
            r = [(k.y.corr(k.pred), len(k)) for _, k in g.groupby(["study_id", "tester"]) if len(k) >= 10 and k.y.std() > 0 and k.pred.std() > 0]
            gain = []
            for _, k in g.groupby("study_id"):
                if len(k) < 20: continue
                top = (sign * k.pred).nlargest(max(1, round(len(k) * 0.2))).index
                gain.append((k.y[top].mean() - k.y.mean(), len(k)))
            avg = lambda x: float(np.average([a for a, _ in x], weights=[b for _, b in x])) if x else None
            rows.append({"trait": t, "group": group, "n": int(g.germplasm_id.nunique()), "n_study": int(g.study_id.nunique()), "r": avg(r), "gain": avg(gain),
                         "mean": float(g.y.mean()) if len(g) else None})
    return rows


def study_location(study, *folders):
    """試驗代號 → 地點：先查試驗場次表；都沒有時，去掉代號結尾的年份（DEH1_2021 → DEH1）"""
    known = {}
    for d in folders:
        if "trials" in intake.metas(d):
            t = table(d, "trials")
            known.update({s: l for s, l in zip(t.study_id, t.location) if l})
    return {s: known.get(s) or re.sub(r"[_\-\s]*(19|20)\d\d$", "", s) for s in study}


def by_location(out, weights, answer=None, folders=()):
    """各地區排名的畫面資料：每個地點的資料量、檢查結果、前 20 名；有事後實測值時，加上當地預測與整體預測各自的 r"""
    import locations  # 在 src/，由 app.py 設定路徑
    saved = json.load(open(f"{out}/locations.json", encoding="utf-8")); info = saved["locations"]
    main = max(weights, key=lambda t: abs(weights[t]))
    d = pd.read_csv(f"{out}/by_location.csv", encoding="utf-8-sig", dtype={"location": str, "germplasm_id": str, "parent1": str, "parent2": str}, keep_default_na=False)
    if answer:
        base = pd.read_csv(f"{out}/ranking.csv", encoding="utf-8-sig", dtype={"germplasm_id": str}).set_index("germplasm_id")
        obs = table(answer, "plots"); obs["location"] = obs.study_id.map(study_location(obs.study_id.unique(), *folders))
        for x in info:
            here = d[d.location == x["location"]].set_index("germplasm_id")
            for t in x["traits"]:
                if t not in obs: continue
                o = obs[obs.location == x["location"]]
                o = o.assign(y=pd.to_numeric(o[t], errors="coerce")).dropna(subset="y")
                o = o[o.germplasm_id.isin(here.index)].groupby(["study_id", "germplasm_id"], as_index=False).y.mean()
                r = [locations.scores(k.y.values, base[f"{t}_pred"].loc[k.germplasm_id].values, here[f"{t}_local"].loc[k.germplasm_id].values,
                                      here.parent2.loc[k.germplasm_id].values) for _, k in o.groupby("study_id") if len(k) >= locations.MIN_ENTRIES]
                x["traits"][t]["answer"] = locations.average(r) if r else None
    top = {l: json.loads(k.head(20).to_json(orient="records")) for l, k in d.groupby("location")}
    return {"main": main, "weather_check": saved.get("weather_check", {}).get(main), "n_materials": int(d.germplasm_id.nunique()), "locations": [{**x, "top": top[x["location"]]} for x in info]}
