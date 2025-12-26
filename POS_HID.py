import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from scipy.spatial import distance
import os

# 设置中文显示
plt.rcParams["font.sans-serif"] = ["SimHei", "WenQuanYi Micro Hei", "Heiti TC"]
plt.rcParams["axes.unicode_minus"] = False  # 正确显示负号

class CoordinateAnalyzer:
    def __init__(self, csv_path="2.csv"):
        """初始化分析器，加载CSV数据"""
        self.csv_path = csv_path
        self.data = None
        self.pos_data = None
        self.hid_data = None  # 补充hid_data定义
        self.hid_groups = None
        self.error_data = None
        
    def load_data(self):
        """加载并预处理CSV数据"""
        if not os.path.exists(self.csv_path):
            raise FileNotFoundError(f"未找到数据文件: {self.csv_path}")
            
        # 读取CSV文件
        self.data = pd.read_csv(self.csv_path)
        
        # 检查必要的列是否存在
        required_columns = ["序号", "类型", "物理X坐标(mm)", "物理Y坐标(mm)", 
                           "像素X坐标", "像素Y坐标", "零点偏移X", "零点偏移Y"]
        missing_cols = [col for col in required_columns if col not in self.data.columns]
        if missing_cols:
            raise ValueError(f"数据文件缺少必要的列: {missing_cols}")
            
        # 分离POS和HID数据
        self.pos_data = self.data[self.data["类型"] == "POS"].copy()
        self.hid_data = self.data[self.data["类型"] == "HID"].copy()
        
        # 转换数据类型
        numeric_cols = ["物理X坐标(mm)", "物理Y坐标(mm)", "像素X坐标", "像素Y坐标", 
                       "零点偏移X", "零点偏移Y"]
        for col in numeric_cols:
            self.pos_data[col] = pd.to_numeric(self.pos_data[col], errors="coerce")
            self.hid_data[col] = pd.to_numeric(self.hid_data[col], errors="coerce")
            
        # 按POS点分组HID数据（每个POS点后跟随的HID数据）
        self._group_hid_by_pos()
        
        print(f"数据加载完成: {len(self.pos_data)}个POS点, {len(self.hid_data)}个HID点")
        
    def _group_hid_by_pos(self):
        if self.pos_data.empty or self.hid_data.empty:
            self.hid_groups = {}
            return
        
        # 关键：获取原始数据中所有行的 序号+类型 信息（保留行顺序）
        # 因为pos_data和hid_data是筛选后的，行顺序丢失，需要从原始data中提取
        data_with_order = self.data[["序号", "类型"]].reset_index(drop=True)
        
        self.hid_groups = {}
        current_pos_key = None  # 当前基准POS点的序号
        
        for _, row in data_with_order.iterrows():
            idx = row["序号"]
            dtype = row["类型"]
            
            if dtype == "POS":
                # 遇到POS点，更新当前基准POS点
                current_pos_key = idx
                # 初始化该POS点的HID列表
                if current_pos_key not in self.hid_groups:
                    self.hid_groups[current_pos_key] = []
            elif dtype == "HID" and current_pos_key is not None:
                # 遇到HID点，且有当前基准POS点，则添加到对应分组
                # 从hid_data中找到该行的完整数据
                hid_row = self.hid_data[self.hid_data["序号"] == idx].iloc[0]
                self.hid_groups[current_pos_key].append(hid_row)
    
    def calculate_errors(self):
        """计算每个HID点相对于对应POS点的误差"""
        if not self.hid_groups or self.pos_data.empty:
            raise ValueError("请先加载数据并确保存在POS和HID数据")
            
        error_records = []
        
        for pos_idx, hid_rows in self.hid_groups.items():
            # 获取对应的POS点数据
            pos_row = self.pos_data[self.pos_data["序号"] == pos_idx].iloc[0]
            
            # POS点的像素坐标
            pos_pixel_x = pos_row["像素X坐标"]
            pos_pixel_y = pos_row["像素Y坐标"]
            
            # 计算每个HID点的误差
            for hid_row in hid_rows:
                hid_pixel_x = hid_row["像素X坐标"]
                hid_pixel_y = hid_row["像素Y坐标"]
                
                # 计算像素坐标误差
                error_x = hid_pixel_x - pos_pixel_x
                error_y = hid_pixel_y - pos_pixel_y
                euclidean_error = distance.euclidean(
                    (hid_pixel_x, hid_pixel_y), 
                    (pos_pixel_x, pos_pixel_y)
                )
                
                error_records.append({
                    "pos_index": pos_idx,
                    "hid_index": hid_row["序号"],
                    "pos_pixel_x": pos_pixel_x,
                    "pos_pixel_y": pos_pixel_y,
                    "hid_pixel_x": hid_pixel_x,
                    "hid_pixel_y": hid_pixel_y,
                    "error_x": error_x,
                    "error_y": error_y,
                    "euclidean_error": euclidean_error
                })
        
        self.error_data = pd.DataFrame(error_records)
        return self.error_data
    
    def analyze_statistics(self):
        """分析误差的统计特性（新增最大/最小误差计算）"""
        if self.error_data is None:
            self.calculate_errors()
            
        if self.error_data.empty:
            raise ValueError("没有可分析的误差数据")
            
        # 总体统计（新增最大/最小误差项）
        overall_stats = {
            "平均X误差": self.error_data["error_x"].mean(),
            "平均Y误差": self.error_data["error_y"].mean(),
            "平均欧式距离误差": self.error_data["euclidean_error"].mean(),
            "X误差标准差": self.error_data["error_x"].std(),
            "Y误差标准差": self.error_data["error_y"].std(),
            "欧式距离误差标准差": self.error_data["euclidean_error"].std(),
            "X误差方差": self.error_data["error_x"].var(),
            "Y误差方差": self.error_data["error_y"].var(),
            "欧式距离误差方差": self.error_data["euclidean_error"].var(),
            # 新增：最大误差
            "最大X误差": self.error_data["error_x"].max(),
            "最大Y误差": self.error_data["error_y"].max(),
            "最大欧式距离误差": self.error_data["euclidean_error"].max(),
            # 新增：最小误差
            "最小X误差": self.error_data["error_x"].min(),
            "最小Y误差": self.error_data["error_y"].min(),
            "最小欧式距离误差": self.error_data["euclidean_error"].min(),
            # 新增：最大绝对误差（更实用的指标）
            "最大绝对X误差": self.error_data["error_x"].abs().max(),
            "最大绝对Y误差": self.error_data["error_y"].abs().max()
        }
        
        # 按POS点统计（同样新增最大/最小误差）
        pos_stats = self.error_data.groupby("pos_index").agg({
            "error_x": ["mean", "std", "var", "max", "min", lambda x: x.abs().max()],
            "error_y": ["mean", "std", "var", "max", "min", lambda x: x.abs().max()],
            "euclidean_error": ["mean", "std", "var", "max", "min"]
        })
        
        # 重命名按POS点统计的列名（更清晰）
        pos_stats.columns = [
            "X误差均值", "X误差标准差", "X误差方差", "X误差最大值", "X误差最小值", "X误差最大绝对值",
            "Y误差均值", "Y误差标准差", "Y误差方差", "Y误差最大值", "Y误差最小值", "Y误差最大绝对值",
            "欧式误差均值", "欧式误差标准差", "欧式误差方差", "欧式误差最大值", "欧式误差最小值"
        ]
        
        return overall_stats, pos_stats
    
    def print_extreme_errors(self):
        """专门打印最大/最小误差信息（含对应索引）"""
        if self.error_data is None:
            self.calculate_errors()
            
        if self.error_data.empty:
            raise ValueError("没有可分析的误差数据")
        
        # 找到最大/最小误差对应的行
        max_x_row = self.error_data.loc[self.error_data["error_x"].idxmax()]
        min_x_row = self.error_data.loc[self.error_data["error_x"].idxmin()]
        max_y_row = self.error_data.loc[self.error_data["error_y"].idxmax()]
        min_y_row = self.error_data.loc[self.error_data["error_y"].idxmin()]
        max_eu_row = self.error_data.loc[self.error_data["euclidean_error"].idxmax()]
        min_eu_row = self.error_data.loc[self.error_data["euclidean_error"].idxmin()]
        
        # 打印极值信息
        print("\n===== 误差极值详细信息 =====")
        print(f"【X轴误差】")
        print(f"  最大值: {max_x_row['error_x']:.4f} 像素 | 对应POS序号: {max_x_row['pos_index']} | 对应HID序号: {max_x_row['hid_index']}")
        print(f"  最小值: {min_x_row['error_x']:.4f} 像素 | 对应POS序号: {min_x_row['pos_index']} | 对应HID序号: {min_x_row['hid_index']}")
        print(f"  最大绝对值: {self.error_data['error_x'].abs().max():.4f} 像素")
        
        print(f"\n【Y轴误差】")
        print(f"  最大值: {max_y_row['error_y']:.4f} 像素 | 对应POS序号: {max_y_row['pos_index']} | 对应HID序号: {max_y_row['hid_index']}")
        print(f"  最小值: {min_y_row['error_y']:.4f} 像素 | 对应POS序号: {min_y_row['pos_index']} | 对应HID序号: {min_y_row['hid_index']}")
        print(f"  最大绝对值: {self.error_data['error_y'].abs().max():.4f} 像素")
        
        print(f"\n【欧式距离误差】")
        print(f"  最大值: {max_eu_row['euclidean_error']:.4f} 像素 | 对应POS序号: {max_eu_row['pos_index']} | 对应HID序号: {max_eu_row['hid_index']}")
        print(f"  最小值: {min_eu_row['euclidean_error']:.4f} 像素 | 对应POS序号: {min_eu_row['pos_index']} | 对应HID序号: {min_eu_row['hid_index']}")
    
    def plot_error_heatmap(self, bins=30, figsize=(12, 10)):
        """绘制误差分布热力图"""
        if self.error_data is None:
            self.calculate_errors()
            
        if self.error_data.empty:
            raise ValueError("没有可绘制的误差数据")
            
        plt.figure(figsize=figsize)
        
        # 创建2D直方图
        heatmap, xedges, yedges = np.histogram2d(
            self.error_data["pos_pixel_x"], 
            self.error_data["pos_pixel_y"],
            bins=bins,
            weights=self.error_data["euclidean_error"]
        )
        
        # 计算每个网格的平均误差
        count, _, _ = np.histogram2d(
            self.error_data["pos_pixel_x"], 
            self.error_data["pos_pixel_y"],
            bins=bins
        )
        heatmap = np.divide(heatmap, count, out=np.zeros_like(heatmap), where=count != 0)
        
        # 绘制热力图
        extent = [xedges[0], xedges[-1], yedges[0], yedges[-1]]
        im = plt.imshow(heatmap.T, extent=extent, origin="lower", cmap="jet", interpolation="bilinear")
        
        plt.colorbar(im, label="平均欧式距离误差 (像素)")
        plt.xlabel("POS点X像素坐标")
        plt.ylabel("POS点Y像素坐标")
        plt.title("各位置HID相对POS的误差热力图")
        plt.grid(True, alpha=0.3)
        
        return plt.gcf()
    
    def plot_error_distribution(self, figsize=(15, 5)):
        """绘制误差分布直方图（新增最大/最小误差标注）"""
        if self.error_data is None:
            self.calculate_errors()
            
        if self.error_data.empty:
            raise ValueError("没有可绘制的误差数据")
            
        fig, axes = plt.subplots(1, 3, figsize=figsize)
        
        # X误差分布（标注最大最小）
        sns.histplot(self.error_data["error_x"], ax=axes[0], kde=True)
        axes[0].axvline(x=0, color="r", linestyle="--", label="零误差")
        axes[0].axvline(x=self.error_data["error_x"].max(), color="orange", linestyle=":", 
                       label=f"最大: {self.error_data['error_x'].max():.2f}")
        axes[0].axvline(x=self.error_data["error_x"].min(), color="green", linestyle=":", 
                       label=f"最小: {self.error_data['error_x'].min():.2f}")
        axes[0].set_title(f"X误差分布 (σ={self.error_data['error_x'].std():.2f})")
        axes[0].set_xlabel("误差 (像素)")
        axes[0].legend()
        
        # Y误差分布（标注最大最小）
        sns.histplot(self.error_data["error_y"], ax=axes[1], kde=True)
        axes[1].axvline(x=0, color="r", linestyle="--", label="零误差")
        axes[1].axvline(x=self.error_data["error_y"].max(), color="orange", linestyle=":", 
                       label=f"最大: {self.error_data['error_y'].max():.2f}")
        axes[1].axvline(x=self.error_data["error_y"].min(), color="green", linestyle=":", 
                       label=f"最小: {self.error_data['error_y'].min():.2f}")
        axes[1].set_title(f"Y误差分布 (σ={self.error_data['error_y'].std():.2f})")
        axes[1].set_xlabel("误差 (像素)")
        axes[1].legend()
        
        # 欧式距离误差分布（标注最大最小）
        sns.histplot(self.error_data["euclidean_error"], ax=axes[2], kde=True, color="green")
        axes[2].axvline(x=self.error_data["euclidean_error"].max(), color="orange", linestyle=":", 
                       label=f"最大: {self.error_data['euclidean_error'].max():.2f}")
        axes[2].axvline(x=self.error_data["euclidean_error"].min(), color="blue", linestyle=":", 
                       label=f"最小: {self.error_data['euclidean_error'].min():.2f}")
        axes[2].set_title(f"欧式距离误差分布 (σ={self.error_data['euclidean_error'].std():.2f})")
        axes[2].set_xlabel("误差 (像素)")
        axes[2].legend()
        
        plt.tight_layout()
        return fig
    
    def plot_error_vectors(self, figsize=(12, 10), arrow_scale=1):
        """绘制每个POS点的平均误差箭头向量，arrow_scale越小箭头越短"""
        if self.error_data is None:
            self.calculate_errors()
            
        if self.error_data.empty:
            raise ValueError("没有可绘制的误差数据")
            
        # 按POS点计算平均误差
        pos_avg_errors = self.error_data.groupby("pos_index").agg({
            "pos_pixel_x": "mean",
            "pos_pixel_y": "mean",
            "error_x": "mean",
            "error_y": "mean"
        }).reset_index()
        
        plt.figure(figsize=figsize)
        
        # 绘制POS点位置
        plt.scatter(
            pos_avg_errors["pos_pixel_x"], 
            pos_avg_errors["pos_pixel_y"], 
            c="blue", label="POS点位置", alpha=0.6
        )
        
        # 绘制平均误差箭头 (指向误差方向)，通过arrow_scale参数缩短箭头长度
        quiver = plt.quiver(
            pos_avg_errors["pos_pixel_x"],  # 箭头起点X
            pos_avg_errors["pos_pixel_y"],  # 箭头起点Y
            pos_avg_errors["error_x"] * arrow_scale,  # X方向误差 (乘以缩放因子缩短长度)
            pos_avg_errors["error_y"] * arrow_scale,  # Y方向误差 (乘以缩放因子缩短长度)
            color="red", 
            angles="xy", 
            scale_units="xy", 
            scale=1,  # 关闭自动缩放，通过arrow_scale手动控制
            width=0.002,
            label="平均误差方向"
        )
        
        # 添加颜色条表示误差大小
        plt.colorbar(quiver, label="误差大小 (像素)")
        
        plt.xlabel("POS点X像素坐标")
        plt.ylabel("POS点Y像素坐标")
        plt.title("各POS点的平均误差指向")
        plt.grid(True, alpha=0.3)
        plt.legend()
        
        return plt.gcf()
    
    def save_results(self, output_dir="analysis_results"):
        """保存分析结果和图表"""
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)
            
        # 保存误差数据
        if self.error_data is not None:
            self.error_data.to_csv(os.path.join(output_dir, "error_analysis.csv"), index=False)
            
        # 保存统计结果（包含最大最小误差）
        overall_stats, pos_stats = self.analyze_statistics()
        with open(os.path.join(output_dir, "statistics.txt"), "w", encoding="utf-8") as f:
            f.write("总体误差统计:\n")
            for key, value in overall_stats.items():
                f.write(f"  {key}: {value:.4f}\n")
                
            f.write("\n各POS点误差统计:\n")
            f.write(str(pos_stats))
            
        # 保存热力图
        heatmap_fig = self.plot_error_heatmap()
        heatmap_fig.savefig(os.path.join(output_dir, "error_heatmap.png"), dpi=300, bbox_inches="tight")
        
        # 保存误差分布图（已添加最大/最小误差标注）
        dist_fig = self.plot_error_distribution()
        dist_fig.savefig(os.path.join(output_dir, "error_distributions.png"), dpi=300, bbox_inches="tight")
        
        # 保存误差指向向量图（箭头已缩短）
        vector_fig = self.plot_error_vectors(arrow_scale=0.5)  # 这里设置缩放因子，0.5表示缩短到原来的一半
        vector_fig.savefig(os.path.join(output_dir, "error_vectors.png"), dpi=300, bbox_inches="tight")
        
        plt.close('all')
        print(f"\n分析结果已保存至 {output_dir} 目录")

if __name__ == "__main__":
    try:
        # 创建分析器实例
        analyzer = CoordinateAnalyzer("2.csv")
        
        # 加载数据
        analyzer.load_data()
        
        # 计算误差
        analyzer.calculate_errors()
        
        # 分析统计特性
        overall_stats, pos_stats = analyzer.analyze_statistics()
        
        # 打印总体统计结果（包含新增的最大/最小误差）
        print("\n===== 总体误差统计结果 =====")
        for key, value in overall_stats.items():
            print(f"{key}: {value:.4f}")
        
        # 新增：专门打印最大/最小误差详细信息（含对应POS/HID索引）
        analyzer.print_extreme_errors()
        
        # 绘制并保存结果
        analyzer.save_results()
        
    except Exception as e:
        print(f"分析过程出错: {str(e)}")