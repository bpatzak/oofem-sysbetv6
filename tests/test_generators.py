"""Tests of the input generators against the colleague's original template generators.

The original scripts (template/gen_prism_*.py) are run on the template TOMLs with
ratio = 1 (uniform mesh, the only option of the refactored generators) and with VTK
output on; the refactored generators must then produce byte-identical files.
"""
import copy
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from sysbet.generators import build_sm, build_staggered, build_tm

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "template"


def _run_original(tmp_path, script, toml_name, edit):
    """Runs an original generator on a (modified) template TOML; returns (cfg, file text)."""
    text = edit((TEMPLATE / toml_name).read_text())
    cfg_path = tmp_path / toml_name
    cfg_path.write_text(text)
    subprocess.run([sys.executable, str(TEMPLATE / script), cfg_path.name],
                   cwd=tmp_path, check=True, capture_output=True)
    cfg = tomllib.loads(text)
    return cfg, (tmp_path / cfg["output"]).read_text()


@pytest.fixture
def original_tm(tmp_path):
    return _run_original(tmp_path, "gen_prism_tm.py", "gen_prism_tm.toml",
                         lambda s: re.sub(r"(?m)^ratio = .*$", "ratio = 1.0", s))


@pytest.fixture
def original_sm(tmp_path):
    return _run_original(tmp_path, "gen_prism_sm.py", "gen_prism_sm.toml",
                         lambda s: re.sub(r"(?m)^ratio = .*$", "ratio = 1.0", s))


def test_tm_identical_to_original(original_tm):
    cfg, expected = original_tm
    del cfg["ratio"]
    cfg["vtk"] = True
    assert build_tm(cfg) == expected


def test_sm_identical_to_original(original_sm):
    cfg, expected = original_sm
    del cfg["ratio"], cfg["dry"]
    assert build_sm(cfg) == expected


def _lines(text, prefix):
    return [ln for ln in text.splitlines() if ln.startswith(prefix)]


def test_tm_and_sm_meshes_identical(default_configs):
    tm, sm = default_configs
    for size in ([0.1, 0.1, 0.4], [0.15, 0.15, 0.7]):
        tm["size"] = sm["size"] = size
        assert _lines(build_tm(tm), "node ") == _lines(build_sm(sm), "node ")


def test_tm_vtk_switch(default_configs):
    tm, _ = default_configs
    tm["vtk"] = False
    text = build_tm(tm)
    assert "nmodules 1" in text and not _lines(text, "vtkxml") and _lines(text, "hom ")
    tm["vtk"] = True
    text = build_tm(tm)
    assert "nmodules 2" in text and _lines(text, "vtkxml") and _lines(text, "hom ")


def test_sm_vtk_and_progress_modules(default_configs):
    _, sm = default_configs
    sm["vtk"] = False
    text = build_sm(sm)
    assert " nmodules 1" in text and not _lines(text, "vtkxml")
    node = re.search(r"#NODE tStep 1 number (\d+) dof 3", text).group(1)
    assert _lines(text, "progress") == [
        f"progress tstep_all iterations dofman_ids 1 {node} dofman_dofs 1 3"]
    sm["vtk"] = True
    assert " nmodules 2" in build_sm(sm)
    del sm["progress"]
    sm["vtk"] = False
    assert " nmodules 0" in build_sm(sm)


def test_check_node_is_axis_top(default_configs):
    _, sm = default_configs
    text = build_sm(sm)
    node = int(re.search(r"#NODE tStep 1 number (\d+)", text).group(1))
    coords = _lines(text, f"node {node} ")[0].split()[-3:]
    a, b, L = sm["size"]
    # axis of the full prism: x = -a/4, y = b/4 in the shifted eighth; top: z = L/2
    assert [float(c) for c in coords] == pytest.approx([-a / 4, b / 4, L / 2])


def test_validation_errors(default_configs):
    tm, sm = default_configs
    bad = copy.deepcopy(tm)
    bad["times"] = [1.0, 0.5]
    with pytest.raises(ValueError, match="times"):
        build_tm(bad)
    bad = copy.deepcopy(sm)
    bad["ratio"] = 4.0
    with pytest.raises(ValueError, match="unknown"):
        build_sm(bad)


def test_staggered_master():
    text = build_staggered("Prism-tm.in", "Prism-sm.in")
    assert text.splitlines()[2] == ('StaggeredProblem nsteps 4 timeDefinedByProb 1 '
                                    'prob1 "Prism-tm.in" prob2 "Prism-sm.in"')
