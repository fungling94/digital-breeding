# 地端版（Windows 單機）

在客戶自己的 Windows 電腦上執行，資料與運算都不離開該電腦。分析直接使用 `src/project_analyze.py`，與雲端「專案分析」相同。

- 安裝檔：GitHub → Actions →「Windows 地端版」→ 最新一次執行 → Artifacts → `DigitalBreeding-Setup`
- 需求：Windows 10／11（64 位元）。不需要系統管理員權限、不需要另外安裝 Python、不需要網路、不使用 GPU。
- 程式安裝在 `%LOCALAPPDATA%\Programs\DigitalBreeding`；專案資料在 `%LOCALAPPDATA%\DigitalBreeding`（解除安裝時保留）。
- 刻意不把資料放在「文件」，因為該資料夾常被 OneDrive 同步到雲端。

| 檔案 | 內容 |
|---|---|
| `app.py` | 本機網頁伺服器（只開放 127.0.0.1，需啟動時產生的通行碼）、專案管理、執行分析 |
| `intake.py` | 讀取與檢核 Excel／CSV／VCF；規則同 `web/components/Validator.tsx` |
| `forecast.py` | 訓練與預測分開放檔時的合併、預測名單、用事後實測值對答案 |
| `../src/locations.py` | 各地區排名：整體預測加上當地長年偏差，並以「藏一整年」檢查是否比整體預測準（`project.json` 的 `by_location` 開啟；雲端版未啟用）。沒種過試驗但有每日氣象的地點，用氣象相近的試驗推估；種過的地點與土壤資料不使用，因為 2021 年實測沒有變準 |
| `spec.json` | 欄位規格，由 `node onprem/make_spec.mjs` 從 `web/lib/templates.ts` 產生 |
| `static/` | 畫面；樣式沿用 `web/app/globals.css` |
| `corn_g2f.zip` | 玉米 G2F 示範資料（標記精簡為 4,464 個），由 `scripts/onprem_corn` 產生 |
| `make_samples.py` | 產生示範 Excel（玉米 2018–2020 訓練、2021 預測、2021 實測值）、空白範本、圖示 |
| `build.ps1`、`installer.iss` | 在 Windows 上組出安裝檔 |
| `build_linux.sh`、`start_linux.sh` | 組出 Linux／WSL 版壓縮檔（`MICROMAMBA=路徑 ./build_linux.sh`），以及它的啟動程式 |
| `smoke.py` | 安裝後的完整試跑（GitHub Actions 每次都在封鎖對外網路的 Windows 上執行） |

開發時可直接執行：`python onprem/make_samples.py onprem/samples && python onprem/app.py`（套件見 `requirements-win.txt`）。

## 限制

- 一次只跑一個分析；一台電腦一位使用者。
- 沒有程式碼簽章，第一次安裝時 Windows 會顯示「已保護您的電腦」。開啟「智慧型應用程式控制」的 Windows 11 會直接封鎖，無法只放行單一程式；這種電腦可在 WSL 執行 Linux 版（試用），正式交付則需要簽章。
- Excel 一張工作表最多 16,384 欄，標記更多時請用 VCF 或 CSV。
- 示範資料的標記數與雲端玉米示範（約 30.9 萬個）不同，分析流程也不同（雲端另有測交種效應與 G×E 模型），數字不會完全相同。
