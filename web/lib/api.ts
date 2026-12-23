import "server-only";
import { NextResponse } from "next/server";
import { getProject, type Project } from "./projects";
import { isSignedIn } from "./session";

export const fail = (error: string, status = 400) => NextResponse.json({ ok: false, error }, { status });

/** 專案 API 共用檢查：已登入、同網域、專案存在 */
export async function guardProject(req: Request, params: Promise<{ id: string }>): Promise<Project | NextResponse> {
  if (!(await isSignedIn())) return fail("請先登入", 401);
  const origin = req.headers.get("origin");
  if (origin && new URL(origin).host !== (req.headers.get("host") || new URL(req.url).host)) return fail("來源不符", 403);
  return (await getProject((await params).id)) ?? fail("找不到這個專案", 404);
}
