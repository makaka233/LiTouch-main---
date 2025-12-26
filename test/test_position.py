import pandas as pd
import numpy as np
import json
from typing import Tuple

def load_reference_target(ref_csv_path: str) -> Tuple[np.ndarray, np.ndarray]:
    """加载参考坐标系（custom_grid_points.csv），自动适配列名"""
    df = pd.read_csv(ref_csv_path)
    
    # 自动识别序号列和坐标列（兼容常见列名）
    id_col = next((col for col in ['序号', 'id', 'ID', '编号'] if col in df.columns), None)
    x_col = next((col for col in ['X坐标(mm)', 'X', 'x坐标(mm)'] if col in df.columns), None)
    y_col = next((col for col in ['Y坐标(mm)', 'Y', 'y坐标(mm)'] if col in df.columns), None)
    
    if not all([id_col, x_col, y_col]):
        raise ValueError(
            f"参考CSV缺少必要列！当前列名：{list(df.columns)}\n"
            f"需要包含：序号列（序号/id/ID）和坐标列（X坐标(mm)/Y坐标(mm)）"
        )
    
    # 按序号排序，确保与config.json对应
    df_sorted = df.sort_values(id_col).reset_index(drop=True)
    return df_sorted[id_col].values, df_sorted[[x_col, y_col]].values.astype(np.float64)

def load_source_config(config_json_path: str) -> Tuple[np.ndarray, np.ndarray]:
    """加载源坐标（config.json），提取points数组"""
    with open(config_json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    if 'points' not in data:
        raise KeyError(f"config.json缺少'points'字段！当前结构：{list(data.keys())}")
    
    # 按id排序，确保与参考CSV序号对应
    points = sorted(data['points'], key=lambda x: x['id'])
    return (
        np.array([p['id'] for p in points]),
        np.array([[p['X'], p['Y']] for p in points], dtype=np.float64)
    )

def compute_linear_transform(source: np.ndarray, target: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """计算线性变换（仿射）：目标坐标 = 源坐标 × 变换矩阵 + 平移向量"""
    if len(source) != len(target):
        raise ValueError(f"源点数量（{len(source)}）与目标点数量（{len(target)}）不匹配")
    if len(source) < 3:
        raise ValueError("至少需要3个对应点才能计算线性变换")
    
    # 最小二乘法构建方程组
    n = len(source)
    A = np.zeros((2*n, 6))
    b = np.zeros((2*n, 1))
    
    for i in range(n):
        A[2*i] = [source[i,0], source[i,1], 1, 0, 0, 0]  # X方向方程
        A[2*i+1] = [0, 0, 0, source[i,0], source[i,1], 1]# Y方向方程
        b[2*i] = target[i,0]
        b[2*i+1] = target[i,1]
    
    # 求解变换参数
    x, _, _, _ = np.linalg.lstsq(A, b, rcond=None)
    return (
        np.array([[x[0,0], x[1,0]], [x[3,0], x[4,0]]]),  # 2x2变换矩阵
        np.array([x[2,0], x[5,0]])                       # 2维平移向量
    )

def apply_transform(points: np.ndarray, mat: np.ndarray, trans: np.ndarray) -> np.ndarray:
    """应用线性变换：新坐标 = 原始坐标 × 变换矩阵 + 平移向量"""
    return np.dot(points, mat.T) + trans

def process_input_csv(input_path: str, output_path: str, mat: np.ndarray, trans: np.ndarray):
    """处理1.csv：读取→变换→生成1_1.csv，适配实际列名"""
    # 读取待转换文件
    df = pd.read_csv(input_path)
    
    # 关键修复：使用1.csv实际列名（X坐标(cm)/Y坐标(cm)）
    source_x_col = 'X坐标(cm)'
    source_y_col = 'Y坐标(cm)'
    
    # 验证列名存在
    missing_cols = [col for col in [source_x_col, source_y_col] if col not in df.columns]
    if missing_cols:
        raise ValueError(
            f"待转换CSV缺少坐标列：{missing_cols}\n"
            f"当前文件列名：{list(df.columns)}\n"
            f"若列名不同，请修改代码中 'source_x_col' 和 'source_y_col' 的值"
        )
    
    # 提取坐标（cm转mm，与参考坐标系单位一致）
    source_points_cm = df[[source_x_col, source_y_col]].values.astype(np.float64)
    source_points_mm = source_points_cm * 10  # 单位转换：cm → mm
    
    # 执行变换
    transformed_points = apply_transform(source_points_mm, mat, trans)
    
    # 生成输出文件（保留原始所有列，新增变换后坐标）
    df_output = df.copy()
    df_output['变换后X坐标(mm)'] = transformed_points[:, 0]
    df_output['变换后Y坐标(mm)'] = transformed_points[:, 1]
    df_output.to_csv(output_path, index=False, encoding='utf-8-sig')
    
    # 输出处理结果
    print(f"✅ 成功处理 {len(df_output)} 条数据")
    print(f"📁 输出文件：{output_path}")
    print(f"🔍 结果预览（前5行）：")
    print(df_output[['序号', source_x_col, source_y_col, '变换后X坐标(mm)', '变换后Y坐标(mm)']].head())

def main():
    # -------------------------- 配置参数（无需修改，已适配） --------------------------
    REF_CSV = "custom_grid_points.csv"   # 参考坐标系
    CONFIG_JSON = "config.json"          # 源坐标（用于计算变换规则）
    INPUT_CSV = "  .csv"                  # 待转换文件
    OUTPUT_CSV = "1_1.csv"               # 输出文件
    # -----------------------------------------------------------------------------------

    try:
        print("🔍 加载参考坐标和源坐标...")
        ref_ids, target_points = load_reference_target(REF_CSV)
        cfg_ids, source_points = load_source_config(CONFIG_JSON)
        
        print(f"✅ 参考点数量：{len(ref_ids)}，源点数量：{len(cfg_ids)}")
        
        print("\n📐 计算线性变换矩阵...")
        transform_mat, translation = compute_linear_transform(source_points, target_points)
        print(f"变换矩阵：\n{transform_mat.round(6)}")
        print(f"平移向量：{translation.round(2)}")
        
        print("\n⚡ 应用变换到1.csv...")
        process_input_csv(INPUT_CSV, OUTPUT_CSV, transform_mat, translation)
        
        print("\n🎉 坐标变换任务全部完成！")

    except Exception as e:
        print(f"\n❌ 执行失败：{str(e)}")
        print("💡 解决方案：")
        if "缺少坐标列" in str(e):
            print("  1. 打开1.csv查看实际坐标列名")
            print("  2. 修改代码中 'source_x_col' 和 'source_y_col' 为实际列名")
        elif "points" in str(e):
            print("  1. 检查config.json是否包含'points'数组")
            print("  2. 确保points格式：[{\"id\":1,\"X\":100,\"Y\":200}, ...]")

if __name__ == "__main__":
    main()