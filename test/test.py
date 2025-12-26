#!/usr/bin/env python3
import socket
import threading
import time

# ========== 可配置区域 ===========
# 本机监听地址（收到此端口的数据后进行转发）
SRC_LISTEN_IP = "0.0.0.0"        # 可监听所有本机 IP
SRC_LISTEN_PORT = 2368           # 激光雷达默认端口

# 只转发来自这个源 IP（可选功能，设为 None 表示不限制来源）
FILTER_SRC_IP = "192.168.8.2"    # 例如雷达的 IP
FILTER_SRC_PORT = 2368           # 其端口

# 发出去时绑定的本机 IP/端口（可选）
SEND_BIND_IP = "192.168.198.1"   # 希望让对端看到的 Source IP
SEND_BIND_PORT = 2368

# 目标地址（转发目的地）
DST_IP = "192.168.198.100"
DST_PORT = 2368
# =================================


def udp_forward():
    print("===========================================")
    print(" UDP Relay Started")
    print(" Listening  : {}:{}".format(SRC_LISTEN_IP, SRC_LISTEN_PORT))
    print(" Filter     : {}:{}".format(FILTER_SRC_IP, FILTER_SRC_PORT))
    print(" Forward To : {}:{}".format(DST_IP, DST_PORT))
    print(" Bind TX    : {}:{}".format(SEND_BIND_IP, SEND_BIND_PORT))
    print("===========================================")

    # ---- 接收 socket ----
    recv_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    recv_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
        recv_sock.bind((SRC_LISTEN_IP, SRC_LISTEN_PORT))
    except OSError as e:
        print(f"❌ 无法监听 {SRC_LISTEN_IP}:{SRC_LISTEN_PORT} ：{e}")
        return

    # ---- 发送 socket ----
    send_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    send_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
        send_sock.bind((SEND_BIND_IP, SEND_BIND_PORT))
        print(f"✔ 发包将使用本机源 IP {SEND_BIND_IP}:{SEND_BIND_PORT}")
    except OSError as e:
        print(f"⚠ 无法绑定发送源 {SEND_BIND_IP}:{SEND_BIND_PORT} ：{e}")
        print("   → 改为默认自动选择源 IP")
        send_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    print(" Ready. Waiting for UDP packets...\n")

    try:
        while True:
            data, addr = recv_sock.recvfrom(65535)
            src_ip, src_port = addr

            # # 若指定过滤来源，则过滤
            # if FILTER_SRC_IP is not None:
            #     if src_ip != FILTER_SRC_IP or src_port != FILTER_SRC_PORT:
            #         continue

            # 转发
            try:
                send_sock.sendto(data, (DST_IP, DST_PORT))
            except Exception as e:
                print(f"⚠ sendto 失败：{e}")
                continue

            print(f"[Relay] {src_ip}:{src_port}  →  {DST_IP}:{DST_PORT}  ({len(data)} bytes)")

    except KeyboardInterrupt:
        print("\n⛔ 中断，退出程序...")
    finally:
        recv_sock.close()
        send_sock.close()


if __name__ == "__main__":
    udp_forward()
