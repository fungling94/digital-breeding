"use strict";
// 畫面全部以 DOM 節點組成（不用 innerHTML），檔案裡的文字不會被當成網頁程式執行
const $ = (id) => document.getElementById(id);
function h(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "class") e.className = v;
    else if (k === "value") e.value = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...kids.flat(9).filter((x) => x !== null && x !== undefined && x !== false));
  return e;
}
const num = (v, d = 2) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(d));
const int = (v) => (v === null || v === undefined ? "—" : Number(v).toLocaleString("zh-TW"));
const sci = (v) => (v === null || v === undefined ? "—" : Number(v).toExponential(1));
const when = (s) => (s ? s.slice(0, 16).replaceAll("-", "/").replace("T", " ") : "—");
const STATUS = { running: "執行中", succeeded: "完成", failed: "失敗" };
const TYPE = { inbred: "自交系", hybrid: "雜交種" };
let info, timer, page = 0;

async function api(method, path, body) {
  let res;
  try {
    res = await fetch(`/api/${path}`, { method, headers: { "X-Local": "1" }, body: body === undefined || body instanceof Blob ? body : JSON.stringify(body) });
  } catch { throw new Error("程式沒有回應，可能已經關閉。請從桌面重新開啟「數位育種地端版」。"); }
  const text = await res.text();
  let j; try { j = JSON.parse(text); } catch { j = { error: text }; }
  if (!res.ok) throw new Error(j.error || `錯誤 ${res.status}`);
  return j;
}
function say(text, bad) { $("msg").replaceChildren(...(text ? [h("p", { class: bad ? "err" : "ok" }, text)] : [])); if (text) scrollTo({ top: 0 }); }
/** 按鈕動作：執行期間停用按鈕，錯誤顯示在畫面上方 */
const act = (fn) => async (ev) => {
  const b = ev?.currentTarget; if (b) b.disabled = true;
  try { say(""); await fn(ev); } catch (e) { say(e.message, true); } finally { if (b) b.disabled = false; }
};
const table = (heads, rows) => h("div", { class: "scroll" }, h("table", {},
  h("thead", {}, h("tr", {}, heads.map((x) => h("th", { class: x[1] && "num" }, x[0])))),
  h("tbody", {}, rows.map((r) => h("tr", {}, r.map((c, i) => h("td", { class: heads[i][1] && "num" }, c)))))));
const explain = (...t) => h("div", { class: "explain" }, h("b", {}, "說明"), ...t);
const btn = (label, fn, cls = "btn", extra = {}) => h("button", { class: cls, type: "button", onclick: act(fn), ...extra }, label);
const go = (hash) => { if (location.hash === hash) render(); else location.hash = hash; };
const dl = (href, label, cls = "btn g") => h("a", { class: cls, href }, label);

// ---------- 專案列表 ----------
async function home() {
  const list = await api("GET", "projects");
  const name = h("input", { type: "text", maxlength: 80, placeholder: "例：2026 番茄抗病" }), crop = h("input", { type: "text", maxlength: 60, placeholder: "例：番茄" });
  return [
    h("div", { class: "head" }, h("div", {}, h("h1", {}, "選擇專案"), h("p", {}, "每個專案的資料與分析結果各自獨立。開新專案後，放入 Excel、設定選拔目標，就能開始分析。"))),
    list.length ? h("div", { class: "plist" }, list.map((p) => h("button", { class: "card", type: "button", onclick: () => go(`#/p/${p.id}`) },
      h("h3", {}, p.name), h("div", { class: "mut small" }, `${p.crop}，已有 ${p.n_datasets} 種資料`),
      h("div", { class: "small", style: "margin-top:8px" }, p.last ? [h("span", { class: `tag st-${p.last.status}` }, STATUS[p.last.status]), ` ${when(p.last.started)}`] : h("span", { class: "mut" }, "尚未分析")))))
      : h("p", { class: "mut" }, "還沒有專案。第一次使用，建議先按「建立玉米示範專案」走一遍。"),
    h("section", { class: "grid2" },
      h("div", { class: "card form" }, h("h2", {}, "開新專案"), h("label", {}, "專案名稱", name), h("label", {}, "作物", crop),
        btn("建立專案", async () => go(`#/p/${(await api("POST", "projects", { name: name.value, crop: crop.value })).id}`))),
      h("div", { class: "card" }, h("h2", {}, "第一次使用"), h("p", {}, "用美國玉米 G2F 公開資料走一遍完整流程：以 2018–2020 年 69 場試驗訓練，預測 2021 年的 1,179 個雜交種。為了讓一般筆電跑得動，標記從 30.9 萬個精簡為 4,464 個。"),
        h("div", { class: "row" }, btn("建立玉米示範專案", async () => { say("正在讀入玉米資料，請稍候…"); const { id } = await api("POST", "demo"); go(`#/p/${id}`); }, "btn g"),
          dl("/api/sample/corn_train", "訓練資料 Excel"), dl("/api/sample/corn_predict", "預測名單 Excel"), dl("/api/sample/corn_answer", "2021 實測值 Excel"), dl("/api/sample/template", "下載空白範本")))),
  ];
}

// ---------- 專案頁 ----------
async function project(id) {
  const p = await api("GET", `projects/${id}`);
  const busy = p.runs.some((r) => r.status === "running");
  const need = info.datasets.filter((d) => d.need), have = Object.fromEntries(p.datasets.map((d) => [d.id, d]));
  const shown = [...need, ...info.datasets.filter((d) => !d.need && have[d.id])];
  const drop = (slot, title, note) => dropZone(id, slot, title, note, busy);
  const rows = (slot, list) => table([["資料"], ["狀態"], [""]], list.map((d) => {
    const x = slot === "train" ? have[d.id] : d, bad = x?.issues.some((i) => i.level === "error");
    const optional = !x && !p.missing.includes(d.id);
    return [h("b", { title: d.what }, d.name ?? nameOf(d.id)), x ? [h("span", { class: bad ? "bad" : "ok" }, bad ? "✗ 需要修正" : "✓ 通過"), h("span", { class: "mut small" }, ` ${x.file}`),
      h("ul", { class: "issues small" }, x.issues.map((i) => h("li", { class: i.level === "error" ? "bad" : "" }, i.level === "warn" ? "注意：" : "", i.msg)))]
      : h("span", { class: "mut" }, optional ? "不需要（VCF 已包含）" : "尚未放入"),
      x ? btn("移除", async () => { await api("DELETE", `projects/${id}/data/${d.id}?slot=${slot}`); await render(); }, "btn g sm", { disabled: busy }) : ""];
  }));
  const weights = Object.entries(p.weights).map(([t, v]) => [t, h("input", { type: "number", step: "0.1", min: -10, max: 10, value: v })]);
  const saveW = () => api("PUT", `projects/${id}/weights`, Object.fromEntries(weights.map(([t, i]) => [t, Number(i.value)])));
  const blocker = p.missing.length || !weights.length || p.blocker.startsWith("請先修正") ? p.blocker : "";
  const cur = p.runs[0];
  return [
    h("p", {}, h("button", { class: "link", onclick: () => go("#/") }, "← 所有專案")),
    h("div", { class: "head" }, h("div", {}, h("h1", {}, p.name), h("p", {}, p.crop)),
      btn("刪除專案", async (e) => { const b = e.currentTarget; if (b.dataset.sure) { await api("DELETE", `projects/${id}`); return go("#/"); } b.dataset.sure = 1; b.textContent = "確定刪除？資料與結果無法復原"; }, "btn g sm", { disabled: busy })),
    h("section", {}, h("h2", {}, "1. 放入訓練資料"), explain("已經種過、有田間實測值的資料。模型從這裡學習基因型與性狀的關係。"),
      drop("train", "把訓練用 Excel 拖到這裡，或", "可用 Excel（每張工作表放一種資料）、CSV 或 VCF。同一種資料再次放入會取代舊的。"),
      h("div", { class: "card", style: "margin-top:14px" }, rows("train", shown), h("p", { class: "note" }, "不確定格式時，可以", h("a", { href: "/api/sample/template" }, "下載空白範本"), "照著填。每日氣象只用來推估沒種過試驗的地點；土壤、表型體學等選填資料目前只存檔，不會用在分析裡。"))),
    h("section", {}, h("h2", {}, "2. 放入要預測的材料（選填）"), explain("想預測、但沒有拿來訓練的材料，例如明年打算種的名單，只需要品系名錄與基因型。不放的話，會排名訓練資料裡所有的材料。"),
      drop("predict", "把預測用 Excel 拖到這裡，或", "基因型必須和訓練資料使用同一組標記。檔案裡若有實測性狀值，系統不會使用。"),
      p.predict.length > 0 && h("div", { class: "card", style: "margin-top:14px" }, rows("predict", p.predict))),
    h("section", {}, h("h2", {}, "3. 設定選拔目標"),
      explain("越高越好填正數，越低越好填負數，不列入選拔填 0；數字越大代表越重要。例如產量 1、糖度 0.5，代表產量的重要性是糖度的兩倍。"),
      weights.length ? h("div", { class: "card form" }, h("div", { class: "weights" }, weights.map(([t, i]) => h("label", {}, t, i)))) : h("p", { class: "mut" }, "放入「小區觀測」後，這裡會列出性狀。")),
    h("section", {}, h("h2", {}, "4. 執行分析"),
      busy ? h("div", { class: "card" }, h("p", { style: "margin-top:0" }, h("span", { class: "tag st-running" }, "執行中"), ` 開始於 ${when(cur.started)}。可以關掉這個瀏覽器視窗，分析會繼續；請不要關機。`),
        h("pre", { class: "log", id: "log" }, "準備中…"), btn("停止分析", async () => { await api("POST", "stop"); await render(); }, "btn g sm"))
        : [h("div", { class: "row" }, btn("開始分析", async () => { await saveW(); await api("POST", `projects/${id}/run`); await render(); }, "btn", { disabled: !!blocker }), blocker && h("span", { class: "mut" }, blocker)),
          h("p", { class: "note" }, `玉米示範資料約需 5 至 15 分鐘，視電腦速度而定。${p.memory_gb ? `這份資料估計最多使用 ${p.memory_gb} GB 記憶體。` : ""}`)]),
    p.runs.length > 0 && h("section", {}, h("h2", {}, "分析紀錄"), h("div", { class: "card" }, table([["開始時間"], ["狀態"], [""]], p.runs.map((r) => [when(r.started),
      [h("span", { class: `tag st-${r.status}` }, STATUS[r.status]), r.error && h("details", { open: r === cur }, h("summary", { class: "small mut" }, "錯誤訊息"), h("pre", { class: "log" }, r.error))],
      r.status === "succeeded" ? h("button", { class: "btn sm", onclick: () => go(`#/p/${id}/${r.id}`) }, "看結果") : ""])), h("p", { class: "note" }, "保留最近 5 次成功的分析。"))),
  ];
}
/** 放檔區。slot：train 訓練資料、predict 要預測的材料、answer 事後實測值 */
function dropZone(id, slot, title, note, busy) {
  const found = h("div", {});
  const send = async (file, extra = "") => (await api("POST", `projects/${id}/files?slot=${slot}&name=${encodeURIComponent(file.name)}${extra}`, file)).found.map((x) => ({ ...x, file }));
  const add = async (files) => {
    const got = [], errs = [];
    for (const f of files) {
      say(`正在讀取 ${f.name}…`);
      try { got.push(...(await send(f))); } catch (e) { errs.push(`${f.name}：${e.message}`); }
    }
    const ok = got.filter((x) => x.dataset), skip = got.filter((x) => !x.dataset && x.rows);
    await render(false);
    say([ok.length && `已讀入：${ok.map((x) => nameOf(x.dataset)).join("、")}。`, ...errs].filter(Boolean).join(" ") || "檔案裡沒有找到可用的資料。", errs.length || !ok.length);
    if (skip.length) $(`found-${slot}`)?.replaceChildren(h("div", { class: "card", style: "margin-top:12px" }, h("h3", {}, "以下內容無法辨識，已略過"),
      h("p", { class: "small mut" }, "說明頁或參考用的工作表不用處理。如果是要分析的資料，請指定它是哪一種。"),
      skip.map((x) => { const sel = h("select", {}, info.datasets.map((d) => h("option", { value: d.id }, d.name)));
        return h("div", { class: "row filters" }, h("code", {}, x.sheet ? `${x.file.name}〔${x.sheet}〕` : x.file.name), sel,
          btn("以這個類型讀入", async () => { await send(x.file, `&as=${sel.value}${x.sheet ? `&sheet=${encodeURIComponent(x.sheet)}` : ""}`); await render(false); say("已讀入。"); }, "btn g sm")); })));
  };
  const input = h("input", { type: "file", multiple: true, accept: ".xlsx,.xlsm,.xls,.xlsb,.ods,.csv,.tsv,.txt,.vcf,.gz", hidden: true, id: `file-${slot}`, onchange: (e) => act(() => add([...e.target.files]))() });
  const zone = h("div", { id: "drop", style: "padding:20px",
    ondragover: (e) => { e.preventDefault(); zone.classList.add("over"); }, ondragleave: () => zone.classList.remove("over"),
    ondrop: (e) => { e.preventDefault(); zone.classList.remove("over"); const f = [...e.dataTransfer.files]; if (!busy) act(() => add(f))(); } },
    h("h3", {}, title), input, btn("選擇檔案", () => input.click(), "btn", { disabled: busy }), h("p", { class: "note", style: "margin-bottom:0" }, note));
  found.id = `found-${slot}`;
  return [zone, found];
}
const nameOf = (id) => info.datasets.find((d) => d.id === id).name.split(/[（(]/)[0];

/** 執行中每 2 秒更新紀錄；完成後自動打開結果 */
async function watch(id, rid, mine) {
  try {
    const r = await api("GET", `projects/${id}/runs/${rid}`);
    if (mine !== page) return;
    if (r.status === "succeeded") return go(`#/p/${id}/${rid}`);
    if (r.status === "failed") return render();
    if ($("log") && r.log) { $("log").textContent = r.log; $("log").scrollTop = 1e9; }
  } catch (e) { if (mine !== page) return; say(e.message, true); }
  timer = setTimeout(() => watch(id, rid, mine), 2000);
}

// ---------- 結果頁（內容與雲端版專案結果頁一致） ----------
async function results(id, rid) {
  const [p, run] = await Promise.all([api("GET", `projects/${id}`), api("GET", `projects/${id}/runs/${rid}`)]);
  const res = run.result;
  const back = h("p", {}, h("button", { class: "link", onclick: () => go(`#/p/${id}`) }, `← 回到「${p.name}」`));
  if (run.status !== "succeeded" || !res) return [back, h("p", { class: "mut" }, "這次分析沒有結果。")];
  const file = (f) => `/api/projects/${id}/runs/${rid}/${f}`;
  const label = (t) => { const x = res.traits.find((y) => y.id === t); return x ? `${x.name}${x.unit ? `（${x.unit}）` : ""}` : t; };
  const main = res.traits.filter((t) => res.weights[t.id] !== undefined), d = res.data;
  const compared = res.traits.filter((t) => t.models.length > 1), models = [...new Set(compared.flatMap((t) => t.models.map((m) => m.model)))];
  const reps = compared[0]?.cv_reps ?? 4, withRegions = [...main, ...res.traits.filter((t) => !main.includes(t))].filter((t) => t.regions.length);
  return [
    back,
    h("div", { class: "head" }, h("div", {}, h("h1", {}, "分析結果"), h("p", {}, `${p.name}，${when(run.started)} 開始的分析`)), dl(file("results.xlsx"), "下載 Excel 結果", "btn")),
    res.warnings.length > 0 && h("div", { class: "card" }, h("h3", {}, "請留意"), h("ul", { style: "margin:0;padding-left:20px" }, res.warnings.map((w) => h("li", {}, w)))),
    run.predict && forecastView(id, p, run.predict, main, label),
    run.by_location && locationView(run.by_location, main, label),
    h("section", {}, h("h2", {}, run.predict ? "全部材料排名（訓練＋預測）" : "候選材料排名"),
      explain(`依您設定的選拔目標排序（${main.map((t) => `${t.name} ${res.weights[t.id]}`).join("、")}）。「未種過」代表只靠基因型預測，還沒有田間資料；可靠度越接近 1 越可信。建議挑前幾名進入下一輪田間試驗驗證。`),
      h("div", { class: "card" }, table([["排名", 1], ["品系"], ["類型"], ["田間資料"], ["選拔指數", 1], ...main.map((t) => [`${label(t.id)} 預測（可靠度）`, 1])],
        res.ranking.slice(0, 50).map((r) => [r.rank, h("b", {}, r.germplasm_id), TYPE[r.type] ?? r.type ?? "", r.tested ? `${r.n_env} 個試驗` : h("span", { class: "tag auto" }, "未種過"), num(r.selection_index),
          ...main.map((t) => `${num(r[`${t.id}_pred`])}（${num(r[`${t.id}_rel`])}）`)])),
        h("p", { class: "note" }, `顯示前 ${Math.min(50, res.n_ranked)} 名，共 ${int(res.n_ranked)} 個材料。完整名單在 Excel 結果裡。`))),
    h("section", {}, h("h2", {}, "各性狀的預測準確度"),
      h("div", { class: "card" }, table([["性狀"], ["訓練材料", 1], ["試驗數", 1], ["基因組遺傳率", 1], ["採用模型"], ["預測準確度 r", 1], ["顯著標記數", 1]],
        res.traits.map((t) => [[h("b", {}, label(t.id)), t.skipped && h("div", { class: "small bad" }, t.skipped)], int(t.n), t.n_env, num(t.h2), t.skipped ? "—" : t.model,
          t.cv_r === null ? "—" : `${num(t.cv_r)}${t.cv_sd === null ? "" : ` ± ${num(t.cv_sd)}`}`, int(t.n_sig)])),
        h("p", { class: "note" }, `預測準確度：5 折交叉驗證${reps > 1 ? `重複 ${reps} 次` : ""}，同一母本的材料整組藏起來再預測（模擬從未種過的新材料）。${res.traits.some((t) => t.cv_testers) ? "有共同父本（測交種）時，r 是在同一測交種內計算再平均，不含測交種之間的差異。" : ""}`)),
      compared.length > 0 && [h("h3", { style: "margin-top:20px" }, "模型比較：GBLUP 與貝氏模型"),
        h("div", { class: "card" }, table([["性狀"], ...models.map((m) => [m, 1])], compared.map((t) => [h("b", {}, label(t.id)),
          ...models.map((m) => { const x = t.models.find((y) => y.model === m); return `${x ? num(x.r) : "—"}${t.model === m ? "（採用）" : ""}`; })])),
          h("p", { class: "note" }, `貝氏模型的 r 比 GBLUP 高至少 0.02${reps > 1 ? "，且每次重複都較高" : ""}，排名才會改用貝氏模型；差距更小時沿用 GBLUP。可靠度一律以 GBLUP 的親緣關係計算。`,
            d.markers_bayes < d.markers_used ? `為控制運算時間，貝氏模型只使用沿染色體平均抽取的 ${int(d.markers_bayes)} 個標記。` : ""))]),
    h("section", {}, h("h2", {}, "關鍵基因區段（GWAS）"),
      withRegions.length ? [h("div", { class: "card", style: "margin-bottom:12px" }, h("img", { class: "plot", src: `${file("manhattan.png")}?view`, alt: "各性狀的曼哈頓圖" })),
        withRegions.map((t) => h("details", { class: "card", open: main.includes(t), style: "margin-bottom:12px" },
          h("summary", {}, h("b", {}, label(t.id)), h("span", { class: "mut small" }, ` 膨脹係數 λ ${num(t.lambda)}${t.lambda > 1.2 ? "，偏高，顯著結果請保守看待" : ""}`)),
          table([["代表標記"], ["染色體"], ["位置（Mb）", 1], ["P 值", 1], ["FDR q", 1], ["效應", 1], ["證據強度"]],
            t.regions.slice(0, 10).map((r) => [h("code", {}, r.marker), r.chrom, num(r.pos / 1e6), sci(r.p), sci(r.q), num(r.effect), r.level]))))]
        : h("p", { class: "mut" }, "材料數不足，這次沒有進行 GWAS。")),
    res.crosses.length > 0 && h("section", {}, h("h2", {}, "建議雜交組合"),
      explain("把排名前 20 的自交系兩兩配對，以雙親平均估計後代水準。遺傳距離越大，後代變異通常越大。這裡沒有估計雜種優勢。"),
      h("div", { class: "card" }, table([["親本 1"], ["親本 2"], ["雙親平均指數", 1], ["遺傳距離", 1], ["是否配過"]],
        res.crosses.slice(0, 15).map((c) => [c.parent1, c.parent2, num(c.mid_parent_index), num(c.genetic_distance), c.made_before ? "配過" : "新組合"])))),
    h("section", {}, h("h2", {}, "本次使用的資料"), h("div", { class: "card" },
      h("p", { style: "margin-top:0" }, `品系名錄 ${int(d.germplasm)} 筆；有基因型 ${int(d.genotyped)} 個，另由雙親推算 ${int(d.hybrids_inferred)} 個雜交種；標記 ${int(d.markers_in)} 個，品管後使用 ${int(d.markers_used)} 個（${d.chromosomes} 條染色體）；試驗 ${d.studies} 場、小區 ${int(d.plots)} 個。`),
      h("details", {}, h("summary", {}, "各試驗的資料量與遺傳力"), table([["試驗"], ["性狀"], ["小區", 1], ["材料", 1], ["平均", 1], ["遺傳力 H²", 1]], res.environments.filter((e) => res.weights[e.trait] !== undefined).map((e) => [e.study_id, label(e.trait), int(e.n_plots), int(e.n_entries), num(e.mean), num(e.h2)]))),
      h("p", { class: "small mut" }, `檔案：${[...new Set(Object.values(res.input_files))].join("、")}`))),
    h("details", { class: "terms" }, h("summary", {}, "名詞解釋"), h("dl", {}, info.terms.map((t) => [h("dt", {}, t.term), h("dd", {}, t.plain)]))),
  ];
}

/** 各地區排名：選一個地點看當地前 20 名；下方列出每個地點的資料量與準確度檢查 */
function locationView(f, main, label) {
  const t = f.main, name = label(t), answered = f.locations.some((x) => x.traits[t].answer);
  const TAG = { checked: ["ok", "藏一年時當地較準"], not_better: ["bad", "藏一年時沒有較準"], unchecked: ["mut", "只有一年資料，無法檢查"], weather: ["mut", "沒種過，用氣象推估"] };
  const tag = (x) => { const [c, s] = TAG[x.traits[t].status]; return h("span", { class: c }, s); };
  const sel = h("select", { onchange: () => show() }, f.locations.map((x, i) => h("option", { value: i }, x.traits[t].status === "weather" ? `${x.location}（沒種過，用氣象推估）` : x.location)));
  const box = h("div", {});
  const show = () => {
    const x = f.locations[Number(sel.value)], c = x.traits[t];
    box.replaceChildren(c.status === "weather" ? h("p", { class: "small" }, "這個地點沒有田間資料，名次是由每日氣象相近的試驗推估，請以整體名次為主，這份名次僅供參考。預測數值以所有地點的平均水準為準。")
      : h("p", { class: "small" }, `種過 ${c.years.join("、")} 年，${int(c.n_entries)} 個材料。`, tag(x), c.status === "checked" ? "。" : "，請以整體名次為主，當地名次僅供參考。"),
      table([["當地名次", 1], ["品系"], ["母本"], ["父本"], ["整體名次", 1], ["在當地種過", 1], ["當地選拔指數", 1], ...main.map((m) => [`${label(m.id)} 當地預測`, 1])],
        x.top.map((r) => [r.local_rank, h("b", {}, r.germplasm_id), r.parent1, r.parent2, r.overall_rank, r.n_local_trials ? `${r.n_local_trials} 場` : h("span", { class: "tag auto" }, "未種過"),
          num(r.local_index), ...main.map((m) => num(r[`${m.id}_local`]))])));
  };
  show();
  const mean = (get) => { const v = f.locations.map((x) => get(x.traits[t])).filter((c) => c && c.r_local !== null && c.r_overall !== null && c.n_check > 0);
    return v.length && { n: v.length, up: v.filter((c) => c.r_local > c.r_overall).length, ...Object.fromEntries(["r_overall", "r_local", "rt_overall", "rt_local"].map((k) => { const w = v.filter((c) => c[k] !== null); return [k, w.length ? w.reduce((a, c) => a + c[k], 0) / w.length : null]; })) }; };
  const line = (title, m) => m && h("li", {}, `${title}：${m.n} 個地點平均，整體預測 r ${num(m.r_overall)}，當地預測 r ${num(m.r_local)}；${m.up} 個地點是當地預測較準。`,
    m.rt_local !== null && `只比較同一父本的材料時，整體 ${num(m.rt_overall)}、當地 ${num(m.rt_local)}。`);
  return h("section", {}, h("h2", {}, "各地區排名"),
    explain("每個種過試驗的地點各有一份名次。當地預測以整體預測為底，再用當地各年的田間資料修正，並向基因型相近的材料借用資訊；當地資料越少，名次越接近整體名次。沒種過試驗的地點，只要在預測檔放入「試驗場次」與「每日氣象」（尚未到的季節可放往年的氣象），就會用氣象相近的試驗推估。土壤資料只存檔，沒有用在排名。"),
    h("div", { class: "card" }, h("div", { class: "row filters" }, h("label", {}, "地點 ", sel)), box,
      h("p", { class: "note" }, `每個地點都排名 ${int(f.n_materials)} 個材料，這裡顯示前 20 名；完整名單在 Excel 結果的「各地區排名」工作表，可用篩選選地點。當地預測的數值以當地過去試驗的平均水準為準，不代表某一年的實際產量。`)),
    h("h3", { style: "margin-top:20px" }, `當地預測有比較準嗎？${name}`),
    h("div", { class: "card" }, h("ul", { style: "margin:0 0 12px;padding-left:20px" }, line("藏一年檢查", mean((c) => c)), answered && line("事後實測值", mean((c) => c.answer)),
      f.weather_check?.n_check > 0 && h("li", {}, `氣象推估的檢查（同時藏起整個地點與一年，共 ${f.weather_check.n_check} 場試驗）：整體預測 r ${num(f.weather_check.r_overall)}，氣象推估 r ${num(f.weather_check.r_local)}。`)),
      table([["地點"], ["種過的年份"], ["材料數", 1], ["藏一年：整體 r", 1], ["藏一年：當地 r", 1], ["檢查結果"], ...(answered ? [["實測：整體 r", 1], ["實測：當地 r", 1]] : [])],
        f.locations.map((x) => { const c = x.traits[t]; return [h("b", {}, x.location), c.years.join("、") || "—", int(c.n_entries), num(c.r_overall), num(c.r_local), tag(x), ...(answered ? [num(c.answer?.r_overall), num(c.answer?.r_local)] : [])]; })),
      h("p", { class: "note" }, "藏一年檢查：輪流藏起一整年的資料，用其他年份預測那一年，再和實測值比對。r 是同一場試驗內所有材料的預測值與實測值的相關係數，包含不同父本之間的差異。每個地點通常只有 1 到 3 年可以檢查，單一地點的結果會受當年天候影響，請當作參考。")));
}

/** 預測名單，以及放入事後實測值後的比對 */
function forecastView(id, p, f, main, label) {
  const G = { all: "全部", new: "訓練時沒種過", known: "訓練時已種過" }, ans = p.answer[0];
  const bad = ans?.issues.filter((i) => i.level === "error") ?? [];
  return [
    h("section", {}, h("h2", {}, "預測名單"),
      explain(`要預測的 ${int(f.n_target)} 個材料中，${int(f.n_predicted)} 個有基因型可以預測；其中 ${int(f.n_new)} 個在訓練資料裡從沒種過，其餘 ${int(f.n_predicted - f.n_new)} 個在訓練資料裡已有田間資料。這裡的預測值是跨地點的平均表現；各地點的名次請看下面的「各地區排名」。`),
      h("div", { class: "card" }, table([["名次", 1], ["品系"], ["母本"], ["父本"], ["訓練資料"], ["選拔指數", 1], ...main.map((t) => [`${label(t.id)} 預測（可靠度）`, 1])],
        f.rows.slice(0, 20).map((r) => [r.rank, h("b", {}, r.germplasm_id), r.parent1, r.parent2, r.tested === "True" ? `${r.n_env} 個試驗` : h("span", { class: "tag auto" }, "未種過"), num(r.selection_index),
          ...main.map((t) => `${num(r[`${t.id}_pred`])}（${num(r[`${t.id}_rel`])}）`)])),
        h("p", { class: "note" }, `顯示前 ${Math.min(20, f.rows.length)} 名。完整名單在 Excel 結果的「預測名單」工作表。`))),
    h("section", {}, h("h2", {}, "對答案（選填）"), explain("實際種完之後，把實測值放進來，就能看當初的預測準不準。實測值只用來比對，不會改變預測結果。"),
      dropZone(id, "answer", "把實測值 Excel 拖到這裡，或", "需要「小區觀測」工作表：study_id、germplasm_id 與性狀欄。", false),
      bad.length > 0 && h("p", { class: "bad" }, bad.map((i) => i.msg).join(" ")),
      f.score && h("div", { class: "card", style: "margin-top:14px" }, table([["性狀"], ["材料"], ["材料數", 1], ["試驗數", 1], ["預測準確度 r", 1], ["預測前 20% 比平均", 1]],
        f.score.filter((s) => s.n && (s.group === "all" || s.n < f.score.find((x) => x.trait === s.trait && x.group === "all").n)).map((s) => [s.group === "all" ? h("b", {}, label(s.trait)) : "", G[s.group], int(s.n), int(s.n_study), num(s.r), s.gain === null ? "—" : `${s.gain > 0 ? "+" : ""}${num(s.gain)}`])),
        h("p", { class: "note" }, "r：在同一試驗、同一測交種（父本）內，預測值與實測值的相關係數，再依材料數平均。「預測前 20% 比平均」：每個試驗裡，預測最好的前 20% 材料的實測平均，減去該試驗所有材料的平均（包含測交種之間的差異）；權重為負的性狀，負值代表選對方向。材料太少時顯示「—」。"))),
  ];
}

// ---------- 切換頁面 ----------
async function render(clear = true) {
  const mine = ++page;
  clearTimeout(timer);
  if (clear) say("");
  try {
    info ??= await api("GET", "info");
    $("foot").textContent = `資料存放位置：${info.data}。分析在這台電腦上執行，不會傳送到網路。`;
    const [, kind, id, rid] = location.hash.split("/");
    const view = kind === "p" && rid ? await results(id, rid) : kind === "p" ? await project(id) : await home();
    if (mine !== page) return;
    $("view").replaceChildren(...view.flat(9).filter(Boolean));
    if (kind === "p" && !rid) {
      const r = (await api("GET", `projects/${id}`)).runs[0];
      if (r?.status === "running" && mine === page) watch(id, r.id, mine);
    }
  } catch (e) { if (mine === page) { $("view").replaceChildren(h("p", {}, h("a", { href: "#/" }, "回到所有專案"))); say(e.message, true); } }
}
$("brand").onclick = () => go("#/");
$("quit").onclick = act(async () => { await api("POST", "quit"); clearTimeout(timer); page++; $("view").replaceChildren(h("h1", {}, "程式已結束"), h("p", {}, "可以關閉這個視窗。要再使用時，請從桌面開啟「數位育種地端版」。")); });
addEventListener("hashchange", () => { scrollTo(0, 0); render(); });
render();
