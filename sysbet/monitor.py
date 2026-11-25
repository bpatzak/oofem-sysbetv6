"""Live monitoring of one specimen analysis, based on the progress reported by OOFEM.

OOFEM's ``progress`` export module in the mechanical input writes
``Prism-sm.out.progress.jsonl`` (protocol oofem-progress, see sysbet.progress): a header,
one ``iter`` record per nonlinear solver iteration and one ``step`` record per solution
step, with the displacement u_z of the axis-top node as the only channel.
:class:`SpecimenMonitor` turns these records into what the user interface shows:
progress of the analysis, solver state and the strain history computed so far.

Two details of the staggered analysis matter here:

* the time steps are defined by the transport problem (timeDefinedByProb 1), so the
  ``nsteps``/``final_time`` in the header (written by the mechanical problem) are not the
  real ones; the number of steps is taken from the transport configuration instead
  (len(times)),
* the progress modules of the sub-problems of a StaggeredProblem currently do not write
  the final ``end`` record, so the end of the run is taken from the exit code of the
  OOFEM process (see :meth:`SpecimenMonitor.set_exit_code`).
"""
import re
from dataclasses import dataclass, field

from .progress import ProgressReader, RunState

#: Line printed by OOFEM at the beginning of every solution step (fallback progress source).
SOLVING_RE = re.compile(r"Solving \[step number\s+(\d+)(?:\.\d+)?, time\s*=?\s*([-+\d.eE]+)")


def parse_solving_line(line):
    """Returns (step, time) from an OOFEM 'Solving [step number N, time t]' line, or None."""
    m = SOLVING_RE.search(line)
    return (int(m.group(1)), float(m.group(2))) if m else None


@dataclass
class Snapshot:
    """State of one specimen analysis at one moment, as shown by the user interface."""
    status: str = "waiting"   # waiting, running, finished, failed, crashed, unknown
    step: int = 0             # last finished solution step (0 = none yet)
    nsteps: int = 0           # total number of steps (from the transport time list)
    time: float = None        # time of the last finished step [days]
    solver_status: str = None  # converged / diverged_its / diverged_tol / failed
    iters: int = None         # iterations of the last step
    attempts: int = None      # restarts of the last step
    elapsed: float = None     # wall time [s]
    times: list = field(default_factory=list)    # finished step times [days]
    u: list = field(default_factory=list)        # axis node displacement u_z [m]
    strain: list = field(default_factory=list)   # u_z / (L/2) [-]
    iterations: list = field(default_factory=list)  # iter records of the current step

    @property
    def fraction(self):
        """Fraction of the analysis done, 0..1."""
        if self.status == "finished":
            return 1.0
        return min(1.0, self.step / self.nsteps) if self.nsteps else 0.0


class SpecimenMonitor:
    """Follows the progress file of one specimen run.

    progress_path  path of Prism-sm.out.progress.jsonl in the run directory
    nsteps         number of solution steps (len(times) of the transport configuration)
    half_height    L/2 in m; u_z of the axis-top node divided by it is the strain
    """

    def __init__(self, progress_path, nsteps, half_height):
        self.reader = ProgressReader(str(progress_path))
        self.state = RunState()
        self.nsteps = nsteps
        self.half_height = half_height
        self.exit_code = None
        self.fallback_step = None   # (step, time) parsed from OOFEM stdout, if any

    def poll(self):
        """Reads new records from the file; returns True if anything changed."""
        records = self.reader.poll()
        self.state.apply_all(records)
        return bool(records)

    def set_exit_code(self, code):
        """Records the exit code of the OOFEM process (0 = finished, other = failed)."""
        self.exit_code = code

    def feed_stdout(self, line):
        """Uses the OOFEM console output as a progress source when no progress file exists."""
        parsed = parse_solving_line(line)
        if parsed:
            self.fallback_step = parsed

    def snapshot(self):
        """Returns the current :class:`Snapshot`."""
        st = self.state
        snap = Snapshot(nsteps=self.nsteps)
        if st.header is not None:
            snap.times = [t for t in st.series.get("time", [])]
            channel = st.channels[0]["id"] if st.channels else None
            snap.u = list(st.series.get(channel, [])) if channel else []
            snap.strain = [None if u is None else u / self.half_height for u in snap.u]
            snap.step = st.nsteps_done()
            last = st.last_step or {}
            snap.time = last.get("time")
            solver = last.get("solver") or {}
            snap.solver_status = solver.get("status")
            snap.iters = solver.get("iters")
            snap.attempts = solver.get("attempts")
            snap.elapsed = st.elapsed()
            if st.last_iter_key is not None:
                snap.iterations = list(st.iterations[st.last_iter_key])
            snap.status = st.status()
        elif self.fallback_step is not None:
            # no progress file: the step being solved is known from stdout, so the
            # previous one is finished
            snap.step = self.fallback_step[0] - 1
            snap.status = "running"
        if self.exit_code is not None:
            snap.status = "finished" if self.exit_code == 0 else "failed"
        elif snap.status == "finished" and snap.step < self.nsteps:
            snap.status = "running"   # 'end' of a sub-problem before the last step
        return snap
