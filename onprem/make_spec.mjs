// 從網頁版的規格產生 spec.json，讓地端版與網頁版使用相同的欄位定義與名詞解釋
// 用法（Node 22.18 以上）：node onprem/make_spec.mjs；加 --check 只檢查 spec.json 是否為最新
import { readFileSync, writeFileSync } from "node:fs";
import { DATASETS, TEMPLATE } from "../web/lib/templates.ts";
import { GLOSSARY } from "../web/lib/glossary.ts";

const file = new URL("./spec.json", import.meta.url);
const terms = ["blue", "h2", "gwas", "gblup", "bayes", "cv", "pearson", "reliability", "si"].map((k) => GLOSSARY[k]);
const text = JSON.stringify({ datasets: DATASETS, templates: TEMPLATE, terms }, null, 1) + "\n";
if (!process.argv.includes("--check")) writeFileSync(file, text);
else if (readFileSync(file, "utf8").replace(/\r\n/g, "\n") !== text) {
  console.error("spec.json 不是最新，請執行 node onprem/make_spec.mjs");
  process.exit(1);
}
