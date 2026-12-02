"""每天收盤後由 GitHub Actions 執行：下載資料、回測所有手續費選項，存成 data/<市場>.pkl.gz。
App 打開時只要讀這個小檔案，幾秒就好。

本機手動執行：python build_data.py            （兩個市場都做）
             python build_data.py 台股
"""
import gzip
import json
import os
import pickle
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import core
import office_feed
import strategies as S

DEFAULT_FEE = {"台股": "2.8 折", "美股": "0.1%"}   # 美股：國泰複委託 0.1%、無低消
_JOB = {}


def _one(item):
    """在子程序裡跑一種手續費的回測（資料用 fork 繼承，不用重新傳）。"""
    label, cst = item
    t1 = time.time()
    market, daily, hourly, bench, pools = _JOB["args"]
    R = S.run_all(market, daily, hourly, bench, cst, pools)
    print(f"[{market}] 回測 {label} 完成，{time.time()-t1:.0f} 秒", flush=True)
    return label, R


def attach_inst(daily):
    """把三大法人歷史接到每支台股的日 K：InstR＝當天法人買賣超股數 ÷ 前 20 天平均成交量。"""
    try:
        import build_inst
        M = build_inst.matrix(build_inst.load())
    except Exception as e:
        print(f"[台股] 三大法人歷史讀取失敗：{e}", flush=True)
        return
    if M.empty:
        print("[台股] 還沒有三大法人歷史（GitHub 上跑一次「補抓三大法人歷史」）", flush=True)
        return
    n = 0
    for t, df in daily.items():
        if t not in M:
            continue
        net = M[t].reindex(df.index)
        vol = df["Volume"].astype("float64").rolling(20).mean().shift(1)
        df["InstR"] = (net / vol).astype("float32")
        n += 1
    print(f"[台股] 三大法人歷史 {M.index[0]:%Y-%m-%d} ～ {M.index[-1]:%Y-%m-%d}，接到 {n} 支", flush=True)


def cost_options(market):
    if market == "台股":
        return {k: S.costs_for("台股", tw_disc=v) for k, v in core.TW_FEE_OPTIONS.items()}
    return {f"{x}%": S.costs_for("美股", us_fee=x / 100) for x in core.US_FEE_OPTIONS}


def previous_last_day(market):
    path = f"data/{'tw' if market == '台股' else 'us'}.pkl.gz"
    try:
        with gzip.open(path, "rb") as f:
            return pickle.load(f)["last_day"]
    except Exception:
        return None


def build(market):
    t0 = time.time()
    cfg = core.MARKETS[market]
    uni = core.get_universe(market)
    daily = core.load_daily(list(uni.ticker) + [cfg["bench"]])
    if market == "台股":
        attach_inst(daily)
    bench = daily[cfg["bench"]] if (uni.ticker == cfg["bench"]).any() else daily.pop(cfg["bench"])
    # 防呆：Yahoo 偶爾會少給最新一天（尤其是大盤基準），這時新資料反而比上一版舊，就不要覆蓋
    newest = max(df.index[-1] for df in daily.values())
    prev = previous_last_day(market)
    if bench.index[-1] < newest or (prev is not None and bench.index[-1] < prev):
        print(f"[{market}] 資料不完整：基準只到 {bench.index[-1]:%Y-%m-%d}，個股最新 {newest:%Y-%m-%d}"
              + (f"，上一版是 {prev:%Y-%m-%d}" if prev is not None else "") + "。這次不更新，保留上一版。", flush=True)
        return
    hot = core.hot_tickers(uni, market)
    hourly = core.load_hourly(hot, cfg["tz"])
    recent = core.load_hourly(hot, cfg["tz"], period="5d")
    pools = {p: [t for t in uni.ticker[uni.pool == p] if t in daily] for p in core.POOL_NAMES}
    pools = {p: v for p, v in pools.items() if v}
    print(f"[{market}] 下載完成 {len(daily)} 支日線、{len(hourly)} 支小時線，{time.time()-t0:.0f} 秒", flush=True)

    # 好幾種手續費同時算（GitHub 的機器有 4 核心）
    _JOB["args"] = (market, daily, hourly, bench, pools)
    opts = list(cost_options(market).items())
    workers = max(1, min(len(opts), os.cpu_count() or 1))
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            research = dict(ex.map(_one, opts))
    else:
        research = dict(map(_one, opts))
    S.set_market(bench)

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

    # 給虛擬辦公室用的「大腦」（預設手續費）
    try:
        fee = DEFAULT_FEE[market]
        brain = office_feed.build(market, uni, daily, bench, recent, research[fee], fee)
        bpath = f"data/brain_{'tw' if market == '台股' else 'us'}.json"
        with open(bpath, "w", encoding="utf-8") as f:
            json.dump(brain, f, ensure_ascii=False, indent=1)
        print(f"[{market}] 大腦 {bpath}：冠軍 {len(brain['champions'])} 組、今日訊號 {len(brain['picks'])} 筆", flush=True)
    except Exception as e:                       # 大腦壞掉不能影響 App 的主要資料
        print(f"[{market}] 大腦產生失敗：{type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    for m in (sys.argv[1:] or list(core.MARKETS)):
        build(m)
