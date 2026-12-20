# -*- coding: utf-8 -*-
"""
Pre-market Dragon-Tiger List gap-up relay screener (public online data, NO weekly trend filter).

Core rules:
  - Universe : Shanghai/Shenzhen Main Board non-ST non-delisting (00xxxx / 60xxxx), IPO > 5 days
  - T-1      : On Dragon-Tiger List with 1 or 2 consecutive limit-up closes
  - F1       : LHB net buy amount > min_lhb_net_wan (default 0)
  - F4       : Float market cap in [min_mv_yi, max_mv_yi] (default 3B ~ 10B RMB / 30~100亿)
  - F6       : T-1 close does not break prior 250-day forward-adjusted (qfq) high
  - Optional : exclude_yizi_tzi (default False; set True to drop yesterday yizi/T-zi limit-ups)
"""

import datetime
import json
import time
from typing import Dict, List, Tuple

from .data_sources import (
    fetch_daily_klines,
    fetch_lhb_for_date,
    fetch_recent_trading_dates,
)


def is_mainboard_clean(code: str, name: str) -> bool:
    """Return True for Shanghai/Shenzhen Main Board stocks excluding ST / delisting."""
    if not code.startswith(("00", "60")):
        return False
    name_up = (name or "").upper()
    if ("ST" in name_up) or ("退" in name_up):
        return False
    return True


def count_consecutive_limit_ups(bars: List[dict], limit_ratio: float = 1.10) -> int:
    """Count consecutive limit-up closes ending at bars[-1]."""
    boards = 0
    for b in reversed(bars[-10:]):
        pre = float(b.get("pre_close") or 0.0)
        cls = float(b.get("close") or 0.0)
        if pre <= 0 or cls <= 0:
            break
        hi = round(pre * limit_ratio + 1e-8, 2)
        if cls > hi + 0.05:  # abnormal no-limit day (e.g. IPO / resumption)
            return 0
        if cls >= hi - 1e-6:
            boards += 1
        else:
            break
    return boards


def is_break_new_high(qfq_bars: List[dict], signal_date: str, boards: int, window: int = 250) -> bool:
    """Check whether T-1 close breaks the prior N-day forward-adjusted (qfq) high."""
    if not qfq_bars:
        return False
    idx_map = {b["date"]: i for i, b in enumerate(qfq_bars)}
    idx_lu = idx_map.get(signal_date)
    if idx_lu is None or idx_lu <= boards:
        return False
    base_idx = idx_lu - boards
    win = qfq_bars[max(0, base_idx - (window - 1)) : base_idx + 1]
    if not win:
        return False
    hi_win = max(float(x["high"]) for x in win)
    return float(qfq_bars[idx_lu]["close"]) >= hi_win - 1e-6


def classify_board_form(last_bar: dict, hi_limit: float) -> Tuple[bool, bool]:
    """Return (is_yizi, is_tzi) for a limit-up bar."""
    opn = float(last_bar["open"])
    low = float(last_bar["low"])
    is_yizi = (opn >= hi_limit - 1e-6) and (low >= hi_limit - 1e-6)
    is_tzi = (opn >= hi_limit - 1e-6) and (low < hi_limit - 1e-6)
    return is_yizi, is_tzi


def run_screener(
    cfg: dict,
    target_date: str = "",
    output_json: str = "next_day_watchlist.json",
    output_html: str = "watchlist.html",
) -> dict:
    from .report import build_html_report

    t0 = time.time()
    fl = cfg["filters"]
    exclude_yz = bool(cfg.get("exclude_yizi_tzi", False))

    print("=" * 66)
    print(f"  {cfg['strategy_name']} — Pre-market Screener")
    print("=" * 66)

    if target_date:
        signal_date = target_date.replace("-", "").strip()
        lhb_map = fetch_lhb_for_date(signal_date)
    else:
        recent_dates = fetch_recent_trading_dates(limit=10)
        if not recent_dates:
            raise RuntimeError("Failed to retrieve recent trading dates from public APIs.")
        signal_date = ""
        lhb_map = {}
        for dt in reversed(recent_dates[-5:]):
            print(f"[1/3] Checking Dragon-Tiger List for {dt}...", flush=True)
            m = fetch_lhb_for_date(dt)
            if m:
                signal_date = dt
                lhb_map = m
                break
        if not signal_date:
            raise RuntimeError("No Dragon-Tiger List data found in the last 5 trading days.")

    print(f"      Signal date (T-1): {signal_date} | Total LHB stocks: {len(lhb_map)}", flush=True)

    mb_codes = [
        c for c in sorted(lhb_map.keys())
        if (not fl.get("mainboard_only", True)) or is_mainboard_clean(c, lhb_map[c]["name"])
    ]
    print(f"[2/3] Fetching daily K-lines for {len(mb_codes)} clean Main Board LHB stocks...", flush=True)

    watchlist: List[dict] = []
    excluded: List[dict] = []
    win_n = int(fl.get("new_high_window", 250))

    for idx, code in enumerate(mb_codes, 1):
        linfo = lhb_map[code]
        name = linfo["name"]
        try:
            bars = fetch_daily_klines(code, end_dt=signal_date, limit=30, fqt=0)
        except Exception as e:
            print(f"      [warn] skip {code} {name}: {e}", flush=True)
            continue

        time.sleep(0.08)  # gentle pacing for public API
        if len(bars) < 6 or bars[-1]["date"] != signal_date:
            continue

        boards = count_consecutive_limit_ups(bars)
        if boards not in fl["allowed_boards"]:
            continue

        last = bars[-1]
        pre = float(last["pre_close"])
        cls = float(last["close"])
        hi = round(pre * 1.10 + 1e-8, 2)
        today_hi = round(cls * 1.10 + 1e-8, 2)
        is_yizi, is_tzi = classify_board_form(last, hi)

        float_mv = float(linfo.get("free_mv") or 0.0)
        float_mv_yi = round(float_mv / 1e8, 2)
        float_share = float_mv / cls if (float_mv > 0 and cls > 0) else 0.0
        lhb_net_wan = round(linfo["net_amt"] / 1e4, 1)
        prev_turnover = round(float(last.get("turnover") or linfo.get("turnover") or 0.0), 2)

        reasons: List[str] = []
        if lhb_net_wan <= float(fl["min_lhb_net_wan"]):
            reasons.append(f"F1 failed (LHB net {lhb_net_wan:+.0f}w <= {fl['min_lhb_net_wan']:.0f}w)")
        if not (float(fl["min_mv_yi"]) <= float_mv_yi <= float(fl["max_mv_yi"])):
            reasons.append(
                f"F4 failed (float MV {float_mv_yi:.1f}yi not in {fl['min_mv_yi']:.0f}~{fl['max_mv_yi']:.0f}yi)"
            )
        if exclude_yz and (is_yizi or is_tzi):
            reasons.append("Excluded yizi/T-zi limit-up")

        break_250 = False
        if not reasons:
            try:
                qfq_bars = fetch_daily_klines(code, end_dt=signal_date, limit=win_n + 20, fqt=1)
                break_250 = is_break_new_high(qfq_bars, signal_date, boards, window=win_n)
                time.sleep(0.08)
            except Exception as e:
                print(f"      [warn] qfq check failed for {code}: {e}", flush=True)
            if break_250:
                reasons.append(f"F6 failed (broke {win_n}d qfq high)")

        item = {
            "code": code,
            "name": name,
            "boards": boards,
            "prev_date": signal_date,
            "prev_close": round(cls, 2),
            "yesterday_high_limit": hi,
            "today_high_limit": today_hi,
            "min_buy_open": round(hi * (1.0 + float(fl["min_open_gap_pct"]) / 100.0) + 1e-8, 2),
            "max_buy_open": round(today_hi - 0.01, 2),
            "prev_is_yizi": is_yizi,
            "prev_is_tzi": is_tzi,
            "prev_turnover": prev_turnover,
            "float_mv_yi": float_mv_yi,
            "float_share": float_share,
            "min_call_vol_hands": int(round(float_share * (float(fl["min_call_turnover_pct"]) / 100.0) / 100.0)),
            "lhb_net_wan": lhb_net_wan,
            "lhb_net_ratio": round(linfo["net_ratio"], 2),
            "lhb_explanations": " | ".join(linfo["explanations"]),
            "break_250d_high": break_250,
        }
        if reasons:
            item["reasons"] = reasons
            excluded.append(item)
        else:
            watchlist.append(item)

    watchlist.sort(key=lambda r: (-r["lhb_net_wan"], r["code"]))

    payload = {
        "signal_date": signal_date,
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "config": cfg,
        "watchlist": watchlist,
        "excluded": excluded,
    }

    with open(output_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    build_html_report(payload, output_html)

    print(f"\n[3/3] Done in {time.time() - t0:.1f}s | Watchlist: {len(watchlist)} | Excluded: {len(excluded)}")
    for i, x in enumerate(watchlist, 1):
        form = "yizi" if x["prev_is_yizi"] else ("T-zi" if x["prev_is_tzi"] else "entity")
        print(
            f"  {i:2d}. {x['code']} {x['name']} ({x['boards']}B/{form}) | "
            f"MV {x['float_mv_yi']:.1f}yi | LHB {x['lhb_net_wan']:+.0f}w | "
            f"Open {x['min_buy_open']:.2f}~{x['max_buy_open']:.2f} | "
            f"CallVol >= {x['min_call_vol_hands']:,} hands & >= {int(fl['min_call_amt_wan'])}w"
        )
    print(f"\nSaved JSON : {output_json}")
    print(f"Saved HTML : {output_html}")
    return payload
