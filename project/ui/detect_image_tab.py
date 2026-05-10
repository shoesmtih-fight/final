#!/usr/bin/env python
# -*- coding: UTF-8 -*-
import os
from collections import Counter

import cv2
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QCheckBox,
    QMenu,
    QInputDialog,
    QDialog,
    QPlainTextEdit,
    QSplitter,
    QSizePolicy,
    QHeaderView,
    QFormLayout,
    QScrollArea,
)

from project.config import EXPORT_DIR, RECORD_IMG_DIR, TMP_DIR
from project.core.batch_worker import BatchDetectWorker
from project.core.report_generator import generate_inspection_report_excel
from project.db import crud
from project.ui.widgets import ThumbnailListWidget
from project.utils.file_utils import list_images
from project.utils.image_utils import overlay_soft_heatmap, enhance_bbox_visibility
from project.utils.ui_utils import show_info, show_warn


class DetectImageTab(QWidget):
    def __init__(self, detector, get_runtime_config, current_user, on_records_changed=None, parent=None):
        super().__init__(parent)
        self.detector = detector
        self.get_runtime_config = get_runtime_config
        self.current_user = current_user
        self.current_image_path = ""
        self.current_draw_image = None
        self.current_dets = []
        self.batch_results = []
        self.current_record_id = 0
        self.worker = None
        self.on_records_changed = on_records_changed
        self._preview_img = None
        self._result_img = None  # 当前显示用（可能含热力图/高亮）
        self._result_base_img = None  # 基础结果图（只含模型框）
        self._selected_row = -1
        self._result_zoom = 1.0
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)

        # 顶部：进度条（仅批量时显示）
        self.progress_text = QLabel("")
        self.progress = QProgressBar()
        self.progress.setValue(0)
        self.progress.setVisible(False)
        root.addWidget(self.progress_text)
        root.addWidget(self.progress)

        # 主体：左右分栏（左：图像与缩略图；右：表格与信息）
        main_splitter = QSplitter(Qt.Horizontal)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(10)

        # 左侧上：原图/结果图并排
        img_row = QHBoxLayout()
        img_row.setSpacing(10)
        self.preview_label = QLabel("等待上传图片")
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.preview_label.setStyleSheet("background: #0b1220; color: white; border-radius: 10px;")
        self.preview_scroll = QScrollArea()
        self.preview_scroll.setWidgetResizable(False)
        self.preview_scroll.setAlignment(Qt.AlignCenter)
        self.preview_scroll.setStyleSheet("background: #0b1220; border-radius: 10px;")
        self.preview_scroll.setWidget(self.preview_label)
        self.result_label = QLabel("检测后显示带框图像")
        self.result_label.setAlignment(Qt.AlignCenter)
        self.result_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.result_label.setStyleSheet("background: #0b1220; color: white; border-radius: 10px;")
        img_row.addWidget(self.preview_scroll, 1)
        self.result_scroll = QScrollArea()
        self.result_scroll.setWidgetResizable(False)
        self.result_scroll.setAlignment(Qt.AlignCenter)
        self.result_scroll.setStyleSheet("background: #0b1220; border-radius: 10px;")
        self.result_scroll.setWidget(self.result_label)
        img_row.addWidget(self.result_scroll, 1)

        img_wrap = QWidget()
        img_wrap_layout = QVBoxLayout(img_wrap)
        img_wrap_layout.setContentsMargins(0, 0, 0, 0)
        img_wrap_layout.setSpacing(6)
        img_wrap_layout.addLayout(img_row)

        zoom_row = QHBoxLayout()
        zoom_row.addStretch()
        zoom_row.addWidget(QLabel("缺陷定位缩放"))
        self.btn_zoom_focus = QPushButton("定位当前缺陷")
        self.btn_zoom_reset = QPushButton("返回全图")
        self.zoom_label = QLabel("100%")
        for b in (self.btn_zoom_focus, self.btn_zoom_reset):
            b.setMinimumHeight(28)
        zoom_row.addWidget(self.btn_zoom_focus)
        zoom_row.addWidget(self.btn_zoom_reset)
        zoom_row.addWidget(self.zoom_label)
        img_wrap_layout.addLayout(zoom_row)

        # 左侧中：操作按钮（工具条风格）
        btn_box = QGroupBox("检测操作")
        btn_layout = QHBoxLayout(btn_box)
        btn_layout.setContentsMargins(12, 12, 12, 12)
        btn_layout.setSpacing(10)
        self.btn_upload = QPushButton("上传图片")
        self.btn_detect = QPushButton("开始单张检测")
        self.btn_batch = QPushButton("批量选择图片/文件夹")
        self.btn_report = QPushButton("一键生成巡检报告")
        for b in (self.btn_upload, self.btn_detect, self.btn_batch, self.btn_report):
            b.setMinimumHeight(34)
        btn_layout.addWidget(self.btn_upload)
        btn_layout.addWidget(self.btn_detect)
        btn_layout.addWidget(self.btn_batch)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_report)

        # 左侧下：批量缩略图（占比更小，避免空白）
        thumbs_box = QGroupBox("批量结果缩略图（点击回放）")
        thumbs_layout = QVBoxLayout(thumbs_box)
        thumbs_layout.setContentsMargins(10, 10, 10, 10)
        self.thumb_list = ThumbnailListWidget()
        self.thumb_list.setMinimumHeight(180)
        thumbs_layout.addWidget(self.thumb_list)

        left_layout.addWidget(img_wrap, 6)
        left_layout.addWidget(btn_box, 0)
        left_layout.addWidget(thumbs_box, 2)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(10)

        # 右侧信息区（参考图风格）
        param_box = QGroupBox("检测参数设置")
        param_layout = QFormLayout(param_box)
        param_layout.setContentsMargins(10, 10, 10, 10)
        self.param_conf = QLabel("-")
        self.param_iou = QLabel("-")
        param_layout.addRow("置信度阈值：", self.param_conf)
        param_layout.addRow("IOU阈值：", self.param_iou)

        summary_box = QGroupBox("检测结果")
        summary_layout = QFormLayout(summary_box)
        summary_layout.setContentsMargins(10, 10, 10, 10)
        self.summary_count = QLabel("-")
        self.summary_time = QLabel("-")
        self.summary_best = QLabel("-")
        summary_layout.addRow("目标数量：", self.summary_count)
        summary_layout.addRow("耗时(ms)：", self.summary_time)
        summary_layout.addRow("最高置信度：", self.summary_best)

        coord_box = QGroupBox("目标位置")
        coord_layout = QFormLayout(coord_box)
        coord_layout.setContentsMargins(10, 10, 10, 10)
        self.xmin_lbl = QLabel("-")
        self.ymin_lbl = QLabel("-")
        self.xmax_lbl = QLabel("-")
        self.ymax_lbl = QLabel("-")
        coord_layout.addRow("xmin：", self.xmin_lbl)
        coord_layout.addRow("ymin：", self.ymin_lbl)
        coord_layout.addRow("xmax：", self.xmax_lbl)
        coord_layout.addRow("ymax：", self.ymax_lbl)

        right_layout.addWidget(param_box, 0)
        right_layout.addWidget(summary_box, 0)
        right_layout.addWidget(coord_box, 0)

        # 右侧目标列表（紧凑，避免遮挡主画面）
        list_box = QGroupBox("检测目标列表（点击定位）")
        list_layout = QVBoxLayout(list_box)
        list_layout.setContentsMargins(10, 10, 10, 10)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["序号", "类别", "置信度"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setMinimumHeight(220)
        list_layout.addWidget(self.table)
        right_layout.addWidget(list_box, 2)

        info_box = QGroupBox("模型与可视化")
        info_layout = QVBoxLayout(info_box)
        info_layout.setContentsMargins(10, 10, 10, 10)
        self.heatmap_checkbox = QCheckBox("热力图叠加")
        self.info_label = QLabel("模型信息：-")
        info_layout.addWidget(self.heatmap_checkbox)
        info_layout.addWidget(self.info_label)
        info_layout.addStretch()

        right_layout.addWidget(info_box, 1)
        right_layout.addStretch()

        main_splitter.addWidget(left_panel)
        main_splitter.addWidget(right_panel)
        main_splitter.setStretchFactor(0, 3)
        main_splitter.setStretchFactor(1, 2)

        root.addWidget(main_splitter, 1)

        self.btn_upload.clicked.connect(self.upload_image)
        self.btn_detect.clicked.connect(self.detect_single)
        self.btn_batch.clicked.connect(self.batch_detect)
        self.btn_report.clicked.connect(self.export_report_excel)
        self.thumb_list.item_data_clicked.connect(self._show_thumb_detail)
        self.table.cellClicked.connect(self._highlight_selected_row)
        self.table.itemSelectionChanged.connect(self._highlight_selected_row_from_selection)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_table_menu)
        self.heatmap_checkbox.stateChanged.connect(self._on_heatmap_toggle)
        self.btn_zoom_focus.clicked.connect(self._zoom_to_selected_defect)
        self.btn_zoom_reset.clicked.connect(self._reset_result_zoom)

    def _set_label_image(self, label: QLabel, img_bgr):
        rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        h, w, c = rgb.shape
        qimg = QImage(rgb.data, w, h, c * w, QImage.Format_RGB888)
        pix0 = QPixmap.fromImage(qimg)
        if label is self.result_label:
            # 结果图支持缩放：以滚动区视口为基准计算适配尺寸，再乘缩放系数
            view_size = self.result_scroll.viewport().size()
            fit_pix = pix0.scaled(view_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            zw = max(1, int(fit_pix.width() * self._result_zoom))
            zh = max(1, int(fit_pix.height() * self._result_zoom))
            pix = fit_pix.scaled(zw, zh, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            label.setPixmap(pix)
            label.resize(pix.size())
            self.zoom_label.setText(f"{int(self._result_zoom * 100)}%")
        elif label is self.preview_label:
            view_size = self.preview_scroll.viewport().size()
            pix = pix0.scaled(view_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            label.setPixmap(pix)
            label.resize(pix.size())
        else:
            rect = label.contentsRect()
            pix = pix0.scaled(rect.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            label.setPixmap(pix)

    def _bbox_to_display_coords(self, label: QLabel, img_bgr, bbox):
        """将原图像素坐标映射为 QLabel 显示坐标（考虑等比缩放与居中留白）。"""
        if img_bgr is None:
            return None
        ih, iw = img_bgr.shape[0], img_bgr.shape[1]
        rect = label.contentsRect()
        lw, lh = max(rect.width(), 1), max(rect.height(), 1)
        pix = label.pixmap()
        if pix is not None:
            disp_w, disp_h = pix.width(), pix.height()
            s = disp_w / iw if iw else 1.0
        else:
            s = min(lw / iw, lh / ih)
            disp_w, disp_h = iw * s, ih * s
        off_x = rect.x() + (lw - disp_w) / 2.0
        off_y = rect.y() + (lh - disp_h) / 2.0
        x1, y1, x2, y2 = [float(v) for v in bbox]
        return (
            int(off_x + x1 * s),
            int(off_y + y1 * s),
            int(off_x + x2 * s),
            int(off_y + y2 * s),
        )

    def upload_image(self):
        file_name, _ = QFileDialog.getOpenFileName(self, "选择图像", "", "*.jpg *.png *.jpeg *.bmp *.tif")
        if not file_name:
            return
        if not os.path.exists(file_name):
            show_warn(self, "错误", "所选文件不存在，请重新选择。")
            return
        self.current_image_path = file_name
        img = cv2.imread(file_name)
        if img is None:
            show_warn(self, "错误", "图像读取失败，文件可能损坏或格式不受支持。")
            return
        self._preview_img = img
        self._set_label_image(self.preview_label, img)
        self.result_label.clear()
        self.table.setRowCount(0)
        self._result_base_img = None
        self._result_img = None
        self._selected_row = -1
        self._result_zoom = 1.0
        self.zoom_label.setText("100%")

    def _summary(self, dets: list) -> str:
        c = Counter([d["class"] for d in dets])
        return ",".join([f"{k}:{v}" for k, v in c.items()]) if c else "无缺陷"

    def _refresh_table(self, dets: list):
        self.table.setRowCount(len(dets))
        for i, d in enumerate(dets):
            self.table.setItem(i, 0, QTableWidgetItem(str(i + 1)))
            self.table.setItem(i, 1, QTableWidgetItem(d.get("class", "")))
            self.table.setItem(i, 2, QTableWidgetItem(f"{float(d.get('conf', 0)):.4f}"))
        if dets:
            self.table.selectRow(0)
            self._highlight_selected_row(0, 0)
        else:
            # 没有目标时清空“目标位置”
            self.xmin_lbl.setText("-")
            self.ymin_lbl.setText("-")
            self.xmax_lbl.setText("-")
            self.ymax_lbl.setText("-")

    def detect_single(self):
        if not self.current_image_path:
            show_warn(self, "提示", "请先上传图片")
            return
        if not os.path.exists(self.current_image_path):
            show_warn(self, "提示", "当前图片文件已不存在，请重新上传。")
            return
        cfg = self.get_runtime_config()
        try:
            dets, draw_img = self.detector.detect(self.current_image_path, cfg["conf_thres"], cfg["iou_thres"])
        except Exception as e:
            show_warn(self, "检测失败", str(e))
            return
        self._result_img = draw_img
        self._result_base_img = draw_img
        self.current_draw_image = draw_img
        self.current_dets = dets
        self._render_result_image()
        self._refresh_table(dets)
        # 更新右侧参数/结果卡片
        self.param_conf.setText(str(cfg.get("conf_thres", "-")))
        self.param_iou.setText(str(cfg.get("iou_thres", "-")))
        self.summary_count.setText(str(len(dets)))
        self.summary_time.setText(f"{self.detector.last_inference_time:.2f}")
        self.summary_best.setText(f"{max([d['conf'] for d in dets], default=0):.4f}")
        if not dets:
            self.xmin_lbl.setText("-")
            self.ymin_lbl.setText("-")
            self.xmax_lbl.setText("-")
            self.ymax_lbl.setText("-")
        save_name = os.path.join(str(RECORD_IMG_DIR), f"single_{os.path.basename(self.current_image_path)}")
        cv2.imwrite(save_name, draw_img)
        self.info_label.setText(
            f"模型类型：{self.detector.mode} | 推理耗时：{self.detector.last_inference_time:.2f}ms | 模型大小：{self.detector.model_size_mb:.2f}MB"
        )
        user_id = self.current_user.get("id", 0) if self.current_user else 0
        self.current_record_id = crud.save_detection_record(user_id, self.current_image_path, dets, self._summary(dets), save_name)
        if callable(self.on_records_changed):
            self.on_records_changed()

    def batch_detect(self):
        # 先支持图片多选；若用户未选文件，再退回到选择文件夹
        file_paths, _ = QFileDialog.getOpenFileNames(
            self,
            "批量选择图片（可多选）",
            "",
            "*.jpg *.png *.jpeg *.bmp *.tif *.tiff",
        )
        if file_paths:
            img_paths = [p for p in file_paths if os.path.exists(p)]
        else:
            folder = QFileDialog.getExistingDirectory(self, "选择图片文件夹")
            if not folder:
                return
            if not os.path.exists(folder):
                show_warn(self, "提示", "所选目录不存在，请重新选择。")
                return
            img_paths = list_images(folder)
        if not img_paths:
            show_warn(self, "提示", "未选择有效图片，或目录中没有可检测图片")
            return
        cfg = self.get_runtime_config()
        self.progress.setVisible(True)
        self.progress.setMaximum(len(img_paths))
        self.progress.setValue(0)
        self.progress_text.setText("开始批量检测...")
        self.thumb_list.clear()
        self.batch_results = []
        self.worker = BatchDetectWorker(self.detector, img_paths, cfg["conf_thres"], cfg["iou_thres"])
        self.worker.progress_update.connect(self._on_progress)
        self.worker.image_processed.connect(self._on_item)
        self.worker.finished_results.connect(self._on_batch_done)
        self.worker.error_occurred.connect(lambda msg: show_warn(self, "批量检测失败", msg))
        self.worker.start()

    def _on_progress(self, cur: int, total: int):
        self.progress.setMaximum(total)
        self.progress.setValue(cur)
        self.progress_text.setText(f"处理进度：{cur}/{total}")

    def _on_item(self, _idx: int, pixmap: QPixmap, info: dict):
        self.thumb_list.add_thumb(pixmap, info)
        self.batch_results.append(info)

    def _on_batch_done(self, results_all: list):
        self.batch_results = results_all
        self.progress_text.setText("批量检测完成")
        user_id = self.current_user.get("id", 0) if self.current_user else 0
        for item in results_all:
            crud.save_detection_record(
                user_id,
                item["image_path"],
                item["detections"],
                self._summary(item["detections"]),
                item.get("result_image_path", ""),
            )
        if callable(self.on_records_changed):
            self.on_records_changed()
        show_info(self, "完成", f"批量检测完成，共 {len(results_all)} 张")

    def _show_thumb_detail(self, info: dict):
        img_path = info.get("image_path", "")
        if not img_path or (not os.path.exists(img_path)):
            show_warn(self, "提示", "原图文件不存在，无法回放。")
            return
        img = cv2.imread(img_path)
        if img is not None:
            self._preview_img = img
            self._set_label_image(self.preview_label, img)
        else:
            show_warn(self, "提示", "原图读取失败，文件可能已损坏。")
            return
        draw_img = info.get("draw_image")
        if draw_img is not None:
            self._result_base_img = draw_img
            self.current_draw_image = draw_img
        else:
            self.current_draw_image = img
        self.current_dets = info.get("detections", [])
        self._render_result_image()
        self._refresh_table(info.get("detections", []))
        # 批量回放时也刷新右侧卡片
        cfg = self.get_runtime_config()
        self.param_conf.setText(str(cfg.get("conf_thres", "-")))
        self.param_iou.setText(str(cfg.get("iou_thres", "-")))
        dets = info.get("detections", [])
        self.summary_count.setText(str(len(dets)))
        self.summary_time.setText("-")
        self.summary_best.setText(f"{max([d['conf'] for d in dets], default=0):.4f}")
        # 修复：批量回放路径下也要更新模型信息，不再显示 "-"
        self.info_label.setText(
            f"模型类型: {self.detector.mode} | 推理耗时: 批量回放(见记录) | 模型大小: {self.detector.model_size_mb:.2f}MB"
        )
        if not dets:
            self.xmin_lbl.setText("-")
            self.ymin_lbl.setText("-")
            self.xmax_lbl.setText("-")
            self.ymax_lbl.setText("-")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # 窗口缩放时重新缩放显示，避免放大后留白
        if self._preview_img is not None:
            self._set_label_image(self.preview_label, self._preview_img)
        if self._result_img is not None:
            self._render_result_image()

    def _open_batch_detail_dialog(self, info: dict):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"批量回放 - {info.get('filename', '')}")
        dlg.resize(1080, 640)
        layout = QVBoxLayout(dlg)
        splitter = QSplitter(Qt.Horizontal)
        src_label = QLabel("原图")
        src_label.setAlignment(Qt.AlignCenter)
        src_label.setMinimumSize(420, 300)
        if info.get("image_path") and os.path.exists(info["image_path"]):
            src_pix = QPixmap(info["image_path"]).scaled(src_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            src_label.setPixmap(src_pix)
        res_label = QLabel("带框结果图")
        res_label.setAlignment(Qt.AlignCenter)
        res_label.setMinimumSize(420, 300)
        if info.get("result_image_path") and os.path.exists(info["result_image_path"]):
            res_pix = QPixmap(info["result_image_path"]).scaled(res_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            res_label.setPixmap(res_pix)
        splitter.addWidget(src_label)
        splitter.addWidget(res_label)
        layout.addWidget(splitter, 3)
        txt = QPlainTextEdit()
        txt.setReadOnly(True)
        txt.setPlainText(
            f"文件名: {info.get('filename', '')}\n"
            f"缺陷数量: {info.get('defect_count', 0)}\n"
            f"平均置信度: {info.get('avg_conf', 0):.4f}\n"
            f"明细: {info.get('detections', [])}"
        )
        layout.addWidget(txt, 2)
        dlg.exec()

    def _highlight_selected_row(self, row: int, _col: int):
        if self.current_draw_image is None or row >= len(self.current_dets):
            return
        self._selected_row = row
        source_img = self._result_base_img if self._result_base_img is not None else self.current_draw_image
        img = source_img.copy()
        if self.heatmap_checkbox.isChecked():
            # 点击某行时，只强调当前目标，避免整体过红影响可读性
            img = overlay_soft_heatmap(img, [self.current_dets[row]], alpha=0.30)
        x1, y1, x2, y2 = [int(v) for v in self.current_dets[row]["bbox"]]
        cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 255), 4)
        # 右侧“目标位置”卡片
        self.xmin_lbl.setText(str(x1))
        self.ymin_lbl.setText(str(y1))
        self.xmax_lbl.setText(str(x2))
        self.ymax_lbl.setText(str(y2))
        self._result_img = img
        self._set_label_image(self.result_label, img)
        self._zoom_to_bbox(x1, y1, x2, y2)

    def _highlight_selected_row_from_selection(self):
        row = self.table.currentRow()
        if row >= 0:
            self._highlight_selected_row(row, 0)

    def _on_heatmap_toggle(self, _state: int):
        self._render_result_image()

    def _zoom_to_selected_defect(self):
        if 0 <= self._selected_row < len(self.current_dets):
            x1, y1, x2, y2 = [int(v) for v in self.current_dets[self._selected_row]["bbox"]]
            self._zoom_to_bbox(x1, y1, x2, y2)

    def _reset_result_zoom(self):
        self._result_zoom = 1.0
        if self._result_img is not None:
            self._set_label_image(self.result_label, self._result_img)
        else:
            self.zoom_label.setText("100%")

    def _render_result_image(self):
        if self._result_base_img is None and self.current_draw_image is None:
            return
        source_img = self._result_base_img if self._result_base_img is not None else self.current_draw_image
        base = source_img.copy()
        if self.heatmap_checkbox.isChecked():
            if 0 <= self._selected_row < len(self.current_dets):
                base = overlay_soft_heatmap(base, [self.current_dets[self._selected_row]], alpha=0.30)
            else:
                base = overlay_soft_heatmap(base, self.current_dets, alpha=0.22)
        # 如果有选中行，保持高亮
        if 0 <= self._selected_row < len(self.current_dets):
            x1, y1, x2, y2 = [int(v) for v in self.current_dets[self._selected_row]["bbox"]]
            cv2.rectangle(base, (x1, y1), (x2, y2), (0, 0, 255), 4)

        # 最后一层做小框可视化增强（不改结果，仅改显示）
        base = enhance_bbox_visibility(base, self.current_dets, selected_idx=self._selected_row)
        self._result_img = base
        self._set_label_image(self.result_label, base)

    def _zoom_to_bbox(self, x1: int, y1: int, x2: int, y2: int):
        """按当前目标框自动缩放并居中，便于缺陷定位。"""
        img = self._result_img if self._result_img is not None else self.current_draw_image
        if img is None:
            return
        ih, iw = img.shape[:2]
        view_w = max(1, self.result_scroll.viewport().width())
        view_h = max(1, self.result_scroll.viewport().height())
        fit_scale = min(view_w / iw, view_h / ih)
        bw = max(1, x2 - x1)
        bh = max(1, y2 - y1)
        target_px = min(view_w, view_h) * 0.45
        # 让缺陷框在视口中占据合适大小
        needed_zoom = target_px / (max(bw, bh) * fit_scale)
        self._result_zoom = max(1.0, min(5.0, needed_zoom))
        self._set_label_image(self.result_label, img)
        self._center_result_on_bbox(x1, y1, x2, y2)

    def _center_result_on_bbox(self, x1: int, y1: int, x2: int, y2: int):
        img = self._result_img if self._result_img is not None else self.current_draw_image
        if img is None:
            return
        disp = self._bbox_to_display_coords(self.result_label, img, (x1, y1, x2, y2))
        if not disp:
            return
        dx1, dy1, dx2, dy2 = disp
        cx = (dx1 + dx2) // 2
        cy = (dy1 + dy2) // 2
        hbar = self.result_scroll.horizontalScrollBar()
        vbar = self.result_scroll.verticalScrollBar()
        hbar.setValue(max(0, cx - self.result_scroll.viewport().width() // 2))
        vbar.setValue(max(0, cy - self.result_scroll.viewport().height() // 2))

    def _on_table_menu(self, pos):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.current_dets):
            return
        menu = QMenu(self)
        act_mark = menu.addAction("标记为误检")
        act_detail = menu.addAction("查看当前批量项详情")
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen == act_detail:
            if self.thumb_list.currentItem():
                info = self.thumb_list.currentItem().data(Qt.UserRole)
                if info:
                    self._open_batch_detail_dialog(info)
            return
        if chosen != act_mark:
            return
        if not self.current_record_id:
            show_warn(self, "提示", "当前仅支持对“单张检测结果”写入误检标记。")
            return
        comment, ok = QInputDialog.getText(self, "误检备注", "请输入备注（可留空）:")
        if not ok:
            return
        crud.add_feedback(self.current_record_id, row, comment.strip())
        show_info(self, "已记录", "误检标记已写入数据库 feedback 表。")

    def export_report_excel(self):
        if not self.batch_results:
            show_warn(self, "提示", "请先完成一次批量检测")
            return
        task_name, ok = QInputDialog.getText(self, "巡检任务", "请输入巡检任务名称:")
        if not ok:
            return
        task_name = (task_name or "").strip() or "批量巡检任务"
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出巡检报告(Excel)",
            os.path.join(str(EXPORT_DIR), f"{task_name}.xlsx"),
            "Excel (*.xlsx)",
        )
        if not save_path:
            return
        generate_inspection_report_excel(self.batch_results, save_path, task_name=task_name)
        show_info(self, "报告已生成", f"巡检报告导出成功：{save_path}")
