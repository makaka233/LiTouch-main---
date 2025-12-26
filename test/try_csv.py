import csv
import os
import datetime
import random
import math
import numpy as np

class CoordinateTransformer:
    """坐标转换器：将物理坐标转换为像素坐标"""
    def __init__(self, zero_x=0, zero_y=0, scale_x=1, scale_y=1, rotation=0):
        self.zero_x = zero_x  # 零点X偏移
        self.zero_y = zero_y  # 零点Y偏移
        self.scale_x = scale_x  # X轴缩放比例（mm→像素）
        self.scale_y = scale_y  # Y轴缩放比例（mm→像素）
        self.rotation = rotation  # 旋转角度(度)
        # 物理坐标零点对应：(0, 2000) → 像素坐标(0, 0)
        self.physical_origin = (0, 2000)

    def convert_physical_to_pixel(self, physical_x, physical_y):
        """将物理坐标转换为像素坐标（包含旋转和缩放）
        核心调整：物理坐标(0, 2000) → 像素坐标(0, 0)
        """
        # 第一步：将物理坐标平移，使(0, 2000)成为新原点
        translated_x = physical_x - self.physical_origin[0]
        translated_y = physical_y - self.physical_origin[1]
        
        # Y轴方向反转（使物理坐标Y向下增大对应像素坐标Y向下增大，且2000mm对应4095像素）
        translated_y = -translated_y
        
        # 应用零点偏移
        abs_physical_x = translated_x + self.zero_x
        abs_physical_y = translated_y + self.zero_y
        
        # 转换角度为弧度
        rad = math.radians(self.rotation)
        
        # 旋转计算
        rotated_x = abs_physical_x * math.cos(rad) - abs_physical_y * math.sin(rad)
        rotated_y = abs_physical_x * math.sin(rad) + abs_physical_y * math.cos(rad)
        
        # 缩放计算（X/Y轴独立缩放）
        pixel_x = int(rotated_x * self.scale_x)
        pixel_y = int(rotated_y * self.scale_y)
        
        # 确保像素坐标在0~4095范围内（可选）
        pixel_x = max(0, min(4095, pixel_x))
        pixel_y = max(0, min(4095, pixel_y))
        
        return pixel_x, pixel_y

def generate_grid_points(p1, p2, p3, p4, zero_offset=(0.0, 0.0)):
    """生成10×15网格的物理坐标点（150个）"""
    # 验证矩形有效性
    def calculate_distance(a, b):
        return np.sqrt((a[0]-b[0])** 2 + (a[1]-b[1])**2)
    
    d12 = calculate_distance(p1, p2)  # 底边（左下-右下）
    d23 = calculate_distance(p2, p3)  # 右边（右下-右上）
    d34 = calculate_distance(p3, p4)  # 顶边（右上-左上）
    d41 = calculate_distance(p4, p1)  # 左边（左上-左下）
    
    print("矩形验证结果:")
    print(f"底边(p1-p2): {d12:.2f}mm, 顶边(p3-p4): {d34:.2f}mm")
    print(f"右边(p2-p3): {d23:.2f}mm, 左边(p4-p1): {d41:.2f}mm")
    
    if abs(d12 - d34) > 0.01 or abs(d23 - d41) > 0.01:
        print("⚠️ 警告：输入的四个角点对边长度不一致，可能不是标准矩形！")
    else:
        print("✅ 验证通过：四个角点符合矩形特性")

    # 生成网格坐标
    rows = 10  # 10行
    cols = 15  # 15列
    
    x_coords = np.linspace(p4[0], p3[0], cols)  # X轴：左上→右上
    y_coords = np.linspace(p4[1], p1[1], rows)  # Y轴：左上→左下
    
    # 定义点编号与坐标的映射关系
    point_mapping = {}
    
    # 核心四点
    point_mapping[1] = (p4[0], p4[1])    # 左上角 → 序号1 (物理坐标0,2000)
    point_mapping[2] = (p3[0], p3[1])    # 右上角 → 序号2 (物理坐标2100,2000)
    point_mapping[3] = (p1[0], p1[1])    # 左下角 → 序号3 (物理坐标0,0)
    point_mapping[4] = (p2[0], p2[1])    # 右下角 → 序号4 (物理坐标2100,0)
    
    # 第一行（Y=2000）：序号1,5,6,...,16,2
    point_mapping[1] = (x_coords[0], y_coords[0])  # 序号1 → 第1列 (0,2000)
    for col_idx in range(1, cols-1):
        point_id = 4 + col_idx  # 5,6,...,15
        point_mapping[point_id] = (x_coords[col_idx], y_coords[0])
    point_mapping[2] = (x_coords[-1], y_coords[0])  # 序号2 → 最后一列 (2100,2000)
    
    # 中间行（第2-9行，共8行）：每行15个连续序号
    current_id = 17  # 从17开始
    for row_idx in range(1, rows-1):
        for col_idx in range(cols):
            point_mapping[current_id] = (x_coords[col_idx], y_coords[row_idx])
            current_id += 1
    
    # 最后一行（第10行，Y=0）：序号3,xxx,...,4
    point_mapping[3] = (x_coords[0], y_coords[-1])  # 序号3 → 第1列 (0,0)
    for col_idx in range(1, cols-1):
        point_mapping[current_id] = (x_coords[col_idx], y_coords[-1])
        current_id += 1
    point_mapping[4] = (x_coords[-1], y_coords[-1])  # 序号4 → 最后一列 (2100,0)
    
    # 补全可能缺失的序号
    for pid in range(1, 151):
        if pid not in point_mapping:
            if pid == 1:
                point_mapping[pid] = (x_coords[0], y_coords[0])  # (0,2000)
            elif pid == 2:
                point_mapping[pid] = (x_coords[-1], y_coords[0])  # (2100,2000)
            elif pid == 3:
                point_mapping[pid] = (x_coords[0], y_coords[-1])  # (0,0)
            elif pid == 4:
                point_mapping[pid] = (x_coords[-1], y_coords[-1])  # (2100,0)
            else:
                if pid <= 16:  # 第一行
                    col_idx = pid - 1 if pid != 2 else cols-1
                    point_mapping[pid] = (x_coords[col_idx], y_coords[0])
                elif pid >= 139:  # 最后一行（139-150）
                    col_idx = pid - 138 if pid != 4 else cols-1
                    point_mapping[pid] = (x_coords[col_idx], y_coords[-1])
                else:  # 中间行
                    row_idx = ((pid - 17) // cols) + 1
                    col_idx = (pid - 17) % cols
                    point_mapping[pid] = (x_coords[col_idx], y_coords[row_idx])
    
    return point_mapping

def generate_test_csv(file_path="2.csv"):
    """生成包含150个POS和7500个HID的测试CSV文件"""
    # 定义四个角点
    p1 = (0, 0)         # 左下角 → 序号3
    p2 = (2100, 0)      # 右下角 → 序号4
    p3 = (2100, 2000)   # 右上角 → 序号2
    p4 = (0, 2000)      # 左上角 → 序号1（对应像素坐标零点）
    
    # 零点偏移（可调整，模拟标定误差）
    zero_offset = (random.uniform(-5, 5), random.uniform(-5, 5))
    
    # 计算固定缩放比例：物理2100mm→像素4095，物理2000mm→像素4095
    SCALE_X = 4095 / 2100  # X轴缩放比例 ≈ 1.95
    SCALE_Y = 4095 / 2000  # Y轴缩放比例 = 2.0475
    
    # 创建坐标转换器（固定缩放比例）
    transformer = CoordinateTransformer(
        zero_x=0,
        zero_y=0,
        scale_x=SCALE_X,     # 固定X轴缩放：2100mm → 4095像素
        scale_y=SCALE_Y,     # 固定Y轴缩放：2000mm → 4095像素
        rotation=0           # 无旋转（可根据需要调整）
    )
    
    # 生成网格点
    point_mapping = generate_grid_points(p1, p2, p3, p4, zero_offset)
    
    # 验证关键坐标映射
    test_points = [
        (0, 2000, "左上角(序号1)"),
        (2100, 2000, "右上角(序号2)"),
        (0, 0, "左下角(序号3)"),
        (2100, 0, "右下角(序号4)")
    ]
    print("\n📌 关键坐标映射验证：")
    for x, y, desc in test_points:
        px, py = transformer.convert_physical_to_pixel(x, y)
        print(f"{desc} → 物理坐标({x}, {y})mm → 像素坐标({px}, {py})")
    
    # 清除已有文件
    if os.path.exists(file_path):
        os.remove(file_path)
    
    # 写入表头
    with open(file_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow([
            "序号", "类型", "物理X坐标(mm)", "物理Y坐标(mm)",
            "像素X坐标", "像素Y坐标", "零点偏移X", "零点偏移Y", "保存时间"
        ])
    
    # 生成150个POS类型数据，每个后跟随50个HID类型数据
    for point_id in range(1, 151):
        # 获取物理坐标
        physical_x, physical_y = point_mapping[point_id]
        physical_x_rounded = round(physical_x, 2)
        physical_y_rounded = round(physical_y, 2)
        
        # 转换为像素坐标
        pixel_x, pixel_y = transformer.convert_physical_to_pixel(physical_x, physical_y)
        
        # 写入POS数据
        with open(file_path, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            writer.writerow([
                point_id,  # 序号 - 使用POS的序号
                "POS",     # 类型
                f"{physical_x_rounded:.2f}",
                f"{physical_y_rounded:.2f}",
                pixel_x,
                pixel_y,
                f"{transformer.zero_x:.2f}",
                f"{transformer.zero_y:.2f}",
                current_time
            ])
        
        # 生成50个HID类型数据（基于当前POS的像素坐标添加随机误差）
        for _ in range(50):
            # 添加随机误差（±3到±8像素范围内）
            error_x = random.randint(-8, 8)
            error_y = random.randint(-8, 8)
            hid_pixel_x = pixel_x + error_x
            hid_pixel_y = pixel_y + error_y
            
            # 确保HID像素坐标在0~4095范围内
            hid_pixel_x = max(0, min(4095, hid_pixel_x))
            hid_pixel_y = max(0, min(4095, hid_pixel_y))
            
            # 写入HID数据 - 使用和POS相同的序号
            with open(file_path, 'a', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                writer.writerow([
                    point_id,  # 序号 - 与对应的POS序号保持一致
                    "HID",
                    "-",
                    "-",
                    hid_pixel_x,
                    hid_pixel_y,
                    "-",  # HID类型无零点偏移
                    "-",  # HID类型无零点偏移
                    current_time
                ])
        
        # 进度提示
        if point_id % 10 == 0:
            print(f"已生成 {point_id}/150 个POS点及对应HID数据")
    
    print(f"\n✅ 测试文件生成完成：{file_path}")
    print(f"总计数据量：150个POS + {150*50}个HID = {150 + 150*50}条记录")
    print(f"📌 缩放比例：X轴={SCALE_X:.4f} (2100mm→4095像素)，Y轴={SCALE_Y:.4f} (2000mm→4095像素)")

if __name__ == "__main__":
    generate_test_csv()