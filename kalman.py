# kalman.py
import numpy as np
import math

class KalmanFilter2D:
    """
    常速度模型，状态 [x, y, vx, vy]^T
    重点优化：手写低延迟 & 静止无抖
      - Q(dt) 自适应；稳健更新（大残差放大R/丢弃）
      - 协方差膨胀：位置/速度分开
      - 测量贴靠：低速自动降权
      - 前瞻：速度EMA + 自适应lead + 位移夹紧
    单位：与输入一致（你的工程里是厘米）
    """

    def __init__(
        # 动力学与测量
        self,
        accel_std: float = 200.0,   # cm/s^2
        meas_std:  float = 1.8,     # cm

        # 稳健
        robust_gate: float   = 5.5,
        robust_scale: float  = 1.3,
        drop_multiple: float = 8.0,

        # 协方差膨胀（分通道）
        cov_infl_pos: float = 3.2,   # 位置P膨胀倍数（>=1）
        cov_infl_vel: float = 1.2,   # 速度P膨胀倍数（>=1，别太大）

        # 贴靠
        snap_gain: float = 0.18,     # 高速贴靠基准增益
        v_quiet:   float = 8.0,      # cm/s，低于此判定“低速/静止”，自动降低贴靠与前瞻

        # 前瞻
        default_lead: float = 0.02,  # s，高速时最大前瞻
        vel_ema:      float = 0.35,  # 速度EMA系数(0~1)，越大越跟手
        max_pred_disp_cm: float = 0.6  # 单次前瞻位移上限（硬夹紧）
    ):
        # 状态与协方差
        self.X = np.zeros((4, 1), dtype=np.float32)
        self.P = np.eye(4, dtype=np.float32)

        self.H = np.array([[1, 0, 0, 0],
                           [0, 1, 0, 0]], dtype=np.float32)
        self.F = np.eye(4, dtype=np.float32)

        # 噪声
        self.accel_std = float(accel_std)
        self.meas_std  = float(meas_std)
        r = self.meas_std ** 2
        self.R_base = np.array([[r, 0.0],
                                [0.0, r]], dtype=np.float32)

        # 稳健
        self.robust_gate = float(robust_gate)
        self.robust_scale = float(robust_scale)
        self.drop_multiple = float(drop_multiple)

        # 膨胀与贴靠
        self.cov_infl_pos = float(max(1.0, cov_infl_pos))
        self.cov_infl_vel = float(max(1.0, cov_infl_vel))
        self.snap_gain = float(snap_gain)
        self.v_quiet = float(max(0.0, v_quiet))

        # 前瞻策略
        self.default_lead = float(max(0.0, default_lead))
        self.vel_ema = float(min(max(0.0, vel_ema), 1.0))
        self.max_pred_disp_cm = float(max(0.0, max_pred_disp_cm))

        # 平滑速度缓存（EMA）
        self._vx_s = 0.0
        self._vy_s = 0.0

        self.initialized = False

    def _Q_from_dt(self, dt: float) -> np.ndarray:
        dt2 = dt * dt
        dt3 = dt2 * dt
        dt4 = dt2 * dt2
        q = (self.accel_std ** 2)
        Q = np.array([
            [dt4/4.0,      0.0,  dt3/2.0,     0.0],
            [0.0,     dt4/4.0,      0.0,  dt3/2.0],
            [dt3/2.0,     0.0,     dt2,       0.0],
            [0.0,     dt3/2.0,      0.0,     dt2 ]
        ], dtype=np.float32) * q
        return Q

    def _speed_est(self) -> float:
        return float(math.hypot(self.X[2,0], self.X[3,0]))

    def _speed_smooth(self) -> float:
        return float(math.hypot(self._vx_s, self._vy_s))

    def predict(self, dt: float = 0.0083):
        if dt <= 0:
            dt = 1e-3

        # F
        self.F[0, 2] = dt
        self.F[1, 3] = dt

        # 预测
        self.X = self.F @ self.X
        self.P = self.F @ self.P @ self.F.T + self._Q_from_dt(dt)

        # 协方差分通道膨胀：Pxx, Pyy 放大；Pvv 只小幅放大
        if self.cov_infl_pos > 1.0 or self.cov_infl_vel > 1.0:
            # 位置方差
            self.P[0,0] *= self.cov_infl_pos
            self.P[1,1] *= self.cov_infl_pos
            # 速度方差
            self.P[2,2] *= self.cov_infl_vel
            self.P[3,3] *= self.cov_infl_vel

        # 更新速度EMA（用当前状态速度做观测）
        alpha = self.vel_ema
        self._vx_s = (1.0 - alpha) * self._vx_s + alpha * float(self.X[2,0])
        self._vy_s = (1.0 - alpha) * self._vy_s + alpha * float(self.X[3,0])

    def update(self, meas_x: float, meas_y: float):
        Z = np.array([[meas_x], [meas_y]], dtype=np.float32)

        y = Z - (self.H @ self.X)
        S = self.H @ self.P @ self.H.T + self.R_base
        try:
            S_inv = np.linalg.inv(S)
        except np.linalg.LinAlgError:
            S = S + np.eye(2, dtype=np.float32) * 1e-6
            S_inv = np.linalg.inv(S)

        d2 = float((y.T @ S_inv @ y)[0, 0])
        d = d2 ** 0.5

        if d > self.robust_gate * self.drop_multiple:
            return

        if d > self.robust_gate:
            scale = min(self.robust_scale, max(1.0, (d / self.robust_gate) ** 2))
            R_eff = self.R_base * scale
            S = self.H @ self.P @ self.H.T + R_eff
            S_inv = np.linalg.inv(S)

        K = self.P @ self.H.T @ S_inv
        self.X = self.X + K @ y
        I = np.eye(4, dtype=np.float32)
        self.P = (I - K @ self.H) @ self.P

        # 贴靠增益：低速时自动减小，避免把测量噪声引入状态
        v = self._speed_smooth()
        if self.snap_gain > 0.0:
            # 线性缩放：v>=v_quiet 时用满增益，低速时按比例降低到 ~0
            gain = self.snap_gain * min(1.0, v / max(1e-6, self.v_quiet))
            self.X[0, 0] = (1.0 - gain) * self.X[0, 0] + gain * meas_x
            self.X[1, 0] = (1.0 - gain) * self.X[1, 0] + gain * meas_y

        # 更新一次速度EMA（update后再融合一次）
        alpha = self.vel_ema
        self._vx_s = (1.0 - alpha) * self._vx_s + alpha * float(self.X[2,0])
        self._vy_s = (1.0 - alpha) * self._vy_s + alpha * float(self.X[3,0])

    def get_filtered_xy(self):
        return float(self.X[0, 0]), float(self.X[1, 0])

    # —— 自适应前瞻 + 位移夹紧（解决静止乱跳） ——
    def get_predicted_xy(self, lead_seconds: float):
        lead = float(max(0.0, lead_seconds))

        # 自适应lead：低速时衰减到0，高速接近默认
        v = self._speed_smooth()
        if self.v_quiet > 0.0:
            scale = min(1.0, v / self.v_quiet)  # v<<v_quiet -> ~0
        else:
            scale = 1.0
        lead_eff = lead * scale

        # 用平滑速度做前瞻
        dx = self._vx_s * lead_eff
        dy = self._vy_s * lead_eff

        # 位移夹紧（硬上限），防止低速噪声放大
        disp = math.hypot(dx, dy)
        if disp > self.max_pred_disp_cm and disp > 0.0:
            clip = self.max_pred_disp_cm / disp
            dx *= clip
            dy *= clip

        x = float(self.X[0, 0] + dx)
        y = float(self.X[1, 0] + dy)
        return x, y

    def get_filtered_xy_fast(self):
        return self.get_predicted_xy(self.default_lead)

    def initialize_state(self, x_init: float, y_init: float):
        self.X[0, 0] = x_init
        self.X[1, 0] = y_init
        self.X[2, 0] = 0.0
        self.X[3, 0] = 0.0
        self._vx_s = 0.0
        self._vy_s = 0.0
        self.initialized = True

    # 便捷调参
    def set_meas_std(self, meas_std: float):
        self.meas_std = float(meas_std)
        r = self.meas_std ** 2
        self.R_base = np.array([[r, 0.0],
                                [0.0, r]], dtype=np.float32)

    def set_accel_std(self, accel_std: float):
        self.accel_std = float(accel_std)

    def set_robust_params(self, robust_gate: float = None, robust_scale: float = None, drop_multiple: float = None):
        if robust_gate is not None:
            self.robust_gate = float(robust_gate)
        if robust_scale is not None:
            self.robust_scale = float(robust_scale)
        if drop_multiple is not None:
            self.drop_multiple = float(drop_multiple)

    def set_fast_tunings(
        self, cov_infl_pos: float = None, cov_infl_vel: float = None,
        snap_gain: float = None, default_lead: float = None,
        vel_ema: float = None, v_quiet: float = None, max_pred_disp_cm: float = None
    ):
        if cov_infl_pos is not None: self.cov_infl_pos = float(max(1.0, cov_infl_pos))
        if cov_infl_vel is not None: self.cov_infl_vel = float(max(1.0, cov_infl_vel))
        if snap_gain    is not None: self.snap_gain    = float(min(max(0.0, snap_gain), 1.0))
        if default_lead is not None: self.default_lead = float(max(0.0, default_lead))
        if vel_ema      is not None: self.vel_ema      = float(min(max(0.0, vel_ema), 1.0))
        if v_quiet      is not None: self.v_quiet      = float(max(0.0, v_quiet))
        if max_pred_disp_cm is not None: self.max_pred_disp_cm = float(max(0.0, max_pred_disp_cm))
