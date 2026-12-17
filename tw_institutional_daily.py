#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
台股三大法人每日追蹤工具
資料來源：台灣證券交易所（TWSE，上市股票）公開資料

功能：
  1. 三大法人（外資、投信、自營商）買賣金額與買賣超股數
  2. 三大法人各自：買超前10、賣超前10 個股
  3. 三大法人合計：買超前10、賣超前10 個股
  4. 類股：被買入前10、被賣出前10

用法：
  python tw_institutional_daily.py            # 自動找最近一個有資料的交易日
  python tw_institutional_daily.py 20261214   # 指定日期（類股金額估算會退回用股數）

輸出（存在程式旁邊的 reports 資料夾）：
  report_YYYYMMDD.html   用瀏覽器開啟的報表
  report_YYYYMMDD.csv    可用 Excel 開啟的明細
"""
import csv
import datetime as dt
import html
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent
OUT_DIR = Path(os.environ["TW_OUT_DIR"]) if os.environ.get("TW_OUT_DIR") else BASE / "reports"
DATA_DIR = Path(os.environ["TW_DATA_DIR"]) if os.environ.get("TW_DATA_DIR") else BASE
CACHE = DATA_DIR / "industry_cache.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (tw-institutional-tracker)"}

# 證交所產業別代碼 -> 類股名稱
INDUSTRY_NAMES = {
    "01": "水泥工業", "02": "食品工業", "03": "塑膠工業", "04": "紡織纖維",
    "05": "電機機械", "06": "電器電纜", "08": "玻璃陶瓷", "09": "造紙工業",
    "10": "鋼鐵工業", "11": "橡膠工業", "12": "汽車工業", "14": "建材營造",
    "15": "航運業", "16": "觀光餐旅", "17": "金融保險", "18": "貿易百貨",
    "19": "綜合", "20": "其他", "21": "化學工業", "22": "生技醫療業",
    "23": "油電燃氣業", "24": "半導體業", "25": "電腦及週邊設備業",
    "26": "光電業", "27": "通信網路業", "28": "電子零組件業",
    "29": "電子通路業", "30": "資訊服務業", "31": "其他電子業",
    "35": "綠能環保", "36": "數位雲端", "37": "運動休閒", "38": "居家生活",
}


# ---------------------------------------------------------------- 工具函式
def get_json(url, params=None, retries=3):
    """下載 JSON，失敗會自動重試。"""
    last_err = None
    for i in range(retries):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=30)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(3)
    raise RuntimeError(f"下載失敗：{url}（{last_err}）")


def to_int(s):
    s = str(s).replace(",", "").strip()
    try:
        return int(float(s))
    except ValueError:
        return 0


def to_float(s):
    s = str(s).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return 0.0


# ---------------------------------------------------------------- 抓資料
def fetch_amounts(date_str):
    """三大法人買賣金額統計表。找不到資料（休市/尚未公布）回傳 None。"""
    j = get_json(
        "https://www.twse.com.tw/rwd/zh/fund/BFI82U",
        {"type": "day", "dayDate": date_str, "response": "json"},
    )
    if j.get("stat") != "OK" or not j.get("data"):
        return None
    return j["data"]  # [單位名稱, 買進金額, 賣出金額, 買賣差額]


def fetch_t86(date_str):
    """三大法人買賣超日報（個股）。找不到資料回傳 None。"""
    j = get_json(
        "https://www.twse.com.tw/rwd/zh/fund/T86",
        {"date": date_str, "selectType": "ALLBUT0999", "response": "json"},
    )
    if j.get("stat") != "OK" or not j.get("data"):
        return None
    return j["fields"], j["data"]


def fetch_prices(target=None):
    """取得上市股票收盤價。優先使用與 target（法人資料日期）同一天的版本。
    回傳 (價格字典, 日期 YYYYMMDD)。找不到同日的，就回傳日期最新的一份。"""
    candidates = []

    # 來源 1：證交所官網「每日收盤行情」
    try:
        j = get_json("https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY_ALL", {"response": "json"})
        if j.get("stat") == "OK" and j.get("data"):
            f = j["fields"]
            ci, pi = f.index("證券代號"), f.index("收盤價")
            prices = {}
            for r in j["data"]:
                p = to_float(r[pi])
                if p > 0:
                    prices[str(r[ci]).strip()] = p
            d = str(j.get("date", ""))
            if not (len(d) == 8 and d.isdigit()):
                mt = re.search(r"(\d+)年(\d+)月(\d+)日", str(j.get("title", "")))
                d = f"{int(mt.group(1)) + 1911}{int(mt.group(2)):02d}{int(mt.group(3)):02d}" if mt else ""
            if prices:
                candidates.append((prices, d))
    except Exception as e:  # noqa: BLE001
        print(f"    （官網收盤行情取得失敗：{e}）")

    # 來源 2：證交所 OpenAPI
    try:
        rows = get_json("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL")
        prices, roc_date = {}, ""
        for r in rows:
            p = to_float(r.get("ClosingPrice", ""))
            if p > 0:
                prices[r["Code"]] = p
            roc_date = r.get("Date", roc_date)
        western = str(int(roc_date[:3]) + 1911) + roc_date[3:] if len(roc_date) == 7 else ""
        if prices:
            candidates.append((prices, western))
    except Exception as e:  # noqa: BLE001
        print(f"    （OpenAPI 收盤行情取得失敗：{e}）")

    if not candidates:
        raise RuntimeError("兩個來源都無法取得收盤價")
    for prices, d in candidates:
        if target and d == target:
            return prices, d
    return max(candidates, key=lambda c: c[1])


def fetch_industry_map():
    """股票代號 -> 類股名稱。每 30 天更新一次，其餘用本機快取。"""
    if CACHE.exists():
        try:
            saved = json.loads(CACHE.read_text(encoding="utf-8"))
            age = (dt.date.today() - dt.date.fromisoformat(saved["fetched"])).days
            if age < 30:
                return saved["map"]
        except (ValueError, KeyError, TypeError):
            pass  # 舊格式或壞掉的快取，重新下載
    rows = get_json("https://openapi.twse.com.tw/v1/opendata/t187ap03_L")
    mapping = {}
    for r in rows:
        code = str(r.get("公司代號", "")).strip()
        ind = str(r.get("產業別", "")).strip()
        if code:
            mapping[code] = INDUSTRY_NAMES.get(ind, ind or "未分類")
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps({"fetched": dt.date.today().isoformat(), "map": mapping},
                                ensure_ascii=False), encoding="utf-8")
    return mapping


def find_trading_day(start=None):
    """從 start（預設今天）往前找，直到買賣金額與個股資料都有的日子。"""
    day = start or dt.date.today()
    for _ in range(10):
        ds = day.strftime("%Y%m%d")
        amounts = fetch_amounts(ds)
        time.sleep(2)  # 證交所有流量限制，請求之間稍微停一下
        if amounts:
            t86 = fetch_t86(ds)
            time.sleep(2)
            if t86:
                return ds, amounts, t86
        day -= dt.timedelta(days=1)
    raise RuntimeError("往前找了 10 天都沒有資料，請檢查網路或證交所網站是否正常。")


# ---------------------------------------------------------------- 整理資料
def build_stock_rows(fields, data):
    """把 T86 每一列整理成：代號、名稱、外資/投信/自營商/合計 買賣超股數。"""

    def idx_startswith(prefix):
        return [i for i, f in enumerate(fields) if f.startswith(prefix)]

    foreign_idx = idx_startswith("外陸資買賣超股數") + idx_startswith("外資自營商買賣超股數")
    trust_idx = idx_startswith("投信買賣超股數")
    dealer_idx = [i for i, f in enumerate(fields) if f == "自營商買賣超股數"]
    total_idx = [i for i, f in enumerate(fields) if f == "三大法人買賣超股數"]
    code_i = fields.index("證券代號")
    name_i = fields.index("證券名稱")

    if not (foreign_idx and trust_idx and dealer_idx and total_idx):
        raise RuntimeError(
            "證交所欄位名稱有變動，程式找不到買賣超欄位。目前欄位：" + "、".join(fields)
        )

    rows = []
    for r in data:
        rows.append(
            {
                "code": str(r[code_i]).strip(),
                "name": str(r[name_i]).strip(),
                "外資": sum(to_int(r[i]) for i in foreign_idx),
                "投信": sum(to_int(r[i]) for i in trust_idx),
                "自營商": sum(to_int(r[i]) for i in dealer_idx),
                "合計": sum(to_int(r[i]) for i in total_idx),
            }
        )
    return rows


def summarize_amounts(amount_rows):
    """把證交所的 6 列金額整理成 外資 / 投信 / 自營商 / 合計。"""
    result = {k: [0, 0, 0] for k in ["外資", "投信", "自營商"]}
    for name, buy, sell, diff in [r[:4] for r in amount_rows]:
        if name.startswith("外資"):
            key = "外資"
        elif name.startswith("投信"):
            key = "投信"
        elif name.startswith("自營商"):
            key = "自營商"
        else:
            continue  # 「合計」列自己加
        result[key][0] += to_int(buy)
        result[key][1] += to_int(sell)
        result[key][2] += to_int(diff)
    total = [sum(v[i] for v in result.values()) for i in range(3)]
    result["三大法人合計"] = total
    return result


_RANK = {"prices": None}  # 有當日收盤價時，排名依「估算金額」；沒有時退回「股數」


def rank_value(r, key):
    p = _RANK["prices"]
    return r[key] * p.get(r["code"], 0.0) if p else r[key]


def top10(rows, key, buy=True):
    """買超前10（只取正數）或賣超前10（只取負數）。
    排名依估算金額（買賣超股數 × 收盤價）；若無對應日期的收盤價則依股數。"""
    if buy:
        picked = sorted((r for r in rows if rank_value(r, key) > 0), key=lambda r: rank_value(r, key), reverse=True)
    else:
        picked = sorted((r for r in rows if rank_value(r, key) < 0), key=lambda r: rank_value(r, key))
    return picked[:10]


ETF_NAME = "ETF／受益憑證"


def sector_of(code, industry_map):
    """股票代號 -> 類股。上市公司查產業別表；代號 00 開頭視為 ETF；其餘歸為未分類。"""
    if code in industry_map:
        return industry_map[code]
    if code.startswith("00"):
        return ETF_NAME
    return "其他/未分類"


def sector_ranking(rows, industry_map, prices, use_amount):
    """依類股加總三大法人合計買賣超，並保留每個類股底下的個股。
    ETF 的申購贖回與避險不代表類股輪動，不納入排名（另外統計）。"""
    sectors = {}
    for r in rows:
        sec = sector_of(r["code"], industry_map)
        if sec == ETF_NAME:
            continue
        amt = r["合計"] * prices.get(r["code"], 0.0) if use_amount else 0.0
        s = sectors.setdefault(sec, {"sector": sec, "shares": 0, "amount": 0.0, "stocks": []})
        s["shares"] += r["合計"]
        s["amount"] += amt
        s["stocks"].append({**r, "amt": amt})
    sort_key = "amount" if use_amount else "shares"
    items = list(sectors.values())
    buys = sorted((s for s in items if s[sort_key] > 0), key=lambda s: s[sort_key], reverse=True)[:10]
    sells = sorted((s for s in items if s[sort_key] < 0), key=lambda s: s[sort_key])[:10]
    return buys, sells


# ---------------------------------------------------------------- 輸出
def zhang(shares):
    return f"{shares / 1000:,.0f}"  # 股 -> 張


def yi(amount):
    return f"{amount / 1e8:,.2f}"  # 元 -> 億元


def table_html(title, headers, rows):
    h = [f"<h3>{html.escape(title)}</h3>", "<table><tr>"]
    h += [f"<th>{html.escape(x)}</th>" for x in headers]
    h.append("</tr>")
    for row in rows:
        h.append("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in row) + "</tr>")
    h.append("</table>")
    return "\n".join(h)


SOURCES = [
    ["三大法人買賣金額統計表（BFI82U）", "證交所 twse.com.tw", "① 買賣金額、近期趨勢圖"],
    ["三大法人買賣超日報（T86）", "證交所 twse.com.tw", "個股買賣超：② ③ ④ 的排名與個股明細"],
    ["上市個股日收盤行情（STOCK_DAY_ALL）", "證交所 OpenAPI", "估算金額（買賣超股數 × 收盤價）、排名依據"],
    ["上市公司基本資料（t187ap03_L）", "證交所 OpenAPI", "類股分類（每 30 天更新一次）"],
    ["個股日成交資訊（STOCK_DAY）", "證交所 twse.com.tw", "⑤ 技術指標（均線、MACD、KD 等）"],
    ["發行量加權股價指數歷史資料", "證交所 twse.com.tw", "大盤環境（加權指數與季線）"],
    ["（尚未加入）月營收、財報", "—", "預計第三階段加入"],
]


def build_checks(date_str, stocks, prices, use_amount, price_date, amounts, industry_map,
                 hist_list, tech_stat, env, run_tech):
    """每次執行自動產生的資料完整性檢查，顯示在 Dashboard 最下方。"""
    out = []

    def add(name, ok, detail):
        out.append({"name": name, "ok": ok, "detail": detail})

    add("分析的交易日", None, f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:]}（程式自動找最近一個法人資料已公布的交易日）")

    n = len(stocks)
    add("個股明細檔數", n >= 500, f"證交所三大法人日報共 {n:,} 檔（含 ETF）" + ("" if n >= 500 else "，數量偏少，資料可能不完整"))

    if use_amount and price_date == date_str:
        add("收盤價日期對齊", True, "收盤價與法人資料同一天，排名與類股金額依估算金額")
    elif use_amount:
        add("收盤價日期對齊", False,
            f"當日收盤價尚未公布，暫用 {price_date} 收盤價近似估算金額。排名順序大致可信，金額約有 1～3% 誤差；"
            "晚一點重新執行，通常就能取得當日收盤價")
    else:
        add("收盤價日期對齊", False,
            f"收盤價日期（{price_date or '無'}）與資料日期差距過大，排名與類股改用股數，金額不估算")

    if use_amount:
        parts, all_ok = [], True
        for key, label, ak in [("外資", "外資", "外資"), ("投信", "投信", "投信"),
                               ("自營商", "自營商", "自營商"), ("合計", "三大法人合計", "三大法人合計")]:
            est = sum(r[key] * prices.get(r["code"], 0.0) for r in stocks) / 1e8
            off = amounts[ak][2] / 1e8
            ok = abs(est - off) <= max(80.0, abs(off) * 0.5)
            all_ok &= ok
            parts.append(f"{label} 官方 {off:,.1f}／估算 {est:,.1f}")
        add("金額對帳（官方統計 vs 個股加總估算）", all_ok,
            "；".join(parts) + "（億元）。估算用收盤價、且不含權證，與官方有些差距屬正常，方向與規模應接近；"
            "若標示注意，請對照證交所官網確認。")
    else:
        add("金額對帳（官方統計 vs 個股加總估算）", False, "缺少同日收盤價，無法對帳")

    etf = sum(1 for r in stocks if r["code"].startswith("00") and r["code"] not in industry_map)
    non_etf = [r for r in stocks if not (r["code"].startswith("00") and r["code"] not in industry_map)]
    unc = sum(1 for r in non_etf if r["code"] not in industry_map)
    ratio = unc / len(non_etf) if non_etf else 0
    add("類股分類覆蓋率", ratio < 0.05,
        f"{len(non_etf):,} 檔個股中 {unc} 檔查不到產業別（{ratio:.1%}），歸為「其他/未分類」；ETF {etf} 檔另外統計、不納入類股排名")

    if hist_list:
        add("趨勢圖歷史天數", len(hist_list) >= 20,
            f"最近 {len(hist_list)} 個交易日（{hist_list[0]['date']} 至 {hist_list[-1]['date']}）" +
            ("" if len(hist_list) >= 20 else "，不足 20 天，可能是剛開始累積或補抓失敗"))
    else:
        add("趨勢圖歷史天數", False, "沒有歷史紀錄")

    if run_tech:
        t, k = tech_stat["total"], tech_stat["ok"]
        add("技術面計算", t > 0 and k >= t * 0.8,
            f"{k}/{t} 檔候選股成功計算；其餘為歷史資料不足（如新上市）或下載失敗")
        add("大盤環境", bool(env.get("ok")), env.get("text", ""))
    else:
        add("技術面計算", None, "本次未執行（使用了 --no-tech）")

    add("涵蓋範圍", None, "僅上市股票，不含上櫃；月營收與財報尚未加入")
    return out


HIST = DATA_DIR / "history.json"


def _hist_entry(amounts):
    return {"f": round(amounts["外資"][2] / 1e8, 2), "t": round(amounts["投信"][2] / 1e8, 2),
            "d": round(amounts["自營商"][2] / 1e8, 2), "total": round(amounts["三大法人合計"][2] / 1e8, 2)}


def refresh_history(date_str, amounts, want=20):
    """存下每天的法人買賣超，供趨勢圖使用。第一次執行會往前補齊最近幾個交易日。"""
    hist = {}
    if HIST.exists():
        try:
            hist = json.loads(HIST.read_text(encoding="utf-8"))
        except ValueError:
            hist = {}
    hist[date_str] = _hist_entry(amounts)
    day = dt.datetime.strptime(date_str, "%Y%m%d").date()
    probe = 0
    while sum(1 for k in hist if k <= date_str) < want and probe < 45:
        probe += 1
        day -= dt.timedelta(days=1)
        ds = day.strftime("%Y%m%d")
        if ds in hist or day.weekday() >= 5:
            continue
        rows = fetch_amounts(ds)
        time.sleep(2)
        if rows:
            hist[ds] = _hist_entry(summarize_amounts(rows))
    HIST.parent.mkdir(parents=True, exist_ok=True)
    HIST.write_text(json.dumps(hist, ensure_ascii=False), encoding="utf-8")
    keys = sorted(k for k in hist if k <= date_str)[-want:]
    return [{"date": f"{k[4:6]}/{k[6:]}", **hist[k]} for k in keys]


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    start = dt.datetime.strptime(args[0], "%Y%m%d").date() if args else None
    run_tech = "--no-tech" not in sys.argv

    print("1/4 尋找最近的交易日並下載三大法人資料…")
    date_str, amount_rows, (fields, data) = find_trading_day(start)
    print(f"    使用交易日：{date_str}")

    print("2/4 下載收盤價與類股分類…")
    prices, price_date = fetch_prices(date_str)
    industry_map = fetch_industry_map()
    try:
        price_gap = (dt.datetime.strptime(date_str, "%Y%m%d") - dt.datetime.strptime(price_date, "%Y%m%d")).days
    except ValueError:
        price_gap = None
    # 同日收盤價最好；若當日收盤價尚未公布，允許用「較早（5 天內）」的收盤價近似
    use_amount = price_gap is not None and 0 <= price_gap <= 5
    price_note = ""
    if use_amount and price_gap > 0:
        price_note = f"當日收盤價尚未公布，估算金額暫用 {price_date[4:6]}/{price_date[6:]} 收盤價近似"
        print(f"    注意：{price_note}（排名順序大致可信，金額有些許誤差）。")
    elif not use_amount:
        print(f"    注意：收盤價日期（{price_date or '無'}）與資料日期（{date_str}）差距過大或晚於資料日期，"
              "排名與類股改用「股數」，不估算金額。")

    _RANK["prices"] = prices if use_amount else None
    print("3/4 整理資料…")
    amounts = summarize_amounts(amount_rows)
    stocks = build_stock_rows(fields, data)
    try:
        hist_list = refresh_history(date_str, amounts)
    except Exception as e:  # noqa: BLE001
        print(f"    警告：趨勢歷史更新失敗（{e}），趨勢圖將為空")
        hist_list = []

    net_shares = {k: sum(r[k] for r in stocks) for k in ["外資", "投信", "自營商", "合計"]}

    sections = []
    csv_rows = [["日期", "項目", "名稱/代號", "數值1", "數值2", "數值3"]]
    pretty = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:]}"

    # 1) 總體買賣金額與股數
    rows1 = []
    for k in ["外資", "投信", "自營商", "三大法人合計"]:
        buy, sell, diff = amounts[k]
        sh = net_shares["合計" if k == "三大法人合計" else k]
        rows1.append([k, yi(buy), yi(sell), yi(diff), zhang(sh)])
        csv_rows.append([pretty, "總體買賣", k, buy, sell, diff])
    sections.append(table_html(
        "① 三大法人總體買賣", ["法人", "買進(億元)", "賣出(億元)", "買賣超(億元)", "買賣超(張)"], rows1))

    # 2) 各法人買賣超前10個股
    for inst in ["外資", "投信", "自營商"]:
        for buy_side, label in [(True, "買超"), (False, "賣超")]:
            top = top10(stocks, inst, buy_side)
            rows = [[i + 1, r["code"], r["name"], zhang(r[inst])] for i, r in enumerate(top)]
            sections.append(table_html(
                f"② {inst}{label}前10個股", ["名次", "代號", "名稱", "買賣超(張)"], rows))
            for i, r in enumerate(top):
                csv_rows.append([pretty, f"{inst}{label}前10", f"{r['code']} {r['name']}", r[inst], "", ""])

    # 3) 三大法人合計買賣超前10個股
    for buy_side, label in [(True, "買超"), (False, "賣超")]:
        top = top10(stocks, "合計", buy_side)
        rows = [[i + 1, r["code"], r["name"], zhang(r["合計"]),
                 zhang(r["外資"]), zhang(r["投信"]), zhang(r["自營商"])] for i, r in enumerate(top)]
        sections.append(table_html(
            f"③ 三大法人合計{label}前10個股",
            ["名次", "代號", "名稱", "合計(張)", "外資(張)", "投信(張)", "自營商(張)"], rows))
        for r in top:
            csv_rows.append([pretty, f"合計{label}前10", f"{r['code']} {r['name']}",
                             r["合計"], r["外資"], r["投信"]])

    # 4) 類股買賣超前10
    buys, sells = sector_ranking(stocks, industry_map, prices, use_amount)
    for items, label in [(buys, "被買入"), (sells, "被賣出")]:
        if use_amount:
            rows = [[i + 1, s["sector"], yi(s["amount"]), zhang(s["shares"])] for i, s in enumerate(items)]
            heads = ["名次", "類股", "估算買賣超(億元)", "買賣超(張)"]
        else:
            rows = [[i + 1, s["sector"], zhang(s["shares"])] for i, s in enumerate(items)]
            heads = ["名次", "類股", "買賣超(張)"]
        sections.append(table_html(f"④ 類股{label}前10", heads, rows))
        for s in items:
            csv_rows.append([pretty, f"類股{label}前10", s["sector"], round(s["amount"]), s["shares"], ""])

    dash_cand = []
    tech_stat = {"total": 0, "ok": 0}
    env = {"ok": False, "text": "大盤環境：未執行技術面檢查"}
    # 5) 技術面檢查：只分析「法人買超前10」的個股（合計、投信、外資，最多30檔）
    if run_tech:
        try:
            import tw_signals

            cand = []
            for key in ["合計", "投信", "外資"]:
                for r in top10(stocks, key, True):
                    hit = next((c for c in cand if c["code"] == r["code"]), None)
                    if hit:
                        hit["src"].append(key)
                    else:
                        cand.append({"code": r["code"], "name": r["name"], "src": [key]})
            cand = cand[:30]
            tech_stat["total"] = len(cand)
            print(f"    技術面檢查：{len(cand)} 檔候選股（第一次執行要下載歷史資料，可能需要 10～15 分鐘；之後只需下載當月）…")
            env = tw_signals.market_environment(date_str)
            print("    " + env["text"])
            rows5 = []
            for c in cand:
                res = tw_signals.analyze_stock(c["code"], date_str)
                if res.get("ok"):
                    rows5.append([c["code"], c["name"], "/".join(c["src"]), res["score"], res["state"],
                                  "、".join(res["tags"][:5]) or "-", "、".join(res["warns"]) or "-"])
                    dash_cand.append([c["code"], c["name"], "／".join(c["src"]), res["score"], res["state"],
                                      "、".join(res["tags"][:6]) or "-", "、".join(res["warns"]) or "-"])
                    csv_rows.append([pretty, "技術面", f"{c['code']} {c['name']}", res["score"], res["state"],
                                     "；".join(res["warns"])])
                else:
                    rows5.append([c["code"], c["name"], "/".join(c["src"]), "-", res.get("note", "無資料"), "-", "-"])
            tech_stat["ok"] = len(dash_cand)
            rows5.sort(key=lambda x: (x[3] if isinstance(x[3], int) else -1), reverse=True)
            sections.append(f"<h3>⑤ 法人買超候選股：技術面檢查（波段／中長期）</h3><p class='note'>{html.escape(env['text'])}</p>")
            sections.append(table_html("分數由高到低（滿分100）",
                                       ["代號", "名稱", "法人來源", "技術分", "趨勢", "成立的訊號（最多5項）", "風險提醒"], rows5))
        except Exception as e:  # noqa: BLE001
            print(f"    技術面檢查失敗，已略過（{e}）。可用 --no-tech 關閉此功能。")

    note = ("<p class='note'>資料來源：臺灣證券交易所（僅含上市股票，不含上櫃）。"
            "個股與類股買賣超為三大法人合計；排名與類股金額皆依「買賣超股數 × 當日收盤價」估算，"
            "非官方公布數字。</p>")
    page = f"""<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8">
<title>三大法人日報 {pretty}</title>
<style>
body{{font-family:"Microsoft JhengHei","PingFang TC",sans-serif;max-width:900px;margin:24px auto;padding:0 12px;color:#222}}
table{{border-collapse:collapse;width:100%;margin-bottom:8px}}
th,td{{border:1px solid #ccc;padding:6px 10px;text-align:right}}
th{{background:#f0f0f0}}
td:nth-child(2),td:nth-child(3){{text-align:left}}
h3{{margin-top:28px}} .note{{color:#666;font-size:13px}}
</style></head><body>
<h2>台股三大法人日報　{pretty}</h2>
{''.join(sections)}
{note}
</body></html>"""

    html_path = OUT_DIR / f"report_{date_str}.html"
    csv_path = OUT_DIR / f"report_{date_str}.csv"
    html_path.write_text(page, encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig 讓 Excel 不亂碼
        csv.writer(f).writerows(csv_rows)

    try:
        import tw_dashboard

        def yi_of(r, key):
            return round(r[key] * prices.get(r["code"], 0.0) / 1e8, 2) if use_amount else None

        def tops_of(key):
            return {"buy": [[r["code"], r["name"], round(r[key] / 1000), yi_of(r, key)] for r in top10(stocks, key, True)],
                    "sell": [[r["code"], r["name"], round(r[key] / 1000), yi_of(r, key)] for r in top10(stocks, key, False)]}

        def total_of(buy_side):
            return [[r["code"], r["name"], round(r["合計"] / 1000), round(r["外資"] / 1000),
                     round(r["投信"] / 1000), round(r["自營商"] / 1000), yi_of(r, "合計")]
                    for r in top10(stocks, "合計", buy_side)]

        def sec_rows(items):
            """每個類股附上買超、賣超各前 5 名個股。"""
            key = "amt" if use_amount else "合計"

            def pack(r):
                return [r["code"], r["name"], round(r["合計"] / 1000), round(r["amt"] / 1e8, 2),
                        round(r["外資"] / 1000), round(r["投信"] / 1000), round(r["自營商"] / 1000)]

            out = []
            for sct in items:
                st = sct["stocks"]
                b5 = sorted((r for r in st if r[key] > 0), key=lambda r: r[key], reverse=True)[:5]
                s5 = sorted((r for r in st if r[key] < 0), key=lambda r: r[key])[:5]
                out.append([sct["sector"], round(sct["amount"] / 1e8, 2), round(sct["shares"] / 1000),
                            {"buy": [pack(r) for r in b5], "sell": [pack(r) for r in s5]}])
            return out

        etf_rows = [r for r in stocks if sector_of(r["code"], industry_map) == ETF_NAME]
        dash = {
            "date": pretty,
            "weekday": "一二三四五六日"[dt.datetime.strptime(date_str, "%Y%m%d").weekday()],
            "generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "amt": [[k, round(amounts[k][0] / 1e8, 2), round(amounts[k][1] / 1e8, 2), round(amounts[k][2] / 1e8, 2),
                     round(net_shares["合計" if k == "三大法人合計" else k] / 1000)]
                    for k in ["外資", "投信", "自營商", "三大法人合計"]],
            "history": hist_list,
            "tops": {k: tops_of(k) for k in ["外資", "投信", "自營商"]},
            "total_top": {"buy": total_of(True), "sell": total_of(False)},
            "sectors": {"use_amount": use_amount, "buy": sec_rows(buys), "sell": sec_rows(sells)},
            "etf": {"count": len(etf_rows), "shares": round(sum(r["合計"] for r in etf_rows) / 1000),
                    "amount": (round(sum(r["合計"] * prices.get(r["code"], 0.0) for r in etf_rows) / 1e8, 2)
                               if use_amount else None)},
            "cand": dash_cand, "env": env.get("text", ""), "env_weak": bool(env.get("weak")),
            "index": ({"close": env["close"], "chg": env["chg"]} if env.get("close") else None),
            "tech_run": run_tech,
            "price_note": price_note,
            "checks": build_checks(date_str, stocks, prices, use_amount, price_date, amounts, industry_map,
                                   hist_list, tech_stat, env, run_tech),
            "sources": SOURCES,
        }
        dash_path = OUT_DIR / "dashboard.html"
        tw_dashboard.write(dash, dash_path)
        latest = dash_path.read_text(encoding="utf-8")
        (OUT_DIR / f"dashboard_{date_str}.html").write_text(latest, encoding="utf-8")
        (OUT_DIR / "index.html").write_text(latest, encoding="utf-8")  # 讓網站首頁直接是 Dashboard
        print(f"    Dashboard：{dash_path}")
    except Exception as e:  # noqa: BLE001
        print(f"    Dashboard 產生失敗（{e}）")

    print("4/4 完成！")
    print(f"    報表：{html_path}")
    print(f"    明細：{csv_path}")
    print()
    print(f"【{pretty} 三大法人買賣超（億元）】")
    for k in ["外資", "投信", "自營商", "三大法人合計"]:
        print(f"  {k:<8}{amounts[k][2] / 1e8:>10,.2f}")


if __name__ == "__main__":
    main()
