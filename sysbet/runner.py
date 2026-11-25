"""Preparation and execution of the OOFEM analysis of one specimen.

Every specimen is computed in its own run directory ``<workdir>/<specimen.dirname>/``,
which contains

    Prism-tm.in     moisture transport input
    Prism-sm.in     mechanical input (with the CHECK block read by the extractor)
    Prism-tmsm.in   StaggeredProblem master input -> run as 'oofem -f Prism-tmsm.in'

and, after the run, the OOFEM outputs (Prism-sm.out, Prism-sm.out.progress.jsonl, ...).

The GUI starts OOFEM itself (QProcess) with :func:`oofem_command` in the run directory
and uses :func:`extract` at the end; :func:`run_specimen` is the blocking equivalent used
by the command line interface and the tests.
"""
import subprocess
import sys
from pathlib import Path

from .generators import build_sm, build_staggered, build_tm
from .model import MASTER_INPUT, SM_INPUT, TM_INPUT
from .results import parse_extractor_output, strain_history

EXTRACTOR = Path(__file__).resolve().parent / "extractor.py"

#: Output files of a previous run removed before a new run (only these patterns).
OUTPUT_PATTERNS = ("*.out", "*.out.*", "*.progress.jsonl", "*.vtu", "*.pvd", "*.hom",
                   "oofem.log")


class AnalysisError(RuntimeError):
    """The OOFEM run or the result extraction failed."""


def run_dir(workdir, specimen):
    """Run directory of a specimen."""
    return Path(workdir) / specimen.dirname


def progress_file(rundir):
    """Progress file written by OOFEM's progress module of the mechanical problem."""
    return Path(rundir) / (SM_INPUT.rsplit(".", 1)[0] + ".out.progress.jsonl")


def prepare(study, specimen, workdir):
    """Creates the run directory, removes old outputs and writes the three input files.

    Returns the run directory.  Raises ValueError for an invalid configuration.
    """
    tm, sm = study.configs_for(specimen)
    texts = {TM_INPUT: build_tm(tm), SM_INPUT: build_sm(sm),
             MASTER_INPUT: build_staggered(TM_INPUT, SM_INPUT,
                                           output=MASTER_INPUT.rsplit(".", 1)[0] + ".out")}
    rundir = run_dir(workdir, specimen)
    rundir.mkdir(parents=True, exist_ok=True)
    for pattern in OUTPUT_PATTERNS:
        for old in rundir.glob(pattern):
            old.unlink()
    for name, text in texts.items():
        (rundir / name).write_text(text)
    return rundir


def oofem_command(oofem_exe):
    """Command line of the analysis; run it with the run directory as working directory."""
    return [str(oofem_exe), "-f", MASTER_INPUT]


def extract(rundir, specimen):
    """Runs extractor.py on the mechanical input; returns the StrainHistory of the specimen."""
    proc = subprocess.run([sys.executable, str(EXTRACTOR), "-f", SM_INPUT],
                          cwd=rundir, capture_output=True, text=True)
    if proc.returncode != 0:
        raise AnalysisError(f"extractor failed in {rundir}:\n{proc.stdout}{proc.stderr}")
    t, u = parse_extractor_output(proc.stdout)
    if len(t) == 0:
        raise AnalysisError(f"no results extracted in {rundir}:\n{proc.stdout}")
    return strain_history(specimen.name, t, u, specimen.half_height)


def run_specimen(study, specimen, workdir, oofem_exe, on_output=None):
    """Prepares, runs and extracts one specimen (blocking).

    on_output(line) is called for every line of the OOFEM console output (also written to
    oofem.log in the run directory).  Returns the StrainHistory.
    """
    rundir = prepare(study, specimen, workdir)
    with open(rundir / "oofem.log", "w") as log:
        proc = subprocess.Popen(oofem_command(oofem_exe), cwd=rundir, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        for line in proc.stdout:
            log.write(line)
            if on_output:
                on_output(line)
        code = proc.wait()
    if code != 0:
        raise AnalysisError(f"OOFEM failed with exit code {code}, see {rundir / 'oofem.log'}")
    return extract(rundir, specimen)
