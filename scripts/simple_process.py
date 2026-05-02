import pandas as pd
import numpy as np
import os

def calc_sma(series, n, m=1):
    """计算加权移动平均 SMA(X, N, M)，前n-1行返回空值"""
    sma = pd.Series(index=series.index, dtype=float)
    sma.iloc[:n-1] = pd.NA
    if len(series) >= n:
        sma.iloc[n-1] = series.iloc[:n].mean()
        for i in range(n, len(series)):
            sma.iloc[i] = (m * series.iloc[i] + (n - m) * sma.iloc[i - 1]) / n
    return sma

def adjust_price(df):
    """计算前复权价格"""
    if 'pre_close' in df.columns:
        df = df.sort_values('trade_date').reset_index(drop=True)
        adj_factor = (df['close'] / df['pre_close']).cumprod()
        adj_factor = adj_factor / adj_factor.iloc[-1]
        df['adj_factor'] = adj_factor
        df['adj_open'] = df['open'] * adj_factor
        df['adj_high'] = df['high'] * adj_factor
        df['adj_low'] = df['low'] * adj_factor
        df['adj_close'] = df['close'] * adj_factor
    else:
        df['adj_open'] = df['open']
        df['adj_high'] = df['high']
        df['adj_low'] = df['low']
        df['adj_close'] = df['close']
    return df

def way_grade(data):
    """根据方向信号计算趋势等级指标"""
    y, x, z = 0, 0, 0
    eps = 1e-8
    prev_low = None
    prev_high = None
    direction = data['方向'].values
    sma13 = data['SMA_13'].values
    low_col = 'adj_low' if 'adj_low' in data.columns else 'low'
    high_col = 'adj_high' if 'adj_high' in data.columns else 'high'
    low = data[low_col].values
    high = data[high_col].values
    vol = data['vol'].values
    vol_ma = data['vol_ma'].values
    n = len(data)

    way_vals = np.zeros(n)
    way_s_vals = np.zeros(n)
    way_s_way_vals = np.zeros(n)
    vol_way_vals = np.zeros(n)
    vol_way_s_way_vals = np.zeros(n)

    for i in range(n):
        dir_i = direction[i]
        prev_dir = dir_i if i == 0 else direction[i-1]

        if dir_i == 'good':
            y = 1
            z = 1
            x = 1
            way_s_way = round(x / (y + eps), 2)
            vol_way_s_way = round(z / (y + eps), 2)
            prev_low = low[i]
            prev_high = high[i]
        elif dir_i == 'bad':
            y = -1
            z = -1
            x = -1
            way_s_way = round(x / (y + eps), 2)
            vol_way_s_way = round(z / (y + eps), 2)
            prev_low = low[i]
            prev_high = high[i]
        elif dir_i == 'up':
            y += 1
            if prev_low is not None:
                if low[i] >= sma13[i] and high[i] > prev_high:
                    x = x + 1
            prev_low = low[i]
            prev_high = high[i]
            if vol[i] > vol_ma[i]:
                z += 1
            way_s_way = round(x / (y + eps), 2)
            vol_way_s_way = round(z / (y + eps), 2)
        elif dir_i == 'down':
            if prev_dir == 'down':
                y -= 1
            if prev_low is not None:
                if high[i] <= sma13[i] and low[i] < prev_low:
                    x = x - 1
            prev_low = low[i]
            prev_high = high[i]
            if vol[i] > vol_ma[i]:
                z -= 1
            way_s_way = round(x / (y + eps), 2)
            vol_way_s_way = round(z / (y + eps), 2)
        else:
            way_s_way = 0.0
            vol_way_s_way = 0.0
            prev_low = low[i]
            prev_high = high[i]

        way_vals[i] = y
        way_s_vals[i] = x
        way_s_way_vals[i] = way_s_way
        vol_way_vals[i] = z
        vol_way_s_way_vals[i] = vol_way_s_way

    data['way'] = way_vals
    data['way_s'] = way_s_vals
    data['way_s_way'] = way_s_way_vals
    data['vol_way'] = vol_way_vals
    data['vol_way_s_way'] = vol_way_s_way_vals

def cal_sma23(df):
    """计算SMA均线及趋势方向"""
    df['trade_days'] = range(1, len(df) + 1)
    price_col = 'adj_close' if 'adj_close' in df.columns else 'close'
    
    for n in [5, 13, 55]:
        df[f'SMA_{n}'] = round(calc_sma(df[price_col], n), 3)
    
    df = df.dropna(subset=['SMA_13']).reset_index(drop=True)
    df['trade_days'] = range(1, len(df) + 1)
    
    sma5_gt_sma13 = df['SMA_5'] > df['SMA_13']
    sma5_gt_sma13_prev = sma5_gt_sma13.shift(1).fillna(False)
    
    conditions = [
        sma5_gt_sma13 & ~sma5_gt_sma13_prev,
        ~sma5_gt_sma13 & sma5_gt_sma13_prev,
        sma5_gt_sma13 & sma5_gt_sma13_prev,
        ~sma5_gt_sma13 & ~sma5_gt_sma13_prev
    ]
    choices = ['good', 'bad', 'up', 'down']
    df['方向'] = np.select(conditions, choices, default=None)
    
    df['vol_ma'] = round(df['vol'].rolling(120, min_periods=1).mean(), 2)
    
    way_grade(df)
    df.reset_index(drop=True, inplace=True)
    return df

def high_low_price_new3(df):
    """计算股票阶段高低点及趋势指标

    逻辑说明：
    - 完整下跌阶段 = good1到bad1的最高值 + bad1到good2的最低值，在good2点记录
    - 完整上涨阶段 = bad1到good2的最低值 + good2到bad2的最高值，在bad2点记录

    完整下跌阶段记录在good2点：
    - 上阶段最高价 = good1到bad1的最高值
    - 上阶段最低价 = bad1到good2的最低价
    - 趋势持续时间 = bad1到good2的最低价的trade_days - good1到bad1的最高价的trade_days + 1
    - 趋势波动幅度 = (bad1到good2的最低价 / good1到bad1的最高价) - 1

    完整上涨阶段记录在bad2点：
    - 上阶段最高价 = good2到bad2的最高价
    - 上阶段最低价 = bad1到good2的最低价
    - 趋势持续时间 = good2到bad2的最高价的trade_days - bad1到good2的最低价的trade_days + 1
    - 趋势波动幅度 = (good2到bad2的最高价 / bad1到good2的最低价) - 1
    """
    col = [
        'trade_date', '上阶段最高价', '上阶段最低价',
        '趋势持续时间', '趋势波动幅度'
    ]

    high_col = 'adj_high' if 'adj_high' in df.columns else 'high'
    low_col = 'adj_low' if 'adj_low' in df.columns else 'low'

    direction_list = df['方向'].tolist()
    if 'good' not in direction_list or 'bad' not in direction_list:
        df[col] = pd.NA
        return df

    good_times = df.loc[df['方向'] == 'good', 'trade_date'].reset_index(drop=True)
    bad_times = df.loc[df['方向'] == 'bad', 'trade_date'].reset_index(drop=True)

    if len(good_times) < 2 or len(bad_times) < 2:
        df[col] = pd.NA
        return df

    first_signal_date = min(good_times.iloc[0], bad_times.iloc[0])
    is_first_good = (good_times.iloc[0] == first_signal_date)

    df = df.set_index('trade_date', drop=False).sort_index()

    def get_phase_info(start_date, end_date, get_high=True, get_low=True):
        """获取阶段内的最高价或最低价信息"""
        phase_data = df.loc[start_date:end_date].copy()
        if len(phase_data) == 0:
            return None, None

        if get_high:
            high_max = phase_data[high_col].max()
            high_max_idx = phase_data[phase_data[high_col] == high_max].index[-1]
            return high_max, phase_data.loc[high_max_idx, 'trade_days']
        elif get_low:
            low_min = phase_data[low_col].min()
            low_min_idx = phase_data[phase_data[low_col] == low_min].index[-1]
            return low_min, phase_data.loc[low_min_idx, 'trade_days']

    data_list = []

    if is_first_good:
        n = min(len(good_times) - 1, len(bad_times))
        for i in range(n):
            phase1_start, phase1_end = good_times.iloc[i], bad_times.iloc[i]
            phase2_start, phase2_end = bad_times.iloc[i], good_times.iloc[i + 1]

            high1, high1_td = get_phase_info(phase1_start, phase1_end, get_high=True, get_low=False)
            low2, low2_td = get_phase_info(phase2_start, phase2_end, get_high=False, get_low=True)

            if high1 is not None and low2 is not None:
                duration = low2_td - high1_td + 1
                ratio = (low2 / high1) - 1
                data_list.append({
                    'trade_date': phase2_end,
                    'trend_type': '下跌',
                    '上阶段最高价': high1,
                    '上阶段最低价': low2,
                    '趋势持续时间': duration,
                    '趋势波动幅度': ratio,
                })

        n_up = min(len(good_times) - 1, len(bad_times) - 1)
        for i in range(n_up):
            phase2_start, phase2_end = bad_times.iloc[i], good_times.iloc[i + 1]
            phase3_start, phase3_end = good_times.iloc[i + 1], bad_times.iloc[i + 1]

            low2, low2_td = get_phase_info(phase2_start, phase2_end, get_high=False, get_low=True)
            high3, high3_td = get_phase_info(phase3_start, phase3_end, get_high=True, get_low=False)

            if low2 is not None and high3 is not None:
                duration = high3_td - low2_td + 1
                ratio = (high3 / low2) - 1
                data_list.append({
                    'trade_date': phase3_end,
                    'trend_type': '上涨',
                    '上阶段最高价': high3,
                    '上阶段最低价': low2,
                    '趋势持续时间': duration,
                    '趋势波动幅度': ratio,
                })
    else:
        n = min(len(good_times), len(bad_times) - 1)
        for i in range(n):
            phase1_start, phase1_end = bad_times.iloc[i], good_times.iloc[i]
            phase2_start, phase2_end = good_times.iloc[i], bad_times.iloc[i + 1]

            low1, low1_td = get_phase_info(phase1_start, phase1_end, get_high=False, get_low=True)
            high2, high2_td = get_phase_info(phase2_start, phase2_end, get_high=True, get_low=False)

            if low1 is not None and high2 is not None:
                duration = high2_td - low1_td + 1
                ratio = (high2 / low1) - 1
                data_list.append({
                    'trade_date': phase2_end,
                    'trend_type': '上涨',
                    '上阶段最高价': high2,
                    '上阶段最低价': low1,
                    '趋势持续时间': duration,
                    '趋势波动幅度': ratio,
                })

        n_down = min(len(good_times) - 1, len(bad_times) - 1)
        for i in range(n_down):
            phase2_start, phase2_end = good_times.iloc[i], bad_times.iloc[i + 1]
            phase3_start, phase3_end = bad_times.iloc[i + 1], good_times.iloc[i + 1]

            high2, high2_td = get_phase_info(phase2_start, phase2_end, get_high=True, get_low=False)
            low3, low3_td = get_phase_info(phase3_start, phase3_end, get_high=False, get_low=True)

            if high2 is not None and low3 is not None:
                duration = low3_td - high2_td + 1
                ratio = (low3 / high2) - 1
                data_list.append({
                    'trade_date': phase3_end,
                    'trend_type': '下跌',
                    '上阶段最高价': high2,
                    '上阶段最低价': low3,
                    '趋势持续时间': duration,
                    '趋势波动幅度': ratio,
                })

    if not data_list:
        df[col] = pd.NA
        df = df.reset_index(drop=True)
        return df

    data_list = pd.DataFrame(data_list)
    data_list = data_list.sort_values('trade_date').reset_index(drop=True)

    df = df.reset_index(drop=True)
    data_list = data_list[col]
    df = pd.merge(df, data_list, on='trade_date', how='left')

    for c in col:
        if c in df.columns:
            df[c] = df[c].ffill()

    df = df.drop_duplicates(subset=['trade_date'], keep='last').reset_index(drop=True)
    return df

# 主程序
data_dir = r'F:\stock\stock_everyday'
output_dir = r'F:\stock_output'
code = '000001'

print(f"处理股票: {code}")

file_path = os.path.join(data_dir, f'{code}.csv')
df = pd.read_csv(file_path)
df.columns = [col.replace('\ufeff', '') for col in df.columns]

print(f"原始行数: {len(df)}")

df = adjust_price(df)
df = cal_sma23(df)
df = high_low_price_new3(df)

print(f"处理后行数: {len(df)}")

df = df[['ts_code', 'trade_date', 'adj_open', 'adj_high', 'adj_low', 'adj_close', 'vol',
         'amount', 'trade_days', 'SMA_5', 'SMA_13', 'SMA_55', '方向', 'vol_ma', 'way',
         'way_s', 'way_s_way', 'vol_way', 'vol_way_s_way', '上阶段最低价', '上阶段最高价',
         '趋势持续时间', '趋势波动幅度']]

for col in ['adj_open', 'adj_high', 'adj_low', 'adj_close', 'SMA_5', 'SMA_13']:
    if col in df.columns:
        df[col] = df[col].round(3)

for col in ['vol_ma', 'way', 'way_s', 'way_s_way', 'vol_way', 'vol_way_s_way',
            '趋势持续时间', '趋势波动幅度']:
    if col in df.columns:
        df[col] = df[col].round(2)

output_path = os.path.join(output_dir, f'{code}.csv')
df.to_csv(output_path, index=False, encoding='utf-8-sig')

print(f"\n保存成功: {output_path}")
print(f"\n前20行验证:")
print(df[['trade_date', '方向', 'way', 'way_s', 'way_s_way', 'vol_way', 'vol_way_s_way']].head(20))