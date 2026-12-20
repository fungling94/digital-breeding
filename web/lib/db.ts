import "server-only";
import postgres from "postgres";
import { SUPABASE } from "./config";
import { secrets } from "./gcp";

// 經 Supabase 連線池（Supavisor，transaction 模式，port 6543）連線，適合 Vercel 這種短命的伺服器函式。
// 帳號 breeding_runner 只能讀 breeding schema、寫入 pipeline_run 與結果表，碰不到 public 等其他 schema。
let sqlPromise: Promise<postgres.Sql> | null = null;

async function connect(): Promise<postgres.Sql> {
  const password = await secrets.dbPassword();
  let lastErr: unknown;
  for (const host of SUPABASE.poolerHosts) {
    const sql = postgres({
      host,
      port: SUPABASE.poolerPort,
      database: "postgres",
      username: `${SUPABASE.dbUser}.${SUPABASE.ref}`,
      password,
      ssl: SUPABASE.ssl === "disable" ? false : "require",
      prepare: false,
      max: 3,
      idle_timeout: 20,
      connect_timeout: 15,
    });
    try {
      await sql`select 1`;
      return sql;
    } catch (e) {
      lastErr = e;
      await sql.end({ timeout: 1 }).catch(() => {});
    }
  }
  throw lastErr;
}

export async function db(): Promise<postgres.Sql> {
  if (!sqlPromise) {
    sqlPromise = connect().catch((e) => {
      sqlPromise = null;
      throw e;
    });
  }
  return sqlPromise;
}
