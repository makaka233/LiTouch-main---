# lidar.py
import ctypes
import logging
import numpy as np
import math

# ------ 1) C 结构体定义 ------
class point_data_t(ctypes.Structure):
    _pack_ = 1  # Set alignment to 1 byte
    _fields_ = [
        ("azimuth", ctypes.c_uint16),
        ("dist", ctypes.c_uint16),
        ("rssi", ctypes.c_uint16),
        ("timestamp", ctypes.c_uint32)
    ]

# Numpy dtype
point_dtype = np.dtype([
    ('azimuth', np.uint16),
    ('dist', np.uint16),
    ('rssi', np.uint16),
    ('timestamp', np.uint32)
])

# 用于将 C 回调函数转换为 Python 可调用形式
CALLBACK_TYPE = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_int)

class RBLidar:
    def __init__(self, lib_path: str, ip: str, port: int, frame_callback=None):
        """
        :param lib_path: rb_lidar.dll 的文件路径
        :param ip: 激光雷达 IP
        :param port: 激光雷达端口
        :param frame_callback: Python 层的回调函数
        """
        logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s: %(message)s')
        self.frame_callback = frame_callback
        self.callback = CALLBACK_TYPE(self._callback_wrapper)

        # 加载动态库
        self.rblidar_lib = ctypes.CDLL(lib_path)
        # 创建对象
        self.lidar = self.rblidar_lib.rblidar_create(ip.encode('utf-8'), port, self.callback)

    def _callback_wrapper(self, data, length):
        """
        C层回调函数被触发时，将二进制数据转为 numpy 数组，再交给 Python 的 frame_callback。
        """
        byte_data = ctypes.string_at(data, length)
        point_data_array = np.frombuffer(byte_data, dtype=point_dtype)

        if self.frame_callback is not None:
            self.frame_callback(point_data_array)

    def __del__(self):
        """
        析构时销毁 C 层对象
        """
        if hasattr(self, "rblidar_lib"):
            self.rblidar_lib.rblidar_destroy(self.lidar)
