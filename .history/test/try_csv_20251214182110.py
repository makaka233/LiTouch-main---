import csv
import os
import datetime
import random
import math

class CoordinateTransformer:
    """模拟position_1.py中的坐标变换逻辑"""
    def __init__(self, zero_x=0, zero_y=0, scale=0.5, rotation=0):
        self.zero_x = zero_x  # 零点X偏移
        self.zero_y = zero_y  # 零点Y偏移
        self.scale = scale    # 物理坐标到像素坐标的缩放比例
        self.rotation = rotation  # 旋转角度(度)

    def convert_physical_to_pixel(self, physical_x, physical_y):
        """模拟坐标变换：先旋转再缩放"""
        # 转换角度为弧度
        rad = math.radians(self.rotation)
        
        # 旋转计算
        rotated_x = physical_x * math.cos(rad) - physical_y * math.sin(rad)
        rotated_y = physical_x * math.sin(rad) + physical_y * math.cos(rad)
        
        # 缩放计算
        pixel_x = int(rotated_x * self.scale)
        pixel_y = int(rotated_y * self.scale)
        
        return pixel_x, pixel_y

def generate_test_2csv(num_pos=5, num_hid=5, file_path="2.csv"):
    """生成测试用的2.csv文件"""
    # 初始化坐标转换器（模拟position_1.py中的参数）
    transformer = CoordinateTransformer(
        zero_x=random.uniform(-5, 5),
        zero_y=random.uniform(-5, 5),
        scale=random.uniform(0.4, 0.6),
        rotation=random.uniform(-5, 5)
    )
    
    # 清除已有文件
    if os.path.exists(file_path):
        os.remove(file_path)
    
    # 生成POS类型数据（模拟position_1.py）
    for i in range(num_pos):
        # 生成随机目标物理坐标（模拟make_csv.py的生成逻辑）
        target_x = random.uniform(10, 100)
        target_y = random.uniform(10, 100)
        
        # 计算绝对物理坐标（包含零点偏移）
        abs_physical_x = target_x + transformer.zero_x
        abs_physical_y = target_y + transformer.zero_y
        
        # 转换为像素坐标
        pixel_x, pixel_y = transformer.convert_physical_to_pixel(
            abs_physical_x, abs_physical_y
        )
        
        # 写入数据
        write_pos_to_csv(
            file_path,
            index=i+1,
            abs_physical_x=abs_physical_x,
            abs_physical_y=abs_physical_y,
            pixel_x=pixel_x,
            pixel_y=pixel_y,
            zero_x=transformer.zero_x,
            zero_y=transformer.zero_y
        )
    
    # 生成HID类型数据（模拟processing.py）
    # 基于最后一个POS的像素坐标添加随机误差
    if num_pos > 0:
        last_pixel_x = pixel_x
        last_pixel_y = pixel_y
        
        for i in range(num_hid):
            # 添加随机误差（±5像素范围内）
            hid_pixel_x = last_pixel_x + random.randint(-5, 5)
            hid_pixel_y = last_pixel_y + random.randint(-5, 5)
            
            write_hid_to_csv(
                file_path,
                pixel_x=hid_pixel_x,
                pixel_y=hid_pixel_y
            )

def write_pos_to_csv(file_path, index, abs_physical_x, abs_physical_y,
                    pixel_x, pixel_y, zero_x, zero_y):
    """模拟position_1.py中的POS类型数据写入"""
    file_exists = os.path.exists(file_path)
    
    with open(file_path, 'a', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        
        # 写入表头
        if not file_exists:
            header = [
                "序号", "类型", "物理X坐标(mm)", "物理Y坐标(mm)",
                "像素X坐标", "像素Y坐标", "零点偏移X", "零点偏移Y", "保存时间"
            ]
            writer.writerow(header)
        
        # 写入数据行
        current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        writer.writerow([
            index,
            "POS",
            f"{abs_physical_x:.2f}",
            f"{abs_physical_y:.2f}",
            pixel_x,
            pixel_y,
            f"{zero_x:.2f}",
            f"{zero_y:.2f}",
            current_time
        ])

def write_hid_to_csv(file_path, pixel_x, pixel_y):
    """模拟processing.py中的HID类型数据写入"""
    if not os.path.exists(file_path):
        return
    
    # 获取当前序号（总行数）
    with open(file_path, 'r', encoding='utf-8') as rf:
        reader = csv.reader(rf)
        index = sum(1 for row in reader)  # 包含表头的行数
    
    with open(file_path, 'a', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        writer.writerow([
            index,
            "HID",
            "-",
            "-",
            pixel_x,
            pixel_y,
            "-",  # 补充原代码中缺失的零点偏移X
            "-",  # 补充原代码中缺失的零点偏移Y
            current_time
        ])

if __name__ == "__main__":
    # 生成包含5条POS记录和3条HID记录的测试文件
    generate_test_2csv(num_pos=5, num_hid=3)
    print("测试文件2.csv生成完成")