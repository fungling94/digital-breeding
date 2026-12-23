import "server-only";
import { SUPABASE } from "./config";
import { secrets } from "./gcp";

const enc = (path: string) => path.split("/").map(encodeURIComponent).join("/");

async function storageFetch(method: string, path: string, body?: unknown): Promise<Response> {
  const key = await secrets.supabaseKey();
  // 與雲端流程（src/cloud/supa.py）相同：apikey 與 Authorization 都帶，私有 bucket 才不會被當成匿名請求
  return fetch(`${SUPABASE.url}/storage/v1/${path}`, {
    method,
    headers: { apikey: key, Authorization: `Bearer ${key}`, ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store",
  });
}

async function ok(res: Response) {
  if (!res.ok) throw new Error(`Storage ${res.status}: ${(await res.text()).slice(0, 200)}`);
  return res.json();
}

/** 產生 10 分鐘有效的下載連結（金鑰只在伺服器端使用） */
async function signedUrl(bucket: string, path: string, downloadName?: string): Promise<string> {
  const { signedURL } = (await ok(await storageFetch("POST", `object/sign/${bucket}/${enc(path)}`, { expiresIn: 600 }))) as { signedURL: string };
  const url = new URL(`${SUPABASE.url}/storage/v1${signedURL}`);
  if (downloadName) url.searchParams.set("download", downloadName);
  return url.toString();
}
export const signedReportUrl = (path: string, downloadName?: string) => signedUrl(SUPABASE.reportBucket, path, downloadName);
export const signedProjectUrl = (path: string, downloadName?: string) => signedUrl(SUPABASE.projectBucket, path, downloadName);

/** 產生一次性的上傳連結：瀏覽器直接把檔案送到 Storage，不經過 Vercel（Vercel 單次請求上限 4.5 MB） */
export async function signedUploadUrl(path: string): Promise<string> {
  const { url } = (await ok(await storageFetch("POST", `object/upload/sign/${SUPABASE.projectBucket}/${enc(path)}`, {}))) as { url: string };
  return `${SUPABASE.url}/storage/v1${url}`;
}

/** 專案檔案是否已存在 */
export async function projectObjectExists(path: string): Promise<boolean> {
  return (await storageFetch("GET", `object/info/${SUPABASE.projectBucket}/${enc(path)}`)).ok;
}

export async function removeProjectObjects(paths: string[]) {
  if (paths.length) await ok(await storageFetch("DELETE", `object/${SUPABASE.projectBucket}`, { prefixes: paths }));
}
