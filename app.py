from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

import core
import strategies as S

st.set_page_config(page_title="股市蔥蔥蔥", page_icon="🌱", layout="wide")
st.markdown("""<style>
.block-container{padding-top:1.2rem;max-width:1150px}
.card{border:1px solid #e3eadf;border-radius:14px;padding:14px 16px;margin:6px 0 10px;background:#fbfdf9}
.tag{display:inline-block;background:#e8f5e1;color:#2f6b1f;border-radius:20px;padding:2px 10px;font-size:.8rem;margin:2px 6px 2px 0}
.tag.red{background:#fde8e8;color:#9b1c1c}
.warn{background:#fff6e5;border-radius:10px;padding:10px 14px;font-size:.92rem;margin:8px 0}
.stop{background:#fde8e8;border-radius:12px;padding:14px 16px;margin:8px 0}
.go{background:#e8f5e1;border-radius:12px;padding:14px 16px;margin:8px 0}
.wait{background:#eef2ff;border-radius:12px;padding:14px 16px;margin:8px 0}
</style>""", unsafe_allow_html=True)

THIN = 0.002
PLAY_ICON = {"波段": "📅", "隔日沖": "🌙", "當沖做多": "⚡", "當沖做空": "🔻"}


# ---------------- 資料 ----------------
@st.cache_data(ttl=60 * 60 * 12, show_spinner="正在取得股票清單…")
def load_universe(market):
    return core.get_universe(market)


@st.cache_data(ttl=60 * 60 * 3, show_spinner="第一次打開要下載幾百支股票 5 年的股價，約 2～4 分鐘，請稍候…")
def load_daily(market, tickers):
    d = core.load_daily(list(tickers) + [core.MARKETS[market]["bench"]])
    return d, d.pop(core.MARKETS[market]["bench"])


@st.cache_data(ttl=60 * 60 * 6, show_spinner="正在下載熱門股過去兩年的每小時 K 線（當沖回測用）…")
def load_hourly(market, tickers):
    return core.load_hourly(tickers, core.MARKETS[market]["tz"])


@st.cache_data(ttl=60 * 10, show_spinner=False)
def load_recent_hourly(market, tickers):
    return core.load_hourly(tickers, core.MARKETS[market]["tz"], period="5d")


@st.cache_data(ttl=60 * 60 * 3, show_spinner="正在回測 4 種玩法 × 2 個股票池（約 1 分鐘）…")
def research(_daily, _hourly, _bench, market, key, cst_key):
    return S.run_all(market, _daily, _hourly, _bench, dict(cst_key), _pools(market))


def _pools(market):
    u = load_universe(market)
    return {p: list(u.ticker[u.pool == p]) for p in core.POOL_NAMES}


@st.cache_data(ttl=60 * 30, show_spinner=False)
def news(market, code, nm):
    return core.get_news(market, code, nm)


@st.cache_data(ttl=60 * 30, show_spinner=False)
def mnews(market):
    return core.market_news(market)


def pct(x, d=2):
    return "—" if pd.isna(x) else f"{x*100:+.{d}f}%"


def kchart(df, code, days=120):
    d = df.tail(days)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.75, 0.25], vertical_spacing=0.03)
    fig.add_trace(go.Candlestick(x=d.index, open=d.Open, high=d.High, low=d.Low, close=d.Close,
                                 increasing_line_color="#d64545", decreasing_line_color="#2e9e5b", name="K線"), 1, 1)
    for n, col in ((5, "#f0a202"), (20, "#3b82f6"), (60, "#8b5cf6")):
        fig.add_trace(go.Scatter(x=d.index, y=d[f"MA{n}"], name=f"{n}日線", line=dict(width=1.3, color=col)), 1, 1)
    colors = ["#d64545" if c >= o else "#2e9e5b" for o, c in zip(d.Open, d.Close)]
    fig.add_trace(go.Bar(x=d.index, y=d.Volume, marker_color=colors, showlegend=False, name="量"), 2, 1)
    fig.update_layout(height=400, margin=dict(l=10, r=10, t=30, b=10), xaxis_rangeslider_visible=False,
                      legend=dict(orientation="h", y=1.08), title=label(code))
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    return fig


def show_news(items, n=8):
    if not items:
        st.caption("最近 7 天找不到相關新聞。")
        return
    for it in items[:n]:
        flag = "🇹🇼" if it["lang"] == "zh" else "🌎"
        when = it["date"].strftime("%m/%d") if it["date"] else ""
        st.markdown(f"{flag} [{it['title']}]({it['link']})  \n<small>{it['source']} · {when}</small>",
                    unsafe_allow_html=True)


# ---------------- 開始 ----------------
st.title("🌱 股市蔥蔥蔥")
market = st.radio("市場", list(core.MARKETS), horizontal=True, label_visibility="collapsed",
                  format_func=lambda m: f"{core.MARKETS[m]['flag']} {m}")
cfg = core.MARKETS[market]
with st.expander("⚙️ 設定：手續費（短線賺賠差很多）"):
    if market == "台股":
        fee_label = st.radio("台股券商手續費打幾折", ["不打折", "6 折", "5 折", "2.8 折", "2 折"], index=3, horizontal=True)
        tw_disc = {"不打折": 1.0, "6 折": 0.6, "5 折": 0.5, "2.8 折": 0.28, "2 折": 0.2}[fee_label]
        cst = S.costs_for("台股", tw_disc=tw_disc)
        st.caption("另外會扣證交稅：一般 0.3%、當沖 0.15%。沒算每筆最低 20 元。")
    else:
        fee_pct = st.select_slider("複委託手續費（買、賣各收一次）", [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.5], value=0.2,
                                   format_func=lambda x: f"{x}%")
        fee_label = f"複委託 {fee_pct}%"
        cst = S.costs_for("美股", us_fee=fee_pct / 100)
        st.caption("美股沒有證交稅。很多複委託有每筆最低收費（例如 15～39 美元），小額交易實際成本會高很多。")

try:
    uni = load_universe(market)
    tickers = tuple(uni.ticker)
    daily, bench = load_daily(market, tickers)
    hot = tuple(uni.ticker[: cfg["n_hourly"]])
    hourly = load_hourly(market, hot)
except Exception as e:
    st.error(f"抓資料失敗：{e}。請稍後重新整理。")
    st.stop()
try:
    recent = load_recent_hourly(market, hot)
except Exception:
    recent = {}

NAMES = dict(zip(uni.ticker, uni.name))
CODES = dict(zip(uni.ticker, uni.code))
POOL_OF = dict(zip(uni.ticker, uni.pool))


def label(t):
    return f"{CODES.get(t, t)} {NAMES.get(t, '')}".strip()


now = datetime.now(ZoneInfo(cfg["tz"]))
today = pd.Timestamp(now.date())
last_day = bench.index[-1]
mins = now.hour * 60 + now.minute
open_min, close_min = (9 * 60, 13 * 60 + 30) if market == "台股" else (9 * 60 + 30, 16 * 60)
intraday_open = last_day == today and open_min <= mins < close_min
R = research(daily, hourly, bench, market, str(last_day.date()), tuple(sorted(cst.items())))
T, champs = R["table"], R["champs"]
pools = _pools(market)


def todays(play, pool):
    ch = champs.get((play, pool))
    if ch is None:
        return None, [], "none"
    codes = [c for c in pools[pool] if c in daily]
    if play in ("波段", "隔日沖"):
        return ch, S.today_daily(daily, play, ch, codes, market), "daily"
    picks, state = S.today_intraday(recent, daily, play, ch, [c for c in codes if c in hourly], today)
    return ch, picks, state


n_hot = int((uni.pool == "熱門股").sum())
st.caption(f"{cfg['flag']} 資料更新到 {last_day:%Y/%m/%d}　·　{len(daily)} 支股票（成交金額前 {n_hot} 名＝熱門股，其餘＝一般股）"
           f"　·　{fee_label}　·　研究工具，不是投資建議")
if intraday_open:
    st.markdown("<div class='warn'>⏰ 現在是盤中，今天的日 K 還沒收盤。波段和隔日沖的訊號要等收盤後才算數。</div>",
                unsafe_allow_html=True)

tab1, tab2, tab3, tab4 = st.tabs(["🌱 今日推薦", "🏆 成績單", "📈 查個股", "❓ 怎麼看"])

# ---------------- 今日推薦 ----------------
with tab1:
    st.markdown("#### 每種玩法目前最好的方法")
    ov, cache = [], {}
    for play in S.PLAYS:
        for pool in core.POOL_NAMES:
            ch, picks, state = todays(play, pool)
            cache[(play, pool)] = (ch, picks, state)
            if ch is None:
                if play.startswith("當沖"):
                    ov.append({"玩法": f"{PLAY_ICON[play]} {play}", "股票池": pool, "方法": "（只有熱門股有盤中資料）",
                               "勝率": None, "每筆平均": None, "最慘一筆": None, "今天": "—"})
                continue
            n_ok = sum(p["status"].startswith("✅") for p in picks)
            if not ch["worth"]:
                adv = "🛑 不建議"
            elif state == "pre":
                adv = f"⏳ 候選 {len(picks)} 支"
            elif state == "pre_none":
                adv = "⏳ 等開盤"
            else:
                adv = f"✅ {n_ok} 支" if n_ok else "😴 今天沒訊號"
            ov.append({"玩法": f"{PLAY_ICON[play]} {play}", "股票池": pool, "方法": ch["策略"],
                       "勝率": ch["驗證勝率"], "每筆平均": ch["驗證每筆"], "最慘一筆": ch["最慘一筆"], "今天": adv})
    ovdf = pd.DataFrame(ov)
    st.dataframe(ovdf.style.format({"勝率": lambda x: "—" if pd.isna(x) else f"{x*100:.0f}%", "每筆平均": pct, "最慘一筆": lambda x: pct(x, 1)}),
                 hide_index=True, width="stretch")
    st.caption("勝率、每筆平均、最慘一筆都是「驗證期」（沒拿來挑方法的那段時間）、扣完費用後的真實成績。")

    c1, c2 = st.columns(2)
    play = c1.radio("看哪一種玩法", S.PLAYS, horizontal=True, format_func=lambda p: f"{PLAY_ICON[p]} {p}")
    pool = c2.radio("股票池", list(core.POOL_NAMES), horizontal=True)
    ch, picks, state = cache[(play, pool)]
    if ch is None:
        st.warning("這個組合沒有資料（當沖只回測熱門股），請換一個。")

    if ch is None:
        ch = dict(策略="—", 說明="", 操作="", 驗證勝率=float("nan"), 驗證每筆=float("nan"), 平均賺=float("nan"),
                  平均賠=float("nan"), 最慘一筆=float("nan"), 驗證筆數=0, 訓練每筆=float("nan"), worth=False, 停損=0)
    st.markdown(
        f"<div class='card'><b>{PLAY_ICON[play]} {play}｜{pool}｜{ch['策略']}</b><br>"
        f"<small><b>條件：</b>{ch['說明']}<br><b>怎麼做：</b>{ch['操作']}</small><br>"
        f"<span class='tag'>勝率 {'—' if pd.isna(ch['驗證勝率']) else format(ch['驗證勝率']*100, '.0f')}%</span>"
        f"<span class='tag {'red' if not ch['驗證每筆'] > 0 else ''}'>每筆平均 {pct(ch['驗證每筆'])}</span>"
        f"<span class='tag'>賺的時候 {pct(ch['平均賺'])}</span>"
        f"<span class='tag red'>賠的時候 {pct(ch['平均賠'])}</span>"
        f"<span class='tag red'>最慘一筆 {pct(ch['最慘一筆'],1)}</span>"
        f"<span class='tag'>驗證期 {int(ch['驗證筆數'])} 筆</span></div>", unsafe_allow_html=True)

    if play == "當沖做空" and market == "台股":
        st.markdown("<div class='warn'>🔻 做空要先跟券商開通「現股當沖」資格。處置股不能當沖；"
                    "如果股票之後一路拉到漲停，可能買不回來，賠的會比上面的「最慘一筆」更多。</div>",
                    unsafe_allow_html=True)
    if play == "當沖做空" and market == "美股":
        st.markdown("<div class='warn'>🔻 <b>大部分台灣複委託不能放空美股</b>，要用美國券商的融資帳戶才行。"
                    "美股沒有漲跌停，放空最大虧損理論上沒有上限。</div>", unsafe_allow_html=True)
    if play.startswith("當沖") and market == "美股":
        st.markdown("<div class='warn'>⚠️ 美國規定：用融資帳戶 5 個交易日內當沖 4 次以上，帳戶要有 2.5 萬美元以上。"
                    "複委託能不能當沖、怎麼收費，請先問你的券商。</div>", unsafe_allow_html=True)

    show = []
    if not ch["worth"]:
        st.markdown(f"<div class='stop'>🛑 <b>這種玩法不建議出手。</b>在「{fee_label}」的情況下，"
                    f"{play}（{pool}）目前最好的方法，扣完費用還是賠錢。</div>", unsafe_allow_html=True)
    elif state == "pre_none":
        st.markdown("<div class='wait'>⏳ <b>還沒開盤。</b>這個方法要看今天開盤後的走勢才知道，10:00 後再打開看看。</div>",
                    unsafe_allow_html=True)
    elif state == "pre":
        st.markdown(f"<div class='wait'>⏳ <b>盤前候選 {len(picks)} 支</b>：這些股票昨天已經符合前提，"
                    f"9:00 開盤時再看是否符合「{ch['說明']}」。</div>", unsafe_allow_html=True)
        show = picks
    else:
        ok = [p for p in picks if p["status"].startswith("✅")]
        if not ok:
            st.markdown("<div class='stop'>😴 <b>今天沒有訊號，不出手。</b></div>", unsafe_allow_html=True)
        else:
            thin = "（優勢很薄：價格差一檔就可能吃掉，請小量）" if min(ch["訓練每筆"], ch["驗證每筆"]) < THIN else ""
            st.markdown(f"<div class='go'>✅ <b>今天有 {len(ok)} 支符合條件</b>{thin}</div>", unsafe_allow_html=True)
            if play.startswith("當沖") and not intraday_open and last_day == today:
                st.caption("ℹ️ 今天已經收盤，這是今天盤中的結果，只供參考；明天開盤後會重新判斷。")
            if play.startswith("當沖") and now.hour < 10 and state == "open":
                st.caption("⚠️ 還不到 10:00，第一個小時還沒走完，結果可能變動。")
        show = ok if state != "pre" else picks

    for p in show[:S.TOP_N]:
        code = p["code"]
        df = daily[code]
        with st.container(border=True):
            a, b = st.columns([3, 2])
            with a:
                st.subheader(label(code))
                st.markdown(f"<span class='tag'>{p['status']}</span><span class='tag'>{POOL_OF.get(code, '')}</span>",
                            unsafe_allow_html=True)
                st.markdown(f"**為什麼被選中：** {ch['說明']}。")
                if "gap" in p and pd.notna(p.get("gap")):
                    st.markdown(f"**今天盤中：** 開盤 {pct(p['gap'],1)}，第一個小時 {pct(p['h1'],1)}（相對昨收）")
                st.markdown("**最近一天的狀況：** " + "、".join(core.reasons(df)))
                st.markdown(f"**怎麼做：** {ch['操作']}。每支不超過資金的 {100 // S.TOP_N}%。")
                if play == "波段":
                    st.markdown(f"**停損價約：** {df.Close.iloc[-1] * (1 - ch['停損']):.2f}（以今天收盤估算，實際以明天買進價計算）")
            with b:
                st.markdown("**相關新聞（中＋英）**")
                show_news(news(market, CODES.get(code, code), NAMES.get(code, "")), 6)
            st.plotly_chart(kchart(df, code), width="stretch", key=f"k_{play}_{pool}_{code}")

    st.markdown("### 📰 今日市場新聞")
    show_news(mnews(market), 15)

# ---------------- 成績單 ----------------
with tab2:
    play2 = st.radio("玩法", S.PLAYS, horizontal=True, key="p2", format_func=lambda p: f"{PLAY_ICON[p]} {p}")
    sp = R["splits"].get(play2)
    st.markdown(f"**{S.PLAY_DESC[play2]}。** {sp:%Y/%m/%d} 以前的資料用來挑方法，之後完全沒碰過，用來驗證。"
                f"已扣手續費（{fee_label}）" + ("和證交稅（一般 0.3%、當沖 0.15%），並排除收盤漲停鎖死、實際買不到的情況。" if market == "台股" else "。"))
    sub = T[T["玩法"] == play2].copy()
    sub["冠軍"] = sub["key"].isin([c["key"] for c in champs.values()]).map({True: "⭐", False: ""})
    cols = ["冠軍", "股票池", "策略", "驗證勝率", "驗證每筆", "驗證筆數", "平均賺", "平均賠", "最慘一筆",
            "驗證總報酬", "驗證最大回落", "訓練勝率", "訓練每筆"]
    sub = sub[cols].sort_values(["股票池", "驗證每筆"], ascending=[True, False])
    f2, f0 = (lambda x: pct(x, 2)), (lambda x: pct(x, 0))
    st.dataframe(sub.style.format({"驗證勝率": lambda x: "—" if pd.isna(x) else f"{x*100:.0f}%",
                                   "訓練勝率": lambda x: "—" if pd.isna(x) else f"{x*100:.0f}%",
                                   "驗證每筆": f2, "訓練每筆": f2, "平均賺": f2, "平均賠": f2, "最慘一筆": f2,
                                   "驗證總報酬": f0, "驗證最大回落": f0}),
                 hide_index=True, width="stretch")
    fig = go.Figure()
    for pool in core.POOL_NAMES:
        ch = champs.get((play2, pool))
        if ch is not None and ch["key"] in R["curves"]:
            eq = R["curves"][ch["key"]]
            fig.add_trace(go.Scatter(x=eq.index, y=eq / eq.iloc[0] * 100, name=f"{pool}：{ch['策略']}", line=dict(width=2.5)))
    be = R["bench_curve"]
    be = be[be.index >= sp] / be[be.index >= sp].iloc[0] if len(be[be.index >= sp]) else be
    fig.add_trace(go.Scatter(x=be.index, y=be * 100, name=f"買 {cfg['bench_name']} 放著", line=dict(width=2, dash="dot", color="#3b82f6")))
    fig.update_layout(height=380, title="驗證期：投入 100 元會變成多少（每天最多 5 支、各 20% 資金）",
                      margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=-0.15))
    st.plotly_chart(fig, width="stretch")
    st.markdown("<div class='warn'>⚠️ ⭐ 是用<b>訓練期</b>成績選的，不是看驗證期挑最好看的。"
                f"同一段時間「買 {cfg['bench_name']} 放著」是 {pct(R['bench']['total'],0)}；行情轉空時，所有做多方法的成績都可能變差很多。</div>",
                unsafe_allow_html=True)

# ---------------- 查個股 ----------------
with tab3:
    opts = [t for t in uni.ticker if t in daily]
    code = st.selectbox("選一支股票（可以打字搜尋）", opts, format_func=label)
    df = daily[code]
    days = st.radio("期間", [60, 120, 250, 500], index=1, horizontal=True,
                    format_func=lambda x: {60: "3個月", 120: "半年", 250: "1年", 500: "2年"}[x])
    st.plotly_chart(kchart(df, code, days), width="stretch")
    st.markdown("**最近一天的狀況：** " + "、".join(core.reasons(df)))
    S.LOCK["on"] = market == "台股"
    fired = [f"波段：{n}" for n in S.SWING if S.swing_signal(df, n)[0].iloc[-1]]
    fired += [f"隔日沖：{n}" for n in S.OVERNIGHT if S.overnight_signal(df, n)[0].iloc[-1]]
    st.markdown("**今天出訊號的方法：** " + ("、".join(fired) if fired else "沒有"))
    st.markdown("**相關新聞（中＋英）**")
    show_news(news(market, CODES.get(code, code), NAMES.get(code, "")))

# ---------------- 怎麼看 ----------------
with tab4:
    st.markdown("""
**四種玩法**
- 📅 **波段**：買進後最多抱 20 個交易日，碰到停損或停利就賣。
- 🌙 **隔日沖**：今天收盤前買（台股 13:25～13:30 收盤集合競價；美股台灣時間清晨 4:00／5:00 收盤前），明天開盤或收盤賣，只留倉一晚。
- ⚡ **當沖做多**：同一天先買後賣，不留倉。
- 🔻 **當沖做空**：同一天先賣後買，賭它當天會跌。要先跟券商開通現股當沖資格。

**勝率 vs. 每筆平均**：勝率是賺錢的次數比例；每筆平均是扣完費用後平均每次賺多少。**勝率高不代表會賺錢**，要兩個一起看，再看「最慘一筆」能不能承受。

**為什麼勝率都只有五成左右？** 股價本來就很難預測。號稱八、九成勝率的，通常是只挑好看的那段資料，或是把收盤漲停、根本買不到的股票也算進去。

**訓練期 / 驗證期**：前 60% 的時間用來挑方法和參數，後 40% 完全沒碰過，用來檢查是不是真的有效。App 上顯示的都是驗證期的成績。

**成本**：台股是手續費 0.1425% × 2（可打折）＋ 證交稅（一般 0.3%、當沖 0.15%）；美股用複委託，手續費買賣各收一次，沒有證交稅。持有時間越短，費用占的比例越大。

**熱門股 / 一般股**：依最近一天的成交金額排名。台股取前 500 名（前 100 名是熱門股），美股取前 1000 名（前 200 名是熱門股）。當沖需要每小時 K 線，只回測最熱門的那一批。

**K 線**：紅色是漲（收盤比開盤高），綠色是跌。**均線**：過去 N 天的平均價。**RSI**：0～100，超過 70 算過熱，低於 30 算跌深。

**這個 App 不是投資建議。** 它只是把固定規則套在過去的資料上，過去的成績不保證未來。請只用賠得起的錢、小量操作。
""")
