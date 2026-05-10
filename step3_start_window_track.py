#!/usr/bin/env python
# -*- coding: UTF-8 -*-
"""
重构后入口：为了保持兼容，旧文件名保留，内部委托到模块化架构。
"""
import os
import sys

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from project.main import run


if __name__ == "__main__":
    os.chdir(CURRENT_DIR)
    sys.exit(run())