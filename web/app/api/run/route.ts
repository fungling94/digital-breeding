import { NextResponse } from "next/server";
import { isSignedIn } from "@/lib/session";
import { triggerPipeline } from "@/lib/trigger";

export const dynamic = "force-dynamic";

export async function POST(req: Request) {
  if (!(await isSignedIn())) return NextResponse.json({ ok: false, error: "請先登入" }, { status: 401 });
  // 只接受同網域的請求（防止跨站觸發）
  const origin = req.headers.get("origin");
  if (origin && new URL(origin).host !== new URL(req.url).host) {
    return NextResponse.json({ ok: false, error: "來源不符" }, { status: 403 });
  }
  const r = await triggerPipeline();
  return NextResponse.json(r, { status: r.ok ? 200 : 409 });
}
