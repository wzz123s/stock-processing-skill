---
name: stock-processing-workflow
description: 完整的股票数据处理工作流，包含前复权计算、SMA均线、阶段分析、完整趋势阶段计算。仅当用户需要处理股票数据、分析趋势、计算way/way_s指标时调用。
---

# 股票数据处理工作流

专业的股票数据处理系统，实现完整趋势阶段分析和关键技术指标计算。

## 核心业务逻辑

### 1. 趋势信号定义
- **good信号**：下跌阶段结束的信号点（回调低点）
- **bad信号**：上涨阶段结束的信号点（反弹高点）
- **up走势**：good到bad之间的上涨走势
- **down走势**：bad到good之间的下跌走势

### 2. 完整趋势阶段定义（用户核心创新）

**完整下跌阶段** = good1→bad1（上涨段）的最高值 + bad1→good2（下跌段）的最低值
- 在good2点记录
- 趋势持续时间 = bad1到good2的最低价交易天数 - good1到bad1的最高价交易天数 + 1
- 趋势波动幅度 = (bad1到good2的最低价 / good1到bad1的最高价) - 1

**完整上涨阶段** = bad1→good2（下跌段）的最低值 + good2→bad2（上涨段）的最高值
- 在bad2点记录
- 趋势持续时间 = good2到bad2的最高价交易天数 - bad1到good2的最低价交易天数 + 1
- 趋势波动幅度 = (good2到bad2的最高价 / bad1到good2的最低价) - 1

### 3. 趋势信号指标

#### way指标（趋势持续计数）
- good当天：way = 1
- bad当天：way = -1
- up走势：way递增（+1, +2, +3...）
- down走势：way递减（-1, -2, -3...）

#### way_s指标（趋势延续强度）
- good当天：way_s = 1
- bad当天：way_s = -1
- up时：最低价 >= SMA_13 且 当天最高价 > 昨天最高价 → way_s +1，否则维持昨天值
- down时：最高价 <= SMA_13 且 当天最低价 < 昨天最低价 → way_s -1，否则维持昨天值

#### way_s_way = way_s / way（使用eps=1e-8避免除零）

#### vol_way指标（成交量趋势）
- up时：成交量 > 成交量均量线 → vol_way +1
- down时：成交量 > 成交量均量线 → vol_way -1
- good当天：vol_way = 1
- bad当天：vol_way = -1

## 核心函数

### 1. adjust_price(df)
前复权价格计算，保持近期价格不变调整历史价格。
```python
df['涨跌幅'] = df['收盘价'] / df['前收盘价'] - 1
df['复权因子'] = (1 + df['涨跌幅']).cumprod()
df['收盘价_复权'] = df['复权因子'] * (df.iloc[0]['收盘价'] / df.iloc[0]['复权因子'])
# 类似处理开盘价、最高价、最低价
```

### 2. cal_sma23(df)
计算SMA5、SMA13、SMA55简单移动平均线。
```python
df['SMA_5'] = df['adj_close'].rolling(window=5).mean()
df['SMA_13'] = df['adj_close'].rolling(window=13).mean()
df['SMA_55'] = df['adj_close'].rolling(window=55).mean()
```

### 3. way_grade(df)
计算way、way_s、way_s_way、vol_way、vol_way_s_way指标。
- 关键：基于前一日价格和SMA_13位置判断趋势是否延续
- good/bad当天way和way_s重置为1或-1
- 使用eps=1e-8避免除零问题

### 4. high_low_price_new3(df)
计算完整趋势阶段的最高价、最低价、趋势持续时间、趋势波动幅度。
- 在good2点记录完整下跌阶段信息
- 在bad2点记录完整上涨阶段信息
- 直接计算趋势持续时间和波动幅度

## 文件结构

```
e:\代码\trac_solo_code\try\
├── stock_test_50.py      # 处理50只股票的主脚本
├── test_5_stocks.py      # 测试5只股票的脚本
├── simple_process.py     # 单只股票简单处理脚本
```

## 数据路径
- 输入：F:\stock\stock_everyday\{code}.csv
- 输出：F:\stock_output\{code}.csv

## 输出列
```
ts_code, trade_date, adj_open, adj_high, adj_low, adj_close, vol, amount,
trade_days, SMA_5, SMA_13, SMA_55, 方向, vol_ma, way, way_s, way_s_way,
vol_way, vol_way_s_way, 上阶段最低价, 上阶段最高价, 趋势持续时间, 趋势波动幅度
```

## 使用示例

当用户要求"处理股票数据"、"计算趋势指标"、"分析完整趋势阶段"时：

1. 读取原始股票数据
2. 执行前复权价格计算
3. 计算SMA均线
4. 识别趋势信号（good/bad）
5. 计算way、way_s等指标
6. 计算完整趋势阶段的持续时间和波动幅度
7. 输出到CSV文件

## 验证案例

以000001.SZ为例验证：
- good1=19910503, bad1=19910524, good2=19911008
- 完整下跌阶段：最高1.899，最低0.351，持续70天，跌幅-82%
- 完整上涨阶段：最低0.351，最高2.422，持续46天，涨幅589%

## 关键设计理念

1. **组合思维**：将两个基础阶段（good→bad或bad→good）组合成完整趋势
2. **记录时机**：在趋势的终点（good2或bad2）记录完整的趋势信息
3. **参数联动**：趋势持续时间、波动幅度与具体的价格数据联动计算
