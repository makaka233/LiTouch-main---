import ctypes
import logging
import numpy as np
import matplotlib.pyplot as plt
import signal

class point_data_t(ctypes.Structure):
    _pack_ = 1  # Set alignment to 1 byte
    _fields_ = [
        ("azimuth", ctypes.c_uint16),
        ("dist", ctypes.c_uint16),
        ("rssi", ctypes.c_uint16),
        ("timestamp", ctypes.c_uint32)
    ]

# Create a corresponding numpy dtype for the structure
point_dtype = np.dtype([
    ('azimuth', np.uint16),
    ('dist', np.uint16),
    ('rssi', np.uint16),
    ('timestamp', np.uint32)
])

import os
# Load the appropriate library based on the platform
current_dir = os.path.dirname(os.path.abspath(__file__))
if os.name == 'nt':
    dll_path = os.path.join(current_dir, 'rb_lidar.dll')
    rblidar_lib = ctypes.CDLL(dll_path)
elif os.name == 'posix':
    so_path = os.path.join(current_dir, 'rb_lidar.so')
    rblidar_lib = ctypes.CDLL(so_path)
else:
    raise RuntimeError("Unsupported platform")

CALLBACK_TYPE = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_int)

class RBLidar:
    def __init__(self, ip: str, port: int, frame_callback=None):
        logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s: %(message)s')

        self.frame_callback = frame_callback
        self.callback = CALLBACK_TYPE(self._callback_wrapper)

        # Create the lidar instance
        self.lidar = rblidar_lib.rblidar_create(ip.encode('utf-8'), port, self.callback)

        self.packet_count = 0  # ✅ 新增：初始化计数器
        # signal.signal(signal.SIGALRM, self._timer_handler)  # ✅ 新增：设置信号处理函数
        # signal.setitimer(signal.ITIMER_REAL, 1, 1)  # ✅ 新增：每秒触发一次

    def _callback_wrapper(self, data, length):
        # Convert the received data into a byte buffer
        byte_data = ctypes.string_at(data, length)

        # Create a NumPy array from the byte data
        point_data_array = np.frombuffer(byte_data, dtype=point_dtype)

        self.packet_count += 1  # ✅ 新增：每次回调+1

        # If a NumPy callback is provided, call it
        if self.frame_callback is not None:
            self.frame_callback(point_data_array)

    def _timer_handler(self, signum, frame):  # ✅ 新增：定时器触发函数
        print(f"[每秒统计] 收到 {self.packet_count} 个包")
        self.packet_count = 0  # ✅ 新增：重置计数器

    def __del__(self):
        rblidar_lib.rblidar_destroy(self.lidar)

if __name__ == "__main__":
    def my_frame_callback(point_data_array):
        points_num = len(point_data_array)
        for point in point_data_array:
            if point['rssi'] >= 10 and 0 < point['dist'] < 4000:
                logging.info(f"Azimuth: {point['azimuth']}, Distance: {point['dist']}, RSSI: {point['rssi']}, Timestamp: {point['timestamp']}")
        # print(len(point_data_array), "points received")

    lidar = RBLidar("192.168.198.1", 2368, frame_callback=my_frame_callback) 
    try:
        while True:
            pass 
    except KeyboardInterrupt:
        logging.info("Stopping...")
