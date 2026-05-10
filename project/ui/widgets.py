#!/usr/bin/env python
# -*- coding: UTF-8 -*-
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QListWidget, QListWidgetItem
from PySide6.QtGui import QIcon


class ThumbnailListWidget(QListWidget):
    item_data_clicked = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(self.ViewMode.IconMode)
        self.setIconSize(self.iconSize().expandedTo(self.iconSize()))
        self.setResizeMode(self.ResizeMode.Adjust)
        self.setMovement(self.Movement.Static)
        self.itemClicked.connect(self._on_click)

    def add_thumb(self, pixmap, info: dict):
        item = QListWidgetItem()
        item.setIcon(QIcon(pixmap))
        item.setText(f"{info.get('filename', '')}\n缺陷:{info.get('defect_count', 0)}")
        item.setData(Qt.UserRole, info)
        self.addItem(item)

    def _on_click(self, item: QListWidgetItem):
        self.item_data_clicked.emit(item.data(Qt.UserRole))
