#!/bin/sh
# Renders poster-v2.html to a PNG preview and a 22.5x34.5in print-ready PDF with headless Chrome.
cd "$(dirname "$0")"
CHROME="/c/Program Files/Google/Chrome/Application/chrome.exe"
URL="file:///$(pwd -W)/poster-v2.html"
SCALE="${1:-1}"
"$CHROME" --headless=new --disable-gpu --hide-scrollbars --allow-file-access-from-files --virtual-time-budget=4000 \
  --force-device-scale-factor=$SCALE --window-size=2160,3312 --screenshot="$(pwd -W)/WeedReaver-poster-v2.png" "$URL" 2>/dev/null
"$CHROME" --headless=new --disable-gpu --allow-file-access-from-files --virtual-time-budget=4000 \
  --no-pdf-header-footer --print-to-pdf="$(pwd -W)/WeedReaver-poster-v2-22.5x34.5in.pdf" "$URL" 2>/dev/null
