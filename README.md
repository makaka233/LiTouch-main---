# **LiTouch - 基于激光雷达的触摸屏模拟器**

## **📌 项目简介**
**LiTouch** 是一个利用 **树莓派4B** 和 **激光雷达** 模拟 **HID 触摸屏** 的项目。它可以将激光雷达采集的点云数据转换为 **屏幕坐标**，并通过 **USB HID Gadget** 向系统发送触摸事件，模拟真实的触摸交互。

本项目适用于 **智能交互、无接触控制、激光雷达交互实验** 等场景。

---

## **✨ 主要功能**
- **激光雷达 -> 触摸输入**：实时处理激光雷达数据，将手势映射到屏幕坐标。
- **USB HID 兼容**：通过 **树莓派 USB Gadget** 伪装成触摸屏设备，无需额外驱动。
- **动态校准**：可手动校准四个角，适应不同的触摸区域。
- **自适应触摸检测**：基于 **RSSI 信号强度和点云分布** 确定触摸事件。

---

## **🛠 硬件需求**
- **Raspberry Pi 4B**
- **激光雷达**（推荐 30Hz，点频 43.2k）
- **已配置 USB Gadget**（用于模拟 HID 触摸设备）

---

## **📦 依赖项**
### **系统要求**
- Raspberry Pi OS（建议 64-bit 版本）

### **软件依赖**
- **Python 3.x**
- **NumPy**（`pip install numpy`）
- **C 语言激光雷达动态库 (`rb_lidar.so`)**

---

## **🚀 安装 & 运行**
### **1️⃣ 下载项目**
```bash
git clone https://github.com/yourname/LiTouch.git
cd LiTouch
```

### **2️⃣ 安装依赖**
```bash
pip install -r requirements.txt
```

### **3️⃣ 确保你是root用户，运行 LiTouch**
```bash
python3 main.py
```

> **提示**：初次运行时，需要进行 **4 点校准**（左上、右上、左下、右下），然后才能使用触摸功能。

---

## **🎯 工作原理**
1. **数据采集**：树莓派接收 **激光雷达点云数据** 并进行实时处理。
2. **坐标转换**：
   - 通过 **四点校准** 计算 **线性映射矩阵**（雷达坐标 → 触摸屏坐标）。
   - 采用 **极坐标转换** + **坐标缩放** 进行映射。
3. **触摸事件检测**：
   - 计算有效点数，并根据 **RSSI 信号** 确定触摸发生。
   - 计算触摸点的平均坐标并转换到屏幕坐标系。
4. **USB HID 事件发送**：
   - **按下事件** (`0x01, X, Y`)
   - **抬起事件** (`0x00, 0, 0`)

---

## **🛠 USB Gadget 配置**
本项目 **依赖树莓派 USB Gadget** 伪装 HID 触摸设备，**需要进行如下配置**：

### **1️⃣ 启用 USB Gadget**
```bash
sudo modprobe libcomposite
```

### **2️⃣ 配置 HID 设备**
```bash
cd /sys/kernel/config/usb_gadget/
mkdir -p litouch
cd litouch

echo 0x1d6b > idVendor
echo 0x0104 > idProduct
mkdir -p functions/hid.usb0
echo 1 > functions/hid.usb0/protocol
echo 2 > functions/hid.usb0/subclass
echo 5 > functions/hid.usb0/report_length
echo -ne '\x05\x0d\x09\x04\xa1\x01\x85\x01\x09\x22\x15\x00\x26\xff\x7f\x75\x10\x95\x02\x81\x02\x09\x32\x81\x02\xc0' > functions/hid.usb0/report_desc
mkdir -p configs/c.1
ln -s functions/hid.usb0 configs/c.1/
ls /sys/class/udc > UDC
```

> **注意**：上述配置可能需要修改以匹配不同的树莓派型号和需求。

### **3️⃣ 启动前端工具**
```bash
cd webserver
python3 -m http.server 8000
```
切换到另一个终端，运行
```bash
python3 websocket_server.py
```
确保前端工具正常运行。然后可在主机浏览器打开`http://192.168.114.131:8000/rbview.html`查看点云信息

### ** 持久化配置**
**为了在每次启动时自动加载 HID 配置，你可以将上述命令写入 `/etc/rc.local` 或 `systemd` 服务**。

---

## **🔧 未来改进**
- **支持手势识别**（多点触控 & 手势滑动）
- **优化触摸检测算法**（基于深度学习或统计建模）
- **扩展 HID 设备类型**（支持鼠标 & 手势输入）

---

## **📜 许可证**
本项目采用 **MIT License** 开源，欢迎二次开发和改进！

---

## **📮 联系 & 贡献**
如果你对 **LiTouch**  感兴趣，欢迎：
- 提交 Issue & PR 🚀
- 讨论新功能 💬
- 分享使用体验 🎉

👉 **GitHub Repo**：[https://github.com/he88/LiTouch](https://github.com/he88/LiTouch)  

---

💡 **LiTouch - 用激光雷达打开交互新方式！** 🚀