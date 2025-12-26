import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
import matplotlib.dates as mdates
from datetime import datetime
import numpy as np
import tkinter as tk
from tkinter import filedialog

class HIDVisualizer:
    def __init__(self, file_path=None):
        # 设置中文显示
        plt.rcParams["font.family"] = ["SimHei", "WenQuanYi Micro Hei", "Heiti TC"]
        plt.rcParams["axes.unicode_minus"] = False  # 解决负号显示问题
        
        # 数据相关
        self.data = None
        self.fig, self.ax = plt.subplots(figsize=(10, 8))
        self.current_point = None
        self.trail_line = None
        self.trail_points = []
        self.animation = None
        self.frame_interval = 1000 / 240  # 240Hz对应的帧间隔(ms)
        
        # 如果提供了文件路径则直接加载，否则弹出文件选择
        if file_path:
            self.load_data(file_path)
        else:
            self.load_data_dialog()

    def load_data_dialog(self):
        """弹出文件选择对话框"""
        root = tk.Tk()
        root.withdraw()  # 隐藏主窗口
        file_path = filedialog.askopenfilename(
            title="选择HID数据CSV文件",
            filetypes=[("CSV文件", "*.csv"), ("所有文件", "*.*")]
        )
        if file_path:
            self.load_data(file_path)
        else:
            raise ValueError("未选择数据文件")

    def load_data(self, file_path):
        """加载HID数据并转换时间戳"""
        try:
            self.data = pd.read_csv(
                file_path,
                parse_dates=["时间戳"],
                date_parser=lambda x: datetime.strptime(x, "%Y-%m-%d %H:%M:%S")
            )
            # 确保坐标是数值类型
            self.data["X坐标(像素)"] = pd.to_numeric(self.data["X坐标(像素)"])
            self.data["Y坐标(像素)"] = pd.to_numeric(self.data["Y坐标(像素)"])
            print(f"成功加载数据：{len(self.data)}条记录，频率约240Hz")
        except Exception as e:
            raise ValueError(f"数据加载失败：{str(e)}")

    def init_visualization(self):
        """初始化可视化界面"""
        # 设置坐标轴范围（根据数据动态调整）
        x_min, x_max = self.data["X坐标(像素)"].min() - 100, self.data["X坐标(像素)"].max() + 100
        y_min, y_max = self.data["Y坐标(像素)"].min() - 100, self.data["Y坐标(像素)"].max() + 100
        
        # 反转Y轴（模拟屏幕坐标，原点在左上角）
        self.ax.set_ylim(y_max, y_min)
        self.ax.set_xlim(x_min, x_max)
        
        self.ax.set_xlabel("X坐标(像素)")
        self.ax.set_ylabel("Y坐标(像素)")
        self.ax.set_title("HID坐标运动轨迹可视化 (240Hz)")
        self.ax.grid(True, linestyle='--', alpha=0.7)
        
        # 初始化轨迹线和当前点
        self.trail_line, = self.ax.plot([], [], 'b-', alpha=0.6, linewidth=1.5, label="轨迹")
        self.current_point, = self.ax.plot([], [], 'ro', markersize=8, label="当前位置")
        self.ax.legend()
        
        return self.trail_line, self.current_point

    def update_frame(self, frame):
        """更新每一帧的显示"""
        if frame >= len(self.data):
            return self.trail_line, self.current_point
        
        # 获取当前帧数据
        row = self.data.iloc[frame]
        x = row["X坐标(像素)"]
        y = row["Y坐标(像素)"]
        
        # 更新轨迹点列表
        self.trail_points.append((x, y))
        # 限制轨迹长度（可选，防止内存占用过大）
        if len(self.trail_points) > 1000:
            self.trail_points.pop(0)
        
        # 更新轨迹线
        xs, ys = zip(*self.trail_points)
        self.trail_line.set_data(xs, ys)
        
        # 更新当前点
        self.current_point.set_data(x, y)
        
        # 在标题显示当前帧信息
        self.ax.set_title(
            f"HID坐标运动轨迹可视化 (240Hz) | 帧: {frame+1}/{len(self.data)} "
            f"| 坐标: ({x:.0f}, {y:.0f})"
        )
        
        return self.trail_line, self.current_point

    def start_visualization(self):
        """启动动画"""
        if self.data is None:
            raise ValueError("没有加载数据，请先加载HID数据文件")
        
        self.animation = FuncAnimation(
            self.fig,
            self.update_frame,
            frames=len(self.data),
            init_func=self.init_visualization,
            interval=self.frame_interval,
            blit=True,
            repeat=False  # 播放一次后停止
        )
        plt.show()

if __name__ == "__main__":
    try:
        # 可以直接指定文件路径，如：HIDVisualizer("hid_data.csv")
        visualizer = HIDVisualizer('1.csv')
        visualizer.start_visualization()
    except Exception as e:
        print(f"程序出错：{str(e)}")