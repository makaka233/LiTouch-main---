# processing.py
import math
import queue
import threading
import time
from typing import Optional
from collections import deque
import csv
import os
import datetime
import numpy as np

from kalman import KalmanFilter2D
from config_utils import load_config
from touch_transformer import TouchTransformer
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# CSV写入配置
CSV_FILE_PATH = "measured_coordinates.csv"
CSV_FILE_PATH_1 = "1.csv"  # 实时写入的CSV文件

# 全局变量用于存储最新坐标
latest_coordinates = [0.0, 0.0]

"""""""""""""""""""增加位置"""""""""""""""""""
# 全局锁保证文件操作安全
csv_lock = threading.Lock()

def write_hid_to_2csv(pixel_x, pixel_y):
    """processing.py写入HID坐标到2.csv"""
    file_path = "2.csv"
    if not os.path.exists(file_path):
        return  # 等待position_1.py先创建文件
    
    with csv_lock:
        with open(file_path, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            
            # 获取当前序号
            index = 1
            with open(file_path, 'r', encoding='utf-8') as rf:
                reader = csv.reader(rf)
                index = sum(1 for row in reader)  # 行数即序号（含表头）
            
            # 写入数据（类型为HID）
            current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            writer.writerow([
                index, 
                "HID", 
                "-", 
                "-", 
                pixel_x, 
                pixel_y, 
                current_time
            ])

class CSVFileHandler(FileSystemEventHandler):
    def on_modified(self, event):
        if event.src_path.endswith("2.csv"):
            # 检查最后一行是否为POS类型
            with open("2.csv", 'r', encoding='utf-8') as f:
                lines = f.readlines()
                if len(lines) < 2:
                    return
                last_line = lines[-1].strip()
                if "POS" in last_line:
                    # 写入50次HID坐标
                    threading.Thread(target=self.write_50_hid).start()
    
    def write_50_hid(self):
        """连续写入50条HID坐标"""
        for _ in range(50):
            # 获取当前HID传输的像素坐标（从实际代码中获取真实值）
            current_sx = last_touch_sx_1  # 从现有变量获取
            current_sy = last_touch_sy_1  # 从现有变量获取
            
            write_hid_to_2csv(current_sx, current_sy)
            time.sleep(0.1)  # 控制写入频率

# 在数据处理线程中启动文件监听
def start_csv_observer():
    event_handler = CSVFileHandler()
    observer = Observer()
    observer.schedule(event_handler, path='.', recursive=False)
    observer.start()
    return observer


# 检查并创建CSV文件
def init_csv():
    if not os.path.exists(CSV_FILE_PATH):
        with open(CSV_FILE_PATH, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            # 写入表头，与custom_grid_points.csv保持一致的格式
            writer.writerow(["序号", "X坐标(像素)", "Y坐标(像素)", "时间戳"])

# 检查并创建1.csv文件，格式参照custom_grid_points.csv
def init_csv_1():
    if not os.path.exists(CSV_FILE_PATH_1):
        with open(CSV_FILE_PATH_1, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            # 写入表头，参照custom_grid_points.csv格式
            writer.writerow(["序号", "X坐标(像素)", "Y坐标(像素)", "时间戳"])

# 终端输入监听线程
def input_listener_thread():
    import threading

    def listener():
        print("\nManual write mode started")
        print("   Type '1' and press Enter: Write current latest coordinates to CSV")
        print("   Type 'q' and press Enter: Exit listener\n")

        while True:
            try:
                user_input = input()
                if user_input.strip() == '1':
                    x, y = latest_coordinates
                    write_to_csv(x, y)
                elif user_input.strip() == 'q':
                    print("👋 手动写入监听已停止")
                    break
            except EOFError:
                break

    # 在新线程中运行监听，避免阻塞主程序
    t = threading.Thread(target=listener, daemon=True)
    t.start()
    return t

# 写入坐标到CSV文件
def write_to_csv(x, y):
    init_csv()
    try:
        # 读取现有行数确定序号
        with open(CSV_FILE_PATH, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            rows = list(reader)
            # 如果有表头，序号从行数开始
            if len(rows) > 1:
                index = len(rows)
            else:
                index = 1

        # 写入新数据
        with open(CSV_FILE_PATH, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            writer.writerow([index, f"{x:.2f}", f"{y:.2f}", current_time])
    except Exception as e:
        print(f"⚠️ Failed to write to CSV: {e}")
"""""""""""""""""""增加位置"""""""""""""""""""

# 实时写入坐标到1.csv文件
def write_to_csv_1(x, y):
    init_csv_1()
    try:
        # 读取现有行数确定序号
        with open(CSV_FILE_PATH_1, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            rows = list(reader)
            # 如果有表头，序号从行数开始
            if len(rows) > 1:
                index = len(rows)
            else:
                index = 1

        # 写入新数据
        with open(CSV_FILE_PATH_1, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            writer.writerow([index, f"{x:.2f}", f"{y:.2f}", current_time])
    except Exception as e:
        print(f"⚠️ Failed to write to 1.csv: {e}")

# === 校准模块（不依赖 BLE） ===
from ROI_generate import Calibrator

# === BLE 监听（仅在 state=5 正式触控时才连接） ===
from ble_button import BleButtonListener

# --------------------- 全局卡尔曼滤波实例 + 时间戳 ---------------------


def new_kf() -> KalmanFilter2D:
    # kf = KalmanFilter2D(
    #     accel_std=200.0,
    #     meas_std=1.8,
    #     robust_gate=5.5,
    #     robust_scale=1.3,
    #     drop_multiple=8.0,
    #     cov_infl_pos=3.8,
    #     cov_infl_vel=1.2,
    #     snap_gain=0.22,
    #     v_quiet=7.0,
    #     default_lead=0.022,
    #     vel_ema=0.28,
    #     max_pred_disp_cm=0.6,
    # )
    kf = KalmanFilter2D(
        accel_std=170.0,   # 200 -> 170  减小过程噪声，整体更平滑
        meas_std=2.0,      # 1.8 -> 2.0  认为测量更“糙”一点，少跟着乱抖

        robust_gate=5.5,
        robust_scale=1.3,
        drop_multiple=8.0,

        cov_infl_pos=3.2,  # 3.8 -> 3.2  状态协方差膨胀略减，减少“瞬时猛追测量”的冲动
        cov_infl_vel=1.2,

        snap_gain=0.20,    # 0.22 -> 0.20  位置贴靠稍微再弱一点，线条更顺
        v_quiet=7.0,

        default_lead=0.018, # 0.022 -> 0.018  前瞻再轻一点，降低速度噪声带来的锯齿感
        vel_ema=0.32,       # 0.28 -> 0.32   速度 EMA 更平滑，前瞻方向更稳定
        max_pred_disp_cm=0.6,
    )

    return kf


kf_2d_1 = new_kf()
kf_2d_2 = new_kf()
last_update_time = time.time()

transformer = TouchTransformer()


def _now_ms():
    return int(time.time() * 1000)


# 触控状态变量（保持不变）
is_pressed_1 = False
press_pending_1 = False
press_pending_start_time_1 = 0.0
pending_sx_1 = 0
pending_sy_1 = 0
last_touch_sx_1 = 0
last_touch_sy_1 = 0

is_pressed_2 = False
press_pending_2 = False
press_pending_start_time_2 = 0.0
pending_sx_2 = 0
pending_sy_2 = 0
last_touch_sx_2 = 0
last_touch_sy_2 = 0

# finger_is_pressed：表示“当前逻辑上按下”，由 BLE + 点云共同决定
finger_is_pressed = False
finger_check_buffer_count = 0
finger_check_points = None

# BLE 全局
ble: Optional[BleButtonListener] = None
ble_press_skip_pending = False

# 低速微平滑缓冲（cm 空间）
last_filt_xy = None

# ========= 抗抖参数 =========
RAW_MED_WIN = 8
RAW_MED_SPEED_TH = 6.0
MICRO_DEADZONE_CM = 0.3
MICRO_DEADZONE_SPEED_TH = 6.0
raw_xy_buf = deque(maxlen=RAW_MED_WIN)
last_output_xy = None

# ========= 常量 =========
AZI_MIN = 5000
AZI_MAX = 30000
DIST_MIN_MM = 21
DIST_MAX_MM = 2800
RSSI_MIN = 40
RSSI_VALID_MAX = 240
TOOL_RADIUS_MM = 8.6
# TOOL_RADIUS_MM = 11
MIN_VALID_K = 12

# ========= HID 240Hz 插帧相关 =========
# 使用 LiDAR 帧生成的屏幕坐标作为“关键帧”，240Hz 线程在两帧之间线性插值
hid_lock = threading.Lock()
li_prev_valid = False
li_prev_sx = 0
li_prev_sy = 0
li_prev_t = 0.0

li_curr_valid = False
li_curr_sx = 0
li_curr_sy = 0
li_curr_t = 0.0

hid_thread_started = False


def _extract_points_for_roi(loaded_data):
    """
    根据 config.json 内容返回 [{X,Y},...] 方便做 ROI。
    支持：
      - 旧格式：list[{"X":..,"Y":..},...]
      - 新格式：{"type":"grid20","points":[{"id":..,"X":..,"Y":..},...]}
    """
    if loaded_data is None:
        return None

    if isinstance(loaded_data, dict):
        pts = loaded_data.get("points", None)
        if pts is None:
            return None
        return [{"X": float(d["X"]), "Y": float(d["Y"])} for d in pts if "X" in d and "Y" in d]
    elif isinstance(loaded_data, list):
        return [{"X": float(d["X"]), "Y": float(d["Y"])} for d in loaded_data if "X" in d and "Y" in d]
    else:
        return None


def _print_config(loaded_data):
    """打印当前 config.json 中的关键坐标。兼容 4 点 / 20 点。"""
    try:
        if isinstance(loaded_data, dict) and loaded_data.get("type") == "grid20":
            pts = loaded_data.get("points", [])
            print("📄 当前 config.json 为 20 点校准：")
            for d in sorted(pts, key=lambda x: int(x["id"])):
                print(f"  id={d['id']:>2}: X={d['X']:.2f}cm, Y={d['Y']:.2f}cm")
        elif isinstance(loaded_data, list) and len(loaded_data) >= 4:
            LT = (loaded_data[0]["X"], loaded_data[0]["Y"])
            RT = (loaded_data[1]["X"], loaded_data[1]["Y"])
            LB = (loaded_data[2]["X"], loaded_data[2]["Y"])
            RB = (loaded_data[3]["X"], loaded_data[3]["Y"])
            print("📄 当前 config.json 四角（单位 cm）：")
            print(f"  LT: ({LT[0]:.2f}, {LT[1]:.2f})")
            print(f"  RT: ({RT[0]:.2f}, {RT[1]:.2f})")
            print(f"  LB: ({LB[0]:.2f}, {LB[1]:.2f})")
            print(f"  RB: ({RB[0]:.2f}, {RB[1]:.2f})")
        else:
            print("⚠️ config.json 格式未知，无法打印。")
    except Exception as e:
        print(f"⚠️ 无法打印 config 内容：{e}")


def _handle_release_all():
    """
    清空状态。真正的 HID 抬起由 240Hz 线程根据 finger_is_pressed 变化来发送。
    """
    global is_pressed_1, is_pressed_2, finger_is_pressed
    global last_touch_sx_1, last_touch_sy_1, last_touch_sx_2, last_touch_sy_2
    global finger_check_buffer_count, finger_check_points
    global ble_press_skip_pending, kf_2d_1, kf_2d_2, last_filt_xy
    global raw_xy_buf, last_output_xy
    global li_prev_valid, li_curr_valid

    is_pressed_1 = False
    is_pressed_2 = False
    finger_is_pressed = False

    raw_xy_buf.clear()
    last_output_xy = None
    last_filt_xy = None

    finger_check_buffer_count = 0
    finger_check_points = None
    ble_press_skip_pending = False

    # 重置滤波器
    kf_2d_1 = new_kf()
    kf_2d_2 = new_kf()

    # 清空插帧关键帧标记（但不清除 HID 线程自己记录的 last_sent_x/y）
    with hid_lock:
        li_prev_valid = False
        li_curr_valid = False


def _polar_to_cartesian_cm(dist_mm: np.ndarray, azimuth_01deg: np.ndarray):
    azi_rad = (azimuth_01deg.astype(np.float32, copy=False) / 100.0) * (np.pi / 180.0)
    y_cm = dist_mm.astype(np.float32, copy=False) * np.cos(azi_rad) * 0.1
    x_cm = dist_mm.astype(np.float32, copy=False) * np.sin(azi_rad) * 0.1
    return x_cm, y_cm

def _cluster_by_top_rssi(point_data_array, X_min, X_max, Y_min, Y_max):
    """
    在 ROI 内：
      1) 用 azimuth / dist / ROI / RSSI 做一层粗筛；
      2) 从剩下的点里按 RSSI 从高到低取前 TOP_K 个；
      3) 对这 TOP_K 个点做工具半径补偿 + 1/dist 加权中心。
    返回:
        has_cluster: bool
        avg_x, avg_y: 触点在 cm 坐标下的位置
    """
    TOP_K = 10          # 取 RSSI 最强的 10 个点
    EPS = 1e-6

    arr = point_data_array
    azi = arr["azimuth"]
    dist = arr["dist"]
    rssi = arr["rssi"]

    # 1) azimuth + distance 粗筛（和原逻辑保持一致）
    mask_range = (
        (azi >= AZI_MIN) & (azi <= AZI_MAX) &
        (dist >= DIST_MIN_MM) & (dist <= DIST_MAX_MM)
    )
    idx_range = np.flatnonzero(mask_range)
    if idx_range.size == 0:
        return False, 0.0, 0.0

    # 2) 转为平面坐标，套 ROI
    x_cm_all, y_cm_all = _polar_to_cartesian_cm(
        dist.astype(np.float32, copy=False),
        azi.astype(np.float32, copy=False)
    )

    in_roi = (
        (x_cm_all[idx_range] >= X_min) & (x_cm_all[idx_range] <= X_max) &
        (y_cm_all[idx_range] >= Y_min) & (y_cm_all[idx_range] <= Y_max)
    )
    idx_roi = idx_range[in_roi]
    if idx_roi.size == 0:
        return False, 0.0, 0.0

    # 3) RSSI 过滤：只要在 [RSSI_MIN, RSSI_VALID_MAX] 范围内
    rssi_roi = rssi[idx_roi]
    good = (rssi_roi >= RSSI_MIN) & (rssi_roi <= RSSI_VALID_MAX)
    idx_good = idx_roi[good]
    if idx_good.size == 0:
        return False, 0.0, 0.0

    # 4) 从这些点里按 RSSI 取前 TOP_K 个
    if idx_good.size <= TOP_K:
        sub_idx = idx_good
    else:
        # 对 rssi[idx_good] 做降序 partial sort
        local_top = np.argpartition(-rssi[idx_good], TOP_K - 1)[:TOP_K]
        sub_idx = idx_good[local_top]

    # 5) 工具半径补偿 + 1/dist 加权中心（和原逻辑保持一致）
    dist_corr = dist[sub_idx].astype(np.float32, copy=False) + TOOL_RADIUS_MM
    azi_sel = azi[sub_idx].astype(np.float32, copy=False)
    azi_rad = (azi_sel / 100.0) * (np.pi / 180.0)

    x_cm = dist_corr * np.sin(azi_rad) * 0.1
    y_cm = dist_corr * np.cos(azi_rad) * 0.1

    w = 1.0 / (dist_corr + EPS)
    w_sum = float(w.sum())
    if w_sum < EPS:
        return False, 0.0, 0.0

    wx = float((w * x_cm).sum() / w_sum)
    wy = float((w * y_cm).sum() / w_sum)

    return True, wx, wy


def _cluster_segment_by_distance_jump(point_data_array, X_min, X_max, Y_min, Y_max):
    GAP_THRESHOLD_MM = 20.0

    arr = point_data_array
    azi = arr["azimuth"]
    dist = arr["dist"]
    rssi = arr["rssi"]

    mask_range = (azi >= AZI_MIN) & (azi <= AZI_MAX) & (dist >= DIST_MIN_MM) & (dist <= DIST_MAX_MM)
    idx_range = np.flatnonzero(mask_range)
    if idx_range.size == 0:
        return False, 0.0, 0.0

    x_cm_all, y_cm_all = _polar_to_cartesian_cm(dist.astype(np.float32, copy=False), azi.astype(np.float32, copy=False))
    in_roi = (x_cm_all[idx_range] >= X_min) & (x_cm_all[idx_range] <= X_max) & (y_cm_all[idx_range] >= Y_min) & (
        y_cm_all[idx_range] <= Y_max
    )
    idx_roi = idx_range[in_roi]
    if idx_roi.size == 0:
        return False, 0.0, 0.0

    good = (rssi[idx_roi] >= RSSI_MIN) & (rssi[idx_roi] <= RSSI_VALID_MAX)
    idx_good = idx_roi[good]
    if idx_good.size < MIN_VALID_K:
        return False, 0.0, 0.0

    dist_good = dist[idx_good].astype(np.float32, copy=False)
    n = dist_good.size
    if n < MIN_VALID_K:
        return False, 0.0, 0.0

    boundaries = [0]
    for i in range(n - 1):
        if abs(dist_good[i + 1] - dist_good[i]) >= GAP_THRESHOLD_MM:
            boundaries.append(i + 1)
    boundaries.append(n)

    segs = [(boundaries[i], boundaries[i + 1]) for i in range(len(boundaries) - 1)]
    segs = [se for se in segs if (se[1] - se[0]) >= MIN_VALID_K]
    if not segs:
        return False, 0.0, 0.0

    lengths = np.array([e - s for (s, e) in segs], dtype=int)
    max_len = int(lengths.max())
    cand_idx = np.flatnonzero(lengths == max_len)

    if cand_idx.size == 1:
        best_seg = segs[int(cand_idx[0])]
    else:
        med_vals = []
        for ci in cand_idx:
            s, e = segs[int(ci)]
            med_vals.append(float(np.median(dist_good[s:e])))
        best_ci = int(cand_idx[int(np.argmin(med_vals))])
        best_seg = segs[best_ci]

    s, e = best_seg
    dist_seg = dist_good[s:e]
    if dist_seg.size < MIN_VALID_K:
        return False, 0.0, 0.0

    k = MIN_VALID_K
    if dist_seg.size > k:
        choose_local = np.argpartition(dist_seg, k - 1)[:k]
    else:
        choose_local = np.arange(dist_seg.size, dtype=int)

    sub_idx = idx_good[s:e][choose_local]

    dist_corr = dist[sub_idx].astype(np.float32, copy=False) + TOOL_RADIUS_MM
    azi_sel = azi[sub_idx].astype(np.float32, copy=False)
    azi_rad = (azi_sel / 100.0) * (np.pi / 180.0)

    x_cm = dist_corr * np.sin(azi_rad) * 0.1
    y_cm = dist_corr * np.cos(azi_rad) * 0.1

    w = 1.0 / (dist_corr + 1e-3)
    wx = (w * x_cm).sum() / w.sum()
    wy = (w * y_cm).sum() / w.sum()
    avg_x = float(wx)
    avg_y = float(wy)
    return True, avg_x, avg_y

def _cluster_by_xy_density(point_data_array, X_min, X_max, Y_min, Y_max):
    """
    在 ROI 内做一层粗筛后，用“XY 平面邻居密度”来找中间那团点：
      1) 先按 azimuth / dist / ROI / RSSI 过滤；
      2) 对剩下的点，在 (x_cm, y_cm) 上统计每个点半径 R 内的邻居数；
      3) 选出邻居数最高的一批点，用 1/dist 加权中心作为触点。
    返回:
        has_cluster: bool
        avg_x, avg_y: 触点在 cm 坐标下的位置
    """
    GAP_R_NEI_CM = 0.7      # 邻域半径（cm），可根据实际点云稠密度微调 0.7~1.2
    MIN_VALID_K = 6         # 至少需要这么多有效点
    MAX_TOP_K = 10          # 最多取多少个“最密集”的点参与重心

    arr = point_data_array
    azi = arr["azimuth"]
    dist = arr["dist"]
    rssi = arr["rssi"]

    # 1) azimuth + distance 粗筛
    mask_range = (
        (azi >= AZI_MIN) & (azi <= AZI_MAX) &
        (dist >= DIST_MIN_MM) & (dist <= DIST_MAX_MM)
    )
    idx_range = np.flatnonzero(mask_range)
    if idx_range.size == 0:
        return False, 0.0, 0.0

    # 2) 转为平面坐标，套 ROI
    x_cm_all, y_cm_all = _polar_to_cartesian_cm(
        dist.astype(np.float32, copy=False),
        azi.astype(np.float32, copy=False)
    )

    in_roi = (
        (x_cm_all[idx_range] >= X_min) & (x_cm_all[idx_range] <= X_max) &
        (y_cm_all[idx_range] >= Y_min) & (y_cm_all[idx_range] <= Y_max)
    )
    idx_roi = idx_range[in_roi]
    if idx_roi.size == 0:
        return False, 0.0, 0.0

    # 3) RSSI 过滤
    good = (rssi[idx_roi] >= RSSI_MIN) & (rssi[idx_roi] <= RSSI_VALID_MAX)
    idx_good = idx_roi[good]
    n = idx_good.size
    if n < MIN_VALID_K:
        return False, 0.0, 0.0

    # 4) 在 XY 平面上计算邻居密度（O(n^2)，但 n 很小）
    xs = x_cm_all[idx_good].astype(np.float32, copy=False)
    ys = y_cm_all[idx_good].astype(np.float32, copy=False)

    # (n, n) 距离平方矩阵
    dx = xs[:, None] - xs[None, :]
    dy = ys[:, None] - ys[None, :]
    d2 = dx * dx + dy * dy

    R2 = GAP_R_NEI_CM * GAP_R_NEI_CM
    # 每个点的邻居数量（含自己）
    neigh_counts = (d2 <= R2).sum(axis=1).astype(np.int32)

    # 5) 选出“最密集的一批点”
    max_nei = int(neigh_counts.max())
    if max_nei < MIN_VALID_K:
        # 即便最密集的点也没多少邻居，说明这一帧点云质量不行
        return False, 0.0, 0.0

    # 允许稍微放宽一点，把邻居数接近 max 的也一起算进去
    density_threshold = max(max_nei - 2, MIN_VALID_K)
    dense_mask = (neigh_counts >= density_threshold)
    dense_idx_local = np.flatnonzero(dense_mask)
    if dense_idx_local.size == 0:
        # 兜底：取邻居数 Top-K
        top_k = min(MAX_TOP_K, n)
        dense_idx_local = np.argpartition(-neigh_counts, top_k - 1)[:top_k]

    # 限制最多参与重心的点数，避免极端情况过多
    if dense_idx_local.size > MAX_TOP_K:
        # 再按邻居数从高到低截断
        order = np.argsort(-neigh_counts[dense_idx_local])
        dense_idx_local = dense_idx_local[order[:MAX_TOP_K]]

    sub_idx = idx_good[dense_idx_local]

    # 6) 和原逻辑一致：做工具半径补偿 + 1/dist 加权中心
    dist_corr = dist[sub_idx].astype(np.float32, copy=False) + TOOL_RADIUS_MM
    azi_sel = azi[sub_idx].astype(np.float32, copy=False)
    azi_rad = (azi_sel / 100.0) * (np.pi / 180.0)

    x_cm = dist_corr * np.sin(azi_rad) * 0.1
    y_cm = dist_corr * np.cos(azi_rad) * 0.1

    w = 1.0 / (dist_corr + 1e-3)
    wx = float((w * x_cm).sum() / w.sum())
    wy = float((w * y_cm).sum() / w.sum())

    return True, wx, wy

def _cluster_by_robust_center(point_data_array, X_min, X_max, Y_min, Y_max):
    """
    在 ROI 内，用稳健 2D 中心估计 + 距离加权来找到“中间那一团触控点”。

    步骤：
      1) 仍然用 azimuth / dist / ROI / RSSI 做粗筛；
      2) 把点投到 (x_cm, y_cm) 平面；
      3) 迭代式稳健中心估计（Tukey 权函数），自动把两头的乱点当成离群点；
      4) 对最终 inlier 集合做工具半径补偿 + 1/dist 加权中心。

    返回:
        has_cluster: bool
        avg_x, avg_y: 触点在 cm 坐标下的位置
    """
    MIN_VALID_K = 6          # 至少需要这么多 inlier
    MAX_ITERS = 3            # 稳健中心迭代次数，够用
    TUKEY_C = 2.5            # Tukey 权函数的尺度因子
    EPS = 1e-6

    arr = point_data_array
    azi = arr["azimuth"]
    dist = arr["dist"]
    rssi = arr["rssi"]

    # 1) azimuth + distance 粗筛（保持和原逻辑一致）
    mask_range = (
        (azi >= AZI_MIN) & (azi <= AZI_MAX) &
        (dist >= DIST_MIN_MM) & (dist <= DIST_MAX_MM)
    )
    idx_range = np.flatnonzero(mask_range)
    if idx_range.size == 0:
        return False, 0.0, 0.0

    # 2) 转为平面坐标，套 ROI
    x_cm_all, y_cm_all = _polar_to_cartesian_cm(
        dist.astype(np.float32, copy=False),
        azi.astype(np.float32, copy=False)
    )

    in_roi = (
        (x_cm_all[idx_range] >= X_min) & (x_cm_all[idx_range] <= X_max) &
        (y_cm_all[idx_range] >= Y_min) & (y_cm_all[idx_range] <= Y_max)
    )
    idx_roi = idx_range[in_roi]
    if idx_roi.size == 0:
        return False, 0.0, 0.0

    # 3) RSSI 过滤
    good = (rssi[idx_roi] >= RSSI_MIN) & (rssi[idx_roi] <= RSSI_VALID_MAX)
    idx_good = idx_roi[good]
    n = idx_good.size
    if n < MIN_VALID_K:
        return False, 0.0, 0.0

    # 4) 提取候选点的 XY
    xs = x_cm_all[idx_good].astype(np.float32, copy=False)
    ys = y_cm_all[idx_good].astype(np.float32, copy=False)

    # 初始中心：坐标中位数（比均值更抗 outlier）
    cx = float(np.median(xs))
    cy = float(np.median(ys))

    inlier_mask = np.ones(n, dtype=bool)  # 先假设全是 inlier

    for _ in range(MAX_ITERS):
        dx = xs - cx
        dy = ys - cy
        r = np.sqrt(dx * dx + dy * dy)  # 每个点到当前中心的距离

        # 鲁棒尺度：用距离的中位数
        s = float(np.median(r))
        if s < 1e-3:
            # 所有点几乎重合，直接认为聚类成功
            break

        # Tukey biweight 权函数
        t = r / (TUKEY_C * s + EPS)
        w = (1.0 - t * t) ** 2
        w[t >= 1.0] = 0.0   # 距离超过 c*s 的点权重直接归零 -> outlier

        # 检查 inlier 数量
        inlier_mask = (w > 0.0)
        inlier_count = int(inlier_mask.sum())
        if inlier_count < MIN_VALID_K:
            # inlier 太少，说明权函数太严格或者这一帧点云本身就拉胯
            # 兜底：取离当前中心最近的 MIN_VALID_K 个点
            nearest_idx = np.argpartition(r, MIN_VALID_K - 1)[:MIN_VALID_K]
            inlier_mask = np.zeros(n, dtype=bool)
            inlier_mask[nearest_idx] = True
            break

        # 用权重重新计算中心
        w_sum = float(w[inlier_mask].sum())
        if w_sum < EPS:
            break
        cx = float((w[inlier_mask] * xs[inlier_mask]).sum() / w_sum)
        cy = float((w[inlier_mask] * ys[inlier_mask]).sum() / w_sum)

    # 5) 取最终 inlier 集合
    idx_inlier_local = np.flatnonzero(inlier_mask)
    if idx_inlier_local.size < MIN_VALID_K:
        return False, 0.0, 0.0

    # 对应回原始索引
    sub_idx = idx_good[idx_inlier_local]

    # 6) 和原逻辑一致：工具半径补偿 + 1/dist 加权中心
    dist_corr = dist[sub_idx].astype(np.float32, copy=False) + TOOL_RADIUS_MM
    azi_sel = azi[sub_idx].astype(np.float32, copy=False)
    azi_rad = (azi_sel / 100.0) * (np.pi / 180.0)

    x_cm = dist_corr * np.sin(azi_rad) * 0.1
    y_cm = dist_corr * np.cos(azi_rad) * 0.1

    # 最终权重：既考虑距离，也继承 Tukey 的 inlier 选择结果
    w_dist = 1.0 / (dist_corr + EPS)
    # 为了简单，这里不再把 Tukey 连乘进去，因为 inlier 已经筛过一轮；
    # 如果你想更“极端”一点，也可以把 w[inlier_mask] 对齐后乘进去。
    wx = float((w_dist * x_cm).sum() / w_dist.sum())
    wy = float((w_dist * y_cm).sum() / w_dist.sum())

    return True, wx, wy


def point_data_processing(point_data_array):
    global last_update_time, last_filt_xy
    global kf_2d_1, kf_2d_2
    global is_pressed_1, press_pending_1
    global press_pending_start_time_1
    global pending_sx_1, pending_sy_1
    global last_touch_sx_1, last_touch_sy_1

    global is_pressed_2, press_pending_2
    global press_pending_start_time_2
    global pending_sx_2, pending_sy_2
    global last_touch_sx_2, last_touch_sy_2

    global finger_is_pressed
    global finger_check_buffer_count
    global finger_check_points

    global ble
    global ble_press_skip_pending

    global raw_xy_buf, last_output_xy
    global li_prev_valid, li_prev_sx, li_prev_sy, li_prev_t
    global li_curr_valid, li_curr_sx, li_curr_sy, li_curr_t

    loaded_data = load_config()
    pts_for_roi = _extract_points_for_roi(loaded_data)
    if not pts_for_roi:
        return

    X_min = min(d["X"] for d in pts_for_roi)
    X_max = max(d["X"] for d in pts_for_roi)
    Y_min = min(d["Y"] for d in pts_for_roi)
    Y_max = max(d["Y"] for d in pts_for_roi)

    total_pts = len(point_data_array)
    if total_pts < 2400:
        _handle_release_all()
        press_pending_1 = False
        press_pending_2 = False
        return

    has_cluster, avg_x, avg_y = _cluster_by_top_rssi(point_data_array, X_min, X_max, Y_min, Y_max)

    if not has_cluster:
        _handle_release_all()
        press_pending_1 = False
        press_pending_2 = False
        return

    current_time = time.time()
    dt = current_time - last_update_time
    if dt <= 0.0 or dt > 0.2:
        dt = 1.0 / 60.0

    # BLE 按下首帧跳变抑制：
    # 第一次检测到按下时先跳过一帧；第二帧才真正开始滤波和触控。
    if ble and ble.pressed and not finger_is_pressed:
        if ble_press_skip_pending:
            # 第二帧：在这里重置卡尔曼到当前位置，然后继续正常流程
            kf_2d_1 = new_kf()
            kf_2d_1.initialize_state(avg_x, avg_y)
            last_filt_xy = (avg_x, avg_y)
            raw_xy_buf.clear()
            raw_xy_buf.append((avg_x, avg_y))
            last_output_xy = (avg_x, avg_y)
            finger_is_pressed = True
            ble_press_skip_pending = False
            # 不 return，下面继续走完整滤波流程
        else:
            # 第一次检测到 BLE 按下：先记一笔，下帧再正式开始
            ble_press_skip_pending = True
            return

    v_s = (kf_2d_1._vx_s ** 2 + kf_2d_1._vy_s ** 2) ** 0.5 if kf_2d_1.initialized else 0.0
    raw_xy_buf.append((avg_x, avg_y))
    if v_s < RAW_MED_SPEED_TH and len(raw_xy_buf) >= 3:
        xs = [p[0] for p in raw_xy_buf]
        ys = [p[1] for p in raw_xy_buf]
        avg_x_med = float(np.median(xs))
        avg_y_med = float(np.median(ys))
        meas_x, meas_y = avg_x_med, avg_y_med
    else:
        meas_x, meas_y = avg_x, avg_y

    if not kf_2d_1.initialized:
        kf_2d_1.initialize_state(meas_x, meas_y)
        last_filt_xy = (meas_x, meas_y)
        if last_output_xy is None:
            last_output_xy = (meas_x, meas_y)
    else:
        kf_2d_1.predict(dt)
        kf_2d_1.update(meas_x, meas_y)

    filt_x, filt_y = kf_2d_1.get_predicted_xy(0.02)

    if last_output_xy is None:
        last_output_xy = (filt_x, filt_y)
    vx_s, vy_s = kf_2d_1._vx_s, kf_2d_1._vy_s
    v_s = (vx_s * vx_s + vy_s * vy_s) ** 0.5
    out_x, out_y = filt_x, filt_y
    if v_s < MICRO_DEADZONE_SPEED_TH:
        ox, oy = last_output_xy
        dx = filt_x - ox
        dy = filt_y - oy
        if abs(dx) < MICRO_DEADZONE_CM and abs(dy) < MICRO_DEADZONE_CM:
            out_x, out_y = ox, oy
        else:
            out_x, out_y = filt_x, filt_y
    last_output_xy = (out_x, out_y)

    sx, sy = transformer.map_lidar_to_screen(out_x, out_y)

    # 更新插帧关键帧（屏幕坐标 + 时间戳）
    with hid_lock:
        if li_curr_valid:
            li_prev_sx, li_prev_sy, li_prev_t = li_curr_sx, li_curr_sy, li_curr_t
            li_prev_valid = True
        li_curr_sx, li_curr_sy, li_curr_t = sx, sy, current_time
        li_curr_valid = True

    # 只更新“逻辑按下状态”，具体 HID 报告交给 240Hz 线程
    if ble and ble.pressed:
        # BLE 按下：保持/置位 finger_is_pressed（前面首帧抑制已处理）
        if not finger_is_pressed and not ble_press_skip_pending:
            finger_is_pressed = True
    else:
        # BLE 已松开：逻辑抬起
        if finger_is_pressed:
            finger_is_pressed = False
        ble_press_skip_pending = False

    last_touch_sx_1, last_touch_sy_1 = sx, sy
    last_filt_xy = (filt_x, filt_y)
    last_update_time = current_time
    # 在 processing.py 的 point_data_processing 函数中添加
    # print(f"滤波后坐标: X={filt_x:.2f}cm, Y={filt_y:.2f}cm")

    # 更新最新坐标
    global latest_coordinates
    latest_coordinates = [filt_x, filt_y]

    # 注释掉自动写入，改为手动触发
    # write_to_csv(filt_x, filt_y)

    # 实时写入坐标到1.csv文件
    

    return


def _ensure_ble_ready(stop_event: threading.Event):
    global ble
    try:
        if ble is None:
            # 根据你的设备名调整 name_substr
            ble = BleButtonListener(name_substr="TOUC_D",adapter="hci1")
        ble.start()
        print("🔄 正在连接蓝牙触控设备...（校准阶段不需要蓝牙）")

        start_wait = time.time()
        while not stop_event.is_set():
            st = ble.get_state()
            if st.timestamp_ms != 0:
                print("✅ 蓝牙已连接并收到数据，开始触控。")
                break
            if time.time() - start_wait > 10.0:
                print("⚠️ 蓝牙连接等待超时，将以“只移动不按下”的模式运行。")
                break
            time.sleep(0.1)
    except Exception as e:
        print(f"⚠️ 蓝牙初始化失败：{e}。将以“只移动不按下”的模式运行。")


def _hid_upsample_loop(stop_event: threading.Event):
    """
    独立线程：固定 240Hz，根据 LiDAR 帧生成的关键帧做线性插值并发送 HID。
    只在 finger_is_pressed=True 时持续发送移动；抬起时发送一次 Release。
    """
    TARGET_HZ = 240.0
    period = 1.0 / TARGET_HZ

    last_sent_pressed = False
    last_sent_x = 0
    last_sent_y = 0

    global finger_is_pressed
    global li_prev_valid, li_prev_sx, li_prev_sy, li_prev_t
    global li_curr_valid, li_curr_sx, li_curr_sy, li_curr_t

    print(f"🖱️ HID 240Hz 插帧线程已启动（目标 {TARGET_HZ:.0f} Hz）。")

    while not stop_event.is_set():
        start = time.time()

        #pressed_now = finger_is_pressed
        pressed_now = True

        if pressed_now:
            # 有按压：在两帧之间插值
            with hid_lock:
                if not li_curr_valid:
                    # 还没有任何关键帧，啥也不发
                    sx = last_sent_x
                    sy = last_sent_y
                else:
                    now = time.time()
                    if li_prev_valid and li_curr_t > li_prev_t:
                        t0 = li_prev_t
                        t1 = li_curr_t
                        if now <= t0:
                            alpha = 0.0
                        elif now >= t1:
                            alpha = 1.0
                        else:
                            alpha = (now - t0) / (t1 - t0)
                        sx_f = li_prev_sx + alpha * (li_curr_sx - li_prev_sx)
                        sy_f = li_prev_sy + alpha * (li_curr_sy - li_prev_sy)
                        sx = int(round(sx_f))
                        sy = int(round(sy_f))
                    else:
                        # 只有一帧或时间异常时，就用当前关键帧
                        sx = int(li_curr_sx)
                        sy = int(li_curr_sy)

            #transformer.send_report(0x01, sx, sy)
            last_sent_pressed = True
            last_sent_x, last_sent_y = sx, sy
            write_to_csv_1(last_sent_x, last_sent_y)
        else:
            # 未按压：仅在状态从“按下”变为“抬起”时发一次 Release
            if last_sent_pressed:
                transformer.send_report(0x00, last_sent_x, last_sent_y)
                transformer.send_report(0x00, 0, 0)
                last_sent_pressed = False

        elapsed = time.time() - start
        if elapsed < period:
            time.sleep(period - elapsed)
        else:
            # 时间片被打爆，无需特别处理，下一轮继续
            continue


def data_processing_thread(data_queue: queue.Queue, stop_event: threading.Event):
    """
    工作线程：
      - 有 config.json：
          * 若为 grid20 → 直接加载 20 点校准 & 网格修正
          * 若为旧 4 点 → 加载四点单应
      - 否则：
          * 使用 Calibrator 做 20 点校准并写入 config.json
      - 在进入 state=5 后，启动 BLE & HID 240Hz 插帧线程
    """
    state = 0
    calibrator: Optional[Calibrator] = None
    global hid_thread_started

    # 启动手动输入监听线程
    input_listener_thread()
    # 启动文件监听观察者（新增）
    csv_observer = start_csv_observer()  # 初始化文件监听

    loaded_data = load_config()
    if loaded_data:
        _print_config(loaded_data)

        # 20 点格式
        if isinstance(loaded_data, dict) and loaded_data.get("type") == "grid20":
            pts = loaded_data.get("points", [])
            if len(pts) >= 4:
                transformer.set_grid20(pts)
                print("✅ 发现 20 点校准 config.json，直接进入 state=5。")
                state = 5
            else:
                print("⚠️ config.json 中 points 数量不足，重新进入校准。")
                calibrator = Calibrator()
                state = 0

        # 旧 4 点格式
        elif isinstance(loaded_data, list) and len(loaded_data) >= 4:
            print("✅ 发现旧版四点 config.json，将使用四点单应映射。")
            LT = (loaded_data[0]["X"], loaded_data[0]["Y"])
            RT = (loaded_data[1]["X"], loaded_data[1]["Y"])
            LB = (loaded_data[2]["X"], loaded_data[2]["Y"])
            RB = (loaded_data[3]["X"], loaded_data[3]["Y"])
            transformer.set_corners(LT, RT, LB, RB)
            state = 5
        else:
            print("⚠️ config.json 格式异常，重新开始校准。")
            calibrator = Calibrator()
            state = 0
    else:
        print("❌ 未发现 config.json，开始 20 点校准（不需要蓝牙）。")
        calibrator = Calibrator()
        state = 0

    # 若一开始就进入 state=5，则此时启动 BLE 和 HID 插帧线程
    if state == 5:
        _ensure_ble_ready(stop_event)
        if not hid_thread_started:
            t = threading.Thread(target=_hid_upsample_loop, args=(stop_event,), daemon=True)
            t.start()
            hid_thread_started = True

    try:
        if state == 5:
            _ensure_ble_ready(stop_event)
            if not hid_thread_started:
                t = threading.Thread(target=_hid_upsample_loop, args=(stop_event,), daemon=True)
                t.start()
                hid_thread_started = True

        while not stop_event.is_set():
            try:
                point_data_array = data_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            if state < 5:
                calibrator.feed_frame(point_data_array)

                if calibrator.finished():
                    loaded_data = load_config()
                    if loaded_data:
                        _print_config(loaded_data)

                        if isinstance(loaded_data, dict) and loaded_data.get("type") == "grid20":
                            pts = loaded_data.get("points", [])
                            if len(pts) >= 4:
                                transformer.set_grid20(pts)
                                print("\n✅ 20 点映射参数已加载，进入 state=5。")
                            else:
                                print("⚠️ config.json 中 points 数量不足，仍进入 state=5 但映射退化为 (0,0)。")
                        elif isinstance(loaded_data, list) and len(loaded_data) >= 4:
                            LT = (loaded_data[0]["X"], loaded_data[0]["Y"])
                            RT = (loaded_data[1]["X"], loaded_data[1]["Y"])
                            LB = (loaded_data[2]["X"], loaded_data[2]["Y"])
                            RB = (loaded_data[3]["X"], loaded_data[3]["Y"])
                            transformer.set_corners(LT, RT, LB, RB)
                            print("\n✅ 四点映射参数已加载，进入 state=5。")
                        else:
                            print("⚠️ config.json 数据不正确，无法设置映射。仍将进入 state=5 但位置映射为 (0,0)。")
                    else:
                        print("⚠️ 校准结束但未找到 config.json，仍将进入 state=5。")

                    state = 5
                    _ensure_ble_ready(stop_event)
                    if not hid_thread_started:
                        t = threading.Thread(target=_hid_upsample_loop, args=(stop_event,), daemon=True)
                        t.start()
                        hid_thread_started = True
                continue

            # state == 5 ：正常触摸检测
            point_data_processing(point_data_array)

    finally:
        if csv_observer:
            csv_observer.stop()
            csv_observer.join()  # 等待观察者线程结束
        try:
            if ble is not None:
                ble.stop()
        except Exception:
            pass
