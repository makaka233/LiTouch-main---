import asyncio
import websockets
import threading
import http.server
import socketserver
import os
import struct
import numpy as np
import time
from functools import partial

WS_HOST = "0.0.0.0"
WS_PORT = 8088
HTTP_PORT = 80

WEB_ROOT = os.path.dirname(__file__)

asyncio_loop = None
lidar_data_queue: "asyncio.Queue[bytes]" = asyncio.Queue()
frame_id_counter = 0


# ======================
# WebSocket handler（新版 websockets API，不带 path）
# ======================
async def _handle_client(websocket):
    print("WebSocket 客户端已连接:", websocket.remote_address)
    try:
        while True:
            packet = await lidar_data_queue.get()
            await websocket.send(packet)
    except websockets.ConnectionClosed:
        print("WebSocket 客户端断开:", websocket.remote_address)


# ======================
# WebSocket 主协程（新版写法）
# ======================
async def _ws_main():
    global asyncio_loop
    asyncio_loop = asyncio.get_running_loop()

    async with websockets.serve(
        _handle_client,
        WS_HOST,
        WS_PORT,
    ):
        print(f"🌐 WebSocket server started at ws://{WS_HOST}:{WS_PORT}")
        await asyncio.Future()  # 永不退出


def _run_ws_loop():
    asyncio.run(_ws_main())


# ======================
# HTTP 静态服务器
# ======================
def _run_http_server():
    """在 0.0.0.0:HTTP_PORT 上启动一个静态文件 HTTP 服务。

    做了两件事：
      1) 继承 ThreadingTCPServer，把 allow_reuse_address 设为 True，支持快速重启；
      2) 捕获 OSError(端口占用)，打印提示，不让整个程序炸掉。
    """
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=WEB_ROOT)

    class ReuseTCPServer(socketserver.ThreadingTCPServer):
        # 关键：允许端口复用，避免 Ctrl+C 后立刻重启时报 Address already in use
        allow_reuse_address = True

    try:
        with ReuseTCPServer(("0.0.0.0", HTTP_PORT), handler) as httpd:
            print(f"📁 HTTP server started at http://0.0.0.0:{HTTP_PORT} (root={WEB_ROOT})")
            httpd.serve_forever()
    except OSError as e:
        # 例如：端口被系统里别的 nginx/apache 占用，或者还在 TIME_WAIT
        print(f"⚠️ HTTP server failed to start on port {HTTP_PORT}: {e}")
        print("   → 将只启动 WebSocket 点云通道，不提供 HTTP 静态页面。")
        return



# ======================
# 供 main.py 调用：启动服务器
# ======================
def start_servers():
    ws_thread = threading.Thread(target=_run_ws_loop, daemon=True)
    ws_thread.start()

    http_thread = threading.Thread(target=_run_http_server, daemon=True)
    http_thread.start()

    return ws_thread, http_thread


# ======================
# 供 main.py push 点云数据
# ======================
def push_lidar_frame(point_data_array: np.ndarray):
    global frame_id_counter, asyncio_loop, lidar_data_queue

    if asyncio_loop is None:
        return

    n_points = len(point_data_array)
    if n_points == 0:
        return

    frame_id_counter = (frame_id_counter + 1) & 0xFFFF
    point_num = min(n_points, 0xFFFF)

    angle_begin = int(point_data_array[0]["azimuth"]) & 0xFFFF
    angle_end   = int(point_data_array[point_num - 1]["azimuth"]) & 0xFFFF
    timestamp   = int(point_data_array[0]["timestamp"]) & 0xFFFFFFFF

    header = struct.pack("<HHHHI", frame_id_counter, point_num, angle_begin, angle_end, timestamp)

    body = bytearray()
    for p in point_data_array[:point_num]:
        dist = int(p["dist"]) & 0xFFFF
        rssi = int(p["rssi"]) & 0xFFFF
        body += struct.pack("<HH", dist, rssi)

    packet = header + body

    # if frame_id_counter % 30 == 0:
    #     print(f"[WS] push frame: points={point_num}")

    try:
        if not lidar_data_queue.empty():
            try:
                lidar_data_queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        asyncio.run_coroutine_threadsafe(lidar_data_queue.put(packet), asyncio_loop)
    except RuntimeError:
        pass
