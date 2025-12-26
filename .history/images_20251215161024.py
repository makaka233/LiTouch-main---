import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.animation as animation
import time
import numpy as np
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

# --------------------------
# 核心修复：全局中文字体配置
# --------------------------
def setup_chinese_font():
    """配置中文字体，解决中文乱码问题"""
    try:
        # 1. 优先尝试系统中的中文字体（Windows/macOS/Linux通用）
        plt.rcParams['font.sans-serif'] = [
            'WenQuanYi Zen Hei',  # Linux
            'SimHei',             # Windows
            'Microsoft YaHei',    # Windows
            'PingFang SC',        # macOS
            'Arial Unicode MS'    # 通用备选
        ]
        # 2. 解决负号显示问题
        plt.rcParams['axes.unicode_minus'] = False
        print("中文字体配置成功")
    except Exception as e:
        print(f"中文字体配置警告: {str(e)}，将使用默认字体")
        # 备选方案：强制使用matplotlib自带字体
        plt.rcParams['font.sans-serif'] = ['DejaVu Sans', 'SimHei']
        plt.rcParams['axes.unicode_minus'] = False

# 初始化中文字体（程序启动时执行）
setup_chinese_font()

class TimestampCoordinateVisualizer:
    def __init__(self, csv_data, points_per_second=1, fig_size=(12, 8)):
        """
        时间戳坐标可视化器（适配您的CSV格式，已修复中文乱码）
        
        Parameters:
        - csv_data: DataFrame格式的CSV数据
        - points_per_second: 每秒显示的数据组数（控制速度，默认1）
        - fig_size: 图形窗口大小（默认(12,8)）
        """
        self.df = csv_data
        self.points_per_second = points_per_second
        self.fig_size = fig_size
        
        # 数据处理相关
        self.sorted_df = None
        self.current_second_idx = 0
        self.all_seconds = []
        self.second_data_groups = {}
        self.total_points = 0
        
        # 可视化相关
        self.fig, self.ax = None, None
        self.trace_line = None
        self.current_points = None
        self.history_points = None
        self.info_text = None
        self.x_history = []
        self.y_history = []
        
    def preprocess_data(self):
        """数据预处理：时间戳转换、排序、分组"""
        print("正在预处理数据...")
        
        # 转换时间戳为datetime格式
        self.df['时间戳'] = pd.to_datetime(self.df['时间戳'])
        
        # 按时间戳排序
        self.sorted_df = self.df.sort_values('时间戳').reset_index(drop=True)
        
        # 提取秒级时间戳用于分组（同一秒的数据同时显示）
        self.sorted_df['秒级时间'] = self.sorted_df['时间戳'].dt.strftime('%Y-%m-%d %H:%M:%S')
        
        # 按秒分组
        self.second_data_groups = dict(tuple(self.sorted_df.groupby('秒级时间')))
        self.all_seconds = sorted(self.second_data_groups.keys())
        
        # 统计数据信息
        self.total_points = len(self.sorted_df)
        total_seconds = len(self.all_seconds)
        
        print(f"数据预处理完成:")
        print(f"- 总数据点数: {self.total_points}")
        print(f"- 时间跨度: {total_seconds} 秒 ({self.all_seconds[0]} 至 {self.all_seconds[-1]})")
        print(f"- 坐标范围 - X: {self.sorted_df['X坐标(cm)'].min():.2f} ~ {self.sorted_df['X坐标(cm)'].max():.2f} cm")
        print(f"- 坐标范围 - Y: {self.sorted_df['Y坐标(cm)'].min():.2f} ~ {self.sorted_df['Y坐标(cm)'].max():.2f} cm")
        
        # 显示每秒的数据点数分布
        print(f"\n每秒数据点数分布:")
        for i, sec in enumerate(self.all_seconds[:5]):  # 显示前5秒
            count = len(self.second_data_groups[sec])
            print(f"  {sec}: {count} 个点")
        if len(self.all_seconds) > 5:
            print(f"  ... (共 {len(self.all_seconds)} 秒)")

    def init_visualization(self):
        """初始化可视化界面（已优化中文显示）"""
        print(f"\n初始化图形界面（显示速度：{self.points_per_second} 组/秒）...")
        
        # 创建图形
        self.fig, self.ax = plt.subplots(figsize=self.fig_size)
        
        # 设置图形标题和标签（中文已适配）
        self.ax.set_title(
            '坐标数据时间序列动态展示\n（同一秒数据同时显示，蓝色为历史轨迹，红色为当前秒数据）', 
            fontsize=16, pad=20, fontweight='bold'
        )
        self.ax.set_xlabel('X坐标 (cm)', fontsize=12, fontweight='bold')
        self.ax.set_ylabel('Y坐标 (cm)', fontsize=12, fontweight='bold')
        
        # 设置网格
        self.ax.grid(True, alpha=0.3, linestyle='--')
        
        # 计算坐标轴范围（留10%余量）
        x_min, x_max = self.sorted_df['X坐标(cm)'].min(), self.sorted_df['X坐标(cm)'].max()
        y_min, y_max = self.sorted_df['Y坐标(cm)'].min(), self.sorted_df['Y坐标(cm)'].max()
        
        x_margin = (x_max - x_min) * 0.1
        y_margin = (y_max - y_min) * 0.1
        
        self.ax.set_xlim(x_min - x_margin, x_max + x_margin)
        self.ax.set_ylim(y_min - y_margin, y_max + y_margin)
        
        # 初始化图形元素
        # 1. 历史轨迹线
        self.trace_line, = self.ax.plot([], [], 'b-', linewidth=2, alpha=0.7, label='历史轨迹')
        
        # 2. 历史点（浅色）
        self.history_points = self.ax.scatter([], [], c='lightblue', s=30, alpha=0.5, label='历史点')
        
        # 3. 当前秒点（红色突出）
        self.current_points = self.ax.scatter([], [], c='red', s=60, alpha=0.9, label='当前秒点')
        
        # 4. 信息文本框（中文已适配）
        self.info_text = self.ax.text(
            0.02, 0.98, '', transform=self.ax.transAxes,
            verticalalignment='top', horizontalalignment='left',
            bbox=dict(boxstyle='round,pad=0.5', facecolor='wheat', alpha=0.9),
            fontsize=10, fontweight='normal'
        )
        
        # 添加图例（中文已适配）
        self.ax.legend(loc='upper right', fontsize=10)
        
        # 调整布局（防止中文被截断）
        plt.tight_layout(pad=2.0)

    def update_frame(self, frame):
        """更新每一帧的显示内容"""
        # 检查是否已显示完所有数据
        if self.current_second_idx >= len(self.all_seconds):
            self.info_text.set_text(
                f'数据显示完成！\n'
                f'总数据点数: {self.total_points}\n'
                f'总时间跨度: {len(self.all_seconds)} 秒\n'
                f'显示速度: {self.points_per_second} 组/秒'
            )
            return self.trace_line, self.history_points, self.current_points, self.info_text
        
        # 获取当前秒的数据
        current_sec = self.all_seconds[self.current_second_idx]
        sec_data = self.second_data_groups[current_sec]
        
        # 提取当前秒的坐标
        current_x = sec_data['X坐标(cm)'].values
        current_y = sec_data['Y坐标(cm)'].values
        current_point_count = len(sec_data)
        
        # 更新历史数据
        self.x_history.extend(current_x)
        self.y_history.extend(current_y)
        accumulated_points = len(self.x_history)
        
        # 更新图形元素
        # 1. 历史轨迹线
        if len(self.x_history) > 1:
            self.trace_line.set_data(self.x_history, self.y_history)
        
        # 2. 历史点（只显示最近100个点，避免图形卡顿）
        if len(self.x_history) > 100:
            show_x = self.x_history[-100:]
            show_y = self.y_history[-100:]
        else:
            show_x = self.x_history
            show_y = self.y_history
        
        if show_x:
            self.history_points.set_offsets(np.c_[show_x, show_y])
        
        # 3. 当前秒点
        self.current_points.set_offsets(np.c_[current_x, current_y])
        
        # 4. 信息文本（中文已适配）
        self.info_text.set_text(
            f'当前时间: {current_sec}\n'
            f'当前秒点数: {current_point_count} 个\n'
            f'累计点数: {accumulated_points}/{self.total_points}\n'
            f'剩余时间: {len(self.all_seconds) - self.current_second_idx - 1} 秒\n'
            f'显示速度: {self.points_per_second} 组/秒'
        )
        
        # 控制显示速度
        time.sleep(1 / self.points_per_second)
        
        # 移动到下一秒
        self.current_second_idx += 1
        
        return self.trace_line, self.history_points, self.current_points, self.info_text

    def run_animation(self):
        """运行动态可视化"""
        try:
            # 1. 数据预处理
            self.preprocess_data()
            
            # 2. 初始化可视化
            self.init_visualization()
            
            # 3. 计算总帧数（每秒1帧 + 5帧结束画面）
            total_frames = len(self.all_seconds) + 5
            
            # 4. 创建动画
            anim = animation.FuncAnimation(
                self.fig, self.update_frame,
                frames=total_frames,
                interval=50,  # 帧间隔（毫秒）
                blit=True,
                repeat=False
            )
            
            # 5. 显示图形
            print("\n开始动态显示（关闭窗口可停止）...")
            plt.show()
            
        except Exception as e:
            print(f"运行出错: {str(e)}")
            raise e

# -----------------------------------------------------------------------------
# 主程序入口
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    # 1. 读取CSV数据（使用您提供的完整格式）
    # 方式1：从实际CSV文件读取（推荐）
    # df = pd.read_csv('your_file_path.csv')  # 替换为您的CSV文件路径
    
    # 方式2：从文本数据创建（用于测试，实际使用时注释）
    csv_text = """序号,X坐标(cm),Y坐标(cm),时间戳
1,-36.61,-250.12,2025-12-15 14:26:35
2,-38.52,-250.20,2025-12-15 14:26:35
3,-41.01,-250.13,2025-12-15 14:26:35
4,-37.97,-250.10,2025-12-15 14:26:35
5,-37.64,-250.13,2025-12-15 14:26:35
6,-38.75,-250.06,2025-12-15 14:26:35
7,-41.25,-249.92,2025-12-15 14:26:36
8,-39.83,-249.68,2025-12-15 14:26:36
9,-39.57,-249.72,2025-12-15 14:26:36
10,-38.77,-249.83,2025-12-15 14:26:36"""
    
    from io import StringIO
    df = pd.read_csv('1.csv')
    
    # 2. 配置可视化参数
    VISUAL_CONFIG = {
        'points_per_second': 2,  # 显示速度：每秒显示2组数据（可调整）
        'fig_size': (14, 10)     # 图形窗口大小
    }
    
    # 3. 创建并运行可视化器
    visualizer = TimestampCoordinateVisualizer(df, **VISUAL_CONFIG)
    visualizer.run_animation()