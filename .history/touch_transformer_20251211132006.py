# touch_transformer.py

import math
import struct
import os
import threading
import queue
import atexit
import numpy as np

HID_DEVICE = "/dev/hidg0"
MAX_COORD = 4095


class TouchTransformer:
    """
    将激光雷达坐标 (x, y) 转换为触摸屏(0~4095, 0~4095) 并通过 HID 发送。

    两级映射策略：

      1) 基础四点单应映射：
           使用屏幕四角 (1,2,3,4) 拟合一个世界→(u,v) 的 3x3 单应矩阵 H，
           得到初始 (u0,v0)。

      2) 20 点分段修正（如果存在 20 点校准数据）：
           按 4×3 网格定义 20 点：
               1   5   6   7   2
               8   9  10  11  12
              13  14  15  16  17
               3  18  19  20  4
           给每个点一个“理想 uv”（按网格均匀划分），
           比较单应映射结果 uv_h 与理想 uv，得到 Δu, Δv。
           运行时先用 H 得到 (u0,v0)，确定所在 cell，
           对 cell 四个顶点的 Δu/Δv 做双线性插值，得到 (Δu*,Δv*)，
           最终 u = clamp(u0 + Δu*), v = clamp(v0 + Δv*)。

    HID 报文格式（7 字节）：
      Byte 0: Contact Count (0 or 1)
      Byte 1: Contact ID   (单指固定 0)
      Byte 2: State bits   (bit0=TipSwitch, bit1=InRange)
      Byte 3: X LSB
      Byte 4: X MSB
      Byte 5: Y LSB
      Byte 6: Y MSB
    """

    def __init__(self):
        # 校准数据
        self.LT = None
        self.RT = None
        self.LB = None
        self.RB = None
        self.invM = None  # 仅作为“已校准”标记（兼容旧逻辑）

        # 四点单应矩阵：世界(x,y,1) → (u,v,1)
        self._H_w2uv = None

        # 20 点网格修正常量
        self._grid20_enabled = False
        # 4 行 5 列：每个节点对应一个 Δu, Δv
        self._du_grid = None  # shape (4,5)
        self._dv_grid = None  # shape (4,5)

        # —— HID 持久 FD + 写线程 —— #
        # Windows系统不支持O_CLOEXEC和Linux HID设备路径，暂时注释
        # self._fd = os.open(HID_DEVICE, os.O_WRONLY | os.O_CLOEXEC)
        # self._q = queue.Queue(maxsize=1)
        # self._stop = threading.Event()
        # self._writer_thread = threading.Thread(target=self._writer, daemon=True)
        # self._writer_thread.start()
        atexit.register(self.close)

    # ==================== 校准相关 ====================

    def set_corners(self, lt, rt, lb, rb):
        """
        设置屏幕四角（单位 cm），并计算世界→(u,v) 的单应矩阵。
        四点约定：
          LT -> (u,v)=(0,0)
          RT -> (1,0)
          RB -> (1,1)
          LB -> (0,1)
        """
        self.LT, self.RT, self.LB, self.RB = lt, rt, lb, rb

        src = np.array([
            [lt[0], lt[1]],
            [rt[0], rt[1]],
            [rb[0], rb[1]],
            [lb[0], lb[1]],
        ], dtype=np.float64)
        dst = np.array([
            [0.0, 0.0],
            [1.0, 0.0],
            [1.0, 1.0],
            [0.0, 1.0],
        ], dtype=np.float64)

        H = _compute_homography(src, dst)
        if H is None:
            raise ValueError("四角点退化，无法求单应映射。")

        self._H_w2uv = H
        self.invM = True  # 仅作“已校准”标记

        # 简单平行四边形一致性提示
        Hx, Hy = (rt[0] - lt[0], rt[1] - lt[1])
        Vx, Vy = (lb[0] - lt[0], lb[1] - lt[1])
        rb_par = (lt[0] + Hx + Vx, lt[1] + Hy + Vy)
        if (abs(rb_par[0] - rb[0]) > 2.0) or (abs(rb_par[1] - rb[1]) > 2.0):
            print("ℹ️ 提示：四角点不是严格平行四边形，已使用四点单应映射（这是预期的更鲁棒行为）。")

        # 四点设置后，暂时关闭 grid20 修正（直到 set_grid20 调用）
        self._grid20_enabled = False
        self._du_grid = None
        self._dv_grid = None

    def _world_to_uv_homography(self, x_lidar, y_lidar):
        """仅通过四点单应矩阵计算基础 uv。"""
        if self._H_w2uv is None:
            return 0.0, 0.0
        H = self._H_w2uv
        vec = np.array([x_lidar, y_lidar, 1.0], dtype=np.float64)
        uvw = H @ vec
        w = uvw[2] if uvw[2] != 0.0 else 1e-12
        u = uvw[0] / w
        v = uvw[1] / w
        return float(u), float(v)

    def set_grid20(self, points):
        """
        配置 20 点网格修正。
        :param points: list[{"id":1..20, "X":..., "Y":...}]
        要求：1,2,3,4 为四角，其余为内部点，拓扑为：

            1   5   6   7   2
            8   9  10  11  12
           13  14  15  16  17
            3  18  19  20  4

        本函数会：
          1) 从 points 中提取四角坐标，调用 set_corners()
          2) 为每个节点计算“理想 uv”和“单应 uv”，得到 Δu,Δv
          3) 保存 4×5 的 Δu/Δv 网格，用于运行时分段修正
        """
        if points is None or len(points) < 4:
            print("⚠️ set_grid20 收到的点数不足，忽略。")
            return

        # 先按 id 索引，方便查找
        id2pt = {int(d["id"]): (float(d["X"]), float(d["Y"])) for d in points if "id" in d}

        # 1) 四角：1,2,3,4
        for corner_id in (1, 2, 3, 4):
            if corner_id not in id2pt:
                print(f"⚠️ set_grid20 缺少角点 id={corner_id}，网格修正禁用。")
                return

        lt = id2pt[1]   # 左上
        rt = id2pt[2]   # 右上
        lb = id2pt[3]   # 左下
        rb = id2pt[4]   # 右下
        self.set_corners(lt, rt, lb, rb)

        # 2) 构建 4×5 网格节点的 id 布局
        # 行 0..3, 列 0..4
        # 拓扑：
        #   row0: 1,5,6,7,2
        #   row1: 8,9,10,11,12
        #   row2:13,14,15,16,17
        #   row3:3,18,19,20,4
        id_grid = np.array([
            [1, 5, 6, 7, 2],
            [8, 9, 10, 11, 12],
            [13, 14, 15, 16, 17],
            [3, 18, 19, 20, 4],
        ], dtype=int)

        du = np.zeros((4, 5), dtype=np.float64)
        dv = np.zeros((4, 5), dtype=np.float64)

        for r in range(4):
            for c in range(5):
                pid = int(id_grid[r, c])
                if pid not in id2pt:
                    print(f"⚠️ set_grid20: points 中缺少 id={pid}，跳过该节点。")
                    continue
                x_w, y_w = id2pt[pid]

                # 理想 uv：u=c/4, v=r/3
                u_ideal = c / 4.0
                v_ideal = r / 3.0

                u_h, v_h = self._world_to_uv_homography(x_w, y_w)

                du[r, c] = u_ideal - u_h
                dv[r, c] = v_ideal - v_h

        self._du_grid = du
        self._dv_grid = dv
        self._grid20_enabled = True

        print("✅ 20 点网格修正已启用。")

    # ==================== 映射：雷达到屏幕 ====================

    def map_lidar_to_screen(self, x_lidar, y_lidar):
        """
        使用：
          - 四点单应 + （若有）20 点局部修正
        映射到 0..4095 的屏幕坐标。
        """
        if self._H_w2uv is None:
            # 未校准，直接返回 0,0
            return 0, 0

        # 1) 四点单应得到基础 uv
        u0, v0 = self._world_to_uv_homography(x_lidar, y_lidar)

        # 2) 如果有 grid20 修正，则在 cell 内双线性插值 Δu/Δv
        if self._grid20_enabled and self._du_grid is not None and self._dv_grid is not None:
            # uv 在全局 0..1 范围；先不 clamp，用 cell 定位后再 clamp
            # 4×3 cell：u 方向分 4 段，v 方向分 3 段
            # cell 索引：cu=0..3, cv=0..2
            # 本地坐标：su,sv ∈ [0,1]
            # u = (cu + su)/4, v = (cv + sv)/3

            # 限制 uv 到 [0,1]，避免极端情况越界
            u_cl = max(0.0, min(1.0, u0))
            v_cl = max(0.0, min(1.0, v0))

            cu = int(math.floor(u_cl * 4.0))
            cv = int(math.floor(v_cl * 3.0))
            if cu < 0:
                cu = 0
            elif cu > 3:
                cu = 3
            if cv < 0:
                cv = 0
            elif cv > 2:
                cv = 2

            su = u_cl * 4.0 - cu
            sv = v_cl * 3.0 - cv

            # cell 四个顶点在 du/dv 网格中的索引：
            #   (cv,   cu  ) → (0,0)
            #   (cv,   cu+1) → (1,0)
            #   (cv+1, cu  ) → (0,1)
            #   (cv+1, cu+1) → (1,1)
            du00 = self._du_grid[cv, cu]
            du10 = self._du_grid[cv, cu + 1]
            du01 = self._du_grid[cv + 1, cu]
            du11 = self._du_grid[cv + 1, cu + 1]

            dv00 = self._dv_grid[cv, cu]
            dv10 = self._dv_grid[cv, cu + 1]
            dv01 = self._dv_grid[cv + 1, cu]
            dv11 = self._dv_grid[cv + 1, cu + 1]

            # 双线性插值
            du_interp = (1 - su) * (1 - sv) * du00 + su * (1 - sv) * du10 + \
                        (1 - su) * sv * du01 + su * sv * du11
            dv_interp = (1 - su) * (1 - sv) * dv00 + su * (1 - sv) * dv10 + \
                        (1 - su) * sv * dv01 + su * sv * dv11

            u = u0 + du_interp
            v = v0 + dv_interp
        else:
            u, v = u0, v0

        # 最终 clamp 到 [0,1]
        if u < 0.0:
            u = 0.0
        elif u > 1.0:
            u = 1.0
        if v < 0.0:
            v = 0.0
        elif v > 1.0:
            v = 1.0

        x_screen = int(u * MAX_COORD)
        y_screen = int(v * MAX_COORD)
        return x_screen, y_screen

    # ==================== HID 写入 ====================

    def _writer(self):
        """
        独立写线程：只在报告变化时写入，减少系统调用与 USB 抖动。
        每次写入 7 字节 HID 报告。
        """
        last = None
        while not self._stop.is_set():
            try:
                report = self._q.get(timeout=0.1)
            except queue.Empty:
                continue
            if report != last:
                os.write(self._fd, report)
                last = report

    def send_report(self, pressed, x, y):
        """
        发送 HID 触摸报告（非阻塞）：压入队列，写线程去写。
        pressed: 0x01/0x00 或 True/False
        x, y: 触摸屏坐标(0~4095)
        """
        p = 0x01 if (pressed == 1 or pressed is True) else 0x00

        if p == 0x01:
            contact_count = 1
            contact_id = 0
            state = 0x03

            x = 0 if x < 0 else (MAX_COORD if x > MAX_COORD else int(x))
            y = 0 if y < 0 else (MAX_COORD if y > MAX_COORD else int(y))
        else:
            contact_count = 0
            contact_id = 0
            state = 0x00
            x = 0
            y = 0

        x_low = x & 0xFF
        x_high = (x >> 8) & 0xFF
        y_low = y & 0xFF
        y_high = (y >> 8) & 0xFF

        report = struct.pack(
            "BBBBBBB",
            contact_count & 0xFF,
            contact_id & 0xFF,
            state & 0xFF,
            x_low, x_high,
            y_low, y_high
        )

        if self._q.full():
            try:
                self._q.get_nowait()
            except queue.Empty:
                pass
        try:
            self._q.put_nowait(report)
        except queue.Full:
            pass

    def close(self):
        try:
            # 检查是否存在_stop和_fd变量
            if hasattr(self, '_stop') and not self._stop.is_set():
                self._stop.set()
            if hasattr(self, '_fd'):
                os.close(self._fd)
        except Exception:
            pass


def _compute_homography(src_xy: np.ndarray, dst_uv: np.ndarray):
    """
    通过四对对应点拟合单应（DLT）。src_xy: (4,2)，dst_uv: (4,2)
    返回 H (3x3)，使得 [u v 1]^T ∝ H @ [x y 1]^T
    """
    if src_xy.shape != (4, 2) or dst_uv.shape != (4, 2):
        return None

    A = []
    for (x, y), (u, v) in zip(src_xy, dst_uv):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y, -u])
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y, -v])
    A = np.asarray(A, dtype=np.float64)

    try:
        _, _, Vt = np.linalg.svd(A)
        h = Vt[-1, :]
        H = h.reshape(3, 3)
        if abs(H[2, 2]) < 1e-12:
            H = H / (np.linalg.norm(H) + 1e-12)
        else:
            H = H / H[2, 2]
        return H
    except Exception:
        return None
