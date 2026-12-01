"""三大法人歷史資料（上市＋上櫃，每天每支股票的買賣超股數），存成 data/inst_tw.pkl.gz。

研究結果：波段訊號出現那天如果三大法人是買超，之後 5 天的報酬明顯比較好（上櫃 2024-06～2026-11）。
要用 5 年資料正式回測，需要先把歷史補齊：

  python build_inst.py --days 1300 --minutes 300   第一次：補 5 年（GitHub「補抓三大法人歷史」工作）
  python build_inst.py --days 15                   每天：補最近 15 天（每日更新時順便跑）

證交所、櫃買中心都會擋太頻繁的請求，所以每次間隔約 3 秒，上市、上櫃同時抓。
"""
import argparse
import gzip
import os
import pickle
import threading
import time

import pandas as pd

import core

PATH = "data/inst_tw.pkl.gz"
GAP = {"twse": 6.0, "tpex": 3.2}     # 證交所擋得比較兇（連續抓 200 多天就被擋），放慢一點


def load():
    try:
        with gzip.open(PATH, "rb") as f:
            return pickle.load(f)
    except Exception:
        return dict(twse={}, tpex={})          # 來源 → {日期: {ticker: 買賣超股數} 或 None（那天休市/沒資料）}


def save(store):
    os.makedirs("data", exist_ok=True)
    tmp = PATH + ".tmp"
    with gzip.open(tmp, "wb", compresslevel=6) as f:
        pickle.dump(store, f, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, PATH)


def _twse(d):
    got, _ = core._t86(d.strftime("%Y%m%d"))
    return {t: v["net"] for t, v in (got or {}).items()} or None


def _tpex(d):
    got, _ = core._tpex_day(d)
    return {t: v["net"] for t, v in (got or {}).items()} or None


def worker(store, src, fn, days, deadline, lock, stats):
    fails, gap = 0, GAP[src]
    todo = [d for d in days if not (d in store[src] and store[src][d] is not None)]
    i = 0
    while i < len(todo) and time.time() < deadline:
        d = todo[i]
        try:
            v = fn(d)
            fails = 0
        except Exception:
            fails += 1
            if fails >= 6:                     # 一直失敗（被擋或網站壞了）就先停，下次再補
                stats[src + "_err"] = "連續失敗，先停止"
                break
            time.sleep(min(600, 30 * 2 ** (fails - 1)))   # 被擋：等 30 秒、1 分、2 分…再試同一天
            continue
        with lock:
            store[src][d] = v
            stats[src] = stats.get(src, 0) + 1
        i += 1
        time.sleep(gap)


def matrix(store):
    """→ DataFrame（日期 × ticker）的三大法人買賣超股數。"""
    rows = {}
    for src in ("twse", "tpex"):
        for d, v in store.get(src, {}).items():
            if v:
                rows.setdefault(d, {}).update(v)
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame.from_dict(rows, orient="index").sort_index().astype("float32")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=15, help="往回補幾個「平日」")
    ap.add_argument("--minutes", type=float, default=20, help="最多跑幾分鐘")
    a = ap.parse_args()
    store = load()
    today = pd.Timestamp.now(tz="Asia/Taipei").tz_localize(None).normalize()
    days = [d for d in pd.bdate_range(end=today, periods=a.days)][::-1]        # 新的先補
    # 已經確定是「沒資料」的日子（休市）超過 10 天就不再重試
    for src in ("twse", "tpex"):
        for d, v in list(store[src].items()):
            if v is None and (today - d).days <= 10:
                del store[src][d]
    lock, stats = threading.Lock(), {}
    deadline = time.time() + a.minutes * 60
    th = [threading.Thread(target=worker, args=(store, s, fn, days, deadline, lock, stats))
          for s, fn in (("twse", _twse), ("tpex", _tpex))]
    for t in th:
        t.start()
    last = time.time()
    while any(t.is_alive() for t in th):
        time.sleep(5)
        if time.time() - last > 120:          # 每 2 分鐘存一次，中途被停也不會白做
            with lock:
                save(store)
            last = time.time()
            print(f"  進度：{stats}", flush=True)
    save(store)
    M = matrix(store)
    have = {s: sum(1 for v in store[s].values() if v) for s in ("twse", "tpex")}
    print(f"三大法人歷史：上市 {have['twse']} 天、上櫃 {have['tpex']} 天；本次新增 {stats}"
          + (f"；範圍 {M.index[0]:%Y-%m-%d} ～ {M.index[-1]:%Y-%m-%d}" if len(M) else ""), flush=True)


if __name__ == "__main__":
    main()
