export const num = (v: unknown, d = 2) =>
  v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(d);
export const int = (v: unknown) =>
  v === null || v === undefined ? "—" : Number(v).toLocaleString("zh-TW");
export const sci = (v: unknown) =>
  v === null || v === undefined ? "—" : Number(v).toExponential(1);
export const dt = (v: unknown) => {
  if (!v) return "—";
  const d = v instanceof Date ? v : new Date(String(v));
  return d.toLocaleString("zh-TW", { timeZone: "Asia/Taipei", hour12: false, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
};
export const day = (v: unknown) => {
  if (!v) return "—";
  const d = v instanceof Date ? v : new Date(String(v));
  return d.toISOString().slice(0, 10);
};
