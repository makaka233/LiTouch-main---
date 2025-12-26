bluetoothctl devices Connected | awk '{print $2}' | xargs -I{} bluetoothctl disconnect {}
