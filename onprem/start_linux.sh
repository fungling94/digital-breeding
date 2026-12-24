#!/bin/bash
# 啟動地端版（Linux；Windows 的 WSL 也用這個）。開著這個視窗，程式就會繼續執行。
here="$(cd "$(dirname "$0")" && pwd)"
data="$HOME/.local/share/DigitalBreeding"
export no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost  # 連自己電腦時不經過公司代理伺服器

# 圖表的中文字：借用 Windows 內建的微軟正黑體
font=/mnt/c/Windows/Fonts/msjh.ttc
if [ -r "$font" ] && [ ! -e "$HOME/.local/share/fonts/msjh.ttc" ]; then
  mkdir -p "$HOME/.local/share/fonts" && ln -s "$font" "$HOME/.local/share/fonts/msjh.ttc"
fi

"$here/python/bin/python3" -X utf8 "$here/app/app.py" --no-browser --data "$data" &
pid=$!
# 背景程式收不到 Ctrl+C，所以由這裡通知它停止分析並結束
stop() {
  trap '' INT TERM HUP
  echo; echo "正在結束程式……"
  "$here/python/bin/python3" -X utf8 "$here/app/app.py" --quit --data "$data"
  kill $pid 2>/dev/null
  exit 0
}
trap stop INT TERM HUP
url="$("$here/python/bin/python3" -X utf8 - "$data/instance.json" 2>/dev/null <<'PY'
import json, sys, time, urllib.request
for _ in range(180):
    try:
        i = json.load(open(sys.argv[1])); base = f"http://127.0.0.1:{i['port']}"
        urllib.request.urlopen(f"{base}/api/ping?t={i['token']}", timeout=2).close()
        print(f"{base}/open?t={i['token']}"); break
    except (OSError, ValueError, KeyError): time.sleep(0.5)
PY
)"
[ -n "$url" ] || { echo "程式沒有啟動，請把這個視窗截圖。"; exit 1; }
echo
echo "數位育種地端版已啟動。請把下面整行網址貼到瀏覽器（Edge 或 Chrome）："
echo
echo "  $url"
echo
echo "使用期間請不要關閉這個視窗。要結束程式，請在這裡按 Ctrl+C。"
wait $pid
