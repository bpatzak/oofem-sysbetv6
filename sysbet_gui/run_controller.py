"""Running the specimen analyses from the GUI without blocking it.

Every specimen runs in its own OOFEM process (QProcess), all at the same time.  While a
process runs, a timer polls the progress file written by OOFEM's progress module (see
sysbet.monitor) and emits snapshots with the progress, the solver state and the strain
history computed so far.  When the process ends, the final results are read with
extractor.py (sysbet.runner.extract).
"""
from PySide6.QtCore import QObject, QProcess, QTimer, Signal

from sysbet import runner
from sysbet.monitor import SpecimenMonitor

POLL_MS = 500


class SpecimenRun(QObject):
    """Analysis of one specimen in a separate OOFEM process."""

    #: (specimen name, sysbet.monitor.Snapshot)
    updated = Signal(str, object)
    #: (specimen name, StrainHistory or None, error message or "")
    finished = Signal(str, object, str)
    #: (specimen name, text) - OOFEM console output
    output = Signal(str, str)

    def __init__(self, study, specimen, workdir, oofem_exe, parent=None):
        super().__init__(parent)
        self.study = study
        self.specimen = specimen
        self.workdir = workdir
        self.oofem_exe = oofem_exe
        self.stopped = False
        self.running = False
        self.rundir = None
        self.monitor = None
        self.log = None
        self._partial = ""
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._read_output)
        self.process.finished.connect(self._on_finished)
        self.process.errorOccurred.connect(self._on_error)
        self.timer = QTimer(self)
        self.timer.setInterval(POLL_MS)
        self.timer.timeout.connect(self._poll)

    def start(self):
        """Writes the inputs and starts OOFEM; errors are reported through ``finished``."""
        name = self.specimen.name
        try:
            self.rundir = runner.prepare(self.study, self.specimen, self.workdir)
        except (OSError, ValueError) as e:
            self.finished.emit(name, None, f"cannot prepare the inputs: {e}")
            return
        self.monitor = SpecimenMonitor(runner.progress_file(self.rundir),
                                       self.study.nsteps(), self.specimen.half_height)
        self.log = open(self.rundir / "oofem.log", "w")
        cmd = runner.oofem_command(self.oofem_exe)
        self.process.setWorkingDirectory(str(self.rundir))
        self.running = True
        self.process.start(cmd[0], cmd[1:])
        self.timer.start()
        self.updated.emit(name, self.monitor.snapshot())

    def stop(self):
        """Kills the OOFEM process (the run ends as 'stopped')."""
        if self.running:
            self.stopped = True
            self.process.kill()

    # ------------------------------------------------------------------ internals
    def _read_output(self):
        text = bytes(self.process.readAllStandardOutput()).decode(errors="replace")
        if self.log:
            self.log.write(text)
        # split into lines for the stdout progress fallback (a line may arrive in parts)
        text = self._partial + text
        *lines, self._partial = text.split("\n")
        for line in lines:
            self.monitor.feed_stdout(line)
        self.output.emit(self.specimen.name, text[:len(text) - len(self._partial)])

    def _poll(self):
        if self.monitor.poll():
            self.updated.emit(self.specimen.name, self.monitor.snapshot())

    def _on_error(self, error):
        # FailedToStart does not emit 'finished'
        if error == QProcess.FailedToStart:
            self.monitor.set_exit_code(-1)
            self.updated.emit(self.specimen.name, self.monitor.snapshot())
            self._finish(None, f"OOFEM could not be started ({self.oofem_exe}): "
                               f"{self.process.errorString()}")

    def _on_finished(self, exit_code, exit_status):
        self._read_output()
        self.monitor.poll()
        crashed = exit_status == QProcess.CrashExit
        self.monitor.set_exit_code(-1 if crashed else exit_code)
        snap = self.monitor.snapshot()
        if self.stopped:
            snap.status = "stopped"
        self.updated.emit(self.specimen.name, snap)
        if self.stopped:
            self._finish(None, "stopped by the user")
        elif crashed or exit_code != 0:
            self._finish(None, f"OOFEM failed (exit code {exit_code}){self._failure_hint()}, "
                               f"see {self.rundir / 'oofem.log'}")
        else:
            try:
                self._finish(runner.extract(self.rundir, self.specimen), "")
            except runner.AnalysisError as e:
                self._finish(None, str(e))

    def _failure_hint(self):
        """Explanation of a known failure cause found in the OOFEM log (or '')."""
        if self.log:
            self.log.flush()
        try:
            text = (self.rundir / "oofem.log").read_text(errors="replace")
        except OSError:
            return ""
        if "linear solver creation failed" in text:
            # lstype 4 / smtype 8 in the mechanical input select the DSS solver
            return ": this OOFEM build has no DSS solver (configure it with USE_DSS=ON)"
        return ""

    def _finish(self, history, error):
        if not self.running:
            return
        self.running = False
        self.timer.stop()
        if self.log:
            self.log.close()
            self.log = None
        self.finished.emit(self.specimen.name, history, error)


class RunController(QObject):
    """Starts and stops the runs of all enabled specimens of a study."""

    updated = Signal(str, object)
    finished = Signal(str, object, str)
    output = Signal(str, str)
    all_finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.runs = {}

    def is_running(self):
        return any(r.running for r in self.runs.values())

    def start(self, study, workdir, oofem_exe):
        """Starts all enabled specimens of the study at once."""
        self.runs = {}
        for spec in study.enabled_specimens():
            run = SpecimenRun(study, spec, workdir, oofem_exe, self)
            run.updated.connect(self.updated)
            run.output.connect(self.output)
            run.finished.connect(self._on_finished)
            self.runs[spec.name] = run
        for run in list(self.runs.values()):
            run.start()

    def stop(self):
        for run in self.runs.values():
            run.stop()

    def wait_for_stop(self, msecs=3000):
        """Waits until the killed processes are gone (used when closing the window)."""
        for run in self.runs.values():
            if run.process.state() != QProcess.NotRunning:
                run.process.waitForFinished(msecs)

    def _on_finished(self, name, history, error):
        self.finished.emit(name, history, error)
        if not self.is_running():
            self.all_finished.emit()
