// 非機密設定。全部可用 Vercel 環境變數覆寫，但預設值已對應本專案，不設也能運作。
// 密碼與金鑰一律不放這裡：網頁執行時以 Vercel OIDC 換取 Google 短效憑證，再從 Secret Manager 讀取。
const env = (k: string, d: string) => process.env[k] || d;

export const GCP = {
  projectId: env("GCP_PROJECT_ID", "digital-breeding-518303"),
  projectNumber: env("GCP_PROJECT_NUMBER", "55939024986"),
  region: env("GCP_REGION", "asia-east1"),
  job: env("CLOUD_RUN_JOB", "breeding-pipeline"),
  poolId: env("GCP_WORKLOAD_IDENTITY_POOL_ID", "vercel-pool"),
  providerId: env("GCP_WORKLOAD_IDENTITY_POOL_PROVIDER_ID", "vercel"),
  serviceAccount: env("GCP_SERVICE_ACCOUNT_EMAIL", "vercel-web@digital-breeding-518303.iam.gserviceaccount.com"),
};

export const SECRETS = {
  dbPassword: env("SECRET_DB_PASSWORD", "supabase-db-password"),
  supabaseKey: env("SECRET_SUPABASE_KEY", "supabase-secret-key"),
  accessPassword: env("SECRET_ACCESS_PASSWORD", "web-access-password"),
  sessionKey: env("SECRET_SESSION_KEY", "web-session-key"),
};

export const SUPABASE = {
  url: env("SUPABASE_URL", "https://icgvetfwqquehztmlodw.supabase.co").replace(/\/$/, ""),
  ref: env("SUPABASE_REF", "icgvetfwqquehztmlodw"),
  dbUser: env("SUPABASE_DB_USER", "breeding_runner"),
  poolerHosts: env("SUPABASE_POOLER_HOSTS", "aws-1-ap-southeast-1.pooler.supabase.com,aws-0-ap-southeast-1.pooler.supabase.com").split(","),
  poolerPort: Number(env("SUPABASE_POOLER_PORT", "6543")),
  ssl: env("SUPABASE_DB_SSL", "require"),
  reportBucket: "breeding-reports",
  projectBucket: "breeding-projects",
};

export const DEMO_LABEL = "示範資料：美國玉米 Genomes to Fields（G2F）公開資料";
