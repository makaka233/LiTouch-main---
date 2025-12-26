import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from scipy.spatial.distance import cdist
import os

# 设置中文显示
plt.rcParams["font.family"] = ["SimHei", "WenQuanYi Micro Hei", "Heiti TC"]
plt.rcParams["axes.unicode_minus"] = False  # 正确显示负号

class CoordinateAccuracyAnalyzer:
    def __init__(self, input_file="2.csv"):
        """初始化分析器"""
        self.input_file = input_file
        self.data = None
        self.groups = None
        self.results = None
        
    def load_data(self):
        """加载CSV数据并进行基本验证"""
        if not os.path.exists(self.input_file):
            raise FileNotFoundError(f"文件 {self.input_file} 不存在")
            
        # 读取CSV文件
        self.data = pd.read_csv(self.input_file)
        
        # 验证必要的列是否存在
        required_columns = ["X坐标(cm)", "Y坐标(cm)"]
        for col in required_columns:
            if col not in self.data.columns:
                raise ValueError(f"CSV文件缺少必要的列: {col}")
                
        print(f"成功加载数据，共 {len(self.data)} 行")
        return self
        
    def group_data(self):
        """将数据分组：1个pos后跟随50个HID数据"""
        # 假设pos数据通过某种标记区分（这里假设第一行是pos，之后每50行为一组HID数据）
        # 如果实际数据有不同的标记方式，需要修改此处逻辑
        groups = []
        pos_index = 0
        
        while pos_index < len(self.data):
            # 获取pos点（参考点）
            pos_point = self.data.iloc[pos_index]
            
            # 获取后续50个HID点
            end_index = pos_index + 51
            if end_index > len(self.data):
                end_index = len(self.data)
            hid_points = self.data.iloc[pos_index+1:end_index]
            
            groups.append({
                "pos_index": pos_index,
                "pos_x": pos_point["X坐标(cm)"],
                "pos_y": pos_point["Y坐标(cm)"],
                "hid_points": hid_points
            })
            
            pos_index = end_index
            
        self.groups = groups
        print(f"数据分组完成，共 {len(groups)} 个pos点，每个pos点对应最多50个HID数据点")
        return self
        
    def calculate_accuracy(self):
        """计算每个pos点的测量精度和方差"""
        if self.groups is None:
            self.group_data()
            
        results = []
        
        for i, group in enumerate(self.groups):
            pos_x, pos_y = group["pos_x"], group["pos_y"]
            hid_points = group["hid_points"]
            
            if len(hid_points) == 0:
                continue
                
            # 计算每个HID点到pos点的距离
            distances = np.sqrt(
                (hid_points["X坐标(cm)"] - pos_x)**2 + 
                (hid_points["Y坐标(cm)"] - pos_y)** 2
            )
            
            # 计算统计指标
            avg_distance = np.mean(distances)  # 平均误差（精度）
            std_distance = np.std(distances)   # 标准差
            max_distance = np.max(distances)   # 最大误差
            min_distance = np.min(distances)   # 最小误差
            
            # 计算X和Y方向的方差
            var_x = np.var(hid_points["X坐标(cm)"])
            var_y = np.var(hid_points["Y坐标(cm)"])
            
            results.append({
                "pos_id": i + 1,
                "pos_x": pos_x,
                "pos_y": pos_y,
                "hid_count": len(hid_points),
                "avg_error": avg_distance,
                "std_error": std_distance,
                "max_error": max_distance,
                "min_error": min_distance,
                "var_x": var_x,
                "var_y": var_y,
                "hid_points": hid_points
            })
            
        self.results = pd.DataFrame(results)
        print("精度计算完成")
        return self
        
    def print_summary(self):
        """打印精度分析摘要"""
        if self.results is None:
            self.calculate_accuracy()
            
        print("\n===== 精度分析摘要 =====")
        print(f"总pos点数量: {len(self.results)}")
        print(f"平均误差: {self.results['avg_error'].mean():.4f} cm")
        print(f"误差标准差: {self.results['std_error'].mean():.4f} cm")
        print(f"最大误差: {self.results['max_error'].max():.4f} cm")
        print(f"X方向方差均值: {self.results['var_x'].mean():.4f}")
        print(f"Y方向方差均值: {self.results['var_y'].mean():.4f}")
        
        # 打印每个pos点的详细结果
        print("\n===== 各pos点精度详情 =====")
        print(self.results[["pos_id", "pos_x", "pos_y", "hid_count", "avg_error", "std_error", "var_x", "var_y"]].round(4).to_string(index=False))
        return self
        
    def plot_heatmap(self, output_file="accuracy_heatmap.png"):
        """生成误差热力图"""
        if self.results is None:
            self.calculate_accuracy()
            
        # 创建网格用于插值
        grid_x, grid_y = np.mgrid[
            self.results["pos_x"].min():self.results["pos_x"].max():100j,
            self.results["pos_y"].min():self.results["pos_y"].max():100j
        ]
        
        # 使用径向基函数插值
        from scipy.interpolate import Rbf
        rbf = Rbf(
            self.results["pos_x"], 
            self.results["pos_y"], 
            self.results["avg_error"], 
            function='multiquadric'
        )
        grid_z = rbf(grid_x, grid_y)
        
        # 绘制热力图
        plt.figure(figsize=(12, 10))
        plt.subplot(111)
        
        # 绘制热力图
        im = plt.imshow(
            grid_z.T, 
            extent=[
                self.results["pos_x"].min(), 
                self.results["pos_x"].max(), 
                self.results["pos_y"].min(), 
                self.results["pos_y"].max()
            ], 
            origin='lower', 
            cmap='viridis'
        )
        
        # 叠加原始点
        plt.scatter(
            self.results["pos_x"], 
            self.results["pos_y"], 
            c=self.results["avg_error"], 
            edgecolors='black', 
            s=50, 
            cmap='viridis'
        )
        
        # 添加颜色条和标题
        plt.colorbar(im, label='平均误差 (cm)')
        plt.title('坐标检测精度热力图', fontsize=15)
        plt.xlabel('X坐标 (cm)')
        plt.ylabel('Y坐标 (cm)')
        plt.grid(True, alpha=0.3)
        
        plt.tight_layout()
        plt.savefig(output_file, dpi=300, bbox_inches='tight')
        print(f"\n热力图已保存至 {output_file}")
        return self
        
    def plot_error_distribution(self, output_file="error_distribution.png"):
        """绘制误差分布直方图"""
        if self.results is None:
            self.calculate_accuracy()
            
        plt.figure(figsize=(10, 6))
        sns.histplot(
            self.results["avg_error"], 
            bins=20, 
            kde=True,
            color='skyblue'
        )
        plt.axvline(
            self.results["avg_error"].mean(), 
            color='red', 
            linestyle='dashed', 
            linewidth=1,
            label=f'平均值: {self.results["avg_error"].mean():.4f} cm'
        )
        plt.title('各pos点平均误差分布', fontsize=15)
        plt.xlabel('平均误差 (cm)')
        plt.ylabel('频数')
        plt.grid(True, alpha=0.3)
        plt.legend()
        
        plt.tight_layout()
        plt.savefig(output_file, dpi=300, bbox_inches='tight')
        print(f"误差分布图已保存至 {output_file}")
        return self
        
    def plot_pos_with_hid(self, pos_id=None, output_file="pos_with_hid.png"):
        """绘制特定pos点及其对应的HID点分布"""
        if self.results is None:
            self.calculate_accuracy()
            
        # 如果未指定pos_id，使用第一个pos点
        if pos_id is None or pos_id < 1 or pos_id > len(self.results):
            pos_id = 1
            print(f"使用默认pos点: {pos_id}")
            
        pos_data = self.results[self.results["pos_id"] == pos_id].iloc[0]
        hid_points = pos_data["hid_points"]
        
        plt.figure(figsize=(10, 8))
        
        # 绘制HID点
        plt.scatter(
            hid_points["X坐标(cm)"], 
            hid_points["Y坐标(cm)"], 
            alpha=0.6, 
            label=f'HID点 ({len(hid_points)}个)'
        )
        
        # 绘制pos点（参考点）
        plt.scatter(
            pos_data["pos_x"], 
            pos_data["pos_y"], 
            color='red', 
            s=100, 
            marker='*', 
            label=f'POS点 (ID: {pos_id})'
        )
        
        # 绘制误差圆
        circle = plt.Circle(
            (pos_data["pos_x"], pos_data["pos_y"]), 
            pos_data["avg_error"], 
            color='green', 
            fill=False, 
            linestyle='--',
            label=f'平均误差: {pos_data["avg_error"]:.4f} cm'
        )
        plt.gca().add_patch(circle)
        
        plt.title(f'POS点 {pos_id} 与对应HID点分布', fontsize=15)
        plt.xlabel('X坐标 (cm)')
        plt.ylabel('Y坐标 (cm)')
        plt.grid(True, alpha=0.3)
        plt.legend()
        
        plt.tight_layout()
        plt.savefig(f"{pos_id}_{output_file}", dpi=300, bbox_inches='tight')
        print(f"POS点 {pos_id} 分布图已保存至 {pos_id}_{output_file}")
        return self

if __name__ == "__main__":
    # 创建分析器实例并执行完整分析流程
    analyzer = CoordinateAccuracyAnalyzer("2.csv")
    
    try:
        (analyzer
            .load_data()
            .group_data()
            .calculate_accuracy()
            .print_summary()
            .plot_heatmap()
            .plot_error_distribution()
            .plot_pos_with_hid()  # 绘制第一个pos点的详细分布
        )
        print("\n分析完成！")
    except Exception as e:
        print(f"分析过程出错: {str(e)}")