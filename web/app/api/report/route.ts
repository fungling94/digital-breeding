import { NextResponse } from "next/server";
import { isSignedIn } from "@/lib/session";
import { db } from "@/lib/db";
import { signedReportUrl } from "@/lib/storage";

export const dynamic = "force-dynamic";

/** /api/report?run=<pipeline run>&file=report.pdf | figs/fig1_gwas_manhattan.png → 轉址到 10 分鐘有效的下載連結 */
export async function GET(req: Request) {
  if (!(await isSignedIn())) return NextResponse.redirect(new URL("/login", req.url));
  const u = new URL(req.url);
  const run = u.searchParams.get("run") || "";
  const file = u.searchParams.get("file") || "report.pdf";
  if (!/^[A-Za-z0-9_-]+$/.test(run) || !/^(report\.pdf|figs\/[A-Za-z0-9_.-]+\.png)$/.test(file)) {
    return NextResponse.json({ error: "參數錯誤" }, { status: 400 });
  }
  const sql = await db();
  const [r] = await sql<{ report_path: string | null; figure_paths: string[] | null }[]>`
    select report_path, figure_paths from breeding.pipeline_run where run_id = ${run} and project_id is null`;
  const path = `${run}/${file}`;
  // 雲端流程記錄的 report_path 含 bucket 前綴（breeding-reports/<run>/report.pdf），figure_paths 不含；兩種都接受
  const strip = (p: string | null) => (p || "").replace(/^breeding-reports\//, "");
  const allowed = r && (file === "report.pdf" ? strip(r.report_path) === path : (r.figure_paths || []).map(strip).includes(path));
  if (!allowed) return NextResponse.json({ error: "找不到這份報告" }, { status: 404 });
  const name = file === "report.pdf" ? `數位育種報告_${run}.pdf` : undefined;
  return NextResponse.redirect(await signedReportUrl(path, name), 302);
}
