import { isSignedIn } from "@/lib/session";
import { parseWeights, rankingRows, resolveRunSet, type RankKind } from "@/lib/data";

export const dynamic = "force-dynamic";

const cell = (v: unknown) => {
  if (v === null || v === undefined) return "";
  const s = v instanceof Date ? v.toISOString() : String(v);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

/** 全面篩選結果下載（CSV，含 BOM 讓 Excel 正確顯示中文） */
export async function GET(req: Request) {
  if (!(await isSignedIn())) return new Response("請先登入", { status: 401 });
  const u = new URL(req.url);
  const kind = (["hybrid", "line", "combo"].includes(u.searchParams.get("kind") || "") ? u.searchParams.get("kind") : "hybrid") as RankKind;
  const { cur } = await resolveRunSet(u.searchParams.get("run") || undefined);
  const rows = await rankingRows(kind, cur.ids.rank, {
    tester: u.searchParams.get("tester") || undefined,
    untestedOnly: u.searchParams.get("untested") === "1",
    floweringOk: u.searchParams.get("fok") === "1",
    limit: 100000,
    weights: parseWeights((k) => u.searchParams.get(k)),
  });
  const cols = rows.columns?.map((c) => c.name) ?? Object.keys(rows[0] || {});
  const body = "\ufeff" + [cols.join(","), ...rows.map((r) => cols.map((c) => cell((r as Record<string, unknown>)[c])).join(","))].join("\n");
  return new Response(body, {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="ranking_${kind}_${cur.id}.csv"`,
    },
  });
}
