# -*- coding: utf-8 -*-
"""
Live 09:15~15:00 call auction ranker & 8-checkpoint intraday exit monitor.
Uses public Tencent Finance real-time quotes (with EastMoney fallback).
"""

import datetime
import json
import os
import time
import urllib.parse
import urllib.request
from typing import Dict, List, Tuple

from .data_sources import fetch_quotes


def normalize_bark_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    parsed = urllib.parse.urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return ""
    segs = [s for s in parsed.path.split("/") if s]
    return f"{parsed.scheme}://{parsed.netloc}/{segs[0]}" if segs else ""


def send_bark(notif_cfg: dict, title: str, body: str, level: str = "timeSensitive") -> Tuple[bool, str]:
    if not notif_cfg.get("bark_enabled"):
        return False, "disabled"
    url = normalize_bark_url(str(notif_cfg.get("bark_url") or ""))
    if not url:
        return False, "empty_url"
    payload = {
        "title": title,
        "body": body,
        "group": notif_cfg.get("bark_group", "lhb-gap-relay"),
        "level": level,
        "isArchive": 1,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": "lhb-gap-relay/0.1"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            return True, resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        return False, str(e)


def calc_limits(code: str, name: str, pre_close: float) -> Tuple[float, float]:
    name_up = (name or "").upper()
    if code.startswith(("30", "688", "689")):
        ratio = 1.20
    elif "ST" in name_up:
        ratio = 1.05
    else:
        ratio = 1.10
    return round(pre_close * ratio + 1e-8, 2), round(pre_close * (2.0 - ratio) + 1e-8, 2)


def evaluate_auction_candidate(
    meta: dict,
    q: dict,
    fl: dict,
    is_final: bool,
    today_str: str = "",
    check_today: bool = False,
) -> dict:
    if check_today and today_str and len(str(q.get("ts") or "")) >= 8 and str(q["ts"])[:8] != today_str:
        return {
            "meta": meta,
            "code": meta["code"],
            "name": q.get("name") or meta["name"],
            "open_p": 0.0,
            "today_hi": meta["today_high_limit"],
            "open_gap_pct": 0.0,
            "vol_hands": 0.0,
            "amt_wan": 0.0,
            "call_turnover_pct": 0.0,
            "qualified": False,
            "status": "stale/no today quote",
        }

    pre_close = q["pre_close"] if q["pre_close"] > 0 else meta["prev_close"]
    today_hi = round(pre_close * 1.10 + 1e-8, 2)
    ref_hi = meta["yesterday_high_limit"] if abs(pre_close - meta["prev_close"]) <= 0.02 else pre_close
    min_open = round(ref_hi * (1.0 + float(fl["min_open_gap_pct"]) / 100.0) + 1e-8, 2)

    if is_final:
        open_p = q["open"] if q["open"] > 0 else q["price"]
        vol_hands = q["vol_hands"]
    else:
        open_p = q["open"] if q["open"] > 0 else (q["bid1"] if q["bid1"] > 0 else q["price"])
        vol_hands = q["vol_hands"] if q["vol_hands"] > 0 else (
            q["bid1_v"] if (q["bid1"] > 0 and abs(q["bid1"] - q["ask1"]) < 1e-6) else 0.0
        )

    amt_wan = q["amt_wan"] if q["amt_wan"] > 0 else (vol_hands * 100.0 * open_p / 10000.0)
    open_gap_pct = ((open_p / ref_hi) - 1.0) * 100.0 if (ref_hi > 0 and open_p > 0) else 0.0
    float_share = float(meta.get("float_share") or 0.0)
    call_to = (vol_hands * 100.0 / float_share * 100.0) if float_share > 0 else 0.0

    gap_ok = (open_p >= min_open - 1e-6) and (open_p < today_hi - 1e-6)
    to_ok = call_to >= float(fl["min_call_turnover_pct"])
    amt_ok = amt_wan >= float(fl["min_call_amt_wan"])
    qualified = gap_ok and to_ok and amt_ok

    reasons: List[str] = []
    if open_p >= today_hi - 1e-6 and open_p > 0:
        reasons.append("limit-up open")
    elif open_p < min_open - 1e-6:
        reasons.append(f"gap {open_gap_pct:+.2f}% < +{fl['min_open_gap_pct']:.0f}%")
    if not to_ok:
        reasons.append(f"turn {call_to:.2f}% < {fl['min_call_turnover_pct']:.1f}%")
    if not amt_ok:
        reasons.append(f"amt {amt_wan:.0f}w < {fl['min_call_amt_wan']:.0f}w")

    return {
        "meta": meta,
        "code": meta["code"],
        "name": q.get("name") or meta["name"],
        "open_p": open_p,
        "today_hi": today_hi,
        "open_gap_pct": open_gap_pct,
        "vol_hands": vol_hands,
        "amt_wan": amt_wan,
        "call_turnover_pct": call_to,
        "qualified": qualified,
        "status": "OK" if qualified else "; ".join(reasons),
    }


def _print_table(evals: List[dict], title: str) -> None:
    print("\n" + "=" * 86)
    print(f"  {title}")
    print("=" * 86)
    print(f"{'Rk':>2s} | {'Code':6s} {'Name':8s} | {'Open':>7s} {'Gap%':>7s} {'Limit':>7s} | {'CallTO%':>7s} {'Amt(w)':>9s} | Status")
    print("-" * 86)
    ordered = sorted(evals, key=lambda x: (0 if x["qualified"] else 1, -x["call_turnover_pct"], x["code"]))
    for i, e in enumerate(ordered, 1):
        mark = "*" if e["qualified"] else " "
        print(
            f"{mark}{i:1d} | {e['code']:6s} {e['name'][:6]:8s} | "
            f"{e['open_p']:7.2f} {e['open_gap_pct']:+6.2f}% {e['today_hi']:7.2f} | "
            f"{e['call_turnover_pct']:6.2f}% {e['amt_wan']:9.1f} | {e['status']}"
        )


def run_monitor(
    watchlist_path: str,
    cfg: dict,
    holdings: List[str],
    interval: int = 3,
    dry_run: bool = False,
) -> None:
    if not os.path.exists(watchlist_path):
        raise FileNotFoundError(f"Watchlist not found: {watchlist_path}. Run screener first.")
    with open(watchlist_path, "r", encoding="utf-8") as f:
        wl_data = json.load(f)
    wl = wl_data.get("watchlist") or []
    fl = cfg["filters"]
    notif = cfg.get("notification") or {}
    max_pos = int(cfg.get("max_positions", 2))
    max_new = int(cfg.get("max_new_per_day", 1))
    buf_pct = float(cfg.get("buy_limit_buffer_pct", 1.8))
    sell_cps = cfg.get("sell_checkpoints") or ["11:00", "11:29", "13:00", "13:30", "14:00", "14:30", "14:45", "14:55"]
    sell_hhmm = [cp.replace(":", "")[:4] for cp in sell_cps]

    held_set = set(holdings)
    watch_codes = sorted(set([x["code"] for x in wl] + holdings))
    if not watch_codes:
        print("Watchlist and holdings are both empty.")
        return

    if dry_run:
        quotes, src = fetch_quotes(watch_codes)
        print(f"[dry-run] fetched {len(quotes)} quotes from {src}")
        if wl:
            evals = [evaluate_auction_candidate(m, quotes[m["code"]], fl, is_final=True) for m in wl if m["code"] in quotes]
            _print_table(evals, f"Snapshot from {src} (note: full-day volume outside 09:25)")
        for hc in holdings:
            q = quotes.get(hc)
            if not q or q["pre_close"] <= 0:
                continue
            hi, _ = calc_limits(hc, q["name"], q["pre_close"])
            print(f"  [hold] {hc} {q['name']} price={q['price']:.2f} limit={hi:.2f} sealed={q['price'] >= hi - 1e-6}")
        return

    auction_done = False
    checked_marks = set()
    sold_alerted = set()
    last_preview = 0.0

    print(f"Monitor started | watchlist={len(wl)} | holdings={holdings} | checkpoints={','.join(sell_cps)}")
    try:
        while True:
            now = datetime.datetime.now()
            today_str = now.strftime("%Y%m%d")
            hhmmss = now.strftime("%H%M%S")
            hhmm = now.strftime("%H%M")
            t_fmt = now.strftime("%H:%M:%S")

            if hhmmss < "091430":
                time.sleep(5)
                continue
            if hhmmss > "150100":
                print(f"[{t_fmt}] Market closed.")
                break
            if "113100" <= hhmmss < "125930":
                time.sleep(10)
                continue

            quotes, src = fetch_quotes(watch_codes)
            if not quotes:
                time.sleep(interval)
                continue

            if wl and "091500" <= hhmmss < "092500" and time.time() - last_preview >= max(3, interval):
                last_preview = time.time()
                evals = [evaluate_auction_candidate(m, quotes[m["code"]], fl, is_final=False, today_str=today_str, check_today=True) for m in wl if m["code"] in quotes]
                _print_table(evals, f"[{t_fmt}] Call Auction Preview ({src})")

            if wl and not auction_done and "092505" <= hhmmss <= "092959":
                if any(str(quotes.get(m["code"], {}).get("ts") or "")[:8] == today_str for m in wl) or hhmmss >= "092520":
                    auction_done = True
                    evals = [evaluate_auction_candidate(m, quotes[m["code"]], fl, is_final=True, today_str=today_str, check_today=True) for m in wl if m["code"] in quotes]
                    _print_table(evals, f"[{t_fmt}] 09:25 Final Call Auction ({src})")
                    passed = sorted([e for e in evals if e["qualified"] and e["code"] not in held_set], key=lambda x: (-x["call_turnover_pct"], x["code"]))
                    can_buy = min(max(0, max_pos - len(holdings)), max_new)
                    if can_buy <= 0:
                        send_bark(notif, "09:25 Max Positions", f"Holding {holdings}, skip new entry.")
                    elif passed:
                        top1 = passed[0]
                        lim_p = min(top1["today_hi"], round(top1["open_p"] * (1.0 + buf_pct / 100.0) + 1e-8, 2))
                        msg = f"TOP1 {top1['code']} {top1['name']} open={top1['open_p']:.2f} ({top1['open_gap_pct']:+.2f}%) callTO={top1['call_turnover_pct']:.2f}% lim<={lim_p:.2f}"
                        print(f"\n>>> [BUY SIGNAL] {msg}\n", flush=True)
                        send_bark(notif, f"09:25 BUY {top1['code']} {top1['name']}", msg)
                    else:
                        print(f"\n[{t_fmt}] No qualifying candidate today.\n", flush=True)

            if holdings and hhmmss >= "093000" and hhmm in sell_hhmm:
                cp_fmt = f"{hhmm[:2]}:{hhmm[2:]}"
                for hc in holdings:
                    if hc in sold_alerted or (hc, hhmm) in checked_marks:
                        continue
                    q = quotes.get(hc)
                    if not q or q["pre_close"] <= 0 or q["price"] <= 0:
                        continue
                    checked_marks.add((hc, hhmm))
                    hi, _ = calc_limits(hc, q["name"], q["pre_close"])
                    if q["price"] >= hi - 1e-6:
                        print(f"[{t_fmt}] [HOLD {cp_fmt}] {hc} {q['name']} sealed at {q['price']:.2f}", flush=True)
                    else:
                        sold_alerted.add(hc)
                        msg = f"{cp_fmt} {hc} {q['name']} price={q['price']:.2f} < limit={hi:.2f} -> SELL"
                        print(f"\n>>> [SELL ALERT] {msg}\n", flush=True)
                        send_bark(notif, f"SELL {cp_fmt} {hc} {q['name']}", msg)

            if not holdings and auction_done and hhmmss >= "093100":
                break
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nStopped by user.")
