import "server-only";
import { createHmac, timingSafeEqual } from "node:crypto";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { secrets } from "./gcp";

// 示範階段：單一存取密碼（由 Google Cloud Shell 設定腳本產生、存在 Secret Manager）。
// 登入後發一個 HMAC 簽章的 cookie，有效 7 天。正式上線時改為每家公司各自帳號。
export const COOKIE = "db_session";
const MAX_AGE = 7 * 24 * 3600;

function sign(payload: string, key: string) {
  return createHmac("sha256", key).update(payload).digest("base64url");
}

export async function checkPassword(input: string): Promise<boolean> {
  const real = await secrets.accessPassword();
  const a = Buffer.from(createHmac("sha256", "cmp").update(input).digest());
  const b = Buffer.from(createHmac("sha256", "cmp").update(real).digest());
  return timingSafeEqual(a, b);
}

export async function makeSessionCookie(): Promise<{ name: string; value: string; maxAge: number }> {
  const exp = Math.floor(Date.now() / 1000) + MAX_AGE;
  const payload = `v1.${exp}`;
  return { name: COOKIE, value: `${payload}.${sign(payload, await secrets.sessionKey())}`, maxAge: MAX_AGE };
}

export async function isSignedIn(): Promise<boolean> {
  const v = (await cookies()).get(COOKIE)?.value;
  if (!v) return false;
  const parts = v.split(".");
  if (parts.length !== 3) return false;
  const [ver, exp, sig] = parts;
  if (ver !== "v1" || Number(exp) < Date.now() / 1000) return false;
  const expect = sign(`${ver}.${exp}`, await secrets.sessionKey());
  const a = Buffer.from(sig), b = Buffer.from(expect);
  return a.length === b.length && timingSafeEqual(a, b);
}

export async function requireSignIn() {
  let ok = false, configError = false;
  try {
    ok = await isSignedIn();
  } catch (e) {
    console.error("session check failed", e);
    configError = true;
  }
  if (configError) redirect("/login?e=config");
  if (!ok) redirect("/login");
}
