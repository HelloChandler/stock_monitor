# gm_collector.py - 数据采集进程
# coding=utf-8
from gm.api import *
import json
import time
from datetime import datetime
import os

# 数据文件路径
DATA_DIR = 'stock_data'
REALTIME_FILE = os.path.join(DATA_DIR, 'realtime.json')
HISTORY_FILE = os.path.join(DATA_DIR, 'history.json')
STATUS_FILE = os.path.join(DATA_DIR, 'status.json')

# 确保目录存在
os.makedirs(DATA_DIR, exist_ok=True)

# 监控的股票
SYMBOLS = [
    'SHSE.600000',  # 浦发银行
    'SHSE.600519',  # 贵州茅台
    'SZSE.000001',  # 平安银行
    'SHSE.601318',  # 中国平安
]

STOCK_NAMES = {
    'SHSE.600000': '浦发银行',
    'SHSE.600519': '贵州茅台',
    'SZSE.000001': '平安银行',
    'SHSE.601318': '中国平安',
}

# 本地数据缓存
stocks_realtime = {}
stocks_history = {}

def safe_get(obj, attr, default=0):
    try:
        val = getattr(obj, attr, default)
        return val if val is not None else default
    except:
        return default

def safe_round(val, decimals=2):
    try:
        return round(float(val) if val else 0, decimals)
    except:
        return 0

def safe_int(val):
    try:
        return int(val) if val else 0
    except:
        return 0

def save_data():
    """保存数据到文件"""
    try:
        # 保存实时数据
        with open(REALTIME_FILE, 'w', encoding='utf-8') as f:
            json.dump(stocks_realtime, f, ensure_ascii=False, indent=2)

        # 保存历史数据
        with open(HISTORY_FILE, 'w', encoding='utf-8') as f:
            json.dump(stocks_history, f, ensure_ascii=False, indent=2)

        # 保存状态
        status = {
            'last_update': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'status': 'running',
            'stock_count': len(stocks_realtime)
        }
        with open(STATUS_FILE, 'w', encoding='utf-8') as f:
            json.dump(status, f, ensure_ascii=False, indent=2)

    except Exception as e:
        print(f"保存数据失败: {e}")

def init(context):
    print("=" * 80)
    print("数据采集器启动")
    print("=" * 80)

    # 订阅数据
    subscribe(symbols=','.join(SYMBOLS), frequency='60s', count=100)

    # 初始化历史数据
    for symbol in SYMBOLS:
        stocks_history[symbol] = []

    print("订阅成功，正在加载历史数据...")

    # 加载今日历史数据
    for symbol in SYMBOLS:
        try:
            data = context.data(
                symbol=symbol,
                frequency='60s',
                count=100,
                fields='open,high,low,close,volume,amount'
            )

            if data is not None and len(data) > 0:
                for idx in range(len(data)):
                    bar_data = {
                        'time': str(data.index[idx]),
                        'open': safe_round(data['open'].iloc[idx]),
                        'high': safe_round(data['high'].iloc[idx]),
                        'low': safe_round(data['low'].iloc[idx]),
                        'close': safe_round(data['close'].iloc[idx]),
                        'volume': safe_int(data['volume'].iloc[idx]),
                        'amount': safe_round(data['amount'].iloc[idx]),
                    }
                    stocks_history[symbol].append(bar_data)

                # 更新实时数据
                last = len(data) - 1
                close = float(data['close'].iloc[last])
                open_p = float(data['open'].iloc[0])
                change = close - open_p
                change_pct = (change / open_p * 100) if open_p > 0 else 0

                stocks_realtime[symbol] = {
                    'symbol': symbol,
                    'name': STOCK_NAMES.get(symbol, symbol),
                    'price': round(close, 2),
                    'open': round(open_p, 2),
                    'high': round(float(data['high'].max()), 2),
                    'low': round(float(data['low'].min()), 2),
                    'change': round(change, 2),
                    'change_pct': round(change_pct, 2),
                    'volume': int(data['volume'].sum()),
                    'amount': round(float(data['amount'].sum()), 2),
                    'time': str(data.index[last])
                }

                print(f"✓ {STOCK_NAMES.get(symbol)}: {len(data)}条数据, 最新价{close:.2f}")
        except Exception as e:
            print(f"✗ 加载{symbol}失败: {e}")

    # 首次保存
    save_data()
    print("✓ 历史数据加载完成")

def on_bar(context, bars):
    """处理K线数据"""
    for bar in bars:
        symbol = bar.symbol

        try:
            # 更新K线历史
            bar_data = {
                'time': str(safe_get(bar, 'bob', datetime.now())),
                'open': safe_round(safe_get(bar, 'open')),
                'high': safe_round(safe_get(bar, 'high')),
                'low': safe_round(safe_get(bar, 'low')),
                'close': safe_round(safe_get(bar, 'close')),
                'volume': safe_int(safe_get(bar, 'volume')),
                'amount': safe_round(safe_get(bar, 'amount')),
            }

            if symbol not in stocks_history:
                stocks_history[symbol] = []
            stocks_history[symbol].append(bar_data)
            if len(stocks_history[symbol]) > 100:
                stocks_history[symbol] = stocks_history[symbol][-100:]

            # 更新实时数据
            close = bar_data['close']
            open_p = bar_data['open']
            change = close - open_p
            change_pct = (change / open_p * 100) if open_p > 0 else 0

            stocks_realtime[symbol] = {
                'symbol': symbol,
                'name': STOCK_NAMES.get(symbol, symbol),
                'price': close,
                'open': open_p,
                'high': bar_data['high'],
                'low': bar_data['low'],
                'change': round(change, 2),
                'change_pct': round(change_pct, 2),
                'volume': bar_data['volume'],
                'amount': bar_data['amount'],
                'time': bar_data['time']
            }

            # 保存到文件
            save_data()

            print(f"[更新] {STOCK_NAMES.get(symbol)} {close:.2f} {change:+.2f}({change_pct:+.2f}%)")

        except Exception as e:
            print(f"处理K线失败: {e}")

if __name__ == '__main__':
    run(
        strategy_id='data_collector',
        filename='gm_collector.py',
        mode=MODE_LIVE,
        token='c05c30ac1741850d2adbb246f37af6b0cc3f1a18'
    )
