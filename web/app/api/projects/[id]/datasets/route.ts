import { randomBytes } from "node:crypto";
import { NextResponse } from "next/server";
import { fail, guardProject } from "@/lib/api";
import { deleteDataset, isBusy, projectRuns, saveDataset } from "@/lib/projects";
import { projectObjectExists, removeProjectObjects, signedUploadUrl } from "@/lib/storage";
import { DATASETS } from "@/lib/templates";

export const dynamic = "force-dynamic";
type Ctx = { params: Promise<{ id: string }> };
const BUSY = "分析執行中，請等它結束後再更換資料。";
const known = (d: unknown): d is string => DATASETS.some((x) => x.id === d);

const removeQuietly = (path: string | null) =>
  path ? removeProjectObjects([path]).catch((e) => console.error("remove old file failed", e)) : undefined;

/** 第一步：取得一次性上傳連結。檔案路徑由伺服器決定，一定在本專案的資料夾內 */
export async function POST(req: Request, { params }: Ctx) {
  const p = await guardProject(req, params);
  if (p instanceof NextResponse) return p;
  const { dataset, format } = await req.json();
  if (!known(dataset) || !["csv", "vcf"].includes(format)) return fail("資料集類型不正確");
  if (isBusy(await projectRuns(p.project_id))) return fail(BUSY, 409);
  const path = `${p.project_id}/input/${dataset}_${Date.now()}_${randomBytes(4).toString("hex")}.${format}.gz`;
  return NextResponse.json({ ok: true, path, url: await signedUploadUrl(path) });
}

/** 第二步：檔案傳完後登記為本專案的資料，並移除被取代的舊檔 */
export async function PUT(req: Request, { params }: Ctx) {
  const p = await guardProject(req, params);
  if (p instanceof NextResponse) return p;
  const b = await req.json();
  if (!known(b.dataset) || !["csv", "vcf"].includes(b.format)) return fail("資料集類型不正確");
  const path = String(b.path || "");
  if (!path.startsWith(`${p.project_id}/input/${b.dataset}_`) || !/^[a-z0-9_/.]+$/.test(path) || path.includes("..")) return fail("檔案不屬於這個專案");
  const cols = DATASETS.find((d) => d.id === b.dataset)!.cols.map((c) => c[0]);
  const column_map = Object.fromEntries(
    Object.entries((b.columnMap || {}) as Record<string, unknown>).filter(([k]) => cols.includes(k)).map(([k, v]) => [k, String(v).slice(0, 200)]),
  );
  const trait_columns = (Array.isArray(b.traitColumns) ? b.traitColumns : []).slice(0, 200).map((x: unknown) => String(x).slice(0, 200));
  if (isBusy(await projectRuns(p.project_id))) return fail(BUSY, 409);
  if (!(await projectObjectExists(path))) return fail("檔案沒有上傳成功，請再試一次");
  const old = await saveDataset(p.project_id, {
    dataset: b.dataset, file_name: String(b.fileName || "").slice(0, 200) || b.dataset, file_format: b.format, storage_path: path,
    size_bytes: Math.max(0, Math.round(Number(b.size) || 0)), n_rows: Math.max(0, Math.round(Number(b.rows) || 0)), column_map, trait_columns,
  });
  await removeQuietly(old);
  return NextResponse.json({ ok: true });
}

export async function DELETE(req: Request, { params }: Ctx) {
  const p = await guardProject(req, params);
  if (p instanceof NextResponse) return p;
  const dataset = new URL(req.url).searchParams.get("dataset");
  if (!known(dataset)) return fail("資料集類型不正確");
  if (isBusy(await projectRuns(p.project_id))) return fail(BUSY, 409);
  await removeQuietly(await deleteDataset(p.project_id, dataset));
  return NextResponse.json({ ok: true });
}
