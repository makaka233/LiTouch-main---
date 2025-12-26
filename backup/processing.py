# processing.py
import math
import queue
import threading
import time
from collections import deque
import numpy as np

from kalman import KalmanFilter2D
from config_utils import load_config, save_config
from touch_transformer import TouchTransformer
from point_means import cluster_candidate_points

# ---------------------
# 全局卡尔曼滤波实例 + 时间戳
# ---------------------
kf_2d_1 = KalmanFilter2D()
kf_2d_2 = KalmanFilter2D()
last_update_time = time.time()  # 用于计算每帧 dt

# 
# 创建一个全局的 TouchTransformer 实例
# 供整个模块内（包括 state=5 的触摸检测逻辑）使用
#
transformer = TouchTransformer()

def compute_average(buffer):
    """
    计算 dist 和 azimuth 的正确平均值
    buffer: [(dist, azimuth), (dist, azimuth), ...]
    """
    avg_dist = sum(d for d, _ in buffer) / len(buffer)
    
    # 正确计算平均 azimuth（使用 sin/cos 计算平均角度）
    azimuth_rad_list = [math.radians(a / 100) for _, a in buffer]
    avg_sin = sum(math.sin(a) for a in azimuth_rad_list) / len(buffer)
    avg_cos = sum(math.cos(a) for a in azimuth_rad_list) / len(buffer)
    avg_azimuth_rad = math.atan2(avg_sin, avg_cos)
    avg_azimuth = math.degrees(avg_azimuth_rad) * 100
    return avg_dist, avg_azimuth

def convert_to_cartesian(dist, azimuth_01deg):
    """
    将极坐标转换为笛卡尔坐标 (单位 cm)
    dist        : 距离 (mm)
    azimuth_01deg : 方位角，0.01°为单位
    """
    azimuth_rad = math.radians(azimuth_01deg / 100)  # 转为弧度
    y = dist * math.cos(azimuth_rad) / 10.0  # dist单位 mm -> 除以10.0变 cm
    x = dist * math.sin(azimuth_rad) / 10.0
    return x, y

# 用于第一点的触控状态
is_pressed_1 = False
press_pending_1 = False
press_pending_start_time_1 = 0.0
pending_sx_1 = 0
pending_sy_1 = 0
last_touch_sx_1 = 0
last_touch_sy_1 = 0
# 用于第二点的触控状态
is_pressed_2 = False
press_pending_2 = False
press_pending_start_time_2 = 0.0
pending_sx_2 = 0
pending_sy_2 = 0
last_touch_sx_2 = 0
last_touch_sy_2 = 0

finger_is_pressed = False
finger_check_buffer_count = 0
finger_check_points = None

def point_data_processing(point_data_array):
    global last_update_time
    # ========== 新增：双卡尔曼 & 双状态机的全局变量引用 ==========
    global kf_2d_1, kf_2d_2
    global is_pressed_1, press_pending_1
    global press_pending_start_time_1
    global pending_sx_1, pending_sy_1
    global last_touch_sx_1, last_touch_sy_1

    global is_pressed_2, press_pending_2
    global press_pending_start_time_2
    global pending_sx_2, pending_sy_2
    global last_touch_sx_2, last_touch_sy_2

    # == 新增 ==
    global finger_is_pressed
    global finger_check_buffer_count
    global finger_check_points

    loaded_data = load_config()
    if not loaded_data:
        return

    X_min = min(d["X"] for d in loaded_data)
    X_max = max(d["X"] for d in loaded_data)
    Y_min = min(d["Y"] for d in loaded_data)
    Y_max = max(d["Y"] for d in loaded_data)

    # 根据当前帧长度，自适应取中间 1000 点
    total_pts = len(point_data_array)
    if total_pts < 2400:
        return

    WIN = 2000
    start = max(0, (total_pts - WIN) // 2)
    sub_array = point_data_array[start : start + WIN]
    sub_array = point_data_array

    # ========= 这里打印中间 1000 点信息 =========
    # print(f"[DEBUG] Total Points: {total_pts}, Middle 1000 Points (Index {start} ~ {start+WIN}):")
    # for idx, p in enumerate(sub_array):
    #     print(f"  [{idx+start}] azimuth={p['azimuth']:.2f}, dist={p['dist']:.2f}, rssi={p['rssi']}")


    candidate_points = []
    cluster_points = []
    for point in sub_array:
        azim = point["azimuth"]
        dist = point["dist"]
        rssi = point["rssi"]
        # 你原先的过滤
        if azim < 8000 or azim > 28000:
            continue
        if dist <= 20 or dist > 1800:
            continue
        # if not (100 < rssi < 180):
        #     continue
        x, y = convert_to_cartesian(dist, azim)
        if (X_min <= x <= X_max) and (Y_min <= y <= Y_max):
            candidate_points.append((rssi, x, y))
            cluster_points.append([azim, dist, rssi, 0])

    # ========== 无候选点 => 抬起 ==========
    if not candidate_points:
        # ---------- 笔的抬起 (对于第一点) ----------
        if is_pressed_1:
            transformer.send_report(0x00, last_touch_sx_1, last_touch_sy_1)
            is_pressed_1 = False
            transformer.send_report(0x00, 0, 0)
            kf_2d_1 = KalmanFilter2D()

        # ---------- 笔的抬起 (对于第二点) ----------
        if is_pressed_2:
            transformer.send_report(0x00, last_touch_sx_2, last_touch_sy_2)
            is_pressed_2 = False
            transformer.send_report(0x00, 0, 0)
            kf_2d_2 = KalmanFilter2D()

        # 手指离开：立即发送抬起并重置卡尔曼
        if finger_is_pressed:
            transformer.send_report(0x00, last_touch_sx_1, last_touch_sy_1)  # 抬起
            transformer.send_report(0x00, 0, 0)                              # 指针归零
            finger_is_pressed = False
            kf_2d_1 = KalmanFilter2D()       # 立刻重置滤波器

        # 如果有“等待手指模式”，也清空
        finger_check_buffer_count = 0
        finger_check_points = None

        if press_pending_1:
            press_pending_1 = False
        if press_pending_2:
            press_pending_2 = False
        return

    # ---------- 计算聚类结果（最多 1 个） ----------
    mean_points = []
    if cluster_points:
        mean_points = cluster_candidate_points(cluster_points)

    # ========== 只有 0 或 1 个聚点 ==========
    if len(mean_points) == 1:
        # 仅手指：直接按压/移动（无触控笔、无延时确认）
        avg_x, avg_y = convert_to_cartesian(mean_points[0][2], mean_points[0][1])
        current_time = time.time()
        dt = current_time - last_update_time
        last_update_time = current_time
        if dt > 0.05:
            dt = 0.05
        if not kf_2d_1.initialized:
            kf_2d_1.initialize_state(avg_x, avg_y)
        else:
            kf_2d_1.predict(dt)
            kf_2d_1.update(avg_x, avg_y)
        filt_x, filt_y = kf_2d_1.get_filtered_xy()
        sx, sy = transformer.map_lidar_to_screen(filt_x, filt_y)

        if not finger_is_pressed:
            transformer.send_report(0x00, sx, sy)  # 先移动光标（不按）
            transformer.send_report(0x01, sx, sy)  # 按下
            finger_is_pressed = True
        else:
            transformer.send_report(0x01, sx, sy)  # 移动（保持按下）
        last_touch_sx_1, last_touch_sy_1 = sx, sy
        return
        
    else:
        # ===== 无有效聚点：视为抬起 / 空闲 =====

        # ---------- 笔的抬起 (点1) ----------
        if is_pressed_1:
            transformer.send_report(0x00, last_touch_sx_1, last_touch_sy_1)
            is_pressed_1 = False
            transformer.send_report(0x00, 0, 0)
            kf_2d_1 = KalmanFilter2D()

        # ---------- 笔的抬起 (点2) ----------
        if is_pressed_2:
            transformer.send_report(0x00, last_touch_sx_2, last_touch_sy_2)
            is_pressed_2 = False
            transformer.send_report(0x00, 0, 0)
            kf_2d_2 = KalmanFilter2D()

        # 手指离开
        if finger_is_pressed:
            transformer.send_report(0x00, last_touch_sx_1, last_touch_sy_1)  # 抬起
            transformer.send_report(0x00, 0, 0)                              # 指针归零
            finger_is_pressed = False
            kf_2d_1 = KalmanFilter2D()            # 重置滤波器

        # 清空 finger-check 状态
        finger_check_buffer_count = 0
        finger_check_points = None

        press_pending_1 = False
        press_pending_2 = False
        return

RSSI_THRESHOLD = 10

def data_processing_thread(data_queue: queue.Queue, stop_event: threading.Event):
    """
    工作线程：包含以下功能
    1) state=0~3 : 校准流程
    2) state=4   : 将采集到的4个角写入 config.json，并调用 transformer.set_corners()
    3) state=5   : 持续处理数据，判断触摸位置并发送 HID
    """

    state = 0
    buffer = deque(maxlen=50)
    coordinates_list = []

    # 检查是否已有 config.json
    loaded_data = load_config()
    if loaded_data:
        print("✅ 发现 config.json，直接跳到 state=5，并加载映射参数")
        # 这里假设 loaded_data 顺序是 LT, RT, LB, RB
        # 或者可以根据 'state' 字段做索引
        # 下面只演示按顺序取
        LT = (loaded_data[0]["X"], loaded_data[0]["Y"])
        RT = (loaded_data[1]["X"], loaded_data[1]["Y"])
        LB = (loaded_data[2]["X"], loaded_data[2]["Y"])
        RB = (loaded_data[3]["X"], loaded_data[3]["Y"])
        transformer.set_corners(LT, RT, LB, RB)

        state = 5
    else:
        print("❌ 未发现 config.json，开始校准")
        state = 0

    # 为了演示，需要对提示语做简单的切换
    print_message = True

    # ------- 校准新逻辑专用变量 -------
    collecting      = False   # 是否已进入 1 s 等待阶段
    collect_deadline = 0.0    # time.time()，到点后用当前帧采样

    while not stop_event.is_set():
        try:
            point_data_array = data_queue.get(timeout=0.5)
        except queue.Empty:
            continue

        # ======= 处理不同 state 的逻辑 =======
        if state in {0, 1, 2, 3}:
            # 打印提示（只在进入新 state 时切换一次）
            if print_message:
                state_prompt = ["左上角", "右上角", "左下角", "右下角"][state]
                print(f"请点击屏幕{state_prompt} (state={state})")
                print_message = False

            # 当前 state 的 ROI 方位角范围
            state_ranges = {
                0: (9000, 10000),
                1: (26500, 27500),
                2: (13000, 15000),
                3: (21000, 23000)
            }
            min_az, max_az = state_ranges[state]

            if state in (0, 1):
                DIST_MIN, DIST_MAX = 900, 1100
            else:  # state in (2, 3)
                DIST_MIN, DIST_MAX = 1450, 1550

            # ---------- 1) 还没开始等待 ----------
            if not collecting:
                # 只需判断本帧里有没有 ROI 点即可
                roi_hit = any(
                    min_az < p['azimuth'] < max_az and
                    DIST_MIN < p['dist'] < DIST_MAX and
                    p['rssi'] >= RSSI_THRESHOLD
                    for p in point_data_array
                )
                if roi_hit:
                    collecting       = True
                    collect_deadline = time.time() + 1.0  # 等 1 秒
            # ---------- 2) 已在等待阶段 ----------
            else:
                if time.time() >= collect_deadline:
                    # 用当前帧进行采样
                    roi_points = [
                        (p['dist'], p['azimuth'])
                        for p in point_data_array
                        if min_az < p['azimuth'] < max_az and
                           DIST_MIN < p['dist'] < DIST_MAX and
                           p['rssi'] >= RSSI_THRESHOLD
                    ]

                    if len(roi_points) >= 4:                # 至少要有一点量
                        L = len(roi_points)
                        trimmed = roi_points[L//4 : L*3//4] # 去掉头尾 1/4
                        avg_dist, avg_az = compute_average(trimmed)
                        x, y = convert_to_cartesian(avg_dist, avg_az)
                        print(f"[State {state}] 采样 {L} 点, 去 ¼ 后均距={avg_dist:.1f} mm, 均方位={avg_az:.1f}")
                        print(f"[State {state}] → 笛卡尔: X={x:.2f}cm, Y={y:.2f}cm")

                        coordinates_list.append({"state": state, "X": x, "Y": y})

                        # 准备下一个角
                        state          += 1
                        collecting      = False
                        print_message   = True   # 触发下一个提示
                        buffer.clear()           # 已不再使用，但保持兼容
                # 若未到 1 秒，原地等待

        elif state == 4:
            # 已经收集完4个角，写入 config.json & 初始化映射
            # 如果之前没加载过 config.json，这时一定是第一次采集
            # coordinates_list 中有4条记录
            if not load_config():
                # 保存
                save_config(coordinates_list)

            # 无论是重新采集还是之前已存在的，都可以从 config.json 读一次
            loaded_data = load_config()
            if loaded_data and len(loaded_data) >= 4:
                # 设置四个角点
                LT = (loaded_data[0]["X"], loaded_data[0]["Y"])
                RT = (loaded_data[1]["X"], loaded_data[1]["Y"])
                LB = (loaded_data[2]["X"], loaded_data[2]["Y"])
                RB = (loaded_data[3]["X"], loaded_data[3]["Y"])
                transformer.set_corners(LT, RT, LB, RB)

                print("\n✅ 校准完毕！已写入 config.json，进入 state=5。")
            else:
                print("⚠️ config.json 数据不正确，无法设置四角。")

            state = 5

        elif state == 5:
            # 正常触摸检测，每帧都调用 point_data_processing
            point_data_processing(point_data_array)
