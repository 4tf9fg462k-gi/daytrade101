# daytrade101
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
