#!/usr/bin/env bash
set -euo pipefail

# Day Trader Homeroom — macOS Desktop App Installer
# Creates ~/Applications/Day Trader Homeroom.app and clones all 4 isolated repos.

INSTALL_BASE="${HOME}/DayTraderHomeroom"
APP_DIR="${HOME}/Applications/Day Trader Homeroom.app"

echo "=================================================="
echo "  Day Trader Homeroom — macOS Desktop Installer"
echo "=================================================="

for cmd in git python3; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Error: $cmd is required. Please install Xcode Command Line Tools (xcode-select --install)."
    exit 1
  fi
done

mkdir -p "$INSTALL_BASE" "${HOME}/Applications"

for repo in day-trader-homeroom day-trader-skill day-trader-bitcoin day-trader-gold-cfd; do
  target="${INSTALL_BASE}/${repo}"
  if [ -d "${target}/.git" ]; then
    echo "[Update] ${repo}..."
    git -C "$target" pull --ff-only || true
  else
    echo "[Clone]  ${repo}..."
    git clone "https://github.com/paemeekorn2540-bit/${repo}.git" "$target"
  fi
done

mkdir -p "${INSTALL_BASE}/day-trader-homeroom/trader"
if [ ! -f "${INSTALL_BASE}/day-trader-homeroom/trader/universe.txt" ]; then
  echo "[Data]   Downloading 5,904 US stocks universe..."
  python3 "${INSTALL_BASE}/day-trader-skill/trader-scanner/scan.py" universe \
    --out "${INSTALL_BASE}/day-trader-homeroom/trader/universe.txt" || true
fi

# Build native macOS .app bundle
mkdir -p "${APP_DIR}/Contents/MacOS" "${APP_DIR}/Contents/Resources"

cat <<'PLIST' > "${APP_DIR}/Contents/Info.plist"
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key>
  <string>Day Trader Homeroom</string>
  <key>CFBundleDisplayName</key>
  <string>Day Trader Homeroom</string>
  <key>CFBundleIdentifier</key>
  <string>com.daytrader.homeroom</string>
  <key>CFBundleVersion</key>
  <string>1.0.0</string>
  <key>CFBundleShortVersionString</key>
  <string>1.0.0</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleExecutable</key>
  <string>launch</string>
  <key>LSMinimumSystemVersion</key>
  <string>12.0</string>
</dict>
</plist>
PLIST

cat <<'LAUNCHER' > "${APP_DIR}/Contents/MacOS/launch"
#!/usr/bin/env bash
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
INSTALL_BASE="${HOME}/DayTraderHomeroom"
BASE="${INSTALL_BASE}/day-trader-homeroom"
PORT="${HOMEROOM_PORT:-8765}"
LOG="${BASE}/homeroom.log"

# Auto-update all repos from GitHub on every launch (safe offline fallback)
UPDATED=0
for repo in day-trader-homeroom day-trader-bitcoin day-trader-gold-cfd day-trader-skill; do
  target="${INSTALL_BASE}/${repo}"
  if [ -d "${target}/.git" ]; then
    OLD_REV="$(git -C "$target" rev-parse HEAD 2>/dev/null || true)"
    git -C "$target" pull --ff-only >>"$LOG" 2>&1 || true
    NEW_REV="$(git -C "$target" rev-parse HEAD 2>/dev/null || true)"
    if [ -n "$OLD_REV" ] && [ -n "$NEW_REV" ] && [ "$OLD_REV" != "$NEW_REV" ]; then
      UPDATED=1
    fi
  fi
done

# Restart local server if new code was pulled or an older server without China/v6 API is still running
NEED_RESTART="$UPDATED"
if [ "$NEED_RESTART" -eq 0 ] && curl -sf "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
  if ! curl -sf "http://127.0.0.1:${PORT}/api/stocks?market=china&limit=1" 2>/dev/null | grep -q '"china_total"'; then
    NEED_RESTART=1
  fi
fi

if [ "$NEED_RESTART" -eq 1 ]; then
  pkill -f "day-trader-homeroom/server.py" >/dev/null 2>&1 || true
  if command -v lsof >/dev/null 2>&1; then
    lsof -ti "tcp:${PORT}" 2>/dev/null | xargs kill -9 >/dev/null 2>&1 || true
  fi
  sleep 0.4
fi

if ! curl -sf "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
  nohup python3 "${BASE}/server.py" >>"$LOG" 2>&1 &
  for _ in $(seq 1 40); do
    if curl -sf "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
      break
    fi
    sleep 0.25
  done
fi

REV="$(git -C "$BASE" rev-parse --short HEAD 2>/dev/null || date +%s)"
URL="http://127.0.0.1:${PORT}/?v=${REV}#directory"

if [ -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ]; then
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --app="$URL" >/dev/null 2>&1 &
elif [ -x "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge" ]; then
  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge" --app="$URL" >/dev/null 2>&1 &
else
  open "$URL"
fi
LAUNCHER

chmod +x "${APP_DIR}/Contents/MacOS/launch"

# Always stop any previously running server.py so the fresh v6 code takes effect immediately
pkill -f "day-trader-homeroom/server.py" >/dev/null 2>&1 || true
if command -v lsof >/dev/null 2>&1; then
  lsof -ti tcp:8765 2>/dev/null | xargs kill -9 >/dev/null 2>&1 || true
fi
sleep 0.4

echo ""
echo "=================================================="
echo "  ติดตั้งสำเร็จ! (Installed)"
echo "  App: ${APP_DIR}"
echo "  Repos: ${INSTALL_BASE}"
echo "=================================================="
open "${APP_DIR}"
