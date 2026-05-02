# 股票数据处理完整趋势阶段分析 - 参考文档

## 1. 趋势信号定义详解

### good信号
- 定义：下跌阶段结束的信号点（回调低点）
- 识别条件：当日收盘价在SMA_13上方，且SMA_5从下方穿越SMA_13
- way值：good当天设为1
- way_s值：good当天设为1

### bad信号
- 定义：上涨阶段结束的信号点（反弹高点）
- 识别条件：当日收盘价在SMA_13下方，且SMA_5从上方穿越SMA_13
- way值：bad当天设为-1
- way_s值：bad当天设为-1

## 2. 完整趋势阶段详解

### 基础阶段
- **up阶段（good→bad）**：从good信号到bad信号的上涨走势
- **down阶段（bad→good）**：从bad信号到good信号的下跌走势

### 完整趋势阶段的组合逻辑

#### 完整下跌阶段
```
good1 → bad1（上涨段）
bad1 → good2（下跌段）

组合成完整下跌阶段：
- 起点：good1到bad1的最高价
- 终点：bad1到good2的最低价
- 记录时机：good2点
```

#### 完整上涨阶段
```
bad1 → good2（下跌段）
good2 → bad2（上涨段）

组合成完整上涨阶段：
- 起点：bad1到good2的最低价
- 终点：good2到bad2的最高价
- 记录时机：bad2点
```

## 3. 指标计算公式

### way指标
```
if 方向 == 'good':
    way = 1
elif 方向 == 'bad':
    way = -1
elif 方向 == 'up':
    way = 上一天way + 1
elif 方向 == 'down':
    way = 上一天way - 1
```

### way_s指标
```
if 方向 == 'good':
    way_s = 1
elif 方向 == 'bad':
    way_s = -1
elif 方向 == 'up':
    if 当日最低价 >= SMA_13 and 当日最高价 > 昨日最高价:
        way_s = way_s + 1
    else:
        way_s = 维持昨日值
elif 方向 == 'down':
    if 当日最高价 <= SMA_13 and 当日最低价 < 昨日最低价:
        way_s = way_s - 1
    else:
        way_s = 维持昨日值
```

### 趋势持续时间
```
完整下跌阶段：
duration = (bad1到good2最低价交易天数) - (good1到bad1最高价交易天数) + 1

完整上涨阶段：
duration = (good2到bad2最高价交易天数) - (bad1到good2最低价交易天数) + 1
```

### 趋势波动幅度
```
完整下跌阶段：
amplitude = (bad1到good2最低价 / good1到bad1最高价) - 1

完整上涨阶段：
amplitude = (good2到bad2最高价 / bad1到good2最低价) - 1
```

## 4. 验证数据

### 000001.SZ验证
- good1 = 19910503, bad1 = 19910524, good2 = 19911008
- 完整下跌阶段：最高1.899(19910503)，最低0.351(19910906)，持续70天，幅度-82%

### 000001.SZ上涨验证
- good2 = 19911008, bad2 = 19911202
- 完整上涨阶段：最低0.351，最高2.422(19911114)，持续46天，幅度589%
