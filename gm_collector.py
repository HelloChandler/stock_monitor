# gm_collector.py - 修复版
# coding=utf-8
from gm.api import *
import json
import time
from datetime import datetime
from flask import Flask, render_template, jsonify
from flask_socketio import SocketIO, emit
from threading import Thread
import traceback

# 创建Flask应用
app = Flask(__name__)
app.config['SECRET_KEY'] = 'your_secret_key'
socketio = SocketIO(app, cors_allowed_origins="*")

# 全局数据存储
stocks_realtime = {}
stocks_history = {}
system_status = {
    'status': 'initializing',
    'last_update': None,
    'message': '系统初始化中...',
    'error_count': 0
}

# 监控的股票列表
SYMBOLS = [
    'SHSE.600000',  # 浦发银行
    'SHSE.600519',  # 贵州茅台
    'SZSE.000001',  # 平安银行
    'SHSE.601318',  # 中国平安
]

# 股票名称映射
STOCK_NAMES = {
    'SHSE.600000': '浦发银行',
    'SHSE.600519': '贵州茅台',
    'SZSE.000001': '平安银行',
    'SHSE.601318': '中国平安',
}


def safe_get_value(obj, attr, default=0):
    """安全获取属性值"""
    try:
        value = getattr(obj, attr, default)
        return value if value is not None else default
    except:
        return default


def safe_round(value, decimals=2):
    """安全的四舍五入"""
    try:
        if value is None:
            return 0
        return round(float(value), decimals)
    except:
        return 0


def safe_int(value):
    """安全的整数转换"""
    try:
        if value is None:
            return 0
        return int(value)
    except:
        return 0


def init(context):
    """掘金策略初始化"""
    print("=" * 80)
    print(" " * 25 + "掘金数据采集器启动")
    print("=" * 80)
    print(f"监控股票: {SYMBOLS}")
    print("=" * 80)

    try:
        # 收盘后或测试时使用分钟线，数据更稳定
        # subscribe(symbols=','.join(SYMBOLS), frequency='tick')  # Tick数据（交易时间）
        subscribe(symbols=','.join(SYMBOLS), frequency='60s', count=100)  # 1分钟线（推荐）

        print("✓ 已订阅1分钟K线数据")
        print("提示: 如果在交易时间需要更实时的数据，可以改用 frequency='tick'")

        # 初始化历史数据存储
        for symbol in SYMBOLS:
            stocks_history[symbol] = []

        # 主动获取今日历史数据（重要！）
        print("\n正在获取今日历史数据...")
        load_today_data(context)

        system_status['status'] = 'running'
        system_status['message'] = '数据采集运行中'
        print("✓ 初始化完成，等待实时数据...")

    except Exception as e:
        print(f"✗ 初始化失败: {e}")
        print(traceback.format_exc())
        system_status['status'] = 'error'
        system_status['message'] = f'初始化失败: {str(e)}'


def load_today_data(context):
    """加载今日历史数据"""
    try:
        from datetime import date
        today = date.today().strftime('%Y-%m-%d')

        for symbol in SYMBOLS:
            try:
                # 获取今日分钟数据
                data = context.data(
                    symbol=symbol,
                    frequency='60s',
                    count=100,
                    fields='open,high,low,close,volume,amount'
                )

                if data is not None and len(data) > 0:
                    # 转换为我们的格式
                    for idx in range(len(data)):
                        bar_data = {
                            'time': str(data.index[idx]),
                            'open': safe_round(data['open'].iloc[idx], 2),
                            'high': safe_round(data['high'].iloc[idx], 2),
                            'low': safe_round(data['low'].iloc[idx], 2),
                            'close': safe_round(data['close'].iloc[idx], 2),
                            'volume': safe_int(data['volume'].iloc[idx]),
                            'amount': safe_round(data['amount'].iloc[idx], 2),
                            'change_pct': 0
                        }
                        stocks_history[symbol].append(bar_data)

                    # 使用最新的K线数据更新实时卡片
                    if len(data) > 0:
                        last_idx = len(data) - 1
                        first_idx = 0

                        close_price = data['close'].iloc[last_idx]
                        open_price = data['open'].iloc[first_idx]
                        high_price = data['high'].max()
                        low_price = data['low'].min()

                        if open_price > 0:
                            change_amount = close_price - open_price
                            change_pct = (change_amount / open_price) * 100
                        else:
                            change_amount = 0
                            change_pct = 0

                        stock_data = {
                            'symbol': symbol,
                            'name': STOCK_NAMES.get(symbol, symbol),
                            'price': safe_round(close_price, 2),
                            'open': safe_round(open_price, 2),
                            'high': safe_round(high_price, 2),
                            'low': safe_round(low_price, 2),
                            'pre_close': safe_round(open_price, 2),
                            'change': safe_round(change_amount, 2),
                            'change_pct': safe_round(change_pct, 2),
                            'volume': safe_int(data['volume'].sum()),
                            'amount': safe_round(data['amount'].sum(), 2),
                            'bid_price': 0,
                            'ask_price': 0,
                            'bid_volume': 0,
                            'ask_volume': 0,
                            'time': str(data.index[last_idx]),
                            'timestamp': time.time()
                        }

                        stocks_realtime[symbol] = stock_data

                        # 推送到前端
                        try:
                            socketio.emit('stock_update', stock_data, namespace='/stock')
                        except:
                            pass

                        print(f"✓ {STOCK_NAMES.get(symbol, symbol)}: 加载了 {len(data)} 条数据, "
                              f"最新价 {close_price:.2f}, 涨跌 {change_amount:+.2f}({change_pct:+.2f}%)")
                else:
                    print(f"✗ {STOCK_NAMES.get(symbol, symbol)}: 没有数据")

            except Exception as e:
                print(f"✗ 加载 {symbol} 数据失败: {e}")

        system_status['last_update'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        print(f"\n✓ 历史数据加载完成")

    except Exception as e:
        print(f"✗ 加载历史数据失败: {e}")
        print(traceback.format_exc())


def on_tick(context, tick):
    """处理实时tick数据"""
    try:
        symbol = tick.symbol

        # 安全获取昨收价
        pre_close = safe_get_value(tick, 'pre_close', 0)
        last_price = safe_get_value(tick, 'last_price', 0)

        # 计算涨跌幅
        if pre_close > 0 and last_price > 0:
            change_amount = last_price - pre_close
            change_pct = (change_amount / pre_close) * 100
        else:
            change_amount = 0
            change_pct = 0

        # 安全获取买卖盘数据
        bid_p = getattr(tick, 'bid_p', [])
        ask_p = getattr(tick, 'ask_p', [])
        bid_v = getattr(tick, 'bid_v', [])
        ask_v = getattr(tick, 'ask_v', [])

        # 构建实时数据
        stock_data = {
            'symbol': symbol,
            'name': STOCK_NAMES.get(symbol, symbol),
            'price': safe_round(last_price, 2),
            'open': safe_round(safe_get_value(tick, 'open', 0), 2),
            'high': safe_round(safe_get_value(tick, 'high', 0), 2),
            'low': safe_round(safe_get_value(tick, 'low', 0), 2),
            'pre_close': safe_round(pre_close, 2),
            'change': safe_round(change_amount, 2),
            'change_pct': safe_round(change_pct, 2),
            'volume': safe_int(safe_get_value(tick, 'cum_volume', 0)),
            'amount': safe_round(safe_get_value(tick, 'cum_amount', 0), 2),
            'bid_price': safe_round(bid_p[0] if bid_p else 0, 2),
            'ask_price': safe_round(ask_p[0] if ask_p else 0, 2),
            'bid_volume': safe_int(bid_v[0] if bid_v else 0),
            'ask_volume': safe_int(ask_v[0] if ask_v else 0),
            'time': str(safe_get_value(tick, 'created_at', datetime.now())),
            'timestamp': time.time()
        }

        # 更新全局数据
        stocks_realtime[symbol] = stock_data
        system_status['last_update'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        system_status['error_count'] = 0  # 重置错误计数

        # 通过WebSocket推送到前端
        try:
            socketio.emit('stock_update', stock_data, namespace='/stock')
        except Exception as e:
            print(f"WebSocket推送失败: {e}")

        # 打印到控制台（简化输出）
        print(f"[{stock_data['time'][:19]}] {stock_data['name']:<8} "
              f"价格:{stock_data['price']:>8.2f} "
              f"涨跌:{stock_data['change']:>+6.2f}({stock_data['change_pct']:>+6.2f}%) "
              f"量:{stock_data['volume']:>10,}")

    except Exception as e:
        print(f"✗ 处理tick数据出错: {e}")
        print(f"  股票: {symbol if 'symbol' in locals() else 'unknown'}")
        system_status['error_count'] += 1
        if system_status['error_count'] < 3:  # 只打印前3次详细错误
            print(traceback.format_exc())


def on_bar(context, bars):
    """处理K线数据"""
    try:
        for bar in bars:
            symbol = bar.symbol

            # 安全获取价格数据
            open_price = safe_get_value(bar, 'open', 0)
            close_price = safe_get_value(bar, 'close', 0)
            high_price = safe_get_value(bar, 'high', 0)
            low_price = safe_get_value(bar, 'low', 0)
            pre_close = safe_get_value(bar, 'pre_close', open_price)

            # 计算涨跌幅
            if pre_close > 0 and close_price > 0:
                change_amount = close_price - pre_close
                change_pct = (change_amount / pre_close) * 100
            else:
                change_amount = 0
                change_pct = 0

            # K线数据
            bar_data = {
                'time': str(safe_get_value(bar, 'bob', datetime.now())),
                'open': safe_round(open_price, 2),
                'high': safe_round(high_price, 2),
                'low': safe_round(low_price, 2),
                'close': safe_round(close_price, 2),
                'volume': safe_int(safe_get_value(bar, 'volume', 0)),
                'amount': safe_round(safe_get_value(bar, 'amount', 0), 2),
                'change_pct': safe_round(change_pct, 2)
            }

            # 同时更新实时数据（用于卡片显示）
            stock_data = {
                'symbol': symbol,
                'name': STOCK_NAMES.get(symbol, symbol),
                'price': safe_round(close_price, 2),
                'open': safe_round(open_price, 2),
                'high': safe_round(high_price, 2),
                'low': safe_round(low_price, 2),
                'pre_close': safe_round(pre_close, 2),
                'change': safe_round(change_amount, 2),
                'change_pct': safe_round(change_pct, 2),
                'volume': safe_int(safe_get_value(bar, 'volume', 0)),
                'amount': safe_round(safe_get_value(bar, 'amount', 0), 2),
                'bid_price': 0,  # K线数据没有买卖盘
                'ask_price': 0,
                'bid_volume': 0,
                'ask_volume': 0,
                'time': str(safe_get_value(bar, 'bob', datetime.now())),
                'timestamp': time.time()
            }

            # 更新全局数据
            stocks_realtime[symbol] = stock_data
            system_status['last_update'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

            # 保存历史数据（只保留最近100条）
            if symbol not in stocks_history:
                stocks_history[symbol] = []

            stocks_history[symbol].append(bar_data)
            if len(stocks_history[symbol]) > 100:
                stocks_history[symbol] = stocks_history[symbol][-100:]

            # 推送数据到前端
            try:
                socketio.emit('stock_update', stock_data, namespace='/stock')
                socketio.emit('bar_update', {
                    'symbol': symbol,
                    'data': bar_data
                }, namespace='/stock')
            except Exception as e:
                print(f"推送数据失败: {e}")

            print(f"[K线] {STOCK_NAMES.get(symbol, symbol):<8} "
                  f"收盘:{bar_data['close']:>8.2f} "
                  f"涨跌:{change_amount:>+6.2f}({change_pct:>+6.2f}%) "
                  f"量:{bar_data['volume']:>10,}")

    except Exception as e:
        print(f"✗ 处理K线数据出错: {e}")
        print(traceback.format_exc())


def on_error(context, code, info):
    """错误处理"""
    print(f"✗ 掘金错误 [{code}]: {info}")
    system_status['status'] = 'error'
    system_status['message'] = f'错误 [{code}]: {info}'


# ========== Flask Web接口 ==========

@app.route('/')
def index():
    """主页面"""
    return render_template('index.html')


@app.route('/api/stocks')
def get_stocks():
    """获取所有股票实时数据"""
    try:
        return jsonify({
            'success': True,
            'data': list(stocks_realtime.values()),
            'timestamp': system_status.get('last_update', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        })


@app.route('/api/stock/<symbol>')
def get_stock_detail(symbol):
    """获取单只股票详细数据"""
    try:
        # 转换格式：600000 -> SHSE.600000
        if '.' not in symbol:
            if symbol.startswith('6'):
                symbol = f'SHSE.{symbol}'
            else:
                symbol = f'SZSE.{symbol}'

        if symbol in stocks_realtime:
            return jsonify({
                'success': True,
                'data': stocks_realtime[symbol],
                'history': stocks_history.get(symbol, [])
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Stock not found'
            })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        })


@app.route('/api/history/<symbol>')
def get_history(symbol):
    """获取历史K线数据"""
    try:
        if '.' not in symbol:
            if symbol.startswith('6'):
                symbol = f'SHSE.{symbol}'
            else:
                symbol = f'SZSE.{symbol}'

        return jsonify({
            'success': True,
            'data': stocks_history.get(symbol, [])
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        })


@app.route('/api/status')
def get_status():
    """获取系统状态"""
    return jsonify({
        'success': True,
        'status': system_status
    })


# ========== WebSocket事件处理 ==========

@socketio.on('connect', namespace='/stock')
def handle_connect():
    """客户端连接"""
    print('✓ 客户端已连接')
    try:
        emit('connected', {'message': '已连接到数据服务器'})

        # 发送当前所有数据
        for stock_data in stocks_realtime.values():
            emit('stock_update', stock_data)
    except Exception as e:
        print(f'连接处理错误: {e}')


@socketio.on('disconnect', namespace='/stock')
def handle_disconnect():
    """客户端断开 - 不接收参数版本"""
    print('✗ 客户端已断开')


# 如果上面的版本还报错，使用这个
@socketio.on_error_default
def default_error_handler(e):
    """默认错误处理"""
    pass  # 忽略错误


# ========== 启动函数 ==========

def run_flask():
    """在独立线程中运行Flask"""
    try:
        socketio.run(app, host='0.0.0.0', port=5000, debug=False, allow_unsafe_werkzeug=True)
    except Exception as e:
        print(f"✗ Flask启动失败: {e}")
        print(traceback.format_exc())


def run_gm_strategy():
    """运行掘金策略"""
    try:
        run(
            strategy_id='web_monitor',
            filename='gm_collector.py',
            mode=MODE_LIVE,
            token='c05c30ac1741850d2adbb246f37af6b0cc3f1a18',  # 替换成您的token
        )
    except Exception as e:
        print(f"✗ 掘金策略启动失败: {e}")
        print(traceback.format_exc())
        print("\n请检查:")
        print("1. 掘金终端是否已启动")
        print("2. Token是否正确")
        print("3. 网络连接是否正常")


if __name__ == '__main__':
    print("\n" + "=" * 80)
    print(" " * 20 + "掘金实时监控系统 v1.1 (修复版)")
    print("=" * 80)

    # 先启动Flask服务器
    print("\n[1/3] 启动Web服务器...")
    flask_thread = Thread(target=run_flask, daemon=True)
    flask_thread.start()
    time.sleep(2)
    print("✓ Web服务已启动: http://localhost:5000")

    # 启动掘金数据采集
    print("\n[2/3] 连接掘金终端...")
    print("请确保:")
    print("  - 掘金终端已经启动")
    print("  - Token已正确配置")
    print("  - 当前处于交易时间（9:30-15:00）")

    print("\n[3/3] 开始数据采集...")
    run_gm_strategy()