# test_isolation.py
from gm.api import *
import time

data = []


def init(context):
    global data
    data.append("掘金进程写入")
    print(f"掘金进程看到的data: {data}")


def monitor():
    """模拟Flask读取"""
    time.sleep(3)
    print(f"主进程看到的data: {data}")  # 会是空的！


if __name__ == '__main__':
    from threading import Thread

    Thread(target=monitor, daemon=True).start()

    run(
        strategy_id='test',
        filename='test_isolation.py',
        mode=MODE_LIVE,
        token='c05c30ac1741850d2adbb246f37af6b0cc3f1a18'
    )
