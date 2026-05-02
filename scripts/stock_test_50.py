import pandas as pd
import numpy as np
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import partial


def adjust_price(df):
    """计算前复权价格 - 保持最新价格不变，向前调整历史价格"""
    df = df.sort_values('trade_date').reset_index(drop=True)
    
    if 'adj_factor' in df.columns:
        df['adj_factor'] = df['adj_factor'].fillna(1)
        df['adj_open'] = df['open'] * df['adj_factor']
        df['adj_high'] = df['high'] * df['adj_factor']
        df['adj_low'] = df['low'] * df['adj_factor']
        df['adj_close'] = df['close'] * df['adj_factor']
    elif 'pre_close' in df.columns:
        # 用用户原始代码逻辑
        df['涨跌幅'] = df['close'] / df['pre_close'] - 1
        df['复权因子'] = (1 + df['涨跌幅']).cumprod()
        df['收盘价_复权'] = df['复权因子'] * (df.iloc[0]['close'] / df.iloc[0]['复权因子'])
        df['开盘价_复权'] = df['open'] / df['close'] * df['收盘价_复权']
        df['最高价_复权'] = df['high'] / df['close'] * df['收盘价_复权']
        df['最低价_复权'] = df['low'] / df['close'] * df['收盘价_复权']
        
        # 现在是后复权，转换为前复权：缩放使得最后一天等于原始close
        last_orig_close = df['close'].iloc[-1]
        last_hf_close = df['收盘价_复权'].iloc[-1]
        ratio = last_orig_close / last_hf_close
        
        df['adj_close'] = df['收盘价_复权'] * ratio
        df['adj_open'] = df['开盘价_复权'] * ratio
        df['adj_high'] = df['最高价_复权'] * ratio
        df['adj_low'] = df['最低价_复权'] * ratio
        
        # 清理临时列
        df = df.drop(columns=['涨跌幅', '复权因子', '收盘价_复权', '开盘价_复权', '最高价_复权', '最低价_复权'], errors='ignore')
    else:
        df['adj_open'] = df['open']
        df['adj_high'] = df['high']
        df['adj_low'] = df['low']
        df['adj_close'] = df['close']
    
    return df


def calc_sma(series, n, m=1):
    """计算加权移动平均 SMA(X, N, M)，前n-1行返回空值"""
    sma = pd.Series(index=series.index, dtype=float)
    sma.iloc[:n-1] = pd.NA
    if len(series) >= n:
        sma.iloc[n-1] = series.iloc[:n].mean()
        for i in range(n, len(series)):
            sma.iloc[i] = (m * series.iloc[i] + (n - m) * sma.iloc[i - 1]) / n
    return sma


def cal_sma23(_df):
    """计算SMA均线及趋势方向（使用前复权价格，保持原始空值）"""
    _df['trade_days'] = range(1, len(_df) + 1)

    price_col = 'adj_close' if 'adj_close' in _df.columns else 'close'
    
    for n in [5, 13, 55]:
        _df[f'SMA_{n}'] = round(calc_sma(_df[price_col], n), 3)

    _df = _df.dropna(subset=['SMA_13']).reset_index(drop=True)
    _df['trade_days'] = range(1, len(_df) + 1)

    sma5_gt_sma13 = _df['SMA_5'] > _df['SMA_13']
    sma5_gt_sma13_prev = sma5_gt_sma13.shift(1).fillna(False)

    conditions = [
        sma5_gt_sma13 & ~sma5_gt_sma13_prev,
        ~sma5_gt_sma13 & sma5_gt_sma13_prev,
        sma5_gt_sma13 & sma5_gt_sma13_prev,
        ~sma5_gt_sma13 & ~sma5_gt_sma13_prev
    ]
    choices = ['good', 'bad', 'up', 'down']
    _df['方向'] = np.select(conditions, choices, default=None)

    _df['vol_ma'] = round(_df['vol'].rolling(120, min_periods=1).mean(), 2)

    way_grade(_df)
    _df.reset_index(drop=True, inplace=True)
    return _df


def way_grade(data):
    """
    根据方向信号计算趋势等级指标

    参数:
        data: pandas.DataFrame, 包含'方向', '最低价', '最高价', 'SMA_13', 'vol', '成交量均线'列

    更新的列:
        way: 趋势持续计数 (up时递增, down时递减)
        way_s: 强势信号计数
        way_s_way: way_s / way 的比值
        vol_way: 量能信号计数
        vol_way_s_way: vol_way / way 的比值
    """
    # 初始化累计变量
    y, x, z = 0, 0, 0
    eps = 1e-8  # 避免除零
    
    # 记录前一个值（从good/bad开始）
    prev_low = None
    prev_high = None

    # 预计算条件
    direction = data['方向'].values
    sma13 = data['SMA_13'].values
    low_col = 'adj_low' if 'adj_low' in data.columns else 'low'
    high_col = 'adj_high' if 'adj_high' in data.columns else 'high'
    low = data[low_col].values
    high = data[high_col].values
    vol = data['vol'].values
    vol_ma = data['vol_ma'].values

    # 获取索引数组
    n = len(data)

    # 使用列表存储结果，最后一次性赋值（比逐行loc高效）
    way_vals = np.zeros(n)
    way_s_vals = np.zeros(n)
    way_s_way_vals = np.zeros(n)
    vol_way_vals = np.zeros(n)
    vol_way_s_way_vals = np.zeros(n)

    for i in range(n):
        dir_i = direction[i]
        
        # 记录前一个方向（用于判断是否从good/bad转换到down）
        prev_dir = dir_i if i == 0 else direction[i-1]

        if dir_i == 'good':
            y = 1  # good时way=1
            z = 1
            x = 1
            way_s_way = round(x / (y + eps), 2)
            vol_way_s_way = round(z / (y + eps), 2)
            prev_low = low[i]
            prev_high = high[i]
        elif dir_i == 'bad':
            y = -1  # bad时way=-1
            z = -1  # bad时vol_way=-1
            x = -1  # bad时way_s=-1
            way_s_way = round(x / (y + eps), 2)
            vol_way_s_way = round(z / (y + eps), 2)
            prev_low = low[i]
            prev_high = high[i]

        elif dir_i == 'up':
            y += 1
            
            # 计算way_s: 最低价 >= SMA_13 且 当天最高价 > 前一天最高价 → 在昨天基础上+1，否则维持昨天值
            if prev_low is not None:  # 有前一个值（从good/bad开始）
                if low[i] >= sma13[i] and high[i] > prev_high:
                    x = x + 1
            # 更新前一个值
            prev_low = low[i]
            prev_high = high[i]
            
            # 计算vol_way: 成交量 > 成交量均量线 → 在昨天基础上+1，否则维持昨天值
            if vol[i] > vol_ma[i]:
                z += 1

            # 计算比值（避免除零）
            way_s_way = round(x / (y + eps), 2)
            vol_way_s_way = round(z / (y + eps), 2)

        elif dir_i == 'down':
            # 如果从good/bad转换到down，不递减，保持原值；只有从down才递减
            if prev_dir == 'down':
                y -= 1
            # 计算way_s：最高价 <= SMA_13 且 当天最低价 < 前一天最低价 → 在昨天基础上-1，否则维持昨天值
            if prev_low is not None:  # 有前一个值（从good/bad开始）
                if high[i] <= sma13[i] and low[i] < prev_low:
                    x = x - 1
            # 更新前一个值
            prev_low = low[i]
            prev_high = high[i]
            
            # 计算vol_way: 成交量 > 成交量均量线 → 在昨天基础上-1，否则维持昨天值
            if vol[i] > vol_ma[i]:
                z -= 1

            # 计算比值（避免除零）
            way_s_way = round(x / (y + eps), 2)
            vol_way_s_way = round(z / (y + eps), 2)

        else:
            # 未知方向，保持原值
            way_s_way = 0.0
            vol_way_s_way = 0.0
            # 更新前一个值
            prev_low = low[i]
            prev_high = high[i]

        # 存储结果
        way_vals[i] = y
        way_s_vals[i] = x
        way_s_way_vals[i] = way_s_way
        vol_way_vals[i] = z
        vol_way_s_way_vals[i] = vol_way_s_way

    # 一次性赋值回DataFrame（高效）
    data['way'] = way_vals
    data['way_s'] = way_s_vals
    data['way_s_way'] = way_s_way_vals
    data['vol_way'] = vol_way_vals
    data['vol_way_s_way'] = vol_way_s_way_vals


def high_low_price_new3(df):
    """计算股票阶段高低点及趋势指标

    逻辑说明：
    - 完整下跌阶段 = good1到bad1的最高值 + bad1到good2的最低值，在good2点记录
    - 完整上涨阶段 = bad1到good2的最低值 + good2到bad2的最高值，在bad2点记录

    完整下跌阶段记录在good2点：
    - 上阶段最高价 = good1到bad1的最高值
    - 上阶段最低价 = bad1到good2的最低值
    - 趋势持续时间 = bad1到good2的最低值的trade_days - good1到bad1的最高值的trade_days + 1
    - 趋势波动幅度 = (bad1到good2的最低值 / good1到bad1的最高值) - 1

    完整上涨阶段记录在bad2点：
    - 上阶段最高价 = good2到bad2的最高值
    - 上阶段最低价 = bad1到good2的最低值
    - 趋势持续时间 = good2到bad2的最高值的trade_days - bad1到good2的最低值的trade_days + 1
    - 趋势波动幅度 = (good2到bad2的最高值 / bad1到good2的最低值) - 1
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


def process_single_stock_full(code, data_dir, output_dir):
    """对单只股票执行完整的处理流程"""
    try:
        file_path = os.path.join(data_dir, f'{code}.csv')
        if not os.path.exists(file_path):
            return code, '文件不存在', None, None, None

        df = pd.read_csv(file_path)
        df.columns = [col.replace('\ufeff', '') for col in df.columns]

        if len(df) < 100:
            return code, '数据不足', None, None, None

        required_cols = ['trade_date', 'open', 'high', 'low', 'close', 'vol']
        if not all(col in df.columns for col in required_cols):
            return code, '缺少必要列', None, None, None

        df = adjust_price(df)
        
        if 'adj_close' not in df.columns:
            return code, '无复权数据', None, None, None

        df = cal_sma23(df)
        df = high_low_price_new3(df)

        df = df[['ts_code', 'trade_date', 'adj_open', 'adj_high', 'adj_low', 'adj_close', 'vol',
                 'amount', 'trade_days', 'SMA_5', 'SMA_13', 'SMA_55', '方向', 'vol_ma', 'way',
                 'way_s', 'way_s_way', 'vol_way', 'vol_way_s_way', '上阶段最低价', '上阶段最高价',
                 '趋势持续时间', '趋势波动幅度']]

        for col in ['adj_open', 'adj_high', 'adj_low', 'adj_close', 'SMA_5', 'SMA_13',
                    '上阶段最低价', '上阶段最高价']:
            if col in df.columns:
                df[col] = df[col].round(3)

        for col in ['vol_ma', 'way', 'way_s', 'way_s_way', 'vol_way', 'vol_way_s_way',
                    '趋势持续时间', '趋势波动幅度']:
            if col in df.columns:
                df[col] = df[col].round(2)

        output_path = os.path.join(output_dir, f'{code}.csv')
        df.to_csv(output_path, index=False, encoding='utf-8-sig')

        start_date = df['trade_date'].iloc[0]
        end_date = df['trade_date'].iloc[-1]
        duration = len(df)

        return code, '成功', start_date, end_date, duration

    except Exception as e:
        return code, f'失败: {str(e)}', None, None, None


def batch_process_full_parallel(data_dir, output_dir, codes, max_workers=4):
    """并行执行完整处理流程"""
    results = {'成功': [], '数据不足': [], '失败': []}
    duration_list = []

    process_func = partial(process_single_stock_full, data_dir=data_dir, output_dir=output_dir)

    print(f"开始并行完整处理 {len(codes)} 只股票，使用 {max_workers} 个进程...")

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        future_to_code = {executor.submit(process_func, code): code for code in codes}

        for future in as_completed(future_to_code):
            code = future_to_code[future]
            try:
                result_code, result_msg, start_date, end_date, duration = future.result()
                if result_msg == '成功':
                    results['成功'].append(result_code)
                    duration_list.append({
                        'ts_code': result_code,
                        'start_date': start_date,
                        'end_date': end_date,
                        'duration_days': duration
                    })
                else:
                    results[result_msg].append(result_code)
                    if result_msg != '数据不足':
                        print(f"[WARN] {result_code}: {result_msg}")
            except Exception as e:
                print(f"[FAIL] {code}: 异常 - {str(e)}")
                results['失败'].append(code)

    print(f"\n完成！成功: {len(results['成功'])}, 数据不足: {len(results['数据不足'])}, 失败: {len(results['失败'])}")

    if duration_list:
        duration_df = pd.DataFrame(duration_list)
        duration_df = duration_df.sort_values('duration_days', ascending=False)
        print(f"\n=== 存续时间统计 ===")
        print(f"平均存续天数: {duration_df['duration_days'].mean():.1f}天")
        print(f"最短存续天数: {duration_df['duration_days'].min()}天 ({duration_df.iloc[-1]['ts_code']})")
        print(f"最长存续天数: {duration_df['duration_days'].max()}天 ({duration_df.iloc[0]['ts_code']})")
        print(f"\n存续时间最短的10只股票:")
        print(duration_df.tail(10).to_string(index=False))
        duration_output_path = os.path.join(output_dir, 'duration_summary.csv')
        duration_df.to_csv(duration_output_path, index=False, encoding='utf-8-sig')
        print(f"\n存续时间汇总已保存到: {duration_output_path}")

    return results


if __name__ == '__main__':
    data_dir = r'F:\stock\stock_everyday'
    output_dir = r'F:\stock_output'
    codes = [f.replace('.csv', '') for f in os.listdir(data_dir) if f.endswith('.csv')]

    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        print(f"创建目录: {output_dir}")

    print(f"从 {data_dir} 读取到 {len(codes)} 只股票")

    start_time = time.time()
    batch_process_full_parallel(data_dir, output_dir, codes, max_workers=4)
    end_time = time.time()
    elapsed_time = end_time - start_time

    hours = int(elapsed_time // 3600)
    minutes = int((elapsed_time % 3600) // 60)
    seconds = int(elapsed_time % 60)
    print(f"\n脚本运行总时间: {hours}小时 {minutes}分钟 {seconds}秒 ({elapsed_time:.1f}秒)")