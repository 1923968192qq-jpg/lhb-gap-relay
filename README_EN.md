# lhb-gap-relay

Zero-dependency, public-data A-share **Dragon-Tiger List (龙虎榜) gap-up relay** screener and real-time call-auction monitor.

- **Public data sources only**: fetches directly from EastMoney and Tencent Finance HTTP endpoints.
- **Pure Python standard library** (`dependencies = []`, Python 3.9+).

[中文文档 (README.md)](./README.md)

## 2-Year Backtest Performance (2025 – 2026)

![2-Year Backtest Performance](./assets/performance_2y_zh.svg)

| Mode | Trades | 2Y Win Rate | 2Y Net Return | Max Drawdown | 2025 | 2026 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **F1+F3+F4+F6 · Full-Pos (100%)** | 99 | **63.6%** | **+6,628.9%** (67.3x) | 36.8% | +471.2% (`66.7%`) | +1,074.7% (`60.8%`) |
| **F1+F3+F4+F6 · Default Half (50%×2)** | 138 | **54.3%** | **+511.7%** (6.1x) | 35.6% | +146.3% (`56.9%`) | +145.2% (`52.1%`) |
| Defensive (`exclude_yizi_tzi: true`) · Half | 101 | 53.5% | +334.6% (4.3x) | **20.7%** | +108.2% (`53.7%`) | +109.1% (`53.2%`) |
| Unfiltered Baseline · Full-Pos | 179 | 51.4% | +1,005.1% (11.1x) | 83.9% | +1,804.4% (`56.2%`) | **-54.7%** (`45.2%`) |

> Backtest period: `2025-01-02 ~ 2026-12-17` (454 trading days, 1,018 raw mainboard LHB 1–2B gap-up signals). Realistic costs applied: `0.025%` buy commission, `0.075%` sell commission + stamp duty, `0.2%` slippage per side, limit-down sell lock, and chronological `09:26` buy before `11:00` sell.

## Live Output Preview (Pre-market Watchlist)

Running `python -m lhb_gap_relay screen` generates an offline HTML dashboard (`watchlist.html`) showing target open ranges, call-auction thresholds, LHB net inflow, and excluded stock reasons:

![Pre-market Watchlist Dashboard](./assets/watchlist_preview.png)

## Strategy Rules

1. **Universe**: Shanghai / Shenzhen Main Board (`00xxxx` / `60xxxx`), excluding ST / delisting stocks and IPOs within their first 5 trading days.
2. **Pre-market Filters (T-1 close)**:
   - On the Dragon-Tiger List (龙虎榜) with **1 or 2 consecutive limit-up closes**.
   - **F1 (Capital inflow)**: LHB net buy amount `> 0`.
   - **F4 (Mid-cap float MV)**: `3B ~ 10B RMB` (`30 ~ 100 亿`).
   - **F6 (No 250-day breakout)**: T-1 close does not break prior 250-day forward-adjusted (`qfq`) high.
   - Optional: set `"exclude_yizi_tzi": true` in `config.json` to filter out one-word / T-shaped limit-ups.
3. **09:25 Call Auction Entry (T day)**:
   - Open condition: `yesterday_high_limit * 1.04 <= day_open < today_high_limit`.
   - **F3 (Auction strength)**: call auction turnover `>= 1.0%` AND auction amount `>= 30M RMB` (`3000 万`).
   - Ranking: sort qualifying stocks by **09:25 call auction turnover descending**, pick #1.
   - Default position sizing: up to 1 new entry per day (`50%`), max 2 concurrent positions (`config.example.json`).
4. **Exit Checkpoints (T+1 onward)**:
   - Check at `11:00, 11:29, 13:00, 13:30, 14:00, 14:30, 14:45, 14:55`.
   - If not sealed at limit-up price -> alert to sell; otherwise keep holding.

## Quick Start

```bash
cp config.example.json config.json

# 1. Pre-market screener (outputs next_day_watchlist.json and watchlist.html)
python -m lhb_gap_relay screen

# Optionally target a historical date:
python -m lhb_gap_relay screen --date 20261218

# 2. Live 09:15~15:00 monitor (add --dry-run to test outside market hours)
python -m lhb_gap_relay monitor --dry-run
python -m lhb_gap_relay monitor --hold 000001

# 3. Run unit tests
python -m unittest discover -s tests -v
```

## Optional Notification (Bark)

To enable iPhone push alerts, copy `config.example.json` to `config.json` and fill in your own Bark URL:

```json
"notification": {
  "bark_enabled": true,
  "bark_url": "https://api.day.app/YOUR_KEY",
  "bark_group": "lhb-gap-relay"
}
```

Test with:

```bash
python -m lhb_gap_relay test-bark
```

## Disclaimer

This repository is for **educational and quantitative research purposes only**. It does **not** constitute investment advice. Public web endpoints may change rate limits or schemas without notice. Trade at your own risk.

## License

[MIT](./LICENSE)
