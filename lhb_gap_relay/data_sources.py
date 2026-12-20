# -*- coding: utf-8 -*-
"""
Public HTTP data sources (zero third-party dependencies, no local database):
  - EastMoney Dragon-Tiger List (RPT_DAILYBILLBOARD_DETAILSNEW)
  - EastMoney daily K-lines (unadjusted & forward-adjusted qfq)
  - Tencent Finance real-time snapshot quotes (with EastMoney fallback)
"""

import datetime
import json
import time
import urllib.request
from typing import Dict, List, Optional, Tuple

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def to_tencent_symbol(code: str) -> str:
    return f"sh{code}" if code.startswith("6") else f"sz{code}"


def to_em_secid(code: str) -> str:
    return f"1.{code}" if code.startswith("6") else f"0.{code}"


def _http_get_text(url: str, referer: str = "", timeout: int = 10, encoding: str = "utf-8", retries: int = 3) -> str:
    headers = {"User-Agent": _UA}
    if referer:
        headers["Referer"] = referer
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode(encoding, errors="replace")
        except Exception as e:
            last_err = e
            if attempt < retries - 1:
                time.sleep(0.45 * (attempt + 1))
    raise RuntimeError(f"HTTP GET failed for {url}: {last_err}")


def fetch_recent_trading_dates(limit: int = 30) -> List[str]:
    """Infer recent A-share trading dates from Shanghai Composite Index daily K-lines."""
    url = (
        "https://push2his.eastmoney.com/api/qt/stock/kline/get?"
        "secid=1.000001&fields1=f1,f2,f3&fields2=f51,f52,f53&klt=101&fqt=0&end=20500101&lmt="
        f"{max(5, limit)}"
    )
    try:
        raw = _http_get_text(url, referer="https://quote.eastmoney.com/", timeout=10)
        kl = ((json.loads(raw).get("data") or {}).get("klines")) or []
        dates = [line.split(",")[0].replace("-", "") for line in kl if "," in line]
        if dates:
            return sorted({d for d in dates if len(d) == 8})
    except Exception:
        pass

    # Fallback: Tencent Finance daily K-line
    url_tx = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sh000001,day,,,{max(5, limit)},qfq"
    raw = _http_get_text(url_tx, referer="https://gu.qq.com/", timeout=10)
    rows = (((json.loads(raw).get("data") or {}).get("sh000001")) or {}).get("day") or []
    dates = [str(r[0]).replace("-", "") for r in rows if r]
    return sorted({d for d in dates if len(d) == 8})


def fetch_lhb_for_date(dt_ymd: str) -> Dict[str, dict]:
    """Fetch EastMoney daily Dragon-Tiger List records for YYYYMMDD, aggregated by stock code."""
    dt_dash = f"{dt_ymd[:4]}-{dt_ymd[4:6]}-{dt_ymd[6:8]}"
    cols = (
        "SECURITY_CODE,SECURITY_NAME_ABBR,TRADE_DATE,EXPLANATION,EXPLAIN,"
        "BILLBOARD_NET_AMT,BILLBOARD_BUY_AMT,BILLBOARD_SELL_AMT,BILLBOARD_DEAL_AMT,"
        "DEAL_NET_RATIO,DEAL_AMOUNT_RATIO,TURNOVERRATE,FREE_MARKET_CAP"
    )
    by_code: Dict[str, dict] = {}
    page = 1
    total_pages = 1

    while page <= total_pages:
        url = (
            "https://datacenter-web.eastmoney.com/api/data/v1/get"
            f"?sortColumns=SECURITY_CODE&sortTypes=1&pageSize=500&pageNumber={page}"
            "&reportName=RPT_DAILYBILLBOARD_DETAILSNEW"
            f"&filter=(TRADE_DATE%3D%27{dt_dash}%27)"
            f"&columns={cols}"
        )
        raw = _http_get_text(url, referer="https://data.eastmoney.com/stock/tradedetail.html", timeout=12)
        res = json.loads(raw)
        result = (res or {}).get("result") or {}
        if page == 1:
            total_pages = int(result.get("pages") or 1)
        rows = result.get("data") or []
        if not rows:
            break
        for item in rows:
            code = str(item.get("SECURITY_CODE") or "").strip()
            if len(code) != 6:
                continue
            expl = str(item.get("EXPLANATION") or "")
            explain = str(item.get("EXPLAIN") or "")
            if code not in by_code:
                by_code[code] = {
                    "code": code,
                    "name": str(item.get("SECURITY_NAME_ABBR") or ""),
                    "explanations": [expl] if expl else [],
                    "explain": explain,
                    "net_amt": float(item.get("BILLBOARD_NET_AMT") or 0.0),
                    "buy_amt": float(item.get("BILLBOARD_BUY_AMT") or 0.0),
                    "sell_amt": float(item.get("BILLBOARD_SELL_AMT") or 0.0),
                    "net_ratio": float(item.get("DEAL_NET_RATIO") or 0.0),
                    "turnover": float(item.get("TURNOVERRATE") or 0.0),
                    "free_mv": float(item.get("FREE_MARKET_CAP") or 0.0),
                }
            else:
                rec = by_code[code]
                if expl and expl not in rec["explanations"]:
                    rec["explanations"].append(expl)
                if not rec["explain"] and explain:
                    rec["explain"] = explain
        page += 1
    return by_code


def _fetch_daily_klines_tencent(code: str, end_dt: str, limit: int = 290, fqt: int = 0) -> List[dict]:
    """Fallback daily K-line fetcher using Tencent Finance (day or qfqday)."""
    sym = to_tencent_symbol(code)
    end_dash = f"{end_dt[:4]}-{end_dt[4:6]}-{end_dt[6:8]}" if len(end_dt) == 8 else ""
    if fqt == 1:
        url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,,{end_dash},{limit},qfq"
        key = "qfqday"
    else:
        url = f"https://web.ifzq.gtimg.cn/appstock/app/kline/kline?param={sym},day,,{end_dash},{limit}"
        key = "day"
    raw = _http_get_text(url, referer="https://gu.qq.com/", timeout=10, retries=2)
    node = ((json.loads(raw).get("data") or {}).get(sym)) or {}
    rows = node.get(key) or node.get("day") or []
    bars: List[dict] = []
    prev_close = 0.0
    for r in rows:
        if len(r) < 6:
            continue
        dt = str(r[0]).replace("-", "")
        if len(dt) != 8 or (end_dt and dt > end_dt):
            continue
        opn, cls, high, low, vol = float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5])
        bars.append({
            "date": dt,
            "open": opn,
            "close": cls,
            "high": high,
            "low": low,
            "pre_close": prev_close,
            "volume": vol,
            "amount": 0.0,
            "turnover": 0.0,
        })
        prev_close = cls
    return [b for b in bars if b["volume"] > 0]


def fetch_daily_klines(code: str, end_dt: str, limit: int = 290, fqt: int = 0) -> List[dict]:
    """
    Fetch daily K-lines from EastMoney (primary) with Tencent Finance fallback.
    fqt: 0 = unadjusted (for limit-up / board counting), 1 = forward-adjusted (qfq, for 250d high check).
    """
    secid = to_em_secid(code)
    url = (
        "https://push2his.eastmoney.com/api/qt/stock/kline/get?"
        f"secid={secid}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f61"
        f"&klt=101&fqt={fqt}&end={end_dt}&lmt={limit}"
    )
    try:
        raw = _http_get_text(url, referer="https://quote.eastmoney.com/", timeout=10, retries=2)
        data = json.loads(raw).get("data") or {}
        klines = data.get("klines") or []
        if klines:
            bars: List[dict] = []
            prev_close = 0.0
            for line in klines:
                p = line.split(",")
                if len(p) < 7:
                    continue
                dt = p[0].replace("-", "")
                opn = float(p[1])
                cls = float(p[2])
                high = float(p[3])
                low = float(p[4])
                vol_hands = float(p[5])
                amt_yuan = float(p[6])
                turnover = float(p[7]) if len(p) > 7 and p[7] not in ("", "-") else 0.0
                bars.append({
                    "date": dt,
                    "open": opn,
                    "close": cls,
                    "high": high,
                    "low": low,
                    "pre_close": prev_close,
                    "volume": vol_hands,
                    "amount": amt_yuan,
                    "turnover": turnover,
                })
                prev_close = cls
            return [b for b in bars if b["volume"] > 0]
    except Exception:
        pass
    return _fetch_daily_klines_tencent(code, end_dt=end_dt, limit=limit, fqt=fqt)


def fetch_tencent_quotes(codes: List[str]) -> Dict[str, dict]:
    if not codes:
        return {}
    syms = ",".join(to_tencent_symbol(c) for c in codes)
    raw = _http_get_text(f"https://qt.gtimg.cn/q={syms}", timeout=6, encoding="gbk", retries=2)
    out: Dict[str, dict] = {}
    for line in raw.strip().splitlines():
        if "=" not in line or "~" not in line:
            continue
        payload = line.split("=", 1)[1].strip().strip('";')
        parts = payload.split("~")
        if len(parts) < 38:
            continue
        code = parts[2].zfill(6)

        def fval(idx: int) -> float:
            try:
                return float(parts[idx]) if parts[idx] else 0.0
            except ValueError:
                return 0.0

        pre = fval(4)
        cur = fval(3)
        opn = fval(5)
        vol_hands = fval(6)
        amt_wan = fval(37)
        bid1 = fval(9)
        bid1_v = fval(10)
        ask1 = fval(19)
        ask1_v = fval(20)
        ts_str = parts[30] if len(parts[30]) >= 14 else datetime.datetime.now().strftime("%Y%m%d%H%M%S")
        out[code] = {
            "code": code,
            "name": parts[1],
            "price": cur if cur > 0 else (opn if opn > 0 else (bid1 if bid1 > 0 else ask1)),
            "cur": cur,
            "pre_close": pre,
            "open": opn,
            "high": fval(33),
            "low": fval(34),
            "vol_hands": vol_hands,
            "amt_wan": amt_wan,
            "bid1": bid1,
            "bid1_v": bid1_v,
            "ask1": ask1,
            "ask1_v": ask1_v,
            "ts": ts_str,
        }
    return out


def fetch_eastmoney_quotes(codes: List[str]) -> Dict[str, dict]:
    if not codes:
        return {}
    secids = ",".join(to_em_secid(c) for c in codes)
    url = (
        "https://push2.eastmoney.com/api/qt/ulist.np/get?"
        f"fltt=2&invt=2&fields=f12,f14,f2,f18,f17,f15,f16,f5,f6&secids={secids}"
    )
    raw = _http_get_text(url, referer="https://quote.eastmoney.com/", timeout=6, retries=2)
    diff = ((json.loads(raw).get("data") or {}).get("diff")) or []
    ts_str = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    out: Dict[str, dict] = {}
    for item in diff:
        code = str(item.get("f12", "")).zfill(6)
        cur = float(item.get("f2") or 0.0)
        opn = float(item.get("f17") or 0.0)
        out[code] = {
            "code": code,
            "name": item.get("f14", code),
            "price": cur if cur > 0 else opn,
            "cur": cur,
            "pre_close": float(item.get("f18") or 0.0),
            "open": opn,
            "high": float(item.get("f15") or 0.0),
            "low": float(item.get("f16") or 0.0),
            "vol_hands": float(item.get("f5") or 0.0),
            "amt_wan": float(item.get("f6") or 0.0) / 10000.0,
            "bid1": cur,
            "bid1_v": 0.0,
            "ask1": cur,
            "ask1_v": 0.0,
            "ts": ts_str,
        }
    return out


def fetch_quotes(codes: List[str]) -> Tuple[Dict[str, dict], str]:
    """Fetch real-time quotes from Tencent (primary) or EastMoney (fallback)."""
    if not codes:
        return {}, "EMPTY"
    try:
        q = fetch_tencent_quotes(codes)
        if q:
            return q, "Tencent"
    except Exception:
        pass
    try:
        q = fetch_eastmoney_quotes(codes)
        if q:
            return q, "EastMoney"
    except Exception:
        pass
    return {}, "NONE"
