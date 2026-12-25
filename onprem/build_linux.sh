#!/bin/bash
# 組出 Linux／WSL 版壓縮檔：內附 Python、套件、分析程式與玉米示範資料。解壓縮即可用，不需要管理員權限或網路。
set -euo pipefail
cd "$(dirname "$0")"
out=dist/linux; app=$out/DigitalBreeding
rm -rf "$out" samples; mkdir -p "$app/app/src" "$app/app/samples" "$out/mamba"

# 1. Python（conda-forge，整個資料夾可搬移）
MM=${MICROMAMBA:-micromamba}
"$MM" create -y -q -r "$out/mamba" -p "$PWD/$app/python" --override-channels -c conda-forge python=3.12.10 pip

# 2. 套件（與 Windows 版相同的固定版本）
py="$app/python/bin/python3"
"$py" -m pip install --disable-pip-version-check -q --no-deps --only-binary=:all: -r requirements-win.txt

# 3. 程式與示範資料
cp -r app.py intake.py forecast.py spec.json static "$app/app/"
cp ../web/app/globals.css "$app/app/static/style.css"
cp ../src/project_analyze.py ../src/bayes.py ../src/lib.py ../src/locations.py "$app/app/src/"
"$py" -X utf8 make_samples.py samples
cp samples/corn_*.xlsx samples/template.xlsx "$app/app/samples/"
cp samples/icon.ico "$app/app/"
cp start_linux.sh "$app/start.sh"; chmod +x "$app/start.sh"
"$py" -X utf8 -c "import scipy.stats, scipy.sparse.linalg, scipy.optimize, pandas, numba, matplotlib.pyplot, python_calamine, openpyxl"

# 4. 刪掉執行時用不到的檔案，再壓縮（numpy 會用到自己的 tests，不能刪）
rm -rf "$app"/python/{conda-meta,include,share,pkgs} "$app"/python/lib/{*.a,tcl*,tk*,itcl*} "$app"/python/lib/python3.12/{test,idlelib,ensurepip}
find "$app/python/lib/python3.12/site-packages" -type d -name tests -not -path '*/numpy/*' -prune -exec rm -rf {} +
find "$app" -name __pycache__ -prune -exec rm -rf {} +
tar -C "$out" --owner=0 --group=0 -czf dist/DigitalBreeding-Linux.tar.gz DigitalBreeding
ls -lh dist/DigitalBreeding-Linux.tar.gz
