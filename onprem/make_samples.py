"""產生玉米示範 Excel（G2F 公開資料）、安裝測試用的番茄模擬 Excel、空白範本。用法：python make_samples.py <輸出資料夾>"""
import csv, io, os, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import intake
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

out = sys.argv[1]; os.makedirs(out, exist_ok=True)
SOURCES = {"corn": os.path.join(intake.HERE, "corn_g2f.zip"),  # 由 scripts/onprem_corn 產生
           "tomato": os.path.join(intake.HERE, "..", "web", "public", "examples", "tomato_practice.zip")}
SIX = ["germplasm", "genotype", "marker_map", "trials", "plots", "traits"]
head = lambda ws: [setattr(c, "font", Font(bold=True)) for c in ws[1]]


def number(v):
    try: f = float(v)
    except ValueError: return v
    return int(f) if f.is_integer() and "." not in v else f




def read(path):
    with zipfile.ZipFile(path) as z:
        files = {os.path.basename(f): f for f in z.namelist()}
        return {ds: list(csv.reader(io.StringIO(z.read(files[intake.SPEC["templates"][ds]]).decode("utf-8-sig")))) for ds in SIX}


def save(name, tables):
    wb = Workbook(write_only=True)
    for ds, rows in tables.items():
        ws = wb.create_sheet(intake.label(ds)); ws.freeze_panes = "B2"
        for r in rows: ws.append([number(v) if v else None for v in r])
    wb.save(f"{out}/{name}.xlsx")


save("tomato", read(SOURCES["tomato"]))
# 玉米：2018–2020 年訓練、2021 年預測；預測檔不含任何 2021 年實測值，實測值另存一檔供事後對答案
corn = read(SOURCES["corn"])
year = {r[0]: r[1] for r in corn["trials"][1:]}
for name, keep in [("corn_train", lambda s: year[s] < "2021"), ("corn_predict", lambda s: year[s] == "2021")]:
    pick = lambda ds, i, ok: [corn[ds][0]] + [r for r in corn[ds][1:] if ok(r[i])]
    plots = pick("plots", 0, keep)
    hyb = {r[2] for r in plots[1:]}
    par = {p for r in corn["germplasm"][1:] if r[0] in hyb for p in r[2:4]}
    t = {"germplasm": pick("germplasm", 0, lambda g: g in hyb or g in par), "genotype": pick("genotype", 0, lambda g: g in par),
         "marker_map": corn["marker_map"], "trials": pick("trials", 0, keep), "plots": plots, "traits": corn["traits"]}
    if name == "corn_predict":
        save("corn_answer", {"plots": [r[:3] + r[5:] for r in plots]})
        t["plots"] = [r[:5] for r in plots]; del t["traits"]
    save(name, t)

wb = Workbook(); ws = wb.active; ws.title = "填寫說明"
ws.append(["工作表", "欄位", "必填", "說明", "範例"]); head(ws)
for ds in SIX:
    d = intake.DATASETS[ds]
    ex = d["rows"][0]; hdr = d.get("hdr") or [c[0] for c in d["cols"]]
    for name, need, _, what, _ in d["cols"]:
        ws.append([intake.label(ds), name, "必填" if need else "選填", what, ex[hdr.index(name)].strip('"') if name in hdr else ""])
    t = wb.create_sheet(intake.label(ds)); t.append(hdr); head(t); t.freeze_panes = "B2"
    for c, (name, need, *_) in zip(t[1], d["cols"]):
        if need or name not in hdr: c.fill = PatternFill("solid", fgColor="FFF2CC")
    for c in t[1]: t.column_dimensions[c.column_letter].width = max(12, len(str(c.value)) + 3)
ws.append([]); ws.append(["每張工作表的第一列是欄名，從第二列開始填資料。基因型與小區觀測範本裡的標記欄、性狀欄只是範例，請換成自己的。"])
ws.append(["Excel 一張工作表最多 16,384 欄；標記更多時，基因型請改用 VCF 或 CSV 檔。使用 VCF 時，不需要填「基因型」與「標記物理圖譜」兩張工作表。"])
for col, w in zip("ABCDE", (16, 18, 8, 60, 24)): ws.column_dimensions[col].width = w
for r in ws.iter_rows(min_row=2, max_col=4, min_col=4): r[0].alignment = Alignment(wrap_text=True, vertical="top")
wb.save(f"{out}/template.xlsx")

from PIL import Image, ImageDraw
im = Image.new("RGBA", (256, 256)); d = ImageDraw.Draw(im)
d.rounded_rectangle((8, 8, 248, 248), 52, fill="#0f2b22")
d.ellipse((92, 36, 164, 204), fill="#f2c230")
for y in range(56, 196, 20): d.line((96, y, 160, y), fill="#b98f12", width=3)
for x in (116, 140): d.line((x, 44, x, 200), fill="#b98f12", width=3)
d.polygon([(128, 226), (62, 176), (58, 96), (104, 168)], fill="#4f9d47"); d.polygon([(128, 226), (194, 176), (198, 96), (152, 168)], fill="#4f9d47")
im.save(f"{out}/icon.ico", sizes=[(s, s) for s in (16, 32, 48, 64, 128, 256)])
