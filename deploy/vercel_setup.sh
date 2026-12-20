#!/bin/bash
# =====================================================================
# 數位育種網頁（Vercel）：Google Cloud 一次性設定（在 Google Cloud Shell 執行）
#
# 會做的事：
#   1. 建立「工作負載身分聯盟」vercel-pool，只信任你的 Vercel 團隊裡的指定專案
#      → Vercel 網頁不用存任何金鑰，執行時以短效憑證登入 Google Cloud
#   2. 建立服務帳戶 vercel-web，權限只有：
#        讀 4 個密鑰（資料庫密碼、Supabase 金鑰、網頁存取密碼、登入簽章金鑰）
#        執行 Cloud Run Job breeding-pipeline（可覆寫 RUN_ID 環境變數）
#   3. 產生網頁存取密碼與登入簽章金鑰，存進 Secret Manager
#      → 存取密碼只在最後顯示一次，請自己記下來（不要貼到聊天）
#
# 執行前需要：已執行過 deploy/gcp_setup.sh，且已建立 Vercel 專案。
# 可以重複執行；已存在的東西會略過。要重設存取密碼：RESET_PASSWORD=1 bash vercel_setup.sh
# =====================================================================
set -euo pipefail
PROJECT_ID="digital-breeding-518303"
REGION="asia-east1"
JOB="breeding-pipeline"
POOL="vercel-pool"
PROVIDER="vercel"
SA_NAME="vercel-web"

read -r -p "請輸入 Vercel 團隊代號（Vercel 網址 vercel.com/ 後面那一段，例：fungling94s-projects）: " TEAM
read -r -p "請輸入 Vercel 專案名稱（直接按 Enter = digital-breeding）: " PROJ
PROJ="${PROJ:-digital-breeding}"
[[ "$TEAM" =~ ^[a-z0-9-]+$ ]] || { echo "團隊代號格式不對（只能有小寫英文、數字、-）"; exit 1; }
[[ "$PROJ" =~ ^[a-z0-9._-]+$ ]] || { echo "專案名稱格式不對"; exit 1; }

gcloud config set project "$PROJECT_ID" >/dev/null
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
SA="$SA_NAME@$PROJECT_ID.iam.gserviceaccount.com"
echo "▶ 專案：$PROJECT_ID（編號 $PROJECT_NUMBER）；Vercel：$TEAM / $PROJ"

echo "▶ 1/4 啟用 API"
gcloud services enable iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com \
  secretmanager.googleapis.com run.googleapis.com

echo "▶ 2/4 建立工作負載身分聯盟（只信任 Vercel 團隊 $TEAM 的專案 $PROJ）"
gcloud iam workload-identity-pools describe "$POOL" --location=global >/dev/null 2>&1 || \
  gcloud iam workload-identity-pools create "$POOL" --location=global --display-name="Vercel"
MAPPING="google.subject=assertion.sub,attribute.owner=assertion.owner,attribute.project=assertion.project,attribute.environment=assertion.environment"
CONDITION="assertion.owner=='$TEAM' && assertion.project=='$PROJ'"
if gcloud iam workload-identity-pools providers describe "$PROVIDER" --location=global --workload-identity-pool="$POOL" >/dev/null 2>&1; then
  gcloud iam workload-identity-pools providers update-oidc "$PROVIDER" --location=global --workload-identity-pool="$POOL" \
    --issuer-uri="https://oidc.vercel.com/$TEAM" --attribute-mapping="$MAPPING" --attribute-condition="$CONDITION" >/dev/null
else
  # 不指定 allowed-audiences ＝ 使用 Google 預設 audience；網頁程式會以同一個 audience 向 Vercel 要權杖
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" --location=global --workload-identity-pool="$POOL" \
    --display-name="Vercel" --issuer-uri="https://oidc.vercel.com/$TEAM" \
    --attribute-mapping="$MAPPING" --attribute-condition="$CONDITION"
fi

echo "▶ 3/4 建立服務帳戶 $SA_NAME 並設定最小權限"
gcloud iam service-accounts describe "$SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create "$SA_NAME" --display-name="數位育種網頁（Vercel）"
sleep 10
gcloud iam service-accounts add-iam-policy-binding "$SA" --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL/attribute.project/$PROJ" >/dev/null
gcloud run jobs add-iam-policy-binding "$JOB" --region="$REGION" \
  --member="serviceAccount:$SA" --role=roles/run.jobsExecutorWithOverrides >/dev/null

echo "▶ 4/4 網頁密鑰"
NEW_PASSWORD=""
if ! gcloud secrets describe web-session-key >/dev/null 2>&1; then
  openssl rand -base64 48 | tr -d '\n' | gcloud secrets create web-session-key --replication-policy=automatic --data-file=- >/dev/null
fi
if ! gcloud secrets describe web-access-password >/dev/null 2>&1; then
  NEW_PASSWORD=$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 16)
  printf '%s' "$NEW_PASSWORD" | gcloud secrets create web-access-password --replication-policy=automatic --data-file=- >/dev/null
elif [ "${RESET_PASSWORD:-0}" = "1" ]; then
  NEW_PASSWORD=$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 16)
  printf '%s' "$NEW_PASSWORD" | gcloud secrets versions add web-access-password --data-file=- >/dev/null
fi
for S in supabase-db-password supabase-secret-key web-access-password web-session-key; do
  gcloud secrets add-iam-policy-binding "$S" --member="serviceAccount:$SA" \
    --role=roles/secretmanager.secretAccessor >/dev/null
done

echo
echo "================================================================"
echo "✅ 完成。Vercel 不需要設定任何環境變數。"
if [ -n "$NEW_PASSWORD" ]; then
  echo
  echo "   網頁存取密碼（只顯示這一次，請記在密碼管理器或紙上，不要貼到聊天）："
  echo
  echo "        $NEW_PASSWORD"
  echo
  echo "   忘記時可重設：RESET_PASSWORD=1 bash vercel_setup.sh"
else
  echo "   網頁存取密碼沿用先前設定（忘記時可用 RESET_PASSWORD=1 重設）。"
fi
echo "================================================================"
