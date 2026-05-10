#!/usr/bin/env python
# -*- coding: UTF-8 -*-
import os
from pathlib import Path


def list_images(folder: str):
    exts = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
    return [
        str(p)
        for p in sorted(Path(folder).iterdir())
        if p.is_file() and p.suffix.lower() in exts
    ]


def ensure_dir(path: str):
    os.makedirs(path, exist_ok=True)
