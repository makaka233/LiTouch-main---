# config_utils.py
import os
import json

def load_config(config_path="config.json"):
    """读取 config.json，返回坐标数据"""
    if os.path.exists(config_path):
        with open(config_path, "r") as f:
            return json.load(f)
    return None

def save_config(coordinates_list, config_path="config.json"):
    """将坐标数据保存到 config.json"""
    with open(config_path, "w") as f:
        json.dump(coordinates_list, f, indent=4)
    print("✅ 坐标数据已写入 config.json")
