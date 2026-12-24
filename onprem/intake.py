"""讀取與檢核使用者選的檔案：Excel（.xlsx，一個工作表一種資料集）、CSV／TSV、VCF。

檢核規則與網頁版 web/components/Validator.tsx 相同；欄位定義來自 spec.json（由 make_spec.mjs 產生）。
"""
import csv, datetime as dt, gzip, io, json, math, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = json.load(open(f"{HERE}/spec.json", encoding="utf-8"))
DATASETS = {d["id"]: d for d in SPEC["datasets"]}
UNIQUE = {"germplasm": "germplasm_id", "trials": "study_id", "plots": "plot_id", "marker_map": "marker_id", "traits": "trait_id"}
csv.field_size_limit(2 ** 31 - 1)


class BadFile(Exception):
    """使用者看得懂的檔案錯誤"""


def norm(s):
    return s.strip().lower().lstrip("\ufeff")


def real_cols(ds):
    return [c for c in DATASETS[ds]["cols"] if not c[0].endswith("…")]


def label(ds):
    return re.split("[（(]", DATASETS[ds]["name"])[0]


# ---------- 讀檔 ----------
def cell_text(v):
    if v is None: return ""
    if isinstance(v, bool): return str(v).upper()
    if isinstance(v, float):
        return "" if math.isnan(v) else str(int(v)) if v.is_integer() and abs(v) < 1e15 else repr(v)
    if isinstance(v, dt.datetime): return v.date().isoformat() if v.time() == dt.time() else v.isoformat(" ")
    if isinstance(v, dt.date): return v.isoformat()
    return str(v).strip()


def as_table(rows):
    """去掉空白列與右側空白欄；第一個非空白列是標題"""
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows: return [], []
    hdr = [h.strip().lstrip("\ufeff") for h in rows[0]]
    while hdr and not hdr[-1]: hdr.pop()
    return hdr, [(r + [""] * len(hdr))[:len(hdr)] for r in rows[1:]]


def read_excel(path):
    from python_calamine import CalamineError, CalamineWorkbook
    try:
        wb = CalamineWorkbook.from_path(path)
        for title in wb.sheet_names:
            yield title, *as_table([[cell_text(v) for v in r] for r in wb.get_sheet_by_name(title).to_python()])
    except CalamineError as e:
        raise BadFile("無法開啟這個 Excel 檔。若檔案有設定密碼，請先移除密碼，再另存為 .xlsx。") from e


def read_csv(path):
    raw = open(path, "rb").read()
    try: text = raw.decode("utf-8-sig")
    except UnicodeDecodeError: text = raw.decode("cp950", errors="replace")  # 繁體中文 Windows 的 Excel 可能存成 Big5
    first = text.split("\n", 1)[0]
    return as_table(list(csv.reader(io.StringIO(text, newline=""), delimiter="\t" if first.count("\t") > first.count(",") else ",")))


def is_vcf(path, name):
    if re.search(r"\.vcf(\.gz)?$", name, re.I): return True
    with open(path, "rb") as f: return f.read(16) == b"##fileformat=VCF"


def open_vcf(path):
    with open(path, "rb") as f: gz = f.read(2) == b"\x1f\x8b"
    return gzip.open(path, "rb") if gz else open(path, "rb")


# ---------- 辨識資料集與欄位 ----------
def map_columns(ds, hdr):
    h, m = [norm(x) for x in hdr], {}
    for name, _, _, _, alias in real_cols(ds):
        want = {norm(name), *map(norm, alias)}
        i = next((i for i, x in enumerate(h) if x in want), None)
        if i is not None: m[name] = i
    return m


def detect(name, hdr, rows):
    """依檔名或工作表名稱、欄名、內容判斷是哪一種資料集；認不出來回傳 None"""
    base = re.sub(r"\.(csv|tsv|txt)$", "", norm(name))
    for ds, f in SPEC["templates"].items():
        if base in (f.replace(".csv", ""), ds, label(ds).lower()): return ds
    if re.search("genotype|snp|012", base): return "genotype"
    best, score = None, 0
    for ds in DATASETS:
        if ds == "genotype": continue
        cols, m = real_cols(ds), map_columns(ds, hdr)
        if len(m) < 2: continue  # 只有 study_id 一欄相符不能算（土壤性質的必填欄只有它）
        s = len(m) / max(1, len(cols)) + all(c[0] in m for c in cols if c[1])
        if s > score: best, score = ds, s
    if score >= 1: return best
    if len(hdr) >= 10 and rows and any(rows[0][1:]) and all(v.strip() in ("", "0", "1", "2") for v in rows[0][1:]): return "genotype"
    return None


def check_type(t, v):
    v = v.strip()
    if v == "": return True
    kind, _, arg = t.partition(":")
    if kind in ("int", "num"):
        try: n = float(v)
        except ValueError: return False
        if not math.isfinite(n) or "_" in v or (kind == "int" and not n.is_integer()): return False
        r = re.match(r"^(-?[\d.]+)-(-?[\d.]+)$", arg)
        return not r or float(r[1]) <= n <= float(r[2])
    if kind == "date":
        try: return bool(re.fullmatch(r"\d{4}-\d\d-\d\d", v)) and bool(dt.date.fromisoformat(v))
        except ValueError: return False
    if kind == "enum": return v.lower() in arg.split(",")
    if kind == "012": return v in ("0", "1", "2")
    return True


def trait_columns(hdr, rows, cmap):
    used = set(cmap.values())
    return [h for i, h in enumerate(hdr) if h and i not in used and any(r[i].strip() for r in rows)
            and all(check_type("num", r[i]) for r in rows)]


def fix_dates(ds, rows, cmap):
    """2025/3/5 這類寫法統一成 2025-03-05"""
    for name, _, t, _, _ in real_cols(ds):
        if t != "date" or name not in cmap: continue
        i = cmap[name]
        for r in rows:
            m = re.fullmatch(r"(\d{4})[/.\-](\d{1,2})[/.\-](\d{1,2})", r[i].strip())
            if m: r[i] = f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}"


# ---------- 存入專案 ----------
def import_file(path, name, folder, sheet=None, force=None, only=None):
    """讀一個檔案，把認得的資料集存進 folder（<資料集>.gz＋<資料集>.json）。

    回傳 [{sheet, dataset, rows}]；dataset 為 None 代表認不出來。sheet＋force：使用者指定某工作表的資料集類型。
    only：只收這些資料集（「對答案」只需要小區觀測）。
    """
    if is_vcf(path, name):
        if only: raise BadFile("這裡請放 Excel 或 CSV 檔。")
        save_vcf(path, name, folder)
        return [{"sheet": None, "dataset": "genotype", "rows": None}]
    if re.search(r"\.(xls[xmb]?|ods)$", name, re.I): tables = read_excel(path)
    elif re.search(r"\.(csv|tsv|txt)$", name, re.I): tables = [(None, *read_csv(path))]
    else: raise BadFile("只接受 Excel（.xlsx）、CSV、TSV 或 VCF 檔。")
    out, todo = [], {}
    for title, hdr, rows in tables:
        if force and title != sheet: continue
        if not rows:
            out.append({"sheet": title, "dataset": None, "rows": 0}); continue
        ds = force or detect(title or name, hdr, rows)
        if only and ds not in only:
            if ds is None: out.append({"sheet": title, "dataset": None, "rows": len(rows)})
            continue
        if ds in todo:
            raise BadFile(f"工作表「{todo[ds][0]}」和「{title}」都像是「{label(ds)}」，請只保留一個。")
        if ds: todo[ds] = (title, hdr, rows)
        out.append({"sheet": title, "dataset": ds, "rows": len(rows)})
    for ds, (title, hdr, rows) in todo.items():
        save_table(ds, name if title is None else f"{name}〔{title}〕", hdr, rows, folder)
    return out


def write_meta(folder, ds, meta):
    json.dump(meta, open(f"{folder}/{ds}.json", "w", encoding="utf-8"), ensure_ascii=False)


def save_table(ds, source, hdr, rows, folder):
    cmap = map_columns(ds, hdr)
    fix_dates(ds, rows, cmap)
    with gzip.open(f"{folder}/{ds}.gz", "wt", encoding="utf-8", newline="", compresslevel=3) as f:
        w = csv.writer(f); w.writerow(hdr); w.writerows(rows)
    write_meta(folder, ds, {"dataset": ds, "file_name": source, "file_format": "csv", "n_rows": len(rows), "n_cols": len(hdr),
                            "column_map": {k: hdr[i] for k, i in cmap.items()},
                            "trait_columns": trait_columns(hdr, rows, cmap) if ds == "plots" else []})


def save_vcf(path, name, folder):
    samples, sites = None, 0
    tmp = f"{folder}/genotype.tmp"
    try:
        with open_vcf(path) as f, gzip.open(tmp, "wb", compresslevel=3) as g:
            for line in f:
                g.write(line)
                if line.startswith(b"#CHROM"): samples = max(0, len(line.rstrip().split(b"\t")) - 9)
                elif line.strip() and not line.startswith(b"#"): sites += 1
        if not samples or not sites: raise BadFile("VCF 沒有樣本或沒有位點，請確認檔案內容。")
        os.replace(tmp, f"{folder}/genotype.gz")
    except (OSError, EOFError) as e:
        raise BadFile("VCF 檔讀取失敗，檔案可能不完整。") from e
    finally:
        if os.path.exists(tmp): os.remove(tmp)
    write_meta(folder, "genotype", {"dataset": "genotype", "file_name": name, "file_format": "vcf", "n_rows": sites, "n_cols": samples,
                                    "column_map": {}, "trait_columns": []})


def metas(folder):
    out = {}
    for ds in DATASETS:
        if os.path.exists(f"{folder}/{ds}.json") and os.path.exists(f"{folder}/{ds}.gz"):
            out[ds] = json.load(open(f"{folder}/{ds}.json", encoding="utf-8"))
    return out


# ---------- 檢核（含資料集之間的代號對照） ----------
def missing(have):
    vcf = have.get("genotype", {}).get("file_format") == "vcf"
    return [d for d, s in DATASETS.items() if s["need"] and d not in have and not (d == "marker_map" and vcf)]


def check(folder):
    """回傳 {資料集: [{level, msg}]}"""
    have, tab = metas(folder), {}
    for ds, m in have.items():
        if m["file_format"] == "csv":
            tab[ds] = load(folder, ds)
    return {ds: check_one(ds, m, tab) for ds, m in have.items()}


def check_predict(folder, train):
    """預測用資料：代號與標記可以出現在預測用或訓練用任一邊"""
    have, base, out = metas(folder), metas(train), {}
    rd = lambda d, ds: csv_ids(d, ds, "germplasm_id")
    lines = rd(folder, "germplasm") | rd(train, "germplasm")
    for ds, m in have.items():
        issues = out[ds] = []
        add = lambda level, msg: issues.append({"level": level, "msg": msg})
        if ds == "genotype":
            old = base.get("genotype")
            if m["file_format"] == "vcf" or (old and old["file_format"] == "vcf"):
                add("error", "使用 VCF 時，請把訓練與預測的材料放在同一個 VCF，並放在「訓練資料」。"); continue
            issues += check_one(ds, m, {ds: load(folder, ds)})
            if old:
                mine, his = set(header(folder, ds)[1:]), header(train, ds)[1:]
                n = sum(h in mine for h in his)
                if n < 0.8 * len(his): add("error", f"訓練資料的 {len(his):,} 個標記中，這裡只有 {n:,} 個相同。兩份檔案必須使用同一組標記。")
                else: add("ok", f"與訓練資料共用 {n:,} 個標記。")
        elif ds in ("plots", "germplasm"):
            if "germplasm_id" not in m["column_map"]: add("error", "缺少必要欄位：germplasm_id"); continue
            mine = rd(folder, ds)
            if ds == "germplasm": issues += check_one(ds, m, {ds: load(folder, ds)}); continue
            lost = mine - lines
            if lost: add("error", f"{len(lost)} 個 germplasm_id 不在品系名錄中，例：{'、'.join(sorted(lost)[:3])}")
            else: add("ok", f"要預測 {len(mine):,} 個材料。")
            if m["trait_columns"]: add("warn", f"含有性狀數值（{'、'.join(m['trait_columns'][:5])}），預測時不會使用。")
        else: add("ok", f"{m['n_rows']:,} 列，已存檔。")
    if have and not {"plots", "germplasm"} & set(have):
        first = next(iter(have)); out[first].append({"level": "error", "msg": "還缺少要預測的材料清單，請放入「小區觀測」或「品系名錄」。"})
    return out


def check_answer(folder, train):
    out, m = [], metas(folder).get("plots")
    if not m: return {}
    lost = [c for c in ("study_id", "germplasm_id") if c not in m["column_map"]]
    known = metas(train).get("plots", {}).get("trait_columns", [])
    same = [t for t in m["trait_columns"] if t in known]
    if lost: out.append({"level": "error", "msg": f"缺少必要欄位：{'、'.join(lost)}"})
    if not same: out.append({"level": "error", "msg": f"沒有和訓練資料同名的性狀欄（訓練資料：{'、'.join(known)}）。"})
    if not out: out.append({"level": "ok", "msg": f"{m['n_rows']:,} 列實測資料，可比對性狀：{'、'.join(same)}"})
    return {"plots": out}


def load(folder, ds):
    with gzip.open(f"{folder}/{ds}.gz", "rt", encoding="utf-8", newline="") as f:
        rd = csv.reader(f); hdr = next(rd); return hdr, list(rd), map_columns(ds, hdr)


def header(folder, ds):
    with gzip.open(f"{folder}/{ds}.gz", "rt", encoding="utf-8", newline="") as f: return [h.strip() for h in next(csv.reader(f))]


def csv_ids(folder, ds, col):
    if not os.path.exists(f"{folder}/{ds}.gz"): return set()
    return (ids({ds: load(folder, ds)}, ds, col) or set()) - {""}


def ids(tab, ds, col):
    if ds not in tab or col not in tab[ds][2]: return None
    i = tab[ds][2][col]
    return {r[i].strip() for r in tab[ds][1]}


def check_one(ds, meta, tab):
    out = []
    add = lambda level, msg: out.append({"level": level, "msg": msg})
    if meta["file_format"] == "vcf":
        add("ok", f"VCF：{meta['n_cols']:,} 個樣本、{meta['n_rows']:,} 個位點；已內含標記位置，不需另附標記物理圖譜。")
        return out
    hdr, rows, cmap = tab[ds]
    if ds == "genotype":
        bad = sum(v.strip() not in ("", "0", "1", "2") for r in rows for v in r[1:])
        if bad: add("error", f"{bad:,} 個基因型值不是 0、1、2 或空白。")
        else: add("ok", f"{len(rows):,} 個品系 × {len(hdr) - 1:,} 個標記，編碼正確（0/1/2）。")
        mk, gp = ids(tab, "marker_map", "marker_id"), ids(tab, "germplasm", "germplasm_id")
        if mk is not None:
            n = sum(h not in mk for h in hdr[1:])
            if n: add("error", f"{n:,} 個標記在標記物理圖譜中找不到位置。")
        if gp is not None:
            n = sum(r[0].strip() not in gp for r in rows)
            if n: add("warn", f"{n} 個品系不在品系名錄中。")
        return out
    lost = [c[0] for c in real_cols(ds) if c[1] and c[0] not in cmap]
    if lost: add("error", f"缺少必要欄位：{'、'.join(lost)}")
    for name, need, t, _, _ in real_cols(ds):
        if name not in cmap: continue
        i = cmap[name]
        if t == "id" and need:
            n = sum(not r[i].strip() for r in rows)
            if n: add("error", f"欄位 {name}：{n:,} 列空白。")
        bad = [r[i] for r in rows if not check_type(t, r[i])]
        if bad: add("error", f"欄位 {name}：{len(bad):,} 列格式不符（{t}），例：「{bad[0]}」")
    u = UNIQUE.get(ds)
    if u in cmap:
        dup = len(rows) - len({r[cmap[u]].strip() for r in rows})
        if dup: add("error", f"{u} 有 {dup} 筆重複。")
    if ds == "germplasm" and "type" in cmap:
        ps = [cmap.get("parent1"), cmap.get("parent2")]
        n = sum(r[cmap["type"]].strip().lower() == "hybrid" and any(p is None or not r[p].strip() for p in ps) for r in rows)
        if n: add("error", f"{n} 個雜交種缺少母本或父本（測交種），無法由親本基因型推算雜交種基因型。")
    if ds == "plots":
        tr = meta["trait_columns"]
        if tr: add("ok", f"性狀欄：{'、'.join(tr)}")
        else: add("error", "沒有可用的性狀欄（至少需一個數值性狀，例如 YLD_t_ha）。")
        used = set(cmap.values())
        odd = [h for i, h in enumerate(hdr) if h and i not in used and h not in tr and any(r[i].strip() for r in rows)]
        if odd: add("warn", f"下列欄位含有非數值內容，不會當成性狀分析：{'、'.join(odd[:5])}")
        known = ids(tab, "traits", "trait_id")
        undef = [t for t in tr if known is not None and t not in known]
        if undef: add("warn", f"下列性狀未在性狀定義表中定義：{'、'.join(undef)}")
        for ref, col, lab in [("germplasm", "germplasm_id", "品系名錄"), ("trials", "study_id", "試驗場次")]:
            known, mine = ids(tab, ref, col), ids(tab, "plots", col)
            if known is not None and mine is not None and mine - known:
                add("error", f"{len(mine - known)} 個 {col} 不在{lab}中，例：{'、'.join(sorted(mine - known)[:3])}")
    if not any(x["level"] == "error" for x in out): out.insert(0, {"level": "ok", "msg": f"{len(rows):,} 列，欄位與格式檢核通過。"})
    return out
