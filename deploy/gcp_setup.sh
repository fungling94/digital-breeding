#!/bin/bash
# =====================================================================
# 數位育種預測流程：Google Cloud 一次性設定（在 Google Cloud Shell 執行）
#
# 會做的事：
#   1. 啟用需要的 API（Cloud Run、Artifact Registry、Secret Manager、IAM）
#   2. 建立容器映像倉庫 breeding（asia-east1 台灣）
#   3. 建立兩個服務帳戶：
#        breeding-pipeline  ＝ 跑模型的身分，只能讀兩個密鑰
#        github-deployer    ＝ GitHub 自動部署用的身分
#   4. 建立「工作負載身分聯盟」，只信任 GitHub repo fungling94/digital-breeding，
#      讓 GitHub Actions 不需要任何金鑰檔就能部署
#   5. 密鑰存進 Secret Manager（不會顯示在畫面上，也不用貼到聊天）：
#        supabase-secret-key    ＝ 你貼上的 Supabase secret 金鑰（只用來讀寫 Storage 檔案）
#        supabase-db-password   ＝ 腳本自動產生的資料庫密碼（專用帳號 breeding_runner）
#   6. 最後印出兩行「不是密碼」的設定值，請貼回聊天
#
# 可以重複執行；已存在的東西會略過。
# =====================================================================
set -euo pipefail
PROJECT_ID="digital-breeding-518303"
REGION="asia-east1"
REPO="fungling94/digital-breeding"

gcloud config set project "$PROJECT_ID" >/dev/null
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
echo "▶ 專案：$PROJECT_ID（編號 $PROJECT_NUMBER）"

echo "▶ 1/6 啟用 API（第一次約 1–2 分鐘）"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com \
  iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com logging.googleapis.com

echo "▶ 2/6 建立容器映像倉庫"
gcloud artifacts repositories describe breeding --location="$REGION" >/dev/null 2>&1 || \
  gcloud artifacts repositories create breeding --repository-format=docker --location="$REGION" \
    --description="數位育種預測流程容器映像"
# 只保留最新 5 個映像，避免儲存費用累積
cat > /tmp/ar-cleanup.json <<'JSON'
[{"name":"keep-recent","action":{"type":"Keep"},"mostRecentVersions":{"keepCount":5}},
 {"name":"delete-old","action":{"type":"Delete"},"condition":{"tagState":"any","olderThan":"1d"}}]
JSON
gcloud artifacts repositories set-cleanup-policies breeding --location="$REGION" \
  --policy=/tmp/ar-cleanup.json --no-dry-run >/dev/null

echo "▶ 3/6 建立服務帳戶"
RUN_SA="breeding-pipeline@$PROJECT_ID.iam.gserviceaccount.com"
DEP_SA="github-deployer@$PROJECT_ID.iam.gserviceaccount.com"
gcloud iam service-accounts describe "$RUN_SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create breeding-pipeline --display-name="育種預測流程（Cloud Run Job 執行身分）"
gcloud iam service-accounts describe "$DEP_SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create github-deployer --display-name="GitHub Actions 部署身分"
sleep 10  # 新帳戶需要幾秒才生效
for ROLE in roles/run.developer roles/logging.viewer; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$DEP_SA" --role="$ROLE" \
    --condition=None >/dev/null
done
gcloud artifacts repositories add-iam-policy-binding breeding --location="$REGION" \
  --member="serviceAccount:$DEP_SA" --role=roles/artifactregistry.writer >/dev/null
gcloud iam service-accounts add-iam-policy-binding "$RUN_SA" \
  --member="serviceAccount:$DEP_SA" --role=roles/iam.serviceAccountUser >/dev/null

echo "▶ 4/6 設定 GitHub 免金鑰登入（只信任 $REPO）"
gcloud iam workload-identity-pools describe github-pool --location=global >/dev/null 2>&1 || \
  gcloud iam workload-identity-pools create github-pool --location=global --display-name="GitHub Actions"
gcloud iam workload-identity-pools providers describe github --location=global \
  --workload-identity-pool=github-pool >/dev/null 2>&1 || \
  gcloud iam workload-identity-pools providers create-oidc github --location=global \
    --workload-identity-pool=github-pool --display-name="GitHub" \
    --issuer-uri="https://token.actions.githubusercontent.com" \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository" \
    --attribute-condition="assertion.repository=='$REPO'"
gcloud iam service-accounts add-iam-policy-binding "$DEP_SA" --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github-pool/attribute.repository/$REPO" \
  >/dev/null

echo "▶ 5/6 把密鑰存進 Secret Manager"
if ! gcloud secrets describe supabase-secret-key >/dev/null 2>&1; then
  echo
  echo "請到 Supabase → Crop advisor platform → Project Settings → API Keys，"
  echo "複製「Secret keys」那一把（sb_secret_ 開頭；若只有舊版就複製 service_role）。"
  read -rsp "在這裡貼上後按 Enter（畫面不會顯示）： " SB_KEY; echo
  [ -n "$SB_KEY" ] || { echo "沒有收到金鑰，請重新執行"; exit 1; }
  printf %s "$SB_KEY" | gcloud secrets create supabase-secret-key --replication-policy=automatic --data-file=-
  unset SB_KEY
fi
VERIFIER_FILE=$HOME/.breeding_db_verifier
if ! gcloud secrets describe supabase-db-password >/dev/null 2>&1; then
  # 產生隨機密碼 → 直接存進 Secret Manager；畫面只印 SCRAM 雜湊值（無法反推密碼）
  PW=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
  printf %s "$PW" | gcloud secrets create supabase-db-password --replication-policy=automatic --data-file=-
  printf %s "$PW" | python3 -c "
import sys, os, hashlib, hmac, base64
pw = sys.stdin.read().encode(); salt = os.urandom(16); it = 4096
salted = hashlib.pbkdf2_hmac('sha256', pw, salt, it)
ck = hmac.new(salted, b'Client Key', 'sha256').digest(); sk = hmac.new(salted, b'Server Key', 'sha256').digest()
b = lambda x: base64.b64encode(x).decode()
print(f'SCRAM-SHA-256\${it}:{b(salt)}\${b(hashlib.sha256(ck).digest())}:{b(sk)}')" > "$VERIFIER_FILE"
  unset PW
fi
for S in supabase-secret-key supabase-db-password; do
  gcloud secrets add-iam-policy-binding "$S" --member="serviceAccount:$RUN_SA" \
    --role=roles/secretmanager.secretAccessor >/dev/null
done

echo "▶ 6/6 完成！"
echo
echo "================ 請把下面兩行複製、貼回聊天（不是密碼，可以安全分享） ================"
echo "PROJECT_NUMBER=$PROJECT_NUMBER"
if [ -f "$VERIFIER_FILE" ]; then echo "DB_VERIFIER=$(cat "$VERIFIER_FILE")"
else echo "DB_VERIFIER=（已設定過，不需要）"; fi
echo "======================================================================================="
