# -*- coding: utf-8 -*-
"""Offline HTML watchlist dashboard generator."""

import html


def build_html_report(payload: dict, out_path: str) -> None:
    wl = payload.get("watchlist") or []
    ex = payload.get("excluded") or []
    cfg = payload.get("config") or {}
    fl = cfg.get("filters") or {}

    wl_rows = []
    for i, x in enumerate(wl, 1):
        form = "一字板" if x["prev_is_yizi"] else ("T字板" if x["prev_is_tzi"] else "实体板")
        wl_rows.append(
            f"""<tr>
              <td>{i}</td>
              <td><b>{html.escape(x['code'])}</b><br><span class="sub">{html.escape(x['name'])}</span></td>
              <td>{x['boards']}板 / {form}</td>
              <td>{x['prev_close']:.2f}</td>
              <td class="hl">{x['min_buy_open']:.2f} ~ {x['max_buy_open']:.2f}<br><span class="sub">涨停 {x['today_high_limit']:.2f}</span></td>
              <td>≥ {x['min_call_vol_hands']:,} 手<br><span class="sub">且 ≥ {int(fl.get('min_call_amt_wan', 3000))}万</span></td>
              <td class="pos">{x['lhb_net_wan']:+.0f}万<br><span class="sub">占比 {x['lhb_net_ratio']:+.1f}%</span></td>
              <td>{x['float_mv_yi']:.1f}亿<br><span class="sub">昨换 {x['prev_turnover']:.1f}%</span></td>
            </tr>"""
        )

    ex_rows = []
    for x in ex:
        form = "一字" if x["prev_is_yizi"] else ("T字" if x["prev_is_tzi"] else "实体")
        ex_rows.append(
            f"""<tr>
              <td>{html.escape(x['code'])} {html.escape(x['name'])}</td>
              <td>{x['boards']}板 ({form})</td>
              <td>{x['float_mv_yi']:.1f}亿</td>
              <td>{x['lhb_net_wan']:+.0f}万</td>
              <td class="neg">{html.escape('; '.join(x.get('reasons') or []))}</td>
            </tr>"""
        )

    wl_body = "".join(wl_rows) or '<tr><td colspan="8" class="empty">No qualifying candidates.</td></tr>'
    ex_body = "".join(ex_rows) or '<tr><td colspan="5" class="empty">None.</td></tr>'

    doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>LHB Gap Relay Watchlist ({payload.get('signal_date', '')})</title>
<style>
  body {{ font-family: system-ui, "Microsoft YaHei", sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 24px; }}
  .wrap {{ max-width: 1120px; margin: 0 auto; }}
  h1 {{ margin: 0 0 6px; font-size: 22px; }}
  .meta {{ color: #94a3b8; font-size: 13px; margin-bottom: 18px; }}
  .box {{ background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 16px; margin-bottom: 18px; }}
  h2 {{ margin: 0 0 12px; font-size: 16px; color: #38bdf8; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ padding: 9px 8px; border-bottom: 1px solid #334155; text-align: left; }}
  th {{ color: #94a3b8; background: #0f172a; }}
  .sub {{ color: #94a3b8; font-size: 11px; }}
  .hl {{ color: #fbbf24; font-weight: 600; }}
  .pos {{ color: #f87171; font-weight: 600; }}
  .neg {{ color: #4ade80; }}
  .empty {{ text-align: center; color: #94a3b8; padding: 20px; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>LHB Gap Relay · Pre-market Watchlist (Public Data Edition)</h1>
  <div class="meta">Signal Date (T-1): <b>{payload.get('signal_date', '')}</b> | Generated: {payload.get('generated_at', '')} | No weekly trend filter</div>
  <div class="box">
    <h2>Qualifying Candidates ({len(wl)})</h2>
    <table>
      <thead>
        <tr><th>#</th><th>Code/Name</th><th>Boards/Form</th><th>T-1 Close</th><th>Open Range (+4%~&lt;Limit)</th><th>Call Auction Threshold</th><th>LHB Net Buy</th><th>Float MV</th></tr>
      </thead>
      <tbody>{wl_body}</tbody>
    </table>
  </div>
  <div class="box">
    <h2>Excluded 1~2 Board LHB Stocks ({len(ex)})</h2>
    <table>
      <thead><tr><th>Code/Name</th><th>Boards/Form</th><th>Float MV</th><th>LHB Net Buy</th><th>Reasons</th></tr></thead>
      <tbody>{ex_body}</tbody>
    </table>
  </div>
</div>
</body>
</html>"""
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(doc)
