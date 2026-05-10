#!/usr/bin/env python
# -*- coding: UTF-8 -*-
import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False)) and hasattr(sys, "_MEIPASS")


def get_resource_root(project_dir: Path) -> Path:
    """
    - 开发态：资源根目录为 demo/（project_dir 的父目录）
    - 打包态：资源根目录为 PyInstaller 解包目录（sys._MEIPASS）
    """
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS")).resolve()
    return project_dir.resolve().parent


def get_user_data_root(app_name: str = "InsulatorDefectYOLO") -> Path:
    """
    用户可写目录（Windows 推荐 %APPDATA%）。
    """
    base = os.getenv("APPDATA") or os.path.expanduser("~")
    return Path(base).resolve() / app_name

