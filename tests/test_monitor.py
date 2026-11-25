"""Tests of the live progress monitor on a progress file recorded from a real OOFEM run
(100x100x400 mm prism, 35 time steps, uniform 8x8x10 mesh)."""
from pathlib import Path

import pytest

from sysbet.monitor import SpecimenMonitor, parse_solving_line

DATA = Path(__file__).parent / "data"
HALF_HEIGHT = 0.2   # L/2 of the 400 mm prism


def _write_partial(path, nlines, extra=b""):
    lines = (DATA / "prism_small.progress.jsonl").read_bytes().splitlines(keepends=True)
    path.write_bytes(b"".join(lines[:nlines]) + extra)


def test_waiting_without_file(tmp_path):
    mon = SpecimenMonitor(tmp_path / "missing.jsonl", nsteps=35, half_height=HALF_HEIGHT)
    assert not mon.poll()
    snap = mon.snapshot()
    assert snap.status == "waiting" and snap.step == 0 and snap.fraction == 0.0


def test_partial_file_then_growth(tmp_path):
    path = tmp_path / "p.jsonl"
    # header + first step's 4 iterations + step 1 + the incomplete half of the next line
    _write_partial(path, 6, extra=b'{"type":"iter","st')
    mon = SpecimenMonitor(path, nsteps=35, half_height=HALF_HEIGHT)
    assert mon.poll()
    snap = mon.snapshot()
    assert snap.step == 1 and snap.time == pytest.approx(0.01)
    assert snap.fraction == pytest.approx(1 / 35)
    assert snap.solver_status == "converged" and snap.iters == 3
    assert snap.strain == pytest.approx([-1.35530873741e-07 / HALF_HEIGHT])
    assert len(snap.iterations) == 4
    # the run continues: the rest of the file appears
    _write_partial(path, 10**6)
    assert mon.poll()
    snap = mon.snapshot()
    assert snap.step == 35 and snap.time == pytest.approx(36500)


def test_finished_by_exit_code(tmp_path):
    path = tmp_path / "p.jsonl"
    _write_partial(path, 10**6)
    mon = SpecimenMonitor(path, nsteps=35, half_height=HALF_HEIGHT)
    mon.poll()
    mon.set_exit_code(0)
    snap = mon.snapshot()
    assert snap.status == "finished" and snap.fraction == 1.0
    mon.set_exit_code(134)
    assert mon.snapshot().status == "failed"


def test_live_values_equal_extractor_output(tmp_path):
    path = tmp_path / "p.jsonl"
    _write_partial(path, 10**6)
    mon = SpecimenMonitor(path, nsteps=35, half_height=HALF_HEIGHT)
    mon.poll()
    snap = mon.snapshot()
    rows = [list(map(float, ln.split()))
            for ln in (DATA / "prism_small.extractor.txt").read_text().splitlines()]
    assert snap.times == pytest.approx([r[0] for r in rows])
    assert snap.u == pytest.approx([r[1] for r in rows], rel=1e-6)


def test_stdout_fallback(tmp_path):
    assert parse_solving_line("Solving [step number     2, time 2.000000e-02]") == (2, 0.02)
    assert parse_solving_line("Solving for 891 unknowns...") is None
    mon = SpecimenMonitor(tmp_path / "missing.jsonl", nsteps=35, half_height=HALF_HEIGHT)
    mon.feed_stdout("Solving [step number     3, time 8.000000e-02]\n")
    snap = mon.snapshot()
    assert snap.status == "running" and snap.step == 2
