"""Help window with the user guide.

The user guide is an HTML file (resources/help.html) shown in a separate, non-modal
window, so it can stay open next to the main window.  Links inside the guide (#anchors)
navigate within it; external links open in the system browser.
"""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from .appinfo import APP_NAME

HELP_FILE = Path(__file__).resolve().parent / "resources" / "help.html"


class HelpWindow(QWidget):
    """Separate window with the user guide (one instance, raised when opened again)."""

    def __init__(self, parent=None):
        super().__init__(parent, Qt.Window)
        self.setWindowTitle(f"{APP_NAME} – User guide")
        self.browser = QTextBrowser()
        self.browser.setOpenLinks(False)          # handled in _on_link
        self.browser.anchorClicked.connect(self._on_link)
        try:
            self.browser.setHtml(HELP_FILE.read_text(encoding="utf-8"))
        except OSError as e:
            self.browser.setPlainText(f"The user guide could not be loaded:\n{e}")

        back = QPushButton("Contents")
        back.clicked.connect(lambda: self.browser.verticalScrollBar().setValue(0))
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        buttons = QHBoxLayout()
        buttons.addWidget(back)
        buttons.addStretch()
        buttons.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addWidget(self.browser)
        layout.addLayout(buttons)
        QShortcut(QKeySequence.Close, self, self.close)
        self.resize(760, 820)

    def _on_link(self, url):
        if url.scheme() in ("", "file") and url.hasFragment():
            self.browser.scrollToAnchor(url.fragment())   # link within the guide
        else:
            QDesktopServices.openUrl(url)

    def show_section(self, anchor=None):
        """Shows the window (raised to the front), optionally at a section anchor."""
        self.show()
        self.raise_()
        self.activateWindow()
        if anchor:
            self.browser.scrollToAnchor(anchor)

