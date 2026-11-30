from datetime import datetime
from zoneinfo import ZoneInfo

import gzip
import os
import pickle
import threading
import time

import requests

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
POOL_LABEL = {"熱門股": "🔥 熱門股", "一般股": "🌿 一般股"}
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
    bench = daily.pop(cfg["bench"])
    hot = list(uni.ticker[: cfg["n_hourly"]])
    hourly = core.load_hourly(hot, cfg["tz"])
    recent = core.load_hourly(hot, cfg["tz"], period="5d")
    uni = uni[uni.ticker.isin(daily)].reset_index(drop=True)
    pools = {p: list(uni.ticker[uni.pool == p]) for p in core.POOL_NAMES}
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


def kchart(df, days=90, height=260):
    d = df.tail(days)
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
        st.markdown(f"{flag} [{it['title']}]({it['link']}) <small style='color:#999'>· {when}</small>",
                    unsafe_allow_html=True)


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
hot_set = set(hot)
recent = get_recent(market, snap)
prefetch_other(market)

NAMES, CODES = dict(zip(uni.ticker, uni.name)), dict(zip(uni.ticker, uni.code))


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
pools = {p: list(uni.ticker[uni.pool == p]) for p in core.POOL_NAMES}

st.markdown(f"""<div class='hero'><div class='bubble'>🌱</div>
<h1>股市蔥蔥蔥</h1><p>每天幫你挑股票，賺多少、賠多少都老實說 🧅</p>
<span class='chip'>{cfg['flag']} {market}</span><span class='chip'>📅 {last_day:%m/%d}</span>
<span class='chip'>💰 {fee_label}</span>{"<span class='chip'>⏰ 盤中，收盤後才算數</span>" if intraday_open else ""}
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
    if not ch["worth"]:
        return "b-no", "🛑 先不要", []
    if state == "pre_none":
        return "b-wait", "⏳ 等開盤", []
    if state == "pre":
        return "b-wait", f"⏳ 候選 {len(picks)} 支", picks
    ok = [p for p in picks if p["status"].startswith("✅")]
    return ("b-go", f"✅ 有 {len(ok)} 支", ok) if ok else ("b-rest", "😴 今天休息", [])


tab1, tab2, tab3, tab4 = st.tabs(["🌱 今日推薦", "🔍 查個股", "🏆 成績單", "💡 小教室"])

# ======================= 今日推薦 =======================
with tab1:
    pool = st.segmented_control("股票池", list(core.POOL_NAMES), default="熱門股", label_visibility="collapsed",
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
<div><small>最慘一次</small><b>{pct(ch['最慘一筆'])}</b></div></div>""", unsafe_allow_html=True)
        st.caption(f"規則：{ch['說明']}。以上是扣完費用、而且沒拿來挑方法的那段時間的真實成績。")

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
        if cls == "b-wait":
            st.markdown("<div class='note'>⏳ 這些是盤前候選，開盤時再看是否符合條件。</div>", unsafe_allow_html=True)
        elif play.startswith("當沖") and not intraday_open and last_day == today:
            st.markdown("<div class='note'>ℹ️ 今天已經收盤，這是今天盤中的結果，只給你參考。</div>", unsafe_allow_html=True)
        if ch is not None and min(ch["訓練每筆"], ch["驗證每筆"]) < THIN:
            st.markdown("<div class='note'>🤏 這個方法賺得很薄，價格差一點就沒了，請小量。</div>", unsafe_allow_html=True)
        is_short = play == "當沖做空"
        for p in show[:S.TOP_N]:
            t = p["code"]
            df = daily[t]
            r = df.iloc[-1]
            stop = f"　跌破 {r.Close * (1 - ch['停損']):.2f} 就停損" if play == "波段" else ""
            st.markdown(f"""<div class='pick {"short" if is_short else ""}'>
<h3>{"🔻" if is_short else "🟢"} {label(t)}</h3>
<div class='why'>💡 {ch['說明']}</div>
<div class='how'>👉 {ch['操作']}{stop}</div>
<div class='mini'>收盤 {r.Close:.2f}（{pct(r.Ret1)}）· 成交量是平常的 {r.VolRatio:.1f} 倍 · 每支最多放 20% 資金</div>
</div>""", unsafe_allow_html=True)
            st.plotly_chart(kchart(df), width="stretch", key=f"k_{play}_{t}", config=PLOT_CFG)
            with st.expander("📰 相關新聞"):
                show_news(news(market, CODES.get(t, t), NAMES.get(t, "")))

    with st.expander(f"📰 今天的{market}市場新聞"):
        show_news(mnews(market), 12)

# ======================= 查個股 =======================
with tab2:
    opts = [t for t in uni.ticker if t in daily]
    t = st.selectbox("打代號或名字搜尋 🔍", opts, format_func=label)
    df = daily[t]
    r = df.iloc[-1]
    st.markdown(f"""<div class='score'>
<div><small>收盤</small><b>{r.Close:.2f}</b></div>
<div><small>今天</small><b>{pct(r.Ret1)}</b></div>
<div><small>近 20 天</small><b>{pct(r.Ret20)}</b></div></div>""", unsafe_allow_html=True)
    days = st.segmented_control("期間", [60, 120, 250], default=120, label_visibility="collapsed",
                                format_func=lambda x: {60: "3 個月", 120: "半年", 250: "1 年"}[x]) or 120
    st.plotly_chart(kchart(df, days, 320), width="stretch", config=PLOT_CFG)
    S.LOCK["on"] = market == "台股"
    fired = [f"📅 波段・{n}" for n in S.SWING if S.swing_signal(df, n)[0].iloc[-1]]
    fired += [f"🌙 隔日沖・{n}" for n in S.OVERNIGHT if S.overnight_signal(df, n)[0].iloc[-1]]
    st.markdown("**今天亮燈的訊號：** " + ("、".join(fired) if fired else "沒有 😶"))
    st.caption("、".join(core.reasons(df)))
    st.markdown("**📰 相關新聞**")
    show_news(news(market, CODES.get(t, t), NAMES.get(t, "")))

# ======================= 成績單 =======================
with tab3:
    play2 = st.segmented_control("玩法", S.PLAYS, default="波段", key="p2", label_visibility="collapsed",
                                 format_func=lambda p: f"{PLAY_INFO[p][0]} {p}") or "波段"
    sp = R["splits"].get(play2)
    fig = go.Figure()
    colors = {"熱門股": "#43b97f", "一般股": "#ff8fab"}
    for pool_ in core.POOL_NAMES:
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
with tab4:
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

#### 📊 看 K 線
紅色是漲、綠色是跌，黃線是月線（過去 20 天的平均價）。股價在月線上面，代表最近買的人大多是賺的。
""")

st.markdown("<div class='foot'>🌱 股市蔥蔥蔥只是研究工具，不是投資建議。過去的成績不保證未來，請用賠得起的錢、小量操作。</div>",
            unsafe_allow_html=True)
