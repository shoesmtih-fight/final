#!/usr/bin/env python
# -*- coding: UTF-8 -*-
import os

import cv2
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage, QPixmap
from project.config import RECORD_IMG_DIR


class BatchDetectWorker(QThread):
    progress_update = Signal(int, int)
    image_processed = Signal(int, QPixmap, dict)
    finished_results = Signal(list)
    error_occurred = Signal(str)

    def __init__(self, detector, image_paths, conf=0.25, iou=0.45, parent=None):
        super().__init__(parent)
        self.detector = detector
        self.image_paths = image_paths
        self.conf = conf
        self.iou = iou
        self._running = True

    def stop(self):
        self._running = False

    def run(self):
        try:
            results_all = []
            total = len(self.image_paths)
            for idx, p in enumerate(self.image_paths, 1):
                if not self._running:
                    break
                try:
                    if not os.path.exists(p):
                        raise RuntimeError("文件不存在")
                    dets, draw_img = self.detector.detect(p, self.conf, self.iou)
                    result_save_path = os.path.join(str(RECORD_IMG_DIR), f"batch_{os.path.basename(p)}")
                    cv2.imwrite(result_save_path, draw_img)
                    rgb = cv2.cvtColor(draw_img, cv2.COLOR_BGR2RGB)
                    h, w, c = rgb.shape
                    qimg = QImage(rgb.data, w, h, c * w, QImage.Format_RGB888)
                    pix = QPixmap.fromImage(qimg).scaled(160, 120)
                    info = {
                        "image_path": p,
                        "filename": os.path.basename(p),
                        "detections": dets,
                        "defect_count": len(dets),
                        "avg_conf": (sum(d["conf"] for d in dets) / len(dets)) if dets else 0,
                        "result_image_path": result_save_path,
                        "draw_image": draw_img,
                    }
                    results_all.append(info)
                    self.progress_update.emit(idx, total)
                    self.image_processed.emit(idx - 1, pix, info)
                except Exception as e:
                    self.error_occurred.emit(f"文件处理失败: {os.path.basename(p)}，原因: {e}")
                    self.progress_update.emit(idx, total)
                    continue
            self.finished_results.emit(results_all)
        except Exception as e:
            self.error_occurred.emit(str(e))
