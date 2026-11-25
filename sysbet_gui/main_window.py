"""Main window of the SysbetV6 desktop application.

Layout:
  left   specimen table (name and full dimensions a, b, L in mm), VTK switch, Run/Stop,
         progress panels of the running analyses, experimental data list
  right  strain-time chart above the log panel (run summary + OOFEM output per specimen)

The window only collects the user input into a sysbet.model.Study; generating the inputs,
running OOFEM and reading results is done by the sysbet package (through RunController).
"""
import time
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow,
                               QMessageBox, QPushButton, QScrollArea,
                               QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from sysbet.expdata import load_csv
from sysbet.model import Specimen, Study
from sysbet.progress import format_duration
from sysbet.results import write_csv
from sysbet.settings import Settings

from .about import show_about
from .appinfo import APP_NAME, COPYRIGHT
from .help_window import HelpWindow
from .log_panel import LogPanel
from .plot_widget import PALETTE, StrainPlot
from .progress_widget import STATUS, SpecimenProgress
from .run_controller import RunController

SPEC_COLUMNS = ["", "Name", "a [mm]", "b [mm]", "L [mm]"]
EXP_COLUMNS = ["", "Series", "File", "Specimen"]
NOT_ASSIGNED = "—"


class SettingsDialog(QDialog):
    """Paths to the OOFEM executable and to the directory for the analysis runs."""

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.oofem = QLineEdit(settings.oofem_exe)
        self.oofem.setPlaceholderText("empty: $OOFEM_EXE or oofem on PATH")
        self.workdir = QLineEdit(settings.workdir)
        form = QFormLayout(self)
        form.addRow("OOFEM executable:", self._with_browse(self.oofem, self._browse_oofem))
        form.addRow("", QLabel("<small>OOFEM must be built with USE_DSS=ON "
                               "(the analysis uses the DSS solver).</small>"))
        form.addRow("Run directory:", self._with_browse(self.workdir, self._browse_workdir))
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.resize(560, self.sizeHint().height())

    @staticmethod
    def _with_browse(edit, slot):
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(edit)
        b = QPushButton("Browse…")
        b.clicked.connect(slot)
        lay.addWidget(b)
        return w

    def _browse_oofem(self):
        path, _ = QFileDialog.getOpenFileName(self, "OOFEM executable", self.oofem.text())
        if path:
            self.oofem.setText(path)

    def _browse_workdir(self):
        path = QFileDialog.getExistingDirectory(self, "Run directory", self.workdir.text())
        if path:
            self.workdir.setText(path)

    def result_settings(self):
        return Settings(oofem_exe=self.oofem.text().strip(), workdir=self.workdir.text().strip())


class MainWindow(QMainWindow):
    """Main application window."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} – hygro-mechanical analysis of concrete prisms")
        self.settings = Settings.load()
        self.study = Study()
        self.study_path = None
        self.colors = {}          # specimen name -> colour (kept while the specimen exists)
        self.histories = {}       # specimen name -> final StrainHistory
        self.progress = {}        # specimen name -> SpecimenProgress
        self.exp_series = []      # loaded ExperimentalSeries, in table order
        self.last_snapshot = {}   # specimen name -> last progress Snapshot of the run
        self.run_started = None   # time.monotonic() at the start of the run
        self.help_window = None   # created on first use, then reused

        self.controller = RunController(self)
        self.controller.updated.connect(self._on_updated)
        self.controller.finished.connect(self._on_finished)
        self.controller.output.connect(self._on_output)
        self.controller.all_finished.connect(self._on_all_finished)

        self._build_ui()
        self._build_menu()
        self._load_study_into_ui(self.study)

    # ================================================================== UI construction
    def _build_ui(self):
        # --- specimens
        self.spec_table = QTableWidget(0, len(SPEC_COLUMNS))
        self.spec_table.setHorizontalHeaderLabels(SPEC_COLUMNS)
        self.spec_table.verticalHeader().setVisible(False)
        self.spec_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        hdr = self.spec_table.horizontalHeader()
        hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        for c in (0, 2, 3, 4):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.spec_table.itemChanged.connect(self._on_spec_changed)
        add = QPushButton("Add")
        add.clicked.connect(self._add_specimen)
        remove = QPushButton("Remove")
        remove.clicked.connect(self._remove_specimen)
        self.vtk = QCheckBox("Write VTK output (for ParaView)")
        self.vtk.setToolTip("Adds the vtkxml export module to the transport and "
                            "mechanical inputs; slower and uses more disk space.")
        spec_box = QGroupBox("Specimens (full prism a × b × L, L = height)")
        lay = QVBoxLayout(spec_box)
        lay.addWidget(self.spec_table)
        row = QHBoxLayout()
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch()
        lay.addLayout(row)
        lay.addWidget(self.vtk)
        self.spec_buttons = (add, remove)

        # --- run
        self.run_btn = QPushButton("Run analysis")
        self.run_btn.setDefault(True)
        self.run_btn.clicked.connect(self.run)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.controller.stop)
        run_row = QHBoxLayout()
        run_row.addWidget(self.run_btn, 1)
        run_row.addWidget(self.stop_btn)

        # --- progress panels (one per running specimen)
        self.progress_box = QGroupBox("Progress (reported by OOFEM)")
        self.progress_layout = QVBoxLayout(self.progress_box)
        self.progress_layout.addStretch()

        # --- experimental data
        self.exp_table = QTableWidget(0, len(EXP_COLUMNS))
        self.exp_table.setHorizontalHeaderLabels(EXP_COLUMNS)
        self.exp_table.verticalHeader().setVisible(False)
        self.exp_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.exp_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hdr = self.exp_table.horizontalHeader()
        hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        for c in (0, 2, 3):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.exp_table.itemChanged.connect(lambda _: self._update_experiments_plot())
        add_csv = QPushButton("Add CSV…")
        add_csv.clicked.connect(self._add_csv_dialog)
        rm_csv = QPushButton("Remove")
        rm_csv.clicked.connect(self._remove_csv)
        exp_box = QGroupBox("Experimental data (CSV: time [d], strain [–], …)")
        lay = QVBoxLayout(exp_box)
        lay.addWidget(self.exp_table)
        row = QHBoxLayout()
        row.addWidget(add_csv)
        row.addWidget(rm_csv)
        row.addStretch()
        lay.addLayout(row)

        left = QWidget()
        left_lay = QVBoxLayout(left)
        left_lay.addWidget(spec_box, 2)
        left_lay.addLayout(run_row)
        left_lay.addWidget(self.progress_box, 3)
        left_lay.addWidget(exp_box, 2)
        scroll = QScrollArea()
        scroll.setWidget(left)
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(540)

        # --- right side: chart and log panel (summary tab + OOFEM output per specimen)
        self.plot = StrainPlot()
        self.logs = LogPanel()
        right = QSplitter(Qt.Vertical)
        right.addWidget(self.plot)
        right.addWidget(self.logs)
        right.setSizes([600, 160])

        main = QSplitter(Qt.Horizontal)
        main.addWidget(scroll)
        main.addWidget(right)
        main.setSizes([580, 820])
        self.setCentralWidget(main)
        self.statusBar().showMessage("Ready")
        # bottom line: copyright (permanent, right side; messages appear on the left)
        copyright_label = QLabel(COPYRIGHT)
        copyright_label.setStyleSheet("color: palette(placeholder-text); padding: 0 6px;")
        self.statusBar().addPermanentWidget(copyright_label)
        self.resize(1400, 860)

    def _build_menu(self):
        def action(menu, text, slot, shortcut=None):
            a = QAction(text, self)
            a.triggered.connect(slot)
            if shortcut:
                a.setShortcut(shortcut)
            menu.addAction(a)
            return a

        m = self.menuBar().addMenu("&File")
        action(m, "&New study", self.new_study, QKeySequence.New)
        action(m, "&Open study…", self.open_study, QKeySequence.Open)
        action(m, "&Save study", self.save_study, QKeySequence.Save)
        action(m, "Save study &as…", self.save_study_as, QKeySequence.SaveAs)
        m.addSeparator()
        action(m, "Add experimental &CSV…", self._add_csv_dialog)
        action(m, "Export &chart…", self.export_chart)
        action(m, "Export &results (CSV)…", self.export_results)
        m.addSeparator()
        action(m, "Se&ttings…", self.edit_settings)
        m.addSeparator()
        action(m, "&Quit", self.close, QKeySequence.Quit)

        m = self.menuBar().addMenu("&Help")
        action(m, "&User guide", self.show_help, QKeySequence.HelpContents)
        m.addSeparator()
        action(m, f"&About {APP_NAME}", self.show_about)

    # ================================================================== specimens
    def _color_for(self, name):
        """Colour of a specimen: first palette slot not used by another specimen."""
        if name not in self.colors:
            used = set(self.colors.values())
            free = [c for c in PALETTE if c not in used]
            self.colors[name] = free[0] if free else PALETTE[len(self.colors) % len(PALETTE)]
        return self.colors[name]

    def _set_spec_row(self, row, spec):
        self.spec_table.blockSignals(True)
        check = QTableWidgetItem()
        check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
        check.setCheckState(Qt.Checked if spec.enabled else Qt.Unchecked)
        check.setToolTip("Include in the analysis")
        self.spec_table.setItem(row, 0, check)
        name = QTableWidgetItem(spec.name)
        self.spec_table.setItem(row, 1, name)
        for col, value in zip((2, 3, 4), (spec.a, spec.b, spec.L)):
            item = QTableWidgetItem(f"{value * 1000:g}")
            item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.spec_table.setItem(row, col, item)
        self._paint_spec_row(row)
        self.spec_table.blockSignals(False)

    def _paint_spec_row(self, row):
        item = self.spec_table.item(row, 1)
        if item:
            item.setData(Qt.DecorationRole, QColor(self._color_for(item.text().strip())))

    def _on_spec_changed(self, item):
        if item.column() == 1:
            self.spec_table.blockSignals(True)
            self._paint_spec_row(item.row())
            self.spec_table.blockSignals(False)
            self._refresh_exp_specimen_choices()

    def _add_specimen(self):
        names = {s.name for s in self._specimens_from_table(validate=False)}
        n = 1
        while f"specimen {n}" in names:
            n += 1
        row = self.spec_table.rowCount()
        self.spec_table.insertRow(row)
        self._set_spec_row(row, Specimen(f"specimen {n}", 0.1, 0.1, 0.4))
        self._refresh_exp_specimen_choices()

    def _remove_specimen(self):
        rows = sorted({i.row() for i in self.spec_table.selectedIndexes()}, reverse=True)
        for row in rows:
            item = self.spec_table.item(row, 1)
            if item:
                self.colors.pop(item.text().strip(), None)
            self.spec_table.removeRow(row)
        self._refresh_exp_specimen_choices()

    def _specimens_from_table(self, validate=True):
        """Reads the specimen table; with validate=True raises ValueError on bad input."""
        specs = []
        for row in range(self.spec_table.rowCount()):
            def text(col):
                item = self.spec_table.item(row, col)
                return item.text().strip() if item else ""
            name = text(1)
            try:
                a, b, L = (float(text(c).replace(",", ".")) / 1000 for c in (2, 3, 4))
            except ValueError:
                if validate:
                    raise ValueError(f"row {row + 1}: the dimensions must be numbers in mm")
                continue
            enabled = self.spec_table.item(row, 0).checkState() == Qt.Checked
            specs.append(Specimen(name, a, b, L, enabled))
        if validate:
            if not specs or not any(s.enabled for s in specs):
                raise ValueError("no specimen selected for the analysis")
            for s in specs:
                if not s.name:
                    raise ValueError("every specimen needs a name")
                if min(s.a, s.b, s.L) <= 0:
                    raise ValueError(f"{s.name}: the dimensions must be positive")
            dirs = [s.dirname for s in specs]
            if len(set(dirs)) != len(dirs):
                raise ValueError("specimen names must be unique")
        return specs

    # ================================================================== experimental data
    def _add_csv_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Experimental data", str(Path.home()),
            "CSV / text files (*.csv *.txt *.dat);;All files (*)")
        for p in paths:
            self.add_csv(p)

    def add_csv(self, path, links=None):
        """Loads a CSV file and adds its series to the table and the chart."""
        try:
            series = load_csv(path)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Experimental data", f"Cannot read {path}:\n{e}")
            return
        links = self.study.experiment_links if links is None else links
        names = [s.name for s in self._specimens_from_table(validate=False)]
        self.exp_table.blockSignals(True)
        for s in series:
            row = self.exp_table.rowCount()
            self.exp_table.insertRow(row)
            vis = QTableWidgetItem()
            vis.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            vis.setCheckState(Qt.Checked)
            vis.setToolTip("Show in the chart")
            self.exp_table.setItem(row, 0, vis)
            self.exp_table.setItem(row, 1, QTableWidgetItem(f"{s.label}  ({len(s.t)} points)"))
            file_item = QTableWidgetItem(Path(s.source).name)
            file_item.setToolTip(s.source)
            self.exp_table.setItem(row, 2, file_item)
            combo = QComboBox()
            combo.setToolTip("Specimen the data belong to (drawn in its colour)")
            self.exp_table.setCellWidget(row, 3, combo)
            self.exp_series.append(s)
            linked = links.get(self._link_key(s)) or self._guess_specimen(s.label, names)
            self._fill_combo(combo, names, linked)
            combo.currentIndexChanged.connect(lambda _: self._update_experiments_plot())
        self.exp_table.blockSignals(False)
        self._update_experiments_plot()

    @staticmethod
    def _link_key(series):
        return f"{series.source}::{series.label}"

    @staticmethod
    def _guess_specimen(label, names):
        """Specimen whose name (or its first word, e.g. 'small') appears in the label."""
        low = label.lower()
        for name in names:
            words = name.lower().split()
            if name.lower() in low or (words and words[0] in low):
                return name
        return None

    @staticmethod
    def _fill_combo(combo, names, current):
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(NOT_ASSIGNED)
        combo.addItems(names)
        combo.setCurrentIndex(names.index(current) + 1 if current in names else 0)
        combo.blockSignals(False)

    def _refresh_exp_specimen_choices(self):
        names = [s.name for s in self._specimens_from_table(validate=False)]
        for row in range(self.exp_table.rowCount()):
            combo = self.exp_table.cellWidget(row, 3)
            self._fill_combo(combo, names, combo.currentText())
        self._update_experiments_plot()

    def _remove_csv(self):
        rows = sorted({i.row() for i in self.exp_table.selectedIndexes()}, reverse=True)
        for row in rows:
            self.exp_table.removeRow(row)
            del self.exp_series[row]
        self._update_experiments_plot()

    def _experiment_links(self):
        links = {}
        for row, s in enumerate(self.exp_series):
            name = self.exp_table.cellWidget(row, 3).currentText()
            if name != NOT_ASSIGNED:
                links[self._link_key(s)] = name
        return links

    def _update_experiments_plot(self):
        visible = []
        for row, s in enumerate(self.exp_series):
            if self.exp_table.item(row, 0).checkState() != Qt.Checked:
                continue
            name = self.exp_table.cellWidget(row, 3).currentText()
            color = self.colors.get(name) if name != NOT_ASSIGNED else None
            visible.append((s.label, color, s.t, s.strain))
        self.plot.set_experiments(visible)
        self.plot.redraw()

    # ================================================================== study
    def _study_from_ui(self):
        """Builds the Study from the widgets (raises ValueError on invalid input)."""
        study = Study(specimens=self._specimens_from_table(),
                      vtk=self.vtk.isChecked(),
                      tm_overrides=self.study.tm_overrides,
                      sm_overrides=self.study.sm_overrides,
                      experiments=list(dict.fromkeys(s.source for s in self.exp_series)),
                      experiment_links=self._experiment_links())
        return study

    def _load_study_into_ui(self, study):
        self.study = study
        self.colors.clear()
        self.histories.clear()
        self.plot.clear_simulations()
        self._clear_progress()
        self.spec_table.setRowCount(0)
        for spec in study.specimens:
            row = self.spec_table.rowCount()
            self.spec_table.insertRow(row)
            self._set_spec_row(row, spec)
        self.vtk.setChecked(study.vtk)
        self.exp_table.setRowCount(0)
        self.exp_series.clear()
        for path in study.experiments:
            self.add_csv(path, study.experiment_links)
        self._update_experiments_plot()
        title = Path(self.study_path).name if self.study_path else "new study"
        self.setWindowTitle(f"{APP_NAME} – {title}")

    def new_study(self):
        if self._busy():
            return
        self.study_path = None
        self._load_study_into_ui(Study())

    def open_study(self):
        if self._busy():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open study", "", "Study (*.json)")
        if not path:
            return
        try:
            study = Study.load(path)
        except (OSError, ValueError, TypeError) as e:
            QMessageBox.warning(self, "Open study", f"Cannot read {path}:\n{e}")
            return
        self.study_path = path
        self._load_study_into_ui(study)

    def save_study(self):
        if not self.study_path:
            return self.save_study_as()
        try:
            study = self._study_from_ui()
            study.save(self.study_path)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Save study", str(e))
            return
        self.study = study
        self.statusBar().showMessage(f"Study saved to {self.study_path}", 5000)

    def save_study_as(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save study", "study.json",
                                              "Study (*.json)")
        if path:
            self.study_path = path
            self.save_study()
            self.setWindowTitle(f"{APP_NAME} – {Path(path).name}")

    def export_chart(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export chart", "strain.png",
                                              "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            self.plot.save(path)

    def export_results(self):
        if not self.histories:
            QMessageBox.information(self, "Export results", "No finished results yet.")
            return
        folder = QFileDialog.getExistingDirectory(self, "Export results to")
        if not folder:
            return
        for name, h in self.histories.items():
            spec = Specimen(name, 1, 1, 1)
            write_csv(Path(folder) / f"strain_{spec.dirname}.csv", h)
        self.statusBar().showMessage(f"{len(self.histories)} result file(s) written to "
                                     f"{folder}", 5000)

    def show_help(self, anchor=None):
        """Opens the user guide in its own window (optionally at a section anchor)."""
        if self.help_window is None:
            self.help_window = HelpWindow(self)
        self.help_window.show_section(anchor)

    def show_about(self):
        show_about(self, self.settings.resolve_oofem())

    def edit_settings(self):
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec() == QDialog.Accepted:
            self.settings = dlg.result_settings()
            try:
                self.settings.save()
            except OSError as e:
                QMessageBox.warning(self, "Settings", f"Cannot save the settings:\n{e}")

    # ================================================================== running
    def _busy(self):
        if self.controller.is_running():
            QMessageBox.information(self, "Analysis running",
                                    "Stop the running analysis first.")
            return True
        return False

    def _clear_progress(self):
        for w in self.progress.values():
            w.deleteLater()
        self.progress.clear()

    def run(self):
        """Starts the analysis of all checked specimens."""
        try:
            study = self._study_from_ui()
        except ValueError as e:
            QMessageBox.warning(self, "Run analysis", str(e))
            return
        exe = self.settings.resolve_oofem()
        if not exe:
            QMessageBox.information(self, "Run analysis",
                                    "The OOFEM executable was not found. Please set it.")
            self.edit_settings()
            exe = self.settings.resolve_oofem()
            if not exe:
                return
        self.study = study
        self.histories.clear()
        self.plot.clear_simulations()
        self._clear_progress()
        for spec in study.enabled_specimens():
            w = SpecimenProgress(spec.name, self._color_for(spec.name))
            self.progress[spec.name] = w
            self.progress_layout.insertWidget(self.progress_layout.count() - 1, w)
            # empty curve now, so the legend keeps the order of the specimen table
            self.plot.set_simulation(spec.name, self._color_for(spec.name), [], [], final=False)
        self.plot.redraw()
        names = [s.name for s in study.enabled_specimens()]
        self.logs.reset_logs(names)
        self.last_snapshot = {}
        self.run_started = time.monotonic()
        self.logs.add_summary(
            f"Run started: {len(names)} specimen(s), {study.nsteps()} time steps, "
            f"VTK output {'on' if study.vtk else 'off'}\n"
            f"OOFEM: {exe}\nRun directory: {self.settings.workdir}\n" +
            "\n".join(f"  {s.name}: {s.a * 1e3:g} x {s.b * 1e3:g} x {s.L * 1e3:g} mm"
                      for s in study.enabled_specimens()))
        self._set_running(True)
        self.statusBar().showMessage(f"Running {len(study.enabled_specimens())} "
                                     f"analyses in {self.settings.workdir}")
        self.controller.start(study, self.settings.workdir, exe)

    def _set_running(self, running):
        self.run_btn.setEnabled(not running)
        self.stop_btn.setEnabled(running)
        self.spec_table.setEnabled(not running)
        self.vtk.setEnabled(not running)
        for b in self.spec_buttons:
            b.setEnabled(not running)

    def _on_updated(self, name, snap):
        self.progress[name].update_snapshot(snap)
        self.last_snapshot[name] = snap
        self.logs.set_log_status(name, STATUS.get(snap.status, ("?",))[0])
        if snap.times and name not in self.histories:
            self.plot.set_simulation(name, self._color_for(name), snap.times,
                                     [float("nan") if s is None else s for s in snap.strain],
                                     final=False)
            self.plot.redraw()

    def _on_finished(self, name, history, error):
        if history is not None:
            self.histories[name] = history
            self.plot.set_simulation(name, self._color_for(name), history.t, history.strain,
                                     final=True)
            self.plot.redraw()
            snap = self.last_snapshot.get(name)
            took = f" in {format_duration(snap.elapsed)}" if snap and snap.elapsed else ""
            self.logs.add_summary(
                f"{name}: finished{took}, {len(history.t)} steps, final strain "
                f"{history.strain[-1]:.4e} at t = {history.t[-1]:g} d")
        else:
            self.progress[name].set_error(error)
            snap = self.last_snapshot.get(name)
            at = f" (at step {snap.step} / {snap.nsteps})" if snap and snap.step else ""
            self.logs.add_summary(f"{name}: {error}{at}")

    def _on_all_finished(self):
        self._set_running(False)
        done = len(self.histories)
        message = f"{done} of {len(self.progress)} analyses succeeded"
        self.statusBar().showMessage(f"Finished: {message}")
        self.logs.add_summary(f"Run finished: {message}, total time "
                              f"{format_duration(time.monotonic() - self.run_started)}")

    def _on_output(self, name, text):
        self.logs.append_log(name, text)

    def closeEvent(self, event):
        if self.controller.is_running():
            answer = QMessageBox.question(self, "Quit", "The analysis is running. Stop it "
                                          "and quit?")
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            self.controller.stop()
            self.controller.wait_for_stop()
        event.accept()
