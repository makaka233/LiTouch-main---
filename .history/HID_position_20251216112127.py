import sys
import csv
import time
import datetime
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QSlider, QLabel, 
                             QFileDialog, QSpinBox, QGroupBox)
from PyQt5.QtCore import (Qt, QTimer, QPointF, QThread, pyqtSignal, 
                          QDateTime, QRectF)
from PyQt5.QtGui import (QPainter, QPen, QBrush, QColor, QFont)

class HIDDataReader(QThread):
    """数据读取线程"""
    data_loaded = pyqtSignal(list)
    
    def __init__(self, file_path):
        super().__init__()
        self.file_path = file_path
        
    def run(self):
        """读取CSV文件中的HID数据"""
        hid_data = []
        try:
            with open(self.file_path, 'r', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)
                for row in reader:
                    try:
                        # 解析数据
                        index = int(row['序号'])
                        x = float(row['X坐标(像素)'])
                        y = float(row['Y坐标(像素)'])
                        timestamp = row['时间戳']
                        
                        # 转换时间戳
                        dt = datetime.datetime.strptime(timestamp, '%Y-%m-%d %H:%M:%S')
                        
                        hid_data.append({
                            'index': index,
                            'x': x,
                            'y': y,
                            'timestamp': dt
                        })
                    except (ValueError, KeyError) as e:
                        print(f"解析行数据出错: {e}")
                        continue
            
            self.data_loaded.emit(hid_data)
        except Exception as e:
            print(f"读取文件出错: {e}")
            self.data_loaded.emit([])

class TrajectoryWidget(QWidget):
    """轨迹绘制控件（适配4095x4095坐标系统）"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.hid_data = []  # HID数据
        self.current_index = 0  # 当前播放位置
        self.playback_speed = 1.0  # 播放速度
        self.is_playing = False  # 是否正在播放
        
        # 绘图相关
        self.trajectory_points = []  # 轨迹点列表
        self.physical_width = 4095  # 实际物理宽度
        self.physical_height = 4095  # 实际物理高度
        
        # 设置背景色
        self.setStyleSheet("background-color: #f0f0f0;")
        
        # 定时器（240Hz对应约4.166ms）
        self.timer = QTimer(self)
        self.timer.setInterval(int(1000 / 240))  # 基础间隔
        self.timer.timeout.connect(self.update_playback)
    
    def set_hid_data(self, data):
        """设置HID数据"""
        self.hid_data = data
        self.current_index = 0
        self.trajectory_points.clear()
        self.update()
    
    def set_playback_speed(self, speed):
        """设置播放速度"""
        self.playback_speed = speed
        # 调整定时器间隔
        base_interval = 1000 / 240
        new_interval = int(base_interval / self.playback_speed)
        self.timer.setInterval(max(1, new_interval))
    
    def play(self):
        """开始播放"""
        if not self.hid_data:
            return
        self.is_playing = True
        self.timer.start()
    
    def pause(self):
        """暂停播放"""
        self.is_playing = False
        self.timer.stop()
    
    def stop(self):
        """停止播放并重置"""
        self.is_playing = False
        self.timer.stop()
        self.current_index = 0
        self.trajectory_points.clear()
        self.update()
    
    def update_playback(self):
        """更新播放状态"""
        if not self.hid_data or self.current_index >= len(self.hid_data):
            self.pause()
            return
        
        # 获取当前点
        current_point = self.hid_data[self.current_index]
        # 验证坐标在有效范围内
        x = max(0, min(self.physical_width, current_point['x']))
        y = max(0, min(self.physical_height, current_point['y']))
        self.trajectory_points.append(QPointF(x, y))
        
        # 更新索引
        step = max(1, int(self.playback_speed))
        self.current_index += step
        
        # 限制索引范围
        if self.current_index >= len(self.hid_data):
            self.current_index = len(self.hid_data) - 1
        
        self.update()
    
    def paintEvent(self, event):
        """绘制轨迹（适配4095x4095坐标，Y轴向下为正）"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # 计算缩放比例（适配控件大小，保持4095x4095的比例）
        # 控件可用区域（留出边框）
        avail_width = self.width() - 60
        avail_height = self.height() - 80
        
        # 计算缩放比例，保持4095x4095的正方形比例
        scale = min(avail_width / self.physical_width, avail_height / self.physical_height)
        
        # 计算偏移量，使轨迹居中显示
        offset_x = (self.width() - self.physical_width * scale) / 2
        offset_y = (self.height() - self.physical_height * scale) / 2
        
        # ============= 关键修改：适配Y轴向下为正 =============
        # 平移并翻转Y轴（Qt默认Y轴向上，需要翻转以匹配物理坐标）
        painter.translate(offset_x, offset_y)
        # 翻转Y轴，使(0,0)在左上角，Y向下为正
        painter.scale(1, 1)  # X轴正常缩放
        # 注意：Qt的坐标原点在左上角，Y轴向下本身就是正方向，无需额外翻转
        
        # 绘制坐标网格背景
        # 绘制外框
        pen_outer = QPen(QColor(180, 180, 180), 2, Qt.SolidLine)
        painter.setPen(pen_outer)
        painter.drawRect(0, 0, self.physical_width * scale, self.physical_height * scale)
        
        # 绘制网格线（每500像素一条）
        pen_grid = QPen(QColor(220, 220, 220), 1, Qt.DotLine)
        painter.setPen(pen_grid)
        grid_step = 500  # 网格步长
        for x in range(0, self.physical_width + 1, grid_step):
            painter.drawLine(x * scale, 0, x * scale, self.physical_height * scale)
        for y in range(0, self.physical_height + 1, grid_step):
            painter.drawLine(0, y * scale, self.physical_width * scale, y * scale)
        
        # 绘制轨迹线
        if len(self.trajectory_points) > 1:
            pen_trajectory = QPen(QColor(0, 120, 215), 2, Qt.SolidLine)
            painter.setPen(pen_trajectory)
            for i in range(1, len(self.trajectory_points)):
                p1 = self.trajectory_points[i-1]
                p2 = self.trajectory_points[i]
                painter.drawLine(
                    p1.x() * scale, p1.y() * scale,
                    p2.x() * scale, p2.y() * scale
                )
        
        # 绘制当前点
        if self.trajectory_points:
            current_p = self.trajectory_points[-1]
            pen_current = QPen(QColor(220, 0, 0), 2, Qt.SolidLine)
            brush_current = QBrush(QColor(220, 0, 0), Qt.SolidPattern)
            painter.setPen(pen_current)
            painter.setBrush(brush_current)
            painter.drawEllipse(
                current_p.x() * scale - 5, current_p.y() * scale - 5,
                10, 10
            )
        
        # 绘制坐标原点和最大值标注
        painter.resetTransform()
        painter.setPen(QColor(80, 80, 80))
        painter.setFont(QFont("Arial", 9))
        
        # 原点标注 (0,0)
        painter.drawText(offset_x - 30, offset_y + 15, "(0,0)")
        # 右上角标注 (4095,0)
        painter.drawText(offset_x + self.physical_width * scale + 5, offset_y + 15, "(4095,0)")
        # 左下角标注 (0,4095)
        painter.drawText(offset_x - 30, offset_y + self.physical_height * scale + 25, "(0,4095)")
        # 右下角标注 (4095,4095)
        painter.drawText(offset_x + self.physical_width * scale + 5, offset_y + self.physical_height * scale + 25, "(4095,4095)")
        
        # 绘制信息文本
        painter.setPen(QColor(50, 50, 50))
        painter.setFont(QFont("Arial", 10))
        
        # 绘制当前位置信息
        info_text = f"当前点: {self.current_index}/{len(self.hid_data)}"
        if self.trajectory_points:
            last_p = self.trajectory_points[-1]
            info_text += f" | 物理坐标: ({last_p.x():.0f}, {last_p.y():.0f})"
        
        painter.drawText(20, 25, info_text)
        
        # 绘制播放状态
        status = "播放中" if self.is_playing else "已暂停"
        painter.drawText(self.width() - 100, 25, f"状态: {status}")
        
        # 绘制缩放比例
        painter.drawText(20, self.height() - 15, f"缩放比例: 1:{int(1/scale) if scale < 1 else scale:.1f} | 物理区域: 4095×4095像素")

class HIDTrajectoryViewer(QMainWindow):
    """主窗口"""
    def __init__(self):
        super().__init__()
        self.setWindowTitle("HID设备控制点轨迹可视化 (4095×4095)")
        self.setGeometry(100, 100, 1200, 900)
        
        # 创建中心控件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 创建布局
        main_layout = QVBoxLayout(central_widget)
        
        # 控制面板
        control_group = QGroupBox("控制面板")
        control_layout = QHBoxLayout(control_group)
        
        # 打开文件按钮
        self.open_btn = QPushButton("打开CSV文件")
        self.open_btn.clicked.connect(self.open_file)
        control_layout.addWidget(self.open_btn)
        
        # 播放控制按钮
        self.play_btn = QPushButton("播放")
        self.play_btn.clicked.connect(self.play_trajectory)
        control_layout.addWidget(self.play_btn)
        
        self.pause_btn = QPushButton("暂停")
        self.pause_btn.clicked.connect(self.pause_trajectory)
        control_layout.addWidget(self.pause_btn)
        
        self.stop_btn = QPushButton("停止")
        self.stop_btn.clicked.connect(self.stop_trajectory)
        control_layout.addWidget(self.stop_btn)
        
        # 速度调节
        speed_label = QLabel("播放速度:")
        control_layout.addWidget(speed_label)
        
        self.speed_slider = QSlider(Qt.Horizontal)
        self.speed_slider.setRange(1, 10)
        self.speed_slider.setValue(1)
        self.speed_slider.setFixedWidth(150)
        self.speed_slider.valueChanged.connect(self.update_speed)
        control_layout.addWidget(self.speed_slider)
        
        self.speed_label = QLabel("1.0x")
        control_layout.addWidget(self.speed_label)
        
        # 数据信息
        self.data_info = QLabel("数据量: 0 点 | 物理区域: 4095×4095像素 (左上0,0)")
        control_layout.addWidget(self.data_info)
        
        main_layout.addWidget(control_group)
        
        # 轨迹绘制区域
        self.trajectory_widget = TrajectoryWidget()
        main_layout.addWidget(self.trajectory_widget)
        
        # 数据读取线程
        self.data_reader = None
    
    def open_file(self):
        """打开CSV文件"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择HID数据文件", "", "CSV文件 (*.csv);;所有文件 (*.*)"
        )
        
        if file_path:
            # 停止当前播放
            self.stop_trajectory()
            
            # 创建并启动数据读取线程
            self.data_reader = HIDDataReader(file_path)
            self.data_reader.data_loaded.connect(self.on_data_loaded)
            self.data_reader.start()
    
    def on_data_loaded(self, data):
        """数据加载完成回调"""
        self.trajectory_widget.set_hid_data(data)
        
        # 显示数据信息
        info_text = f"数据量: {len(data)} 点 | 物理区域: 4095×4095像素 (左上0,0)"
        if data:
            # 显示数据时间范围
            start_time = data[0]['timestamp']
            end_time = data[-1]['timestamp']
            duration = end_time - start_time
            
            # 计算坐标范围
            min_x = min([p['x'] for p in data])
            max_x = max([p['x'] for p in data])
            min_y = min([p['y'] for p in data])
            max_y = max([p['y'] for p in data])
            
            info_text = (
                f"数据量: {len(data)} 点 | 时间范围: {start_time} - {end_time} | 时长: {duration} "
                f"| 坐标范围: X[{min_x:.0f},{max_x:.0f}] Y[{min_y:.0f},{max_y:.0f}]"
            )
        
        self.data_info.setText(info_text)
    
    def play_trajectory(self):
        """播放轨迹"""
        self.trajectory_widget.play()
        self.play_btn.setEnabled(False)
        self.pause_btn.setEnabled(True)
    
    def pause_trajectory(self):
        """暂停轨迹"""
        self.trajectory_widget.pause()
        self.play_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
    
    def stop_trajectory(self):
        """停止轨迹"""
        self.trajectory_widget.stop()
        self.play_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
    
    def update_speed(self):
        """更新播放速度"""
        speed = self.speed_slider.value()
        self.trajectory_widget.set_playback_speed(speed)
        self.speed_label.setText(f"{speed}.0x")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    
    # 设置高DPI支持
    if hasattr(Qt, 'AA_EnableHighDpiScaling'):
        app.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    if hasattr(Qt, 'AA_UseHighDpiPixmaps'):
        app.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    
    window = HIDTrajectoryViewer()
    window.show()
    
    sys.exit(app.exec_())