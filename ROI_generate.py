import time
import math
from typing import List, Tuple, Optional

import numpy as np
from config_utils import save_config

# ================== 可配置“宏” ==================
# 校准工具半径（单位：厘米）。若更换工具只需改这里。
CALIB_TOOL_RADIUS_CM: float = 1
CALIB_TOOL_RADIUS_MM: float = CALIB_TOOL_RADIUS_CM * 10.0
# ==============================================

RSSI_THRESHOLD = 80  # 与你原来的版本保持一致


def _convert_to_cartesian(dist_mm: float, azimuth_01deg: float) -> Tuple[float, float]:
    """
    将极坐标转换为笛卡尔坐标 (单位 cm)
    dist_mm        : 距离 (mm) —— 已包含距离偏置
    azimuth_01deg  : 方位角，0.01°为单位
    """
    azimuth_rad = math.radians(azimuth_01deg / 100.0)
    y_cm = dist_mm * math.cos(azimuth_rad) / 10.0
    x_cm = dist_mm * math.sin(azimuth_rad) / 10.0
    return x_cm, y_cm


class Calibrator:
    """
    20 点校准流程：

      - 采集顺序：1 → 2 → 3 → 4 → 5 → ... → 20
      - 拓扑（用于后续映射）：
            1   5   6   7   2
            8   9  10  11  12
           13  14  15  16  17
            3  18  19  20  4

    新增约束：
      - 每个点开始采集前，需要用户输入"yes"确认后才开始采集
      - 这样可以防止误判和确保校准点的准确性
    """

    def __init__(self):
        # state = 0..19 对应点 id = state+1
        self.state: int = 0
        self.done: bool = False
        self._print_flag: bool = True

        # 等待 / 采样阶段
        self._collecting: bool = False
        self._collect_deadline: float = 0.0
        self._sampling: bool = False
        self._waiting_confirmation: bool = True  # 初始状态：等待确认开始第一个点

        # 连续取样累计
        self._target_frames: int = 10
        self._frames_collected: int = 0
        self._accum_x: float = 0.0
        self._accum_y: float = 0.0

        # 结果坐标（按 id 存）
        self._coords: List[dict] = []

        # 屏幕全局 ROI：在 1~4 采完后由四角坐标推导
        self._screen_roi_ready: bool = False
        self._screen_roi: Optional[Tuple[float, float, float, float]] = None  # (Xmin, Xmax, Ymin, Ymax)

        # 旧的四个角的 azimuth / dist ROI（仍然保留）
        # 这里只用于点 1~4
        self._az_ranges = {
            0: (1000, 11000),   # 点 1：左上
            1: (25000, 27000),  # 点 2：右上
            2: (15000, 16000),  # 点 3：左下
            3: (20000, 21000),  # 点 4：右下
        }
        self._dist_ranges = {
            0: (800, 1300),
            1: (700, 1400),
            2: (2300, 2700),
            3: (2300, 2700),
        }

    @staticmethod
    def _point_name(pid: int) -> str:
        return f"点 {pid}"

    def _prompt_state(self):
        if self._print_flag:
            pid = self.state + 1
            print(f"准备校准 {self._point_name(pid)} (state={self.state})，请把工具放到对应位置。")
            self._print_flag = False

    # ---------- ROI 相关 ----------

    def _frame_has_points_in_corner_roi(self, frame) -> bool:
        """对 1~4 角点，使用旧的 azimuth/dist ROI 判断是否有点云。"""
        az_min, az_max = self._az_ranges[self.state]
        dist_min, dist_max = self._dist_ranges[self.state]
        for p in frame:
            d_mm = float(p["dist"]) + CALIB_TOOL_RADIUS_MM
            a_01 = float(p["azimuth"])
            if (az_min < a_01 < az_max) and (dist_min < d_mm < dist_max) and (p["rssi"] >= RSSI_THRESHOLD):
                return True
        return False

    def _frame_has_points_in_screen_roi(self, frame) -> bool:
        """对 5~20，使用屏幕全局 ROI（x,y 盒）判断是否有点云。"""
        if not self._screen_roi_ready or self._screen_roi is None:
            return False
        X_min, X_max, Y_min, Y_max = self._screen_roi
        for p in frame:
            d_mm = float(p["dist"]) + CALIB_TOOL_RADIUS_MM
            a_01 = float(p["azimuth"])
            x_cm, y_cm = _convert_to_cartesian(d_mm, a_01)
            if (X_min <= x_cm <= X_max) and (Y_min <= y_cm <= Y_max) and (p["rssi"] >= RSSI_THRESHOLD):
                return True
        return False

    def _ensure_screen_roi(self):
        """在 1~4 都采集完成后，根据四个点的 (x,y) 推导屏幕全局 ROI。"""
        if self._screen_roi_ready:
            return
        if len(self._coords) < 4:
            return

        xs = []
        ys = []
        for pid in (1, 2, 3, 4):
            for d in self._coords:
                if d["id"] == pid:
                    xs.append(d["X"])
                    ys.append(d["Y"])
                    break
        if len(xs) < 4:
            return

        # 严格使用 1~4 的包围框
        X_min = min(xs)
        X_max = max(xs)
        Y_min = min(ys)
        Y_max = max(ys)

        self._screen_roi = (X_min, X_max, Y_min, Y_max)
        self._screen_roi_ready = True
        print(f"📐 已根据 1~4 计算屏幕 ROI: X[{X_min:.2f},{X_max:.2f}] cm, Y[{Y_min:.2f},{Y_max:.2f}] cm")

    # ---------- 单帧采样 ----------
    def _sample_one_frame_current_point(self, frame) -> bool:
        """
        对当前 state 使用一帧数据采样一次：
          - 在当前点的 ROI 内筛选点
          - 按 RSSI 从高到低排序，取前 K 个（K<=5）
          - 用这 K 个点的极坐标均值计算一个代表 (x,y)
        成功则累加到 self._accum_x/_y，并增加 _frames_collected。
        """

        roi_points = []  # 每个元素: (dist_mm, azimuth_01deg, rssi)

        if self.state <= 3:
            # 角点：用 azimuth/dist 窗 + RSSI
            az_min, az_max = self._az_ranges[self.state]
            dist_min, dist_max = self._dist_ranges[self.state]
            for p in frame:
                d_mm = float(p["dist"]) + CALIB_TOOL_RADIUS_MM
                a_01 = float(p["azimuth"])
                rssi = int(p["rssi"])
                if (az_min < a_01 < az_max) and (dist_min < d_mm < dist_max) and (rssi >= RSSI_THRESHOLD):
                    roi_points.append((d_mm, a_01, rssi))
        else:
            # 5~20：用屏幕 ROI 的 x,y 盒 + RSSI
            if not self._screen_roi_ready or self._screen_roi is None:
                return False
            X_min, X_max, Y_min, Y_max = self._screen_roi
            for p in frame:
                d_mm = float(p["dist"]) + CALIB_TOOL_RADIUS_MM
                a_01 = float(p["azimuth"])
                rssi = int(p["rssi"])
                x_cm, y_cm = _convert_to_cartesian(d_mm, a_01)
                if (X_min <= x_cm <= X_max) and (Y_min <= y_cm <= Y_max) and (rssi >= RSSI_THRESHOLD):
                    roi_points.append((d_mm, a_01, rssi))

        # 点太少，直接判定这一帧无效
        if len(roi_points) < 3:
            return False

        # 按 RSSI 从高到低排序，只取前 K 个（最多 5 个）
        roi_points.sort(key=lambda t: t[2], reverse=True)
        K = min(5, len(roi_points))
        top_points = roi_points[:K]

        d_list = [t[0] for t in top_points]
        a_list = [t[1] for t in top_points]

        avg_dist = sum(d_list) / K

        # 角度均值仍然用 sin/cos 避免跨 180° 断点问题
        a_rad = [math.radians(a / 100.0) for a in a_list]
        avg_sin = sum(math.sin(a) for a in a_rad) / K
        avg_cos = sum(math.cos(a) for a in a_rad) / K
        center_az_rad = math.atan2(avg_sin, avg_cos)
        center_az_01deg = math.degrees(center_az_rad) * 100.0

        x_cm, y_cm = _convert_to_cartesian(avg_dist, center_az_01deg)

        self._accum_x += x_cm
        self._accum_y += y_cm
        self._frames_collected += 1

        pid = self.state + 1
        print(
            f"[Point {pid}] 采样帧 #{self._frames_collected}/{self._target_frames}："
            f"用 {K} 个最高 RSSI 点 → "
            f"d≈{avg_dist:.1f} mm, az≈{center_az_01deg:.1f} → X={x_cm:.2f}cm, Y={y_cm:.2f}cm"
        )

        return True

    def _wait_for_confirmation(self):
        """等待用户输入确认，返回是否确认"""
        pid = self.state + 1
        while True:
            user_input = input(f"[Point {pid}] 请将工具放置到指定位置，准备好后输入 'yes' 开始采集：").strip().lower()
            if user_input == 'yes':
                return True
            else:
                print("输入无效，请输入 'yes' 开始采集")

    def _finalize_current_point(self):
        """一个点采集完成（累计了若干帧），计算最终 (x,y) 并推进到下一点。"""
        if self._frames_collected == 0:
            return

        N = self._frames_collected
        avg_x = self._accum_x / N
        avg_y = self._accum_y / N
        pid = self.state + 1

        print(f"[Point {pid}] 最终均值（{N}帧）：X={avg_x:.2f}cm, Y={avg_y:.2f}cm")

        self._coords.append({"id": pid, "X": avg_x, "Y": avg_y})

        if pid == 4:
            self._ensure_screen_roi()

        # 下一点
        self.state += 1
        self._print_flag = True

        # 复位采样状态并设置为等待确认
        self._collecting = False
        self._sampling = False
        self._waiting_confirmation = True  # 下一个点需要先确认
        self._collect_deadline = 0.0
        self._frames_collected = 0
        self._accum_x = 0.0
        self._accum_y = 0.0

    # ---------- 主入口：每帧调用 ----------

    def feed_frame(self, point_data_array) -> None:
        """主循环每帧调用，用于推进 20 点校准状态机。"""
        if self.done:
            return

        if 0 <= self.state <= 19:
            # 先检查是否需要等待用户确认
            if self._waiting_confirmation:
                self._prompt_state()
                # 等待用户确认
                if self._wait_for_confirmation():
                    self._waiting_confirmation = False
                    pid = self.state + 1
                    print(f"[Point {pid}] 开始准备采集...")
                return

            # 正常的当前点流程
            self._prompt_state()
            pid = self.state + 1

            # 1) 未进入等待/采样：检测 ROI 命中则进入 1s 等待
            if not self._collecting and not self._sampling:
                if (self.state <= 3 and self._frame_has_points_in_corner_roi(point_data_array)) or \
                   (self.state >= 4 and self._frame_has_points_in_screen_roi(point_data_array)):
                    self._collecting = True
                    self._collect_deadline = time.time() + 1.0
                    self._frames_collected = 0
                    self._accum_x = 0.0
                    self._accum_y = 0.0
                    print(f"[Point {pid}] 检测到点云，等待稳定 1 秒...")

            # 2) 等待阶段：到点转入采样，并立刻记当前帧为第 1 帧
            elif self._collecting and not self._sampling:
                if time.time() >= self._collect_deadline:
                    self._collecting = False
                    self._sampling = True
                    print(f"[Point {pid}] 开始采样 {self._target_frames} 帧...")
                    self._sample_one_frame_current_point(point_data_array)

            # 3) 采样阶段：逐帧累计，直到满 N 帧
            elif self._sampling:
                if self._sample_one_frame_current_point(point_data_array):
                    if self._frames_collected >= self._target_frames:
                        self._finalize_current_point()
                        if self.state > 19:
                            return

        if self.state >= 20 and not self.done:
            # 写入 config.json 前，先把 6 号点替换为 5 和 7 的中点（如果三者都存在）
            if len(self._coords) >= 20:
                id_map = {d["id"]: d for d in self._coords}
                if 5 in id_map and 6 in id_map and 7 in id_map:
                    x5, y5 = id_map[5]["X"], id_map[5]["Y"]
                    x7, y7 = id_map[7]["X"], id_map[7]["Y"]
                    mid_x = (x5 + x7) / 2.0
                    mid_y = (y5 + y7) / 2.0
                    id_map[6]["X"] = mid_x
                    id_map[6]["Y"] = mid_y
                    print(f"🔧 调整 6 号点为 5 和 7 的中点：X={mid_x:.2f}cm, Y={mid_y:.2f}cm")

                coords_sorted = sorted(self._coords, key=lambda d: d["id"])
                data = {
                    "type": "grid20",
                    "points": coords_sorted
                }
                save_config(data)
                print("\n✅ 20 点校准完毕！已写入 config.json。")
            else:
                print("⚠️ 校准数据不足，未达到 20 个点，无法写入 config.json。")
            self.done = True

    def finished(self) -> bool:
        return self.done