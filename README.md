# Day Trade 101

A standalone research dashboard for US-listed stocks and ETFs. Enter a Yahoo symbol and press Enter, or use a quick button. NVDA loads by default. No credentials or market data files are required.

## Run locally

Use Python 3.12 in a fresh directory containing the three files.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run day_trade_101.py
```

On Windows PowerShell use `.venv\Scripts\Activate.ps1` for activation.

## Streamlit Community Cloud

Put the three files at the root of a new GitHub repository. In Community Cloud, create an app from that repository, choose its branch, set the main file to `day_trade_101.py`, select Python 3.12 under Advanced settings and deploy. Leave secrets empty. Review Yahoo's terms and data redistribution rights before sharing publicly. yfinance is an unofficial interface intended for personal research. Shared hosting can trigger throttling.

## Reading the dashboard

- Yahoo Finance supplies seven days of 1-minute regular-session history when available. The displayed price is the last available completed bar close. Yahoo labels bars by start time. All times are Eastern. Age measures elapsed time since that label at refresh, not time since the last trade.
- The dashboard reruns every 60 seconds while connected. Price and options cache lifetimes are 45 and 55 seconds. Status is evaluated at refresh and can change between refreshes. Yahoo may delay or revise data. A recent timestamp cannot guarantee an executable quote.
- The NYSE calendar handles weekends, holidays, early closes and daylight saving. A current signal requires an open regular session, a same-day bar aged at least 60 and less than 120 seconds, and sufficient coverage as defined below. Outside these conditions the signal is off. Historical scores remain available. Individual halts and unscheduled closures may be absent from the calendar.
- The app aligns data to scheduled minutes without filling gaps. Duplicate timestamps and invalid OHLC leave gaps. Missing, nonpositive or invalid volume is unknown and does not invalidate prices. Session VWAP uses only observed positive volume and valid prices. RVOL needs complete five-minute windows. Data quality reports session gaps, unknown volume and available components and their combined weight. The history cache excludes the minute in progress when the request began, even if the response arrives in the next minute.
- A score requires a valid close, at least 12 observed closes in the last 16 scheduled session minutes and a valid volatility estimate and at least one available component. Missing components contribute no points. Partial scores have a smaller possible range.
- Five-minute candles use first open, highest high, lowest low, last close and summed volume in complete clock-aligned groups of five. Studies always use one-minute bars. Score Δ is the change in points over five minutes.
- Options use the nearest returned expiration. By side, the app sums reported volume and open interest and takes median implied volatility above 0.0001 in decimal units, shown as a percentage. This filter excludes tiny placeholder values. Missing fields can make totals partial. Retrieval time is distinct from quote time. Options never enter the model.

## Exact provisional model

RSI and MACD use all available valid closes across sessions. Volatility also uses prior sessions but excludes overnight returns and returns across gaps. Other price windows reset at the open. Subscripts denote minutes. Let C, H, L and V be unadjusted close, high, low and volume. Write T for hyperbolic tangent and r(k) for ln(C_t / C_(t-k)). Volatility s is the larger of 0.0001 and the sample standard deviation (ddof 1) of the valid one-minute log returns in the previous 30 scheduled minutes (minimum 10 returns) through t−1. The floor is one basis point. Each component lies in [−100, 100].

| Component | Weight | Equation |
|---|---:|---|
| Momentum M | 35% | 100 T((r(1) + (r(5) − r(1))/√4 + (r(15) − r(5))/√10) / (3s)) |
| VWAP gap W | 30% | 100 T(ln(C_t / VWAP_t) / (s√15)) |
| Relative volume R | 20% | 100 T(r(5)/(s√5)) T(max(RVOL − 1, 0)) |
| Trend D | 15% | 50 [(RSI − 50)/50 + T((MACD − Signal)/(C s))] evaluated entirely at t−15 |

VWAP = Σ[V(H+L+C)/3] / ΣV from the open through t. The 15-minute volatility scale is fixed for comparability with momentum. RVOL divides the trailing five-minute volume sum by the median of valid five-minute sums ending at the same Eastern clock minute on strictly earlier sessions in the download. At least two prior windows and a positive denominator are required.

RSI uses ΔC, gain = max(ΔC,0), loss = max(−ΔC,0). Smooth each recursively with α = 1/14. RSI = 100 × smoothed gain / (smoothed gain + smoothed loss), or 50 when both vanish. Require 14 changes. MACD = EMA12(C) − EMA26(C). Signal = EMA9(MACD). EMA uses α = 2/(period+1). All smoothers start at the first valid input, update as α × input + (1−α) × previous and hide outputs until the full period is observed.

Momentum separates the last 1, preceding 4 and preceding 10 minutes. Trend uses the reading before that window and shares one weight across RSI and MACD. Volume contributes only for excess activity. These choices limit overlap. VWAP and directional volume still depend on price, so the components remain correlated.

**Score = 0.35 M + 0.30 W + 0.20 R + 0.15 D**. No missing component is reweighted. Bands use unrounded values.

| Band | Score |
|---|---|
| Strong Bull | ≥ 60 |
| Bullish | ≥ 20 and < 60 |
| Neutral | > −20 and < 20 |
| Bearish | > −60 and ≤ −20 |
| Strong Bear | ≤ −60 |

## Historical evaluation

For each scored minute t and each h in 5, 15 and 30 minutes, measure 100 × (C_(t+h)/C_t − 1). Forward prices are joined only after scoring. Exclude missing endpoints and overnight pairs. Interior gaps do not change the horizon. Each table reports observed bands, sample count, arithmetic mean, median and fraction with the predicted sign. Flat moves miss directional calls. Neutral has no direction. Positive returns always mean price rose.

Overlapping samples are dependent. The rolling history changes the available baseline as older sessions drop out. These close-to-close observations assume no execution delay and exclude spreads, costs and slippage. They do not estimate tradable profit. Weights and cutoffs remain provisional pending longer, independent out-of-sample testing across symbols and market conditions.

## Original project notes

Current repository: [daytrade101](https://github.com/4tf9fg462k-gi/daytrade101). The notes below retain the original working name.

### daytrade101
daytrade tracking
this is to record work process for future reference:
- 网页名称： Day Trade 101
- GitHub Repository： day-trade-101
- Python 主程序： day_trade_101.py
- Streamlit 目标网址： day-trade-101.streamlit.app（取决于域名是否可用）
- 核心功能： Intraday Bull/Bear Score
- 数据来源： Yahoo Finance / yfinance
- API Token： 不需要

- //////////////////////////////
- 可以。我们单独建立一个新项目，叫 **Intraday Bull/Bear Analyzer**，不改动原来的 Stock Analyzer。

新网页按照你的 Day Trading 需求设计：

### 1. 自动评分模型

| 指标 | 权重 | 数据来源 |
|---|---:|---|
| 5分钟、15分钟 Momentum | 35% | Yahoo Finance |
| Price vs. VWAP | 30% | 自动计算 |
| Relative Volume | 20% | 自动计算 |
| RSI + MACD | 15% | 自动计算 |
| **Total Score** | **100%** | **自动计算** |

### 2. 网页显示内容

你只需要输入股票代码，例如 NVDA，网页自动显示：

- Current Price
- Bull/Bear Score（-100 至 +100）
- 5分钟、15分钟价格变化
- VWAP、EMA9、EMA20
- Relative Volume
- RSI、MACD
- Put/Call Volume Ratio
- Put/Call Open Interest Ratio
- Implied Volatility
- Intraday Candlestick Chart
- 数据时间及延迟提示

### 3. 评分标准

| Score | Signal |
|---:|---|
| +65 ～ +100 | 🟢 Strong Bull |
| +30 ～ +64 | 🟢 Bullish |
| -29 ～ +29 | 🟡 Neutral |
| -64 ～ -30 | 🔴 Bearish |
| -100 ～ -65 | 🔴 Strong Bear |
第一个是涨跌速度,
第二是跟均价相比,
第三就是成交量
第四“趋势的劲头”:上涨或下跌的力度是在变强,还是在变弱。你也可以记成“方向有没有后劲”

### 4. 部署方式

使用你现有的账户：

**Codex → 新 GitHub Repository → Streamlit Cloud → 新网页地址**

新项目名称：`intraday-bull-bear`

我建议设置每60秒自动刷新，并记录 Bull/Bear Score 的变化趋势。对于你的交易方式，**分数正在上升还是下降，可能比单独一个分数更重要。**

需要注意：Yahoo Finance 的行情不保证严格实时，评分权重也暂时是经验设定，未经回测。因此第一版定位为短线辅助判断工具，不是经过验证的预测系统。
