"""Tests of result parsing, run preparation and experimental CSV loading."""
from pathlib import Path

import numpy as np
import pytest

from sysbet.expdata import load_csv
from sysbet.model import Study
from sysbet.results import parse_extractor_output, strain_history, write_csv
from sysbet.runner import extract, prepare, progress_file

DATA = Path(__file__).parent / "data"


def test_parse_extractor_output():
    t, u = parse_extractor_output((DATA / "prism_small.extractor.txt").read_text())
    assert len(t) == 35 and t[0] == pytest.approx(0.01) and t[-1] == pytest.approx(36500)
    h = strain_history("small", t, u, half_height=0.2)
    assert h.strain[-1] == pytest.approx(-9.570087e-05 / 0.2)


def test_prepare_writes_inputs_and_cleans_outputs(tmp_path):
    study = Study()
    spec = study.specimens[1]
    rundir = tmp_path / spec.dirname
    rundir.mkdir()
    (rundir / "Prism-sm.out").write_text("old")
    (rundir / "notes.txt").write_text("keep")
    assert prepare(study, spec, tmp_path) == rundir
    assert sorted(p.name for p in rundir.iterdir()) == [
        "Prism-sm.in", "Prism-tm.in", "Prism-tmsm.in", "notes.txt"]
    assert 'prob1 "Prism-tm.in" prob2 "Prism-sm.in"' in (rundir / "Prism-tmsm.in").read_text()
    assert progress_file(rundir).name == "Prism-sm.out.progress.jsonl"


def test_extract_with_vendored_extractor(tmp_path):
    # a minimal OOFEM output with the axis node of the default small specimen
    study = Study()
    spec = study.specimens[0]
    rundir = prepare(study, spec, tmp_path)
    node = (rundir / "Prism-sm.in").read_text().split("#NODE tStep 1 number ")[1].split()[0]
    out = []
    for t, u in ((0.01, -1.0e-7), (0.02, -2.0e-7)):
        out += [f"Output for time {t:.8e}, solution step number 1", "",
                f"Node {node:>8} (       {node}):",
                f"  dof 1   d  0.00000000e+00", f"  dof 3   d {u:.8e}"]
    (rundir / "Prism-sm.out").write_text("\n".join(out) + "\n")
    h = extract(rundir, spec)
    assert np.allclose(h.t, [0.01, 0.02]) and np.allclose(h.strain, [-5e-7, -1e-6])


def test_write_csv_readable_by_loader(tmp_path):
    h = strain_history("x", [1.0, 2.0], [-1e-6, -2e-6], 0.2)
    write_csv(tmp_path / "r.csv", h)
    (s,) = load_csv(tmp_path / "r.csv")[:1]
    assert np.allclose(s.t, [1, 2]) and np.allclose(s.strain, [-5e-6, -1e-5])


@pytest.mark.parametrize("text", [
    "time,strain\n1,-1e-4\n2.5,-2e-4\n",
    "time;strain\n1;-0,0001\n2,5;-0,0002\n",
    "1\t-1e-4\n2.5\t-2e-4\n",
    "# comment\n\n1  -1e-4\n2.5  -2e-4\n",
])
def test_csv_variants(tmp_path, text):
    p = tmp_path / "exp.csv"
    p.write_text(text)
    (s,) = load_csv(p)
    assert np.allclose(s.t, [1, 2.5]) and np.allclose(s.strain, [-1e-4, -2e-4])
    assert s.label == ("strain" if text.startswith("time") else "exp")


def test_csv_multiple_columns_with_gaps(tmp_path):
    p = tmp_path / "exp.csv"
    p.write_text("t;small;large\n1;-0,0001;\n2;-0,0002;-0,0001\n")
    small, large = load_csv(p)
    assert (small.label, large.label) == ("small", "large")
    assert len(small.t) == 2 and np.allclose(large.t, [2])


def test_csv_errors(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("1\n2\n")
    with pytest.raises(ValueError, match="two columns"):
        load_csv(p)
    p.write_text("t,e\n1,abc\n")
    with pytest.raises(ValueError, match="not a number"):
        load_csv(p)
