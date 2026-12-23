# Supabase 育種資料庫（breeding schema）

放在既有 Supabase 專案「Crop advisor platform」裡的獨立 schema `breeding`，**不更動** `public`、`herbkg`、`ciaoxy_cms` 等既有資料表。
示範資料為**美國玉米 Genomes to Fields（G2F）公開資料**。

## 檔案

| 檔案 | 用途 |
|---|---|
| `migrations/20261220000000_breeding_schema.sql` | 建立 24 張資料表、2 個檢視表、RLS 規則與 Storage bucket `breeding-genotypes` |
| `migrations/20261220000100_breeding_admin_ingest_token.sql` | 匯入用一次性權杖表（不對外開放） |
| `migrations/20261223000000_projects.sql` | 多專案：`project`、`project_dataset`、`project_result`、`pipeline_run.project_id`、bucket `breeding-projects`（**要在部署新版網頁與雲端流程之前套用**） |
| `functions/breeding-ingest/index.ts` | 一次性匯入端點（目前線上版本已停用，回傳 410） |
| `../scripts/load_g2f_demo.py` | 把原型資料（breeding.db、results/）與高密度基因型送進資料庫 |

## 資料表一覽（2026-12-20 匯入後筆數）

| 類別 | 資料表 | 筆數 | 對應 input_template / BrAPI v2 |
|---|---|---|---|
| 種原 | `germplasm` | 3,442（自交系 1,022＋雜交種 2,420） | germplasm.csv / Germplasm |
| 試驗 | `location`、`study` | 35、96 | trials.csv / Location、Study |
| 性狀 | `observation_variable` | 10 | traits.csv / ObservationVariable |
| 小區 | `observation_unit` | 63,189 | plot_observations.csv / ObservationUnit |
| 表型觀測 | `observation` | 561,070 | plot_observations.csv / Observation |
| 表型體學 | `phenomics_observation` | 0（G2F 無影像資料） | phenomics.csv |
| 環境 | `env_covariate`、`soil`、`weather_daily` | 54,096、69、0 | weather_daily.csv、soil.csv |
| 基因型 | `marker`、`genotype_file` | 22,359、3 | marker_map.csv、genotype_matrix.csv（實體檔在 Storage） |
| 育種目標 | `breeding_target` | 1 | target.json |
| 分析結果 | `analysis_run`、`model_cv_result`、`germplasm_blue`、`study_heritability`、`gwas_region`、`tester_effect`、`prediction` | 5、40、16,843、621、347、7、43,272 | results/ |
| 排名 | `ranking_line`、`ranking_hybrid`、`ranking_combo` | 995、2,306、2,300 | results/ranking_*.csv |

檢視表：`v_plot_observations`（小區寬表）、`v_untested_combos`（從未配過的新組合排名）。

## Storage 檔案（bucket：`breeding-genotypes`，私有）

| 路徑 | 內容 |
|---|---|
| `g2f/inbreds_hd_pruned50kb.csv.gz` | 1,008 個自交系 × 22,359 標記（LD 修剪） |
| `g2f/hybrids_hd_pruned50kb.csv.gz` | 2,404 個雜交種合成基因型 × 22,359 標記（預測模型用） |
| `g2f/inbreds_hd_qc_full.npz` | 1,008 個自交系 × 309,169 標記（QC 後全部，GWAS 用） |

## 存取權限

- 所有表都開啟 RLS（Row Level Security，資料列層級安全）。
- 登入使用者（`authenticated`）只能讀；匿名（`anon`）沒有任何權限；寫入只能由後端（`service_role`）。
- `breeding` 尚未加入 API 的 Exposed schemas，所以目前前端（例如 Vercel）還讀不到；要串接時到 Supabase 後台 Settings → API → Exposed schemas 加入 `breeding`。
