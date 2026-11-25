"""Progress panel of one specimen analysis, showing what the OOFEM core reports.

Shown from a sysbet.monitor.Snapshot:
* progress bar "step k / N, t = ... d" (N = number of transport time steps),
* status (waiting, running, finished, failed, stopped, crashed) as an icon and a word,
* solver state of the last finished step: convergence, iterations, restarts,
* error norms of the last nonlinear solver iteration (force / displacement residual),
* elapsed wall time.
"""
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QProgressBar

from sysbet.progress import format_duration

#: status -> (symbol, text); the symbol keeps the state readable without colour
STATUS = {
    "waiting": ("○", "waiting for OOFEM"),
    "running": ("▶", "running"),
    "finished": ("✔", "finished"),
    "failed": ("✖", "failed"),
    "crashed": ("✖", "crashed"),
    "stopped": ("■", "stopped"),
    "unknown": ("?", "unknown"),
}


def _max_error(values):
    vals = [v for v in values or [] if v is not None]
    return max(vals) if vals else None


class SpecimenProgress(QFrame):
    """Progress of one specimen; ``color`` is the specimen colour in the chart."""

    def __init__(self, name, color, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        swatch = QLabel()
        swatch.setFixedSize(12, 12)
        swatch.setStyleSheet(f"background: {color}; border-radius: 2px;")
        self.title = QLabel(f"<b>{name}</b>")
        self.status = QLabel()
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(True)
        self.solver = QLabel()
        self.residuals = QLabel()
        self.residuals.setWordWrap(True)
        self.elapsed = QLabel()
        for lab in (self.solver, self.residuals, self.elapsed):
            lab.setStyleSheet("color: palette(placeholder-text);")

        grid = QGridLayout(self)
        grid.setContentsMargins(6, 4, 6, 4)
        grid.setVerticalSpacing(2)
        grid.addWidget(swatch, 0, 0)
        grid.addWidget(self.title, 0, 1)
        grid.addWidget(self.status, 0, 2)
        grid.addWidget(self.bar, 1, 0, 1, 3)
        grid.addWidget(self.solver, 2, 0, 1, 2)
        grid.addWidget(self.elapsed, 2, 2)
        grid.addWidget(self.residuals, 3, 0, 1, 3)
        grid.setColumnStretch(1, 1)
        self.set_error("")
        self.update_snapshot(None)

    def update_snapshot(self, snap):
        """Shows a sysbet.monitor.Snapshot (None = not started)."""
        if snap is None:
            self.status.setText("○ waiting")
            self.bar.setValue(0)
            self.bar.setFormat("not started")
            return
        symbol, text = STATUS.get(snap.status, ("?", snap.status))
        self.status.setText(f"{symbol} {text}")
        self.bar.setValue(int(round(1000 * snap.fraction)))
        if snap.time is not None:
            self.bar.setFormat(f"step {snap.step} / {snap.nsteps},  t = {snap.time:g} d")
        else:
            self.bar.setFormat(f"step {snap.step} / {snap.nsteps}")
        if snap.solver_status:
            restarts = f", {snap.attempts} restarts" if snap.attempts else ""
            self.solver.setText(f"last step: {snap.solver_status}, "
                                f"{snap.iters} iterations{restarts}")
        if snap.iterations:
            it = snap.iterations[-1]
            f_err, d_err = _max_error(it.get("force_err")), _max_error(it.get("disp_err"))
            # largest relative error norm over the DOF groups (u, v, w)
            parts = [f"iteration {it.get('iter')}:"]
            if f_err is not None:
                parts.append(f"force err. {f_err:.1e}")
            if d_err is not None:
                parts.append(f"displ. err. {d_err:.1e}")
            parts.append(f"(tol {it.get('rtolf', 0):g})")
            self.residuals.setText("  ".join(parts))
        self.elapsed.setText(f"elapsed {format_duration(snap.elapsed)}")

    def set_error(self, message):
        """Shows an error message (empty string hides it)."""
        self.setToolTip(message)
        if message:
            self.residuals.setText(message)
            self.residuals.setStyleSheet("color: #c62828;")
        else:
            self.residuals.setStyleSheet("color: palette(placeholder-text);")
