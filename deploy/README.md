# 在 Google Cloud 執行預測流程（Cloud Run Jobs）

> 示範資料為**美國玉米 Genomes to Fields（G2F）公開資料**。

## 架構

```
Supabase（Crop advisor platform，schema breeding）
  ├─ Postgres：表型、試驗、環境共變量、種原 ──┐
  └─ Storage breeding-genotypes：高密度基因型 ──┤
                                              ▼
Google Cloud Run Job「breeding-pipeline」（asia-east1 台灣，4 vCPU／16 GiB）
  fetch → s2 品管/BLUE → s3 GWAS → s4 基因組預測 → s5 G×E → s6 排名 → s7 圖 → PDF 報告
                                              │
                                              ▼
Supabase
  ├─ breeding.pipeline_run：每次執行狀態（running／succeeded／failed）與報告位置
  ├─ breeding.analysis_run 與各結果表（run_id = <執行編號>_blue／_gwas／_gp／_gxe／_rank）
  └─ Storage breeding-reports：<執行編號>/report.pdf、figs/*.png
```

Vercel 前端不跑模型，只讀 Supabase 的結果與報告。

## 程式位置

| 檔案 | 用途 |
|---|---|
| `src/cloud/run_pipeline.py` | 容器進入點：依序執行各步驟並更新 `pipeline_run` |
| `src/cloud/fetch_supabase.py` | 從 Supabase 讀資料、以親本基因型合成雜交種基因型（取代 s1、s1b） |
| `src/cloud/report_pdf.py` | 產生 PDF 報告（HTML 排版後以 WeasyPrint 輸出：表格文字可選取複製、圖為向量 SVG） |
| `src/cloud/publish_supabase.py` | 結果寫回資料表、報告上傳 Storage；只保留最近 3 次執行 |
| `src/cloud/supa.py` | Supabase 連線（Postgres 連線池＋Storage API） |
| `Dockerfile`、`requirements-cloud.txt` | 容器映像 |
| `.github/workflows/cloud-run.yml` | 推到 main 時自動建置與部署；手動觸發可順便執行一次 |
| `deploy/gcp_setup.sh` | Google Cloud 一次性設定腳本（在 Cloud Shell 執行） |
| `deploy/vercel_setup.sh` | 讓 Vercel 網頁以 OIDC 存取 Google Cloud 的一次性設定腳本 |
| `supabase/migrations/20261220010000_cloud_runner.sql` | 新增 `pipeline_run`、`genotype_sample`、專用帳號 `breeding_runner`、bucket `breeding-reports` |

## 一次性設定

1. 開啟 [Google Cloud Shell](https://shell.cloud.google.com/?show=terminal)（瀏覽器裡的終端機，不用安裝任何東西）。
2. 把 `deploy/gcp_setup.sh` 的內容貼上執行。過程中會請你貼上 Supabase 的 secret 金鑰（畫面不顯示）。
3. 最後印出的 `PROJECT_NUMBER` 與 `DB_VERIFIER` 兩行貼回聊天：前者填進 workflow，後者設定 `breeding_runner` 的密碼（只是雜湊值，無法反推密碼）。

## 執行方式

- **手動**：GitHub → Actions →「Cloud Run 預測流程」→ Run workflow；或 Google Cloud 主控台 → Cloud Run → 工作 → breeding-pipeline → 執行。
- **由網頁觸發**：Vercel 網頁（`web/`）的「雲端執行與報告」頁按鈕。網頁先在 `breeding.pipeline_run` 新增一筆 `status='queued'`，再以服務帳戶 `vercel-web` 呼叫 Cloud Run Admin API 執行工作並覆寫環境變數 `RUN_ID`。設定見 `web/README.md` 與 `deploy/vercel_setup.sh`。

## 安全設計

- 密碼與金鑰只存在 Google Secret Manager，程式碼與 GitHub 都沒有。
- GitHub 用「工作負載身分聯盟」登入 Google Cloud，只信任 `fungling94/digital-breeding` 這個 repo，不需要金鑰檔。
- 資料庫專用帳號 `breeding_runner` 只能讀 `breeding` schema、寫入結果表，碰不到 `public` 等其他資料。

## 名詞解釋

| 名詞 | 說明 |
|---|---|
| Cloud Run Job | Google 的「跑完就關」雲端運算：有工作時才開機、按秒計費 |
| 容器映像（Docker image） | 把程式和所有套件打包成一個檔案，雲端照著它開機 |
| Artifact Registry | Google 存放容器映像的倉庫 |
| Secret Manager | Google 存放密碼、金鑰的保險箱 |
| 服務帳戶 | 給程式用的帳號，權限可以設得很小 |
| 工作負載身分聯盟 | 讓 GitHub 用短效憑證登入 Google Cloud，不必存放長期金鑰 |
| 連線池（Supavisor） | Supabase 的資料庫入口，Cloud Run 透過它連線 |
