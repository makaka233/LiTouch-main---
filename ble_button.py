# ble_button.py
import sys
import asyncio
import threading
from dataclasses import dataclass, field
from typing import Optional, Tuple
from bleak import BleakScanner, BleakClient
import struct

# Windows 事件循环兼容
if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# 新设备使用的特征 UUID（notify）
CHAR_UUID = "12345678-1234-5678-1234-56789abcdef1"

# ========== 新固件 20 字节合并包 ==========
# 你给的测试程序实际用了 '<IBH6hB' 来解析（含 adc）：
#   I(4)=ts_ms, B(1)=btn, H(2)=adc, 6h(12)=acc/gyro, B(1)=尾字节
# 共 20 字节。
# 为了鲁棒，先按 '<IBH6hB' 解析；失败再退到 '<IB6h3x'。

def _parse_combined20(data: bytes) -> Optional[Tuple[int, int, Tuple[int, int, int], Tuple[int, int, int]]]:
    """
    解析 20B 合并包。
    返回 (ts_ms, btn, acc_xyz(mm/s^2), gyr_xyz(mrad/s)) 或 None
    """
    if len(data) != 20:
        return None

    # 方案1：与你给的 recv.py 一致（含 adc）
    try:
        ts_ms, btn, adc, ax, ay, az, gx, gy, gz, tail = struct.unpack("<IBH6hB", data)
        # adc/tail 暂不使用，但解析成功即可
        return int(ts_ms), int(btn), (int(ax), int(ay), int(az)), (int(gx), int(gy), int(gz))
    except struct.error:
        pass

    # 方案2：不含 adc，最后 3 字节 padding 的版本
    try:
        ts_ms, btn, ax, ay, az, gx, gy, gz = struct.unpack("<IB6h3x", data)
        return int(ts_ms), int(btn), (int(ax), int(ay), int(az)), (int(gx), int(gy), int(gz))
    except struct.error:
        return None


async def _find_device(
    name_substr: Optional[str],
    address: Optional[str],
    timeout: float = 10.0,
    adapter: Optional[str] = None,
):
    """
    优先按 MAC 直连；否则按名称子串做弱匹配。
    支持传入 adapter（如 'hci0' / 'hci1'），限定使用某个蓝牙适配器。
    """
    if address:
        class Dummy:
            ...
        d = Dummy()
        d.address = address
        d.name = name_substr or ""
        return d

    name_substr_l = (name_substr or "").lower()

    def match(dev, adv):
        if not dev or not dev.name:
            return False
        return name_substr_l in dev.name.lower()

    # 关键修改：把 adapter 传给 BleakScanner
    return await BleakScanner.find_device_by_filter(
        match,
        timeout=timeout,
        adapter=adapter,
    )


@dataclass
class BleButtonState:
    pressed: bool = False
    timestamp_ms: int = 0  # 合并包中的 32-bit 毫秒时间戳
    # 兼容保留字段（上层旧代码可能访问）
    seq: int = 0
    voltage: Optional[float] = None


@dataclass
class BleButtonListener:
    """
    监听新版 20B 合并包的按钮状态。
    接口保持不变：
      - start()/stop()
      - pressed 属性
      - get_state().timestamp_ms

    新增:
      - adapter: 指定使用哪个蓝牙接口，如 'hci0' / 'hci1'
    """
    name_substr: str = "XIAO"             # 如需匹配 TOUCH_ 前缀，可在外部传 name_substr="TOUCH_"
    address: Optional[str] = None
    adapter: str = "hci1"                 # 默认使用 hci1（USB 蓝牙），可改为 "hci0" 等
    _state: BleButtonState = field(default_factory=BleButtonState)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _thread: Optional[threading.Thread] = None
    _stop_evt: threading.Event = field(default_factory=threading.Event)

    @property
    def pressed(self) -> bool:
        with self._lock:
            return self._state.pressed

    def get_state(self) -> BleButtonState:
        with self._lock:
            return BleButtonState(**vars(self._state))

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_evt.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)

    def _run(self):
        asyncio.run(self._amain())

    async def _amain(self):
        # 持续重试连接，直到 stop
        while not self._stop_evt.is_set():
            dev = await _find_device(
                self.name_substr,
                self.address,
                timeout=10.0,
                adapter=self.adapter,    # ★ 使用指定的 hciX 适配器扫描
            )
            if not dev:
                print("[BLE] 未找到匹配名称的设备（检查电源/距离/名称），重试中...")
                await asyncio.sleep(1.0)
                continue

            print(f"[BLE] 连接: {getattr(dev,'address',dev)} {getattr(dev,'name','')}")
            try:
                # 关键修改：把 adapter 传给 BleakClient，确保用指定的 hciX 连接
                async with BleakClient(
                    getattr(dev, "address", dev),
                    adapter=self.adapter,
                ) as client:

                    def on_notify(_, data: bytearray):
                        # 只支持 20 字节合并包
                        parsed = _parse_combined20(bytes(data))
                        if not parsed:
                            return  # 丢弃非 20B 或解析失败的包

                        ts_ms, btn, _acc, _gyr = parsed
                        # 只更新上层关心的两个字段（其余留作以后扩展）
                        with self._lock:
                            self._state.pressed = (btn != 0)
                            self._state.timestamp_ms = ts_ms

                    await client.start_notify(CHAR_UUID, on_notify)
                    print(f"[BLE] 已连接并订阅通知。Char={CHAR_UUID} (adapter={self.adapter})")

                    # 等待直到 stop 或断开
                    while not self._stop_evt.is_set():
                        if not client.is_connected:
                            break
                        await asyncio.sleep(0.2)

                    # 取消订阅（忽略异常）
                    try:
                        await client.stop_notify(CHAR_UUID)
                    except Exception:
                        pass

            except Exception as e:
                print(f"[BLE] 异常：{e}. 将重试连接。")
                with self._lock:
                    self._state.pressed = False
                await asyncio.sleep(1.0)
