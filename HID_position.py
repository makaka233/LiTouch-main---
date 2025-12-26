import sys
import csv
import math
import datetime
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QSlider, QLabel, 
                             QFileDialog, QGroupBox, QTableWidget, QTableWidgetItem,
                             QSplitter, QFrame, QMessageBox, QSpinBox, QHeaderView)
from PyQt5.QtCore import (Qt, QTimer, QPointF, QThread, pyqtSignal, 
                          QDateTime, QRectF)
from PyQt5.QtGui import (QPainter, QPen, QBrush, QColor, QFont, QPolygonF)

# ========== 关键修复1：在创建QApplication前设置高DPI属性 ==========
if hasattr(Qt, 'AA_EnableHighDpiScaling'):
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
if hasattr(Qt, 'AA_UseHighDpiPixmaps'):
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

# 物理参数配置（仅保留像素相关）
PHYSICAL_AREA_PIXEL = 4095  # 像素区域大小

class HIDDataReader(QThread):
    """数据读取线程（仅处理像素坐标）"""
    data_loaded = pyqtSignal(list)
    
    def __init__(self, file_path):
        super().__init__()
        self.file_path = file_path
        
    def run(self):
        """读取CSV文件中的HID数据（仅解析像素坐标）"""
        hid_data = []
        file_format = None  # 'simple' 或 'extended'
        
        try:
            with open(self.file_path, 'r', encoding='utf-8') as csvfile:
                # 先读取表头，判断文件格式
                reader = csv.DictReader(csvfile)
                headers = reader.fieldnames
                
                # 判断文件格式
                if '类型' in headers and '像素X坐标' in headers:
                    file_format = 'extended'  # 扩展格式
                elif 'X坐标(像素)' in headers and 'Y坐标(像素)' in headers:
                    file_format = 'simple'  # 简单格式
                else:
                    print(f"不支持的文件格式，表头: {headers}")
                    self.data_loaded.emit([])
                    return
                
                # 重新读取数据
                csvfile.seek(0)
                reader = csv.DictReader(csvfile)
                
                for row in reader:
                    try:
                        point_data = {}
                        
                        if file_format == 'extended':
                            # 解析扩展格式（提取像素坐标）
                            point_data['index'] = int(row.get('序号', 0))
                            point_data['type'] = row.get('类型', 'POS')
                            point_data['pixel_x'] = int(float(row.get('像素X坐标', 0)))
                            point_data['pixel_y'] = int(float(row.get('像素Y坐标', 0)))
                            timestamp_str = row.get('保存时间', row.get('时间戳', ''))
                            
                        else:  # simple format
                            # 解析简单格式（仅像素坐标）
                            point_data['index'] = int(row.get('序号', 0))
                            point_data['type'] = 'POS'
                            point_data['pixel_x'] = int(float(row.get('X坐标(像素)', 0)))
                            point_data['pixel_y'] = int(float(row.get('Y坐标(像素)', 0)))
                            timestamp_str = row.get('时间戳', '')
                        
                        # 验证像素坐标范围
                        point_data['pixel_x'] = max(0, min(PHYSICAL_AREA_PIXEL, point_data['pixel_x']))
                        point_data['pixel_y'] = max(0, min(PHYSICAL_AREA_PIXEL, point_data['pixel_y']))
                        
                        # 转换时间戳
                        if timestamp_str:
                            try:
                                point_data['timestamp'] = datetime.datetime.strptime(timestamp_str, '%Y-%m-%d %H:%M:%S')
                            except:
                                point_data['timestamp'] = datetime.datetime.now()
                        else:
                            point_data['timestamp'] = datetime.datetime.now()
                        
                        hid_data.append(point_data)
                        
                    except (ValueError, KeyError, TypeError) as e:
                        print(f"解析行数据出错: {e} | 行数据: {row}")
                        continue
            
            print(f"成功读取 {len(hid_data)} 条数据，格式: {file_format}")
            self.data_loaded.emit(hid_data)
            
        except Exception as e:
            print(f"读取文件出错: {e}")
            self.data_loaded.emit([])

class DeviationAnalyzer:
    """偏差分析工具类（仅基于像素坐标计算）"""
    @staticmethod
    def point_to_line_distance(px, py, lx1, ly1, lx2, ly2):
        """
        计算点(px, py)到直线(lx1,ly1)-(lx2,ly2)的垂直距离（像素单位）
        返回：距离值（像素）
        """
        # 直线的向量
        line_vec_x = lx2 - lx1
        line_vec_y = ly2 - ly1
        
        # 点到直线起点的向量
        point_vec_x = px - lx1
        point_vec_y = py - ly1
        
        # 计算向量长度
        line_len = math.hypot(line_vec_x, line_vec_y)
        
        if line_len == 0:
            # 直线是一个点，返回点到点的距离
            return math.hypot(point_vec_x, point_vec_y)
        
        # 计算投影
        dot_product = point_vec_x * line_vec_x + point_vec_y * line_vec_y
        projection = dot_product / (line_len * line_len)
        
        # 限制投影在直线段范围内
        projection = max(0, min(1, projection))
        
        # 计算最近点
        closest_x = lx1 + projection * line_vec_x
        closest_y = ly1 + projection * line_vec_y
        
        # 计算距离（像素）
        distance = math.hypot(px - closest_x, py - closest_y)
        
        return distance
    
    @staticmethod
    def analyze_deviation(hid_data, theory_p1_pixel, theory_p2_pixel):
        """
        分析轨迹偏差（全部基于像素坐标）
        返回：偏差分析结果字典
        """
        if not hid_data or not theory_p1_pixel or not theory_p2_pixel:
            return {}
        
        deviations = []
        max_deviation = 0
        max_dev_point = None
        total_deviation = 0
        lx1, ly1 = theory_p1_pixel
        lx2, ly2 = theory_p2_pixel
        
        for point in hid_data:
            px = point['pixel_x']
            py = point['pixel_y']
            
            # 计算垂直偏差（像素）
            dev = DeviationAnalyzer.point_to_line_distance(px, py, lx1, ly1, lx2, ly2)
            deviations.append(dev)
            
            # 更新最大偏差
            if dev > max_deviation:
                max_deviation = dev
                max_dev_point = point
            
            total_deviation += dev
        
        # 计算统计值（像素单位）
        avg_deviation = total_deviation / len(deviations) if deviations else 0
        std_deviation = 0
        
        if deviations and len(deviations) > 1:
            # 计算标准差
            mean = avg_deviation
            variance = sum([(x - mean) **2 for x in deviations]) / len(deviations)
            std_deviation = math.sqrt(variance)
        
        # 计算轨迹长度（像素）
        trajectory_length = 0
        for i in range(1, len(hid_data)):
            p1 = hid_data[i-1]
            p2 = hid_data[i]
            segment_len = math.hypot(
                p2['pixel_x'] - p1['pixel_x'],
                p2['pixel_y'] - p1['pixel_y']
            )
            trajectory_length += segment_len
        
        # 理论直线长度（像素）
        theory_length = math.hypot(lx2 - lx1, ly2 - ly1)
        
        # 计算轨迹冗余率
        redundancy_rate = (trajectory_length - theory_length) / theory_length * 100 if theory_length > 0 else 0
        
        return {
            'deviations': deviations,
            'max_deviation': max_deviation,
            'max_dev_point': max_dev_point,
            'avg_deviation': avg_deviation,
            'std_deviation': std_deviation,
            'trajectory_length': trajectory_length,
            'theory_length': theory_length,
            'redundancy_rate': redundancy_rate,
            'point_count': len(deviations)
        }

class TrajectoryWidget(QWidget):
    """轨迹绘制与偏差分析控件（仅像素坐标）"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.hid_data = []
        self.theory_p1_pixel = None
        self.theory_p2_pixel = None
        self.deviation_result = {}
        
        self.current_index = 0
        self.playback_speed = 1.0
        self.is_playing = False
        
        self.trajectory_points = []
        self.deviation_values = []
        self.physical_width = PHYSICAL_AREA_PIXEL
        self.physical_height = PHYSICAL_AREA_PIXEL
        
        self.setStyleSheet("background-color: #f0f0f0;")
        self.timer = QTimer(self)
        self.timer.setInterval(int(1000 / 240))
        self.timer.timeout.connect(self.update_playback)
    
    def set_theory_points_pixel(self, p1_pixel, p2_pixel):
        """设置理论轨迹端点（像素坐标）"""
        self.theory_p1_pixel = p1_pixel
        self.theory_p2_pixel = p2_pixel
        
        if self.hid_data:
            self.deviation_result = DeviationAnalyzer.analyze_deviation(
                self.hid_data, self.theory_p1_pixel, self.theory_p2_pixel
            )
            self.deviation_values = self.deviation_result.get('deviations', [])
        self.update()
    
    def set_hid_data(self, data):
        """设置HID数据（仅像素坐标）"""
        self.hid_data = data
        self.current_index = 0
        self.trajectory_points.clear()
        self.deviation_values.clear()
        
        if self.theory_p1_pixel and self.theory_p2_pixel:
            self.deviation_result = DeviationAnalyzer.analyze_deviation(
                data, self.theory_p1_pixel, self.theory_p2_pixel
            )
            self.deviation_values = self.deviation_result.get('deviations', [])
        self.update()
    
    def set_playback_speed(self, speed):
        """设置播放速度"""
        self.playback_speed = speed
        base_interval = 1000 / 240
        new_interval = int(base_interval / self.playback_speed)
        self.timer.setInterval(max(1, new_interval))
    
    def play(self):
        if not self.hid_data:
            return
        self.is_playing = True
        self.timer.start()
    
    def pause(self):
        self.is_playing = False
        self.timer.stop()
    
    def stop(self):
        self.is_playing = False
        self.timer.stop()
        self.current_index = 0
        self.trajectory_points.clear()
        self.deviation_values.clear()
        self.update()
    
    def update_playback(self):
        """更新播放状态（仅像素坐标）"""
        if not self.hid_data or self.current_index >= len(self.hid_data):
            self.pause()
            return
        
        current_point = self.hid_data[self.current_index]
        px = current_point['pixel_x']
        py = current_point['pixel_y']
        
        # 验证坐标范围
        px = max(0, min(self.physical_width, px))
        py = max(0, min(self.physical_height, py))
        
        self.trajectory_points.append(QPointF(px, py))
        step = max(1, int(self.playback_speed))
        self.current_index += step
        
        if self.current_index >= len(self.hid_data):
            self.current_index = len(self.hid_data) - 1
        self.update()
    
    def paintEvent(self, event):
        """绘制轨迹和偏差分析（仅像素坐标）"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # 计算缩放和偏移（最大化利用空间）
        avail_width = self.width() - 40
        avail_height = self.height() - 80
        scale = min(avail_width / self.physical_width, avail_height / self.physical_height)
        offset_x = (self.width() - self.physical_width * scale) / 2
        offset_y = (self.height() - self.physical_height * scale) / 2
        
        # 坐标整数转换
        scale_int = scale
        offset_x_int = int(round(offset_x))
        offset_y_int = int(round(offset_y))
        phys_width_int = int(round(self.physical_width * scale_int))
        phys_height_int = int(round(self.physical_height * scale_int))
        
        painter.translate(offset_x_int, offset_y_int)
        
        # 绘制背景和网格
        pen_outer = QPen(QColor(180, 180, 180), 2, Qt.SolidLine)
        painter.setPen(pen_outer)
        painter.drawRect(0, 0, phys_width_int, phys_height_int)
        
        pen_grid = QPen(QColor(220, 220, 220), 1, Qt.DotLine)
        painter.setPen(pen_grid)
        grid_step = 500
        for x in range(0, self.physical_width + 1, grid_step):
            x_int = int(round(x * scale_int))
            painter.drawLine(x_int, 0, x_int, phys_height_int)
        for y in range(0, self.physical_height + 1, grid_step):
            y_int = int(round(y * scale_int))
            painter.drawLine(0, y_int, phys_width_int, y_int)
        
        # 绘制理论轨迹（像素坐标）
        if self.theory_p1_pixel and self.theory_p2_pixel:
            tx1 = int(round(self.theory_p1_pixel[0] * scale_int))
            ty1 = int(round(self.theory_p1_pixel[1] * scale_int))
            tx2 = int(round(self.theory_p2_pixel[0] * scale_int))
            ty2 = int(round(self.theory_p2_pixel[1] * scale_int))
            
            pen_theory = QPen(QColor(0, 180, 0), 3, Qt.DashLine)
            painter.setPen(pen_theory)
            painter.drawLine(tx1, ty1, tx2, ty2)
            
            brush_theory = QBrush(QColor(0, 180, 0), Qt.SolidPattern)
            painter.setBrush(brush_theory)
            painter.drawEllipse(tx1 - 6, ty1 - 6, 12, 12)
            painter.drawEllipse(tx2 - 6, ty2 - 6, 12, 12)
        
        # 绘制实际轨迹（像素坐标）
        if len(self.trajectory_points) > 1:
            pen_trajectory = QPen(QColor(0, 120, 215), 2, Qt.SolidLine)
            painter.setPen(pen_trajectory)
            for i in range(1, len(self.trajectory_points)):
                p1 = self.trajectory_points[i-1]
                p2 = self.trajectory_points[i]
                x1 = int(round(p1.x() * scale_int))
                y1 = int(round(p1.y() * scale_int))
                x2 = int(round(p2.x() * scale_int))
                y2 = int(round(p2.y() * scale_int))
                painter.drawLine(x1, y1, x2, y2)
        
        # 绘制当前点
        if self.trajectory_points:
            current_p = self.trajectory_points[-1]
            cx = int(round(current_p.x() * scale_int))
            cy = int(round(current_p.y() * scale_int))
            
            pen_current = QPen(QColor(220, 0, 0), 2, Qt.SolidLine)
            brush_current = QBrush(QColor(220, 0, 0), Qt.SolidPattern)
            painter.setPen(pen_current)
            painter.setBrush(brush_current)
            painter.drawEllipse(cx - 5, cy - 5, 10, 10)
            
            # 显示偏差值（像素）
            if (self.current_index < len(self.deviation_values) and 
                self.theory_p1_pixel and self.theory_p2_pixel):
                current_dev = self.deviation_values[self.current_index]
                painter.resetTransform()
                painter.setPen(QColor(220, 0, 0))
                painter.setFont(QFont("Arial", 10, QFont.Bold))
                dev_text = f"偏差: {current_dev:.2f} 像素"
                text_x = offset_x_int + cx + 10
                text_y = offset_y_int + cy - 10
                painter.drawText(text_x, text_y, dev_text)
                painter.translate(offset_x_int, offset_y_int)
        
        # 绘制坐标标注和信息（仅像素）
        painter.resetTransform()
        painter.setPen(QColor(80, 80, 80))
        painter.setFont(QFont("Arial", 9))
        
        # 原点和四角标注（像素）
        painter.drawText(offset_x_int - 30, offset_y_int + 15, "(0,0)")
        painter.drawText(offset_x_int + phys_width_int + 5, offset_y_int + 15, "(4095,0)")
        painter.drawText(offset_x_int - 30, offset_y_int + phys_height_int + 25, "(0,4095)")
        painter.drawText(offset_x_int + phys_width_int + 5, offset_y_int + phys_height_int + 25, "(4095,4095)")
        
        # 基本信息（像素）
        painter.setPen(QColor(50, 50, 50))
        painter.setFont(QFont("Arial", 10))
        info_text = f"当前点: {self.current_index}/{len(self.hid_data)}"
        if self.trajectory_points and self.hid_data and self.current_index < len(self.hid_data):
            current_data = self.hid_data[self.current_index]
            info_text += f" | 像素坐标: ({current_data['pixel_x']}, {current_data['pixel_y']})"
        painter.drawText(20, 25, info_text)
        
        # 播放状态
        status = "播放中" if self.is_playing else "已暂停"
        painter.drawText(self.width() - 100, 25, f"状态: {status}")
        
        # 缩放比例
        painter.drawText(20, self.height() - 15, f"缩放比例: 1:{int(1/scale) if scale < 1 else scale:.1f} | 像素区域: 4095×4095")
        
        # 偏差统计（像素）
        if self.deviation_result:
            stats_y = self.height() - 40
            painter.setPen(QColor(139, 69, 19))
            painter.setFont(QFont("Arial", 10))
            max_dev = self.deviation_result.get('max_deviation', 0)
            avg_dev = self.deviation_result.get('avg_deviation', 0)
            std_dev = self.deviation_result.get('std_deviation', 0)
            stats_text = (
                f"偏差统计 - 最大: {max_dev:.2f}像素 | 平均: {avg_dev:.2f}像素 | "
                f"标准差: {std_dev:.2f}像素"
            )
            painter.drawText(20, stats_y, stats_text)

class HIDDeviationViewer(QMainWindow):
    """主窗口（仅像素坐标计算）"""
    def __init__(self):
        super().__init__()
        self.setWindowTitle("HID设备轨迹偏差分析系统 (纯像素坐标)")
        self.setGeometry(50, 50, 1600, 1000)
        
        # 初始化变量（仅像素坐标）
        self.theory_p1_pixel = None
        self.theory_p2_pixel = None
        self.deviation_result = {}
        
        # 创建中心控件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局（垂直）
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(8)
        main_layout.setContentsMargins(10, 10, 10, 10)
        
        # ========== 1. 自定义理论端点面板（像素坐标） ==========
        theory_group = QGroupBox("自定义理论端点 (单位: 像素)")
        theory_layout = QVBoxLayout(theory_group)
        theory_layout.setSpacing(6)
        
        # 第一行：起点
        row1_layout = QHBoxLayout()
        row1_layout.addWidget(QLabel("起点 X:"), alignment=Qt.AlignRight)
        self.p1_x_pixel = QSpinBox()
        self.p1_x_pixel.setRange(0, PHYSICAL_AREA_PIXEL)
        self.p1_x_pixel.setValue(975)
        self.p1_x_pixel.setFixedWidth(100)
        row1_layout.addWidget(self.p1_x_pixel)
        
        row1_layout.addWidget(QLabel("Y:"), alignment=Qt.AlignRight)
        self.p1_y_pixel = QSpinBox()
        self.p1_y_pixel.setRange(0, PHYSICAL_AREA_PIXEL)
        self.p1_y_pixel.setValue(1023)
        self.p1_y_pixel.setFixedWidth(100)
        row1_layout.addWidget(self.p1_y_pixel)
        
        row1_layout.addStretch()
        theory_layout.addLayout(row1_layout)
        
        # 第二行：终点 + 应用按钮
        row2_layout = QHBoxLayout()
        row2_layout.addWidget(QLabel("终点 X:"), alignment=Qt.AlignRight)
        self.p2_x_pixel = QSpinBox()
        self.p2_x_pixel.setRange(0, PHYSICAL_AREA_PIXEL)
        self.p2_x_pixel.setValue(2925)
        self.p2_x_pixel.setFixedWidth(100)
        row2_layout.addWidget(self.p2_x_pixel)
        
        row2_layout.addWidget(QLabel("Y:"), alignment=Qt.AlignRight)
        self.p2_y_pixel = QSpinBox()
        self.p2_y_pixel.setRange(0, PHYSICAL_AREA_PIXEL)
        self.p2_y_pixel.setValue(1023)
        self.p2_y_pixel.setFixedWidth(100)
        row2_layout.addWidget(self.p2_y_pixel)
        
        row2_layout.addStretch()
        
        # 应用按钮
        self.apply_theory_btn = QPushButton("应用理论端点")
        self.apply_theory_btn.setFixedWidth(120)
        self.apply_theory_btn.clicked.connect(self.apply_theory_points)
        row2_layout.addWidget(self.apply_theory_btn)
        
        theory_layout.addLayout(row2_layout)
        main_layout.addWidget(theory_group)
        
        # ========== 2. 控制面板（优化布局） ==========
        control_group = QGroupBox("控制面板")
        control_layout = QHBoxLayout(control_group)
        control_layout.setSpacing(10)
        
        # 打开文件按钮
        self.open_btn = QPushButton("打开CSV文件")
        self.open_btn.setFixedWidth(100)
        self.open_btn.clicked.connect(self.open_file)
        control_layout.addWidget(self.open_btn)
        
        # 播放控制
        play_ctrl_layout = QHBoxLayout()
        self.play_btn = QPushButton("播放")
        self.play_btn.setFixedWidth(60)
        self.play_btn.clicked.connect(self.play_trajectory)
        play_ctrl_layout.addWidget(self.play_btn)
        
        self.pause_btn = QPushButton("暂停")
        self.pause_btn.setFixedWidth(60)
        self.pause_btn.clicked.connect(self.pause_trajectory)
        play_ctrl_layout.addWidget(self.pause_btn)
        
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setFixedWidth(60)
        self.stop_btn.clicked.connect(self.stop_trajectory)
        play_ctrl_layout.addWidget(self.stop_btn)
        control_layout.addLayout(play_ctrl_layout)
        
        # 速度调节
        speed_layout = QHBoxLayout()
        speed_layout.addWidget(QLabel("速度:"), alignment=Qt.AlignRight)
        self.speed_slider = QSlider(Qt.Horizontal)
        self.speed_slider.setRange(1, 10)
        self.speed_slider.setValue(1)
        self.speed_slider.setFixedWidth(100)
        self.speed_slider.valueChanged.connect(self.update_speed)
        speed_layout.addWidget(self.speed_slider)
        
        self.speed_label = QLabel("1.0x")
        self.speed_label.setFixedWidth(40)
        speed_layout.addWidget(self.speed_label)
        control_layout.addLayout(speed_layout)
        
        # 数据信息
        self.data_info = QLabel("数据量: 0 点 | 像素区域: 4095×4095")
        self.data_info.setMinimumWidth(400)
        control_layout.addWidget(self.data_info)
        
        control_layout.addStretch()
        main_layout.addWidget(control_group)
        
        # ========== 3. 下方显示区域 ==========
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(5)
        main_layout.addWidget(splitter, stretch=1)
        
        # 轨迹绘制区域
        self.trajectory_widget = TrajectoryWidget()
        splitter.addWidget(self.trajectory_widget)
        
        # 偏差分析结果面板
        self.result_panel = self.create_result_panel()
        splitter.addWidget(self.result_panel)
        
        # 设置分割比例
        splitter.setSizes([1200, 300])
        
        # 数据读取线程
        self.data_reader = None
    
    def create_result_panel(self):
        """创建分析结果面板（像素单位）"""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setSpacing(6)
        layout.setContentsMargins(8, 8, 8, 8)
        
        # 标题
        title = QLabel("轨迹偏差分析结果（像素）")
        title.setFont(QFont("Arial", 12, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        # 结果表格
        self.result_table = QTableWidget()
        self.result_table.setColumnCount(2)
        self.result_table.setHorizontalHeaderLabels(["指标", "数值"])
        self.result_table.horizontalHeader().setStretchLastSection(True)
        self.result_table.verticalHeader().setVisible(False)
        layout.addWidget(self.result_table, stretch=1)
        
        # 导出按钮
        save_btn = QPushButton("导出分析结果")
        save_btn.setFixedHeight(30)
        save_btn.clicked.connect(self.export_results)
        layout.addWidget(save_btn, alignment=Qt.AlignCenter)
        
        return panel
    
    def update_result_table(self, result):
        """更新分析结果表格（纯像素单位）"""
        self.result_table.setRowCount(0)
        
        indicators = [
            ("数据点数量", f"{result.get('point_count', 0)} 个"),
            ("理论直线长度", f"{result.get('theory_length', 0):.2f} 像素"),
            ("实际轨迹长度", f"{result.get('trajectory_length', 0):.2f} 像素"),
            ("轨迹冗余率", f"{result.get('redundancy_rate', 0):.2f} %"),
            ("最大偏差值", f"{result.get('max_deviation', 0):.2f} 像素"),
            ("平均偏差值", f"{result.get('avg_deviation', 0):.2f} 像素"),
            ("偏差标准差", f"{result.get('std_deviation', 0):.2f} 像素"),
        ]
        
        # 添加理论端点信息（像素）
        if self.theory_p1_pixel and self.theory_p2_pixel:
            indicators.insert(1, ("理论起点", f"像素: ({self.theory_p1_pixel[0]}, {self.theory_p1_pixel[1]})"))
            indicators.insert(2, ("理论终点", f"像素: ({self.theory_p2_pixel[0]}, {self.theory_p2_pixel[1]})"))
        
        if result.get('max_dev_point'):
            max_point = result['max_dev_point']
            indicators.append((
                "最大偏差点", 
                f"像素: ({max_point['pixel_x']}, {max_point['pixel_y']})"
            ))
        
        # 填充表格
        for i, (name, value) in enumerate(indicators):
            self.result_table.insertRow(i)
            self.result_table.setItem(i, 0, QTableWidgetItem(name))
            self.result_table.setItem(i, 1, QTableWidgetItem(value))
        
        # 调整列宽
        header = self.result_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
    
    def apply_theory_points(self):
        """应用自定义理论端点（像素）"""
        p1_x = self.p1_x_pixel.value()
        p1_y = self.p1_y_pixel.value()
        p2_x = self.p2_x_pixel.value()
        p2_y = self.p2_y_pixel.value()
        
        self.theory_p1_pixel = (p1_x, p1_y)
        self.theory_p2_pixel = (p2_x, p2_y)
        self.trajectory_widget.set_theory_points_pixel(self.theory_p1_pixel, self.theory_p2_pixel)
        
        # 更新显示
        if self.trajectory_widget.hid_data:
            self.deviation_result = self.trajectory_widget.deviation_result
            self.update_result_table(self.deviation_result)
        
        # 更新数据信息
        self.data_info.setText(
            f"{self.data_info.text().split(' | ')[0]} | 理论轨迹: 像素({p1_x},{p1_y})->({p2_x},{p2_y})"
        )
        
        QMessageBox.information(self, "成功", 
            f"已应用理论端点：\n"
            f"起点 - 像素: ({p1_x}, {p1_y})\n"
            f"终点 - 像素: ({p2_x}, {p2_y})"
        )
    
    def open_file(self):
        """打开CSV文件（仅读取像素坐标）"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择HID数据文件", "", "CSV文件 (*.csv);;所有文件 (*.*)"
        )
        
        if file_path:
            self.stop_trajectory()
            self.data_reader = HIDDataReader(file_path)
            self.data_reader.data_loaded.connect(self.on_data_loaded)
            self.data_reader.start()
    
    def on_data_loaded(self, data):
        """数据加载完成（仅像素坐标）"""
        self.trajectory_widget.set_hid_data(data)
        
        # 更新数据信息
        info_text = f"数据量: {len(data)} 点"
        if data:
            start_time = data[0]['timestamp']
            end_time = data[-1]['timestamp']
            duration = end_time - start_time
            min_pixel_x = min([p['pixel_x'] for p in data])
            max_pixel_x = max([p['pixel_x'] for p in data])
            min_pixel_y = min([p['pixel_y'] for p in data])
            max_pixel_y = max([p['pixel_y'] for p in data])
            
            info_text = (
                f"数据量: {len(data)} 点 | 时间: {start_time.strftime('%H:%M:%S')}-{end_time.strftime('%H:%M:%S')} | 时长: {duration} "
                f"| 像素范围: X[{min_pixel_x},{max_pixel_x}] Y[{min_pixel_y},{max_pixel_y}]"
            )
            
            # 分析偏差
            if self.theory_p1_pixel and self.theory_p2_pixel:
                self.deviation_result = DeviationAnalyzer.analyze_deviation(
                    data, 
                    self.trajectory_widget.theory_p1_pixel,
                    self.trajectory_widget.theory_p2_pixel
                )
                self.update_result_table(self.deviation_result)
                self.trajectory_widget.deviation_result = self.deviation_result
        
        # 添加理论端点信息
        if self.theory_p1_pixel and self.theory_p2_pixel:
            info_text += f" | 理论轨迹: 像素({self.theory_p1_pixel[0]},{self.theory_p1_pixel[1]})->({self.theory_p2_pixel[0]},{self.theory_p2_pixel[1]})"
        
        self.data_info.setText(info_text)
    
    def play_trajectory(self):
        self.trajectory_widget.play()
        self.play_btn.setEnabled(False)
        self.pause_btn.setEnabled(True)
    
    def pause_trajectory(self):
        self.trajectory_widget.pause()
        self.play_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
    
    def stop_trajectory(self):
        self.trajectory_widget.stop()
        self.play_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
    
    def update_speed(self):
        speed = self.speed_slider.value()
        self.trajectory_widget.set_playback_speed(speed)
        self.speed_label.setText(f"{speed}.0x")
    
    def export_results(self):
        """导出分析结果（纯像素单位）"""
        if not self.deviation_result:
            QMessageBox.warning(self, "警告", "暂无分析结果可导出！")
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self, "保存分析结果", "hid_deviation_analysis_pixel.csv", "CSV文件 (*.csv);;所有文件 (*.*)"
        )
        
        if file_path:
            try:
                with open(file_path, 'w', encoding='utf-8', newline='') as csvfile:
                    writer = csv.writer(csvfile)
                    writer.writerow(["HID轨迹偏差分析报告（纯像素坐标）", ""])
                    writer.writerow(["生成时间", datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
                    
                    if self.theory_p1_pixel and self.theory_p2_pixel:
                        writer.writerow(["理论起点（像素）", f"({self.theory_p1_pixel[0]}, {self.theory_p1_pixel[1]})"])
                        writer.writerow(["理论终点（像素）", f"({self.theory_p2_pixel[0]}, {self.theory_p2_pixel[1]})"])
                    
                    writer.writerow([])
                    writer.writerow(["分析指标", "数值"])
                    writer.writerow(["数据点数量", f"{self.deviation_result.get('point_count', 0)} 个"])
                    writer.writerow(["理论直线长度", f"{self.deviation_result.get('theory_length', 0):.2f} 像素"])
                    writer.writerow(["实际轨迹长度", f"{self.deviation_result.get('trajectory_length', 0):.2f} 像素"])
                    writer.writerow(["轨迹冗余率", f"{self.deviation_result.get('redundancy_rate', 0):.2f} %"])
                    writer.writerow(["最大偏差值", f"{self.deviation_result.get('max_deviation', 0):.2f} 像素"])
                    writer.writerow(["平均偏差值", f"{self.deviation_result.get('avg_deviation', 0):.2f} 像素"])
                    writer.writerow(["偏差标准差", f"{self.deviation_result.get('std_deviation', 0):.2f} 像素"])
                    
                    if self.deviation_result.get('max_dev_point'):
                        max_point = self.deviation_result['max_dev_point']
                        writer.writerow(["最大偏差点（像素）", f"({max_point['pixel_x']}, {max_point['pixel_y']})"])
                    
                    # 详细偏差数据
                    writer.writerow([])
                    writer.writerow(["详细偏差数据", ""])
                    writer.writerow(["点序号", "像素X", "像素Y", "偏差值(像素)"])
                    
                    deviations = self.deviation_result.get('deviations', [])
                    for i, dev in enumerate(deviations):
                        if i < len(self.trajectory_widget.hid_data):
                            point = self.trajectory_widget.hid_data[i]
                            writer.writerow([
                                point['index'],
                                point['pixel_x'],
                                point['pixel_y'],
                                f"{dev:.2f}"
                            ])
                
                QMessageBox.information(self, "成功", "分析结果已导出到：\n" + file_path)
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败：{str(e)}")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = HIDDeviationViewer()
    window.show()
    sys.exit(app.exec_())