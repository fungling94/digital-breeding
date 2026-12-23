import { NextResponse } from "next/server";
import { fail, guardProject } from "@/lib/api";
import { missingDatasets, projectDatasets } from "@/lib/projects";
import { DATASETS } from "@/lib/templates";
import { triggerPipeline } from "@/lib/trigger";

export const dynamic = "force-dynamic";

export async function POST(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const p = await guardProject(req, params);
  if (p instanceof NextResponse) return p;
  const ds = await projectDatasets(p.project_id);
  const miss = missingDatasets(ds);
  if (miss.length) return fail(`還缺少必要資料：${miss.map((m) => DATASETS.find((d) => d.id === m)!.name).join("、")}`);
  const traits = ds.find((d) => d.dataset === "plots")!.trait_columns;
  if (!traits.some((t) => p.target.weights?.[t])) return fail("請先設定選拔目標，至少一個性狀的權重不是 0。");
  const r = await triggerPipeline(p.project_id);
  return NextResponse.json(r, { status: r.ok ? 200 : 409 });
}
