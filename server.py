#!/usr/bin/env python3
"""
Day Trader Homeroom local server.
Serves Homeroom.html and runs the UNMODIFIED 11 original skills from
/home/antigravity/paemeekorn2540-bit/day-trader-skill on demand for any US stock.
Standard library only. Paper trading default; never places broker orders.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent

def _find_repo(env_key, name):
    env_val = os.environ.get(env_key, "").strip()
    if env_val:
        return Path(env_val)
    for cand in (
        ROOT.parent / name,
        ROOT / name,
        Path("/home/antigravity/paemeekorn2540-bit") / name,
    ):
        if cand.exists():
            return cand
    return ROOT.parent / name

SKILL_REPO = _find_repo("DAYTRADER_SKILL_REPO", "day-trader-skill")
BTC_REPO = _find_repo("DAYTRADER_BTC_REPO", "day-trader-bitcoin")
GOLD_REPO = _find_repo("DAYTRADER_GOLD_REPO", "day-trader-gold-cfd")
TRADER_DIR = ROOT / "trader"
UNIVERSE_FILE = TRADER_DIR / "universe.txt"
HOMEROOM_HTML = ROOT / "Homeroom.html"
SEC_UA = os.environ.get("SEC_USER_AGENT", "DayTraderHomeroom research@example.com")
NY = ZoneInfo("America/New_York")
ICT = ZoneInfo("Asia/Bangkok")

PORT = int(os.environ.get("HOMEROOM_PORT", "8765"))

# Caches
_UNIVERSE_CACHE = None
_UNIVERSE_LOCK = threading.Lock()
_ANALYZE_CACHE = {}  # key -> (ts, data)
_ANALYZE_LOCK = threading.Lock()
_ROOM_CACHE = {}  # room -> (ts, data)
_ROOM_LOCK = threading.Lock()
_PELOSI_CACHE = {"ts": 0.0, "data": None}
_PELOSI_LOCK = threading.Lock()
_SCAN_HITS_MAP = {}

# Load top-40 embedded SCAN hits from Homeroom.html if present
def _load_scan_hits():
    global _SCAN_HITS_MAP
    if _SCAN_HITS_MAP:
        return _SCAN_HITS_MAP
    if HOMEROOM_HTML.exists():
        txt = HOMEROOM_HTML.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"const SCAN=(\{.*?\});", txt)
        if m:
            try:
                scan = json.loads(m.group(1))
                for h in scan.get("hits", []):
                    _SCAN_HITS_MAP[h[0].upper()] = {
                        "price": h[1],
                        "rsi": h[2],
                        "setups": h[3],
                    }
            except Exception:
                pass
    return _SCAN_HITS_MAP


def load_universe():
    global _UNIVERSE_CACHE
    with _UNIVERSE_LOCK:
        if _UNIVERSE_CACHE is not None:
            return _UNIVERSE_CACHE
        hits_map = _load_scan_hits()
        rows = []
        if UNIVERSE_FILE.exists():
            for line in UNIVERSE_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
                if "|" not in line:
                    continue
                sym, name = line.split("|", 1)
                sym = sym.strip().upper()
                name = name.strip()
                if not sym:
                    continue
                h = hits_map.get(sym)
                rows.append({
                    "symbol": sym,
                    "name": name,
                    "hit": bool(h),
                    "price": h["price"] if h else None,
                    "rsi": h["rsi"] if h else None,
                    "setups": h["setups"] if h else [],
                })
        # Put featured scan hits first when browsing without a query
        rows.sort(key=lambda r: (0 if r["hit"] else 1, r["symbol"]))
        _UNIVERSE_CACHE = rows
        return rows


def run_skill(rel_script, args, timeout=35, repo=None):
    cmd = [sys.executable, str((repo or SKILL_REPO) / rel_script), *args]
    t0 = time.monotonic()
    try:
        p = subprocess.run(
            cmd,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        elapsed = round(time.monotonic() - t0, 2)
        out = p.stdout.strip()
        err = p.stderr.strip()
        parsed = None
        if out:
            try:
                parsed = json.loads(out)
            except json.JSONDecodeError:
                parsed = None
        return {
            "ok": p.returncode == 0 and parsed is not None,
            "code": p.returncode,
            "elapsed": elapsed,
            "data": parsed,
            "raw": out if parsed is None else None,
            "error": err or (None if p.returncode == 0 else f"exit {p.returncode}"),
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "code": -1, "elapsed": timeout, "data": None, "raw": None, "error": "timeout"}
    except Exception as e:
        return {"ok": False, "code": -1, "elapsed": 0.0, "data": None, "raw": None, "error": str(e)}


def fetch_intraday_candles(symbol):
    """Fetch latest 5m candles from Yahoo Finance for chart rendering (NYSE hours for stocks, latest 78 bars for 24h assets)."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=5d&interval=5m"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    is_24h = symbol.endswith("-USD") or symbol.endswith("=F")
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        res = payload["chart"]["result"][0]
        ts_list = res.get("timestamp") or []
        q = res["indicators"]["quote"][0]
        opens, highs, lows, closes, vols = q["open"], q["high"], q["low"], q["close"], q["volume"]
        all_bars = []
        by_day = {}
        for ts, o, h, l, c, v in zip(ts_list, opens, highs, lows, closes, vols):
            if None in (o, h, l, c):
                continue
            dt = datetime.fromtimestamp(ts, tz=NY)
            bar = {
                "t": dt.strftime("%H:%M"),
                "t_ict": dt.astimezone(ICT).strftime("%H:%M"),
                "d": dt.strftime("%Y-%m-%d"),
                "o": round(float(o), 2),
                "h": round(float(h), 2),
                "l": round(float(l), 2),
                "c": round(float(c), 2),
                "v": int(v or 0),
            }
            all_bars.append(bar)
            hm = dt.hour * 60 + dt.minute
            if 9 * 60 + 30 <= hm < 16 * 60:
                by_day.setdefault(bar["d"], []).append(bar)
        meta = res.get("meta", {})
        if is_24h and all_bars:
            chosen = all_bars[-78:]
            last_day = chosen[-1]["d"]
        elif by_day:
            last_day = sorted(by_day.keys())[-1]
            chosen = by_day[last_day]
        elif all_bars:
            chosen = all_bars[-78:]
            last_day = chosen[-1]["d"]
        else:
            return {"ok": False, "session_date": None, "bars": [], "meta": {}}
        return {
            "ok": True,
            "session_date": last_day,
            "bars": chosen,
            "meta": {
                "symbol": meta.get("symbol", symbol),
                "currency": meta.get("currency", "USD"),
                "price": meta.get("regularMarketPrice"),
                "prev_close": meta.get("chartPreviousClose"),
                "exchange": meta.get("exchangeName"),
            },
        }
    except Exception as e:
        return {"ok": False, "session_date": None, "bars": [], "meta": {}, "error": str(e)}


def get_pelosi_filings():
    with _PELOSI_LOCK:
        now = time.time()
        if _PELOSI_CACHE["data"] is not None and now - _PELOSI_CACHE["ts"] < 3600:
            return _PELOSI_CACHE["data"]
    res = run_skill("trader-pelosi/ptr.py", ["index", "--member", "pelosi", "--limit", "8", "--json"], timeout=25)
    if res["ok"]:
        with _PELOSI_LOCK:
            _PELOSI_CACHE["ts"] = time.time()
            _PELOSI_CACHE["data"] = res
    return res


def _norm_stop(s):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)%", (s or "").strip())
    return f"pct:{m.group(1)}" if m else s


def analyze_symbol(symbol, budget=5000.0, max_loss=50.0, stop_rule="or-mid", target_rule="1R", replays=10000, fractional=None, broker_override=None, repo=None, force_refresh=False):
    symbol = re.sub(r"[^A-Z0-9.\-=]", "", symbol.upper())
    if not symbol or len(symbol) > 12:
        return {"error": "invalid symbol"}
    stop_rule = _norm_stop(stop_rule)
    active_repo = repo or SKILL_REPO
    is_24h = symbol.endswith("-USD") or symbol.endswith("=F")
    ttl = 25 if is_24h else 180

    cache_key = (str(active_repo), symbol, round(budget, 2), round(max_loss, 2), stop_rule, target_rule, int(replays), fractional, broker_override)
    if not force_refresh:
        with _ANALYZE_LOCK:
            cached = _ANALYZE_CACHE.get(cache_key)
            if cached and time.time() - cached[0] < ttl:
                return cached[1]

    t_start = time.monotonic()

    # Base config copied from active repo's trader-budget/config.example.json
    base_cfg = json.loads((active_repo / "trader-budget/config.example.json").read_text(encoding="utf-8"))
    base_cfg["budget"] = float(budget)
    base_cfg["max_loss_per_trade_usd"] = float(max_loss)
    base_cfg["paper"] = True  # always enforce paper trading default
    base_cfg["sec_user_agent"] = SEC_UA
    if fractional is not None:
        base_cfg["fractional"] = bool(fractional)
    if broker_override:
        base_cfg["broker"] = broker_override
    else:
        base_cfg["broker"] = os.environ.get("HOMEROOM_US_BROKER", "webull")

    # Lookup company name from universe
    company_name = symbol
    if symbol == "BTC-USD":
        company_name = "Bitcoin USD (IC Markets / cTrader)"
    elif symbol == "GC=F":
        company_name = "COMEX Gold Futures / XAUUSD (IC Markets / cTrader)"
    else:
        for r in load_universe():
            if r["symbol"] == symbol:
                company_name = r["name"]
                break

    with tempfile.TemporaryDirectory(prefix="homeroom_sym_") as tmpdir:
        tmp = Path(tmpdir)
        cfg_path = tmp / "config.json"
        cfg_path.write_text(json.dumps(base_cfg, indent=2), encoding="utf-8")

        # Run independent skills in parallel
        with ThreadPoolExecutor(max_workers=6) as ex:
            fut_clock = ex.submit(run_skill, "trader-alerts/alerts.py", ["clock", "--json"], 15, active_repo)
            fut_quote = ex.submit(run_skill, "trader-alerts/alerts.py", ["quote", symbol, "--json"], 15, active_repo)
            fut_candles = ex.submit(fetch_intraday_candles, symbol)
            fut_scanner = ex.submit(run_skill, "trader-scanner/scan.py", ["daily", "--symbols", symbol, "--no-write", "--json"], 25, active_repo)
            fut_news = ex.submit(run_skill, "trader-news/news.py", ["--tickers", symbol, "--hours", "72", "--no-sec", "--dry-run", "--json"], 25, active_repo)
            fut_analyst = ex.submit(run_skill, "trader-analyst/facts.py", [symbol, "--quarters", "4", "--user-agent", SEC_UA, "--json"], 25, active_repo) if not broker_override else None
            fut_pelosi = ex.submit(get_pelosi_filings) if not broker_override else None

            clock_res = fut_clock.result()
            quote_res = fut_quote.result()
            candles_res = fut_candles.result()

            # Determine session date for entry/exit/timemachine
            clock_data = clock_res.get("data") or {}
            market_open = bool(clock_data.get("open"))
            session_date = candles_res.get("session_date")
            if not session_date:
                q_obj = (quote_res.get("data") or {}).get("quotes", {}).get(symbol, {})
                q_time = q_obj.get("time", "")
                if len(q_time) >= 10:
                    session_date = q_time[:10]
            if not session_date:
                session_date = clock_data.get("date") or datetime.now(NY).strftime("%Y-%m-%d")

            now_ny_str = clock_data.get("now_new_york") if market_open else f"{session_date} 15:55"
            risk_now_str = clock_data.get("now_new_york") if market_open else f"{session_date} 10:15"

            # Sequential trade pipeline: entry -> exit -> timemachine -> budget -> risk -> broker -> alerts
            entry_path = tmp / "entry.json"
            plan_path = tmp / "plan.json"
            replay_path = tmp / "replay.json"
            orders_path = tmp / "orders.json"
            risk_path = tmp / "risk.json"
            alerts_rules_path = tmp / "alerts.json"
            alerts_state_path = tmp / "alerts-state.json"

            entry_res = run_skill(
                "trader-entry/entry.py",
                ["check", symbol, "--setup", "orb", "--now", now_ny_str, "--config", str(cfg_path), "--write", str(entry_path), "--json"],
                timeout=25,
                repo=active_repo,
            )

            entry_data = entry_res.get("data") or {}
            plan_mode = "triggered" if entry_data.get("status") == "triggered" else "plan-ahead"

            # Exit plan
            exit_args = ["plan", "--stop", stop_rule, "--target", target_rule, "--config", str(cfg_path), "--write", str(plan_path), "--json"]
            if entry_path.exists() and entry_data.get("status") == "triggered":
                exit_args = ["plan", "--from", str(entry_path), "--stop", stop_rule, "--target", target_rule, "--config", str(cfg_path), "--write", str(plan_path), "--json"]
            else:
                # Build a plan-ahead using the opening range & latest close so all 11 skills still compute real numbers
                or_info = entry_data.get("opening_range") or {}
                last_info = entry_data.get("last") or {}
                q_obj = (quote_res.get("data") or {}).get("quotes", {}).get(symbol, {})
                ref_price = last_info.get("close") or q_obj.get("price") or candles_res.get("meta", {}).get("price")
                or_hi = or_info.get("high")
                or_lo = or_info.get("low")
                if ref_price:
                    eff_stop = stop_rule
                    if or_hi and or_lo and stop_rule in ("or-mid", "or-low"):
                        mid = (or_hi + or_lo) / 2.0
                        if (stop_rule == "or-mid" and ref_price <= mid) or (stop_rule == "or-low" and ref_price <= or_lo):
                            eff_stop = "pct:2"
                    elif stop_rule in ("or-mid", "or-low"):
                        eff_stop = "pct:1.5" if symbol == "BTC-USD" else "pct:1"
                    exit_args = [
                        "plan", "--symbol", symbol, "--entry", f"{float(ref_price):.2f}",
                        "--date", session_date, "--time", "10:15 AM",
                        "--stop", eff_stop, "--target", target_rule,
                        "--config", str(cfg_path), "--write", str(plan_path), "--json",
                    ]
                    if or_hi and or_lo:
                        exit_args.extend(["--or-high", f"{float(or_hi):.2f}", "--or-low", f"{float(or_lo):.2f}"])

            exit_res = run_skill("trader-exit/exit.py", exit_args, timeout=20, repo=active_repo)

            # Time Machine + Budget + Risk + Broker + Alerts (when plan exists)
            if plan_path.exists():
                try:
                    p_obj = json.loads(plan_path.read_text(encoding="utf-8"))
                    p_date = p_obj.get("date") or session_date
                    risk_now_str = f"{p_date} 10:15"
                except Exception:
                    pass
                tm_res = run_skill(
                    "trader-timemachine/timemachine.py",
                    ["run", "--plan", str(plan_path), "--replays", str(int(replays)), "--seed", "19", "--write", str(replay_path), "--json"],
                    timeout=35,
                    repo=active_repo,
                )
                # Trim huge raw trades list if very large, keep bands & summary intact
                if tm_res["ok"] and isinstance(tm_res["data"], dict):
                    hist = tm_res["data"].get("history")
                    if isinstance(hist, dict) and isinstance(hist.get("trades"), list):
                        hist["trades"] = hist["trades"][-12:]

                budget_res = run_skill(
                    "trader-budget/size.py",
                    ["--plan", str(plan_path), "--config", str(cfg_path), "--now", risk_now_str, "--write", str(orders_path), "--json"],
                    timeout=15,
                    repo=active_repo,
                )
                if orders_path.exists():
                    risk_res = run_skill(
                        "trader-risk/check.py",
                        ["--orders", str(orders_path), "--config", str(cfg_path), "--now", risk_now_str, "--out", str(risk_path), "--json"],
                        timeout=15,
                        repo=active_repo,
                    )
                    broker_res = run_skill(
                        "trader-broker/ticket.py",
                        ["show", "--orders", str(orders_path), "--config", str(cfg_path), "--risk", str(risk_path), "--now", risk_now_str, "--json"],
                        timeout=15,
                        repo=active_repo,
                    )
                else:
                    risk_res = {"ok": False, "data": None, "error": "no order generated"}
                    broker_res = {"ok": False, "data": None, "error": "no order generated"}

                run_skill(
                    "trader-alerts/alerts.py",
                    ["add", "--from-plan", "--plan", str(plan_path), "--config", str(cfg_path), "--rules", str(alerts_rules_path), "--state", str(alerts_state_path)],
                    timeout=15,
                    repo=active_repo,
                )
                alerts_rules = []
                if alerts_rules_path.exists():
                    try:
                        raw_rules = json.loads(alerts_rules_path.read_text(encoding="utf-8"))
                        alerts_rules = raw_rules.get("rules", raw_rules) if isinstance(raw_rules, dict) else raw_rules
                    except Exception:
                        alerts_rules = []
            else:
                tm_res = {"ok": False, "data": None, "error": "no exit plan"}
                budget_res = {"ok": False, "data": None, "error": "no exit plan"}
                risk_res = {"ok": False, "data": None, "error": "no exit plan"}
                broker_res = {"ok": False, "data": None, "error": "no exit plan"}
                alerts_rules = []

            scanner_res = fut_scanner.result()
            news_res = fut_news.result()
            analyst_res = fut_analyst.result() if fut_analyst else {"ok": False, "data": None, "error": None}
            pelosi_res = fut_pelosi.result() if fut_pelosi else {"ok": False, "data": None, "error": None}

    result = {
        "symbol": symbol,
        "name": company_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.monotonic() - t_start, 2),
        "market_open": market_open,
        "session_date": session_date,
        "plan_mode": plan_mode,
        "config": {
            "budget": base_cfg["budget"],
            "max_loss_per_trade_usd": base_cfg["max_loss_per_trade_usd"],
            "paper": True,
        },
        "candles": candles_res,
        "skills": {
            "scanner": scanner_res,
            "news": news_res,
            "entry": entry_res,
            "exit": exit_res,
            "timemachine": tm_res,
            "budget": budget_res,
            "risk": risk_res,
            "broker": broker_res,
            "alerts": {
                "ok": clock_res["ok"] or quote_res["ok"],
                "clock": clock_res.get("data"),
                "quote": (quote_res.get("data") or {}).get("quotes", {}).get(symbol),
                "rules": alerts_rules,
            },
            "analyst": analyst_res,
            "pelosi": pelosi_res,
        },
    }

    with _ANALYZE_LOCK:
        _ANALYZE_CACHE[cache_key] = (time.time(), result)
    return result


class HomeroomHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write(f"[homeroom] {self.address_string()} - {fmt % args}\n")

    def _send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path, content_type):
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path in ("/", "/index.html", "/Homeroom.html"):
            if HOMEROOM_HTML.exists():
                return self._send_file(HOMEROOM_HTML, "text/html; charset=utf-8")
            self.send_error(404, "Homeroom.html not found")
            return

        if path == "/api/health":
            return self._send_json({
                "ok": True,
                "universe_count": len(load_universe()),
                "skill_repo": str(SKILL_REPO),
                "paper_default": True,
            })

        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return

        if path in ("/api/stocks", "/api/directory"):
            rows = load_universe()
            q = (qs.get("q", [""])[0]).strip().lower()
            only_hits = qs.get("only_hits", ["0"])[0] in ("1", "true", "yes")
            setup = (qs.get("setup", [""])[0]).strip()
            try:
                page = max(1, int(qs.get("page", ["1"])[0]))
                limit = min(200, max(10, int(qs.get("limit", ["60"])[0])))
            except ValueError:
                page, limit = 1, 60

            filtered = rows
            if only_hits:
                filtered = [r for r in filtered if r["hit"]]
            if setup:
                wanted = [s.strip() for s in setup.split(",") if s.strip()]
                if wanted:
                    filtered = [r for r in filtered if any(w in r["setups"] for w in wanted)]
            if q:
                # Exact ticker prefix matches first, then substring in symbol or name
                starts = [r for r in filtered if r["symbol"].lower().startswith(q)]
                others = [r for r in filtered if not r["symbol"].lower().startswith(q) and (q in r["symbol"].lower() or q in r["name"].lower())]
                filtered = starts + others

            total = len(filtered)
            start = (page - 1) * limit
            items = filtered[start : start + limit]
            return self._send_json({
                "total": total,
                "universe_total": len(rows),
                "hits_featured": sum(1 for r in rows if r["hit"]),
                "page": page,
                "limit": limit,
                "pages": max(1, (total + limit - 1) // limit),
                "items": items,
            })

        if path == "/api/room":
            room = (qs.get("room", [""])[0]).strip().lower()
            if room not in ("bitcoin", "gold"):
                return self._send_json({"error": "invalid room"}, status=400)
            force_refresh = qs.get("refresh", ["0"])[0] in ("1", "true", "yes")
            if not force_refresh:
                with _ROOM_LOCK:
                    cached = _ROOM_CACHE.get(room)
                    if cached and time.time() - cached[0] < 25:
                        return self._send_json(cached[1])
            repo = BTC_REPO if room == "bitcoin" else GOLD_REPO
            s_whale = "trader-whale/whale.py" if room == "bitcoin" else "trader-gold-whale/gold_whale.py"
            s_analyst = "trader-btc-analyst/btc_analyst.py" if room == "bitcoin" else "trader-gold-analyst/gold_analyst.py"
            def _exec(script, extra):
                try:
                    p = subprocess.run([sys.executable, str(repo / script), *extra], cwd=str(repo), capture_output=True, text=True, timeout=25)
                    return {"ok": p.returncode == 0, "data": json.loads(p.stdout) if p.stdout.strip() else None, "error": p.stderr.strip() or None}
                except Exception as e:
                    return {"ok": False, "data": None, "error": str(e)}
            with ThreadPoolExecutor(max_workers=3) as ex:
                fw = ex.submit(_exec, s_whale, ["--user-agent", SEC_UA, "--json"])
                fa = ex.submit(_exec, s_analyst, ["--json"])
                sym = "BTC-USD" if room == "bitcoin" else "GC=F"
                f9 = ex.submit(
                    analyze_symbol,
                    sym,
                    5000.0,
                    50.0,
                    "pct:1.5" if room == "bitcoin" else "pct:1",
                    "1R",
                    10000,
                    True,
                    "icmarkets-ctrader",
                    repo,
                    force_refresh,
                )
                payload = {
                    "room": room,
                    "symbol": sym,
                    "repo": f"paemeekorn2540-bit/{repo.name}",
                    "repo_url": f"https://github.com/paemeekorn2540-bit/{repo.name}",
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "whale": fw.result(),
                    "analyst": fa.result(),
                    "analysis": f9.result(),
                }
            with _ROOM_LOCK:
                _ROOM_CACHE[room] = (time.time(), payload)
            return self._send_json(payload)

        if path == "/api/analyze":
            symbol = (qs.get("symbol", ["TSLA"])[0]).strip().upper()
            try:
                budget = float(qs.get("budget", ["5000"])[0])
                max_loss = float(qs.get("max_loss", ["50"])[0])
                replays = int(qs.get("replays", ["10000"])[0])
            except ValueError:
                return self._send_json({"error": "invalid numeric parameter"}, status=400)
            stop_rule = qs.get("stop", ["or-mid"])[0]
            target_rule = qs.get("target", ["1R"])[0]
            force_refresh = qs.get("refresh", ["0"])[0] in ("1", "true", "yes")
            if stop_rule not in ("or-mid", "or-low", "1%", "2%", "3%"):
                stop_rule = "or-mid"
            if target_rule not in ("1R", "1.5R", "2R", "3R"):
                target_rule = "1R"
            replays = min(10000, max(1000, replays))
            data = analyze_symbol(symbol, budget=budget, max_loss=max_loss, stop_rule=stop_rule, target_rule=target_rule, replays=replays, force_refresh=force_refresh)
            return self._send_json(data, status=400 if "error" in data else 200)

        self.send_error(404, "Not found")


if __name__ == "__main__":
    # Warm universe cache on startup
    u = load_universe()
    print(f"Day Trader Homeroom server listening on http://127.0.0.1:{PORT} ({len(u)} US stocks loaded)", flush=True)
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), HomeroomHandler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
