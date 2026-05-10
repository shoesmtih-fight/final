#!/usr/bin/env python
# -*- coding: UTF-8 -*-
import os
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QTabWidget, QVBoxLayout, QWidget

from project.config import WINDOW_TITLE, load_settings, save_settings
from project.core.detector import Detector
from project.ui.config_tab import ConfigTab
from project.ui.detect_image_tab import DetectImageTab
from project.ui.detect_video_tab import DetectVideoTab
from project.ui.history_tab import HistoryTab
from project.utils.ui_utils import show_warn


class MainWindow(QTabWidget):
    def __init__(self, current_user: dict):
        super().__init__()
        self.current_user = current_user
        self.settings = load_settings()
        self.detector = Detector()
        self.model_ready = False
        try:
            self._load_model_by_settings()
            self.model_ready = True
        except Exception as e:
            show_warn(self, "模型加载失败", f"{e}\n\n请到“参数设置”页修正模型路径后再应用。")
        self.setWindowTitle(WINDOW_TITLE)
        self.resize(1320, 860)
        self.setStyleSheet(
            """
            QWidget { color: #0f172a; background: #f8fafc; font-size: 13px; }
            QTabWidget::pane { border: 1px solid #cbd5e1; background: #f8fafc; }
            QTabBar::tab { background: #e2e8f0; color: #475569; padding: 9px 18px; }
            QTabBar::tab:hover { background: #cbd5e1; }
            QTabBar::tab:selected { background: #1565c0; color: white; font-weight: 600; }
            QPushButton { background: #1565c0; color: white; border-radius: 6px; padding: 7px 12px; }
            QPushButton:hover { background: #0d47a1; }
            QLineEdit, QDateEdit, QComboBox {
                border: 1px solid #cbd5e1;
                padding: 6px;
                border-radius: 5px;
                background: white;
                color: #0f172a;
                selection-background-color: #1565c0;
                selection-color: white;
            }
            QCheckBox { color: #0f172a; }
            QGroupBox {
                border: 1px solid #e2e8f0;
                border-radius: 10px;
                margin-top: 10px;
                padding: 10px;
                background: rgba(255,255,255,0.92);
            }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; color: #0f172a; }
            QTableWidget { background: white; gridline-color: #e2e8f0; }
            QHeaderView::section { background: #f1f5f9; color: #0f172a; padding: 6px; border: 1px solid #e2e8f0; }
            QLabel { color: #0f172a; font-size: 13px; }
            """
        )
        self._build_tabs()

    def _load_model_by_settings(self):
        path = self.settings.get("model_path_pt", "")
        # 支持相对路径（相对于 demo 目录），提升跨机器可复现性
        if path and not os.path.isabs(path):
            from project.config import RESOURCE_DIR

            path = os.path.join(str(RESOURCE_DIR), path)
        self.detector.load_model(path)

    def _save_settings(self, patch: dict):
        self.settings.update(patch)
        save_settings(self.settings)

    def _build_tabs(self):
        overview = QWidget()
        ov = QVBoxLayout(overview)
        title = QLabel("输电线路绝缘子缺陷检测系统（YOLOv8）")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 24px; font-weight: 700; color: #0f172a; padding: 18px 8px 10px 8px;")

        desc = QLabel("面向输电线路巡检场景，提供图像/视频缺陷检测、历史追溯与配置管理。")
        desc.setWordWrap(True)
        desc.setStyleSheet(
            "font-size: 14px; color: #475569; background: white; border: 1px solid #e2e8f0; border-radius: 12px; padding: 12px 16px;"
        )
        hint = QLabel("提示：若检测页不可用，请先到“参数设置”配置模型路径并应用。")
        hint.setStyleSheet("color: #64748b; padding: 8px 2px 2px 2px;")

        cards = QGridLayout()
        cards.setHorizontalSpacing(12)
        cards.setVerticalSpacing(12)

        def _card(title_text: str, body_text: str) -> QLabel:
            w = QLabel(f"<b>{title_text}</b><br>{body_text}")
            w.setWordWrap(True)
            w.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            w.setStyleSheet(
                "background: white; border: 1px solid #e2e8f0; border-radius: 12px; "
                "padding: 12px; color: #334155; font-size: 13px;"
            )
            w.setMinimumHeight(96)
            return w

        cards.addWidget(_card("图片检测", "支持单张与批量巡检，结果联动高亮、定位缩放、热力图叠加。"), 0, 0)
        cards.addWidget(_card("视频检测", "支持摄像头/视频文件实时推理，按间隔自动写入历史记录。"), 0, 1)
        cards.addWidget(_card("历史记录", "支持时间与缺陷筛选，详情回放、缺陷定位、批量删除。"), 1, 0)
        cards.addWidget(_card("参数设置", "统一管理阈值、追踪策略、模型路径，并持久化到配置文件。"), 1, 1)

        ov.addWidget(title)
        ov.addWidget(desc)
        ov.addWidget(hint)
        ov.addLayout(cards)
        ov.addStretch()

        self.image_tab = DetectImageTab(
            self.detector, lambda: self.settings, self.current_user, on_records_changed=self.refresh_history
        )
        self.video_tab = DetectVideoTab(
            self.detector,
            lambda: self.settings,
            current_user=self.current_user,
            on_records_changed=self.refresh_history,
        )
        self.history_tab = HistoryTab(self.current_user)
        self.config_tab = ConfigTab(self.settings, self._save_settings, self._apply_model_path)
        self.addTab(overview, "概览")
        self.addTab(self.image_tab, "图片检测")
        self.addTab(self.video_tab, "视频检测")
        self.addTab(self.history_tab, "历史记录")
        self.addTab(self.config_tab, "参数设置")
        if not self.model_ready:
            self.image_tab.setEnabled(False)
            self.video_tab.setEnabled(False)

    def _apply_model_path(self):
        # 当前仅重新加载 PyTorch 模型路径
        try:
            self._load_model_by_settings()
            self.model_ready = True
            self.image_tab.setEnabled(True)
            self.video_tab.setEnabled(True)
        except Exception as e:
            try:
                self._load_model_by_settings()
            except Exception:
                self.model_ready = False
                self.image_tab.setEnabled(False)
                self.video_tab.setEnabled(False)
            show_warn(self, "模型切换失败", str(e))

    def refresh_history(self):
        self.history_tab.refresh()

    def closeEvent(self, event):
        try:
            self.video_tab.stop()
        except BaseException:
            pass
        save_settings(self.settings)
        event.accept()
