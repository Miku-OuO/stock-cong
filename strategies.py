"""股市蔥蔥蔥 — 四種玩法的策略、回測、今日訊號

玩法：波段（最多抱 20 天）、隔日沖、當沖做多、當沖做空。
每種玩法 × 每個股票池：前 60% 時間（訓練期）挑冠軍，後 40%（驗證期）完全沒碰過，用來驗證。
"""
import itertools

import numpy as np
import pandas as pd


FEE = 0.001425
TAX = {"normal": 0.003, "daytrade": 0.0015}
LOCK = {"on": True}   # 台股才有漲跌停；美股設成 False
TOP_N = 5
PLAYS = ["波段", "隔日沖", "當沖做多", "當沖做空"]
PLAY_DESC = {"波段": "買進後最多抱 20 個交易日，碰到停損/停利就賣",
             "隔日沖": "今天收盤買，明天賣，只留一個晚上",
             "當沖做多": "同一天先買後賣，不留倉",
             "當沖做空": "同一天先賣後買（要有當沖資格），賭它當天會跌"}
MIN_TRADES = {"波段": 30, "隔日沖": 100, "當沖做多": 40, "當沖做空": 40}


def costs_for(market, tw_disc=1.0, us_fee=0.002):
    """回傳一般買賣與當沖的來回總成本。"""
    if market == "台股":
        return {"normal": FEE * tw_disc * 2 + TAX["normal"], "daytrade": FEE * tw_disc * 2 + TAX["daytrade"]}
    return {"normal": us_fee * 2, "daytrade": us_fee * 2}   # 美股沒有證交稅；複委託手續費買賣各收一次


def _stats(r):
    r = np.asarray(r, dtype=float)
    r = r[~np.isnan(r)]
    if len(r) == 0:
        return dict(n=0, win=np.nan, avg=np.nan, avg_win=np.nan, avg_loss=np.nan, worst=np.nan, lo95=np.nan, t=np.nan)
    w, lo = r[r > 0], r[r <= 0]
    se = r.std(ddof=1) / np.sqrt(len(r)) if len(r) > 1 else np.nan
    return dict(n=len(r), win=(r > 0).mean(), avg=r.mean(), avg_win=w.mean() if len(w) else 0.0,
                avg_loss=lo.mean() if len(lo) else 0.0, worst=r.min(), lo95=r.mean() - 1.96 * se,
                t=r.mean() / se if se and se > 0 else np.nan)


def curve_stats(eq):
    """整個組合的成績。t：每天組合報酬的 t 值（同一天好幾筆一起賺賠，比單筆算更保守）；
    h1 / h2：驗證期前半、後半各自的總報酬（兩段都要賺，才不是靠某一段運氣）。"""
    if eq is None or len(eq) < 2:
        return dict(total=np.nan, cagr=np.nan, mdd=np.nan, t=np.nan, h1=np.nan, h2=np.nan)
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    total = eq.iloc[-1] / eq.iloc[0] - 1
    r = eq.pct_change().dropna()
    sd = r.std(ddof=1)
    t = r.mean() / sd * np.sqrt(len(r)) if len(r) > 2 and sd > 0 else np.nan
    mid = len(eq) // 2
    return dict(total=total, cagr=(1 + total) ** (1 / years) - 1 if years > 0 else np.nan,
                mdd=(eq / eq.cummax() - 1).min(), t=t,
                h1=eq.iloc[mid] / eq.iloc[0] - 1, h2=eq.iloc[-1] / eq.iloc[mid] - 1)


# ---------- 大盤多頭濾網（同事波段實驗室的做法：大盤在 50 日均線之上才做多） ----------
MKT = {"up": None}


def set_market(bench):
    """用基準（台股 0050、美股 SPY）判斷大盤多空；回測和今日訊號前都要先呼叫。"""
    c = bench["Close"].astype("float64")
    MKT["up"] = (c > c.rolling(50).mean())


def mkt_up(df):
    if MKT["up"] is None:
        return pd.Series(True, index=df.index)
    return MKT["up"].reindex(df.index).ffill().fillna(False).astype(bool)


def inst_buy(df):
    """三大法人當天買超（InstR＝買賣超股數÷平常成交量）。今天收盤後公布、明天開盤才買，所以只給波段用；
    隔日沖收盤前就要買，那時還不知道當天的法人，研究也證實用前一天的法人沒有幫助。沒有資料（美股）→ 不出訊號。"""
    if "InstR" not in df:
        return pd.Series(False, index=df.index)
    return (df["InstR"] > 0).fillna(False)


def _ret(df, n):
    return df.Close / df.Close.shift(n) - 1


def _rsi2(df):
    d = df.Close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 2, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 2, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def _daily_curve(events, dates):
    """每天挑分數最高的 5 筆，各用 20% 資金；不足 5 筆的部分放現金。"""
    by_day = {}
    for d, sc, r in events:
        by_day.setdefault(d, []).append((sc, r))
    eq, v = [], 1.0
    for d in dates:
        picks = sorted(by_day.get(d, []), key=lambda x: -x[0])[:TOP_N]
        v *= 1 + sum(r for _, r in picks) / TOP_N
        eq.append(v)
    return pd.Series(eq, index=dates)


def _row(play, pool, sname, desc, how, tr, te, cs, **extra):
    return dict(玩法=play, 股票池=pool, 策略=sname, 說明=desc, 操作=how,
                訓練筆數=tr["n"], 訓練勝率=tr["win"], 訓練每筆=tr["avg"], 訓練t=tr["t"],
                驗證筆數=te["n"], 驗證勝率=te["win"], 驗證每筆=te["avg"],
                平均賺=te["avg_win"], 平均賠=te["avg_loss"], 最慘一筆=te["worst"], 驗證下限=te["lo95"],
                驗證總報酬=cs["total"], 驗證最大回落=cs["mdd"], 驗證t=cs["t"], 前半=cs["h1"], 後半=cs["h2"],
                key=f"{play}｜{pool}｜{sname}", **extra)


def _locked(df):  # 收盤漲停鎖死，實際買不到（只有台股）
    if not LOCK["on"]:
        return pd.Series(False, index=df.index)
    return (df["Ret1"] > 0.094) & (df["Close"] >= df["High"])


def _closepos(df):
    rng = (df["High"] - df["Low"]).replace(0, np.nan)
    return (df["Close"] - df["Low"]) / rng


# ======================= 波段 =======================
SWING = {
    "均線轉強": (lambda df: (df.Close > df.MA20) & (df.Close.shift(1) <= df.MA20.shift(1)) & (df.MA20 > df.MA60)
                 & (df.MA20 > df.MA20.shift(5)), lambda df: df.VolRatio,
                 "股價從月線下方站回上方，月線在季線之上、往上走"),
    "突破新高": (lambda df: (df.Close > df.Hi60) & (df.VolRatio > 1.5), lambda df: df.VolRatio,
                 "創 60 天新高，成交量是平常 1.5 倍以上"),
    "多頭拉回": (lambda df: (df.RSI < 35) & (df.Close > df.MA200), lambda df: 50 - df.RSI,
                 "長期趨勢向上（在 200 日均線之上），但短期跌深（RSI 低於 35）"),
    "強勢動能": (lambda df: (df.Ret20 > 0.10) & (df.Close > df.MA60) & (df.Close > df.MA5)
                 & (df.Ret20.shift(1) <= 0.10), lambda df: df.Ret20 * 10,
                 "20 天內漲超過 10%，還在季線和 5 日線之上"),
    "爆量長紅": (lambda df: (df.Ret1 > 0.03) & (df.VolRatio > 2) & (df.Close > df.MA20), lambda df: df.VolRatio,
                 "單日大漲超過 3%，成交量是平常 2 倍以上"),
    # ---- 以下來自同事的波段實驗室 ----
    "三日急跌反彈": (lambda df: _ret(df, 3) <= -0.08, lambda df: -_ret(df, 3) * 10,
                     "3 天內跌超過 8%，賭它反彈"),
    "三日急跌反彈＋大盤多頭": (lambda df: (_ret(df, 3) <= -0.08) & mkt_up(df), lambda df: -_ret(df, 3) * 10,
                              "3 天內跌超過 8%，而且大盤在 50 日均線之上（多頭）"),
    "爆量突破20日高": (lambda df: (df.Close >= df.Close.rolling(20).max()) & (df.VolRatio >= 1.5), lambda df: df.VolRatio,
                       "收盤創 20 天新高，成交量是平常 1.5 倍以上"),
    "爆量突破20日高＋大盤多頭": (lambda df: (df.Close >= df.Close.rolling(20).max()) & (df.VolRatio >= 1.5) & mkt_up(df),
                                lambda df: df.VolRatio, "收盤創 20 天新高、量放大，而且大盤是多頭"),
    "多頭回檔RSI2": (lambda df: (df.Close > df.MA60) & (_rsi2(df) < 10), lambda df: 10 - _rsi2(df),
                     "在季線之上的股票，短短兩天急跌（RSI2 低於 10）"),
    "多頭回檔RSI2＋大盤多頭": (lambda df: (df.Close > df.MA60) & (_rsi2(df) < 10) & mkt_up(df), lambda df: 10 - _rsi2(df),
                              "在季線之上、兩天急跌（RSI2 低於 10），而且大盤是多頭"),
    "五日強勢動能": (lambda df: (_ret(df, 5) >= 0.10) & (df.Close > df.MA20), lambda df: _ret(df, 5) * 10,
                     "5 天漲超過 10%，還在月線之上"),
    "突破新高＋大盤多頭": (lambda df: (df.Close > df.Hi60) & (df.VolRatio > 1.5) & mkt_up(df), lambda df: df.VolRatio,
                          "創 60 天新高、量是平常 1.5 倍以上，而且大盤是多頭"),
    # ---- 加上三大法人（上櫃 2024-06～2026-11 的研究：法人買超時，這幾種訊號之後 5 天明顯比較好） ----
    "三日急跌反彈＋法人買超": (lambda df: (_ret(df, 3) <= -0.08) & inst_buy(df), lambda df: -_ret(df, 3) * 10,
                              "3 天內跌超過 8%，但三大法人當天是買超"),
    "多頭拉回＋法人買超": (lambda df: (df.RSI < 35) & (df.Close > df.MA200) & inst_buy(df), lambda df: 50 - df.RSI,
                          "長期趨勢向上、短期跌深（RSI 低於 35），而且三大法人當天買超"),
    "爆量突破20日高＋法人買超": (lambda df: (df.Close >= df.Close.rolling(20).max()) & (df.VolRatio >= 1.5) & inst_buy(df),
                                lambda df: df.VolRatio, "收盤創 20 天新高、量放大，而且三大法人當天買超"),
    "五日強勢動能＋法人買超": (lambda df: (_ret(df, 5) >= 0.10) & (df.Close > df.MA20) & inst_buy(df),
                              lambda df: _ret(df, 5) * 10, "5 天漲超過 10%、在月線之上，而且三大法人當天買超"),
}
SWING_GRID = list(itertools.product([0.05, 0.08, 0.12], [0.08, 0.15, None], [3, 5, 10, 20]))


def swing_signal(df, sname):
    f, g, _ = SWING[sname]
    return (f(df) & ~_locked(df)).fillna(False), g(df).fillna(0)


_ARR = {}


def _arrays(df):
    """把常用欄位轉成 numpy 陣列並記住（迴圈裡反覆向 pandas 拿資料非常慢）。"""
    a = _ARR.get(id(df))
    if a is None or a[0] is not df:
        a = (df, df["Open"].values, df["High"].values, df["Low"].values, df["Close"].values, df.index.values)
        _ARR[id(df)] = a
    return a[1:]


def _swing_trades(df, sig, score, sl, tp, hold, c, k, start=None, end=None):
    o, h, l, cl, idx = _arrays(df)
    sv, n = sig.values, len(df)
    sc = score.values
    lo_i = df.index.searchsorted(start) if start is not None else 0
    hi_i = df.index.searchsorted(end) if end is not None else n
    end64 = np.datetime64(end) if end is not None else None
    hi_i = min(hi_i, n - 1)
    trades, nxt = [], 0
    for i in np.flatnonzero(sv[lo_i:hi_i]) + lo_i:     # 只看有訊號的日子（結果跟逐日掃一樣，快很多）
        if i < nxt:
            continue
        e = i + 1
        entry = o[e]
        stop, take = entry * (1 - sl), (entry * (1 + tp) if tp else None)
        exit_px, j = None, e
        while j < n:
            if l[j] <= stop:
                exit_px = min(o[j], stop) if j > e else stop
                break
            if take and h[j] >= take:
                exit_px = max(o[j], take) if j > e else take
                break
            if j - e + 1 >= hold:
                exit_px = cl[j]
                break
            j += 1
        if exit_px is None or (end64 is not None and idx[j] >= end64):
            break
        trades.append(dict(code=c, entry_date=pd.Timestamp(idx[e]), exit_date=pd.Timestamp(idx[j]), entry=entry,
                           score=float(sc[i]), ret=exit_px / entry - 1 - k))
        nxt = j + 1
    return trades


def _portfolio(trades, dates, closes):
    by_entry = {}
    for t in trades:
        by_entry.setdefault(t["entry_date"], []).append(t)
    cash, eq, pos = 1.0, [], []
    for d in dates:
        keep = []
        for p in pos:
            if p["exit_date"] <= d:
                cash += p["alloc"] * (1 + p["ret"])
            else:
                keep.append(p)
        pos = keep
        held = {p["code"] for p in pos}
        for t in sorted(by_entry.get(d, []), key=lambda t: -t["score"]):
            if len(pos) >= TOP_N or t["code"] in held:
                continue
            alloc = min(cash, (cash + sum(p["alloc"] for p in pos)) / TOP_N)
            if alloc <= 0:
                break
            cash -= alloc
            pos.append(dict(t, alloc=alloc))
            held.add(t["code"])
        v = cash
        for p in pos:
            px = closes[p["code"]].get(d, np.nan)
            v += p["alloc"] * (px / p["entry"] if pd.notna(px) else 1)
        eq.append(v)
    return pd.Series(eq, index=dates)


def research_swing(data, pool, codes, dates, split, cst):
    k = cst["normal"]
    tr_dates, te_dates = dates[dates < split], dates[dates >= split]
    closes = {c: data[c]["Close"] for c in codes}
    rows, curves = [], {}
    for sname, (_, _, desc) in SWING.items():
        sigs = {c: swing_signal(data[c], sname) for c in codes}
        best = None
        for sl, tp, hold in SWING_GRID:
            tr = []
            for c in codes:
                tr += _swing_trades(data[c], *sigs[c], sl, tp, hold, c, k, start=tr_dates[0], end=split)
            if len(tr) < MIN_TRADES["波段"]:
                continue
            st = _stats([t["ret"] for t in tr])
            if best is None or (st["t"], st["avg"]) > (best[0]["t"], best[0]["avg"]):
                best = (st, (sl, tp, hold))
        if best is None:
            continue
        sl, tp, hold = best[1]
        te = []
        for c in codes:
            te += _swing_trades(data[c], *sigs[c], sl, tp, hold, c, k, start=split)
        eq = _portfolio(te, te_dates, closes)
        how = f"明天開盤買；跌 {sl*100:.0f}% 停損" + (f"、漲 {tp*100:.0f}% 停利" if tp else "") + f"；最多抱 {hold} 個交易日"
        r = _row("波段", pool, sname, desc, how, best[0], _stats([t["ret"] for t in te]), curve_stats(eq),
                 停損=sl, 停利=tp, 持有=hold)
        rows.append(r)
        curves[r["key"]] = eq
    return rows, curves


# ======================= 隔日沖 =======================
OVERNIGHT = {
    "強勢收最高": (lambda df: (df.Ret1 > 0.03) & (_closepos(df) > 0.9) & (df.VolRatio > 1.5),
                   lambda df: df.Ret1 * 10 + df.VolRatio, "今天漲超過 3%、收在當天最高附近、量是平常 1.5 倍以上"),
    "爆量長紅": (lambda df: (df.Ret1 > 0.03) & (df.VolRatio > 2) & (df.Close > df.MA20),
                 lambda df: df.VolRatio, "今天漲超過 3%、量是平常 2 倍以上、站在月線之上"),
    "突破新高": (lambda df: (df.Close > df.Hi60) & (df.VolRatio > 1.5), lambda df: df.VolRatio,
                 "創 60 天新高、量是平常 1.5 倍以上"),
    "急跌反彈": (lambda df: (df.Ret1 < -0.04) & (df.RSI < 30), lambda df: 30 - df.RSI,
                 "今天跌超過 4%、RSI 低於 30"),
    "跌深但長多": (lambda df: (df.Ret1 < -0.03) & (df.Close > df.MA200), lambda df: -df.Ret1 * 10,
                   "今天跌超過 3%，但還在 200 日均線之上"),
    # ---- 加上大盤濾網／同事的訊號 ----
    "爆量長紅＋大盤多頭": (lambda df: (df.Ret1 > 0.03) & (df.VolRatio > 2) & (df.Close > df.MA20) & mkt_up(df),
                          lambda df: df.VolRatio, "今天漲超過 3%、量是平常 2 倍以上、站在月線之上，而且大盤是多頭"),
    "強勢收最高＋大盤多頭": (lambda df: (df.Ret1 > 0.03) & (_closepos(df) > 0.9) & (df.VolRatio > 1.5) & mkt_up(df),
                            lambda df: df.Ret1 * 10 + df.VolRatio, "今天漲超過 3%、收在最高附近、量放大，而且大盤是多頭"),
    "三日急跌反彈": (lambda df: (_ret(df, 3) <= -0.08) & mkt_up(df), lambda df: -_ret(df, 3) * 10,
                     "3 天內跌超過 8%，大盤是多頭，賭隔天反彈"),
}
ON_MODES = {"收盤買→隔天開盤賣": (lambda df: df.Open.shift(-1) / df.Close - 1, "今天收盤前買，明天開盤賣"),
            "收盤買→隔天收盤賣": (lambda df: df.Close.shift(-1) / df.Close - 1, "今天收盤前買，明天收盤前賣")}


def overnight_signal(df, sname):
    f, g, _ = OVERNIGHT[sname]
    return (f(df) & ~_locked(df)).fillna(False), g(df).fillna(0)


def research_overnight(data, pool, codes, dates, split, cst):
    k = cst["normal"]
    rows, curves = [], {}
    for sname, (_, _, desc) in OVERNIGHT.items():
        sigs = {c: overnight_signal(data[c], sname) for c in codes}
        for mname, (f, how) in ON_MODES.items():
            ev = {"tr": [], "te": []}
            for c in codes:
                df = data[c]
                s, sc = sigs[c]
                g = f(df) - k
                m = s & g.notna() & (df.index >= dates[0])
                for d, scv, r in zip(df.index[m], sc[m].values, g[m].values):
                    ev["tr" if d < split else "te"].append((d, scv, r))
            eq = _daily_curve(ev["te"], dates[dates >= split])
            r = _row("隔日沖", pool, f"{sname}（{mname}）", desc, how, _stats([e[2] for e in ev["tr"]]),
                     _stats([e[2] for e in ev["te"]]), curve_stats(eq), 訊號=sname, 模式=mname)
            rows.append(r)
            curves[r["key"]] = eq
    return rows, curves


# ======================= 當沖（做多 / 做空） =======================
# pre：只看昨天就能判斷的條件（盤前候選名單）；cond：加上今天開盤後的條件
INTRADAY = {
    "當沖做多": {
        "開盤一小時走強": dict(entry="10", pre=None, cond=lambda X: (X.h1 > 0.01) & (X.h1pos > 0.8),
                              desc="開盤第一個小時比昨收漲超過 1%，而且收在這一小時的最高附近"),
        "開低反彈": dict(entry="10", pre=None, cond=lambda X: (X.gap < -0.015) & (X.h1body > 0.005),
                         desc="開盤跌超過 1.5%，但第一個小時往上拉"),
        "跌深搶反彈": dict(entry="10", pre=None, cond=lambda X: (X.h1 < -0.03) & (X.h1pos < 0.3),
                           desc="第一個小時比昨收跌超過 3%，收在低檔"),
        "昨天爆量長紅＋今天續強": dict(entry="10", pre=lambda P: (P.prevret > 0.03) & (P.prevvol > 2),
                                      cond=lambda X: X.h1 > 0, desc="昨天爆量大漲超過 3%，今天第一個小時還在漲"),
        # ---- 同事當沖實驗室的「跳空」系列（開盤就進場） ----
        "開低回補（開盤買）": dict(entry="09", pre=None, cond=lambda X: X.gap <= -0.03,
                                desc="開盤比昨收跌超過 3%，開盤就買，賭它回補"),
        "跳空續強（開盤買）": dict(entry="09", pre=None, cond=lambda X: X.gap >= 0.03,
                                desc="開盤比昨收漲超過 3%，開盤就買，賭它繼續漲"),
    },
    "當沖做空": {
        "開高走低": dict(entry="10", pre=None, cond=lambda X: (X.gap > 0.01) & (X.h1body < -0.005),
                         desc="開盤漲超過 1%，但第一個小時往下殺"),
        "開盤一小時走弱": dict(entry="10", pre=None, cond=lambda X: (X.h1 < -0.01) & (X.h1pos < 0.2),
                              desc="第一個小時比昨收跌超過 1%，收在最低附近"),
        "昨天大漲今天開高（10點空）": dict(entry="10", pre=lambda P: P.prevret > 0.05, cond=lambda X: X.gap > 0.01,
                                         desc="昨天大漲超過 5%，今天又開高超過 1%"),
        "昨天大漲今天開高走低": dict(entry="10", pre=lambda P: P.prevret > 0.05,
                                    cond=lambda X: (X.gap > 0.01) & (X.h1body < 0),
                                    desc="昨天大漲超過 5%，今天開高後第一個小時往下"),
        "昨天大漲今天跳空（開盤空）": dict(entry="09", pre=lambda P: P.prevret > 0.05, cond=lambda X: X.gap > 0.02,
                                         desc="昨天大漲超過 5%，今天開盤又跳空漲超過 2%"),
        "RSI過熱開高": dict(entry="10", pre=lambda P: P.rsi > 75, cond=lambda X: X.gap > 0.01,
                            desc="昨天 RSI 超過 75（過熱），今天又開高超過 1%"),
        "開高回補（開盤空）": dict(entry="09", pre=None, cond=lambda X: X.gap >= 0.03,
                                desc="開盤比昨收漲超過 3%，開盤就放空，賭它拉回"),
    },
}


def intraday_how(play, rule, market="台股"):
    side = ("買進", "賣出") if play == "當沖做多" else ("先賣出（放空）", "買回")
    if market == "台股":
        t, end = ("9:00 開盤" if rule["entry"] == "09" else "10:00"), "13:25 前"
    else:
        t = "美東 9:30 開盤（台灣晚上 9:30／10:30）" if rule["entry"] == "09" else "開盤一小時後（美東 10:30）"
        end = "收盤前（美東 15:55）"
    return f"{t}{side[0]}，{end}{side[1]}，不留倉"


def build_intraday(hourly, daily, codes, need_close=True):
    """每支股票每天一列。用「當天第幾根小時 K」判斷，台股（9:00 起）、美股（9:30 起）都適用：
    第 1 根 = 開盤第一小時；第 2 根開盤 = 一小時後進場；最後一根收盤 = 收盤前出場。"""
    frames = []
    for c in codes:
        if c not in hourly or c not in daily:
            continue
        h = hourly[c].astype("float64").copy()
        h["date"] = h.index.normalize()
        g = h.groupby("date")
        first = g.nth(0).set_index("date")
        second = g.nth(1).set_index("date")
        nbar = g.size()
        last = g["Close"].last()
        X = pd.DataFrame(index=first.index)
        X["code"] = c
        pc = last.shift(1)
        o1, h1, l1, c1 = first.Open, first.High, first.Low, first.Close
        X["gap"], X["h1"], X["h1body"] = o1 / pc - 1, c1 / pc - 1, c1 / o1 - 1
        X["h1pos"] = ((c1 - l1) / (h1 - l1)).where(h1 > l1, 0.5)
        X["o9"] = o1
        X["b10"] = second.Open.reindex(X.index)
        X["s13"] = last.where(nbar >= 3)
        d = daily[c]
        cols = ["Ret1", "VolRatio", "RSI"]
        prev = d[cols].astype("float64").shift(1)
        extra = [dt for dt in X.index if dt > d.index[-1]]   # 今天還沒有日線 → 用最後一天當「昨天」
        if extra:
            prev = pd.concat([prev, pd.DataFrame([d[cols].iloc[-1].values] * len(extra), index=extra, columns=cols)])
        X = X.join(prev.rename(columns={"Ret1": "prevret", "VolRatio": "prevvol", "RSI": "rsi"}), how="left")
        X["L09"], X["L10"] = X.s13 / X.o9 - 1, X.s13 / X.b10 - 1
        X["S09"], X["S10"] = 1 - X.s13 / X.o9, 1 - X.s13 / X.b10
        X = X[X.gap.notna()]
        if need_close:
            X = X[X.s13.notna() & X.b10.notna()]
        frames.append(X.reset_index().rename(columns={"index": "date"}))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _rule_mask(X, rule):
    m = rule["cond"](X)
    if rule["pre"] is not None:
        m &= rule["pre"](X)
    return m.fillna(False)


def research_intraday(X, pool, cst, market):
    k = cst["daytrade"]
    ds = np.sort(X.date.unique())
    split = pd.Timestamp(ds[int(len(ds) * 0.6)])
    te_dates = pd.DatetimeIndex(ds[ds >= np.datetime64(split)])
    rows, curves = [], {}
    for play, rules in INTRADAY.items():
        side = "L" if play == "當沖做多" else "S"
        for rname, rule in rules.items():
            col = side + rule["entry"]
            m = _rule_mask(X, rule)
            r = X.loc[m, col] - k
            dts = X.loc[m, "date"]
            tr, te = r[dts < split], r[dts >= split]
            score = X.loc[m, "gap"].abs()
            ev = [(d, s, v) for d, s, v in zip(dts[dts >= split], score[dts >= split], te) if pd.notna(v)]
            eq = _daily_curve(ev, te_dates)
            row = _row(play, pool, rname, rule["desc"], intraday_how(play, rule, market), _stats(tr), _stats(te),
                       curve_stats(eq))
            rows.append(row)
            curves[row["key"]] = eq
    return rows, curves, split


# ======================= 出手門檻（參考同事的風控） =======================
# 同事的程式：期望值要超過門檻、而且「扣掉誤差」之後還是正的，才准下單。
# 這裡一樣：驗證期平均每筆要 ≥ MIN_EDGE，而且 95% 信賴下限 > 0，才算「可信」。
MIN_EDGE = 0.002   # 平均每筆至少賺 0.2%（扣完費用），不然價格差一點就沒了


def grade(ch):
    """strong：證據夠強；weak：有賺但可能是運氣，只觀察；no：不划算
    strong 要同時通過：
      1. 驗證期平均每筆 ≥ 0.2%（扣完費用）
      2. 每筆報酬的 95% 信賴下限 > 0
      3. 整個組合每天報酬的 t 值 > 1.96（同一天很多筆一起賺賠時，這個比較不會高估）
      4. 驗證期前半段、後半段都賺錢（不是靠某一段運氣）"""
    if not (ch["訓練每筆"] > 0 and ch["驗證每筆"] > 0):
        return "no"
    if pd.notna(ch.get("驗證總報酬")) and ch["驗證總報酬"] <= 0:     # 每筆平均是正的，但整個組合是賠的
        return "no"
    ok = ch["驗證每筆"] >= MIN_EDGE and pd.notna(ch.get("驗證下限")) and ch["驗證下限"] > 0
    if "驗證t" in ch:
        ok = ok and pd.notna(ch["驗證t"]) and ch["驗證t"] > 1.96 and ch["前半"] > 0 and ch["後半"] > 0
    return "strong" if ok else "weak"


def checks(ch):
    """給畫面用：每一項可信度檢查有沒有過。"""
    g = lambda k: ch.get(k, np.nan)
    return [("平均每次賺 0.2% 以上", pd.notna(g("驗證每筆")) and g("驗證每筆") >= MIN_EDGE),
            ("扣掉運氣成分還是賺（95% 下限 > 0）", pd.notna(g("驗證下限")) and g("驗證下限") > 0),
            ("整個組合每天的成績夠穩（t > 1.96）", pd.notna(g("驗證t")) and g("驗證t") > 1.96),
            ("驗證期前半、後半都賺", pd.notna(g("前半")) and g("前半") > 0 and pd.notna(g("後半")) and g("後半") > 0)]


def grade_of(ch):
    """相容舊資料：還沒重新回測（沒有「驗證下限」）時，照以前的 worth 判斷。"""
    if ch is None:
        return "no"
    if ch.get("grade"):
        return ch["grade"]
    if "驗證下限" in ch:
        return grade(ch)
    return "strong" if ch.get("worth") else "no"


# ======================= 避免倖存者偏差 =======================
def point_in_time_pools(daily, pools, split, days=180):
    """「熱門股」是用今天的成交金額排的，今天最熱門的股票多半是過去一年漲最多的，
    拿它們回測追強勢的方法會好看得不真實。回測改用「驗證期開始前半年」的平均成交金額重新分組；
    那時還沒上市（沒有資料）的股票不拿來回測（今天的訊號照樣會看）。"""
    if "熱門股" not in pools:
        return pools
    n_hot = len(pools["熱門股"])
    stocks = [t for p in ("熱門股", "一般股") for t in pools.get(p, [])]
    lo = split - pd.Timedelta(days=days)
    val = {}
    for t in stocks:
        d = daily.get(t)
        if d is None:
            continue
        d = d[(d.index < split) & (d.index >= lo)]
        if len(d) > 60:
            val[t] = float((d["Close"].astype("float64") * d["Volume"].astype("float64")).mean())
    rank = sorted(val, key=lambda t: -val[t])
    out = {p: v for p, v in pools.items() if p not in ("熱門股", "一般股")}
    out["熱門股"], out["一般股"] = rank[:n_hot], rank[n_hot:]
    return out


# ======================= 全部一起跑 =======================
def run_all(market, daily, hourly, bench, cst, pools):
    """pools: {股票池名稱: [ticker, ...]}"""
    LOCK["on"] = market == "台股"
    set_market(bench)
    _ARR.clear()
    dates = bench.index[bench.index >= bench.index[220]]
    split = dates[int(len(dates) * 0.6)]
    pools = point_in_time_pools(daily, pools, split)
    rows, curves, splits = [], {}, {"波段": split, "隔日沖": split}
    for pool, codes in pools.items():
        codes = [c for c in codes if c in daily and len(daily[c]) > 300]
        if not codes:
            continue
        pc = cst
        if market == "台股" and pool == "ETF":     # ETF 證交稅 0.1%（當沖也一樣）
            fee2 = cst["daytrade"] - TAX["daytrade"]
            pc = {"normal": fee2 + 0.001, "daytrade": fee2 + 0.001}
        for fn in (research_swing, research_overnight):
            r, c = fn(daily, pool, codes, dates, split, pc)
            rows += r
            curves.update(c)
        X = build_intraday(hourly, daily, [c for c in codes if c in hourly])
        if len(X):
            r, c, isplit = research_intraday(X, pool, pc, market)
            rows += r
            curves.update(c)
            splits["當沖做多"] = splits["當沖做空"] = isplit
    table = pd.DataFrame(rows)
    champs = {}
    for (play, pool), g in table.groupby(["玩法", "股票池"]):
        ok = g[g["訓練筆數"] >= MIN_TRADES[play]]
        if ok.empty:
            continue
        # 只看訓練期挑冠軍，不偷看驗證期。用「穩定度」（t 值）挑，不用「平均賺最多」：
        # 平均最高的常常是大起大落、靠幾次運氣（同事的實驗室也是這樣挑）。
        # 先限定訓練期平均每筆 ≥ 0.2%（不然扣完費用價格差一點就沒了），都沒有才放寬。
        pick = ok[(ok["訓練每筆"] >= MIN_EDGE) & ok["訓練t"].notna()]
        pick = pick if len(pick) else ok
        best = pick.sort_values(["訓練t", "訓練每筆"], ascending=False).iloc[0]
        g = grade(best)
        champs[(play, pool)] = dict(best, worth=g != "no", grade=g)
    b = bench["Close"].astype("float64")
    beq = b[b.index >= split] / b[b.index >= split].iloc[0]
    return dict(table=table, curves=curves, champs=champs, splits=splits, bench_curve=beq,
                bench=curve_stats(beq))


# ======================= 今日訊號 =======================
def today_daily(daily, play, champ, codes, market="台股"):
    """波段、隔日沖：看最後一根日 K 有沒有出訊號。"""
    LOCK["on"] = market == "台股"
    out = []
    for c in codes:
        if c not in daily:
            continue
        df = daily[c]
        if play == "波段":
            s, sc = swing_signal(df, champ["策略"])
        else:
            s, sc = overnight_signal(df, champ["訊號"])
        if len(s) and s.iloc[-1]:
            out.append(dict(code=c, score=float(sc.iloc[-1]), status="✅ 出訊號"))
    return sorted(out, key=lambda p: -p["score"])


def today_intraday(hourly_recent, daily, play, champ, codes, today):
    """當沖：開盤前列候選，開盤後判斷有沒有符合條件。"""
    rule = INTRADAY[play][champ["策略"]]
    X = build_intraday(hourly_recent, daily, codes, need_close=False)
    X = X[X.date == today] if len(X) else X
    out = []
    if len(X):  # 已經開盤
        for _, x in X.iterrows():
            xs = pd.DataFrame([x])
            pre_ok = True if rule["pre"] is None else bool(rule["pre"](xs).iloc[0])
            if not pre_ok:
                continue
            ok = bool(rule["cond"](xs).fillna(False).iloc[0])
            entry = x.o9 if rule["entry"] == "09" else x.b10
            out.append(dict(code=x.code, score=abs(x.gap), gap=x.gap, h1=x.h1,
                            entry=float(entry) if pd.notna(entry) else None, entry_at=rule["entry"],
                            status="✅ 符合條件" if ok else "❌ 今天不符合"))
        out = sorted([p for p in out if p["status"].startswith("✅")], key=lambda p: -p["score"]) + \
              ([p for p in out if not p["status"].startswith("✅")] if rule["pre"] is not None else [])
        return out, "open"
    # 還沒開盤：只能列出昨天就符合前提的候選
    if rule["pre"] is None:
        return [], "pre_none"
    for c in codes:
        if c not in daily:
            continue
        r = daily[c].iloc[-1]
        P = pd.DataFrame([dict(prevret=float(r.Ret1), prevvol=float(r.VolRatio), rsi=float(r.RSI))])
        if bool(rule["pre"](P).fillna(False).iloc[0]):
            out.append(dict(code=c, score=float(r.Ret1), status="⏳ 等開盤確認"))
    return sorted(out, key=lambda p: -p["score"]), "pre"


# ======================= 推薦程度（搜尋、自選股用） =======================
LEVELS = {
    5: ("🌟 值得注意", "今天出現「這種玩法目前最好的方法」的訊號，而且這個方法回測扣完費用是賺的"),
    4: ("👍 有訊號", "今天出現回測扣完費用有賺的訊號，但不是該玩法最好的方法"),
    3: ("🙂 趨勢偏多", "今天沒有訊號；股價在月線、季線之上（只是描述趨勢，沒有回測，不算推薦）"),
    2: ("😐 普通", "今天沒有訊號；趨勢不明顯（只是描述趨勢，沒有回測，不算推薦）"),
    1: ("🥶 趨勢偏弱", "今天沒有訊號；股價在月線、季線之下（只是描述趨勢，沒有回測，不算推薦）"),
}


def rate_stocks(daily, pool_of, R, market, intraday_hits=None):
    """每支股票給 1～5 級。intraday_hits：{(玩法, ticker): True}，今天當沖冠軍方法有出訊號的股票。"""
    LOCK["on"] = market == "台股"
    tbl = R["table"].set_index("key")
    champs = R["champs"]
    intraday_hits = intraday_hits or {}
    out = {}
    for t, df in daily.items():
        pool = pool_of.get(t)
        if pool is None or len(df) < 70:
            continue
        hits = []   # (等級, 玩法, 方法名稱, 表格那一列)
        fired = [("波段", n, f"波段｜{pool}｜{n}") for n in SWING if swing_signal(df, n)[0].iloc[-1]]
        for n in OVERNIGHT:
            if overnight_signal(df, n)[0].iloc[-1]:
                keys = [f"隔日沖｜{pool}｜{n}（{m}）" for m in ON_MODES]
                keys = [k for k in keys if k in tbl.index]
                if keys:
                    best = max(keys, key=lambda k: (tbl.loc[k, "驗證每筆"] if pd.notna(tbl.loc[k, "驗證每筆"]) else -9))
                    fired.append(("隔日沖", n, best))
        for play in ("當沖做多",):
            ch = champs.get((play, pool))
            if ch is not None and intraday_hits.get((play, t)):
                fired.append((play, ch["策略"], ch["key"]))
        for play, n, key in fired:
            if key not in tbl.index:
                continue
            row = tbl.loc[key]
            ch = champs.get((play, pool))
            good = (row["訓練筆數"] >= MIN_TRADES[play] and row["訓練每筆"] > 0 and row["驗證每筆"] > 0)
            if ch is not None and ch["key"] == key and grade_of(ch) == "strong":
                hits.append((5, play, n, row))
            elif good:
                hits.append((4, play, n, row))
        r = df.iloc[-1]
        if hits:
            level = max(h[0] for h in hits)
        elif r.Close > r.MA20 > r.MA60:
            level = 3
        elif r.Close < r.MA20 < r.MA60:
            level = 1
        else:
            level = 2
        short = False
        ch = champs.get(("當沖做空", pool))
        if ch is not None and grade_of(ch) != "no" and intraday_hits.get(("當沖做空", t)):
            short = True
        out[t] = dict(level=level, hits=sorted(hits, key=lambda h: -h[0]), short=short)
    return out
