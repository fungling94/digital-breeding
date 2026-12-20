// 一次性的資料匯入端點：把 G2F 示範資料批次寫入 breeding schema，並把基因型矩陣上傳到 Storage。
// 驗證方式：請求標頭 x-ingest-token 必須等於 breeding_admin.ingest_token 中尚未過期的權杖。
// 匯入完成後刪除權杖，端點即無法再寫入。
import postgres from "npm:postgres@3.4.5";
import { createClient } from "npm:@supabase/supabase-js@2";

const sql = postgres(Deno.env.get("SUPABASE_DB_URL")!, { max: 1, prepare: false });
const storage = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!).storage;

// 可寫入的表（白名單）
const TABLES = new Set([
  "data_source", "germplasm", "location", "study", "observation_variable", "observation_unit",
  "env_covariate", "soil", "marker", "genotype_file", "breeding_target", "analysis_run",
  "model_cv_result", "germplasm_blue", "study_heritability", "gwas_region", "tester_effect",
  "prediction", "ranking_line", "ranking_hybrid", "ranking_combo",
]);

async function authorized(req: Request): Promise<boolean> {
  const token = req.headers.get("x-ingest-token");
  if (!token) return false;
  const r = await sql`select 1 from breeding_admin.ingest_token where token = ${token} and expires_at > now()`;
  return r.length > 0;
}

Deno.serve(async (req) => {
  try {
    if (req.method !== "POST" || !(await authorized(req))) return new Response("forbidden", { status: 403 });
    const url = new URL(req.url);
    const mode = url.searchParams.get("mode");

    if (mode === "storage") {
      const path = url.searchParams.get("path")!;
      const body = new Uint8Array(await req.arrayBuffer());
      const { error } = await storage.from("breeding-genotypes").upload(path, body, {
        upsert: true, contentType: req.headers.get("content-type") ?? "application/octet-stream",
      });
      if (error) return new Response(error.message, { status: 500 });
      return Response.json({ ok: true, path, bytes: body.length });
    }

    const { table, rows } = await req.json();
    const payload = JSON.stringify(rows);
    let n;
    if (table === "observation") {
      // rows: [{plot_id, variable_id, value}]
      n = await sql`
        insert into breeding.observation (observation_unit_db_id, variable_id, value)
        select u.observation_unit_db_id, r.variable_id, r.value
        from jsonb_to_recordset(${payload}::text::jsonb) as r(plot_id text, variable_id text, value real)
        join breeding.observation_unit u on u.plot_id = r.plot_id
        on conflict do nothing`;
    } else if (TABLES.has(table)) {
      const cols = Object.keys(rows[0]);
      if (!cols.every((c) => /^[a-z_0-9]+$/.test(c))) return new Response("bad column", { status: 400 });
      const list = cols.map((c) => `"${c}"`).join(", ");
      n = await sql.unsafe(
        `insert into breeding."${table}" (${list})
         select ${list} from jsonb_populate_recordset(null::breeding."${table}", $1::text::jsonb)
         on conflict do nothing`, [payload]);
    } else {
      return new Response("unknown table", { status: 400 });
    }
    return Response.json({ ok: true, table, inserted: n.count });
  } catch (e) {
    return new Response(String(e), { status: 500 });
  }
});
