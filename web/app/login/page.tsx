import { redirect } from "next/navigation";
import { cookies } from "next/headers";
import { checkPassword, isSignedIn, makeSessionCookie } from "@/lib/session";
import { DEMO_LABEL } from "@/lib/config";

export const dynamic = "force-dynamic";

async function login(formData: FormData) {
  "use server";
  const pw = String(formData.get("password") || "");
  let ok = false;
  try {
    ok = pw.length > 0 && (await checkPassword(pw));
  } catch (e) {
    console.error("login error", e);
    redirect("/login?e=config");
  }
  if (!ok) redirect("/login?e=1");
  const c = await makeSessionCookie();
  (await cookies()).set(c.name, c.value, { httpOnly: true, secure: true, sameSite: "lax", path: "/", maxAge: c.maxAge });
  redirect("/");
}

export default async function LoginPage({ searchParams }: { searchParams: Promise<{ e?: string }> }) {
  const { e } = await searchParams;
  if (!e) {
    let signed = false;
    try { signed = await isSignedIn(); } catch { signed = false; }
    if (signed) redirect("/");
  }
  return (
    <main>
      <form action={login} className="card login">
        <h1 style={{ fontSize: 24, fontWeight: 900 }}>數位育種平台</h1>
        <p className="mut small">{DEMO_LABEL}</p>
        <label htmlFor="pw">存取密碼</label>
        <input id="pw" name="password" type="password" autoComplete="current-password" required autoFocus />
        {e === "1" && <p className="err small">密碼不正確。</p>}
        {e === "config" && (
          <p className="err small">
            伺服器尚未完成 Google Cloud 連線設定（Vercel OIDC 或 Secret Manager）。請依 web/README.md 完成設定。
          </p>
        )}
        <button className="btn" type="submit">登入</button>
        <p className="note">示範階段使用單一存取密碼；正式上線時改為每家公司各自的帳號。</p>
      </form>
    </main>
  );
}
