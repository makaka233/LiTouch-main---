#!/bin/bash

# 触摸屏最大分辨率（与 HID 里定义的 0~4095 区间保持一致）
SCREEN_WIDTH=4095
SCREEN_HEIGHT=4095

# 中心位置
X_CENTER=2048
Y_CENTER=2048

# 五边形的半径（可以自行调整）
RADIUS=300

# Y 方向拉伸系数（根据物理屏幕分辨率来定）
Y_SCALE=2.37

# HID Gadget 设备节点
HID_DEVICE="/dev/hidg0"

##############################################
# 发送 HID 报告：单指 multi-touch 风格（7 字节）
# 字节 0: Contact Count (0/1)
# 字节 1: Contact ID (固定 0)
# 字节 2: bit0 = TipSwitch, bit1 = InRange，其余保留为 0
# 字节 3~4: X (LSB, MSB)
# 字节 5~6: Y (LSB, MSB)
##############################################
send_report() {
    local pressed=$1   # 1 = 有触点按下, 0 = 无触点
    local x=$2
    local y=$3

    local contact_count
    local contact_id=0   # 单指，固定 0
    local state          # bit0: TipSwitch, bit1: InRange

    if [ "$pressed" -eq 1 ]; then
        contact_count=1
        state=$(( (1 << 0) | (1 << 1) ))  # TipSwitch=1, InRange=1 -> 0x03
    else
        contact_count=0
        state=0                            # 无触点
        # 当 contact_count = 0 时，X/Y 会被主机忽略，但仍按协议补上
        x=0
        y=0
    fi

    # 保证坐标在 0~4095 范围内
    if [ "$x" -lt 0 ]; then x=0; fi
    if [ "$x" -gt 4095 ]; then x=4095; fi
    if [ "$y" -lt 0 ]; then y=0; fi
    if [ "$y" -gt 4095 ]; then y=4095; fi

    local x_low=$((x & 0xFF))
    local x_high=$(((x >> 8) & 0xFF))
    local y_low=$((y & 0xFF))
    local y_high=$(((y >> 8) & 0xFF))

    printf "\x$(printf '%02x' $contact_count)\x$(printf '%02x' $contact_id)\x$(printf '%02x' $state)\x$(printf '%02x' $x_low)\x$(printf '%02x' $x_high)\x$(printf '%02x' $y_low)\x$(printf '%02x' $y_high)" > "$HID_DEVICE"
}

##############################################
# 计算正五边形五个顶点（按 72° 间隔）
##############################################

declare -a PENTAGON_POINTS

for i in {0..4}; do
    # 正五边形每个点间隔 72°
    ANGLE=$((90 + i * 72))
    RADIAN=$(echo "$ANGLE * 3.14159265 / 180" | bc -l)
    X=$(printf "%.0f" $(echo "$RADIUS * c($RADIAN) + $X_CENTER" | bc -l))
    Y_RAW=$(echo "$RADIUS * s($RADIAN)" | bc -l)
    Y=$(printf "%.0f" $(echo "$Y_RAW * $Y_SCALE + $Y_CENTER" | bc -l))

    PENTAGON_POINTS[$((i*2))]=$X
    PENTAGON_POINTS[$((i*2+1))]=$Y
done

##############################################
# 在两点之间进行若干插值，做“缓慢拖动”
#   参数：起点 (x0, y0)，终点 (x1, y1)
##############################################
draw_line_slowly() {
    local x0=$1
    local y0=$2
    local x1=$3
    local y1=$4

    # 拆分成多少步，可以调大/调小来控制拖动的平滑和速度
    local steps=30

    # 每步移动后等待时间（秒），可以调大/调小来控制整体绘制速度
    local wait_time=0.05

    for s in $(seq 1 $steps); do
        # 计算插值
        local ratio=$(echo "$s / $steps" | bc -l)
        local x=$(echo "$x0 + ($x1 - $x0) * $ratio" | bc -l)
        local y=$(echo "$y0 + ($y1 - $y0) * $ratio" | bc -l)

        # 取整
        local x_int=$(printf "%.0f" $x)
        local y_int=$(printf "%.0f" $y)

        # 按下（pressed = 1）
        send_report 1 $x_int $y_int

        # 每一步小停顿一下
        sleep $wait_time
    done
}

##############################################
# 松开触摸：发一个 contact_count = 0 的报告
##############################################
release_touch() {
    send_report 0 0 0
    sleep 0.2
}

##############################################
# 主循环：每次画一个闭合的正五边形
##############################################

# 如果 HID 设备不存在，直接退出
if [ ! -e "$HID_DEVICE" ]; then
    echo "HID device $HID_DEVICE not found."
    exit 1
fi

while true; do
    echo "Drawing a pentagon slowly..."

    # 获取第一个顶点坐标，做起始按下
    x_start=${PENTAGON_POINTS[0]}
    y_start=${PENTAGON_POINTS[1]}

    # 先移动到第一个顶点（按下）
    send_report 1 $x_start $y_start
    sleep 0.1

    # 顺次连接五个顶点，并回到起点
    for i in {0..4}; do
        # 当前点
        x0=${PENTAGON_POINTS[$((i*2))]}
        y0=${PENTAGON_POINTS[$((i*2+1))]}
        # 下一个点（利用 (i+1)%5 回到第一个点）
        next_index=$(((i+1) % 5))
        x1=${PENTAGON_POINTS[$((next_index*2))]}
        y1=${PENTAGON_POINTS[$((next_index*2+1))]}

        # 在这两个顶点之间缓慢拖动
        draw_line_slowly $x0 $y0 $x1 $y1
    done

    # 松开触摸
    release_touch

    # 每次画完休息一秒再来
    sleep 1
done
