# -*- coding: utf-8 -*-
"""Unified CLI entry point for lhb-gap-relay."""

import argparse

from .config import load_config
from .monitor import run_monitor, send_bark
from .screener import run_screener


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="lhb-gap-relay",
        description="Public-data A-share Dragon-Tiger List gap-up relay screener & live monitor (no weekly trend filter).",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_scr = sub.add_parser("screen", help="Run pre-market screener using public EastMoney APIs")
    p_scr.add_argument("--config", default="config.json", help="Path to config JSON (optional)")
    p_scr.add_argument("--date", default="", help="Signal date YYYYMMDD (defaults to latest LHB date)")
    p_scr.add_argument("--out", default="next_day_watchlist.json", help="Output JSON watchlist path")
    p_scr.add_argument("--html", default="watchlist.html", help="Output HTML report path")

    p_mon = sub.add_parser("monitor", help="Run 09:15~15:00 live auction ranker & 8-checkpoint exit monitor")
    p_mon.add_argument("--config", default="config.json", help="Path to config JSON (optional)")
    p_mon.add_argument("--watchlist", default="next_day_watchlist.json", help="Watchlist JSON path")
    p_mon.add_argument("--hold", default="", help="Comma-separated held stock codes (e.g. 000678,600721)")
    p_mon.add_argument("--interval", type=int, default=3, help="Polling interval in seconds")
    p_mon.add_argument("--dry-run", action="store_true", help="Fetch one quote snapshot and exit")

    p_bk = sub.add_parser("test-bark", help="Send a test Bark notification")
    p_bk.add_argument("--config", default="config.json", help="Path to config JSON")

    args = parser.parse_args()
    cfg = load_config(args.config)

    if args.cmd == "screen":
        run_screener(cfg, target_date=args.date, output_json=args.out, output_html=args.html)
    elif args.cmd == "monitor":
        holdings = [s.strip() for s in args.hold.replace("，", ",").split(",") if len(s.strip()) == 6 and s.strip().isdigit()]
        run_monitor(args.watchlist, cfg, holdings=holdings, interval=args.interval, dry_run=args.dry_run)
    elif args.cmd == "test-bark":
        ok, info = send_bark(cfg.get("notification") or {}, "lhb-gap-relay test", "Bark webhook connected.")
        print(f"Bark test: {'OK' if ok else 'FAILED'} | {info}")
