"""股市蔥蔥蔥 — 股票清單（台股＋美股）、資料下載、指標、新聞、三大法人"""
import html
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
POOL_NAMES = ("熱門股", "一般股", "ETF")
N_ETF, N_ETF_HOURLY = 100, 40
# 一定要收的常見 ETF（就算當天成交金額沒進前 100 名）
MUST_ETF = ["0050", "0056", "00878", "006208", "00919", "00929", "00940", "00713", "0052", "00692", "00881",
            "00891", "00892", "00927", "00830", "00662", "00757", "00646", "00631L", "00632R", "00679B",
            "00687B", "00937B", "00720B", "00751B", "00772B", "00918", "00915", "00934", "00939", "00946"]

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


TWSE_ETF_FALLBACK = {
    "0050": "元大台灣50", "0056": "元大高股息", "00878": "國泰永續高股息", "006208": "富邦台50",
    "00919": "群益台灣精選高息", "00929": "復華台灣科技優息", "00940": "元大台灣價值高息", "00713": "元大台灣高息低波",
    "0052": "富邦科技", "00692": "富邦公司治理", "00881": "國泰台灣科技龍頭", "00891": "中信關鍵半導體",
    "00892": "富邦台灣半導體", "00927": "群益半導體收益", "00830": "國泰費城半導體", "00662": "富邦NASDAQ",
    "00757": "統一FANG+", "00646": "元大S&P500", "00631L": "元大台灣50正2", "00632R": "元大台灣50反1",
    "00918": "大華優利高填息30", "00915": "凱基優選高股息30", "00934": "中信成長高股息", "00939": "統一台灣高息動能",
    "00946": "群益科技高息成長",
}


def _num(x):
    try:
        return float(str(x).replace(",", "").replace("$", ""))
    except ValueError:
        return np.nan


def _get_json(urls, tries=3):
    for attempt in range(tries):
        for u in urls:
            try:
                r = requests.get(u, headers=UA, timeout=20)
                r.raise_for_status()
                return r.json()
            except Exception:
                pass
        time.sleep(3 * (attempt + 1))
    return None


def _tw_universe():
    rows = []
    js = _get_json(["https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"])
    if js:
        for x in js:
            rows.append(dict(code=x["Code"], name=x["Name"], value=_num(x.get("TradeValue")), suffix=".TW"))
    else:
        js = _get_json(["https://www.twse.com.tw/exchangeReport/STOCK_DAY_ALL?response=json"])
        if js and js.get("data"):
            f = js.get("fields", [])
            ci, ni = f.index("證券代號") if "證券代號" in f else 0, f.index("證券名稱") if "證券名稱" in f else 1
            vi = f.index("成交金額") if "成交金額" in f else 3
            for x in js["data"]:
                rows.append(dict(code=x[ci], name=x[ni], value=_num(x[vi]), suffix=".TW"))
        else:   # 都抓不到：用備用名單（成交量大的上市股＋常見 ETF）
            for i, (c, n) in enumerate({**TWSE_FALLBACK, **TWSE_ETF_FALLBACK}.items()):
                rows.append(dict(code=c, name=n, value=1e12 - i, suffix=".TW"))
    js = _get_json(["https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes"])
    for x in js or []:
        rows.append(dict(code=x["SecuritiesCompanyCode"], name=x["CompanyName"],
                         value=_num(x.get("TransactionAmount")), suffix=".TWO"))
    df = pd.DataFrame(rows)
    df["name"] = df.name.str.strip().str.rstrip("*")
    df["ticker"] = df.code + df.suffix
    df["is_etf"] = df.code.str.fullmatch(r"00\d{2,4}[A-Z]?")
    keep = df.code.str.fullmatch(r"[1-9]\d{3}") | df.is_etf      # 一般股票＋ETF（排除權證、債券等）
    return df[keep]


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
    if "is_etf" not in df:
        df["is_etf"] = False
    df = df.dropna(subset=["value"]).sort_values("value", ascending=False)
    stocks = df[~df.is_etf].head(cfg["n_total"]).reset_index(drop=True)
    stocks["pool"] = np.where(stocks.index < cfg["n_hot"], POOL_NAMES[0], POOL_NAMES[1])
    etf = df[df.is_etf]
    etf = etf[(etf.index.isin(etf.head(N_ETF).index)) | etf.code.isin(MUST_ETF)].assign(pool="ETF")
    return pd.concat([stocks, etf], ignore_index=True)[["code", "name", "ticker", "value", "pool"]]


def hot_tickers(uni, market):
    """需要盤中小時 K 的股票：熱門的個股＋熱門的 ETF。"""
    n = MARKETS[market]["n_hourly"]
    return list(uni.ticker[uni.pool != "ETF"][:n]) + list(uni.ticker[uni.pool == "ETF"][:N_ETF_HOURLY])


# ---------------- 下載 ----------------
def _download(tickers, chunk=150, pause=1.0, **kw):
    """分批下載；沒抓到的會再用小批補抓兩輪（Yahoo 偶爾會擋掉整批）。"""
    import yfinance as yf
    out, todo = {}, list(dict.fromkeys(tickers))
    for rnd, size in enumerate((chunk, 40, 10)):
        if not todo:
            break
        if rnd:
            time.sleep(5)
        for i in range(0, len(todo), size):
            part = todo[i:i + size]
            raw = None
            for attempt in range(3):
                try:
                    raw = yf.download(part, auto_adjust=True, group_by="ticker", progress=False, threads=True, **kw)
                    break
                except Exception:
                    time.sleep(5 * (attempt + 1))
            if raw is None or not isinstance(raw.columns, pd.MultiIndex):
                continue
            have = set(raw.columns.get_level_values(0))
            for t in part:
                if t not in have:
                    continue
                df = raw[t][["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Open", "Close"])
                if len(df):
                    out[t] = df
            time.sleep(pause)
        todo = [t for t in todo if t not in out]
    return out


def is_tw_etf(t):
    return bool(re.fullmatch(r"00\d{2,4}[A-Z]?\.TWO?", t))


def tw_latest_bars():
    """證交所＋櫃買中心「最近一個交易日」全部股票的開高低收量（Yahoo 偶爾會漏掉最新一天，用這個補）。
    回傳 ticker → (日期, Open, High, Low, Close, Volume)。"""
    out = {}

    def put(t, d, o, h, l, c, v):
        vals = [_num(x) for x in (o, h, l, c, v)]
        if all(np.isfinite(x) and x > 0 for x in vals):
            out[t] = (d, *vals)
    # 上市：先試證交所網站（最新），不行再用 OpenAPI
    try:
        r = requests.get("https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY_ALL?response=json", headers=UA, timeout=20)
        js = r.json()
        if js.get("stat") == "OK":
            d = pd.Timestamp(_tw_date(js["date"]).replace("/", "-"))
            f = js["fields"]
            ix = {k: f.index(k) for k in ("開盤價", "最高價", "最低價", "收盤價", "成交股數")}
            for row in js["data"]:
                put(row[0].strip() + ".TW", d, row[ix["開盤價"]], row[ix["最高價"]], row[ix["最低價"]],
                    row[ix["收盤價"]], row[ix["成交股數"]])
    except Exception:
        pass
    if not any(t.endswith(".TW") for t in out):
        try:
            for x in requests.get("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL", headers=UA, timeout=20).json():
                put(x["Code"].strip() + ".TW", pd.Timestamp(_tw_date(x["Date"]).replace("/", "-")), x.get("OpeningPrice"),
                    x.get("HighestPrice"), x.get("LowestPrice"), x.get("ClosingPrice"), x.get("TradeVolume"))
        except Exception:
            pass
    try:
        for x in requests.get("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes", headers=UA, timeout=20).json():
            put(x["SecuritiesCompanyCode"].strip() + ".TWO", pd.Timestamp(_tw_date(x["Date"]).replace("/", "-")),
                x.get("Open"), x.get("High"), x.get("Low"), x.get("Close"), x.get("TradingShares"))
    except Exception:
        pass
    return out


def load_daily(tickers, period="5y"):
    out = {}
    raw = _download(list(tickers), period=period)
    # Yahoo 的長期日線有時會晚一天才更新（「5 年」只到前天、「5 天」已經有昨天），用最近 5 天補上
    try:
        fresh = _download(list(tickers), period="5d")
    except Exception:
        fresh = {}
    for t, f in fresh.items():
        if t in raw and len(f):
            f = f[f.index > raw[t].index[-1]]
            if len(f):
                raw[t] = pd.concat([raw[t], f])
    if any(str(t).endswith((".TW", ".TWO")) for t in raw):
        try:
            bars = tw_latest_bars()
        except Exception:
            bars = {}
        n = 0
        for t, df in raw.items():
            b = bars.get(t)
            if not b:
                continue
            last = df.index[-1].tz_localize(None).normalize() if df.index.tz is not None else df.index[-1]
            if b[0] > last:
                d = b[0].tz_localize(df.index.tz) if df.index.tz is not None else b[0]
                raw[t] = pd.concat([df, pd.DataFrame([b[1:]], index=[d], columns=["Open", "High", "Low", "Close", "Volume"])])
                n += 1
        if n:
            print(f"Yahoo 少了最新一天，用證交所／櫃買中心資料補上 {n} 支", flush=True)
    for t, df in raw.items():
        df = df[df["Volume"] > 0]
        etf = is_tw_etf(t)
        if t.endswith((".TW", ".TWO")):
            # 個股一天最多漲跌 10%；ETF 有的沒有漲跌幅限制（槓桿、海外），只抓更誇張的錯誤
            df = _drop_bad_tw_history(df, 0.35 if etf else 0.11)
        if len(df) > (60 if etf else 300):          # 新上市的 ETF 也收（可以搜尋、看 K 線）
            df.index = pd.to_datetime(df.index).tz_localize(None)
            out[t] = add_indicators(df).astype("float32")
    return out


def _drop_bad_tw_history(df, thr=0.11):
    """台股一天最多漲跌 10%。出現超過 11% 的跳動，通常是減資、面額變更等資料沒調整好，
    這天以前的資料不可靠，只保留之後的部分。（剛上市前幾天沒有漲跌幅限制，不算。）"""
    pc = df["Close"].shift(1)
    jump = ((df["Close"] / pc - 1).abs() > thr) | ((df["Open"] / pc - 1).abs() > thr)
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
        title = it.findtext("title") or ""
        items.append(dict(title=title, link=it.findtext("link"), source=it.findtext("source") or "", date=dt,
                          lang=lang, score=sentiment(re.sub(r"\s+-\s+[^-]{1,30}$", "", title))))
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


# ---------------- 即時報價 ----------------
def _pos(x):
    v = _num(x)
    return v if v == v and v > 0 else np.nan


def _pick_price(m):
    """最新成交價。證交所的 z 有時是「-」，成交價改放在 trade.z；都沒有才用最佳一檔買賣價。
    漲停時買價第一檔會是 0（市價單），要跳過。"""
    for v in (m.get("z"), (m.get("trade") or {}).get("z"), m.get("pz")):
        p = _pos(v)
        if p == p:
            return p
    bids = [_pos(x) for x in (m.get("b") or "").split("_")]
    asks = [_pos(x) for x in (m.get("a") or "").split("_")]
    b = next((x for x in bids if x == x), None)
    a = next((x for x in asks if x == x), None)
    if b and a:
        return (a + b) / 2
    return b or a


def _mis_quotes(tickers):
    """台灣證交所即時資訊（約 5 秒更新）。回傳 {ticker: dict}。"""
    out = {}
    tw = [t for t in tickers if t.endswith((".TW", ".TWO"))]
    for i in range(0, len(tw), 50):
        part = tw[i:i + 50]
        ex = "|".join(("otc_" if t.endswith(".TWO") else "tse_") + t.split(".")[0].lower() + ".tw" for t in part)
        try:
            r = requests.get("https://mis.twse.com.tw/stock/api/getStockInfo.jsp",
                             params=dict(ex_ch=ex, json=1, delay=0, _=int(time.time() * 1000)),
                             headers={**UA, "Referer": "https://mis.twse.com.tw/stock/index.jsp"}, timeout=8)
            arr = r.json().get("msgArray", [])
        except Exception:
            continue
        for m in arr:
            code, kind = m.get("c", ""), m.get("ex", "tse")
            t = f"{code}.TWO" if kind == "otc" else f"{code}.TW"
            if t not in part:
                t = next((p for p in part if p.split(".")[0] == code), t)
            px = _pick_price(m)
            if px is None:
                continue
            try:
                ts = pd.Timestamp(f"{m.get('d')} {m.get('t')}")
            except Exception:
                ts = None
            up_lim, dn_lim = _num(m.get("u")), _num(m.get("w"))
            limit = "漲停" if up_lim == up_lim and px >= up_lim - 1e-6 else ("跌停" if dn_lim == dn_lim and px <= dn_lim + 1e-6 else "")
            out[t] = dict(price=px, open=_pos(m.get("o")), high=_pos(m.get("h")), low=_pos(m.get("l")),
                          prev=_pos(m.get("y")), time=ts, live=True, src="證交所即時", limit=limit)
    return out


def _yf_quotes(tickers, tz):
    out = {}
    try:
        import yfinance as yf
        raw = yf.download(list(tickers), period="1d", interval="1m", progress=False, group_by="ticker",
                          auto_adjust=False, threads=True)
    except Exception:
        return out
    if not isinstance(raw.columns, pd.MultiIndex):
        return out
    have = set(raw.columns.get_level_values(0))
    for t in tickers:
        if t not in have:
            continue
        x = raw[t].dropna(subset=["Close"])
        if x.empty:
            continue
        ts = x.index[-1].tz_convert(tz).tz_localize(None) if x.index.tz is not None else x.index[-1]
        out[t] = dict(price=float(x.Close.iloc[-1]), open=float(x.Open.iloc[0]), high=float(x.High.max()),
                      low=float(x.Low.min()), prev=np.nan, time=ts, live=False, src="Yahoo")
    return out


def live_quotes(market, tickers):
    tickers = list(dict.fromkeys(tickers))
    if not tickers:
        return {}
    q = _mis_quotes(tickers) if market == "台股" else {}
    rest = [t for t in tickers if t not in q]
    if rest:
        q.update(_yf_quotes(rest, MARKETS[market]["tz"]))
    return q


# ======================= 以下參考同事「虛擬辦公室」的做法 =======================
# 1. 三大法人買賣超（證交所 T86 + 櫃買中心）
# 2. 鉅亨網新聞 + 利多利空關鍵字打分數
# 3. 法人＋新聞合成「買壓／賣壓」分數，拿來審核推薦方向

def _tw_date(s):
    """'1151201'（民國）或 '20261201' → '2026/12/01'"""
    s = str(s).strip()
    if len(s) == 7:
        return f"{int(s[:3]) + 1911}/{s[3:5]}/{s[5:]}"
    if len(s) == 8:
        return f"{s[:4]}/{s[4:6]}/{s[6:]}"
    return s


def _t86(date_str=None):
    """證交所上市三大法人。date_str：'20261201'，不給就是今天。抓不到回傳 (None, None)。"""
    url = "https://www.twse.com.tw/rwd/zh/fund/T86?selectType=ALLBUT0999&response=json"
    if date_str:
        url += f"&date={date_str}"
    r = requests.get(url, headers=UA, timeout=20)
    r.raise_for_status()
    d = r.json()
    if d.get("stat") != "OK" or not d.get("data"):
        return None, None
    f = d["fields"]

    def col(*keys):
        for i, name in enumerate(f):
            if all(k in name for k in keys):
                return i
        return None
    i_for = col("外陸資買賣超股數", "不含外資自營商")
    i_trust = col("投信買賣超股數")
    i_dealer = f.index("自營商買賣超股數") if "自營商買賣超股數" in f else None
    i_net = len(f) - 1
    out = {}
    for row in d["data"]:
        code = row[0].strip()
        if re.fullmatch(r"[1-9]\d{3}|00\d{2,4}[A-Z]?", code):
            g = lambda i: _num(row[i]) if i is not None else np.nan
            out[code + ".TW"] = dict(net=g(i_net), foreign=g(i_for), trust=g(i_trust), dealer=g(i_dealer))
    return out, _tw_date(d.get("date", date_str or ""))


def _tpex_day(date=None):
    """櫃買中心上櫃三大法人。date：pd.Timestamp；不給就用 OpenAPI 的最新一天。"""
    out = {}
    if date is None:
        r = requests.get("https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading", headers=UA, timeout=20)
        r.raise_for_status()
        rows = r.json()
        for x in rows:
            code = str(x.get("SecuritiesCompanyCode", "")).strip()
            if not re.fullmatch(r"[1-9]\d{3}|00\d{2,4}[A-Z]?", code):
                continue
            k = {key.replace(" ", ""): v for key, v in x.items()}
            out[code + ".TWO"] = dict(
                net=_num(k.get("TotalDifference")),
                foreign=_num(k.get("ForeignInvestorsIncludeMainlandAreaInvestors-Difference")),
                trust=_num(k.get("SecuritiesInvestmentTrustCompanies-Difference")),
                dealer=_num(k.get("Dealers-Difference")))
        return out, (_tw_date(rows[0].get("Date", "")) if rows else None)
    url = ("https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&response=json&date="
           + date.strftime("%Y/%m/%d"))
    js = requests.get(url, headers=UA, timeout=20).json()
    for t in js.get("tables", []):
        for r in t.get("data", []):
            try:   # 欄位：外資(含陸資)合計 10、投信 13、自營商合計 22、三大法人合計 23
                out[r[0].strip() + ".TWO"] = dict(foreign=_num(r[10]), trust=_num(r[13]), dealer=_num(r[22]),
                                                   net=_num(r[23]))
            except (IndexError, AttributeError):
                pass
    return out, (date.strftime("%Y/%m/%d") if out else None)


def get_institutional():
    """台股三大法人買賣超（最近一個「已公布」的交易日；今天的要下午 3～4 點後才有）。
    回傳 (dict ticker → dict(net, foreign, trust, dealer) 單位：股, {"上市": 日期, "上櫃": 日期})"""
    out, dates = {}, {}
    today = pd.Timestamp.now(tz="Asia/Taipei").tz_localize(None).normalize()
    for back in range(0, 8):                       # 今天還沒公布 → 往前找最近一天
        d = today - pd.Timedelta(days=back)
        if d.weekday() >= 5:
            continue
        try:
            got, dt = _t86(d.strftime("%Y%m%d"))
        except Exception:
            break                                  # 連不上就不要一直試
        if got:
            out.update(got)
            dates["上市"] = dt
            break
    try:
        got, dt = _tpex_day()
        if got:
            out.update(got)
            dates["上櫃"] = dt
    except Exception:
        pass
    return out, dates

def inst_score(inst, avg_vol):
    """法人買賣超占平常成交量的比例 → -3～+3 分（同事的算法：買超 5% 的量就算 +1 分）。"""
    if not inst or not avg_vol or pd.isna(inst.get("net")) or avg_vol <= 0:
        return 0.0
    return float(max(-3, min(3, inst["net"] / avg_vol * 20)))


# ---------- 新聞利多利空打分數（同事的關鍵字表，再加一點英文） ----------
_POS = {"漲停": 3, "漲停板": 3, "大漲": 2, "飆漲": 2, "噴出": 2, "創新高": 2, "新高": 1.5, "營收創": 2,
        "獲利成長": 2, "轉盈": 2, "優於預期": 2, "上修": 2, "調升": 1, "買超": 2, "加碼": 1, "大單": 1.5,
        "接單": 1, "訂單": 1, "擴產": 1, "利多": 2, "強勢": 1, "搶進": 2, "看好": 1, "庫藏股": 2,
        "回購": 1, "爆量": 1, "年增": 1, "季增": 1, "月增": 0.5, "成長": 0.5, "漲": 0.5, "旺": 0.5,
        "surge": 2, "soar": 2, "jump": 1.5, "rally": 1.5, "record high": 2, "beats": 2, "beat": 1.5,
        "upgrade": 2, "raises": 1, "raised": 1, "buyback": 1.5, "strong": 1, "gain": 0.5, "rise": 0.5}
_NEG = {"跌停": 3, "跌停板": 3, "大跌": 2, "重挫": 2, "崩跌": 2, "下修": 2, "調降": 1,
        "虧損": 2, "衰退": 2, "賣超": 2, "減碼": 1, "砍單": 2, "利空": 2, "弱勢": 1, "低於預期": 2,
        "處置": 2, "違約": 3, "停工": 2, "裁員": 1, "倒貨": 2, "減產": 1, "警示": 1, "下滑": 1,
        "摜破": 2, "失守": 1.5, "年減": 1, "季減": 1, "月減": 0.5, "跌": 0.5, "淡": 0.5,
        "plunge": 2, "tumble": 2, "slump": 2, "sink": 1.5, "misses": 2, "miss": 1.5, "downgrade": 2,
        "cuts": 1, "lawsuit": 1.5, "probe": 1.5, "layoff": 1, "weak": 1, "fall": 0.5, "drop": 0.5}
_LEX = sorted([(w, s) for w, s in _POS.items()] + [(w, -s) for w, s in _NEG.items()], key=lambda x: -len(x[0]))


def sentiment(text):
    """關鍵字粗略打分數：正的偏利多、負的偏利空，-4～+4。"""
    text, s = (text or "").lower(), 0.0
    for w, v in _LEX:
        if w.isascii():                      # 英文要整個字對上，避免 enterprise 被當成 rise
            text, n = re.subn(r"\b" + re.escape(w) + r"\b", " ", text)
        else:
            n = text.count(w)
            text = text.replace(w, " ")
        s += v * n
    return max(-4.0, min(4.0, s))


def tone_icon(score):
    return "🔺" if score >= 1 else "🔻" if score <= -1 else "▫️"


# ---------- 鉅亨網台股新聞 ----------
def cnyes_news(limit=80):
    """鉅亨網台股新聞＋頭條。每則附上它提到的股票代號（codes）與利多利空分數（score）。"""
    out, seen = [], set()
    for cat, n in (("tw_stock", limit), ("headline", limit // 2)):
        try:
            r = requests.get(f"https://api.cnyes.com/media/api/v1/newslist/category/{cat}?limit={n}",
                             headers=UA, timeout=15)
            r.raise_for_status()
            for x in r.json()["items"]["data"]:
                if x["newsId"] in seen:
                    continue
                seen.add(x["newsId"])
                title = html.unescape(x.get("title") or "")
                summary = html.unescape(x.get("summary") or "")
                codes = [str(m.get("code")) for m in (x.get("market") or [])
                         if re.fullmatch(r"[1-9]\d{3}", str(m.get("code", "")))]
                out.append(dict(title=title, summary=summary, link=f"https://news.cnyes.com/news/id/{x['newsId']}",
                                source="鉅亨網", date=pd.Timestamp(int(x["publishAt"]), unit="s", tz="UTC")
                                .tz_convert("Asia/Taipei").to_pydatetime(),
                                lang="zh", codes=codes, score=sentiment(title * 2 + summary) / 2))
        except Exception:
            pass
    return out


def tag_news(items, uni):
    """用股票名稱幫新聞補標代號（避開「統一」「中華」這類容易誤判的名字）。"""
    ambiguous = {"統一", "大成", "中華", "國產", "亞洲", "台灣", "光明", "全球", "大同", "永大", "美食", "新光",
                 "聯合", "中興", "正道", "鼎元", "日勝", "華新", "遠東", "東元", "合一", "全新", "原相"}
    names = sorted([(re.sub(r"-(KY|DR)$", "", n), c) for c, n in zip(uni.code, uni.name)
                    if len(re.sub(r"-(KY|DR)$", "", n)) >= 2 and re.sub(r"-(KY|DR)$", "", n) not in ambiguous],
                   key=lambda p: -len(p[0]))
    valid = set(uni.code)
    for it in items:
        text = it["title"] + " " + it.get("summary", "")
        codes = set(it.get("codes", [])) & valid
        for nm, c in names:
            if nm in text:
                codes.add(c)
                text = text.replace(nm, " ")
        it["codes"] = sorted(codes)
    return items


def news_scores(items, hours=36):
    """每支股票的新聞分數（越新的新聞權重越高，12 小時減半），回傳 code → (分數, 則數)。"""
    now = pd.Timestamp.now(tz="Asia/Taipei")
    score, cnt = {}, {}
    for it in items:
        if it.get("date") is None:
            continue
        age = (now - pd.Timestamp(it["date"]).tz_convert("Asia/Taipei")).total_seconds() / 3600
        if age > hours:
            continue
        w = 0.5 ** (max(age, 0) / 12)
        for c in it.get("codes", []):
            score[c] = score.get(c, 0) + it.get("score", 0) * w
            cnt[c] = cnt.get(c, 0) + 1
    return {c: (max(-5.0, min(5.0, s)), cnt[c]) for c, s in score.items()}


def pressure(ticker, code, inst_map, nscore, avg_vol):
    """法人＋新聞合成買壓（正）／賣壓（負）分數，跟同事 Nick 的看板一樣。"""
    i = inst_score(inst_map.get(ticker), avg_vol)
    n, cnt = nscore.get(code, (0.0, 0))
    return dict(total=round(i + n, 2), inst=round(i, 2), news=round(n, 2), n_news=cnt,
                lots=(inst_map.get(ticker) or {}).get("net", np.nan) / 1000)


def review(side, p):
    """主管審核（同事 Tom 的邏輯）：法人＋新聞方向跟交易方向相反就標「審慎」。
    side: 'long' 或 'short'；p: pressure() 的結果。回傳 (等級, 說明)"""
    if p is None:
        return "ok", ""
    t = p["total"]
    lots = p["lots"]
    lots_txt = "" if pd.isna(lots) else f"法人{'買' if lots >= 0 else '賣'}超 {abs(lots):,.0f} 張"
    if side == "long" and t <= -1:
        return "warn", "⚠️ 審慎：" + "、".join(x for x in [lots_txt, "新聞偏利空" if p["news"] <= -1 else ""] if x) + "，跟做多方向相反"
    if side == "short" and t >= 1:
        return "warn", "⚠️ 審慎：" + "、".join(x for x in [lots_txt, "新聞偏利多" if p["news"] >= 1 else ""] if x) + "，跟做空方向相反"
    if abs(t) >= 1:
        who = "／".join(x for x in ["法人" if abs(p["inst"]) >= 0.5 else "", "新聞" if abs(p["news"]) >= 0.5 else ""] if x)
        return "good", f"👍 {who or '法人／新聞'}方向一致" + (f"（{lots_txt}）" if lots_txt else "")
    return "ok", lots_txt
