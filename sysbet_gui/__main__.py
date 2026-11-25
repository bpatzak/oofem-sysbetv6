"""Starts the desktop application: python -m sysbet_gui [study.json]"""
import sys

from PySide6.QtWidgets import QApplication


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("SysbetV6")
    from .main_window import MainWindow   # after QApplication (matplotlib Qt backend)
    win = MainWindow()
    if len(sys.argv) > 1:
        from sysbet.model import Study
        win.study_path = sys.argv[1]
        win._load_study_into_ui(Study.load(sys.argv[1]))
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
