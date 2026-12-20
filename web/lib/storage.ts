import "server-only";
import { SUPABASE } from "./config";
import { secrets } from "./gcp";

/** 為 breeding-reports 內的檔案產生 10 分鐘有效的下載連結（金鑰只在伺服器端使用） */
export async function signedReportUrl(path: string, downloadName?: string): Promise<string> {
  const key = await secrets.supabaseKey();
  const headers: Record<string, string> = { apikey: key, "Content-Type": "application/json" };
  if (!key.startsWith("sb_")) headers.Authorization = `Bearer ${key}`; // 舊版 service_role JWT
  const res = await fetch(
    `${SUPABASE.url}/storage/v1/object/sign/${SUPABASE.reportBucket}/${path.split("/").map(encodeURIComponent).join("/")}`,
    { method: "POST", headers, body: JSON.stringify({ expiresIn: 600 }), cache: "no-store" },
  );
  if (!res.ok) throw new Error(`Storage ${res.status}: ${(await res.text()).slice(0, 200)}`);
  const { signedURL } = (await res.json()) as { signedURL: string };
  const url = new URL(`${SUPABASE.url}/storage/v1${signedURL}`);
  if (downloadName) url.searchParams.set("download", downloadName);
  return url.toString();
}
