"""Tabbed log panel: a run summary plus the full OOFEM output of every specimen.

The first tab ("Summary") is shown by default and contains only short, time-stamped
messages: start of a run, the result or error of every specimen and the end of the run.
The complete console output of OOFEM goes to a separate tab per specimen, whose title
carries the status symbol of that run.  The summary is kept across runs; the specimen
tabs are replaced at the start of every run.
"""
import time

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QPlainTextEdit, QTabWidget

#: Lines kept per specimen log (older lines are dropped; the full log is in oofem.log).
MAX_LOG_LINES = 20000


def _append(edit, text):
    """Appends text, following the end only if the view was already there."""
    bar = edit.verticalScrollBar()
    follow = bar.value() >= bar.maximum() - 2
    # appendPlainText starts a new block itself, so the final newline is dropped
    edit.appendPlainText(text.rstrip("\n"))
    if follow:
        # explicit scroll: once old lines are dropped (maximumBlockCount) the view
        # would not follow the output by itself
        bar.setValue(bar.maximum())


class LogPanel(QTabWidget):
    """Summary tab followed by one OOFEM output tab per specimen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.summary = QPlainTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setPlaceholderText("Summary of the analysis runs")
        self.addTab(self.summary, "Summary")
        self.logs = {}   # specimen name -> QPlainTextEdit

    # ------------------------------------------------------------------ summary
    def add_summary(self, text):
        """Appends a time-stamped message (continuation lines are indented)."""
        stamp = time.strftime("%H:%M:%S")
        lines = text.rstrip("\n").split("\n")
        body = "\n".join([f"{stamp}  {lines[0]}"] + [f"          {ln}" for ln in lines[1:]])
        _append(self.summary, body)

    # ------------------------------------------------------------------ specimen logs
    def reset_logs(self, names):
        """Replaces the specimen tabs by empty ones for the given names; shows the summary."""
        while self.count() > 1:
            widget = self.widget(1)
            self.removeTab(1)
            widget.deleteLater()
        self.logs = {}
        fixed = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        for name in names:
            edit = QPlainTextEdit()
            edit.setReadOnly(True)
            edit.setMaximumBlockCount(MAX_LOG_LINES)
            edit.setLineWrapMode(QPlainTextEdit.NoWrap)
            edit.setFont(fixed)
            edit.setPlaceholderText(f"OOFEM output of {name}")
            self.logs[name] = edit
            self.addTab(edit, name)
        self.setCurrentIndex(0)

    def append_log(self, name, text):
        """Appends OOFEM output to the tab of a specimen."""
        if name in self.logs:
            _append(self.logs[name], text)

    def set_log_status(self, name, symbol):
        """Shows a status symbol (e.g. ▶, ✔, ✖) in the title of a specimen tab."""
        if name in self.logs:
            self.setTabText(self.indexOf(self.logs[name]), f"{symbol} {name}")
