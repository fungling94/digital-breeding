import { NextResponse } from "next/server";
import { fail, guardProject } from "@/lib/api";
import { projectResult, RESULT_FILES } from "@/lib/projects";
import { signedProjectUrl } from "@/lib/storage";

export const dynamic = "force-dynamic";

/** ?run=<執行編號>&file=ranking.csv → 轉址到 10 分鐘有效的下載連結；只能取本專案的結果 */
export async function GET(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const p = await guardProject(req, params);
  if (p instanceof NextResponse) return p;
  const q = new URL(req.url).searchParams;
  const run = q.get("run") || "", file = q.get("file") || "";
  const res = RESULT_FILES.includes(file) ? await projectResult(p.project_id, run) : null;
  if (!res?.files.includes(file)) return fail("找不到這個檔案", 404);
  const url = await signedProjectUrl(`${p.project_id}/results/${run}/${file}`, file.endsWith(".png") ? undefined : `${p.name}_${file}`);
  return NextResponse.redirect(url, 302);
}
