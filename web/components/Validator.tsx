"use client";
import { useCallback, useMemo, useState } from "react";
import { DATASETS, TEMPLATE, type DatasetSpec } from "@/lib/templates";

type Issue = { level: "error" | "warn" | "ok"; msg: string };
type FileState = {
  name: string; size: number; kind: "csv" | "vcf" | "other";
  hdr: string[]; rows: string[][]; dsId: string | null; map: Record<string, number>;
  vcf?: { samples: number; sites: number };
};

// ---------- CSV 解析（支援雙引號、逗號或 Tab 分隔） ----------
function parseCSV(text: string): string[][] {
  const first = text.slice(0, text.indexOf("\n") >>> 0 || text.length);
  const sep = (first.match(/\t/g)?.length || 0) > (first.match(/,/g)?.length || 0) ? "\t" : ",";
  const out: string[][] = [];
  let row: string[] = [], cell = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (q) {
      if (ch === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; }
      else cell += ch;
    } else if (ch === '"') q = true;
    else if (ch === sep) { row.push(cell); cell = ""; }
    else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && text[i + 1] === "\n") i++;
      row.push(cell); cell = "";
      if (row.some((c) => c !== "")) out.push(row);
      row = [];
    } else cell += ch;
  }
  row.push(cell);
  if (row.some((c) => c !== "")) out.push(row);
  return out;
}

const norm = (s: string) => s.trim().toLowerCase().replace(/^\ufeff/, "");
const realCols = (d: DatasetSpec) => d.cols.filter((c) => !c[0].endsWith("…"));

function mapColumns(d: DatasetSpec, hdr: string[]): Record<string, number> {
  const h = hdr.map(norm);
  const m: Record<string, number> = {};
  for (const [name, , , , alias] of realCols(d)) {
    const idx = h.findIndex((x) => x === norm(name) || alias.some((a) => norm(a) === x));
    if (idx >= 0) m[name] = idx;
  }
  return m;
}

function detect(name: string, hdr: string[]): string | null {
  const base = norm(name).replace(/\.(csv|tsv|txt)$/, "");
  for (const [id, f] of Object.entries(TEMPLATE)) if (base === f.replace(".csv", "")) return id;
  if (/genotype|snp|012/.test(base)) return "genotype";
  let best: string | null = null, score = 0;
  for (const d of DATASETS) {
    if (d.id === "genotype") continue;
    const m = mapColumns(d, hdr);
    const s = Object.keys(m).length / Math.max(1, realCols(d).length);
    const reqOk = realCols(d).filter((c) => c[1]).every((c) => c[0] in m);
    const sc = s + (reqOk ? 1 : 0);
    if (sc > score) { score = sc; best = d.id; }
  }
  if (score >= 1) return best;
  // 大部分欄位值都是 0/1/2 → 基因型矩陣
  return null;
}

function checkType(t: string, v: string): boolean {
  if (v === "") return true;
  const [kind, arg] = t.split(":");
  if (kind === "int" || kind === "num") {
    const n = Number(v);
    if (!Number.isFinite(n) || (kind === "int" && !Number.isInteger(n))) return false;
    if (arg) {
      const m = arg.match(/^(-?[\d.]+)-(-?[\d.]+)$/);
      if (m && (n < Number(m[1]) || n > Number(m[2]))) return false;
    }
    return true;
  }
  if (kind === "date") return /^\d{4}-\d{2}-\d{2}$/.test(v) && !Number.isNaN(Date.parse(v));
  if (kind === "enum") return arg.split(",").includes(v.trim().toLowerCase());
  if (kind === "012") return v === "0" || v === "1" || v === "2";
  return true;
}

function validate(f: FileState, all: FileState[]): Issue[] {
  const out: Issue[] = [];
  if (f.kind === "vcf") {
    out.push({ level: "ok", msg: `VCF：${f.vcf!.samples.toLocaleString()} 個樣本、${f.vcf!.sites.toLocaleString()} 個位點；已內含標記位置，不需另附標記物理圖譜。` });
    return out;
  }
  const d = DATASETS.find((x) => x.id === f.dsId);
  if (!d) return [{ level: "error", msg: "無法辨識資料集類型，請在右側選擇。" }];
  if (!f.rows.length) return [{ level: "error", msg: "檔案沒有資料列。" }];

  if (d.id === "genotype") {
    const bad = f.rows.reduce((n, r) => n + r.slice(1).filter((v) => !checkType("012", v.trim())).length, 0);
    const nMk = f.hdr.length - 1;
    out.push(bad ? { level: "error", msg: `${bad.toLocaleString()} 個基因型值不是 0、1、2 或空白。` }
      : { level: "ok", msg: `${f.rows.length.toLocaleString()} 個品系 × ${nMk.toLocaleString()} 個標記，編碼正確（0/1/2）。` });
    const mm = all.find((x) => x.dsId === "marker_map");
    if (mm && mm.map.marker_id !== undefined) {
      const set = new Set(mm.rows.map((r) => r[mm.map.marker_id]));
      const miss = f.hdr.slice(1).filter((h) => !set.has(h)).length;
      if (miss) out.push({ level: "error", msg: `${miss.toLocaleString()} 個標記在標記物理圖譜中找不到位置。` });
    }
    const gp = all.find((x) => x.dsId === "germplasm");
    if (gp && gp.map.germplasm_id !== undefined) {
      const set = new Set(gp.rows.map((r) => r[gp.map.germplasm_id]));
      const miss = f.rows.filter((r) => !set.has(r[0])).length;
      if (miss) out.push({ level: "warn", msg: `${miss} 個品系不在品系名錄中。` });
    }
    return out;
  }

  const missing = realCols(d).filter((c) => c[1] && !(c[0] in f.map)).map((c) => c[0]);
  if (missing.length) out.push({ level: "error", msg: `缺少必要欄位：${missing.join("、")}` });
  for (const [name, , type] of realCols(d)) {
    const i = f.map[name];
    if (i === undefined || type === "text" || type === "id") continue;
    const badRows = f.rows.filter((r) => !checkType(type, (r[i] ?? "").trim()));
    if (badRows.length) out.push({ level: "error", msg: `欄位 ${name}：${badRows.length.toLocaleString()} 列格式不符（${type}），例：「${badRows[0][i]}」` });
  }
  const uniq = { germplasm: "germplasm_id", trials: "study_id", plots: "plot_id", marker_map: "marker_id", traits: "trait_id" }[d.id as string];
  if (uniq && f.map[uniq] !== undefined) {
    const seen = new Set<string>(); let dup = 0;
    for (const r of f.rows) { const v = r[f.map[uniq]]; if (seen.has(v)) dup++; seen.add(v); }
    if (dup) out.push({ level: "error", msg: `${uniq} 有 ${dup} 筆重複。` });
  }
  if (d.id === "germplasm" && f.map.type !== undefined) {
    const p1 = f.map.parent1, p2 = f.map.parent2;
    const noParent = f.rows.filter((r) => r[f.map.type]?.trim().toLowerCase() === "hybrid" && (p1 === undefined || p2 === undefined || !r[p1] || !r[p2])).length;
    if (noParent) out.push({ level: "error", msg: `${noParent} 個雜交種缺少母本或父本（測交種），無法由親本基因型推算雜交種基因型。` });
  }
  if (d.id === "plots") {
    const used = new Set(Object.values(f.map));
    const traitCols = f.hdr.map((h, i) => ({ h, i })).filter((x) => !used.has(x.i));
    const numeric = traitCols.filter((x) => f.rows.every((r) => checkType("num", (r[x.i] ?? "").trim())));
    if (!numeric.length) out.push({ level: "error", msg: "沒有可用的性狀欄（至少需一個數值性狀，例如 YLD_t_ha）。" });
    else out.push({ level: "ok", msg: `性狀欄：${numeric.map((x) => x.h).join("、")}` });
    const tr = all.find((x) => x.dsId === "traits");
    if (tr && tr.map.trait_id !== undefined) {
      const set = new Set(tr.rows.map((r) => r[tr.map.trait_id]));
      const undef = numeric.filter((x) => !set.has(x.h)).map((x) => x.h);
      if (undef.length) out.push({ level: "warn", msg: `下列性狀未在性狀定義表中定義：${undef.join("、")}` });
    }
    for (const [ref, col, label] of [["germplasm", "germplasm_id", "品系名錄"], ["trials", "study_id", "試驗場次"]] as const) {
      const o = all.find((x) => x.dsId === ref);
      if (o && o.map[col] !== undefined && f.map[col] !== undefined) {
        const set = new Set(o.rows.map((r) => r[o.map[col]]));
        const miss = new Set(f.rows.map((r) => r[f.map[col]]).filter((v) => !set.has(v)));
        if (miss.size) out.push({ level: "error", msg: `${miss.size} 個 ${col} 不在${label}中，例：${[...miss].slice(0, 3).join("、")}` });
      }
    }
  }
  if (!out.some((x) => x.level === "error")) out.unshift({ level: "ok", msg: `${f.rows.length.toLocaleString()} 列，欄位與格式檢核通過。` });
  return out;
}

export function Validator() {
  const [files, setFiles] = useState<FileState[]>([]);
  const [over, setOver] = useState(false);

  const addFiles = useCallback(async (list: FileList | File[]) => {
    const add: FileState[] = [];
    for (const file of Array.from(list)) {
      if (/\.gz$|\.zip$/i.test(file.name)) {
        add.push({ name: file.name, size: file.size, kind: "other", hdr: [], rows: [], dsId: null, map: {} });
        continue;
      }
      const text = await file.text();
      if (/\.vcf$/i.test(file.name) || text.startsWith("##fileformat=VCF")) {
        const lines = text.split("\n");
        const h = lines.find((l) => l.startsWith("#CHROM")) || "";
        add.push({ name: file.name, size: file.size, kind: "vcf", hdr: [], rows: [], dsId: "genotype", map: {},
          vcf: { samples: Math.max(0, h.split("\t").length - 9), sites: lines.filter((l) => l && !l.startsWith("#")).length } });
        continue;
      }
      const all = parseCSV(text);
      const hdr = (all[0] || []).map((h) => h.trim().replace(/^\ufeff/, ""));
      const rows = all.slice(1);
      const dsId = detect(file.name, hdr) ?? (rows.length && rows[0].slice(1).every((v) => checkType("012", v.trim())) ? "genotype" : null);
      const d = DATASETS.find((x) => x.id === dsId);
      add.push({ name: file.name, size: file.size, kind: "csv", hdr, rows, dsId, map: d ? mapColumns(d, hdr) : {} });
    }
    setFiles((prev) => [...prev.filter((p) => !add.some((a) => a.name === p.name)), ...add]);
  }, []);

  const setType = (name: string, dsId: string) =>
    setFiles((prev) => prev.map((f) => {
      if (f.name !== name) return f;
      const d = DATASETS.find((x) => x.id === dsId);
      return { ...f, dsId: dsId || null, map: d ? mapColumns(d, f.hdr) : {} };
    }));

  const results = useMemo(() => files.map((f) => ({ f, issues: f.kind === "other" ? [{ level: "error", msg: "壓縮檔請先解壓縮後再上傳（示範版只在瀏覽器內檢核）。" } as Issue] : validate(f, files) })), [files]);
  const hasVcf = files.some((f) => f.kind === "vcf");
  const required = DATASETS.filter((d) => d.need && !(d.id === "marker_map" && hasVcf));
  const status = (id: string) => {
    const r = results.filter((x) => x.f.dsId === id);
    if (!r.length) return "missing";
    return r.some((x) => x.issues.some((i) => i.level === "error")) ? "error" : "ok";
  };
  const allOk = files.length > 0 && required.every((d) => status(d.id) === "ok");

  return (
    <div>
      <div id="drop" className={over ? "over" : ""}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); addFiles(e.dataTransfer.files); }}>
        <h3 style={{ marginBottom: 6 }}>拖放 CSV／VCF 檔案至此，或</h3>
        <label className="btn g sm" style={{ cursor: "pointer" }}>
          選擇檔案
          <input type="file" multiple accept=".csv,.tsv,.txt,.vcf" hidden onChange={(e) => e.target.files && addFiles(e.target.files)} />
        </label>
        <p className="note">檔案只在您的瀏覽器內解析與檢核，不會上傳到伺服器。</p>
      </div>

      {files.length > 0 && (
        <div className="grid2" style={{ marginTop: 18 }}>
          <div className="card">
            <h3>建模必要條件檢核</h3>
            <table>
              <tbody>
                {required.map((d) => {
                  const s = status(d.id);
                  return (
                    <tr key={d.id}>
                      <td>{d.name}</td>
                      <td className={s === "ok" ? "ok" : "bad"}>{s === "ok" ? "✓ 通過" : s === "error" ? "✗ 有錯誤" : "— 尚未提供"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <p className="note">
              {allOk ? "必要資料集皆已通過檢核，可進入匯入與建模。" : "所有必要資料集通過後才能建模。"}
              示範版不會把您的檔案寫入資料庫；建模使用資料庫內的 G2F 示範資料。
            </p>
          </div>
          <div className="card">
            <h3>逐檔檢核結果</h3>
            {results.map(({ f, issues }) => (
              <div key={f.name} style={{ borderTop: "1px solid var(--line)", padding: "10px 0" }}>
                <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
                  <code>{f.name}</code>
                  <span className="mut small">{(f.size / 1024).toFixed(1)} KB</span>
                  {f.kind === "csv" && (
                    <select value={f.dsId || ""} onChange={(e) => setType(f.name, e.target.value)}
                      style={{ marginLeft: "auto", minHeight: 32, borderRadius: 6, border: "1px solid var(--line)", background: "var(--card)" }}>
                      <option value="">（選擇資料集類型）</option>
                      {DATASETS.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                    </select>
                  )}
                  <button className="btn g sm" onClick={() => setFiles((p) => p.filter((x) => x.name !== f.name))}>移除</button>
                </div>
                <ul style={{ margin: "6px 0 0", paddingLeft: 20 }}>
                  {issues.map((i, k) => (
                    <li key={k} className={i.level === "error" ? "bad" : i.level === "warn" ? "" : "ok"} style={{ fontWeight: 400 }}>
                      {i.level === "warn" ? "注意：" : ""}{i.msg}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

