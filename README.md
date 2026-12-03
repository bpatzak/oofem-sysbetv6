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

You need:

- **Python 3.11 or newer.** On Ubuntu/Debian, also install the `venv` module:
  `sudo apt install python3-venv`.
- **An OOFEM build with the DSS solver.** See [OOFEM](#oofem) below.

### 1. Get the sources

```
git clone https://github.com/bpatzak/oofem-sysbetv6.git SysbetV6
cd SysbetV6
```

### 2. Create a virtual environment

The Python dependencies (PySide6, matplotlib, numpy) are installed into a virtual
environment: a private Python installation in the directory `.venv` inside the
project.

`.venv` is **not part of the repository**. Every user creates it once after cloning, and
git ignores it.

Linux / macOS:

```
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e ".[gui]"
```

Windows (PowerShell):

```
py -3 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\pip install -e ".[gui]"
```

`pip install -e ".[gui]"` installs:

- the `sysbet` package in editable mode, so changes to the sources take effect without
  reinstalling;
- its dependencies;
- PySide6 for the GUI, about 200 MB.

**Optional variants:**

- **Command line only:** without the GUI, `pip install -e .` is enough.
- **Running the tests:** use `".[gui,test]"` to also install pytest.

To use the environment, either call its programs directly (`.venv/bin/...`, as in the
examples below) or activate it in the shell first:

- Linux / macOS: `source .venv/bin/activate`
- Windows: `.venv\Scripts\activate`

After activation, `python`, `sysbet` and `sysbet-gui` refer to the environment.

### 3. Check the installation

```
.venv/bin/sysbet prepare --workdir /tmp/sysbet-check   # writes OOFEM inputs, no OOFEM run
.venv/bin/sysbet-gui                                    # starts the GUI
```

With the test extra installed, `.venv/bin/python -m pytest` runs the tests.

### OOFEM

The analysis needs an OOFEM build that has both of the following:

- **the DSS sparse solver:** the mechanical input uses `lstype 4 smtype 8`. DSS is off
  by default, so enable it with `-DUSE_DSS=ON`;
- **the `progress` export module:** it provides the live progress. Until it is merged
  into the official OOFEM sources, it is in the `devel` branch of
  https://github.com/bpatzak/oofem.

Example build (release mode, sm and tm modules are on by default):

```
git clone -b devel https://github.com/bpatzak/oofem.git
cd oofem
git submodule update --init --recursive
cd ..
cmake -S oofem -B oofem/build -DCMAKE_BUILD_TYPE=Release -DUSE_DSS=ON
cmake --build oofem/build -j8
```

The executable is then `oofem/build/oofem`.

**Where the application finds OOFEM.** It uses the first of these that exists:

1. the `OOFEM_EXE` environment variable;
2. *File → Settings* in the GUI, stored in `~/.config/sysbet/settings.json`;
3. `oofem` on `PATH`.

**Wrong build.** If the selected build lacks DSS, the analysis stops at the start. The
GUI then reports "this OOFEM build has no DSS solver".

## Usage

### Desktop application

```
.venv/bin/sysbet-gui [study.json]           # or: .venv/bin/python -m sysbet_gui
```

**Setting up the analysis**

- **Specimens:** edit the name and the full dimensions a, b and L in mm, where L is the
  height. Untick a row to leave that specimen out of the analysis. The defaults are
  100×100×400 mm and 400×400×800 mm.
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
.venv/bin/sysbet run [study.json] --workdir runs --oofem /path/to/oofem [--vtk]
.venv/bin/sysbet prepare [study.json] --workdir runs     # inputs only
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
validation-Bryant/ validation data for Bryant and Vadhanavikkit tests (1987)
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

## Help
The software generates meshes and assings hygro-mechanical material models. The material
models are described in [OOFEM Material Library Manual](https://www.oofem.org/resources/doc/matlibmanual/html/index.html)


## Validation for Bryant and Vadhanavikkit's shrinkage tests

Experimental data: A. H. Bryant and C. Vadhanavikkit: Creep, Shrinkage-Size, and Age at Loading Effects, 
Materials Journal, 1987.

Axial strains of two prisms are simulated on drying, 100×100×400 and 400×400×1600 mm. The latter prism is reduced to 400×400×800 mm.
Both prisms were made from the same concrete; cement mass 390 kg/m3, water mass 183 kg/m3, w/c=0.47, a/c=5.09.
Mean cylinder compressive strength at 8 days 50.1 MPa.
The drying started at 8 days from all sides (in simulation, drying assigned only to rectangular sides).
The asymptote of autogeneous shrinkage is estimated as -50e-6.
Transport model uses nonlinear isotropic moisture material with Kuenzel isotherm and 
Bažant-Najjar permeability function.
The mechanical model uses isotropic damage material combined with MPS model for creep and shrinkage.
RH change corresponds to a strain change by the factor ksh = 1900e-6.

![Fig. 1 – Validation of Bryant and Vadhanavikkit's prisms.](validation-Bryant/Screenshot.png)
*Fig. 1 – Validation of Bryant and Vadhanavikkit's prisms.*

![Fig. 2 – Validation of Bryant and Vadhanavikkit's prism 400×400×800. Transport task (left) and mechanical task (right).](validation-Bryant/Prism-400x400x800.png)
*Fig. 2 – Validation of Bryant and Vadhanavikkit's prisms. Transport task (left) and mechanical task (right).*


## Known OOFEM limitation

The export modules of the sub-problems of a `StaggeredProblem` are not terminated at the
end of the analysis (`StaggeredProblem` does not forward `terminateAnalysis`). As a
result, the progress file has no final `end` record. The application therefore takes the
end of the run from the OOFEM exit code.

## License
This software is licensed under the GNU Lesser General Public License v3.0 (LGPL-3.0).

## Acknowledgements
Software development was supported by the Technology Agency of the Czech Republic, under the project TS01030114 and
by the European Union under the project INODIN, no. CZ.02.01.01/00/23_020/0008487.

## Authors
Bořek Patzák, Vít Šmilauer, Milan Macho
Czech Technical University in Prague, Faculty of Civil Engineering, Thákurova 7, 166 29 Praha 6, Czech Republic
