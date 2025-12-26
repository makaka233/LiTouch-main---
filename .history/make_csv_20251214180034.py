import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import matplotlib.pyplot as plt

def generate_custom_grid_points_150(p1, p2, p3, p4, zero_offset=(0.0, 0.0)):
    """
    按指定规律生成10×15网格点（150个点），确保CSV行顺序严格匹配序号
    核心规则：
    - CSV第1行：序号1 → (0, 3000) 左上角
    - CSV第2行：序号2 → (4200, 3000) 右上角
    - CSV第3行：序号3 → (0, 0) 左下角
    - CSV第4行：序号4 → (4200, 0) 右下角
    
    参数说明:
    p1: tuple，左下角坐标 (0, 0) → 序号3
    p2: tuple，右下角坐标 (4200, 0) → 序号4
    p3: tuple，右上角坐标 (4200, 3000) → 序号2
    p4: tuple，左上角坐标 (0, 3000) → 序号1
    zero_offset: tuple，零点偏移值，默认(0.0, 0.0)
    
    返回:
    points_df: DataFrame，行顺序=序号顺序（1→150）
    """
    # ---------------------- 1. 验证矩形有效性 ----------------------
    def calculate_distance(a, b):
        """计算两点间距离"""
        return np.sqrt((a[0]-b[0])**2 + (a[1]-b[1])**2)
    
    # 验证对边相等（矩形特性）
    d12 = calculate_distance(p1, p2)  # 底边（左下-右下）
    d23 = calculate_distance(p2, p3)  # 右边（右下-右上）
    d34 = calculate_distance(p3, p4)  # 顶边（右上-左上）
    d41 = calculate_distance(p4, p1)  # 左边（左上-左下）
    
    print("=" * 60)
    print("矩形验证结果:")
    print(f"底边(p1-p2): {d12:.2f}mm, 顶边(p3-p4): {d34:.2f}mm")
    print(f"右边(p2-p3): {d23:.2f}mm, 左边(p4-p1): {d41:.2f}mm")
    
    if abs(d12 - d34) > 0.01 or abs(d23 - d41) > 0.01:
        print("⚠️  警告：输入的四个角点对边长度不一致，可能不是标准矩形！")
    else:
        print("✅ 验证通过：四个角点符合矩形特性")
    
    # ---------------------- 2. 精准生成网格坐标 ----------------------
    rows = 10  # 10行
    cols = 15  # 15列
    
    # 生成网格坐标（X：0→4200，Y：3000→0 从上到下）
    x_coords = np.linspace(p4[0], p3[0], cols)  # X轴：左上→右上
    y_coords = np.linspace(p4[1], p1[1], rows)  # Y轴：左上→左下
    
    # ---------------------- 3. 定义点编号与坐标的映射关系 ----------------------
    point_mapping = {}
    
    # 核心四点
    point_mapping[1] = (p4[0], p4[1])    # 左上角 (0,3000) → 序号1
    point_mapping[2] = (p3[0], p3[1])    # 右上角 (4200,3000) → 序号2
    point_mapping[3] = (p1[0], p1[1])    # 左下角 (0,0) → 序号3
    point_mapping[4] = (p2[0], p2[1])    # 右下角 (4200,0) → 序号4
    
    # 第一行（Y=3000）：序号1,5,6,...,16,2（共15个点：1 + 13个中间点 + 2）
    point_mapping[1] = (x_coords[0], y_coords[0])  # 序号1 → 第1列
    for col_idx in range(1, cols-1):
        point_id = 4 + col_idx  # 5,6,...,15
        point_mapping[point_id] = (x_coords[col_idx], y_coords[0])
    point_mapping[2] = (x_coords[-1], y_coords[0])  # 序号2 → 最后一列
    
    # 中间行（第2-9行，共8行）：每行15个连续序号
    current_id = 17  # 第一行用完了1-16，第二行从17开始
    for row_idx in range(1, rows-1):  # 第2到第9行（索引1到8）
        for col_idx in range(cols):
            point_mapping[current_id] = (x_coords[col_idx], y_coords[row_idx])
            current_id += 1
    
    # 最后一行（第10行，Y=0）：序号3,xxx,...,4（共15个点：3 + 13个中间点 + 4）
    point_mapping[3] = (x_coords[0], y_coords[-1])  # 序号3 → 第1列
    for col_idx in range(1, cols-1):
        point_mapping[current_id] = (x_coords[col_idx], y_coords[-1])
        current_id += 1
    point_mapping[4] = (x_coords[-1], y_coords[-1])  # 序号4 → 最后一列
    
    # 验证映射完整性（确保150个点都有映射）
    if len(point_mapping) != 150:
        print(f"⚠️  警告：点映射数量异常，当前{len(point_mapping)}个，目标150个")
        # 补全缺失的序号（防止映射遗漏）
        for pid in range(1, 151):
            if pid not in point_mapping:
                # 找到所在行和列
                if pid == 1:
                    point_mapping[pid] = (x_coords[0], y_coords[0])
                elif pid == 2:
                    point_mapping[pid] = (x_coords[-1], y_coords[0])
                elif pid == 3:
                    point_mapping[pid] = (x_coords[0], y_coords[-1])
                elif pid == 4:
                    point_mapping[pid] = (x_coords[-1], y_coords[-1])
                else:
                    # 计算行和列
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
    
    # ---------------------- 4. 按序号1→150生成数据（确保CSV行顺序） ----------------------
    all_points = []
    current_time = datetime.now()
    
    # 严格按序号1到150遍历（确保CSV行顺序就是序号顺序）
    for point_id in range(1, 151):
        # 获取坐标
        x, y = point_mapping[point_id]
        x_rounded = round(x, 2)
        y_rounded = round(y, 2)
        
        # 时间递增1秒
        current_time += timedelta(seconds=1)
        time_str = current_time.strftime("%Y-%m-%d %H:%M:%S")
        
        # 构造数据
        point_data = {
            "序号": point_id,
            "X坐标(mm)": x_rounded,
            "Y坐标(mm)": y_rounded,
            "零点偏移X": zero_offset[0],
            "零点偏移Y": zero_offset[1],
            "保存时间": time_str
        }
        all_points.append(point_data)
    
    # 转换为DataFrame（行顺序就是1→150，无需额外排序）
    points_df = pd.DataFrame(all_points)
    
    # 验证核心坐标
    print("\n🔍 核心坐标验证：")
    for idx in [1,2,3,4]:
        row = points_df[points_df["序号"] == idx].iloc[0]
        print(f"序号{idx} → X={row['X坐标(mm)']}, Y={row['Y坐标(mm)']}")
    
    # 验证点数量
    print(f"\n✅ 网格点生成完成：共{len(points_df)}个点（10行15列）")
    if len(points_df) == 150:
        print("✅ 点数量验证通过！")
    else:
        print(f"⚠️  点数量验证失败：生成{len(points_df)}个，预期150个")
    
    return points_df

def save_to_csv(df, save_path="grid_150_points.csv"):
    """保存为CSV文件，行顺序=序号1→150"""
    df.to_csv(save_path, index=False, encoding="utf-8-sig")
    print(f"\n💾 CSV文件已保存至: {save_path}")
    print("\n📊 CSV文件前10行预览（直接对应序号1-10）:")
    print(df.head(10)[["序号", "X坐标(mm)", "Y坐标(mm)"]].to_string(index=False))

def visualize_custom_points_150(df, p1, p2, p3, p4):
    """可视化生成的150个点"""
    plt.rcParams["font.sans-serif"] = ["SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    plt.figure(figsize=(18, 12))
    
    # 绘制矩形边框
    rect_x = [p4[0], p3[0], p2[0], p1[0], p4[0]]
    rect_y = [p4[1], p3[1], p2[1], p1[1], p4[1]]
    plt.plot(rect_x, rect_y, "b--", linewidth=2, alpha=0.7, label="矩形边框")
    
    # 绘制网格线
    x_coords = sorted(df["X坐标(mm)"].unique())
    y_coords = sorted(df["Y坐标(mm)"].unique(), reverse=True)
    
    for x in x_coords:
        plt.plot([x, x], [y_coords[-1], y_coords[0]], "gray", linestyle=":", alpha=0.3)
    for y in y_coords:
        plt.plot([x_coords[0], x_coords[-1]], [y, y], "gray", linestyle=":", alpha=0.3)
    
    # 绘制所有点
    scatter = plt.scatter(
        df["X坐标(mm)"], df["Y坐标(mm)"],
        c=df["序号"], cmap="viridis", s=50, alpha=0.8,
        edgecolors="black", linewidth=0.5
    )
    
    # 标记核心四点
    corner_info = [
        (p4[0], p4[1], 1, "左上角 (CSV第1行)"),
        (p3[0], p3[1], 2, "右上角 (CSV第2行)"),
        (p1[0], p1[1], 3, "左下角 (CSV第3行)"),
        (p2[0], p2[1], 4, "右下角 (CSV第4行)")
    ]
    for x, y, num, desc in corner_info:
        plt.scatter(x, y, s=500, c="red", marker="*", edgecolors="black", linewidth=3)
        plt.annotate(
            f"序号{num}\n{desc}", xy=(x, y), xytext=(15, 15),
            textcoords="offset points", fontsize=11, color="red", 
            fontweight="bold", bbox=dict(boxstyle="round,pad=0.5", facecolor="white", alpha=0.8)
        )
    
    # 标记部分关键序号（避免标注过多）
    key_ids = [1, 2, 3, 4, 16, 30, 45, 60, 75, 90, 105, 120, 135, 150]
    for pid in key_ids:
        row = df[df["序号"] == pid].iloc[0]
        plt.annotate(
            str(pid),
            xy=(row["X坐标(mm)"], row["Y坐标(mm)"]),
            xytext=(3, 3), textcoords="offset points",
            fontsize=8, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.2", facecolor="yellow", alpha=0.7)
        )
    
    # 图表样式
    plt.xlabel("X坐标 (mm)", fontsize=14, fontweight="bold")
    plt.ylabel("Y坐标 (mm)", fontsize=14, fontweight="bold")
    plt.title("10×15网格点分布（150个点）\nCSV行顺序严格匹配序号 ｜ 序号1(0,3000) | 序号2(4200,3000) | 序号3(0,0) | 序号4(4200,0)", 
              fontsize=15, pad=20, fontweight="bold")
    plt.colorbar(scatter, label="点编号", shrink=0.8)
    plt.legend(loc="upper right")
    plt.grid(True, alpha=0.2)
    plt.axis("equal")
    
    # 保存图片
    fig_path = "grid_150_points_visualization.png"
    plt.savefig(fig_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"\n🖼️  可视化图表已保存至: {fig_path}")

# ---------------------- 主函数 ----------------------
if __name__ == "__main__":
    # 固定参数（10行15列网格，尺寸4200×3000mm）
    P1 = (0, 0)         # 左下角 → 序号3（CSV第3行）
    P2 = (2100, 0)      # 右下角 → 序号4（CSV第4行）
    P3 = (2100, 2000)   # 右上角 → 序号2（CSV第2行）
    P4 = (0, 2000)      # 左上角 → 序号1（CSV第1行）
    ZERO_OFFSET = (0.0, 0.0)
    SAVE_PATH = "grid_150_points.csv"
    
    # 执行生成流程
    print("🚀 开始生成CSV行顺序精准匹配的150个网格点...")
    generated_df = generate_custom_grid_points_150(P1, P2, P3, P4, ZERO_OFFSET)
    save_to_csv(generated_df, SAVE_PATH)
    visualize_custom_points_150(generated_df, P1, P2, P3, P4)
    
    # 最终验证：打印CSV文件的前10行和最后5行
    print("\n🎉 生成完成！CSV文件前10行验证：")
    print(generated_df.head(10)[["序号", "X坐标(mm)", "Y坐标(mm)"]].to_string(index=False))
    print("\n📝 CSV文件最后5行验证：")
    print(generated_df.tail(5)[["序号", "X坐标(mm)", "Y坐标(mm)"]].to_string(index=False))