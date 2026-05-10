#!/usr/bin/env python
# -*- coding: UTF-8 -*-
import json
import os
from pathlib import Path

from project.runtime_paths import get_resource_root, get_user_data_root

BASE_DIR = Path(__file__).resolve().parent
RESOURCE_DIR = get_resource_root(BASE_DIR)
RESOURCE_DIR_STR = str(RESOURCE_DIR)
USER_DATA_DIR = get_user_data_root()

WINDOW_TITLE = "绝缘子缺陷检测（YOLOv8）· 原型系统"
LOGIN_TITLE = "绝缘子缺陷检测原型系统（YOLOv8）"
FONT_UI = "Microsoft YaHei UI"
FONT_FALLBACK = "Microsoft YaHei"

DEFAULT_MODEL_PT = str(RESOURCE_DIR / "runs" / "yolov8n_pretrained" / "baseline1" / "weights" / "best.pt")
DEFAULT_DB_PATH = str(USER_DATA_DIR / "app.db")
DEFAULT_CONFIG_PATH = str(USER_DATA_DIR / "config.json")

TMP_DIR = USER_DATA_DIR / "tmp"
RECORD_IMG_DIR = USER_DATA_DIR / "record" / "img"
RECORD_VID_DIR = USER_DATA_DIR / "record" / "vid"
EXPORT_DIR = USER_DATA_DIR / "record" / "export"

for p in (USER_DATA_DIR, TMP_DIR, RECORD_IMG_DIR, RECORD_VID_DIR, EXPORT_DIR):
    p.mkdir(parents=True, exist_ok=True)

DEFAULT_SETTINGS = {
    "output_size": 480,
    "vid_source": "0",
    "vid_gap": 30,
    "conf_thres": 0.25,
    "iou_thres": 0.45,
    "track_mode": "不开启追踪",
    "model_path_pt": DEFAULT_MODEL_PT,
}


def load_settings() -> dict:
    if not os.path.exists(DEFAULT_CONFIG_PATH):
        return DEFAULT_SETTINGS.copy()
    try:
        with open(DEFAULT_CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        # 清理历史遗留配置键，统一为当前 PT-only 配置集
        allowed = set(DEFAULT_SETTINGS.keys())
        raw = data or {}
        sanitized = {k: v for k, v in raw.items() if k in allowed}
        # 将绝对路径（在资源目录内）自动迁移为相对路径，便于跨机器复现/打包运行
        mp = str(sanitized.get("model_path_pt", "") or "").strip()
        if mp and (mp.startswith(RESOURCE_DIR_STR + os.sep) or mp.startswith(RESOURCE_DIR_STR + "/")):
            sanitized["model_path_pt"] = os.path.relpath(mp, str(RESOURCE_DIR))
        merged = DEFAULT_SETTINGS.copy()
        merged.update(sanitized)
        # 如果存在无效旧键或做了迁移，回写一次配置文件，保持干净一致
        try:
            if set(raw.keys()) - allowed or merged.get("model_path_pt") != mp:
                save_settings(merged)
        except Exception:
            pass
        return merged
    except Exception:
        return DEFAULT_SETTINGS.copy()


def save_settings(settings: dict) -> None:
    allowed = set(DEFAULT_SETTINGS.keys())
    sanitized = {k: v for k, v in (settings or {}).items() if k in allowed}
    # 保存时优先写相对路径（位于资源目录内）；加载模型时再解析成绝对路径
    mp = str(sanitized.get("model_path_pt", "") or "").strip()
    if mp and os.path.isabs(mp) and (mp.startswith(RESOURCE_DIR_STR + os.sep) or mp.startswith(RESOURCE_DIR_STR + "/")):
        sanitized["model_path_pt"] = os.path.relpath(mp, str(RESOURCE_DIR))
    merged = DEFAULT_SETTINGS.copy()
    merged.update(sanitized)
    with open(DEFAULT_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)
