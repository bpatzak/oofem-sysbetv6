"""Command line interface (no GUI): prepare or run the analyses of a study.

    python -m sysbet run [study.json] [--workdir DIR] [--oofem EXE] [--vtk]
    python -m sysbet prepare [study.json] [--workdir DIR]

Without study.json the default study (two default specimens) is used.  ``run`` computes
all enabled specimens in parallel and writes ``strain_<specimen>.csv`` (time [d], strain,
u_z [m]) into the work directory; ``prepare`` only writes the OOFEM inputs.
"""
import argparse
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .model import Study
from .monitor import parse_solving_line
from .results import write_csv
from .runner import AnalysisError, prepare, run_specimen
from .settings import Settings


def _load_study(args):
    study = Study.load(args.study) if args.study else Study()
    if getattr(args, "vtk", False):
        study.vtk = True
    return study


def cmd_prepare(args):
    study = _load_study(args)
    for spec in study.enabled_specimens():
        print(f"{spec.name}: inputs written to {prepare(study, spec, args.workdir)}")
    return 0


def cmd_run(args):
    study = _load_study(args)
    exe = args.oofem or Settings.load().resolve_oofem()
    if not exe:
        print("OOFEM executable not found: use --oofem, OOFEM_EXE or the settings file",
              file=sys.stderr)
        return 2
    nsteps = study.nsteps()
    lock = threading.Lock()

    def run_one(spec):
        def on_output(line):
            # the staggered problem prints the line for both sub-problems; report it once
            parsed = parse_solving_line(line)
            if parsed and parsed != state.get("last"):
                state["last"] = parsed
                with lock:
                    print(f"[{spec.name}] step {parsed[0]}/{nsteps}, t = {parsed[1]:g} d",
                          flush=True)
        state = {}
        history = run_specimen(study, spec, args.workdir, exe, on_output)
        out = Path(args.workdir) / f"strain_{spec.dirname}.csv"
        write_csv(out, history)
        return spec, out

    specs = study.enabled_specimens()
    failed = 0
    with ThreadPoolExecutor(max_workers=len(specs) or 1) as pool:
        futures = [pool.submit(run_one, s) for s in specs]
        for fut in futures:
            try:
                spec, out = fut.result()
                print(f"{spec.name}: finished, results in {out}")
            except (AnalysisError, ValueError) as e:
                failed += 1
                print(f"error: {e}", file=sys.stderr)
    return 1 if failed else 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sysbet", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name, func in (("run", cmd_run), ("prepare", cmd_prepare)):
        p = sub.add_parser(name)
        p.add_argument("study", nargs="?", help="study JSON (default: built-in study)")
        p.add_argument("--workdir", default=Settings.load().workdir,
                       help="directory for the run directories and results")
        p.add_argument("--vtk", action="store_true", help="write VTK output")
        p.set_defaults(func=func)
        if name == "run":
            p.add_argument("--oofem", help="OOFEM executable (built with USE_DSS=ON)")
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
