# 數位育種平台網頁（Vercel）

> 示範資料為**美國玉米 Genomes to Fields（G2F）公開資料**。

給種苗公司使用的網頁：資料輸入（模板下載＋批次匯入驗證）、結果呈現（環境資料、模型準確度、GWAS、全面篩選排名、G×E 熱圖）、
啟動雲端運算與下載 PDF 報告。**網頁不跑模型**，模型在 Google Cloud Run Job `breeding-pipeline` 執行。

## 架構

```
瀏覽器 ──登入（存取密碼）──▶ Vercel（Next.js，新加坡 sin1）
                              │ Vercel OIDC 短效權杖
                              ▼
                     Google 工作負載身分聯盟 vercel-pool
                              │ 模擬服務帳戶 vercel-web（最小權限）
               ┌──────────────┼───────────────────────────┐
               ▼              ▼                           ▼
     Secret Manager       Cloud Run Admin API         （密鑰用於）
     · supabase-db-password   執行 breeding-pipeline     Supabase Postgres（breeding_runner，經連線池）
     · supabase-secret-key    並帶入 RUN_ID              Supabase Storage（breeding-reports 簽名下載連結）
     · web-access-password
     · web-session-key
```

- **Vercel 不存任何密鑰**，也不需要設定環境變數；所有設定值（GCP 專案、Supabase 專案）都是非機密，寫在 `lib/config.ts`。
- 資料庫帳號 `breeding_runner` 只能讀 `breeding` schema、寫入 `pipeline_run` 與結果表，碰不到 `public` 等其他 schema；
  因為直接連 Postgres，**不需要**把 `breeding` 加入 Supabase 的 API Exposed schemas。
- 觸發流程：網頁先在 `breeding.pipeline_run` 新增 `status='queued'`，再呼叫 Cloud Run Admin API；容器啟動後改為 running → succeeded／failed。
  已有流程在排隊或執行中時不能再按（避免重複計費）。

## 頁面

| 路徑 | 內容 |
|---|---|
| `/projects` | 登入後首頁：專案清單、開新專案（數量不限） |
| `/projects/<id>` | 上傳本專案資料：瀏覽器檢核後直接傳到 Storage，不經過 Vercel |
| `/projects/<id>/analysis` | 設定各性狀的選拔權重、啟動本專案分析、執行紀錄 |
| `/projects/<id>/results` | 本專案的排名、預測準確度、GWAS、建議雜交組合與下載 |
| `/` | 總覽：資料庫內容、作業流程、資料來源 |
| `/data` | 輸入模板下載、批次匯入驗證（只在瀏覽器內檢核，不上傳） |
| `/environment` | 各試驗環境之氣象、土壤、生育期環境共變量與產量遺傳力 |
| `/model` | 基因組預測與 G×E 交叉驗證準確度（Pearson r）、GWAS 關鍵區段 |
| `/screening` | 雜交種／自交系／全部組合排名、篩選、CSV 下載、G×E 熱圖 |
| `/reports` | 啟動雲端執行、執行紀錄、PDF 報告與圖下載 |

各頁上方「分析結果版本」可切換：每次成功的雲端執行（保留最近 3 次），或原型匯入的 G2F 示範結果。

其餘頁面（`/`、`/data`…`/reports`）是玉米 G2F 示範專案，與使用者自建專案分開。

### 專案之間如何隔離

- 每個專案的原始檔與結果檔放在私有 bucket `breeding-projects/<project_id>/`，不寫進 G2F 用的共用資料表，所以不同專案用相同的品系代號也不會混在一起。
- `pipeline_run.project_id` 決定雲端流程讀哪個專案（null＝G2F）；`project_result` 以複合外鍵確保結果屬於同一專案。
- 同一專案一次只跑一個分析，不同專案可以同時跑；每個專案各自保留最近 5 次成功結果。
- 目前全站共用一組存取密碼，**知道密碼的人看得到所有專案**；這裡隔離的是資料與分析，不是使用者權限。

## 一次性設定（給第一次用 Vercel 的人）

需要動手的只有三件事，全程不需要把任何密碼貼到聊天。

### 1. 在 GitHub 合併 PR
打開 PR 頁面 → 按綠色「Merge pull request」→「Confirm merge」。

### 2. 建立 Vercel 帳號並匯入 repo（約 5 分鐘）
1. 打開 <https://vercel.com/signup>，方案選 **Hobby**（免費），輸入名字，按 **Continue with GitHub** 並授權。
2. 進到 Vercel 首頁後，按右上 **Add New… → Project**。
3. 在「Import Git Repository」找 `digital-breeding`。如果沒看到（因為是私有 repo）：按 **Adjust GitHub App Permissions**
   → 選 **Only select repositories** → 勾 `fungling94/digital-breeding` → Save，回到 Vercel 就會出現。
4. 按 `digital-breeding` 旁的 **Import**，在設定畫面：
   - **Project Name**：保持 `digital-breeding`（後面的 Google 設定會用到這個名稱）
   - **Root Directory**：按 **Edit** → 選 `web` → Continue
   - 其他（Framework 會自動顯示 Next.js、Environment Variables）**都不用改**
5. 按 **Deploy**，約 1–2 分鐘後出現網址（例：`digital-breeding-xxxx.vercel.app`）。這時打開會看到登入頁，還不能登入是正常的。
6. 記下**團隊代號**：Vercel 網址列 `vercel.com/` 後面的那一段（例：`fungling94s-projects`）。

### 3. 在 Google Cloud Shell 執行設定腳本（約 3 分鐘）
1. 打開 [Google Cloud Shell](https://shell.cloud.google.com/?show=terminal)。
2. 在 GitHub 打開 `deploy/vercel_setup.sh` → 按 **Raw** → 全選複製。
3. 在 Cloud Shell 輸入 `cat > vercel_setup.sh` 按 Enter，貼上剛剛複製的內容，再按 **Ctrl＋D**。
4. 輸入 `bash vercel_setup.sh` 按 Enter，依提示輸入團隊代號、專案名稱（直接 Enter 用預設值）。
5. 最後會顯示一組**網頁存取密碼**（只顯示一次）。請記在密碼管理器或紙上，**不要貼到聊天**。

完成後打開 Vercel 網址，輸入存取密碼即可使用；不需要重新部署。之後每次合併到 `main`，Vercel 會自動更新網頁。

## 本機開發

```bash
cd web && npm install
# 本機沒有 Vercel OIDC，可用環境變數代替 Secret Manager（只限本機，勿提交）
export SECRET__supabase_db_password=... SECRET__supabase_secret_key=... SECRET__web_access_password=... SECRET__web_session_key=...
npm run dev
```

## 名詞解釋

| 名詞 | 說明 |
|---|---|
| Vercel | 放網頁的雲端服務；把 GitHub repo 連上後，每次更新程式就自動上線 |
| OIDC／工作負載身分聯盟 | Vercel 每次執行時拿到一張由 Vercel 簽發、兩小時內有效的「身分證」，Google 驗證後發短效通行證；因此不必在 Vercel 存長期金鑰 |
| Secret Manager | Google 的密碼保險箱 |
| 服務帳戶 vercel-web | 給網頁用的 Google 帳號，只能讀 4 個密鑰、啟動預測流程 |
| 簽名下載連結 | Supabase Storage 的私有檔案，由伺服器產生 10 分鐘有效的下載網址 |
