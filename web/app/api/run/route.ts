import { NextResponse } from "next/server";
import { isSignedIn } from "@/lib/session";
import { triggerPipeline } from "@/lib/trigger";
import { parseWeights } from "@/lib/data";

export const dynamic = "force-dynamic";

export async function POST(req: Request) {
  if (!(await isSignedIn())) return NextResponse.json({ ok: false, error: "請先登入" }, { status: 401 });
  // 只接受同網域的請求（防止跨站觸發）
  const origin = req.headers.get("origin");
  if (origin && new URL(origin).host !== new URL(req.url).host) {
    return NextResponse.json({ ok: false, error: "來源不符" }, { status: 403 });
  }
  // 選拔條件（第 4 頁設定）：沒帶就用預設值
  let body: Record<string, unknown> = {};
  try { body = await req.json(); } catch { /* 沒有 body */ }
  const w = parseWeights((k) => (body[k] === undefined || body[k] === null ? null : String(body[k])));
  const r = await triggerPipeline(null, w);
  return NextResponse.json(r, { status: r.ok ? 200 : 409 });
}
