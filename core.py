"""股市蔥蔥蔥 — 股票清單（台股＋美股）、資料下載、指標、新聞"""
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

import numpy as np
import pandas as pd
import requests

UA = {"User-Agent": "Mozilla/5.0"}
MARKETS = {
    "台股": dict(n_total=500, n_hot=100, n_hourly=150, bench="0050.TW", bench_name="0050",
                 tz="Asia/Taipei", flag="🇹🇼"),
    "美股": dict(n_total=1000, n_hot=200, n_hourly=200, bench="SPY", bench_name="SPY（S&P 500 ETF）",
                 tz="America/New_York", flag="🇺🇸"),
}
POOL_NAMES = ("熱門股", "一般股")

# 抓不到上市清單時的備用名單（成交量大的上市股）
TWSE_FALLBACK = {
    "2330": "台積電", "2317": "鴻海", "2454": "聯發科", "2308": "台達電", "2382": "廣達", "2881": "富邦金",
    "2882": "國泰金", "2891": "中信金", "2303": "聯電", "2412": "中華電", "2886": "兆豐金", "3711": "日月光投控",
    "2884": "玉山金", "1216": "統一", "2892": "第一金", "2357": "華碩", "3231": "緯創", "2885": "元大金",
    "2880": "華南金", "6669": "緯穎", "2345": "智邦", "3008": "大立光", "2002": "中鋼", "1303": "南亞",
    "2207": "和泰車", "2395": "研華", "4938": "和碩", "3034": "聯詠", "2379": "瑞昱", "2603": "長榮",
    "3017": "奇鋐", "2368": "金像電", "3443": "創意", "3661": "世芯-KY", "2376": "技嘉", "2449": "京元電子",
    "3037": "欣興", "2059": "川湖", "6415": "矽力-KY", "2383": "台光電", "1519": "華城", "1513": "中興電",
    "1503": "士電", "2409": "友達", "3481": "群創", "2344": "華邦電", "2408": "南亞科", "2337": "旺宏",
    "6770": "力積電", "2618": "長榮航", "2610": "華航", "2609": "陽明", "2615": "萬海", "1605": "華新",
    "2201": "裕隆", "4919": "新唐", "3533": "嘉澤", "6176": "瑞儀", "2360": "致茂", "2327": "國巨",
    "2492": "華新科", "8046": "南電", "3189": "景碩", "6239": "力成", "2313": "華通", "2367": "燿華",
    "3044": "健鼎", "2353": "宏碁", "2356": "英業達", "2324": "仁寶", "3706": "神達", "6285": "啟碁",
    "3596": "智易", "2498": "宏達電", "1101": "台泥", "9910": "豐泰", "2912": "統一超", "2027": "大成鋼",
    "1802": "台玻", "2371": "大同", "3714": "富采", "6116": "彩晶", "2363": "矽統", "3035": "智原",
    "2458": "義隆", "6213": "聯茂", "3583": "辛耘",
}


def _num(x):
    try:
        return float(str(x).replace(",", "").replace("$", ""))
    except ValueError:
        return np.nan


def _tw_universe():
    rows = []
    try:
        r = requests.get("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL", headers=UA, timeout=20)
        r.raise_for_status()
        for x in r.json():
            rows.append(dict(code=x["Code"], name=x["Name"], value=_num(x.get("TradeValue")), suffix=".TW"))
    except Exception:
        for i, (c, n) in enumerate(TWSE_FALLBACK.items()):
            rows.append(dict(code=c, name=n, value=1e12 - i, suffix=".TW"))
    try:
        r = requests.get("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes", headers=UA, timeout=20)
        r.raise_for_status()
        for x in r.json():
            rows.append(dict(code=x["SecuritiesCompanyCode"], name=x["CompanyName"],
                             value=_num(x.get("TransactionAmount")), suffix=".TWO"))
    except Exception:
        pass
    df = pd.DataFrame(rows)
    df = df[df.code.str.fullmatch(r"[1-9]\d{3}")]          # 只要一般股票（排除 ETF、權證、債券）
    df["name"] = df.name.str.strip().str.rstrip("*")
    df["ticker"] = df.code + df.suffix
    return df


def _clean_us_name(n):
    n = re.split(r" (Common Stock|Class [A-Z]|Ordinary Shares|American Depositary|Depositary|Inc\.|Corporation)", n)[0]
    return n.strip(" ,")


def _us_universe():
    rows = []
    for ex in ("nasdaq", "nyse"):
        url = f"https://raw.githubusercontent.com/rreichel3/US-Stock-Symbols/main/{ex}/{ex}_full_tickers.json"
        r = requests.get(url, headers=UA, timeout=30)
        r.raise_for_status()
        for x in r.json():
            s = x["symbol"].strip()
            if not re.fullmatch(r"[A-Z]{1,5}", s):
                continue
            px, vol = _num(x.get("lastsale")), _num(x.get("volume"))
            if not (px >= 3):                                  # 排除低價雞蛋水餃股
                continue
            if re.search(r"\bETF\b|iShares|ProShares|Direxion|SPDR", x.get("name", "")):   # 排除 ETF
                continue
            rows.append(dict(code=s, name=_clean_us_name(x.get("name", s)), value=px * vol, ticker=s,
                             exchange=ex.upper()))
    return pd.DataFrame(rows).drop_duplicates("code")


def get_universe(market):
    cfg = MARKETS[market]
    df = _tw_universe() if market == "台股" else _us_universe()
    df = df.dropna(subset=["value"]).sort_values("value", ascending=False).head(cfg["n_total"]).reset_index(drop=True)
    df["pool"] = np.where(df.index < cfg["n_hot"], POOL_NAMES[0], POOL_NAMES[1])
    return df[["code", "name", "ticker", "value", "pool"]]


# ---------------- 下載 ----------------
def _download(tickers, chunk=150, pause=1.0, **kw):
    import yfinance as yf
    out = {}
    for i in range(0, len(tickers), chunk):
        part = tickers[i:i + chunk]
        for attempt in range(3):
            try:
                raw = yf.download(part, auto_adjust=True, group_by="ticker", progress=False, threads=True, **kw)
                break
            except Exception:
                time.sleep(5 * (attempt + 1))
        else:
            continue
        have = set(raw.columns.get_level_values(0)) if isinstance(raw.columns, pd.MultiIndex) else set()
        for t in part:
            if t not in have:
                continue
            df = raw[t][["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Open", "Close"])
            if len(df):
                out[t] = df
        time.sleep(pause)
    return out


def load_daily(tickers, period="5y"):
    out = {}
    for t, df in _download(list(tickers), period=period).items():
        df = df[df["Volume"] > 0]
        if t.endswith((".TW", ".TWO")):
            df = _drop_bad_tw_history(df)
        if len(df) > 300:
            df.index = pd.to_datetime(df.index).tz_localize(None)
            out[t] = add_indicators(df).astype("float32")
    return out


def _drop_bad_tw_history(df):
    """台股一天最多漲跌 10%。出現超過 11% 的跳動，通常是減資、面額變更等資料沒調整好，
    這天以前的資料不可靠，只保留之後的部分。（剛上市前幾天沒有漲跌幅限制，不算。）"""
    pc = df["Close"].shift(1)
    jump = ((df["Close"] / pc - 1).abs() > 0.11) | ((df["Open"] / pc - 1).abs() > 0.11)
    jump.iloc[:6] = False
    if jump.any():
        df = df.loc[jump[jump].index[-1]:].iloc[1:]
    return df


def load_hourly(tickers, tz, period="730d"):
    out = {}
    for t, df in _download(list(tickers), period=period, interval="1h").items():
        df.index = df.index.tz_convert(tz).tz_localize(None)
        out[t] = df.astype("float32")
    return out


def add_indicators(df):
    df = df.astype("float64").copy()
    c, v = df["Close"], df["Volume"]
    for n in (5, 20, 60, 200):
        df[f"MA{n}"] = c.rolling(n).mean()
    df["VolRatio"] = v / v.rolling(20).mean().shift(1)
    df["Hi60"] = df["High"].rolling(60).max().shift(1)
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    df["RSI"] = 100 - 100 / (1 + up / dn)
    df["Ret1"] = c.pct_change()
    df["Ret20"] = c.pct_change(20)
    return df


def reasons(df):
    r = df.iloc[-1]
    return [f"收盤 {r.Close:.2f}，{'漲' if r.Ret1 >= 0 else '跌'} {abs(r.Ret1)*100:.1f}%",
            "在月線之上" if r.Close > r.MA20 else "在月線之下",
            "月線在季線之上（中期偏多）" if r.MA20 > r.MA60 else "月線在季線之下（中期偏弱）",
            f"成交量是平常的 {r.VolRatio:.1f} 倍",
            f"RSI {r.RSI:.0f}" + ("（偏熱）" if r.RSI > 70 else "（跌深）" if r.RSI < 30 else ""),
            f"近 20 天 {'漲' if r.Ret20 >= 0 else '跌'} {abs(r.Ret20)*100:.1f}%"]


# ---------------- 新聞（Google 新聞 RSS） ----------------
def _gnews(q, lang):
    if lang == "zh":
        params = dict(q=q + " when:7d", hl="zh-TW", gl="TW", ceid="TW:zh-Hant")
    else:
        params = dict(q=q + " when:7d", hl="en-US", gl="US", ceid="US:en")
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(params)
    r = requests.get(url, timeout=15, headers=UA)
    r.raise_for_status()
    items = []
    for it in ET.fromstring(r.content).iter("item"):
        try:
            dt = parsedate_to_datetime(it.findtext("pubDate"))
        except Exception:
            dt = None
        items.append(dict(title=it.findtext("title") or "", link=it.findtext("link"),
                          source=it.findtext("source") or "", date=dt, lang=lang))
    return items


def get_news(market, code, name, limit=6):
    qs = [(f"{name} {code}", "zh", limit)] if market == "台股" else \
         [(f'"{name}" OR "{code} stock"', "en", limit), (f"{code} 美股", "zh", limit // 2)]
    news = []
    for q, lang, n in qs:
        try:
            news += _gnews(q, lang)[:n]
        except Exception:
            pass
    return news


def market_news(market, limit=6):
    qs = [("台股 大盤", "zh"), ("Taiwan stocks", "en"), ("Wall Street stocks Fed", "en")] if market == "台股" else \
         [("Wall Street stocks", "en"), ("Nasdaq S&P 500 Fed", "en"), ("美股 收盤", "zh")]
    out = []
    for q, lang in qs:
        try:
            out += _gnews(q, lang)[:limit]
        except Exception:
            pass
    return out


# ---------------- 手續費選項（App 和每日預算共用） ----------------
TW_FEE_OPTIONS = {"不打折": 1.0, "6 折": 0.6, "5 折": 0.5, "2.8 折": 0.28, "2 折": 0.2}
US_FEE_OPTIONS = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.5]   # 複委託手續費 %（買賣各一次）
TAIL_DAYS = 300                                             # App 只需要最近這麼多天的日 K
