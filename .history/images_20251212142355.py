import re
import matplotlib.pyplot as plt
import numpy as np

def parse_log_input():
    """解析终端输入的日志数据，提取聚类信息"""
    print("请粘贴日志数据（输入完成后按 Ctrl+D (Linux/Mac) 或 Ctrl+Z (Windows) 结束输入）：")
    lines = []
    try:
        while True:
            line = input()
            lines.append(line.strip())
    except EOFError:
        pass

    # 正则表达式匹配聚类数据
    pattern = r'聚类 (\d+): 方位角=([-+]?\d+\.?\d*) \(0.01°\), 距离=([-+]?\d+\.?\d*) mm'
    clusters = []
    
    for line in lines:
        match = re.search(pattern, line)
        if match:
            cluster_id = int(match.group(1))
            # 方位角原始值 * 0.01 转换为实际角度
            azimuth_raw = float(match.group(2))
            azimuth = azimuth_raw * 0.01
            distance = float(match.group(3))  # 距离（mm）
            clusters.append({
                'id': cluster_id,
                'azimuth': azimuth,
                'distance': distance
            })
    
    if not clusters:
        raise ValueError("未解析到任何聚类数据，请检查输入格式")
    
    # 按聚类ID排序
    clusters.sort(key=lambda x: x['id'])
    return clusters

def plot_clusters(clusters):
    """绘制极坐标图，标注各聚类位置"""
    # 设置中文字体（避免标签乱码）
    plt.rcParams['font.sans-serif'] = ['SimHei']  # 黑体
    plt.rcParams['axes.unicode_minus'] = False    # 正常显示负号

    # 创建极坐标图
    fig, ax = plt.subplots(figsize=(12, 10), subplot_kw=dict(projection='polar'))
    
    # 极坐标的角度需要转换为弧度，且matplotlib极坐标0度在右侧，需调整
    angles = []
    distances = []
    labels = []
    
    for cluster in clusters:
        # 转换角度：matplotlib极坐标顺时针为正，0度在右侧，需将方位角转换为标准极坐标
        # 原始方位角（角度制）转换为弧度，调整方向
        angle_rad = np.radians(-cluster['azimuth'])  # 负号调整旋转方向
        angles.append(angle_rad)
        distances.append(cluster['distance'])
        labels.append(f"聚类{cluster['id']}")
    
    # 绘制散点图
    scatter = ax.scatter(angles, distances, c=range(len(clusters)), 
                         cmap='hsv', s=100, alpha=0.8, edgecolors='black')
    
    # 标注每个聚类的ID
    for angle, dist, label in zip(angles, distances, labels):
        ax.text(angle, dist + max(distances)*0.01, label, 
                ha='center', va='center', fontsize=8, fontweight='bold')
    
    # 设置图表样式
    ax.set_title('聚类位置极坐标分布图', fontsize=16, pad=20)
    ax.set_theta_zero_location('E')  # 0度在右侧
    ax.set_theta_direction(-1)       # 角度逆时针增加
    ax.grid(True, alpha=0.3)
    
    # 设置距离轴标签
    ax.set_rlabel_position(0)  # 距离标签在0度方向
    plt.tight_layout()
    plt.show()

def main():
    """主函数"""
    try:
        # 解析输入数据
        clusters = parse_log_input()
        
        # 打印解析结果
        print("\n解析到的聚类数据：")
        print("-" * 60)
        print(f"{'聚类ID':<6} {'方位角(°)':<12} {'距离(mm)':<10}")
        print("-" * 60)
        for c in clusters:
            print(f"{c['id']:<6} {c['azimuth']:<12.2f} {c['distance']:<10.1f}")
        
        # 绘制图像
        plot_clusters(clusters)
        
    except ValueError as e:
        print(f"错误：{e}")
    except Exception as e:
        print(f"程序异常：{e}")

if __name__ == "__main__":
    main()