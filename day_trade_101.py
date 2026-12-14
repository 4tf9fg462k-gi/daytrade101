"""Day Trade 101 | US regular-session research."""
import re
import numpy as np
import pandas as pd
import pandas_market_calendars as calendars
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
import yfinance as yf

ET = "America/New_York"
FIELDS = ["Open", "High", "Low", "Close", "Volume"]
WEIGHTS = {"Momentum": .35, "VWAP gap": .30, "Relative volume": .20, "Trend": .15}
LABELS = ["Strong Bear", "Bearish", "Neutral", "Bullish", "Strong Bull"]
GREEN, RED, BLUE, GOLD = "#37dfbb", "#ff7388", "#83acff", "#ffc56b"


def now():
    return pd.Timestamp.now(tz=ET)


@st.cache_data(ttl=3600)
def schedule(day):
    return calendars.get_calendar("NYSE").schedule(pd.Timestamp(day)-pd.Timedelta(days=15), day)


@st.cache_data(ttl=45, show_spinner=False)
def history(symbol, cutoff):
    # A cached snapshot must never promote a forming bar after rollover.
    ticker = yf.Ticker(symbol)
    data = ticker.history(period="7d", interval="1m", auto_adjust=False,
                          prepost=False, keepna=True, timeout=10)
    if data.empty or str(data.index.tz) not in (ET, "US/Eastern"):
        raise ValueError("Unsupported market or missing bars")
    return data.loc[data.index < cutoff, FIELDS].sort_index()


def bars(raw, hours, clock):
    # Reindex to exchange minutes so shifts never jump across missing bars.
    sessions = []
    for start, end in hours[["market_open", "market_close"]].itertuples(index=False):
        stop = min(end, clock.tz_convert(start.tz).floor("min"))
        if stop <= start:
            continue
        idx = pd.date_range(start, stop, freq="min", inclusive="left").tz_convert(ET)
        data = raw.loc[~raw.index.duplicated(keep=False)].reindex(idx)
        valid = (np.isfinite(data[FIELDS[:-1]]).all(axis=1) & (data.Low > 0)
                 & (data.High >= data[["Open","Close"]].max(axis=1))
                 & (data.Low <= data[["Open","Close"]].min(axis=1)))
        if not valid.any():
            continue
        data.loc[~valid] = np.nan
        data["Volume"] = data.Volume.where(np.isfinite(data.Volume) & (data.Volume > 0))
        sessions.append(data)
    if not sessions:
        raise ValueError("No usable bars")
    return pd.concat(sessions)


def studies(data):
    # Warm up across sessions on actual observations, then align to clock minutes.
    d = data.copy()
    c = d.Close.dropna()
    def ema(x, n):
        return x.ewm(span=n, adjust=False, min_periods=n).mean()
    move = c.diff()
    gain = move.clip(lower=0).ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    loss = (-move).clip(lower=0).ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    d["RSI"] = (100*gain/(gain+loss)).mask(gain+loss == 0, 50)
    d["MACD"] = ema(c,12)-ema(c,26)
    d["Signal"] = ema(d.MACD.dropna(),9)
    return d


def features(d):
    d = d.copy()
    c, v = d.Close, d.Volume
    typical = (d.High+d.Low+c)/3
    # Only observed trades enter either sum. No price or volume is imputed.
    traded = v.dropna()
    vwap = (typical.loc[traded.index]*traded).cumsum()/traded.cumsum()
    d["VWAP"] = vwap.reindex(d.index, method="ffill").where(c.notna())
    d["V5"] = v.rolling(5).sum()
    s = d.Volatility
    r = {n: np.log(c/c.shift(n)) for n in (1,5,15)}
    z = (r[1]+(r[5]-r[1])/2+(r[15]-r[5])/np.sqrt(10))/(3*s)
    d["Momentum"] = 100*np.tanh(z)
    d["VWAP gap"] = 100*np.tanh(np.log(c/d.VWAP)/(s*np.sqrt(15)))
    d["Direction"] = np.tanh(r[5]/(s*np.sqrt(5)))
    # Use pre-momentum trend as a regime filter.
    d["Trend"] = (50*((d.RSI-50)/50 + np.tanh((d.MACD-d.Signal)/(c*s)))).shift(15)
    return d


def model(data):
    data = studies(data)
    # Exclude overnight moves and returns spanning gaps.
    returns = np.log(data.Close).groupby(data.index.date).diff()
    data["Volatility"] = returns.rolling(30, min_periods=10).std().shift().clip(lower=.0001)
    d = pd.concat([features(g) for _,g in data.groupby(data.index.date)])
    baseline = d.V5.groupby(d.index.time).transform(
        lambda x: x.shift().expanding(min_periods=2).median())
    d["RVOL"] = d.V5/baseline.replace(0,np.nan)
    d["Relative volume"] = 100*d.Direction*np.tanh((d.RVOL-1).clip(lower=0))
    parts = d[list(WEIGHTS)]
    weights = pd.Series(WEIGHTS)
    recent = d.Close.notna().groupby(d.index.date).transform(
        lambda x: x.rolling(16, min_periods=12).sum())
    enough = d.Close.notna() & (recent >= 12) & d.Volatility.notna()
    d["Score"] = parts.mul(weights).sum(axis=1, min_count=1).where(enough)
    x = d.Score
    d["Band"] = pd.Series(np.select([x<=-60,x<=-20,x<20,x<60],LABELS[:-1],
                                     default=LABELS[-1]),index=d.index).where(x.notna())
    return d


def outcomes(d, horizon):
    future = d.Close.groupby(d.index.date).shift(-horizon)
    ret = 100*(future/d.Close-1)
    rows = []
    for band in LABELS[::-1]:
        values = ret[d.Band==band].dropna()
        if len(values):
            sign = 1 if band in LABELS[3:] else -1
            hit = None if band == "Neutral" else f"{(values*sign>0).mean():.1%}"
            rows.append([band,len(values),f"{values.mean():+.3f}%",f"{values.median():+.3f}%",hit])
    return pd.DataFrame(rows,columns=["Band","Samples","Mean return","Median","Direction hit"])


def gate(hours, clock, stamp, row):
    if not ((hours.market_open<=clock)&(clock<hours.market_close)).any():
        return "Market closed"
    if stamp != clock.floor("min") - pd.Timedelta(minutes=1) or stamp.date() != clock.date():
        return "Stale data"
    if pd.isna(row.Score):
        return "Incomplete inputs"
    return None


@st.cache_data(ttl=55, show_spinner=False)
def options(symbol):
    t = yf.Ticker(symbol)
    expiry = t.options[0]
    chain = t.option_chain(expiry)
    rows = []
    for label, side in [("Calls",chain.calls),("Puts",chain.puts)]:
        if side.empty:
            continue
        vol, oi, iv = [pd.to_numeric(side[k],errors="coerce") for k in
                       ("volume","openInterest","impliedVolatility")]
        rows.append([label,len(side),vol.sum(min_count=1),oi.sum(min_count=1),
                     iv.where(iv>.0001).median()*100])
    return expiry,pd.DataFrame(rows,columns=["Side","Contracts","Volume","Open interest","Median IV (%)"]),now()


def chart(d, step):
    candles = d
    if step == 5:
        bins = d.resample("5min")
        candles = bins.agg(dict(zip(FIELDS,["first","max","min","last","sum"])))
        candles = candles[bins.Volume.count()==5]
    fig = make_subplots(rows=5,cols=1,shared_xaxes=True,vertical_spacing=.035,
                        row_heights=[.4,.12,.16,.16,.16])
    x = candles.index.tz_localize(None)
    fig.add_trace(go.Candlestick(x=x,open=candles.Open,high=candles.High,
                  low=candles.Low,close=candles.Close,name=f"{step}m",
                  increasing_line_color=GREEN,decreasing_line_color=RED),1,1)
    fig.add_trace(go.Bar(x=x,y=candles.Volume,name="Volume",
                  marker_color=np.where(candles.Close>=candles.Open,GREEN,RED),opacity=.65),2,1)
    for key,row,color in [("VWAP",1,GOLD),("Score",3,GREEN),("RSI",4,BLUE),
                          ("MACD",5,BLUE),("Signal",5,GOLD)]:
        fig.add_trace(go.Scatter(x=d.index.tz_localize(None),y=d[key],name=key,
                      mode="lines",line=dict(color=color,width=1.7)),row,1)
    for row,limits,levels in [(3,[-105,105],[-60,-20,20,60]),(4,[0,100],[30,70])]:
        fig.update_yaxes(range=limits,row=row,col=1)
        for level in levels:
            fig.add_hline(y=level,row=row,col=1,line_color="#45536c",line_dash="dot")
    fig.update_layout(height=780,template="plotly_dark",paper_bgcolor="#101927",
                      plot_bgcolor="#101927",hovermode="x unified",legend_orientation="h",
                      margin=dict(l=12,r=20,t=55,b=25),font_color="#ccdaef")
    fig.update_xaxes(rangeslider_visible=False,tickformat="%H:%M",gridcolor="#202d40")
    for i,title in enumerate(["USD","Vol","Score","RSI","MACD"],1):
        fig.update_yaxes(title_text=title,gridcolor="#202d40",row=i,col=1)
    st.plotly_chart(fig,theme=None,width="stretch")


def card(col,label,value,color="#ecf3ff"):
    col.markdown(f'<div class="tile">{label}<div style="color:{color};font-size:23px;'
                 f'font-weight:650">{value}</div></div>',unsafe_allow_html=True)


def fmt(value, spec=".2f"):
    return "—" if pd.isna(value) else format(value,spec)


@st.fragment(run_every=60)
def dashboard(symbol):
    try:
        raw = history(symbol, now().floor("min"))
        clock = now()
        hours = schedule(clock.date())
        d = model(bars(raw,hours,clock))
    except Exception as exc:
        st.error(f"{symbol} · No usable US session data ({type(exc).__name__}). "
                 "Check the ticker or wait for the next refresh. Signals off.")
        return
    stamp = d.Close.last_valid_index()
    today = d.loc[d.index.date==stamp.date()]
    view = today.loc[:stamp]
    last = view.iloc[-1]
    clock = now()
    reason = gate(hours,clock,stamp,last)
    age = int((clock-stamp).total_seconds())
    status = reason or "Regular session"
    stale = " · STALE" if age>=120 else ""
    st.markdown(f"**{symbol}　 /　 {status}{stale}**　 ·　 Yahoo bar start "
                f"{stamp:%b %d, %Y %H:%M %Z}　 ·　 Age {age//60:,}m {age%60:02}s　 ·　 Refresh 60s")
    if reason:
        st.warning(f"Current signal off · Historical readings only. {reason}")
    missing = today.Close.isna().sum()
    unknown = (today.Close.notna() & today.Volume.isna()).sum()
    available = last[list(WEIGHTS)].notna()
    count = available.sum()
    coverage = sum(weight for name, weight in WEIGHTS.items() if available[name])
    quality = "Partial" if missing or unknown or count < len(WEIGHTS) else "Good"
    if reason and reason != "Market closed":
        quality = reason
    st.caption(f"Data quality · {quality} · {missing} missing or invalid minutes · "
               f"{unknown} with unknown or zero volume · {count}/{len(WEIGHTS)} score components ({coverage:.0%} weight)")
    show_score = reason != "Stale data"
    cols = st.columns(4)
    card(cols[0],"LAST CLOSE",f"${last.Close:,.2f}")
    card(cols[1],"HISTORICAL SCORE" if reason else "BULL / BEAR",fmt(last.Score if show_score else np.nan,"+.1f"),BLUE)
    card(cols[2],"CURRENT SIGNAL","Off" if reason else last.Band,
         GOLD if reason or last.Band=="Neutral" else GREEN if last.Score>0 else RED)
    card(cols[3],"5 MIN SCORE Δ",fmt(view.Score.diff(5).iloc[-1] if show_score else np.nan,"+.1f"))
    for col,(name,w) in zip(st.columns(4),WEIGHTS.items()):
        value = last[name]
        card(col,f"{name.upper()}　{w:.0%}",fmt(value,"+.1f"),
             BLUE if pd.isna(value) or value==0 else GREEN if value>0 else RED)
    st.caption(f"VWAP {fmt(last.VWAP)}　 •　 RVOL {fmt(last.RVOL)}×　 •　 RSI {fmt(last.RSI)}"
               f"　 •　 MACD {fmt(last.MACD,'.4f')}　 •　 Signal line {fmt(last.Signal,'.4f')}　 |　 Provisional weights")
    price, test, context = st.tabs(["Session chart","Backtest","Options context"])
    with price:
        step = st.radio("Candles and volume • overlays and studies stay at 1 minute (ET)",
                        [1,5],format_func=lambda n:f"{n} min",horizontal=True)
        chart(view,step)
    with test:
        st.write(f"**{d.index[0]:%d %b %Y} – {stamp:%d %b %Y}** · Same-session forward returns")
        st.caption("Overlapping observations • no costs or slippage • research only. "
                   "Direction hit excludes neutral predictions. Returns are raw price changes in percent.")
        for n in (5,15,30):
            st.subheader(f"{n} minutes ahead")
            table = outcomes(d,n)
            if table.empty:
                st.info("Insufficient paired observations.")
            else:
                st.table(table.set_index("Band"))
    with context:
        st.caption("Nearest expiration • reported contracts only • excluded from scores. "
                   "Open interest may reflect a prior day. Quote freshness unknown.")
        try:
            expiry,table,fetch = options(symbol)
            if table.empty:
                raise ValueError()
            st.write(f"Expiry **{expiry}**　 ·　 Retrieved {fetch:%Y-%m-%d %H:%M:%S %Z}")
            st.table(table.set_index("Side"))
            st.caption("Totals omit missing fields and may be partial. IV is the unweighted median across strikes.")
        except Exception:
            st.info("Options chain unavailable. No estimates used.")


def main():
    st.set_page_config(page_title="Day Trade 101",layout="wide")
    st.markdown("""<style>
    .stApp,header[data-testid=stHeader]{background:#09101c;color:#e2ebfa}
    .block-container{max-width:1480px;padding-top:4rem}
    .stApp h1,.stApp h3,.stApp label,.stApp small,.stApp p,.stApp th,.stApp td{color:#d7e3f6}
    .stApp input,.stApp button[kind=secondary]{background:#172338;color:#e2ebfa}
    .tile{background:#101b2d;border:1px solid #25354d;border-radius:12px;
    padding:14px 18px;color:#9fb6d6;font-size:12px;letter-spacing:.06em}
    </style>""",unsafe_allow_html=True)
    st.markdown('<span style="color:#37dfbb;letter-spacing:3px">US EQUITIES　 /　 INTRADAY</span>',unsafe_allow_html=True)
    st.title("Day Trade 101")
    st.session_state.setdefault("ticker","NVDA")
    def pick(t):
        st.session_state.ticker=t
    cols = st.columns([2]+[1]*7,vertical_alignment="bottom")
    symbol = cols[0].text_input("US ticker",key="ticker",max_chars=12).strip().upper()
    for col,t in zip(cols[1:],"NVDA SPY QQQ TSLA UNG BOIL KOLD".split()):
        col.button(t,on_click=pick,args=(t,),width="stretch",
                   type="primary" if symbol==t else "secondary")
    if re.fullmatch(r"[A-Z][A-Z0-9-]{0,11}",symbol):
        dashboard(symbol)
    else:
        st.info("Enter a US ticker such as NVDA or BRK-B.")


if __name__ == "__main__":
    main()
