"""每天收盤後由 GitHub Actions 執行：下載資料、回測所有手續費選項，存成 data/<市場>.pkl.gz。
App 打開時只要讀這個小檔案，幾秒就好。

本機手動執行：python build_data.py            （兩個市場都做）
             python build_data.py 台股
"""
import gzip
import os
import pickle
import sys
import time

import core
import strategies as S


def cost_options(market):
    if market == "台股":
        return {k: S.costs_for("台股", tw_disc=v) for k, v in core.TW_FEE_OPTIONS.items()}
    return {f"{x}%": S.costs_for("美股", us_fee=x / 100) for x in core.US_FEE_OPTIONS}


def build(market):
    t0 = time.time()
    cfg = core.MARKETS[market]
    uni = core.get_universe(market)
    daily = core.load_daily(list(uni.ticker) + [cfg["bench"]])
    bench = daily[cfg["bench"]] if (uni.ticker == cfg["bench"]).any() else daily.pop(cfg["bench"])
    hot = core.hot_tickers(uni, market)
    hourly = core.load_hourly(hot, cfg["tz"])
    recent = core.load_hourly(hot, cfg["tz"], period="5d")
    pools = {p: [t for t in uni.ticker[uni.pool == p] if t in daily] for p in core.POOL_NAMES}
    pools = {p: v for p, v in pools.items() if v}
    print(f"[{market}] 下載完成 {len(daily)} 支日線、{len(hourly)} 支小時線，{time.time()-t0:.0f} 秒", flush=True)

    research = {}
    for label, cst in cost_options(market).items():
        t1 = time.time()
        research[label] = S.run_all(market, daily, hourly, bench, cst, pools)
        print(f"[{market}] 回測 {label} 完成，{time.time()-t1:.0f} 秒", flush=True)

    uni = uni[uni.ticker.isin(daily)].reset_index(drop=True)
    pool_of = dict(zip(uni.ticker, uni.pool))
    ratings = {label: S.rate_stocks(daily, pool_of, R, market) for label, R in research.items()}
    snap = dict(
        market=market, built_at=time.time(), last_day=bench.index[-1],
        uni=uni,
        daily={t: df.tail(core.TAIL_DAYS) for t, df in daily.items()},
        bench=bench.tail(core.TAIL_DAYS),
        hot=hot, recent=recent, research=research, ratings=ratings,
    )
    os.makedirs("data", exist_ok=True)
    path = f"data/{'tw' if market == '台股' else 'us'}.pkl.gz"
    with gzip.open(path, "wb", compresslevel=6) as f:
        pickle.dump(snap, f, protocol=pickle.HIGHEST_PROTOCOL)
    print(f"[{market}] 存檔 {path}：{os.path.getsize(path)/1e6:.1f} MB，總共 {time.time()-t0:.0f} 秒", flush=True)


if __name__ == "__main__":
    for m in (sys.argv[1:] or list(core.MARKETS)):
        build(m)
