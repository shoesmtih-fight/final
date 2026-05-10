#!/usr/bin/env python
# -*- coding: UTF-8 -*-
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from project.config import LOGIN_TITLE
from project.db import crud
from project.ui.main_window import MainWindow
from project.utils.ui_utils import show_warn


class LoginWindow(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("系统登录")
        self.resize(520, 360)
        self.main_window = None
        self._build_ui()

    def _build_ui(self):
        self.setObjectName("LoginRoot")
        self.setStyleSheet(
            """
            QWidget#LoginRoot {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #0b1220, stop:0.6 #0f172a, stop:1 #111827);
            }
            QFrame#LoginCard {
                background: rgba(255,255,255,0.94);
                border: 1px solid rgba(226,232,240,1);
                border-radius: 14px;
            }
            QLabel#LoginTitle { color: #0f172a; font-size: 18px; font-weight: 800; }
            QLabel#LoginSub { color: #475569; font-size: 12px; }
            QLabel#FieldLabel { color: #0f172a; font-size: 13px; font-weight: 600; }
            QLineEdit {
                background: #ffffff;
                color: #0f172a;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                padding: 10px 12px;
                font-size: 13px;
                selection-background-color: #1565c0;
                selection-color: white;
            }
            QLineEdit:focus { border: 2px solid #1565c0; }
            QPushButton#LoginBtn {
                background: #1565c0;
                color: white;
                border: none;
                border-radius: 10px;
                padding: 10px 14px;
                font-size: 14px;
                font-weight: 700;
            }
            QPushButton#LoginBtn:hover { background: #0d47a1; }
            QPushButton#LoginBtn:pressed { background: #0a3d91; }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 28)
        root.setSpacing(16)

        card = QFrame()
        card.setObjectName("LoginCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(22, 20, 22, 20)
        card_layout.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(12)
        logo = QLabel()
        # 尝试复用 demo/images/UI/lufei.png（若不存在则不影响）
        icon_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "images", "UI", "lufei.png")
        if os.path.exists(icon_path):
            pm = QPixmap(icon_path).scaled(44, 44, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            logo.setPixmap(pm)
        logo.setFixedSize(48, 48)
        logo.setAlignment(Qt.AlignCenter)

        title_col = QVBoxLayout()
        title_col.setSpacing(4)
        title = QLabel(LOGIN_TITLE)
        title.setObjectName("LoginTitle")
        sub = QLabel("请输入账号密码登录（默认：123456 / 123456）")
        sub.setObjectName("LoginSub")
        title_col.addWidget(title)
        title_col.addWidget(sub)

        header.addWidget(logo)
        header.addLayout(title_col, 1)
        card_layout.addLayout(header)

        # fields
        self.username = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.username.setPlaceholderText("请输入账号")
        self.password.setPlaceholderText("请输入密码")
        self.username.setText("123456")
        self.password.setText("123456")

        lab_user = QLabel("账号")
        lab_user.setObjectName("FieldLabel")
        lab_pwd = QLabel("密码")
        lab_pwd.setObjectName("FieldLabel")

        card_layout.addWidget(lab_user)
        card_layout.addWidget(self.username)
        card_layout.addWidget(lab_pwd)
        card_layout.addWidget(self.password)

        btn = QPushButton("登 录")
        btn.setObjectName("LoginBtn")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self.login)
        card_layout.addWidget(btn)

        root.addStretch()
        root.addWidget(card)
        root.addStretch()

    def login(self):
        user = crud.verify_user(self.username.text().strip(), self.password.text().strip())
        if not user:
            show_warn(self, "登录失败", "账号密码不正确")
            return
        self.main_window = MainWindow(user)
        self.main_window.show()
        self.close()
