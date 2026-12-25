# 在 Windows 上組出安裝檔：內附 Python、套件、分析程式與玉米示範資料。由 .github/workflows/windows.yml 執行
param([string]$Version = "0.1.0")
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true
Set-Location $PSScriptRoot
$PyVer = "3.12.10"
Remove-Item dist, samples -Recurse -Force -ErrorAction Ignore
New-Item dist\app\python, dist\app\app\src, dist\app\app\samples -ItemType Directory | Out-Null

# 1. 官方精簡版 Python（確認有 Python 官方數位簽章）
Invoke-WebRequest "https://www.python.org/ftp/python/$PyVer/python-$PyVer-embed-amd64.zip" -OutFile dist\python.zip
Expand-Archive dist\python.zip dist\app\python
$sig = Get-AuthenticodeSignature dist\app\python\python.exe
if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "Python Software Foundation") { throw "Python 簽章不正確：$($sig.Status)" }
Set-Content dist\app\python\python312._pth "python312.zip`n.`nLib\site-packages" -Encoding ascii

# 2. 套件（版本固定）；刪掉用不到的測試檔（numpy 執行時會用到自己的 tests，不能刪）
$site = "dist\app\python\Lib\site-packages"
python -m pip install --disable-pip-version-check --no-deps --only-binary=:all: --platform win_amd64 --python-version 3.12 --target $site -r requirements-win.txt
Get-ChildItem $site -Directory -Exclude numpy | Get-ChildItem -Recurse -Directory -Filter tests | Remove-Item -Recurse -Force -ErrorAction Ignore
Remove-Item "$site\bin" -Recurse -Force -ErrorAction Ignore

# 3. numba 需要的 Visual C++ 執行檔放在 python.exe 旁邊，沒裝過的電腦也能用（微軟允許隨程式散布）
$vs = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -property installationPath
foreach ($dll in "msvcp140.dll", "vcomp140.dll") {
  $src = Get-ChildItem "$vs\VC\Redist\MSVC\*\x64\Microsoft.VC*\$dll" | Sort-Object FullName | Select-Object -Last 1
  if (-not $src) { throw "找不到 $dll" }
  Copy-Item $src dist\app\python
}

# 4. 程式與示範資料
$py = "dist\app\python\python.exe"
Copy-Item app.py, intake.py, forecast.py, spec.json, static dist\app\app -Recurse
Copy-Item ..\web\app\globals.css dist\app\app\static\style.css
Copy-Item ..\src\project_analyze.py, ..\src\bayes.py, ..\src\lib.py, ..\src\locations.py dist\app\app\src
& $py -X utf8 make_samples.py samples
Copy-Item samples\corn_*.xlsx, samples\template.xlsx dist\app\app\samples
Copy-Item samples\icon.ico dist\app\app
& $py -m compileall -q dist\app\app dist\app\python\Lib
& $py -X utf8 -c "import scipy.stats, scipy.sparse.linalg, scipy.optimize, pandas, numba, matplotlib.pyplot, python_calamine, openpyxl"

# 5. 安裝檔
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { choco install innosetup --yes --no-progress | Out-Host }
Invoke-WebRequest "https://raw.githubusercontent.com/jrsoftware/issrc/is-6_4_3/Files/Languages/Unofficial/ChineseTraditional.isl" -OutFile dist\ChineseTraditional.isl
& $iscc /Qp "/DVersion=$Version" installer.iss
Get-ChildItem dist\*.exe | ForEach-Object { "$($_.Name) $([math]::Round($_.Length / 1MB)) MB" }
