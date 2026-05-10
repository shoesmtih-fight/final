#!/usr/bin/env python
# -*- coding: UTF-8 -*-
import os
import sys

from PySide6.QtWidgets import QApplication

from project.db.database import init_db
from project.db.crud import ensure_default_admin
from project.login_window import LoginWindow


def run():
    app = QApplication(sys.argv)
    init_db()
    ensure_default_admin()
    w = LoginWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    sys.exit(run())
