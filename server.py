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
from urllib.parse import parse_qs, quote, urlparse
import json
import math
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
SCAN_DAILY_FILE = TRADER_DIR / "scan-daily.json"
JOURNAL_FILE = TRADER_DIR / "journal.json"
HOMEROOM_HTML = ROOT / "Homeroom.html"
SEC_UA = os.environ.get("SEC_USER_AGENT", "DayTraderHomeroom research@example.com")
NY = ZoneInfo("America/New_York")
ICT = ZoneInfo("Asia/Bangkok")

PORT = int(os.environ.get("HOMEROOM_PORT", "8765"))

# Caches
_UNIVERSE_CACHE = None
_UNIVERSE_MTIME = None
_UNIVERSE_LOCK = threading.Lock()
_ANALYZE_CACHE = {}  # key -> (ts, data)
_ANALYZE_LOCK = threading.Lock()
_ROOM_CACHE = {}  # room -> (ts, data)
_ROOM_LOCK = threading.Lock()
_PELOSI_CACHE = {"ts": 0.0, "data": None}
_PELOSI_LOCK = threading.Lock()
_JOURNAL_LOCK = threading.Lock()


def _load_scan_hits():
    """Load full daily scan hits from trader/scan-daily.json if present, marking top-40 featured hits from Homeroom.html."""
    featured_map = {}
    if HOMEROOM_HTML.exists():
        txt = HOMEROOM_HTML.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"const SCAN=(\{.*?\});", txt)
        if m:
            try:
                scan = json.loads(m.group(1))
                for h in scan.get("hits", []):
                    sym = str(h[0]).upper()
                    featured_map[sym] = {
                        "price": h[1],
                        "rsi": h[2],
                        "setups": list(h[3] or []),
                        "featured": True,
                    }
            except Exception:
                pass
    hits_map = dict(featured_map)
    if SCAN_DAILY_FILE.exists():
        try:
            full = json.loads(SCAN_DAILY_FILE.read_text(encoding="utf-8"))
            for h in full.get("hits", []):
                sym = str(h.get("symbol", "")).upper()
                if not sym:
                    continue
                hits_map[sym] = {
                    "price": h.get("price"),
                    "rsi": h.get("rsi"),
                    "setups": list(h.get("setups") or []),
                    "featured": sym in featured_map,
                }
        except Exception:
            pass
    return hits_map


def _scan_mtime():
    return (
        UNIVERSE_FILE.stat().st_mtime if UNIVERSE_FILE.exists() else 0.0,
        SCAN_DAILY_FILE.stat().st_mtime if SCAN_DAILY_FILE.exists() else 0.0,
    )


_CHINA_ETFS = {
    "KWEB": "KraneShares CSI China Internet ETF",
    "FXI": "iShares China Large-Cap ETF",
    "MCHI": "iShares MSCI China ETF",
    "ASHR": "Xtrackers Harvest CSI 300 China A-Shares ETF",
    "ASHS": "Xtrackers Harvest CSI 500 China A-Shares Small Cap ETF",
    "YINN": "Direxion Daily FTSE China Bull 3X Shares ETF",
    "YANG": "Direxion Daily FTSE China Bear 3X Shares ETF",
    "CWEB": "Direxion Daily CSI China Internet Index Bull 2X Shares ETF",
    "CHIQ": "Global X MSCI China Consumer Discretionary ETF",
    "GXC": "SPDR S&P China ETF",
    "CXSE": "WisdomTree China ex-State-Owned Enterprises Fund ETF",
    "KBA": "KraneShares Bosera MSCI China A 50 Connect Index ETF",
    "CNYA": "iShares MSCI China A ETF",
    "PGJ": "Invesco Golden Dragon China ETF",
    "EWH": "iShares MSCI Hong Kong ETF",
    "FLCH": "Franklin FTSE China ETF",
    "FLHK": "Franklin FTSE Hong Kong ETF",
    "CHAU": "Direxion Daily CSI 300 China A Share Bull 2X Shares ETF",
    "CHAD": "Direxion Daily CSI 300 China A Share Bear 1X Shares ETF",
    "KALL": "KraneShares MSCI All China Index ETF",
    "KFYP": "KraneShares CICC China 5G & Semiconductor Index ETF",
    "CNXT": "VanEck ChiNext ETF",
    "ECNS": "iShares MSCI China Small-Cap ETF",
}

_CHINA_TICKERS = {
    # Core Webull-tradable China & Hong Kong ADRs / US-listed China stocks
    "BABA", "PDD", "JD", "BIDU", "NIO", "XPEV", "LI", "FUTU", "TCOM", "NTES", "BILI", "BEKE",
    "ZTO", "YUMC", "HTHT", "MNSO", "TAL", "EDU", "VIPS", "QFIN", "TIGR", "IQ", "WB", "ATHM",
    "BZ", "DQ", "FINV", "GDS", "GOTU", "HUYA", "JKS", "KC", "LU", "MOMO", "NOAH",
    "RLX", "SOHU", "TUYA", "VNET", "XNET", "YMM", "YSG", "ZH", "ZLAB",
    "LEGN", "HCM", "BZUN", "CHA", "DAO", "DOYU", "EH", "GHG", "JFIN", "KNDI",
    "LX", "NIU", "RERE", "STG", "TOUR", "UXIN", "VIOT", "WDH", "YRD", "AMTD",
    "ATAT", "CHSN", "DDL", "DSWL", "FENG", "GTEC", "HOLO", "JG", "PONY", "WRD",
    "TME", "JOYY",
    # Added Webull-tradable China & HK ADRs / renamed tickers present in universe.txt
    "HSAI", "ONC", "NBP", "AIFU", "CAN", "API", "ZKH", "LOT", "MLCO", "HDL",
    "ZEPP", "XYF", "HKD", "AAPG", "AACG", "CMCM", "SY", "YI", "HUIZ", "IH",
    "YB", "NAAS", "FLX", "UCL", "CANG", "THCH", "TDF", "MOGU", "LITB", "COE",
    "FEDU", "NCTY", "YQ", "YJ", "CNF", "ADAG", "BNR", "JFU", "KRKR", "WIMI",
    "JYD", "TOP",
    # China & Hong Kong ETFs tradable on Webull
    *_CHINA_ETFS.keys(),
}
_CHINA_NAME_RE = re.compile(
    r"\b(china|chinese|hong kong|hang seng|shanghai|shenzhen|beijing|guangzhou|csi 300|ftse china|msci china|golden dragon|h-shares)\b",
    re.I,
)
_EX_CHINA_RE = re.compile(r"\bex[\s-]*china\b", re.I)


def _is_china_stock(symbol, name):
    if symbol in _CHINA_TICKERS:
        return True
    if name and _CHINA_NAME_RE.search(name) and not _EX_CHINA_RE.search(name):
        return True
    return False


def load_universe():
    global _UNIVERSE_CACHE, _UNIVERSE_MTIME
    mt = _scan_mtime()
    with _UNIVERSE_LOCK:
        if _UNIVERSE_CACHE is not None and _UNIVERSE_MTIME == mt:
            return _UNIVERSE_CACHE
        hits_map = _load_scan_hits()
        rows = []
        seen = set()
        if UNIVERSE_FILE.exists():
            for line in UNIVERSE_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
                if "|" not in line:
                    continue
                sym, name = line.split("|", 1)
                sym = sym.strip().upper()
                name = name.strip()
                if not sym:
                    continue
                seen.add(sym)
                h = hits_map.get(sym)
                rows.append({
                    "symbol": sym,
                    "name": name,
                    "market": "china" if _is_china_stock(sym, name) else "us",
                    "is_etf": sym in _CHINA_ETFS,
                    "hit": bool(h),
                    "featured": bool(h and h.get("featured")),
                    "price": h["price"] if h else None,
                    "rsi": h["rsi"] if h else None,
                    "setups": h["setups"] if h else [],
                })
        # Inject Webull-tradable China/HK ETFs not present in universe.txt
        for sym, name in _CHINA_ETFS.items():
            if sym in seen:
                continue
            seen.add(sym)
            h = hits_map.get(sym)
            rows.append({
                "symbol": sym,
                "name": name,
                "market": "china",
                "is_etf": True,
                "hit": bool(h),
                "featured": bool(h and h.get("featured")),
                "price": h["price"] if h else None,
                "rsi": h["rsi"] if h else None,
                "setups": h["setups"] if h else [],
            })
        # Put featured top-40 first, then other scanned hits, then rest of universe
        rows.sort(key=lambda r: (0 if r["featured"] else (1 if r["hit"] else 2), r["symbol"]))
        _UNIVERSE_CACHE = rows
        _UNIVERSE_MTIME = mt
        return rows


def _compute_combos(rows):
    buckets = {}
    for r in rows:
        su = tuple(sorted(set(r.get("setups") or [])))
        if len(su) >= 2:
            buckets.setdefault(su, []).append(r["symbol"])
    out = []
    for k, syms in sorted(buckets.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        out.append({"setups": list(k), "count": len(syms), "sample": syms[:5]})
    return out


def _read_journal():
    with _JOURNAL_LOCK:
        if not JOURNAL_FILE.exists():
            return []
        try:
            data = json.loads(JOURNAL_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []


def _write_journal(entries):
    with _JOURNAL_LOCK:
        TRADER_DIR.mkdir(parents=True, exist_ok=True)
        tmp = JOURNAL_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, JOURNAL_FILE)


def _journal_stats(entries):
    total = len(entries)
    wins = sum(1 for e in entries if float(e.get("pnl_usd", 0)) > 0)
    losses = sum(1 for e in entries if float(e.get("pnl_usd", 0)) < 0)
    breakeven = total - wins - losses
    win_rate = round(100.0 * wins / total, 1) if total else 0.0
    total_pnl = round(sum(float(e.get("pnl_usd", 0)) for e in entries), 2)
    avg_r = round(sum(float(e.get("r_multiple", 0)) for e in entries) / total, 3) if total else 0.0
    gross_profit = sum(float(e.get("pnl_usd", 0)) for e in entries if float(e.get("pnl_usd", 0)) > 0)
    gross_loss = abs(sum(float(e.get("pnl_usd", 0)) for e in entries if float(e.get("pnl_usd", 0)) < 0))
    profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else None

    ordered = sorted(entries, key=lambda e: (str(e.get("date", "")), str(e.get("created_at", ""))))
    cum_r = 0.0
    cum_pnl = 0.0
    peak_r = 0.0
    max_dd_r = 0.0
    curve = []
    for idx, e in enumerate(ordered, 1):
        cum_r += float(e.get("r_multiple", 0))
        cum_pnl += float(e.get("pnl_usd", 0))
        if cum_r > peak_r:
            peak_r = cum_r
        dd = peak_r - cum_r
        if dd > max_dd_r:
            max_dd_r = dd
        curve.append({
            "idx": idx,
            "date": e.get("date", ""),
            "symbol": e.get("symbol", ""),
            "cum_r": round(cum_r, 3),
            "cum_pnl": round(cum_pnl, 2),
        })
    return {
        "total": total,
        "wins": wins,
        "losses": losses,
        "breakeven": breakeven,
        "win_rate": win_rate,
        "avg_r": avg_r,
        "total_pnl": total_pnl,
        "profit_factor": profit_factor,
        "max_drawdown_r": round(max_dd_r, 2),
        "equity_curve": curve,
    }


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
    is_24h = symbol.endswith("-USD") or symbol.endswith("=F")
    yahoo_sym = symbol if is_24h else symbol.replace(".", "-")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(yahoo_sym, safe='-=')}?range=5d&interval=5m"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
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

    _localize_analysis_th(result)
    with _ANALYZE_LOCK:
        _ANALYZE_CACHE[cache_key] = (time.time(), result)
    return result


_TH_CACHE = {}
_TH_LOCK = threading.Lock()

_VERDICT_HEAD_TH = {
    "Close to a coin flip": "สูสีมาก (ใกล้เคียง 50/50)",
    "Close to break-even": "ใกล้จุดคุ้มทุน",
    "Leans toward the target": "เอียงไปทางถึงเป้าทำกำไร",
    "Leans toward the stop": "เอียงไปทางโดนจุดตัดขาดทุน",
    "Strongly toward the target": "ได้เปรียบชัดไปทางถึงเป้าทำกำไร",
    "Strongly toward the stop": "เสียเปรียบชัดไปทางโดนจุดตัดขาดทุน",
    "Target beats stop": "โอกาสถึงเป้าสูงกว่าโดนตัดขาดทุน",
    "Stop beats target": "โอกาสโดนตัดขาดทุนสูงกว่าถึงเป้า",
}
_VERDICT_1R_RE = re.compile(
    r"^([^:]+):\s*target first\s+([0-9.]+)\s*%\s*vs\s*stop first\s+([0-9.]+)\s*%\.?$",
    re.I,
)
_VERDICT_NR_RE = re.compile(
    r"^([^:]+):\s*at\s+([0-9.]+)R\s+the target has to come first in\s+([0-9.]+)\s*%\s+of the replays that hit one side;\s*it did in\s+([0-9.]+)\s*%\s*\(target first\s+([0-9.]+)\s*%\s*vs\s*stop first\s+([0-9.]+)\s*%\)\.?$",
    re.I,
)
_VERDICT_NONE_RE = re.compile(
    r"^No replay reached the target or the stop by\s+(.+?):\s*the price at\s+(.+?)\s+decides every one\.?$",
    re.I,
)

_FINANCE_PRE_NORM = [
    (re.compile(r"\bshort interest\b", re.I), "short-selling positions"),
    (re.compile(r"\bopen interest\b", re.I), "open futures contracts"),
    (re.compile(r"\bshort squeeze\b", re.I), "short-covering rally"),
    (re.compile(r"\bbraces for\b", re.I), "prepares for"),
    (re.compile(r"\bbrace for\b", re.I), "prepare for"),
    (re.compile(r"\bfunding rate\b", re.I), "futures funding fee rate"),
    (re.compile(r"\bput/call\b", re.I), "Put/Call options"),
]


def _pre_normalize_finance_en(text):
    out = text
    for pat, repl in _FINANCE_PRE_NORM:
        out = pat.sub(repl, out)
    return out


def _format_verdict_th(text):
    if not text or not isinstance(text, str):
        return None
    s = text.strip()
    m = _VERDICT_1R_RE.match(s)
    if m:
        raw_head, pt, ps = m.group(1).strip(), m.group(2), m.group(3)
        head_th = next((v for k, v in _VERDICT_HEAD_TH.items() if k.lower() == raw_head.lower()), None)
        if head_th:
            return f"{head_th}: ถึงเป้าก่อน {pt}% เทียบกับโดนจุดตัดขาดทุนก่อน {ps}%"
    m = _VERDICT_NR_RE.match(s)
    if m:
        raw_head, r_val, even, share, pt, ps = (m.group(i).strip() for i in range(1, 7))
        head_th = next((v for k, v in _VERDICT_HEAD_TH.items() if k.lower() == raw_head.lower()), None)
        if head_th:
            return (
                f"{head_th}: ที่เป้า {r_val}R ต้องถึงเป้าก่อนอย่างน้อย {even}% ของรอบที่ชนฝั่งใดฝั่งหนึ่ง "
                f"แต่ทำได้จริง {share}% (ถึงเป้าก่อน {pt}% เทียบกับโดนจุดตัดขาดทุนก่อน {ps}%)"
            )
    m = _VERDICT_NONE_RE.match(s)
    if m:
        until = m.group(1).strip()
        return f"ไม่มีรอบจำลองใดชนเป้าหรือจุดตัดขาดทุนก่อน {until}: ราคาปิด ณ {until} เป็นตัวตัดสินทุกรอบ"
    return None


def _format_entry_reason_th(text):
    if not text or not isinstance(text, str):
        return None
    s = text.strip()
    m = re.match(r"^the\s+([0-9:]+)\s+bar closed above the range high$", s, re.I)
    if m:
        return f"แท่งเทียนเวลา {m.group(1)} น. (ET) ปิดทะลุขอบบนกรอบเปิดตลาด (ORB)"
    m = re.match(r"^the\s+([0-9:]+)\s+bar closed above the level$", s, re.I)
    if m:
        return f"แท่งเทียนเวลา {m.group(1)} น. (ET) ปิดทะลุแนวต้านที่กำหนด"
    m = re.match(
        r"^no close above the range high \$([0-9.,]+) by ([0-9:]+), the last time for a new entry(.*)$",
        s,
        re.I,
    )
    if m:
        extra = " (ตลาดปิดเร็ว 13:00 น. ET)" if "early close" in m.group(3).lower() else ""
        return f"ไม่มีแท่งเทียนปิดเหนือขอบบนกรอบเปิดตลาด ${m.group(1)} ภายในเวลา {m.group(2)} น. ET (หมดเวลาเข้าซื้อ){extra}"
    m = re.match(
        r"^no close above \$([0-9.,]+) by ([0-9:]+), the last time for a new entry(.*)$",
        s,
        re.I,
    )
    if m:
        extra = " (ตลาดปิดเร็ว 13:00 น. ET)" if "early close" in m.group(3).lower() else ""
        return f"ไม่มีแท่งเทียนปิดเหนือระดับ ${m.group(1)} ภายในเวลา {m.group(2)} น. ET (หมดเวลาเข้าซื้อ){extra}"
    m = re.match(r"^the NYSE is closed today \((.+)\)$", s, re.I)
    if m:
        return f"ตลาดหุ้นสหรัฐ (NYSE) ปิดทำการวันนี้ ({m.group(1)})"
    m = re.match(r"^the NYSE opens at 9:30(?: and the (\d+)-minute range is set at ([0-9:]+))?$", s, re.I)
    if m:
        if m.group(1) and m.group(2):
            return f"ตลาดหุ้นสหรัฐเปิด 09:30 น. ET และจะครบกรอบ {m.group(1)} นาทีเวลา {m.group(2)} น. ET"
        return "ตลาดหุ้นสหรัฐเปิดทำการเวลา 09:30 น. ET"
    m = re.match(r"^(\d+) of (\d+) range bars closed; the range is set at ([0-9:]+)$", s, re.I)
    if m:
        return f"ปิดแท่งกรอบเปิดตลาดแล้ว {m.group(1)}/{m.group(2)} แท่ง (ครบกรอบเวลา {m.group(3)} น. ET)"
    if s.lower() == "yahoo sent no bars for the opening range":
        return "ยังไม่มีข้อมูลแท่งเทียนกรอบเปิดตลาดจาก Yahoo Finance"
    m = re.match(r"^Yahoo sent no bars for (.+?) yet$", s, re.I)
    if m:
        return f"ยังไม่มีข้อมูลแท่งเทียนของวันที่ {m.group(1)} จาก Yahoo Finance"
    m = re.match(
        r"^the ([0-9:]+) bar closed above at \$([0-9.,]+) but on ([0-9.]+)x the range's volume, under your ([0-9.]+)x$",
        s,
        re.I,
    )
    if m:
        return f"แท่งเทียน {m.group(1)} น. ปิดทะลุที่ ${m.group(2)} แต่วอลุ่มเพียง {m.group(3)}x ของเฉลี่ยกรอบ (ต่ำกว่าเกณฑ์ {m.group(4)}x)"
    m = re.match(
        r"^the ([0-9:]+) bar closed above at \$([0-9.,]+), but no entries before ([0-9:]+) \(config\)$",
        s,
        re.I,
    )
    if m:
        return f"แท่งเทียน {m.group(1)} น. ปิดทะลุที่ ${m.group(2)} แต่ยังไม่ถึงเวลาอนุญาตเข้าซื้อ ({m.group(3)} น. ET)"
    m = re.match(
        r"^last close \$([0-9.,]+) \(([0-9:]+) bar\), \$([0-9.,]+) (under|over) (the range high|the level) \$([0-9.,]+) \(([+-]?[0-9.]+)%\)$",
        s,
        re.I,
    )
    if m:
        rel = "ต่ำกว่า" if m.group(4).lower() == "under" else "สูงกว่า"
        ref_lbl = "ขอบบนกรอบเปิดตลาด" if "range" in m.group(5).lower() else "ระดับแนวต้าน"
        return f"ราคาล่าสุด ${m.group(1)} (แท่ง {m.group(2)} น.) {rel}{ref_lbl} ${m.group(6)} อยู่ ${m.group(3)} ({m.group(7)}%)"
    return None


def _translate_th(text, finance_norm=False):
    if not text or not isinstance(text, str):
        return ""
    s = text.strip()
    if not s:
        return ""
    # Skip if already mostly Thai
    if sum(1 for ch in s if "\u0e00" <= ch <= "\u0e7f") >= max(3, len(s) // 5):
        return s
    query_text = _pre_normalize_finance_en(s) if finance_norm else s
    cache_key = ("fn:" if finance_norm else "raw:") + s
    with _TH_LOCK:
        hit = _TH_CACHE.get(cache_key)
        if hit is not None:
            return hit
    try:
        url = (
            "https://translate.googleapis.com/translate_a/single"
            f"?client=gtx&sl=en&tl=th&dt=t&q={quote(query_text[:400])}"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        out = "".join(part[0] for part in (data[0] or []) if part and part[0]).strip()
        if out:
            with _TH_LOCK:
                if len(_TH_CACHE) > 2000:
                    _TH_CACHE.clear()
                _TH_CACHE[cache_key] = out
            return out
    except Exception:
        pass
    return s


def _localize_analysis_th(result):
    """Auto-translate top news headlines & skill verdicts into Thai in parallel (cached, non-blocking fallback)."""
    skills = result.get("skills") or {}
    tasks = []  # list of (target_dict, target_key, source_text, finance_norm)

    nw_items = ((skills.get("news") or {}).get("data") or {}).get("items") or []
    for it in nw_items[:6]:
        if isinstance(it, dict) and it.get("title") and not it.get("title_th"):
            tasks.append((it, "title_th", it["title"], True))

    tm_data = (skills.get("timemachine") or {}).get("data")
    if isinstance(tm_data, dict) and tm_data.get("verdict") and not tm_data.get("verdict_th"):
        local_v = _format_verdict_th(tm_data["verdict"])
        if local_v:
            tm_data["verdict_th"] = local_v
        else:
            tasks.append((tm_data, "verdict_th", tm_data["verdict"], True))

    en_data = (skills.get("entry") or {}).get("data")
    if isinstance(en_data, dict) and en_data.get("reason") and not en_data.get("reason_th"):
        local_r = _format_entry_reason_th(en_data["reason"])
        if local_r:
            en_data["reason_th"] = local_r
        else:
            tasks.append((en_data, "reason_th", en_data["reason"], True))

    if not tasks:
        return result

    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [(d, k, ex.submit(_translate_th, txt, fn)) for d, k, txt, fn in tasks]
        for d, k, f in futs:
            try:
                d[k] = f.result(timeout=4.0)
            except Exception:
                pass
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
            market = (qs.get("market", ["all"])[0]).strip().lower()
            if market not in ("all", "us", "china"):
                market = "all"
            only_hits = qs.get("only_hits", ["0"])[0] in ("1", "true", "yes")
            only_scanned = qs.get("only_scanned", ["0"])[0] in ("1", "true", "yes")
            setup = (qs.get("setup", [""])[0]).strip()
            match_mode = (qs.get("match", ["all"])[0]).strip().lower()
            if match_mode not in ("all", "any"):
                match_mode = "all"
            try:
                min_setups = max(0, int(qs.get("min_setups", ["0"])[0]))
            except ValueError:
                min_setups = 0
            rsi_min = rsi_max = rsi_gt = rsi_lt = None
            if qs.get("rsi_min", [""])[0].strip():
                try:
                    v = float(qs["rsi_min"][0])
                    if math.isfinite(v):
                        rsi_min = v
                except ValueError:
                    pass
            if qs.get("rsi_max", [""])[0].strip():
                try:
                    v = float(qs["rsi_max"][0])
                    if math.isfinite(v):
                        rsi_max = v
                except ValueError:
                    pass
            if qs.get("rsi_gt", [""])[0].strip():
                try:
                    v = float(qs["rsi_gt"][0])
                    if math.isfinite(v):
                        rsi_gt = v
                except ValueError:
                    pass
            if qs.get("rsi_lt", [""])[0].strip():
                try:
                    v = float(qs["rsi_lt"][0])
                    if math.isfinite(v):
                        rsi_lt = v
                except ValueError:
                    pass
            try:
                page = max(1, int(qs.get("page", ["1"])[0]))
                limit = min(200, max(10, int(qs.get("limit", ["60"])[0])))
            except ValueError:
                page, limit = 1, 60

            us_total = sum(1 for r in rows if r.get("market") == "us")
            china_total = sum(1 for r in rows if r.get("market") == "china")
            china_hits = sum(1 for r in rows if r.get("market") == "china" and r.get("hit"))
            china_etf_count = sum(1 for r in rows if r.get("market") == "china" and r.get("is_etf"))

            market_rows = rows if market == "all" else [r for r in rows if r.get("market") == market]
            filtered = market_rows
            if only_hits:
                filtered = [r for r in filtered if r.get("featured")]
            if only_scanned:
                filtered = [r for r in filtered if r.get("hit")]
            if min_setups > 0:
                filtered = [r for r in filtered if len(r.get("setups") or []) >= min_setups]
            if rsi_min is not None:
                filtered = [r for r in filtered if r.get("rsi") is not None and float(r["rsi"]) >= rsi_min]
            if rsi_max is not None:
                filtered = [r for r in filtered if r.get("rsi") is not None and float(r["rsi"]) <= rsi_max]
            if rsi_gt is not None:
                filtered = [r for r in filtered if r.get("rsi") is not None and float(r["rsi"]) > rsi_gt]
            if rsi_lt is not None:
                filtered = [r for r in filtered if r.get("rsi") is not None and float(r["rsi"]) < rsi_lt]
            if setup:
                wanted = [s.strip() for s in setup.split(",") if s.strip()]
                if wanted:
                    if match_mode == "all":
                        filtered = [r for r in filtered if all(w in r["setups"] for w in wanted)]
                    else:
                        filtered = [r for r in filtered if any(w in r["setups"] for w in wanted)]
            if q:
                # Exact ticker prefix matches first, then substring in symbol or name
                starts = [r for r in filtered if r["symbol"].lower().startswith(q)]
                others = [r for r in filtered if not r["symbol"].lower().startswith(q) and (q in r["symbol"].lower() or q in r["name"].lower())]
                filtered = starts + others

            total = len(filtered)
            start = (page - 1) * limit
            items = filtered[start : start + limit]
            combos = _compute_combos(market_rows)
            return self._send_json({
                "total": total,
                "market": market,
                "universe_total": len(rows),
                "us_total": us_total,
                "china_total": china_total,
                "china_hits": china_hits,
                "china_etf_count": china_etf_count,
                "hits_featured": sum(1 for r in market_rows if r.get("featured")),
                "hits_scanned": sum(1 for r in market_rows if r.get("hit")),
                "overlap_count": sum(1 for r in market_rows if len(r.get("setups") or []) >= 2),
                "combos": combos,
                "match": match_mode,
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
            if not (math.isfinite(budget) and math.isfinite(max_loss)) or budget <= 0 or max_loss <= 0:
                return self._send_json({"error": "งบพอร์ตและขาดทุนสูงสุดต่อไม้ต้องมากกว่า 0"}, status=400)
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

        if path == "/api/journal":
            room_f = (qs.get("room", [""])[0]).strip().lower()
            broker_f = (qs.get("broker", [""])[0]).strip().lower()
            entries = _read_journal()
            if room_f:
                entries = [e for e in entries if str(e.get("room", "")).lower() == room_f]
            if broker_f:
                entries = [e for e in entries if broker_f in str(e.get("broker", "")).lower()]
            return self._send_json({"entries": entries, "stats": _journal_stats(entries)})

        self.send_error(404, "Not found")

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/journal":
            return self._send_json({"error": "not found"}, status=404)
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self._send_json({"error": "invalid content-length"}, status=400)
        if length <= 0 or length > 65536:
            return self._send_json({"error": "invalid payload size"}, status=400)
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return self._send_json({"error": "invalid JSON body"}, status=400)
        if not isinstance(body, dict):
            return self._send_json({"error": "JSON object required"}, status=400)

        sym = re.sub(r"[^A-Z0-9.\-=/]", "", str(body.get("symbol", "")).strip().upper())
        if not sym or len(sym) > 16:
            return self._send_json({"error": "invalid symbol"}, status=400)
        room = str(body.get("room", "stocks")).strip().lower()
        if room not in ("stocks", "bitcoin", "gold"):
            room = "stocks"
        broker = str(body.get("broker", "Webull" if room == "stocks" else "IC Markets")).strip()[:32] or "Webull"
        mode = str(body.get("mode", "PAPER")).strip().upper()
        if mode not in ("PAPER", "LIVE"):
            mode = "PAPER"
        side = str(body.get("side", "LONG")).strip().upper()
        if side not in ("LONG", "SHORT"):
            side = "LONG"
        date_str = str(body.get("date", "")).strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_str):
            date_str = datetime.now(ICT).strftime("%Y-%m-%d")
        try:
            entry_px = float(body.get("entry"))
            stop_px = float(body.get("stop"))
            exit_px = float(body.get("exit"))
            qty = float(body.get("qty"))
        except (TypeError, ValueError):
            return self._send_json({"error": "entry, stop, exit, and qty must be valid numbers"}, status=400)
        if not all(math.isfinite(x) for x in (entry_px, stop_px, exit_px, qty)):
            return self._send_json({"error": "ราคาและจำนวนต้องเป็นตัวเลขที่ถูกต้อง"}, status=400)
        if entry_px <= 0 or stop_px <= 0 or exit_px <= 0 or qty <= 0:
            return self._send_json({"error": "ราคาเข้า จุดตัดขาดทุน ราคาออก และจำนวนต้องมากกว่า 0"}, status=400)
        if stop_px == entry_px:
            return self._send_json({"error": "จุดตัดขาดทุน (Stop) ต้องไม่เท่ากับราคาเข้าซื้อ"}, status=400)
        if side == "LONG" and stop_px >= entry_px:
            return self._send_json({"error": "ฝั่งซื้อ (Long) จุดตัดขาดทุนต้องต่ำกว่าราคาเข้าซื้อ"}, status=400)
        if side == "SHORT" and stop_px <= entry_px:
            return self._send_json({"error": "ฝั่งขาย (Short) จุดตัดขาดทุนต้องสูงกว่าราคาเข้าซื้อ"}, status=400)

        sign = 1.0 if side == "LONG" else -1.0
        risk_per_unit = abs(entry_px - stop_px)
        pnl_usd = round(sign * (exit_px - entry_px) * qty, 2)
        risk_usd = round(risk_per_unit * qty, 2)
        r_mult = round((sign * (exit_px - entry_px)) / risk_per_unit, 2) if risk_per_unit > 0 else 0.0

        entries = _read_journal()
        rec = {
            "id": f"tr_{int(time.time() * 1000)}_{len(entries) + 1}",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "date": date_str,
            "room": room,
            "broker": broker,
            "mode": mode,
            "symbol": sym,
            "side": side,
            "entry": entry_px,
            "stop": stop_px,
            "exit": exit_px,
            "qty": qty,
            "risk_usd": risk_usd,
            "pnl_usd": pnl_usd,
            "r_multiple": r_mult,
            "setup": str(body.get("setup", "")).strip()[:64],
            "note": str(body.get("note", "")).strip()[:300],
        }
        entries.append(rec)
        _write_journal(entries)
        return self._send_json({"ok": True, "entry": rec, "entries": entries, "stats": _journal_stats(entries)}, status=201)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/journal":
            return self._send_json({"error": "not found"}, status=404)
        qs = parse_qs(parsed.query)
        tid = (qs.get("id", [""])[0]).strip()
        if not tid:
            return self._send_json({"error": "missing id"}, status=400)
        entries = _read_journal()
        kept = [e for e in entries if e.get("id") != tid]
        _write_journal(kept)
        return self._send_json({"ok": True, "removed": len(entries) - len(kept), "entries": kept, "stats": _journal_stats(kept)})


if __name__ == "__main__":
    # Warm universe cache on startup
    u = load_universe()
    print(f"Day Trader Homeroom server listening on http://127.0.0.1:{PORT} ({len(u)} US stocks loaded)", flush=True)
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), HomeroomHandler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
