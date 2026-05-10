#!/usr/bin/env python
# -*- coding: UTF-8 -*-
import os
import time

import cv2
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
)

from project.config import RECORD_VID_DIR
from project.db import crud
from project.utils.ui_utils import show_info, show_warn


class VideoWorker(QThread):
    frame_ready = Signal(object, str, list)
    done = Signal()
    error = Signal(str)
    record_ready = Signal(dict)

    def __init__(self, detector, source, conf, iou, track_mode, vid_gap: int = 30):
        super().__init__()
        self.detector = detector
        self.source = source
        self.conf = conf
        self.iou = iou
        self.track_mode = track_mode
        self.vid_gap = max(int(vid_gap or 30), 1)
        self._running = True

    def stop(self):
        self._running = False

    def run(self):
        cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            self.error.emit(f"无法打开视频源: {self.source}")
            self.done.emit()
            return
        try:
            frame_i = 0
            while self._running and cap.isOpened():
                ok, frame = cap.read()
                if not ok:
                    self.error.emit("视频流读取失败或已结束。")
                    break
                try:
                    if self.track_mode == "不开启追踪":
                        result = self.detector.model(frame, conf=self.conf, iou=self.iou)[0]
                    else:
                        result = self.detector.track(frame, self.conf, self.iou, self.track_mode)[0]
                    draw = result.plot()
                    dets = []
                    names = result.names or {}
                    boxes = result.boxes
                    try:
                        for i in range(len(boxes)):
                            cls_id = int(boxes.cls[i].item())
                            dets.append(
                                {
                                    "bbox": [float(x) for x in boxes.xyxy[i].tolist()],
                                    "class": names.get(cls_id, str(cls_id)),
                                    "conf": float(boxes.conf[i].item()),
                                }
                            )
                    except Exception:
                        dets = []

                    info = f"目标数:{len(dets)}"
                    self.frame_ready.emit(draw, info, dets)

                    # 以间隔保存帧并写入历史记录（在主线程落库）
                    if frame_i % self.vid_gap == 0:
                        ts = time.strftime("%Y%m%d_%H%M%S")
                        base = f"vid_{ts}_f{frame_i}"
                        src_path = os.path.join(str(RECORD_VID_DIR), base + "_src.jpg")
                        res_path = os.path.join(str(RECORD_VID_DIR), base + "_res.jpg")
                        cv2.imwrite(src_path, frame)
                        cv2.imwrite(res_path, draw)

                        self.record_ready.emit(
                            {
                                "source": str(self.source),
                                "src_image_path": src_path,
                                "result_image_path": res_path,
                                "detections": dets,
                            }
                        )
                    frame_i += 1
                except Exception as e:
                    self.error.emit(f"视频推理失败: {e}")
                    break
        finally:
            cap.release()
            self.done.emit()


class DetectVideoTab(QWidget):
    def __init__(self, detector, get_runtime_config, current_user: dict = None, on_records_changed=None, parent=None):
        super().__init__(parent)
        self.detector = detector
        self.get_runtime_config = get_runtime_config
        self.current_user = current_user or {}
        self.on_records_changed = on_records_changed
        self.worker = None
        self._last_frame = None
        self._last_dets = []
        self._build_ui()

    def _build_ui(self):
        root = QHBoxLayout(self)
        left = QVBoxLayout()
        right = QVBoxLayout()
        self.label = QLabel("等待视频流")
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.label.setStyleSheet("background: #0b1220; color: white; border-radius: 10px;")
        self.info = QLabel("当前检测结果：等待检测")
        row = QHBoxLayout()
        self.btn_cam = QPushButton("摄像头实时监测")
        self.btn_mp4 = QPushButton("视频文件检测")
        self.btn_stop = QPushButton("停止检测")
        row.addWidget(self.btn_cam)
        row.addWidget(self.btn_mp4)
        row.addWidget(self.btn_stop)
        left.addWidget(self.label, 1)
        left.addWidget(self.info)
        left.addLayout(row)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["序号", "类别", "置信度", "x1", "y1", "x2", "y2"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.coord_label = QLabel("坐标定位：-")
        right.addWidget(self.table, 1)
        right.addWidget(self.coord_label)
        right.addStretch()

        root.addLayout(left, 3)
        root.addLayout(right, 2)

        self.btn_cam.clicked.connect(self.open_cam)
        self.btn_mp4.clicked.connect(self.open_mp4)
        self.btn_stop.clicked.connect(self.stop)
        self.table.cellClicked.connect(self._highlight_selected_row)

    def open_cam(self):
        cfg = self.get_runtime_config()
        source = int(cfg["vid_source"]) if str(cfg["vid_source"]).isdigit() else cfg["vid_source"]
        self._start_worker(source, cfg)

    def open_mp4(self):
        file_name, _ = QFileDialog.getOpenFileName(self, "选择视频", "", "*.mp4 *.avi *.mov *.mkv")
        if not file_name:
            return
        cfg = self.get_runtime_config()
        self._start_worker(file_name, cfg)

    def _start_worker(self, source, cfg):
        self.stop()
        self.worker = VideoWorker(
            self.detector,
            source,
            cfg["conf_thres"],
            cfg["iou_thres"],
            cfg["track_mode"],
            vid_gap=cfg.get("vid_gap", 30),
        )
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.error.connect(lambda msg: show_warn(self, "视频检测异常", msg))
        self.worker.record_ready.connect(self._on_record_ready)
        self.worker.done.connect(lambda: self.info.setText("当前检测结果：已停止"))
        self.worker.start()

    def _on_record_ready(self, payload: dict):
        try:
            user_id = int(self.current_user.get("id", 0) or 0)
            dets = payload.get("detections", [])
            # 缺陷汇总字符串
            summary_map = {}
            for d in dets:
                summary_map[d["class"]] = summary_map.get(d["class"], 0) + 1
            summary = ",".join([f"{k}:{v}" for k, v in summary_map.items()]) if summary_map else "无缺陷"
            image_path = payload.get("src_image_path") or payload.get("source") or ""
            result_path = payload.get("result_image_path") or ""
            crud.save_detection_record(user_id, image_path, dets, summary, result_path)
            if callable(self.on_records_changed):
                self.on_records_changed()
        except Exception as e:
            show_warn(self, "写入历史失败", str(e))

    def _on_frame(self, frame, text, dets: list):
        self._last_frame = frame
        self._last_dets = dets or []
        self._refresh_table(self._last_dets)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, c = rgb.shape
        qimg = QImage(rgb.data, w, h, c * w, QImage.Format_RGB888)
        pix = QPixmap.fromImage(qimg).scaled(self.label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.label.setPixmap(pix)
        self.info.setText(f"当前检测结果：{text}")

    def _refresh_table(self, dets: list):
        self.table.setRowCount(len(dets))
        for i, d in enumerate(dets):
            x1, y1, x2, y2 = [int(v) for v in d.get("bbox", [0, 0, 0, 0])]
            self.table.setItem(i, 0, QTableWidgetItem(str(i + 1)))
            self.table.setItem(i, 1, QTableWidgetItem(d.get("class", "")))
            self.table.setItem(i, 2, QTableWidgetItem(f"{float(d.get('conf', 0)):.4f}"))
            self.table.setItem(i, 3, QTableWidgetItem(str(x1)))
            self.table.setItem(i, 4, QTableWidgetItem(str(y1)))
            self.table.setItem(i, 5, QTableWidgetItem(str(x2)))
            self.table.setItem(i, 6, QTableWidgetItem(str(y2)))

    def _highlight_selected_row(self, row: int, _col: int):
        if self._last_frame is None or row < 0 or row >= len(self._last_dets):
            return
        img = self._last_frame.copy()
        x1, y1, x2, y2 = [int(v) for v in self._last_dets[row]["bbox"]]
        cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 255), 4)
        self.coord_label.setText(f"坐标定位：({x1},{y1})-({x2},{y2})")
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        h, w, c = rgb.shape
        qimg = QImage(rgb.data, w, h, c * w, QImage.Format_RGB888)
        pix = QPixmap.fromImage(qimg).scaled(self.label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.label.setPixmap(pix)

    def stop(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            try:
                self.worker.wait(1200)
            except BaseException:
                # 关闭窗口过程中不让线程等待异常冒泡到 UI 层
                pass
        self._last_frame = None
        self._last_dets = []
        self.table.setRowCount(0)
        self.coord_label.setText("坐标定位：-")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._last_frame is None:
            return
        # 窗口缩放时对最后一帧重新缩放，避免“留白不铺满”的观感
        frame = self._last_frame
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, c = rgb.shape
        qimg = QImage(rgb.data, w, h, c * w, QImage.Format_RGB888)
        pix = QPixmap.fromImage(qimg).scaled(self.label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.label.setPixmap(pix)
