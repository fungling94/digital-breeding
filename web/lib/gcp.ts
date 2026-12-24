import "server-only";
import { getVercelOidcToken } from "@vercel/oidc";
import { ExternalAccountClient, type BaseExternalAccountClient } from "google-auth-library";
import { GCP, SECRETS } from "./config";

// Vercel OIDC → Google 工作負載身分聯盟 → 模擬服務帳戶 vercel-web（只有讀密鑰與執行 Cloud Run Job 的權限）
const AUDIENCE = `https://iam.googleapis.com/projects/${GCP.projectNumber}/locations/global/workloadIdentityPools/${GCP.poolId}/providers/${GCP.providerId}`;

let client: BaseExternalAccountClient | null = null;
function authClient() {
  if (!client) {
    const c = ExternalAccountClient.fromJSON({
      type: "external_account",
      audience: AUDIENCE.replace(/^https:/, ""),
      subject_token_type: "urn:ietf:params:oauth:token-type:jwt",
      token_url: "https://sts.googleapis.com/v1/token",
      service_account_impersonation_url: `https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/${GCP.serviceAccount}:generateAccessToken`,
      subject_token_supplier: { getSubjectToken: () => getVercelOidcToken({ audience: AUDIENCE }) },
      scopes: ["https://www.googleapis.com/auth/cloud-platform"],
    });
    if (!c) throw new Error("無法建立 Google 憑證用戶端");
    client = c;
  }
  return client;
}

async function gfetch(url: string, init: RequestInit = {}) {
  const { token } = await authClient().getAccessToken();
  const res = await fetch(url, {
    ...init,
    headers: { ...(init.headers || {}), Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Google API ${res.status}: ${(await res.text()).slice(0, 300)}`);
  return res.json();
}

// ---------- Secret Manager（記憶體快取 10 分鐘） ----------
const cache = new Map<string, { v: string; t: number }>();
export async function secret(name: string): Promise<string> {
  // 本機開發可用環境變數 SECRET__<名稱> 代替（例：SECRET__web_access_password）
  const local = process.env[`SECRET__${name.replace(/-/g, "_")}`];
  if (local) return local;
  const hit = cache.get(name);
  if (hit && Date.now() - hit.t < 600_000) return hit.v;
  const j = await gfetch(
    `https://secretmanager.googleapis.com/v1/projects/${GCP.projectId}/secrets/${name}/versions/latest:access`,
  );
  const v = Buffer.from(j.payload.data, "base64").toString("utf8").trim();
  cache.set(name, { v, t: Date.now() });
  return v;
}
export const secrets = {
  dbPassword: () => secret(SECRETS.dbPassword),
  supabaseKey: () => secret(SECRETS.supabaseKey),
  accessPassword: () => secret(SECRETS.accessPassword),
  sessionKey: () => secret(SECRETS.sessionKey),
};

// ---------- Cloud Run Job ----------
/** 執行 Cloud Run Job，覆寫環境變數 RUN_ID 與 TRIGGERED_BY；回傳執行名稱（execution） */
export async function runPipelineJob(runId: string, triggeredBy: string, extraEnv: Record<string, string> = {}): Promise<string | null> {
  const op = await gfetch(
    `https://run.googleapis.com/v2/projects/${GCP.projectId}/locations/${GCP.region}/jobs/${GCP.job}:run`,
    {
      method: "POST",
      body: JSON.stringify({
        overrides: {
          containerOverrides: [{ env: [{ name: "RUN_ID", value: runId }, { name: "TRIGGERED_BY", value: triggeredBy },
            ...Object.entries(extraEnv).map(([name, value]) => ({ name, value }))] }],
        },
      }),
    },
  );
  const name: string | undefined = op?.metadata?.name;
  return name ? name.split("/").pop() || null : null;
}
