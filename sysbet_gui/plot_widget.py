"""Strain-time chart: computed curves of the specimens and experimental data.

Encoding:
* one colour per specimen (fixed categorical palette slot, kept for the specimen's
  lifetime, so removing a specimen does not repaint the others),
* computed curves are 2 px lines; a curve still being computed is dashed,
* experimental series are hollow markers in the colour of the specimen they are assigned
  to, or neutral grey when not assigned,
* single y axis (strain [-]), time on a log axis by default (0.01 to 36500 days).
Hovering shows the nearest data point.
"""
import contextlib

import numpy as np
from matplotlib.backend_tools import Cursors
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QVBoxLayout, QWidget

#: Categorical palette (validated reference palette, light mode), used in this order.
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600",
           "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
NEUTRAL = "#666666"
TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e5e5e5"
HOVER_RADIUS_PX = 10


# Cursor handling.  An explicitly set Qt cursor is rendered by Qt from the cursor theme;
# on some platforms (e.g. Wayland in WSLg with display scaling) it is then drawn much
# larger than the system cursor.  Matplotlib sets the arrow cursor explicitly after every
# slow redraw (via a temporary "wait" cursor), so after an analysis finished the cursor
# over the chart became big.  The canvas below therefore *unsets* its cursor for the
# normal pointer (the system cursor is inherited) and the toolbar skips the wait cursor
# (redraws of this chart are short).  Zoom/pan modes still set their own cursors.

class Canvas(FigureCanvasQTAgg):
    """Qt canvas that inherits the system cursor instead of setting the arrow itself."""

    def set_cursor(self, cursor):
        if cursor == Cursors.POINTER:
            self.unsetCursor()
        else:
            super().set_cursor(cursor)


class Toolbar(NavigationToolbar2QT):
    """Navigation toolbar without the temporary wait cursor during redraws."""

    @contextlib.contextmanager
    def _wait_cursor_for_draw_cm(self):
        yield


class StrainPlot(QWidget):
    """Matplotlib chart embedded in Qt, with toolbar and log/linear time axis switch."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.figure = Figure(figsize=(7, 5), layout="constrained")
        self.canvas = Canvas(self.figure)
        self.ax = self.figure.add_subplot()
        self.toolbar = Toolbar(self.canvas, self)
        self.logx = QCheckBox("Logarithmic time axis")
        self.logx.setChecked(True)
        self.logx.toggled.connect(self.redraw)

        top = QHBoxLayout()
        top.addWidget(self.toolbar)
        top.addStretch()
        top.addWidget(self.logx)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(top)
        layout.addWidget(self.canvas)

        self.simulations = {}   # specimen name -> (color, t, strain, final)
        self.experiments = []   # (label, color, t, strain)
        self._points = []       # (artist label, t array, strain array) for hover
        self._hover = None
        self.canvas.mpl_connect("motion_notify_event", self._on_motion)
        self.redraw()

    # ------------------------------------------------------------------ data
    def set_simulation(self, name, color, t, strain, final):
        """Sets the computed curve of a specimen (final=False: still being computed)."""
        self.simulations[name] = (color, np.asarray(t, float), np.asarray(strain, float), final)

    def clear_simulations(self):
        self.simulations.clear()

    def set_experiments(self, series):
        """series: list of (label, color or None, t, strain) of the visible experimental data."""
        self.experiments = [(lab, col or NEUTRAL, np.asarray(t, float), np.asarray(s, float))
                            for lab, col, t, s in series]

    # ------------------------------------------------------------------ drawing
    def redraw(self):
        ax = self.ax
        ax.clear()
        self._hover = None
        self._points = []
        for name, (color, t, strain, final) in self.simulations.items():
            if len(t) == 0:
                continue
            label = name if final else f"{name} (running)"
            ax.plot(t, strain, color=color, lw=2, ls="-" if final else "--", label=label)
            self._points.append((name, t, strain))
        for label, color, t, strain in self.experiments:
            ax.plot(t, strain, ls="none", marker="o", ms=6, mfc="white", mec=color, mew=1.5,
                    label=label)
            self._points.append((label, t, strain))

        ax.set_xscale("log" if self.logx.isChecked() else "linear")
        ax.set_xlabel("Time [days]", color=TEXT)
        ax.set_ylabel("Strain [–]", color=TEXT)
        ax.ticklabel_format(axis="y", style="sci", scilimits=(-3, 3))
        ax.grid(True, which="major", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(TEXT_SECONDARY)
        ax.tick_params(colors=TEXT_SECONDARY)
        if self._points:
            ax.legend(frameon=False, labelcolor=TEXT)
        else:
            ax.text(0.5, 0.5, "Run the analysis or add experimental data",
                    transform=ax.transAxes, ha="center", va="center", color=TEXT_SECONDARY)
        self.canvas.draw_idle()

    def save(self, path):
        """Exports the chart (format from the file extension, e.g. png, pdf, svg)."""
        self.figure.savefig(path, dpi=200)

    # ------------------------------------------------------------------ hover
    def _on_motion(self, event):
        if event.inaxes is not self.ax or not self._points:
            self._set_hover(None)
            return
        best = None
        for label, t, strain in self._points:
            ok = np.isfinite(t) & np.isfinite(strain)
            if self.logx.isChecked():
                ok &= t > 0
            if not ok.any():
                continue
            xy = self.ax.transData.transform(np.column_stack([t[ok], strain[ok]]))
            d = np.hypot(xy[:, 0] - event.x, xy[:, 1] - event.y)
            i = int(np.argmin(d))
            if d[i] <= HOVER_RADIUS_PX and (best is None or d[i] < best[0]):
                best = (d[i], label, t[ok][i], strain[ok][i])
        self._set_hover(best and best[1:])

    def _set_hover(self, point):
        if point is None and self._hover is None:
            return   # nothing shown, nothing to show: avoid redrawing on every mouse move
        if self._hover is not None:
            self._hover.remove()
            self._hover = None
        if point is not None:
            label, t, s = point
            self._hover = self.ax.annotate(
                f"{label}\nt = {t:g} d\nε = {s:.4e}", (t, s), xytext=(10, 10),
                textcoords="offset points", fontsize=9, color=TEXT,
                bbox=dict(boxstyle="round", fc="white", ec=GRID))
        self.canvas.draw_idle()
