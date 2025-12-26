# main.py
import time
import threading
import logging
import queue
import os

from lidar import RBLidar
from processing import data_processing_thread

# ================== Web 可视化 开关宏 ==================
# False：只跑触控
# True ：同时启动 WebSocket + HTTP，用浏览器看点云
ENABLE_WEBSERVER = False  # ← 你要看点云就保持 True

# 这两个变量在 ENABLE_WEBSERVER=True 时赋值
ws_module = None
ws_thread = None
http_thread = None
1
# 工程根目录（LiTouch 目录）
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# rb_lidar.dll 的绝对路径 —— 关键改动在这里
LIB_PATH = os.path.join(BASE_DIR, "rb_lidar.dll")


def main():
    global ws_module, ws_thread, http_thread

    # 用于在回调和处理线程间传递数据
    data_queue: "queue.Queue" = queue.Queue(maxsize=1)
    # 用于线程的退出信号
    stop_event = threading.Event()

    # ==== 如果需要 Web 可视化，启动 WebSocket + HTTP 服务器 ====
    if ENABLE_WEBSERVER:
        try:
            from webserver import websocket_server as ws_module_local
            ws_module = ws_module_local
            ws_thread, http_thread = ws_module.start_servers()
            print("🌐 Web 可视化已启用：")
            print("   - WebSocket: ws://<树莓派IP>:8088")
            print("📁 HTTP server started at http://0.0.0.0:80 (root=/home/touch/LiTouch/webserver)")
            print("   - HTTP:      http://<树莓派IP>/  (目录里有 rbview.html)")
        except Exception as e:
            print(f"Failed to start web visualization: {e}")
            ws_module = None
    else:
        print("Web visualization disabled (ENABLE_WEBSERVER = False), running touch logic only.")

    # ==== LiDAR 回调：既喂给触控处理，也可选推给 Web ====
    def my_frame_callback(point_data_array):
        # 1) 喂给触控处理线程
        if data_queue.full():
            try:
                data_queue.get_nowait()
            except queue.Empty:
                pass
        data_queue.put_nowait(point_data_array)

        # 2) 若开启 Web 可视化，则推给 websocket_server
        if ws_module is not None:
            try:
                ws_module.push_lidar_frame(point_data_array)
            except Exception:
                # 调试工具挂了就算了，不影响触控
                pass

    # ================== 初始化激光雷达 ==================
    # 这里改成用绝对路径加载 rb_lidar.dll
    lidar = RBLidar(
        lib_path=LIB_PATH,
        ip="192.168.198.1",
        port=2368,
        frame_callback=my_frame_callback,
    )

    # 启动数据处理线程（触控逻辑）
    processing_thread = threading.Thread(
        target=data_processing_thread,
        args=(data_queue, stop_event),
        daemon=True,
    )
    processing_thread.start()

    print("系统开始运行。按 Ctrl+C 退出。")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logging.info("Stopping...")

    # 通知工作线程退出
    stop_event.set()
    processing_thread.join()
    # Web 线程是 daemon，主进程退出时会自动结束


if __name__ == "__main__":
    main()
