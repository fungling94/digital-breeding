# 數位育種平台原型（Digital Breeding Prototype）

> **示範資料聲明**：本 repo 中所有分析結果、圖表與平台畫面，均以**美國玉米 G2F（Genomes to Fields）公開資料**示範，並非任何種苗公司的實際資料。

## 專案目的

為種苗公司建立「數位育種」資料庫與預測平台的原型。平台整合以下四類資料：

- **基因型**：自交系高密度 SNP 標記（約 43.7 萬個）
- **表型**：籽粒產量（YLD）、株高（PH）、散粉期（DTA）等田間性狀
- **表型體學**：季中性狀，作為產量預測的輔助性狀
- **環境共變量**：各試驗地點的氣象與土壤資料

並以此完成：

1. **全基因組關聯分析（GWAS）**：找出與性狀相關的關鍵基因區段（例：開花性狀找回已知的 ZmRap2.7／Vgt1）。
2. **基因組預測（GBLUP／RKHS）**：預測未經田間測試之自交系與雜交組合的表現（新自交系產量預測準確度 Pearson r ≈ 0.42–0.47）。
3. **基因型×環境交互作用（G×E）**：預測每個組合在每個試驗地點的表現。
4. **候選排名**：排出前幾名親本與雜交組合，供育種田間試驗優先驗證。

## 目錄結構

```
digital-breeding/
├── src/              分析流程程式（Python），依步驟編號執行
│   ├── run_all.sh        一鍵執行全部步驟
│   ├── lib.py            共用函式（基因型讀取、親緣關係矩陣、GBLUP）
│   ├── bayes.py          貝氏模型（BayesA／BayesB／BayesCπ），專案分析使用
│   ├── project_analyze.py 專案分析：使用者自行上傳的資料，不限作物
│   ├── s1_ingest.py      步驟 1：資料入庫（仿 BrAPI v2 結構，存成 SQLite）
│   ├── s1b_vcf_ingest.py 步驟 1b：讀入高密度基因型（VCF）
│   ├── s2_qc.py          步驟 2：資料品管與 BLUE（最佳線性無偏估計）
│   ├── s3_gwas.py        步驟 3：GWAS
│   ├── s4_gp.py          步驟 4：基因組預測與交叉驗證
│   ├── s5_gxe.py         步驟 5：G×E 模型與輔助性狀
│   ├── s6_rank.py        步驟 6：候選親本／組合排名
│   └── s7_figs.py        步驟 7：產生報告圖
├── platform/         平台互動介面原型（直接用瀏覽器開啟 index.html）
├── web/              正式網頁（Next.js，部署在 Vercel；連接 Supabase、可觸發 Cloud Run），見 web/README.md
│   └── data/screen.json  介面使用的全面篩選結果
├── input_template/   種苗公司上傳資料的範本（CSV／JSON 欄位格式）
├── explainer/        說明動畫網頁（explainer.html）與產生影片／講義的程式
├── results/          分析結果（CSV／JSON）：排名、GWAS 區段、預測準確度等
└── figs/             報告圖：GWAS 曼哈頓圖、預測準確度、G×E 模型比較
```

### 未放進 repo 的大型檔案

以下檔案太大，已在 `.gitignore` 排除，保存在專案共享資料夾：

- `database/breeding.db`（SQLite 資料庫，約 23 MB）：執行 `run_all.sh` 會重新產生。
- `explainer/digital_breeding_explainer.mp4`（說明影片）與 `explainer_handout.pdf`（講義）。
- 原始公開資料（VCF 約 3.9 GB 等），需依下方說明自行下載。

## 如何執行

### 1. 安裝 Python 套件

需要 Python 3.10 以上：

```bash
pip install numpy pandas scipy scikit-learn lightgbm matplotlib
```

### 2. 下載公開資料

| 資料 | 來源 | 放置位置（預設） |
|---|---|---|
| 表型 2018–2021、低密度 SNP（`gwas_phenotypes_2018-2021.csv`、`SNP_map_for_GWAS.csv`、`genotypes_for_GWAS.csv`） | GitHub：`nickdelkis/g2f-maize-quantitative-genetics` | `$RAW/` |
| 環境共變量（`combined_mat.csv.xz`） | GitHub：`Thyra/g2f-maize-challenge-2022` 的 `processed_data/` | `$RAW/` |
| 高密度基因型 VCF（`inbreds_G2F_2014-2023_437k.vcf`）與樣本對照表 | CyVerse Data Commons：`GenomesToFields_G2F_genotypic_data_2014_to_2023` | `$VCF`、`$KEY` |
| 已知基因 B73 v5 座標表（`key_gene_B73v5.csv`） | GitHub：`ntducphd/vnua_stochastic_equations_crop_breeding` 的 `genome/results/tables/` | `$KG` |

### 3. 執行全流程

在 repo 根目錄執行，並用環境變數指定資料位置：

```bash
RAW=/你的路徑/raw \
VCF=/你的路徑/inbreds_437k.vcf \
KEY=/你的路徑/key_inbreds_G2F_2014-2023.txt \
KG=/你的路徑/key_gene_B73v5.csv \
sh src/run_all.sh
```

輸出會寫到 `out/`（基本資料與品管）及 `out_hd/`（高密度基因型分析結果與圖），兩者皆不會被上傳到 Git。

### 在 Google Cloud 自動執行

正式（模擬上線）版本改為從 Supabase 讀資料、在 Google Cloud Run Jobs 執行、結果與 PDF 報告寫回 Supabase，見 [`deploy/README.md`](deploy/README.md)。

### 只想看結果？

- 平台介面：用瀏覽器開啟 `platform/index.html`
- 說明動畫：用瀏覽器開啟 `explainer/explainer.html`
- 數據結果：直接看 `results/` 與 `figs/`

## 名詞解釋

| 名詞 | 說明 |
|---|---|
| 基因型 | 每個品系在 DNA 標記（SNP）上的組成 |
| 表型 | 田間實際量測到的性狀，例如產量、株高 |
| 表型體學 | 以高通量方式量測的大量表型資料 |
| 環境共變量 | 描述試驗地點環境的數值，例如溫度、雨量、土壤 |
| BLUE | 最佳線性無偏估計，用來扣除試驗設計造成的偏差後估計品系表現 |
| GWAS | 全基因組關聯分析，找出與性狀相關的基因區段 |
| GBLUP／RKHS | 兩種基因組預測模型，用基因型預測未測試品系的表現 |
| BayesA／BayesB／BayesCπ | 貝氏基因組預測模型，允許少數標記有大效應；適合由少數主效基因控制的性狀 |
| G×E | 基因型×環境交互作用：同一品種在不同地點表現排名可能不同 |
| 預測準確度（Pearson r） | 預測值與實測值的相關係數，越接近 1 越準 |

## 資料來源與授權

示範資料來自 Genomes to Fields（G2F）計畫公開資料及上述 GitHub 整理版本，使用時請遵循各原始資料的授權條款並引用原始來源。
