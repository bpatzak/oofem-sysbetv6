# SysbetV6 – hygro-mechanical analysis of drying concrete prisms

Desktop application for the coupled analysis of drying concrete prisms with
[OOFEM](https://www.oofem.org). The analysis couples moisture transport with mechanics.
The user enters one or more specimen sizes, and the application then:

1. generates the OOFEM inputs for every size: transport `Prism-tm.in`, mechanics
   `Prism-sm.in`, and the staggered master `Prism-tmsm.in`;
2. runs OOFEM for all sizes in parallel and shows the progress reported by OOFEM;
3. plots the strain–time curve of every size;
4. adds experimental data from CSV files to the chart for calibration.

The specimens differ only in their dimensions; all other parameters are the same.
Only one eighth of the prism is modelled. The strain is the axial displacement of the
node on the prism axis at z = L/2 divided by L/2.

## Installation

Python 3.11 or newer is needed.

```
python3 -m venv .venv
.venv/bin/pip install -e ".[gui,test]"
```

**OOFEM requirements**

- **DSS solver:** the mechanical input uses the DSS sparse solver (`lstype 4 smtype 8`),
  so OOFEM must be built with `USE_DSS=ON`.
- **Live progress:** the build must also include the `progress` export module, which
  the live progress needs.

**Where the application finds OOFEM:** it uses the first of these that exists:

1. the `OOFEM_EXE` environment variable;
2. *File → Settings*, stored in `~/.config/sysbet/settings.json`;
3. `oofem` on `PATH`.

## Usage

### Desktop application

```
.venv/bin/python -m sysbet_gui [study.json]
```

**Setting up the analysis**

- **Specimens:** edit the name and the full dimensions a, b and L in mm, where L is the
  height. Untick a row to leave that specimen out of the analysis. The defaults are
  100×100×400 mm and 150×150×700 mm.
- **Write VTK output:** adds the `vtkxml` module to both sub-problems, so the results
  can be viewed in ParaView. It is off by default because it is slower.

**Running**

- **Run analysis:** each specimen runs in its own directory `<run directory>/<name>/`.
  Each specimen has a progress panel showing:
  - the step and time;
  - the solver convergence;
  - the error norms of the last iteration;
  - the elapsed time.

  The curve is drawn dashed while the analysis runs. When the run ends, the final curve
  is read with `extractor.py` and drawn solid.
- **Stop:** kills the OOFEM processes.
- **Logs:** the panel below the chart opens on the *Summary* tab, with time-stamped
  messages: run start, the result or error of every specimen and the end of the run.
  The complete OOFEM output of each specimen is in its own tab, and also in `oofem.log`
  in its run directory.

**Experimental data and output**

- **Add CSV…:** loads experimental data. Every series can be assigned to a specimen and
  is then drawn in that specimen's colour. A series whose name contains the first word
  of a specimen name (for example `small`) is assigned automatically.
- **File menu:**
  - save and open a study (JSON: specimens, options, CSV files and their assignments);
  - export the chart (PNG, PDF or SVG);
  - export the results (CSV).

**Help:** *Help → User guide* (F1) opens the user guide in a separate window
(`sysbet_gui/resources/help.html`). *Help → About* shows the version and the OOFEM
executable in use.

### Command line (no GUI)

```
.venv/bin/python -m sysbet run [study.json] --workdir runs --oofem /path/to/oofem [--vtk]
.venv/bin/python -m sysbet prepare [study.json] --workdir runs     # inputs only
```

`run` writes `strain_<specimen>.csv` with the columns time [d], strain [–] and u_z [m].

### Experimental CSV format

The first column is time in days. Every further column is one measured series of
absolute strain, for example `-3.2e-4`; shrinkage is negative, as in the computed
curves. The loader accepts:

- `,`, `;`, tab or whitespace as the separator;
- a decimal comma when the separator is not a comma;
- an optional header row, whose column names become the series names;
- `#` comment lines and empty cells.

```
time;small;large
1;-0,000062;-0,000036
7;-0,000287;-0,000184
```

## Project structure

```
template/          original generators and TOML files (reference, unchanged)
sysbet/            computation core, independent of the GUI (usable by a future web app)
  defaults/        default parameters: prism_tm.toml, prism_sm.toml
  generators/      OOFEM input generators (shared uniform mesh, tm, sm, staggered master)
  model.py         Specimen, Study (specimens + parameter overrides), JSON persistence
  runner.py        run directory, OOFEM command, result extraction
  monitor.py       live progress from OOFEM's progress file
  results.py       strain histories, CSV export
  expdata.py       experimental CSV loader
  settings.py      OOFEM executable, run directory
  extractor.py     vendored from OOFEM tools/extractor.py
  progress.py      vendored from OOFEM tools/oofemprogress/protocol.py
  cli.py           command line interface
sysbet_gui/        PySide6 desktop application
tests/             pytest tests (python -m pytest)
```

## Differences from the template generators

- **Uniform mesh:** the mesh is always uniform. The `ratio` key was removed from both
  configurations, and `dry` was removed from the mechanical configuration. The
  transport and mechanical meshes are identical: both are built by
  `sysbet/generators/prism_mesh.py`.
- **VTK output:** VTK output is optional, switched by the `vtk` key in both
  configurations.
- **Progress module:** the mechanical input contains OOFEM's `progress` export module.
  It monitors the axis node and writes `Prism-sm.out.progress.jsonl`, which the GUI
  reads while the analysis runs.

For the same parameters (ratio 1, VTK on), the generators produce files that are
byte-identical to the template generators; `tests/test_generators.py` checks this.

## Exposing more parameters

All parameters other than the dimensions come from `sysbet/defaults/*.toml`. A `Study`
can override any of them through `tm_overrides` and `sm_overrides`, which are dicts
merged into the defaults, for example:

```json
"tm_overrides": {"rh_env": 0.6, "C1": 0.04},
"sm_overrides": {"material": [...]}
```

To expose a parameter in the GUI, add a widget that writes the value into these dicts.
The generators do not need to change.

## Known OOFEM limitation

The export modules of the sub-problems of a `StaggeredProblem` are not terminated at the
end of the analysis (`StaggeredProblem` does not forward `terminateAnalysis`). As a
result, the progress file has no final `end` record. The application therefore takes the
end of the run from the OOFEM exit code.
