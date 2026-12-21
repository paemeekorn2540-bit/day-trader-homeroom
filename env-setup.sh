#!/usr/bin/env bash
set -euo pipefail

HOME_DIR="/home/antigravity"
WORK_DIR="${HOME_DIR}/DAYTRADE_HOMEROOM"
SKILL_DIR="${HOME_DIR}/.agents/skills/daytrade-homeroom"

# Ensure base CLI tools exist without prompting
missing=()
for cmd in python3 node git unzip jq; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    missing+=("$cmd")
  fi
done
if [ "${#missing[@]}" -gt 0 ]; then
  if command -v sudo >/dev/null 2>&1 && command -v apt-get >/dev/null 2>&1; then
    sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq
    pkgs=()
    for cmd in "${missing[@]}"; do
      case "$cmd" in
        node) pkgs+=(nodejs) ;;
        *) pkgs+=("$cmd") ;;
      esac
    done
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${pkgs[@]}"
  else
    echo "Missing required tools: ${missing[*]}" >&2
    exit 1
  fi
fi

# Extract DAYTRADE_HOMEROOM.zip if present and not already unpacked
mkdir -p "$WORK_DIR"
if [ ! -f "${WORK_DIR}/Homeroom.html" ] && [ -d "${HOME_DIR}/upload" ]; then
  zip_path="$(find "${HOME_DIR}/upload" -maxdepth 3 -name 'DAYTRADE_HOMEROOM.zip' -type f | head -n 1 || true)"
  if [ -n "$zip_path" ]; then
    unzip -n "$zip_path" -d "$WORK_DIR" >/dev/null
  fi
fi

# Verify Python 3.8+ and inline JS syntax when Homeroom.html is present
python3 - <<'PY'
import sys
assert sys.version_info >= (3, 8), f"Python 3.8+ required, got {sys.version}"
PY

if [ -f "${WORK_DIR}/Homeroom.html" ]; then
  python3 - "${WORK_DIR}/Homeroom.html" <<'PY'
import pathlib, re, subprocess, sys, tempfile
html = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
m = re.search(r"<script>([\s\S]*?)</script>", html)
if not m:
    raise SystemExit("No inline <script> block found in Homeroom.html")
with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
    f.write(m.group(1))
    tmp = pathlib.Path(f.name)
try:
    res = subprocess.run(["node", "--check", str(tmp)], capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"JS syntax check failed:\n{res.stderr}")
finally:
    tmp.unlink(missing_ok=True)
PY
fi

# Idempotently recreate project skill for future sessions
mkdir -p "$SKILL_DIR"
cat <<'SKILL_EOF' > "${SKILL_DIR}/SKILL.md"
---
name: daytrade-homeroom
description: Workspace context, safety guardrails, verification commands, and architecture notes for Day Trader Homeroom (Homeroom.html and the 3 isolated trading rooms).
---
# Day Trader Homeroom

## Architecture & Rooms
- Workspace file: `/home/antigravity/DAYTRADE_HOMEROOM/Homeroom.html` (single-file Thai SPA launcher/dashboard with hash routing: `#home`, `#stocks`, `#bitcoin`, `#gold`).
- Three strictly separated Git repositories:
  - **US Stocks (`#stocks`)**: `paemeekorn2540-bit/day-trader-skill` (11 skills, Python 3.8+ stdlib only, paper trading default; embedded `SCAN` snapshot is real, TSLA candles are illustrative with README levels).
  - **Bitcoin (`#bitcoin`)**: `day-trader-bitcoin` (planned, IC Markets / cTrader; current UI data is sample only).
  - **Gold CFD (`#gold`)**: `day-trader-gold-cfd` (planned, XAUUSD via IC Markets / cTrader; current UI data is sample only).

## Safety Rules (Always Preserve)
- Human-in-the-loop: no order is submitted automatically; every order requires explicit user `yes` confirmation and `/trader-risk` `PASS`.
- Paper trading is the default (`"paper": true`). Never hardcode or request raw API keys/secrets in chat or committed files.
- Keep sample/simulated data clearly labeled as sample data—never present it as live market data or investment advice.

## Verification Commands
- Check Python version (`3.8+` stdlib only): `python3 --version`
- Validate inline JavaScript in `Homeroom.html`:
  ```bash
  python3 -c 'import pathlib,re,subprocess,tempfile; s=re.search(r"<script>([\s\S]*?)</script>", pathlib.Path("/home/antigravity/DAYTRADE_HOMEROOM/Homeroom.html").read_text(encoding="utf-8")).group(1); p=tempfile.NamedTemporaryFile("w",suffix=".js",delete=False,encoding="utf-8"); p.write(s); p.close(); r=subprocess.run(["node","--check",p.name]); pathlib.Path(p.name).unlink(); raise SystemExit(r.returncode)'
  ```

## Known Audit Items in `Homeroom.html`
- `.chip` click listener collides between `#lvf` (home feed filter) and `#skills` (`.tools .chip`).
- Navigating to `#scan`, `#flow`, `#skills`, `#cmds`, `#safe` from another view switches to `#v-stocks` without scrolling into view.
- TSLA SVG X-axis label shows `9:30`–`10:10` while step text references `10:15`.
- `roomHTML` interpolates strings without `esc()`; guard `Math.max(...)` with `|| 1` before wiring live data.
- CSS selector `.tbl .scroll` does not match `<div class="scroll"><table class="tbl">`.
- `copy()` relies only on `navigator.clipboard.writeText` (add fallback for `file://`).
SKILL_EOF

echo "DAYTRADE_HOMEROOM environment ready (python3 $(python3 -V 2>&1 | awk '{print $2}'), node $(node -v))."
