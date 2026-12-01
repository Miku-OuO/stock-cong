from datetime import datetime
from zoneinfo import ZoneInfo

import gzip
import os
import pickle
import threading
import time

import json

import requests
from streamlit_js_eval import streamlit_js_eval

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import importlib

import core
import strategies as S

# 程式更新後，雲端主機有時還留著舊版的 core / strategies，偵測到檔案變新就重新載入
for _m in (core, S):
    _mt = os.path.getmtime(_m.__file__)
    if getattr(_m, "_loaded_mtime", None) != _mt:
        importlib.reload(_m)
        _m._loaded_mtime = _mt

st.set_page_config(page_title="股市蔥蔥蔥", page_icon="🌱", layout="centered")

# ======================= 外觀 =======================
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700;900&display=swap');
html, body, [class*="css"], .stMarkdown, button, input {font-family:'Noto Sans TC', sans-serif;}
.stApp {background: linear-gradient(180deg,#eefbe7 0%,#fffaf0 45%,#fff5f8 100%);}
.block-container {padding-top:3.2rem; max-width:860px;}
header[data-testid="stHeader"] {background:transparent;}

.hero {background:linear-gradient(135deg,#7ed957 0%,#43b97f 100%); color:white; border-radius:28px;
       padding:22px 26px; box-shadow:0 10px 30px rgba(67,185,127,.25); position:relative; overflow:hidden;}
.hero h1 {font-size:2.1rem; font-weight:900; margin:0; color:white; letter-spacing:1px;}
.hero p {margin:.3rem 0 0; opacity:.95; font-size:1rem;}
.hero .bubble {position:absolute; right:-10px; top:-18px; font-size:7rem; opacity:.22; transform:rotate(12deg);}
.hero .chip {display:inline-block; background:rgba(255,255,255,.25); border-radius:99px; padding:3px 12px;
             font-size:.8rem; margin-top:10px; margin-right:6px;}

.sec {font-size:1.25rem; font-weight:900; margin:1.4rem 0 .5rem; color:#2d3b2a;}

.grid {display:grid; grid-template-columns:1fr 1fr; gap:12px;}
.play {background:white; border-radius:22px; padding:14px 14px 12px; box-shadow:0 4px 18px rgba(0,0,0,.06);
       border:3px solid transparent;}
@media (max-width:640px){ .play{padding:12px 10px 10px;} .play .emo{font-size:1.6rem!important;}
  .play .nm{font-size:1rem!important;} .badge{font-size:.78rem!important; padding:3px 9px!important;}
  .hero h1{font-size:1.7rem!important;} .hero .bubble{font-size:5rem!important;} }
.play.on {border-color:#7ed957; background:#fbfff8; box-shadow:0 6px 22px rgba(67,185,127,.25);}
.play {transition:transform .12s, box-shadow .12s; cursor:pointer; height:100%;}
div[class*="st-key-card"] {position:relative;}
div[class*="st-key-card"]:hover .play {transform:translateY(-3px); box-shadow:0 10px 26px rgba(0,0,0,.10);}
div[class*="st-key-btn"] {position:absolute !important; inset:0 !important; z-index:5; margin:0 !important; height:100% !important;}
div[class*="st-key-btn"] div[data-testid="stButton"], div[class*="st-key-btn"] button {width:100% !important; height:100% !important;}
div[class*="st-key-btn"] button {opacity:0; cursor:pointer;}
.st-key-cards {gap:14px !important;}
.st-key-cards div[data-testid="stHorizontalBlock"] {margin-bottom:14px !important;}
.st-key-cards div[data-testid="stHorizontalBlock"] {flex-wrap:nowrap !important; gap:12px !important;}
.st-key-cards div[data-testid="stColumn"] {min-width:0 !important; flex:1 1 0 !important; width:auto !important;}
.play .emo {font-size:2rem; line-height:1;}
.play .nm {font-weight:900; font-size:1.1rem; margin-top:6px; color:#2d3b2a;}
.play .ds {font-size:.8rem; color:#7b857a; margin:2px 0 10px;}
.badge {display:inline-block; border-radius:99px; padding:4px 12px; font-weight:700; font-size:.85rem;}
.b-go {background:#dcf7cf; color:#2f7a12;} .b-rest {background:#fff1c9; color:#946400;}
.b-no {background:#f1f1f1; color:#888;} .b-wait {background:#dde8ff; color:#2c4fb3;}
.b-weak {background:#ffe6d5; color:#b2560d;}
.rev {border-radius:12px; padding:7px 12px; margin-top:8px; font-size:.88rem; font-weight:700;}
.rev.warn {background:#fff1e6; color:#b2560d;} .rev.good {background:#eaf8e2; color:#2f7a12;}
.rev.ok {background:#f4f6f3; color:#6b756a;}
.staff {display:grid; grid-template-columns:repeat(3,1fr); gap:10px; margin:.4rem 0 1rem;}
@media (max-width:640px){ .staff{grid-template-columns:repeat(2,1fr);} }
.mate {background:white; border-radius:18px; padding:12px 12px 10px; box-shadow:0 4px 16px rgba(0,0,0,.06); border-top:5px solid var(--c);}
.mate .hd {display:flex; align-items:center; gap:8px;}
.mate .av {width:34px; height:34px; border-radius:50%; background:var(--c); display:flex; align-items:center; justify-content:center; font-size:1.1rem;}
.mate .nm {font-weight:900; color:#2d3b2a; line-height:1.1;} .mate .rl {font-size:.72rem; color:#8a948a;}
.mate .sy {font-size:.82rem; color:#4b5a48; margin-top:8px; line-height:1.45;}
.prop2 {background:white; border-radius:18px; padding:14px 16px; margin:10px 0; box-shadow:0 4px 16px rgba(0,0,0,.06);
        border-left:7px solid #7ed957;}
.prop2.blocked {border-left-color:#c9c9c9; opacity:.85;} .prop2.caution {border-left-color:#ffb46b;}
.prop2 h4 {margin:0 0 4px; font-weight:900; color:#2d3b2a;}
.prop2 .two {display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:8px; font-size:.84rem;}
@media (max-width:640px){ .prop2 .two{grid-template-columns:1fr;} }
.prop2 .two > div {background:#f7faf5; border-radius:12px; padding:8px 10px;}
.board {background:white; border-radius:16px; padding:10px 14px; box-shadow:0 2px 10px rgba(0,0,0,.05); font-size:.9rem;}
.board div {display:flex; justify-content:space-between; gap:8px; padding:3px 0; border-bottom:1px dashed #eef1ec;}
.play .st {font-size:.78rem; color:#7b857a; margin-top:8px;}

.pick {background:white; border-radius:22px; padding:18px 20px; margin:12px 0 4px;
       box-shadow:0 4px 18px rgba(0,0,0,.06); border-left:8px solid #7ed957;}
.pick.short {border-left-color:#ff8fab;}
.pick h3 {margin:0; font-weight:900; color:#2d3b2a; font-size:1.35rem;}
.pick .why {margin:.5rem 0; color:#4b5a48;}
.pick .how {background:#f3fbef; border-radius:14px; padding:10px 14px; font-weight:700; color:#2f7a12;}
.pick.short .how {background:#fff0f4; color:#b0284f;}
.pick .mini {font-size:.82rem; color:#8a948a; margin-top:8px;}

.empty {background:white; border-radius:22px; padding:28px; text-align:center; box-shadow:0 4px 18px rgba(0,0,0,.06);}
.empty .big {font-size:3.2rem;} .empty b {font-size:1.15rem; color:#2d3b2a;}
.empty p {color:#7b857a; margin:.4rem 0 0;}

.score {display:flex; gap:10px; flex-wrap:wrap; margin:.4rem 0 .2rem;}
.score div {background:white; border-radius:16px; padding:10px 14px; box-shadow:0 2px 10px rgba(0,0,0,.05); flex:1; min-width:110px;}
.score small {color:#8a948a;} .score b {display:block; font-size:1.25rem; color:#2d3b2a;}

div[data-testid="stPlotlyChart"] {background:white; border-radius:18px; padding:6px;
  box-shadow:0 4px 18px rgba(0,0,0,.06); overflow:hidden;}
div[data-testid="stExpander"] details {background:white; border:2px solid #cfe8c2; border-radius:16px;
  box-shadow:0 2px 10px rgba(0,0,0,.05);}
div[data-testid="stExpander"] summary {padding:.7rem 1rem;}
div[data-testid="stExpander"] summary p {font-weight:700; color:#2f7a12; font-size:1rem;}
div[data-testid="stExpander"] summary svg {color:#43b97f;}
div[data-testid="stExpander"] a {color:#1f5fbf; text-decoration:none;}
.lv {display:inline-flex; gap:4px; vertical-align:middle;}
.lv i {width:22px; height:10px; border-radius:99px; background:#e6e9e4; display:inline-block;}
.lv.l5 i.f {background:#2fbf71;} .lv.l4 i.f {background:#8fd86a;} .lv.l3 i.f {background:#f7c948;}
.lv.l2 i.f {background:#c3c8c0;} .lv.l1 i.f {background:#8ab6ff;}
.rate {background:white; border-radius:22px; padding:16px 18px; box-shadow:0 4px 18px rgba(0,0,0,.06); margin:8px 0;}
.rate .big {font-size:1.3rem; font-weight:900; color:#2d3b2a; margin:6px 0 2px;}
.rate .sm {font-size:.85rem; color:#7b857a;}
.rate .hit {background:#f3fbef; border-radius:12px; padding:8px 12px; margin-top:8px; font-size:.9rem; color:#2f5d1c;}
.rate .shorthit {background:#fff0f4; color:#b0284f;}
.wrow {background:white; border-radius:18px; padding:12px 16px; box-shadow:0 2px 12px rgba(0,0,0,.05);}
.wrow .n {font-weight:900; font-size:1.05rem; color:#2d3b2a;}
.wrow .p {font-size:.85rem; color:#7b857a;}
div[class*="st-key-wrow_"] div[data-testid="stHorizontalBlock"] {flex-wrap:nowrap !important; gap:8px !important; align-items:center;}
div[class*="st-key-wrow_"] div[data-testid="stColumn"]:first-child {min-width:0 !important; flex:1 1 auto !important; width:auto !important;}
div[class*="st-key-wrow_"] div[data-testid="stColumn"]:last-child {min-width:44px !important; flex:0 0 44px !important; width:44px !important;}
div[class*="st-key-wrow_"] button {border-radius:99px !important; padding:0 !important; width:40px; height:40px; color:#c0485f;}
div[class*="st-key-wrow_"] {gap:10px !important; margin-bottom:14px;}
.livetag {font-size:.75rem; color:#2f9a5c; background:#e6f7ec; border-radius:99px; padding:1px 8px; white-space:nowrap;}
.limtag {font-size:.75rem; color:white; background:#e0435c; border-radius:6px; padding:1px 6px; font-weight:700;}
.limtag.dn {background:#2a9d5c;}
.livetag.slow {color:#8a948a; background:#f1f3ef;}
.up {color:#e0435c; font-weight:700;} .down {color:#2a9d5c; font-weight:700;}
.note {background:#fff7e0; border-radius:14px; padding:10px 14px; font-size:.88rem; color:#7a5a00; margin:8px 0;}
.foot {text-align:center; color:#a0a8a0; font-size:.78rem; margin:2rem 0 1rem;}
div[data-testid="stTabs"] button p {font-size:1rem; font-weight:700; color:#5b6658;}
button[data-variant="segmented_control"] p, button[data-variant="segmented_control"] span {color:#2d3b2a;}
div[data-testid="stTabs"] button[aria-selected="true"] p {color:#2f9a5c;}
div[data-baseweb="tab-highlight"] {background-color:#43b97f !important;}
button[data-variant="segmented_control"] {background:white !important; border-radius:99px !important;}
button[data-variant="segmented_control"][aria-checked="true"], button[data-testid="stBaseButton-segmented_controlActive"] {
  background:#e3f7d9 !important; border-color:#7ed957 !important; color:#2f7a12 !important;}
button[data-variant="segmented_control"][aria-checked="true"] *, button[data-testid="stBaseButton-segmented_controlActive"] * {
  color:#2f7a12 !important;}
</style>""", unsafe_allow_html=True)

PLAY_INFO = {
    "波段": ("📅", "抱 1～4 週", "碰到停損或停利就賣"),
    "隔日沖": ("🌙", "只留一晚", "今天收盤買、明天賣"),
    "當沖做多": ("⚡", "當天買賣", "先買後賣，不留倉"),
    "當沖做空": ("🔻", "當天先賣後買", "賭它今天會跌"),
}
POOL_LABEL = {"熱門股": "🔥 熱門股", "一般股": "🌿 一般股", "ETF": "📦 ETF"}
THIN = 0.002


# ======================= 資料 =======================
# 每天收盤後 GitHub 會自動跑 build_data.py，把下載＋回測的結果存到 data 分支。
# App 只要下載那個小檔案（幾秒），不用自己算。抓不到時才退回自己下載、自己算（會比較慢）。
DATA_URL = os.environ.get("STOCK_CONG_DATA_URL",
                          "https://raw.githubusercontent.com/Miku-OuO/stock-cong/data/data/{code}.pkl.gz")
MCODE = {"台股": "tw", "美股": "us"}
SNAP_TTL, RECENT_TTL = 60 * 20, 60 * 15
DEFAULT_FEE = {"台股": "2.8 折", "美股": "0.2%"}


@st.cache_resource
def hub():
    return dict(lock=threading.Lock(), snap={}, recent={}, busy=set())


def _run_bg(job, fn):
    H = hub()
    with H["lock"]:
        if job in H["busy"]:
            return False
        H["busy"].add(job)

    def work():
        try:
            fn()
        except Exception:
            pass
        finally:
            with H["lock"]:
                H["busy"].discard(job)
    threading.Thread(target=work, daemon=True).start()
    return True


def _fetch_snap(market):
    url = DATA_URL.format(code=MCODE[market])
    if url.startswith("http"):
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        raw = r.content
    else:
        with open(url, "rb") as f:
            raw = f.read()
    snap = pickle.loads(gzip.decompress(raw))
    snap["source"] = "precomputed"
    return snap


def _live_snap(market):
    """備用：自己下載、自己算（第一次要好幾分鐘）。"""
    cfg = core.MARKETS[market]
    uni = core.get_universe(market)
    daily = core.load_daily(list(uni.ticker) + [cfg["bench"]])
    bench = daily[cfg["bench"]] if (uni.ticker == cfg["bench"]).any() else daily.pop(cfg["bench"])
    hot = core.hot_tickers(uni, market)
    hourly = core.load_hourly(hot, cfg["tz"])
    recent = core.load_hourly(hot, cfg["tz"], period="5d")
    uni = uni[uni.ticker.isin(daily)].reset_index(drop=True)
    pools = {p: list(uni.ticker[uni.pool == p]) for p in core.POOL_NAMES if (uni.pool == p).any()}
    snap = dict(market=market, built_at=time.time(), last_day=bench.index[-1], uni=uni, daily=daily, bench=bench,
                hot=hot, recent=recent, research={}, source="live", _full=(daily, hourly, bench, pools))
    _research(snap, market, DEFAULT_FEE[market])
    return snap


def _load_snap(market):
    H = hub()
    try:
        snap = _fetch_snap(market)
    except Exception:
        snap = _live_snap(market)
    H["snap"][market] = (time.time(), snap)


def get_snap(market):
    H = hub()
    cur = H["snap"].get(market)
    if cur is None:
        _run_bg(("s", market), lambda: _load_snap(market))
        while H["snap"].get(market) is None:
            if ("s", market) not in H["busy"] and H["snap"].get(market) is None:
                raise RuntimeError("下載失敗")
            time.sleep(0.3)
        return H["snap"][market][1]
    if time.time() - cur[0] > SNAP_TTL:          # 每 20 分鐘看看有沒有新的一天的資料（背景）
        _run_bg(("s", market), lambda: _load_snap(market))
    return cur[1]


def _research(snap, market, fee_key):
    if fee_key in snap["research"]:
        return snap["research"][fee_key]
    if "_full" not in snap:
        return None
    daily, hourly, bench, pools = snap["_full"]
    cst = S.costs_for("台股", tw_disc=core.TW_FEE_OPTIONS[fee_key]) if market == "台股" else \
        S.costs_for("美股", us_fee=float(fee_key.rstrip("%")) / 100)
    snap["research"][fee_key] = S.run_all(market, daily, hourly, bench, cst, pools)
    return snap["research"][fee_key]


def market_is_open(market):
    now = datetime.now(ZoneInfo(core.MARKETS[market]["tz"]))
    m = now.hour * 60 + now.minute
    lo, hi = (8 * 60 + 50, 13 * 60 + 40) if market == "台股" else (9 * 60 + 20, 16 * 60 + 10)
    return now.weekday() < 5 and lo <= m <= hi


def get_recent(market, snap):
    """盤中每 15 分鐘在背景更新當沖要用的小時 K；不在盤中就用預先算好的。"""
    H = hub()
    r = H["recent"].get(market)
    if market_is_open(market) and (r is None or time.time() - r[0] > RECENT_TTL):
        _run_bg(("r", market), lambda: H["recent"].__setitem__(
            market, (time.time(), core.load_hourly(snap["hot"], core.MARKETS[market]["tz"], period="5d"))))
    if r is not None and r[0] > snap["built_at"]:
        return r[1]
    return snap["recent"]


def prefetch_other(market):
    other = [m for m in core.MARKETS if m != market][0]
    if hub()["snap"].get(other) is None:
        _run_bg(("s", other), lambda: _load_snap(other))


@st.cache_data(ttl=60 * 30, show_spinner=False)
def news(market, code, nm):
    return core.get_news(market, code, nm)


@st.cache_data(ttl=60 * 30, show_spinner=False)
def mnews(market):
    return core.market_news(market)


# 參考同事的做法：三大法人＋鉅亨網新聞（只有台股）
@st.cache_data(ttl=60 * 30, show_spinner=False)
def inst_data():
    return core.get_institutional()


@st.cache_data(ttl=60 * 20, show_spinner=False)
def cnyes_items(_uni, key):
    return core.tag_news(core.cnyes_news(), _uni)




def pct(x, d=1):
    return "—" if x is None or pd.isna(x) else f"{x*100:+.{d}f}%"


def winr(x):
    return "—" if x is None or pd.isna(x) else f"{x*100:.0f}%"


AXIS = dict(fixedrange=True, automargin=True, tickfont=dict(size=13, color="#2d3b2a"), linecolor="#c9d3c6", showline=True,
            gridcolor="#eef1ec")
CHART_STYLE = dict(plot_bgcolor="white", paper_bgcolor="white", dragmode=False, hovermode="x",
                   margin=dict(l=10, r=10, t=12, b=8), font=dict(family="Noto Sans TC, Arial, sans-serif", color="#2d3b2a"),
                   xaxis=dict(AXIS, showgrid=False), yaxis=dict(AXIS, side="right", automargin=True))
PLOT_CFG = {"displayModeBar": False, "scrollZoom": False, "doubleClick": False}


def kchart(df, days=90, height=260, live=None):
    d = df.tail(days)
    if live is not None:     # 盤中：加上今天這一根（即時）
        row = {c: float("nan") for c in d.columns}
        row.update(Open=live["open"] if live["open"] == live["open"] else live["price"],
                   High=max(x for x in (live["high"], live["price"]) if x == x),
                   Low=min(x for x in (live["low"], live["price"]) if x == x), Close=live["price"])
        d = pd.concat([d, pd.DataFrame([row], index=[live["time"].normalize()])])
        d["MA20"] = d["MA20"].ffill()
    fig = go.Figure(go.Candlestick(x=d.index, open=d.Open, high=d.High, low=d.Low, close=d.Close,
                                   increasing_line_color="#ff6b81", decreasing_line_color="#3cc47c",
                                   increasing_fillcolor="#ff8fa0", decreasing_fillcolor="#6ad79a", name="K線"))
    fig.add_trace(go.Scatter(x=d.index, y=d.MA20, name="月線", line=dict(width=2, color="#f7b500")))
    fig.update_layout(height=height, xaxis_rangeslider_visible=False, showlegend=False, **CHART_STYLE)
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])], tickformat="%m/%d")
    return fig


def show_news(items, n=6):
    if not items:
        st.caption("最近一週沒有相關新聞。")
        return
    for it in items[:n]:
        flag = "🇹🇼" if it["lang"] == "zh" else "🌎"
        when = it["date"].strftime("%m/%d") if it["date"] else ""
        src = f"{it['source']} · " if it.get("source") == "鉅亨網" else ""
        st.markdown(f"{flag}{core.tone_icon(it.get('score', 0))} [{it['title']}]({it['link']}) "
                    f"<small style='color:#999'>· {src}{when}</small>", unsafe_allow_html=True)


# ======================= 上方 =======================
top_l, top_r = st.columns([4, 1])
with top_l:
    market = st.segmented_control("市場", list(core.MARKETS), default="台股", label_visibility="collapsed",
                                  format_func=lambda m: f"{core.MARKETS[m]['flag']} {m}") or "台股"
cfg = core.MARKETS[market]
with top_r:
    with st.popover("⚙️ 手續費", use_container_width=True):
        if market == "台股":
            fee_key = st.radio("券商手續費打幾折？", list(core.TW_FEE_OPTIONS), index=3)
            fee_label = f"手續費 {fee_key}"
            st.caption("另外會扣證交稅（一般 0.3%、當沖 0.15%）。")
        else:
            fee_pct = st.select_slider("複委託手續費（買賣各一次）", core.US_FEE_OPTIONS, value=0.2,
                                       format_func=lambda x: f"{x}%")
            fee_key, fee_label = f"{fee_pct}%", f"複委託 {fee_pct}%"
            st.caption("美股沒有證交稅。很多複委託有每筆最低收費。")

try:
    if hub()["snap"].get(market) is None:
        with st.spinner("🌱 正在載入資料，幾秒就好…"):
            snap = get_snap(market)
    else:
        snap = get_snap(market)
except Exception as e:
    st.error(f"😵 抓資料失敗：{e}。等一下再重新整理看看。")
    st.stop()
uni, daily, bench, hot = snap["uni"], snap["daily"], snap["bench"], snap["hot"]
S.set_market(bench)          # 「＋大盤多頭」的方法要知道大盤現在是不是多頭
hot_set = set(hot)
recent = get_recent(market, snap)
prefetch_other(market)

NAMES, CODES = dict(zip(uni.ticker, uni.name)), dict(zip(uni.ticker, uni.code))

if market == "台股":
    INST, INST_DATES = inst_data()
    CNYES = cnyes_items(uni, snap["built_at"])
else:
    INST, INST_DATES, CNYES = {}, {}, []
NSCORE = core.news_scores(CNYES)


def stock_news(t):
    """個股新聞：鉅亨網（有提到這支）＋ Google 新聞，新的在前。"""
    code = CODES.get(t, t)
    items = [it for it in CNYES if code in it.get("codes", [])] + news(market, code, NAMES.get(t, ""))
    return sorted(items, key=lambda it: it["date"].timestamp() if it.get("date") else 0, reverse=True)


def press(t):
    """法人＋新聞的買壓／賣壓。鉅亨網沒提到的股票，用它自己的 Google 新聞補。"""
    code = CODES.get(t, t)
    ns = NSCORE
    if code not in ns:
        ns = dict(ns, **core.news_scores([dict(it, codes=[code]) for it in news(market, code, NAMES.get(t, ""))]))
    vol = daily[t]["Volume"].tail(20).mean() if t in daily else None
    return core.pressure(t, code, INST, ns, vol)


def lots(x):
    return "—" if x is None or pd.isna(x) else f"{x / 1000:+,.0f} 張"


def label(t):
    return f"{CODES.get(t, t)} {NAMES.get(t, '')}".strip()


now = datetime.now(ZoneInfo(cfg["tz"]))
today = pd.Timestamp(now.date())
last_day = bench.index[-1]
mins = now.hour * 60 + now.minute
open_min, close_min = (9 * 60, 13 * 60 + 30) if market == "台股" else (9 * 60 + 30, 16 * 60)
intraday_open = last_day == today and open_min <= mins < close_min
if fee_key in snap["research"]:
    R = snap["research"][fee_key]
else:
    with st.spinner("🌱 正在用新的手續費重新試算，大約 1 分鐘…"):
        R = _research(snap, market, fee_key) or snap["research"][DEFAULT_FEE[market]]
champs = R["champs"]
POOLS_HERE = [p for p in core.POOL_NAMES if (uni.pool == p).any()]
pools = {p: list(uni.ticker[uni.pool == p]) for p in POOLS_HERE}

st.markdown(f"""<div class='hero'><div class='bubble'>🌱</div>
<h1>股市蔥蔥蔥</h1><p>每天幫你挑股票，賺多少、賠多少都老實說 🧅</p>
<span class='chip'>{cfg['flag']} {market}</span><span class='chip'>📅 {last_day:%m/%d}</span>
<span class='chip'>💰 {fee_label}</span>{"<span class='chip'>🟢 盤中・報價每分鐘自動更新</span>" if market_is_open(market) else ""}{f"<span class='chip'>🏦 法人 {max(INST_DATES.values())[5:]}</span>" if INST_DATES else ""}
</div>""", unsafe_allow_html=True)


def todays(play, pool):
    memo = hub().setdefault("today_memo", {})
    key = (market, snap["built_at"], id(recent), fee_key, play, pool, str(today.date()))
    if key not in memo:
        if len(memo) > 200:
            memo.clear()
        memo[key] = _todays(play, pool)
    return memo[key]


def _todays(play, pool):
    ch = champs.get((play, pool))
    if ch is None:
        return None, [], "none"
    codes = [c for c in pools[pool] if c in daily]
    if play in ("波段", "隔日沖"):
        return ch, S.today_daily(daily, play, ch, codes, market), "daily"
    return (ch, *S.today_intraday(recent, daily, play, ch, [c for c in codes if c in hot_set], today))


def status(ch, picks, state):
    """回傳 (徽章樣式, 徽章文字, 要顯示的股票)"""
    if ch is None:
        return "b-no", "沒有資料", []
    g = S.grade_of(ch)
    if g == "no":
        return "b-no", "🛑 先不要", []
    if state == "pre_none":
        return "b-wait", "⏳ 等開盤", []
    if state == "pre":
        return "b-wait", f"⏳ 候選 {len(picks)} 支", picks
    ok = [p for p in picks if p["status"].startswith("✅")]
    if not ok:
        return "b-rest", "😴 今天休息", []
    if g == "weak":
        return "b-weak", f"👀 觀察 {len(ok)} 支", ok
    return "b-go", (f"✅ {len(ok)} 支，挑前 {S.TOP_N}" if len(ok) > S.TOP_N else f"✅ 有 {len(ok)} 支"), ok


# ---------- 推薦程度 ----------
def ratings_now():
    memo = hub().setdefault("rate_memo", {})
    key = (market, snap["built_at"], fee_key)
    if key not in memo:
        base = snap.get("ratings", {}).get(fee_key)
        if base is None:
            base = S.rate_stocks(daily, dict(zip(uni.ticker, uni.pool)), R, market)
        memo[key] = base
    rates = {t: dict(v) for t, v in memo[key].items()}
    for play in ("當沖做多", "當沖做空"):        # 加上今天盤中的當沖訊號
        for pool_ in POOLS_HERE:
            ch, picks, state = todays(play, pool_)
            g = S.grade_of(ch)
            if ch is None or g == "no" or state != "open":
                continue
            for p in picks:
                if p["status"].startswith("✅") and p["code"] in rates:
                    if play == "當沖做空":
                        rates[p["code"]]["short"] = True
                    else:
                        lv = 5 if g == "strong" else 4
                        rates[p["code"]]["level"] = max(lv, rates[p["code"]]["level"])
                        rates[p["code"]]["hits"] = [(lv, play, ch["策略"], ch)] + list(rates[p["code"]]["hits"])
    return rates


def level_bar(lv):
    return f"<span class='lv l{lv}'>" + "".join(f"<i class='{'f' if i < lv else ''}'></i>" for i in range(5)) + "</span>"


def rate_card(t, rt):
    lv = rt["level"]
    name, desc = S.LEVELS[lv]
    html = f"<div class='rate'><div class='sm'>推薦程度</div>{level_bar(lv)}<div class='big'>{name}</div><div class='sm'>{desc}</div>"
    for _, play, n, row in rt["hits"][:3]:
        html += (f"<div class='hit'>{PLAY_INFO[play][0]} <b>{play}・{n}</b><br>👉 {row['操作']}<br>"
                 f"<small>這個方法過去：勝率 {winr(row['驗證勝率'])}、平均每次 {pct(row['驗證每筆'], 2)}、最慘一次 {pct(row['最慘一筆'])}</small></div>")
    if rt.get("short"):
        html += "<div class='hit shorthit'>🔻 今天盤中也出現「當沖做空」的訊號（這是賭它會跌，不是買進）</div>"
    return html + "</div>"


# ---------- 自選股（存在使用者自己的瀏覽器裡） ----------
WKEY = "cong_watch_v1"
watch = st.session_state.get("watch")


def toggle_watch(t):
    w = list(st.session_state.get("watch") or [])
    w.remove(t) if t in w else w.insert(0, t)
    st.session_state["watch"] = w
    st.session_state["watch_save"] = st.session_state.get("watch_save", 0) + 1




@st.cache_data(ttl=20, show_spinner=False)
def _quotes(mk, tickers):
    return core.live_quotes(mk, list(tickers))


def quotes(tickers):
    """今天盤中（或收盤後、資料還沒更新前）的報價。只回傳比預先算好的資料更新的。"""
    tickers = tuple(sorted(t for t in set(tickers) if t in daily))
    if not tickers or last_day >= today:
        return {}
    out = {}
    for t, q in _quotes(market, tickers).items():
        if q.get("time") is None or q["time"].normalize() <= daily[t].index[-1]:
            continue
        prev = q["prev"] if q["prev"] == q["prev"] else float(daily[t]["Close"].iloc[-1])
        out[t] = dict(q, chg=q["price"] / prev - 1)
    return out


def tick_up(x):
    """台股價格要符合升降單位（往上取到最近的一檔）；美股取到 0.01。"""
    if market != "台股":
        return round(x + 0.005, 2)
    step = 0.01 if x < 10 else 0.05 if x < 50 else 0.1 if x < 100 else 0.5 if x < 500 else 1 if x < 1000 else 5
    return round(-(-x // step) * step, 2)


def price_line(t, q=None):
    q = (q or {}).get(t)
    if q:
        up = q["chg"] >= 0
        lim = q.get("limit")
        tag = (f"<span class='limtag {'dn' if lim == '跌停' else ''}'>{lim}</span> " if lim else "")
        tag += (f"<span class='livetag'>● 即時 {q['time']:%H:%M}</span>" if q["live"] else
               f"<span class='livetag slow'>● {q['time']:%H:%M}（約延遲 {'20' if market == '台股' else '15'} 分）</span>")
        return (f"<b style='font-size:1.15rem'>{q['price']:.2f}</b> <span class='{'up' if up else 'down'}'>"
                f"{'▲' if up else '▼'} {abs(q['chg'])*100:.2f}%</span> {tag}")
    r = daily[t].iloc[-1]
    up = r.Ret1 >= 0
    return (f"{r.Close:.2f} <span class='{'up' if up else 'down'}'>{'▲' if up else '▼'} {abs(r.Ret1)*100:.2f}%</span>"
            f" <span class='livetag slow'>{daily[t].index[-1]:%m/%d} 收盤</span>")


# 盤中每 60 秒自動重新整理一次報價
st.session_state["_last_full"] = time.time()


@st.fragment(run_every=60 if market_is_open(market) else None)
def _auto_refresh():
    if market_is_open(market) and time.time() - st.session_state.get("_last_full", 0) > 55:
        st.rerun(scope="app")


_auto_refresh()

tab1, tabO, tab2, tab3, tab4, tab5 = st.tabs(["🌱 今日推薦", "🏢 辦公室", "🔍 搜尋", "⭐ 自選", "🏆 成績單", "💡 小教室"],
                                              key="main_tab", on_change="rerun")

# ======================= 今日推薦 =======================
with tab1:
    pool = st.segmented_control("股票池", POOLS_HERE, default="熱門股", label_visibility="collapsed",
                                format_func=lambda p: POOL_LABEL[p], key="pool") or "熱門股"
    info = {p: (lambda ch, pk, stt: (ch, *status(ch, pk, stt)))(*todays(p, pool)) for p in S.PLAYS}

    st.markdown("<div class='sec'>今天怎麼玩？<small style='font-size:.8rem;color:#8a948a;font-weight:500'>　👆 點卡片看今天的股票</small></div>",
                unsafe_allow_html=True)
    if st.session_state.get("play_sel") not in S.PLAYS:
        st.session_state["play_sel"] = next((p for p in S.PLAYS if info[p][1] == "b-go"), "波段")

    def _pick(p):
        st.session_state["play_sel"] = p

    play = st.session_state["play_sel"]
    with st.container(key="cards"):
        for row in (S.PLAYS[:2], S.PLAYS[2:]):
            cols = st.columns(2, gap="small")
            for col, p in zip(cols, row):
                ch, cls, txt, _ = info[p]
                emo, short, _ = PLAY_INFO[p]
                stat = "" if ch is None else f"勝率 {winr(ch['驗證勝率'])}<br>平均每次 {pct(ch['驗證每筆'])}"
                with col, st.container(key=f"card{S.PLAYS.index(p)}"):
                    st.markdown(f"<div class='play {'on' if p == play else ''}'><div class='emo'>{emo}</div>"
                                f"<div class='nm'>{p}</div><div class='ds'>{short}</div>"
                                f"<span class='badge {cls}'>{txt}</span><div class='st'>{stat}</div></div>",
                                unsafe_allow_html=True)
                    st.button(p, key=f"btn{S.PLAYS.index(p)}", on_click=_pick, args=(p,), width="stretch")

    ch, cls, txt, show = info[play]
    if ch is not None:
        st.markdown(f"<div class='sec'>{PLAY_INFO[play][0]} {play}：{ch['策略']}</div>", unsafe_allow_html=True)
        st.markdown(f"""<div class='score'>
<div><small>勝率</small><b>{winr(ch['驗證勝率'])}</b></div>
<div><small>平均每次</small><b>{pct(ch['驗證每筆'], 2)}</b></div>
<div><small>最慘一次</small><b>{pct(ch['最慘一筆'])}</b></div>
<div><small>可信度</small><b>{ {"strong": "💪 夠", "weak": "🤔 不夠", "no": "🛑 —"}[S.grade_of(ch)] }</b></div></div>""", unsafe_allow_html=True)
        lo = ch.get("驗證下限")
        st.caption(f"規則：{ch['說明']}。以上是扣完費用、而且沒拿來挑方法的那段時間的真實成績。"
                   f"「可信度」要平均每次賺 {S.MIN_EDGE*100:.1f}% 以上，而且扣掉運氣成分"
                   + (f"（95% 信賴下限 {pct(lo, 2)}）" if lo is not None and pd.notna(lo) else "") + "還是賺。")

    if play == "當沖做空":
        st.markdown("<div class='note'>🔻 放空要先開通當沖資格；"
                    + ("股票拉到漲停可能買不回來。" if market == "台股" else "多數台灣複委託不能放空美股。") + "</div>",
                    unsafe_allow_html=True)
    elif play == "當沖做多" and market == "美股":
        st.markdown("<div class='note'>⚠️ 美國規定融資帳戶常當沖要有 2.5 萬美元以上，複委託規則請問券商。</div>",
                    unsafe_allow_html=True)

    if cls == "b-no":
        st.markdown(f"<div class='empty'><div class='big'>🙅</div><b>這種玩法目前不划算</b>"
                    f"<p>在「{fee_label}」之下，扣完費用還是賠錢，先不要碰比較好。</p></div>", unsafe_allow_html=True)
    elif cls == "b-rest":
        st.markdown("<div class='empty'><div class='big'>😴</div><b>今天沒有適合的股票</b>"
                    "<p>沒訊號就休息，休息也是一種操作 🧋</p></div>", unsafe_allow_html=True)
    elif txt == "⏳ 等開盤":
        st.markdown("<div class='empty'><div class='big'>⏳</div><b>還沒開盤</b>"
                    "<p>這個方法要看開盤後第一個小時，開盤一小時後再來看看。</p></div>", unsafe_allow_html=True)
    else:
        if ch is not None and S.grade_of(ch) == "weak":
            st.markdown("<div class='note'>👀 這個方法驗證期有賺，但次數或幅度不夠，可能只是運氣好。"
                        "建議只看不做，或用很小的錢試。</div>", unsafe_allow_html=True)
        if cls == "b-wait":
            st.markdown("<div class='note'>⏳ 這些是盤前候選，開盤時再看是否符合條件。</div>", unsafe_allow_html=True)
        elif play.startswith("當沖") and not intraday_open and last_day == today:
            st.markdown("<div class='note'>ℹ️ 今天已經收盤，這是今天盤中的結果，只給你參考。</div>", unsafe_allow_html=True)
        if ch is not None and min(ch["訓練每筆"], ch["驗證每筆"]) < THIN:
            st.markdown("<div class='note'>🤏 這個方法賺得很薄，價格差一點就沒了，請小量。</div>", unsafe_allow_html=True)
        is_short = play == "當沖做空"
        top = show[:S.TOP_N]
        qs = quotes([p["code"] for p in top])

        def pnl(p):
            q = qs.get(p["code"])
            if not p.get("entry") or not q:
                return None
            r = q["price"] / p["entry"] - 1
            return -r if is_short else r

        if play.startswith("當沖") and cls == "b-go":
            vals = [v for v in (pnl(p) for p in top) if v is not None]
            if vals:
                avg = sum(vals) / len(vals)
                st.markdown(f"<div class='score'><div><small>今天這 {len(vals)} 支到目前為止（還沒扣費用）</small>"
                            f"<b class='{'up' if avg >= 0 else 'down'}' style='font-size:1.4rem'>"
                            f"{'賺' if avg >= 0 else '賠'} {abs(avg)*100:.2f}%</b>"
                            f"<small>{'放空：股價比進場價低才是賺' if is_short else '做多：股價比進場價高才是賺'}</small></div></div>",
                            unsafe_allow_html=True)
        if len(show) > S.TOP_N:
            st.caption(f"今天有 {len(show)} 支符合條件。回測時每天只做{('跳空最大' if play.startswith('當沖') else '分數最高')}的前 "
                       f"{S.TOP_N} 支、各用 20% 資金，所以這裡也只列前 {S.TOP_N} 支。")
        # 主管審核（同事 Tom 的做法）：法人／新聞方向跟交易方向相反 → 標「審慎」、排到後面
        reviewed = []
        for p in top:
            lvl_, why_ = core.review("short" if is_short else "long", press(p["code"]))
            reviewed.append((p, lvl_, why_))
        reviewed.sort(key=lambda x: x[1] == "warn")
        for p, lvl_, why_ in reviewed:
            t = p["code"]
            df = daily[t]
            r = df.iloc[-1]
            stop = f"　跌破 {r.Close * (1 - ch['停損']):.2f} 就停損" if play == "波段" else ""
            v = pnl(p) if play.startswith("當沖") else None
            short_stop = ""
            if is_short:
                sp = f"{tick_up(p['entry'] * 1.07):g} 元（進場價 +7%）" if p.get("entry") else "進場價 +7%"
                short_stop = (f"<div class='mini' style='color:#b0284f'>🛡️ 想控制最慘的虧損：漲到 {sp} 就先買回停損。"
                              f"回測顯示能擋住最慘的那幾次，但平均每次會少賺一點。</div>")
            pos = ""
            if v is not None:
                when = "9:00 開盤" if p.get("entry_at") == "09" else "10:00"
                pos = (f"<div class='mini'>📍 進場價 {p['entry']:.2f}（{when}{'放空' if is_short else '買進'}）→ 現在 "
                       f"{qs[t]['price']:.2f}，這筆目前 " + ("持平" if abs(v) < 0.0005 else
                       f"<span class='{'up' if v > 0 else 'down'}'>{'賺' if v > 0 else '賠'} {abs(v)*100:.2f}%</span>")
                       + "</div>")
            st.markdown(f"""<div class='pick {"short" if is_short else ""}'>
<h3>{"🔻" if is_short else "🟢"} {label(t)}</h3>
<div class='why'>💡 {ch['說明']}</div>
<div class='how'>👉 {ch['操作']}{stop}</div>
{f"<div class='rev {lvl_}'>{why_}</div>" if why_ else ""}
<div class='mini'>{price_line(t, qs)}<br>成交量是平常的 {r.VolRatio:.1f} 倍 · 每支最多放 20% 資金</div>
{pos}{short_stop}</div>""", unsafe_allow_html=True)
            st.plotly_chart(kchart(df, live=qs.get(t)), width="stretch", key=f"k_{play}_{t}", config=PLOT_CFG)
            with st.expander("📰 相關新聞"):
                show_news(stock_news(t))
        if len(show) > S.TOP_N:
            with st.expander(f"👀 看其他 {len(show) - S.TOP_N} 支（排名比較後面，回測時不會做）"):
                st.markdown("、".join(label(p["code"]) for p in show[S.TOP_N:]))

    if market == "台股" and (INST or NSCORE):
        with st.expander("📣 法人＋新聞熱度榜"):
            rows_ = []
            for t in daily:
                if t not in INST and CODES.get(t, t) not in NSCORE:
                    continue
                pr = core.pressure(t, CODES.get(t, t), INST, NSCORE, daily[t]["Volume"].tail(20).mean())
                if abs(pr["total"]) >= 1:
                    rows_.append((t, pr))
            buy = sorted([x for x in rows_ if x[1]["total"] > 0], key=lambda x: -x[1]["total"])[:8]
            sell = sorted([x for x in rows_ if x[1]["total"] < 0], key=lambda x: x[1]["total"])[:8]

            def _board(title, xs):
                body = "".join(f"<div><span>{label(t)}</span><span>{lots(INST.get(t, {}).get('net'))}"
                               f"{'　📰' + str(pr['n_news']) if pr['n_news'] else ''}　<b>{pr['total']:+.1f}</b></span></div>"
                               for t, pr in xs) or "<div>今天沒有</div>"
                return f"<div class='board'><b>{title}</b>{body}</div>"
            c1, c2 = st.columns(2)
            c1.markdown(_board("🔺 買壓大", buy), unsafe_allow_html=True)
            c2.markdown(_board("🔻 賣壓大", sell), unsafe_allow_html=True)
            st.caption("分數＝三大法人買賣超（占平常成交量的比例）＋最近 36 小時新聞的利多利空。"
                       f"法人資料日期：{'、'.join(f'{k} {v}' for k, v in INST_DATES.items()) or '抓不到'}。"
                       "這只是今天的籌碼和新聞方向，沒有回測過，不能單獨拿來買賣。")

    with st.expander(f"📰 今天的{market}市場新聞"):
        show_news((CNYES[:6] if market == "台股" else []) + mnews(market), 14)

# ======================= 辦公室（參考同事的虛擬辦公室） =======================
SWING_SLOTS = 5


def office_proposals():
    """跟本機辦公室同一套流程：Mike 依每種玩法的冠軍方法提案 → Ben 風控 → Tom 審核。"""
    props = []
    for play in S.PLAYS:
        for pool_ in POOLS_HERE:
            ch, picks, state = todays(play, pool_)
            g = S.grade_of(ch)
            if ch is None or g == "no":
                continue
            ok = [p for p in picks if p["status"].startswith(("✅", "⏳"))][:S.TOP_N]
            for p in ok:
                side = "short" if play == "當沖做空" else "long"
                pr = press(p["code"])
                lvl, why = core.review(side, pr)
                props.append(dict(play=play, pool=pool_, ch=ch, grade=g, t=p["code"], pre=p["status"].startswith("⏳"),
                                  side=side, lvl=lvl, why=why))
    order = {"strong": 0, "weak": 1}
    props.sort(key=lambda x: (order[x["grade"]], x["lvl"] == "warn"))
    used = 0
    for x in props:                                   # Ben：可信度、格子
        notes = [("✓ " if v else "✗ ") + k for k, v in S.checks(x["ch"])]
        if x["grade"] != "strong":
            x["ben"], x["ben_why"] = False, "可信度不夠（可能只是運氣好），只觀察不下單"
        elif x["play"] == "波段" and used >= SWING_SLOTS:
            x["ben"], x["ben_why"] = False, f"波段 {SWING_SLOTS} 格已滿"
        else:
            x["ben"], x["ben_why"] = True, "方法通過全部可信度檢查"
            used += x["play"] == "波段"
        x["ben_notes"] = notes
        if not x["ben"]:                              # Tom
            x["tom"], x["tom_notes"] = "退回", ["風控沒過，不送老闆。"]
        else:
            x["tom"] = "審慎" if x["lvl"] == "warn" else "建議核准"
            x["tom_notes"] = [x["why"]] if x["why"] else []
            if S.MKT["up"] is not None and len(S.MKT["up"]) and not bool(S.MKT["up"].iloc[-1]) and x["side"] == "long":
                x["tom_notes"].append("大盤在 50 日均線之下，做多要更小心。")
    return props


with tabO:
    props = office_proposals()
    strong_champs = [(k, ch) for k, ch in champs.items() if S.grade_of(ch) == "strong"]
    n_ok = sum(1 for x in props if x["ben"])
    n_block = len(props) - n_ok
    n_warn = sum(1 for x in props if x["ben"] and x["tom"] == "審慎")
    mkt = S.MKT["up"]
    mkt_txt = "—" if mkt is None or not len(mkt) else ("多頭（在 50 日線上）" if bool(mkt.iloc[-1]) else "偏空（在 50 日線下）")
    buy_top = sell_top = "—"
    if market == "台股" and (INST or NSCORE):
        prs = [(t, core.pressure(t, CODES.get(t, t), INST, NSCORE, daily[t]["Volume"].tail(20).mean()))
               for t in daily if t in INST or CODES.get(t, t) in NSCORE]
        buy_top = "、".join(NAMES.get(t, t) for t, p in sorted(prs, key=lambda x: -x[1]["total"])[:2] if p["total"] >= 1) or "—"
        sell_top = "、".join(NAMES.get(t, t) for t, p in sorted(prs, key=lambda x: x[1]["total"])[:2] if p["total"] <= -1) or "—"
    by_play = {}
    for x in props:
        by_play[x["play"]] = by_play.get(x["play"], 0) + 1
    STAFF = [
        ("Jeff", "📡", "行情讀取", "#7fd8ff",
         f"股價更新到 {last_day:%m/%d}，共 {len(daily)} 支。" + (f"三大法人：{'、'.join(f'{k} {v[5:]}' for k, v in INST_DATES.items())}。"
                                                            if INST_DATES else ("美股沒有三大法人。" if market == "美股" else "法人資料還抓不到。"))),
        ("Nick", "📰", "新聞情報", "#ffb46b",
         (f"鉅亨網 {len(CNYES)} 則新聞。買壓大：{buy_top}；賣壓大：{sell_top}。" if market == "台股" else "整理美股新聞（Google 新聞）。")),
        ("Mike", "📈", "核心交易", "#7ed957",
         (f"今天提了 {len(props)} 張單：" + "、".join(f"{k} {v}" for k, v in by_play.items()) + "。") if props else "今天沒有訊號，休息。"),
        ("Ben", "🛡️", "風控", "#ff8fab", f"通過 {n_ok} 張、退回 {n_block} 張。只放行通過全部 4 項可信度檢查的方法。"),
        ("Tom", "🧑‍💼", "主管審核", "#ffd45c", f"建議核准 {n_ok - n_warn} 張、審慎 {n_warn} 張。大盤：{mkt_txt}。"),
        ("Allen", "📒", "紀錄", "#b98cff", f"目前可信的方法 {len(strong_champs)} 組（{fee_label}）。"
         + ("、".join(f"{k[0]}・{k[1]}" for k, _ in strong_champs[:3]) + "。" if strong_champs else "")),
    ]
    st.markdown("<div class='sec'>🏢 股市蔥蔥蔥辦公室</div>", unsafe_allow_html=True)
    st.markdown("<div class='staff'>" + "".join(
        f"<div class='mate' style='--c:{c}'><div class='hd'><div class='av'>{e}</div><div><div class='nm'>{n}</div>"
        f"<div class='rl'>{r}</div></div></div><div class='sy'>{txt}</div></div>" for n, e, r, c, txt in STAFF) + "</div>",
        unsafe_allow_html=True)

    st.markdown("<div class='sec'>📋 今天的提案</div>", unsafe_allow_html=True)
    if not props:
        st.markdown("<div class='empty'><div class='big'>😴</div><b>今天沒有提案</b><p>沒有可信的訊號就不出手。</p></div>",
                    unsafe_allow_html=True)
    show_blocked = st.toggle("也顯示被 Ben 退回的提案", value=False, key="off_blocked")
    for x in props:
        if not x["ben"] and not show_blocked:
            continue
        t, ch = x["t"], x["ch"]
        cls_ = "blocked" if not x["ben"] else ("caution" if x["tom"] == "審慎" else "")
        badge = ("<span class='badge b-go'>✅ 建議核准</span>" if x["tom"] == "建議核准" else
                 "<span class='badge b-weak'>⚠️ 審慎</span>" if x["tom"] == "審慎" else "<span class='badge b-no'>🛑 退回</span>")
        st.markdown(f"""<div class='prop2 {cls_}'>
<h4>{PLAY_INFO[x['play']][0]} {label(t)} {badge}</h4>
<div style='font-size:.85rem;color:#6b756a'>{x['play']}・{POOL_LABEL[x['pool']]}・{ch['策略']}{'（盤前候選，開盤再確認）' if x['pre'] else ''}</div>
<div style='margin-top:6px'>👉 {ch['操作']}</div>
<div class='two'><div><b>🛡️ Ben：</b>{x['ben_why']}<br><small>{'<br>'.join(x['ben_notes'])}</small></div>
<div><b>🧑‍💼 Tom：</b>{x['tom']}<br><small>{'<br>'.join(x['tom_notes']) or '方向沒有衝突。'}</small></div></div>
<div class='mini'>這個方法過去：{int(ch['驗證筆數'])} 筆、勝率 {winr(ch['驗證勝率'])}、平均每次 {pct(ch['驗證每筆'], 2)}、最慘一次 {pct(ch['最慘一筆'])}</div>
</div>""", unsafe_allow_html=True)
    st.caption("這裡只顯示今天辦公室會怎麼判斷。想要模擬下單、盤中每 2 秒的行情、看 3D 辦公室，"
               "請用電腦上的「股市蔥蔥蔥辦公室」（本機版）。")

# ======================= 搜尋 =======================
with tab2:
    opts = [t for t in uni.ticker if t in daily]
    t = st.selectbox("搜尋股票", opts, index=None, format_func=label, label_visibility="collapsed",
                     placeholder="🔍 打代號或名字，例如 2330、台積電" if market == "台股" else "🔍 打代號或名字，例如 NVDA、Apple")
    if t is None:
        st.markdown(f"<div class='empty'><div class='big'>🔍</div><b>想看哪一支？</b>"
                    f"<p>可以搜尋{market}成交金額前 {len(opts)} 名的股票</p></div>", unsafe_allow_html=True)
    else:
        df = daily[t]
        rates = ratings_now()
        c1, c2 = st.columns([3, 2])
        qs = quotes([t])
        c1.markdown(f"<div class='sec' style='margin-top:.6rem'>{label(t)}</div><div>{price_line(t, qs)}</div>",
                    unsafe_allow_html=True)
        inw = t in (watch or [])
        c2.button("✅ 已在自選（點一下移除）" if inw else "⭐ 加入自選", key=f"w_{t}", on_click=toggle_watch, args=(t,),
                  width="stretch", type="secondary" if inw else "primary", disabled=watch is None)
        if t in rates:
            st.markdown(rate_card(t, rates[t]), unsafe_allow_html=True)
        days = st.segmented_control("期間", [60, 120, 250], default=120, label_visibility="collapsed",
                                    format_func=lambda x: {60: "3 個月", 120: "半年", 250: "1 年"}[x], key="sd") or 120
        st.plotly_chart(kchart(df, days, 300, live=qs.get(t)), width="stretch", config=PLOT_CFG, key="search_chart")
        st.caption("、".join(core.reasons(df)))
        if market == "台股":
            ins = INST.get(t)
            if ins:
                st.markdown(f"""<div class='score'>
<div><small>外資</small><b>{lots(ins['foreign'])}</b></div>
<div><small>投信</small><b>{lots(ins['trust'])}</b></div>
<div><small>自營商</small><b>{lots(ins['dealer'])}</b></div>
<div><small>三大法人</small><b>{lots(ins['net'])}</b></div></div>""", unsafe_allow_html=True)
            else:
                st.caption("🏦 這支今天沒有三大法人資料（ETF 有些沒有，或還沒公布，通常下午 4 點後才有）。")
            pr = press(t)
            mood = "🔺 偏買壓" if pr["total"] >= 1 else "🔻 偏賣壓" if pr["total"] <= -1 else "▫️ 中性"
            st.markdown(f"**法人＋新聞：** {mood}（{pr['total']:+.1f} 分：法人 {pr['inst']:+.1f}、新聞 {pr['news']:+.1f}）")
        with st.expander("📰 相關新聞"):
            show_news(stock_news(t))

# ======================= 自選 =======================
with tab3:
    if watch is None:
        st.caption("讀取自選股中…")
    else:
        mine = [t for t in watch if t in daily]
        other = [t for t in watch if t not in daily]
        if not mine:
            st.markdown(f"<div class='empty'><div class='big'>⭐</div><b>還沒有{market}自選股</b>"
                        f"<p>到「🔍 搜尋」找到股票後，按「⭐ 加入自選」就會出現在這裡</p></div>", unsafe_allow_html=True)
        else:
            rates = ratings_now()
            qs = quotes(mine)
            mine.sort(key=lambda t: -rates.get(t, {"level": 0})["level"])
            st.markdown(f"<div class='sec'>我的{market}自選（{len(mine)} 支）</div>", unsafe_allow_html=True)
            st.caption("依推薦程度排序。4～5 級是回測過的訊號；1～3 級只是看趨勢。")
            for t in mine:
                rt = rates.get(t, dict(level=2, hits=[], short=False))
                lv = rt["level"]
                with st.container(key=f"wrow_{t.replace('.', '_')}"):
                    a, b = st.columns([5, 1], vertical_alignment="center")
                    a.markdown(f"<div class='wrow'><div class='n'>{label(t)}</div>"
                               f"<div class='p'>{price_line(t, qs)}</div>"
                               f"<div style='margin-top:6px'>{level_bar(lv)} <b style='font-size:.9rem'>{S.LEVELS[lv][0]}</b>"
                               f"{' 🔻' if rt.get('short') else ''}</div></div>", unsafe_allow_html=True)
                    b.button("✖", key=f"rm_{t}", on_click=toggle_watch, args=(t,), help="從自選移除")
                    if rt["hits"] or rt.get("short"):
                        with st.expander("👉 看今天怎麼做"):
                            st.markdown(rate_card(t, rt), unsafe_allow_html=True)
        if other:
            st.caption(f"另外還有 {len(other)} 支{'美股' if market == '台股' else '台股'}自選，切換市場就看得到。")

# ======================= 成績單 =======================
with tab4:
    play2 = st.segmented_control("玩法", S.PLAYS, default="波段", key="p2", label_visibility="collapsed",
                                 format_func=lambda p: f"{PLAY_INFO[p][0]} {p}") or "波段"
    sp = R["splits"].get(play2)
    fig = go.Figure()
    colors = {"熱門股": "#43b97f", "一般股": "#ff8fab", "ETF": "#7a8cff"}
    for pool_ in POOLS_HERE:
        ch = champs.get((play2, pool_))
        if ch is not None and ch["key"] in R["curves"]:
            eq = R["curves"][ch["key"]]
            fig.add_trace(go.Scatter(x=eq.index, y=eq / eq.iloc[0] * 100, name=f"{POOL_LABEL[pool_]}・{ch['策略']}",
                                     line=dict(width=3, color=colors[pool_])))
    be = R["bench_curve"]
    if sp is not None and len(be[be.index >= sp]):
        be = be[be.index >= sp] / be[be.index >= sp].iloc[0]
    fig.add_trace(go.Scatter(x=be.index, y=be * 100, name=f"買 {cfg['bench_name']} 放著",
                             line=dict(width=2, dash="dot", color="#7aa7ff")))
    fig.update_layout(height=340, **dict(CHART_STYLE, margin=dict(l=12, r=12, t=48, b=8)),
                      title=dict(text="投入 100 元會變成多少？", font=dict(size=16)),
                      legend=dict(orientation="h", y=-0.15, font=dict(size=13)))
    fig.update_xaxes(tickformat="%Y/%m")
    st.plotly_chart(fig, width="stretch", config=PLOT_CFG)

    sub = R["table"][R["table"]["玩法"] == play2].copy()
    sub["股票池"] = sub["股票池"].map(POOL_LABEL)
    sub = sub.sort_values(["股票池", "驗證每筆"], ascending=[False, False])
    view = pd.DataFrame({"股票池": sub["股票池"], "方法": sub["策略"], "勝率": sub["驗證勝率"].map(winr),
                         "平均每次": sub["驗證每筆"].map(lambda x: pct(x, 2)), "最慘一次": sub["最慘一筆"].map(pct),
                         "次數": sub["驗證筆數"].astype(int)})
    st.dataframe(view, hide_index=True, width="stretch")
    st.caption(f"{sp:%Y/%m/%d} 以前用來挑方法，之後的資料完全沒碰過、專門用來打分數。已扣{fee_label}"
               + ("和證交稅，也排除了收盤漲停買不到的情況。" if market == "台股" else "。"))

# ======================= 小教室 =======================
with tab5:
    st.markdown("""
#### 🎮 四種玩法
- 📅 **波段**：買了之後抱 1～4 週，碰到停損或停利就賣。
- 🌙 **隔日沖**：今天收盤前買，明天賣，只留一個晚上。
- ⚡ **當沖做多**：同一天先買後賣。
- 🔻 **當沖做空**：同一天先賣後買，賭它會跌（要開通當沖資格）。

#### 🎯 勝率不等於會賺錢
勝率是「賺錢的次數比例」。有些方法勝率很高，但賺的時候賺一點、賠的時候賠很多，最後還是虧。所以要看**平均每次**和**最慘一次**。

#### 🤔 為什麼勝率都只有五成左右？
股價本來就很難猜。號稱八、九成勝率的，通常是只挑好看的那段，或是把漲停買不到的股票也算進去。

#### 🧪 成績怎麼算的？
前 60% 的時間用來挑方法，後 40% 完全沒碰過，專門用來打分數，這樣才不會自己騙自己。

#### 📦 台股 ETF
收錄成交金額前 100 名的 ETF，加上 0050、0056、00878、00919 這些常見的。ETF 的證交稅是 0.1%（個股是 0.3%），回測已經照這個算。槓桿型（L）、反向型（R）波動比較大，要特別小心。

#### 🌟 推薦程度怎麼看？
- **5 級 🌟 值得注意**：今天出現某種玩法「目前最好的方法」的訊號，而且回測扣完費用有賺。
- **4 級 👍 有訊號**：出現其他回測有賺的訊號。
- **1～3 級**：今天沒有訊號，只是描述股價在均線上面或下面，**沒有回測，不算推薦**。

#### 💪 可信度是什麼？
驗證期有賺，不代表方法真的有效，也可能只是剛好運氣好。這裡借用專業交易的做法：平均每次要賺 0.2% 以上，而且把「運氣」的誤差扣掉以後（95% 信賴下限）還是賺錢，才標「💪 夠」、顯示 ✅。不夠的標「👀 觀察」，只看不做。

#### 🔬 方法從哪裡來？
你原本的方法，加上同事「虛擬辦公室」實驗室的方法（三日急跌反彈、爆量突破 20 日高、RSI2 回檔、跳空回補…），再各加「＋大盤多頭」「＋法人買超」的版本，全部用同一套標準回測：
- **用訓練期的穩定度挑冠軍**，不是挑平均賺最多的（那種常常是靠幾次運氣）。
- **避免倖存者偏差**：「熱門股」是用今天的成交金額排的，今天最熱門的多半是過去漲最多的，拿它們回測會好看得不真實。所以回測時改用「當時」的成交金額分組。
- **法人過濾只用在波段**：法人資料收盤後才公布，隔日沖收盤前就要買，來不及用。

#### 🏢 辦公室是什麼？
參考同事的虛擬辦公室：Jeff 抓資料、Nick 看新聞、Mike 提案、Ben 風控、Tom 審核、Allen 記錄。雲端這裡顯示今天辦公室會怎麼判斷；想模擬下單、看盤中每 2 秒行情，用電腦上的本機版。

#### 🏦 三大法人＋新聞
外資、投信、自營商這三種大戶，每天收盤後證交所會公布他們買超（買比賣多）或賣超了多少張。新聞會用關鍵字粗略分成 🔺 利多、🔻 利空。推薦的股票如果是做多、但法人在大賣或新聞偏利空，會標「⚠️ 審慎」並排到後面；做空則相反。

#### 📊 看 K 線
紅色是漲、綠色是跌，黃線是月線（過去 20 天的平均價）。股價在月線上面，代表最近買的人大多是賺的。
""")

st.markdown("<div class='foot'>🌱 股市蔥蔥蔥只是研究工具，不是投資建議。過去的成績不保證未來，請用賠得起的錢、小量操作。</div>",
            unsafe_allow_html=True)

# 讀寫自選股的隱形元件放在最下面：放在分頁上面的話，畫面重排會讓分頁跳回第一頁
if "watch" not in st.session_state:
    raw = streamlit_js_eval(js_expressions=f"localStorage.getItem('{WKEY}') || '[]'", key="wl_load")
    if raw is not None:
        try:
            st.session_state["watch"] = [x for x in json.loads(raw) if isinstance(x, str)]
        except Exception:
            st.session_state["watch"] = []
        st.rerun()
elif st.session_state.get("watch_save"):
    streamlit_js_eval(js_expressions=f"localStorage.setItem('{WKEY}', {json.dumps(json.dumps(watch or []))})",
                      key=f"wl_save_{st.session_state['watch_save']}")
