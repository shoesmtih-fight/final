#!/usr/bin/env python
# -*- coding: UTF-8 -*-
from PySide6.QtWidgets import QMessageBox


def show_info(parent, title: str, text: str):
    QMessageBox.information(parent, title, text)


def show_warn(parent, title: str, text: str):
    QMessageBox.warning(parent, title, text)
