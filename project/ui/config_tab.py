#!/usr/bin/env python
# -*- coding: UTF-8 -*-
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from project.utils.ui_utils import show_info, show_warn


class ConfigTab(QWidget):
    def __init__(self, settings: dict, save_callback, model_apply_callback, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.save_callback = save_callback
        self.model_apply_callback = model_apply_callback
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        form = QFormLayout()
        self.output_size = QLineEdit(str(self.settings["output_size"]))
        self.vid_source = QLineEdit(str(self.settings["vid_source"]))
        self.vid_gap = QLineEdit(str(self.settings["vid_gap"]))
        self.conf = QLineEdit(str(self.settings["conf_thres"]))
        self.iou = QLineEdit(str(self.settings["iou_thres"]))
        from PySide6.QtWidgets import QComboBox

        self.track_mode = QComboBox()
        self.track_mode.addItems(["不开启追踪", "bytetrack.yaml", "botsort.yaml"])
        self.track_mode.setCurrentText(self.settings.get("track_mode", "不开启追踪"))
        self.model_path_pt = QLineEdit(str(self.settings.get("model_path_pt", "")))
        btn_pick_pt = QPushButton("选择PT")
        row_pt = QHBoxLayout()
        row_pt.addWidget(self.model_path_pt, 1)
        row_pt.addWidget(btn_pick_pt)
        pt_wrap = QWidget()
        pt_wrap.setLayout(row_pt)
        form.addRow("图像显示高度", self.output_size)
        form.addRow("摄像头源", self.vid_source)
        form.addRow("保存帧间隔", self.vid_gap)
        form.addRow("置信度阈值", self.conf)
        form.addRow("IOU阈值", self.iou)
        form.addRow("追踪配置", self.track_mode)
        form.addRow("PyTorch模型路径", pt_wrap)
        root.addLayout(form)

        row = QHBoxLayout()
        btn_save = QPushButton("保存配置")
        btn_reload = QPushButton("应用模型路径")
        row.addWidget(btn_save)
        row.addWidget(btn_reload)
        root.addLayout(row)
        root.addStretch()
        btn_save.clicked.connect(self._save)
        btn_reload.clicked.connect(self._reload_model)
        btn_pick_pt.clicked.connect(self._pick_pt_model)

    def _collect(self):
        try:
            output_size = int(str(self.output_size.text()).strip())
            vid_gap = int(str(self.vid_gap.text()).strip())
            conf = float(str(self.conf.text()).strip())
            iou = float(str(self.iou.text()).strip())
        except Exception:
            show_warn(self, "参数格式错误", "请检查：显示高度/帧间隔为整数，置信度/IOU为小数。")
            return None
        if output_size < 120 or output_size > 2160:
            show_warn(self, "参数范围错误", "图像显示高度建议在 120~2160 之间。")
            return None
        if vid_gap < 1 or vid_gap > 10000:
            show_warn(self, "参数范围错误", "保存帧间隔建议在 1~10000 之间。")
            return None
        if not (0.0 < conf <= 1.0):
            show_warn(self, "参数范围错误", "置信度阈值应在 (0, 1]。")
            return None
        if not (0.0 < iou <= 1.0):
            show_warn(self, "参数范围错误", "IOU 阈值应在 (0, 1]。")
            return None

        model_path = self.model_path_pt.text().strip()
        if not model_path:
            show_warn(self, "模型路径为空", "请选择或填写 .pt 模型路径。")
            return None

        return {
            "output_size": output_size,
            "vid_source": self.vid_source.text().strip(),
            "vid_gap": vid_gap,
            "conf_thres": conf,
            "iou_thres": iou,
            "track_mode": self.track_mode.currentText(),
            "model_path_pt": model_path,
        }

    def _pick_pt_model(self):
        file_name, _ = QFileDialog.getOpenFileName(self, "选择PT模型", "", "PT Model (*.pt)")
        if file_name:
            self.model_path_pt.setText(file_name)

    def _save(self):
        data = self._collect()
        if not data:
            return
        self.save_callback(data)
        show_info(self, "配置", "配置已保存到 config.json")

    def _reload_model(self):
        settings = self._collect()
        if not settings:
            return
        self.save_callback(settings)
        self.model_apply_callback()
        show_info(self, "模型", "模型路径已应用")
