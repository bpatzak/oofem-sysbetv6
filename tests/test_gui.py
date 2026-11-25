"""Smoke tests of the GUI on the Qt offscreen platform (skipped without PySide6).

The full GUI run with OOFEM is not part of the unit tests (it needs an OOFEM build with
the DSS solver and takes about a minute); it is described in the README.
"""
import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app):
    from sysbet_gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.close()


def test_default_study_in_table(window):
    study = window._study_from_ui()
    assert [s.size for s in study.specimens] == [[0.1, 0.1, 0.4], [0.15, 0.15, 0.7]]
    assert study.vtk is False


def test_experimental_csv_assignment_and_save(window, tmp_path):
    csv = tmp_path / "exp.csv"
    csv.write_text("time;small;large\n1;-0,0001;-0,00005\n2;-0,0002;-0,0001\n")
    window.add_csv(str(csv))
    assert window.exp_table.rowCount() == 2
    # series named after the first word of a specimen name are assigned to it
    assert window.exp_table.cellWidget(0, 3).currentText() == "small 100x100x400"
    assert window.exp_table.cellWidget(1, 3).currentText() == "large 150x150x700"
    window.vtk.setChecked(True)
    study = window._study_from_ui()
    assert study.experiments == [str(csv)] and study.vtk is True
    assert study.experiment_links[f"{csv}::large"] == "large 150x150x700"


def test_invalid_dimensions_rejected(window):
    window.spec_table.item(0, 2).setText("abc")
    with pytest.raises(ValueError, match="numbers"):
        window._study_from_ui()


def test_progress_panel_shows_snapshot(app):
    from sysbet.monitor import Snapshot
    from sysbet_gui.progress_widget import SpecimenProgress
    w = SpecimenProgress("small", "#257de0")
    w.update_snapshot(Snapshot(status="running", step=7, nsteps=35, time=1.0,
                               solver_status="converged", iters=3, elapsed=12.0))
    assert w.bar.text().startswith("step 7 / 35")
    assert "running" in w.status.text() and "3 iterations" in w.solver.text()


def test_log_panel_summary_first_and_specimen_tabs(app):
    from sysbet_gui.log_panel import LogPanel
    panel = LogPanel()
    panel.reset_logs(["small", "large"])
    panel.setCurrentIndex(2)
    panel.reset_logs(["small", "large"])          # a new run replaces the tabs
    assert [panel.tabText(i) for i in range(panel.count())] == ["Summary", "small", "large"]
    assert panel.currentIndex() == 0              # the summary is shown by default
    panel.append_log("large", "Solving [step number 1, time 1e-2]\n")
    panel.set_log_status("large", "▶")
    panel.add_summary("Run started\n  small: 100 x 100 x 400 mm")
    assert panel.tabText(2) == "▶ large"
    assert panel.logs["large"].toPlainText() == "Solving [step number 1, time 1e-2]"
    lines = panel.summary.toPlainText().splitlines()
    assert lines[0].endswith("Run started") and lines[1].strip() == "small: 100 x 100 x 400 mm"


def test_help_window_is_reused_and_navigates(window, app):
    from PySide6.QtCore import QUrl
    window.show_help()
    helpwin = window.help_window
    assert "user guide" in helpwin.browser.toPlainText()
    helpwin._on_link(QUrl("#exp"))
    assert helpwin.browser.verticalScrollBar().value() > 0
    window.show_help()
    assert window.help_window is helpwin
    helpwin.close()


def test_about_box_content(window, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    shown = {}
    monkeypatch.setattr(QMessageBox, "about",
                        lambda parent, title, text: shown.update(title=title, text=text))
    window.show_about()
    assert shown["title"] == "About SysbetV6"
    assert "0.1.0" in shown["text"] and "Department of Mechanics" in shown["text"]
