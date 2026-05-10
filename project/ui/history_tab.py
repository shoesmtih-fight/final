#!/usr/bin/env python
# -*- coding: UTF-8 -*-
import os
import json

from PySide6.QtWidgets import (
    QAbstractItemView,
    QDateEdit,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QSplitter,
)
from PySide6.QtGui import QPixmap
from PySide6.QtCore import Qt, QDate

from project.db import crud
from project.utils.ui_utils import show_info


class HistoryTab(QWidget):
    def __init__(self, current_user: dict, parent=None):
        super().__init__(parent)
        self.current_user = current_user or {}
        self._records = []
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        root = QVBoxLayout(self)
        filter_row = QHBoxLayout()
        self.keyword = QLineEdit()
        self.keyword.setPlaceholderText("按缺陷类别关键字筛选")
        self.start_date = QDateEdit()
        self.start_date.setCalendarPopup(True)
        self.start_date.setDate(QDate.currentDate().addMonths(-1))
        self.end_date = QDateEdit()
        self.end_date.setCalendarPopup(True)
        self.end_date.setDate(QDate.currentDate())
        btn_query = QPushButton("查询")
        btn_select_all = QPushButton("全选")
        btn_delete = QPushButton("删除选中")
        btn_detail = QPushButton("查看详情")
        filter_row.addWidget(QLabel("筛选："))
        filter_row.addWidget(self.keyword, 1)
        filter_row.addWidget(QLabel("开始日期"))
        filter_row.addWidget(self.start_date)
        filter_row.addWidget(QLabel("结束日期"))
        filter_row.addWidget(self.end_date)
        filter_row.addWidget(btn_query)
        filter_row.addWidget(btn_select_all)
        filter_row.addWidget(btn_detail)
        filter_row.addWidget(btn_delete)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["ID", "检测时间", "用户", "图片", "缺陷汇总"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        root.addLayout(filter_row)
        root.addWidget(self.table)
        btn_query.clicked.connect(self.refresh)
        btn_select_all.clicked.connect(self.select_all_rows)
        btn_delete.clicked.connect(self.delete_selected)
        btn_detail.clicked.connect(self.show_detail)

    def refresh(self):
        # 防止用户误选导致开始日期晚于结束日期
        if self.start_date.date() > self.end_date.date():
            self.end_date.setDate(self.start_date.date())
        self._records = crud.list_records(
            defect_keyword=self.keyword.text().strip(),
            start_date=self.start_date.date().toString("yyyy-MM-dd"),
            end_date=self.end_date.date().toString("yyyy-MM-dd"),
            viewer_user_id=int(self.current_user.get("id", 0) or 0),
            viewer_role=str(self.current_user.get("role", "operator") or "operator"),
        )
        self.table.setRowCount(len(self._records))
        for i, r in enumerate(self._records):
            self.table.setItem(i, 0, QTableWidgetItem(str(r["id"])))
            self.table.setItem(i, 1, QTableWidgetItem(r["created_at"]))
            self.table.setItem(i, 2, QTableWidgetItem(r.get("username") or "-"))
            self.table.setItem(i, 3, QTableWidgetItem(os.path.basename(r["image_path"] or "")))
            self.table.setItem(i, 4, QTableWidgetItem(r.get("defect_summary") or ""))

    def _selected_record(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self._records):
            return None
        return self._records[row]

    def _selected_records(self):
        sel = self.table.selectionModel()
        if sel is None:
            return []
        # 用 selectedIndexes 覆盖全选/框选等场景，避免 selectedRows 漏行
        rows = sorted({idx.row() for idx in sel.selectedIndexes()})
        return [self._records[r] for r in rows if 0 <= r < len(self._records)]

    def select_all_rows(self):
        self.table.selectAll()

    def show_detail(self):
        rec = self._selected_record()
        if not rec:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("检测详情回放")
        dlg.resize(1280, 760)
        layout = QVBoxLayout(dlg)

        img_splitter = QSplitter(Qt.Horizontal)

        src_panel = QWidget()
        src_layout = QVBoxLayout(src_panel)
        src_title = QLabel("原图")
        src_layout.addWidget(src_title)
        src_area = QScrollArea()
        src_area.setWidgetResizable(True)
        src_inner = QLabel("原图不存在")
        src_inner.setAlignment(Qt.AlignCenter)
        src_inner.setMinimumSize(480, 360)
        src_inner.setScaledContents(False)
        src_area.setWidget(src_inner)
        src_layout.addWidget(src_area)

        res_panel = QWidget()
        res_layout = QVBoxLayout(res_panel)
        res_title = QLabel("结果图")
        res_layout.addWidget(res_title)
        res_area = QScrollArea()
        res_area.setWidgetResizable(True)
        res_inner = QLabel("结果图不存在")
        res_inner.setAlignment(Qt.AlignCenter)
        res_inner.setMinimumSize(480, 360)
        res_inner.setScaledContents(False)
        res_area.setWidget(res_inner)
        res_layout.addWidget(res_area)

        src_pix = None
        if rec.get("image_path") and os.path.exists(rec["image_path"]):
            src_pix = QPixmap(rec["image_path"])
        if src_pix and not src_pix.isNull():
            src_inner.setText("")
            src_inner.setPixmap(src_pix.scaled(640, 480, Qt.KeepAspectRatio, Qt.SmoothTransformation))

        res_pix = None
        if rec.get("result_image_path") and os.path.exists(rec["result_image_path"]):
            res_pix = QPixmap(rec["result_image_path"])
        if res_pix and not res_pix.isNull():
            res_inner.setText("")
            res_inner.setPixmap(res_pix.scaled(640, 480, Qt.KeepAspectRatio, Qt.SmoothTransformation))

        img_splitter.addWidget(src_panel)
        img_splitter.addWidget(res_panel)
        img_splitter.setStretchFactor(0, 1)
        img_splitter.setStretchFactor(1, 1)

        toolbar = QHBoxLayout()
        btn_fit = QPushButton("适应窗口")
        btn_original = QPushButton("原图比例")
        btn_zoom_reset = QPushButton("返回全图")
        toolbar.addWidget(btn_fit)
        toolbar.addWidget(btn_original)
        toolbar.addWidget(btn_zoom_reset)
        toolbar.addStretch()

        def _set_fit():
            if src_pix and not src_pix.isNull():
                src_inner.setPixmap(src_pix.scaled(src_area.viewport().size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            if res_pix and not res_pix.isNull():
                res_inner.setPixmap(res_pix.scaled(res_area.viewport().size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

        def _set_original():
            if src_pix and not src_pix.isNull():
                src_inner.setPixmap(src_pix)
                src_inner.resize(src_pix.size())
            if res_pix and not res_pix.isNull():
                res_inner.setPixmap(res_pix)
                res_inner.resize(res_pix.size())

        btn_fit.clicked.connect(_set_fit)
        btn_original.clicked.connect(_set_original)

        det_table = QTableWidget(0, 3)
        det_table.setHorizontalHeaderLabels(["序号", "类别", "置信度"])
        det_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        det_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        det_table.setSelectionMode(QAbstractItemView.SingleSelection)
        det_table.setMaximumHeight(180)

        result_json = rec.get("result_json", "") or ""
        dets = []
        try:
            parsed = json.loads(result_json) if result_json else []
            if isinstance(parsed, list):
                dets = [
                    d for d in parsed
                    if isinstance(d, dict)
                    and isinstance(d.get("bbox"), (list, tuple))
                    and len(d.get("bbox", [])) >= 4
                ]
        except Exception:
            dets = []

        det_table.setRowCount(len(dets))
        for i, d in enumerate(dets):
            det_table.setItem(i, 0, QTableWidgetItem(str(i + 1)))
            det_table.setItem(i, 1, QTableWidgetItem(str(d.get("class", "-"))))
            conf = d.get("conf", 0)
            try:
                conf_text = f"{float(conf):.3f}"
            except Exception:
                conf_text = str(conf)
            det_table.setItem(i, 2, QTableWidgetItem(conf_text))

        def _zoom_pixmap_to_bbox(base_pix: QPixmap, bbox, target_area: QScrollArea, target_label: QLabel):
            if not base_pix or base_pix.isNull():
                return
            if not isinstance(bbox, (list, tuple)) or len(bbox) < 4:
                return
            w, h = base_pix.width(), base_pix.height()
            try:
                x1, y1, x2, y2 = [int(round(float(v))) for v in bbox[:4]]
            except Exception:
                return
            x1, x2 = sorted((max(0, min(w - 1, x1)), max(0, min(w - 1, x2))))
            y1, y2 = sorted((max(0, min(h - 1, y1)), max(0, min(h - 1, y2))))
            if x2 <= x1 or y2 <= y1:
                return

            bw, bh = (x2 - x1), (y2 - y1)
            pad_x = max(20, int(bw * 0.6))
            pad_y = max(20, int(bh * 0.6))
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            zx1 = max(0, cx - (bw // 2 + pad_x))
            zy1 = max(0, cy - (bh // 2 + pad_y))
            zx2 = min(w, cx + (bw // 2 + pad_x))
            zy2 = min(h, cy + (bh // 2 + pad_y))
            crop_w, crop_h = max(1, zx2 - zx1), max(1, zy2 - zy1)
            crop = base_pix.copy(zx1, zy1, crop_w, crop_h)

            viewport_size = target_area.viewport().size()
            if viewport_size.width() > 10 and viewport_size.height() > 10:
                target_label.setPixmap(crop.scaled(viewport_size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                target_label.setPixmap(crop)

        def _zoom_to_selected_defect():
            row = det_table.currentRow()
            if row < 0 or row >= len(dets):
                return
            bbox = dets[row].get("bbox", [])
            _zoom_pixmap_to_bbox(src_pix, bbox, src_area, src_inner)
            _zoom_pixmap_to_bbox(res_pix, bbox, res_area, res_inner)

        def _reset_full_view():
            _set_fit()

        det_table.itemSelectionChanged.connect(_zoom_to_selected_defect)
        btn_zoom_reset.clicked.connect(_reset_full_view)

        layout.addLayout(toolbar)
        layout.addWidget(img_splitter, 4)
        layout.addWidget(QLabel("缺陷定位列表（点击可缩放定位）"))
        layout.addWidget(det_table)

        detail_text = QPlainTextEdit()
        detail_text.setReadOnly(True)
        detail_text.setPlaceholderText("检测详情与完整结果JSON")
        detail_text.setPlainText(
            f"记录ID: {rec.get('id', '')}\n"
            f"检测时间: {rec.get('created_at', '')}\n"
            f"图片路径: {rec.get('image_path', '')}\n"
            f"结果图路径: {rec.get('result_image_path', '')}\n"
            f"缺陷汇总: {rec.get('defect_summary', '')}\n\n"
            f"结果JSON(完整):\n{result_json}"
        )
        if dets:
            det_table.selectRow(0)
        layout.addWidget(detail_text, 2)
        dlg.exec()

    def delete_selected(self):
        recs = self._selected_records()
        if not recs:
            return
        deleted = crud.delete_records([rec["id"] for rec in recs])
        self.refresh()
        show_info(self, "删除完成", f"已删除 {deleted} 条记录")
