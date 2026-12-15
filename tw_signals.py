#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
技術面訊號模組（第二階段）——針對「波段＋中長期」操作設計

重點放在：季線(60MA)、半年線(120MA)、均線多頭排列、帶量突破；
MACD / DMI / 布林 / RSI / KD 作為動能確認，權重較低。
K 線型態（長紅、錘子線等）第一版先不納入評分。

資料來源：證交所個股日成交資訊（僅上市股票；價格為未還原股價，
除權息當天可能造成均線小幅失真）。
過去的月份會存在 price_cache 資料夾，之後每天只需要下載當月資料。
"""
import datetime as dt
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

BASE = Path(__file__).resolve().parent
CACHE_DIR = (Path(os.environ["TW_DATA_DIR"]) if os.environ.get("TW_DATA_DIR") else BASE) / "price_cache"
HEADERS = {"User-Agent": "Mozilla/5.0 (tw-institutional-tracker)"}
STOCK_URL = "https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY"
INDEX_URL = "https://www.twse.com.tw/rwd/zh/TAIEX/MI_5MINS_HIST"
SLEEP = 3.5  # 證交所有流量限制，每次真正下載後要等一下
HISTORY_MONTHS = 8  # 約 160 個交易日，足夠算 120 日均線


# ------------------------------------------------------------ 下載與快取
def _num(s):
    try:
        return float(str(s).replace(",", "").strip())
    except ValueError:
        return float("nan")


def _roc_to_iso(s):
    y, m, d = str(s).strip().split("/")
    return f"{int(y) + 1911:04d}-{int(m):02d}-{int(d):02d}"


def _get(url, params):
    r = requests.get(url, params=params, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()


def _parse_stock_month(j):
    if j.get("stat") != "OK":
        return []
    f = j["fields"]
    ix = {n: f.index(n) for n in ["日期", "成交股數", "開盤價", "最高價", "最低價", "收盤價"]}
    rows = []
    for r in j["data"]:
        close = _num(r[ix["收盤價"]])
        if np.isnan(close):
            continue  # 當天沒成交（顯示 --）
        rows.append({
            "date": _roc_to_iso(r[ix["日期"]]),
            "volume": _num(r[ix["成交股數"]]),
            "open": _num(r[ix["開盤價"]]),
            "high": _num(r[ix["最高價"]]),
            "low": _num(r[ix["最低價"]]),
            "close": close,
        })
    return rows


def _parse_index_month(j):
    if j.get("stat") != "OK":
        return []
    f = j["fields"]
    ix = {n: f.index(n) for n in ["日期", "開盤指數", "最高指數", "最低指數", "收盤指數"]}
    rows = []
    for r in j["data"]:
        close = _num(r[ix["收盤指數"]])
        if np.isnan(close):
            continue
        rows.append({
            "date": _roc_to_iso(r[ix["日期"]]),
            "volume": 0.0,
            "open": _num(r[ix["開盤指數"]]),
            "high": _num(r[ix["最高指數"]]),
            "low": _num(r[ix["最低指數"]]),
            "close": close,
        })
    return rows


def _months_back(end, n):
    y, m = end.year, end.month
    out = []
    for _ in range(n):
        out.append((y, m))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out[::-1]


def _load_series(key, fetch_month, end):
    """把最近幾個月的資料拼起來。過去月份用快取，當月永遠重新下載。"""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    all_rows = []
    for (y, m) in _months_back(end, HISTORY_MONTHS):
        path = CACHE_DIR / f"{key}_{y}{m:02d}.json"
        is_past = (y, m) < (end.year, end.month)
        if is_past and path.exists():
            all_rows += json.loads(path.read_text(encoding="utf-8"))
            continue
        try:
            rows = fetch_month(y, m)
        except Exception as e:  # noqa: BLE001
            print(f"    警告：{key} {y}-{m:02d} 下載失敗（{e}），略過該月")
            time.sleep(SLEEP)
            continue
        if is_past:
            path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        all_rows += rows
        time.sleep(SLEEP)
    if not all_rows:
        return None
    df = pd.DataFrame(all_rows).drop_duplicates("date").sort_values("date")
    df = df[df["date"] <= end.isoformat()].reset_index(drop=True)
    return df


def get_stock_history(code, date_str):
    end = dt.datetime.strptime(date_str, "%Y%m%d").date()
    return _load_series(
        code,
        lambda y, m: _parse_stock_month(
            _get(STOCK_URL, {"date": f"{y}{m:02d}01", "stockNo": code, "response": "json"})),
        end,
    )


def get_index_history(date_str):
    end = dt.datetime.strptime(date_str, "%Y%m%d").date()
    return _load_series(
        "TAIEX",
        lambda y, m: _parse_index_month(
            _get(INDEX_URL, {"date": f"{y}{m:02d}01", "response": "json"})),
        end,
    )


# ------------------------------------------------------------ 指標計算
def add_indicators(df):
    d = df.copy()
    c, h, l = d["close"], d["high"], d["low"]

    for n in (5, 20, 60, 120):
        d[f"ma{n}"] = c.rolling(n).mean()

    # MACD (12, 26, 9)
    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()
    d["dif"] = ema12 - ema26
    d["macd"] = d["dif"].ewm(span=9, adjust=False).mean()
    d["osc"] = d["dif"] - d["macd"]

    # KD (9, 3, 3)，起始值 50（台灣常用算法）
    low9, high9 = l.rolling(9).min(), h.rolling(9).max()
    rsv = (c - low9) / (high9 - low9).replace(0, np.nan) * 100
    ks, ds_ = [], []
    kp = dp = 50.0
    for x in rsv:
        if np.isnan(x):
            ks.append(np.nan)
            ds_.append(np.nan)
            continue
        kp = kp * 2 / 3 + x / 3
        dp = dp * 2 / 3 + kp / 3
        ks.append(kp)
        ds_.append(dp)
    d["k"], d["d"] = ks, ds_

    # RSI (14, Wilder)
    delta = c.diff()
    up = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    d["rsi"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    d.loc[dn == 0, "rsi"] = 100.0

    # 布林通道 (20, 2)
    mid = c.rolling(20).mean()
    sd = c.rolling(20).std(ddof=0)
    d["bb_mid"], d["bb_up"], d["bb_low"] = mid, mid + 2 * sd, mid - 2 * sd
    d["bb_w"] = (d["bb_up"] - d["bb_low"]) / mid

    # DMI / ADX (14)
    up_move, down_move = h.diff(), -l.diff()
    plus_dm = pd.Series(np.where((up_move > down_move) & (up_move > 0), up_move, 0.0), index=d.index)
    minus_dm = pd.Series(np.where((down_move > up_move) & (down_move > 0), down_move, 0.0), index=d.index)
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / 14, adjust=False).mean()
    d["pdi"] = 100 * plus_dm.ewm(alpha=1 / 14, adjust=False).mean() / atr
    d["mdi"] = 100 * minus_dm.ewm(alpha=1 / 14, adjust=False).mean() / atr
    dx = 100 * (d["pdi"] - d["mdi"]).abs() / (d["pdi"] + d["mdi"]).replace(0, np.nan)
    d["adx"] = dx.ewm(alpha=1 / 14, adjust=False).mean()
    return d


def _ok(*vals):
    return all(not pd.isna(v) for v in vals)


def analyze_df(df):
    """對一檔股票的歷史價量打分（0~100）並產生中文標籤。"""
    if df is None or len(df) < 65:
        return {"ok": False, "note": "歷史資料不足（少於 65 個交易日）"}

    d = add_indicators(df)
    t = d.iloc[-1]
    n = len(d)

    # 近 3 日內是否曾「帶量創 60 日新高」
    def breakout_on(i):
        if i < 61:
            return False
        prev_high = d["close"].iloc[i - 60:i].max()
        vol_avg5 = d["volume"].iloc[i - 5:i].mean()
        return d["close"].iloc[i] > prev_high and vol_avg5 > 0 and d["volume"].iloc[i] >= 1.5 * vol_avg5

    def new_high_on(i):
        return i >= 61 and d["close"].iloc[i] > d["close"].iloc[i - 60:i].max()

    vol_break = any(breakout_on(i) for i in range(n - 3, n))
    new_high = any(new_high_on(i) for i in range(n - 3, n))

    above = d["ma20"] > d["ma60"]
    valid = d["ma60"].notna() & d["ma60"].shift(1).notna()
    cross = above & (~above.shift(1, fill_value=False)) & valid
    recent_cross = bool(cross.iloc[-20:].any())

    ma60_up = _ok(t.ma60, d["ma60"].iloc[-6]) and t.ma60 > d["ma60"].iloc[-6]
    bias = (t.close / t.ma20 - 1) * 100 if _ok(t.ma20) else float("nan")

    # (標籤, 權重, 是否成立, 是否可計算)
    items = [
        ("站上季線", 10, _ok(t.ma60) and t.close > t.ma60, _ok(t.ma60)),
        ("季線上彎", 10, ma60_up, _ok(t.ma60)),
        ("均線多頭排列(5>20>60)", 15, _ok(t.ma5, t.ma20, t.ma60) and t.ma5 > t.ma20 > t.ma60, _ok(t.ma60)),
        ("站上半年線", 5, _ok(t.ma120) and t.close > t.ma120, _ok(t.ma120)),
        ("近20日月線上穿季線", 5, recent_cross, _ok(t.ma60)),
        ("近3日帶量突破60日新高", 15, vol_break, True),
        ("離月線乖離未過熱(≤15%)", 5, _ok(bias) and bias <= 15, _ok(bias)),
        ("MACD多方(DIF>訊號線)", 5, _ok(t.dif, t.macd) and t.dif > t.macd, _ok(t.dif, t.macd)),
        ("MACD在0軸之上", 5, _ok(t.dif) and t.dif > 0, _ok(t.dif)),
        ("DMI趨勢強(+DI>-DI且ADX>25)", 6, _ok(t.pdi, t.mdi, t.adx) and t.pdi > t.mdi and t.adx > 25,
         _ok(t.pdi, t.mdi, t.adx)),
        ("收盤在布林中軌之上", 3, _ok(t.bb_mid) and t.close > t.bb_mid, _ok(t.bb_mid)),
        ("RSI落在強勢區(50~75)", 5, _ok(t.rsi) and 50 <= t.rsi <= 75, _ok(t.rsi)),
        ("KD多方(K>D)", 3, _ok(t.k, t.d) and t.k > t.d, _ok(t.k, t.d)),
    ]
    got = sum(w for _, w, ok, avail in items if avail and ok)
    possible = sum(w for _, w, _, avail in items if avail)
    score = round(got / possible * 100) if possible else 0

    tags = [name for name, _, ok, avail in items if avail and ok]
    # 額外標籤（不計分）
    if new_high and not vol_break:
        tags.append("近3日創60日新高(量能未達1.5倍)")
    if n >= 6 and d["osc"].iloc[-6:-1].min() < 0 < t.osc:
        tags.append("MACD柱狀體近5日由負翻正")
    if n >= 3 and (d["k"].iloc[-3:] >= 80).all():
        tags.append("KD高檔鈍化(強勢)")
    if n >= 130:
        w10 = d["bb_w"].iloc[-10]
        hist = d["bb_w"].iloc[-130:-10].dropna()
        if _ok(w10, t.bb_up) and len(hist) > 30 and w10 <= hist.quantile(0.2) and t.close > t.bb_up:
            tags.append("布林壓縮後突破上軌")

    warns = []
    if _ok(t.ma60) and t.close < t.ma60:
        warns.append("跌破季線")
    if _ok(t.ma60) and not ma60_up:
        warns.append("季線未上彎")
    if _ok(bias) and bias > 15:
        warns.append(f"離月線乖離{bias:.0f}%，追高風險")
    if _ok(t.rsi) and t.rsi > 80:
        warns.append("RSI過熱(>80)")
    if not _ok(t.ma120):
        warns.append("上市未滿半年，半年線未計")

    state = "強" if score >= 70 else ("中性偏多" if score >= 50 else "偏弱")
    return {
        "ok": True, "score": score, "state": state,
        "close": float(t.close), "ma20": None if pd.isna(t.ma20) else float(t.ma20),
        "ma60": None if pd.isna(t.ma60) else float(t.ma60),
        "tags": tags, "warns": warns,
    }


def analyze_stock(code, date_str):
    try:
        return analyze_df(get_stock_history(code, date_str))
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "note": f"分析失敗：{e}"}


def market_environment(date_str):
    """大盤濾網：加權指數與季線的關係。"""
    try:
        df = get_index_history(date_str)
        if df is None or len(df) < 65:
            return {"ok": False, "text": "大盤環境：歷史資料不足，無法判斷"}
        d = add_indicators(df)
        t = d.iloc[-1]
        up = t.ma60 > d["ma60"].iloc[-6]
        pos = "站在" if t.close > t.ma60 else "跌破"
        slope = "上彎" if up else "下彎"
        weak = (t.close < t.ma60)
        text = (f"大盤環境：加權指數 {t.close:,.0f}，{pos}季線（{t.ma60:,.0f}），季線{slope}"
                + ("。⚠ 大盤在季線之下，個股多頭訊號的可靠度下降，宜保守。" if weak else "。"))
        return {"ok": True, "text": text, "weak": bool(weak),
                "close": float(t.close), "chg": float(t.close - d["close"].iloc[-2])}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "text": f"大盤環境：無法取得資料（{e}）"}
