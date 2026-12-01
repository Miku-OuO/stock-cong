"""每天產出一份「大腦」資料（JSON），給本機虛擬辦公室和雲端辦公室分頁共用。

內容：每種玩法 × 股票池的冠軍方法和可信度、今天出訊號的股票（附法人＋新聞審核）、
法人＋新聞熱度榜。本機辦公室不用裝一堆東西，只要讀這個 JSON 就知道今天該提什麼案。
"""
import math

import numpy as np
import pandas as pd

import core
import strategies as S


def _f(x, nd=6):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else round(x, nd)


def _champ(ch):
    return dict(
        play=ch["玩法"], pool=ch["股票池"], strategy=ch["策略"], desc=ch["說明"], how=ch["操作"],
        grade=S.grade_of(ch), checks=[[k, bool(v)] for k, v in S.checks(ch)],
        n=int(ch["驗證筆數"]), win=_f(ch["驗證勝率"]), avg=_f(ch["驗證每筆"]), lo95=_f(ch.get("驗證下限")),
        t=_f(ch.get("驗證t"), 3), h1=_f(ch.get("前半")), h2=_f(ch.get("後半")), total=_f(ch["驗證總報酬"]),
        mdd=_f(ch["驗證最大回落"]), worst=_f(ch["最慘一筆"]), avg_win=_f(ch["平均賺"]), avg_loss=_f(ch["平均賠"]),
        stop=_f(ch.get("停損")), take=_f(ch.get("停利")), hold=_f(ch.get("持有"), 0), key=ch["key"])


def build(market, uni, daily, bench, recent, R, fee_label):
    S.LOCK["on"] = market == "台股"
    S.set_market(bench)
    names, codes = dict(zip(uni.ticker, uni.name)), dict(zip(uni.ticker, uni.code))
    pools = {p: [t for t in uni.ticker[uni.pool == p] if t in daily] for p in core.POOL_NAMES}

    if market == "台股":
        inst, inst_dates = core.get_institutional()
        items = core.tag_news(core.cnyes_news(), uni)
    else:
        inst, inst_dates, items = {}, {}, []
    nscore = core.news_scores(items)

    def press(t):
        vol = daily[t]["Volume"].tail(20).mean() if t in daily else None
        return core.pressure(t, codes.get(t, t), inst, nscore, vol)

    champs, picks = [], []
    today = pd.Timestamp(bench.index[-1])
    for (play, pool), ch in sorted(R["champs"].items()):
        c = _champ(ch)
        champs.append(c)
        if c["grade"] == "no":
            continue
        cand = [t for t in pools.get(pool, []) if t in daily]
        if play in ("波段", "隔日沖"):
            got, state = S.today_daily(daily, play, ch, cand, market), "daily"
        else:
            got, state = S.today_intraday(recent, daily, play, ch, [t for t in cand if t in recent], today)
        for p in got[:S.TOP_N * 2]:
            t = p["code"]
            if not p["status"].startswith(("✅", "⏳")):
                continue
            side = "short" if play == "當沖做空" else "long"
            pr = press(t)
            lvl, why = core.review(side, pr)
            r = daily[t].iloc[-1]
            stop_px = _f(r.Close * (1 - ch["停損"]), 2) if play == "波段" and pd.notna(ch.get("停損")) else None
            picks.append(dict(play=play, pool=pool, ticker=t, code=codes.get(t, t), name=names.get(t, ""),
                              side=side, status=p["status"], score=_f(p.get("score"), 4), grade=c["grade"],
                              strategy=c["strategy"], how=c["how"], desc=c["desc"], close=_f(r.Close, 2),
                              ret1=_f(r.Ret1), volratio=_f(r.VolRatio, 2), stop_price=stop_px,
                              review=dict(level=lvl, text=why), pressure={k: _f(v, 3) for k, v in pr.items()}))
    # 審核不過的排後面；可信度高的排前面
    order = {"strong": 0, "weak": 1}
    picks.sort(key=lambda p: (order.get(p["grade"], 2), p["review"]["level"] == "warn", -(p["score"] or 0)))

    board = {"buy": [], "sell": []}
    if market == "台股":
        rows = []
        for t in daily:
            if t not in inst and codes.get(t, t) not in nscore:
                continue
            pr = press(t)
            if abs(pr["total"]) >= 1:
                rows.append(dict(ticker=t, code=codes.get(t, t), name=names.get(t, ""),
                                 close=_f(daily[t]["Close"].iloc[-1], 2), **{k: _f(v, 3) for k, v in pr.items()}))
        board["buy"] = sorted([x for x in rows if x["total"] > 0], key=lambda x: -x["total"])[:10]
        board["sell"] = sorted([x for x in rows if x["total"] < 0], key=lambda x: x["total"])[:10]

    news = [dict(title=it["title"], link=it["link"], codes=it.get("codes", []), score=_f(it.get("score"), 2),
                 date=it["date"].isoformat() if it.get("date") else None) for it in items[:40]]
    up = S.MKT["up"]
    return dict(
        version=1, market=market, built_at=pd.Timestamp.now(tz="Asia/Taipei").isoformat(timespec="seconds"),
        last_day=str(today.date()), fee=fee_label, min_edge=S.MIN_EDGE, top_n=S.TOP_N,
        market_up=bool(up.iloc[-1]) if up is not None and len(up) else None,
        bench=dict(name=core.MARKETS[market]["bench_name"], **{k: _f(v) for k, v in R["bench"].items()}),
        splits={k: str(pd.Timestamp(v).date()) for k, v in R["splits"].items()},
        inst_dates=inst_dates, champions=champs, picks=picks, board=board, news=news)
