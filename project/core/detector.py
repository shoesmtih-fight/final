#!/usr/bin/env python
# -*- coding: UTF-8 -*-
import os
import time
from typing import Any

import cv2
import numpy as np
from ultralytics import YOLO


class Detector:
    def __init__(self):
        self.mode = "pytorch"
        self.model = None
        self.model_path = ""
        self.model_size_mb = 0.0
        self.last_inference_time = 0.0


        self.class_colors = {
            0: (255, 0, 0),    # 类别0 → 蓝色
            1: (255, 255, 0),  # 类别1 → 青色（正确！）
            2: (0, 255, 0),    # 类别2 → 绿色
            3: (0, 0, 255)     # 类别3 → 红色
        }

    def load_model(self, weight_path: str) -> None:
        self.mode = "pytorch"
        self.model_path = weight_path
        if not weight_path:
            raise RuntimeError("模型路径为空，请先在参数设置中配置模型路径。")
        if not os.path.exists(weight_path):
            raise RuntimeError(f"模型文件不存在: {weight_path}")
        self.model_size_mb = os.path.getsize(weight_path) / 1024 / 1024 if os.path.exists(weight_path) else 0.0
        self.model = YOLO(weight_path)

    def _detect_pytorch(self, image: Any, conf: float, iou: float):
        results = self.model(image, conf=conf, iou=iou)
        result = results[0]
        plot_img = result.plot()
        boxes = result.boxes
        names = result.names

        for box in boxes:
            cls_id = int(box.cls)
            conf_score = float(box.conf)
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            color = self.class_colors.get(cls_id, (0, 255, 0))
            label = f"{names[cls_id]} {conf_score:.2f}"

            cv2.rectangle(plot_img, (x1, y1), (x2, y2), color, 2)
            cv2.rectangle(plot_img, (x1, y1-25), (x1+180, y1), color, -1)
            cv2.putText(plot_img, label, (x1+5, y1-5), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255,255,255), 2)

        parsed = []
        for i in range(len(boxes)):
            cls_id = int(boxes.cls[i].item())
            parsed.append({
                "bbox": [float(x) for x in boxes.xyxy[i].tolist()],
                "class": names.get(cls_id, str(cls_id)),
                "conf": float(boxes.conf[i].item()),
            })
        return parsed, plot_img

    def detect(self, image_path: str, conf: float = 0.25, iou: float = 0.45):
        start = time.perf_counter()
        if not image_path or not os.path.exists(image_path):
            raise RuntimeError(f"待检测文件不存在: {image_path}")
        img = cv2.imread(image_path)
        if img is None:
            raise RuntimeError(f"图像文件损坏或无法读取: {image_path}")
        parsed, plot_img = self._detect_pytorch(img, conf, iou)
        self.last_inference_time = (time.perf_counter() - start) * 1000
        return parsed, plot_img

    def track(self, frame: np.ndarray, conf: float, iou: float, tracker: str):
        return self.model.track(frame, conf=conf, iou=iou, tracker=tracker, persist=True)