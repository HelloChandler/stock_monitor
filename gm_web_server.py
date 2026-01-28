# gm_web_server.py - Web服务进程
# coding=utf-8
from flask import Flask, render_template, jsonify
from flask_socketio import SocketIO, emit
import json
import os
import time
from threading import Thread

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret'
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

DATA_DIR = 'stock_data'
REALTIME_FILE = os.path.join(DATA_DIR, 'realtime.json')
HISTORY_FILE = os.path.join(DATA_DIR, 'history.json')
STATUS_FILE = os.path.join(DATA_DIR, 'status.json')

def load_data(filepath, default=None):
    """从文件加载数据"""
    try:
        if os.path.exists(filepath):
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception as e:
        print(f"读取{filepath}失败: {e}")
    return default or {}

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/stocks')
def get_stocks():
    """获取实时数据"""
    data = load_data(REALTIME_FILE, {})
    status = load_data(STATUS_FILE, {})
    return jsonify({
        'success': True,
        'data': list(data.values()),
        'timestamp': status.get('last_update', '')
    })

@app.route('/api/history/<symbol>')
def get_history(symbol):
    """获取历史数据"""
    if '.' not in symbol:
        symbol = f'SHSE.{symbol}' if symbol.startswith('6') else f'SZSE.{symbol}'

    history = load_data(HISTORY_FILE, {})
    return jsonify({
        'success': True,
        'data': history.get(symbol, [])
    })

@app.route('/api/status')
def get_status():
    """获取系统状态"""
    status = load_data(STATUS_FILE, {})
    return jsonify({
        'success': True,
        'status': status
    })

@socketio.on('connect', namespace='/stock')
def handle_connect():
    print('客户端连接')
    emit('connected', {'message': '已连接'})
    # 发送当前数据
    data = load_data(REALTIME_FILE, {})
    for stock in data.values():
        emit('stock_update', stock)

@socketio.on('disconnect', namespace='/stock')
def handle_disconnect():
    print('客户端断开')

def broadcast_updates():
    """定时广播数据更新"""
    while True:
        try:
            time.sleep(3)  # 每3秒检查一次
            data = load_data(REALTIME_FILE, {})
            if data:
                for stock in data.values():
                    socketio.emit('stock_update', stock, namespace='/stock')
        except Exception as e:
            print(f"广播失败: {e}")

if __name__ == '__main__':
    # 启动数据广播线程
    Thread(target=broadcast_updates, daemon=True).start()

    print("=" * 80)
    print("Web服务启动: http://localhost:5000")
    print("=" * 80)

    socketio.run(app, host='0.0.0.0', port=5000, debug=False, allow_unsafe_werkzeug=True)
