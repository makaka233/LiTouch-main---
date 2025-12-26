# ble_button.py 适配XIAO型号
import sys
import asyncio
import threading
from dataclasses import dataclass, field
from typing import Optional
from bleak import BleakScanner, BleakClient
import time

# Windows 事件循环兼容
if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# 新设备使用的特征 UUID（notify）
CHAR_UUID = "12345678-1234-5678-1234-56789abcdef1"

def _bytes_le_i16(b: bytes) -> int:
    return int.from_bytes(b, "little", signed=True)

def _parse_frame(data: bytes):
    """
    解析新协议一帧数据，返回 (kind, ts, payload)
      kind: 'A'/'B'/'C'/'LEGACY'/'UNKNOWN'
      ts:   int 或 None（毫秒）
      payload: dict, 对于 A 含 {"btn": int(0/1)}
    """
    if not data:
        return ("UNKNOWN", None, {})

    t = data[0]

    # 新版：t | ts32_le | payload
    if len(data) >= 5 and t in (0xA, 0xB, 0xC):
        ts = int.from_bytes(data[1:5], "little")

        if t == 0xA and len(data) >= 6:
            btn = data[5]
            return ("A", ts, {"btn": btn})

        if t == 0xB and len(data) >= 11:
            acc = [_bytes_le_i16(data[5+2*i:7+2*i]) for i in range(3)]
            return ("B", ts, {"acc_mg": acc})

        if t == 0xC and len(data) >= 11:
            gyr = [_bytes_le_i16(data[5+2*i:7+2*i]) for i in range(3)]
            return ("C", ts, {"gyr_mdps": gyr})

        # 同头未知负载
        return (f"0x{t:02X}", ts, {"payload_len": len(data)-5})

    # 兼容旧版：val(1)+ts64_le(8)
    if len(data) == 9:
        val = data[0]
        ts64 = int.from_bytes(data[1:9], "little")
        return ("LEGACY", ts64, {"val": val})

    # 其他未知格式
    return ("UNKNOWN", None, {"len": len(data)})

async def _find_device(name_substr: Optional[str], address: Optional[str], timeout: float = 10.0):
    """
    优先按 MAC 直连；否则按名称子串 + 是否存在该 notify 特征做弱匹配（只靠名称子串）。
    """
    if address:
        class Dummy: ...
        d = Dummy()
        d.address = address
        d.name = name_substr or ""
        return d

    name_substr_l = (name_substr or "").lower()

    def match(dev, adv):
        if not dev or not dev.name:
            return False
        return name_substr_l in dev.name.lower()

    return await BleakScanner.find_device_by_filter(match, timeout=timeout)

@dataclass
class BleButtonState:
    pressed: bool = False
    timestamp_ms: int = 0  # 来自 A 包的 ts
    # 保留兼容字段（旧代码中可能会访问到）；没有意义时保持默认
    seq: int = 0
    voltage: Optional[float] = None

@dataclass
class BleButtonListener:
    """
    兼容原有接口的监听器：
      - start()/stop()
      - pressed 属性
      - get_state() -> BleButtonState
    内部适配新协议（按钮状态在 A 包里，ts 为 32-bit 毫秒）。
    """
    name_substr: str = "XIAO"             # 新设备常见名子串（例如 “XIAO-Sense”）
    address: Optional[str] = None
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
            # 返回一份拷贝，避免外部改动内部状态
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
            dev = await _find_device(self.name_substr, self.address, timeout=10.0)
            if not dev:
                print("[BLE] 未找到匹配名称的设备（检查电源/距离/名称），重试中...")
                await asyncio.sleep(1.0)
                continue

            print(f"[BLE] 连接: {getattr(dev,'address',dev)} {getattr(dev,'name','')}")
            try:
                async with BleakClient(getattr(dev, "address", dev)) as client:
                    # 订阅新的 notify 特征
                    def on_notify(_, data: bytearray):
                        kind, ts, payload = _parse_frame(bytes(data))
                        if kind == "A" and isinstance(ts, int):
                            btn = int(payload.get("btn", 0))
                            with self._lock:
                                self._state.pressed = (btn != 0)
                                self._state.timestamp_ms = ts
                                # 兼容字段：保持默认，无额外意义
                                # self._state.seq = self._state.seq
                                # self._state.voltage = None

                    await client.start_notify(CHAR_UUID, on_notify)
                    print(f"[BLE] 已连接并订阅通知。Char={CHAR_UUID}")

                    # 心跳等待，直到 stop 或断开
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
