#!/usr/bin/env python3
"""Generator of the OOFEM input for the mechanical part of the hygro-mechanical analysis.

Library version of template/gen_prism_sm.py: ``build_sm(cfg)`` returns the text of the
input file (nonlinearstatic, LSpaceBB elements, ConcreteFcmViscoelastic + MPS materials)
instead of writing it.  Differences from the template generator:

* the mesh is always uniform and shared with the transport part (prism_mesh.py); the
  keys ``ratio`` and ``dry`` (used only for mesh grading) were removed,
* the VTK export is optional: the [vtkxml] table is written only if ``vtk`` is true
  (default true when the table is present),
* an optional [progress] table adds OOFEM's solution progress export module, which
  monitors the axis node of the [check] block (see below),
* errors raise ValueError instead of terminating the program.

Configuration structure
  output, description, elem_offset   file name, title line, element number offset
  size, nel                          full prism [a, b, L] in m, elements [nx, ny, nz]
  element_type                       e.g. "LSpaceBB"
  [engngmodel]      key = value  -> "nonlinearstatic key value ..."
  vtk               optional bool, switches the [vtkxml] module on/off
  [vtkxml]          optional VTK export module parameters
  [progress]        optional progress module parameters (e.g. iterations = true); the
                    monitored channel is always the [check] node and dof
  [output_manager]  element_output (raw string, e.g. "{ 0 }"); dofman_output is always the
                    [check] node, so only that node is written to the .out file
  [crosssection]    material = <id>
  [[material]]      type = "<OOFEM class>", [material.params] key = value
  [check]           node_at = "axis_top" | "axis_bottom", dof = <n>: node on the prism
                    axis written to the CHECK block read by extractor.py
  [[boundary_condition]]  face, dofs, values, loadTimeFunction (applied to the face nodes)

The time steps of the mechanical problem are defined by the transport problem in the
staggered analysis (timeDefinedByProb 1), so nsteps/deltaT in [engngmodel] are formal.

Record syntax used for [engngmodel], [vtkxml], [progress] and [material.params]:
  key = 3        ->  key 3
  key = [1, 2]   ->  key 2 1 2        (OOFEM array: size, then values)
  key = true     ->  key              (flag)
  key = false    ->  (omitted)
  "w/c" = 0.4    ->  w/c 0.4          (quote keys containing special characters)

Usage as a script:  python3 -m sysbet.generators.prism_sm config.toml
"""
import sys
import tomllib

from .prism_mesh import FACES, PrismMesh

REQUIRED = ["output", "description", "elem_offset", "size", "nel", "element_type",
            "engngmodel", "output_manager", "crosssection", "material",
            "boundary_condition", "check"]
OPTIONAL = ["vtk", "vtkxml", "progress"]


def fmt(v):
    """Formats a scalar value of an OOFEM record."""
    if isinstance(v, bool):
        raise ValueError("bool not allowed here")
    if isinstance(v, float):
        return f"{v:.10g}"
    return str(v)


def record(tbl):
    """dict -> OOFEM record text (see the module docstring)."""
    parts = []
    for k, v in tbl.items():
        if v is True:
            parts.append(k)
        elif v is False:
            continue
        elif isinstance(v, list):
            parts += [k, str(len(v))] + [fmt(x) for x in v]
        else:
            parts += [k, fmt(v)]
    return " ".join(parts)


def validate(cfg):
    """Checks the configuration dict; raises ValueError describing the first problem."""
    bad = sorted(set(cfg) - set(REQUIRED) - set(OPTIONAL))
    if bad:
        raise ValueError(f"sm: unknown key(s): {', '.join(bad)}")
    missing = [k for k in REQUIRED if k not in cfg]
    if missing:
        raise ValueError(f"sm: missing key(s): {', '.join(missing)}")
    if len(cfg["size"]) != 3 or any(v <= 0 for v in cfg["size"]):
        raise ValueError("sm: size must be three positive numbers [a, b, L]")
    if len(cfg["nel"]) != 3 or any(int(v) != v or v < 1 for v in cfg["nel"]):
        raise ValueError("sm: nel must be three positive integers")
    if cfg.get("vtk") and "vtkxml" not in cfg:
        raise ValueError("sm: vtk = true requires a [vtkxml] table")
    for bc in cfg["boundary_condition"]:
        for k in ("face", "dofs", "values", "loadTimeFunction"):
            if k not in bc:
                raise ValueError(f"sm: boundary_condition: missing key '{k}'")
        if bc["face"] not in FACES:
            raise ValueError(f"sm: boundary_condition: invalid face '{bc['face']}'")
        if len(bc["dofs"]) != len(bc["values"]):
            raise ValueError("sm: boundary_condition: dofs and values must have the same length")
    for m in cfg["material"]:
        if "type" not in m or "params" not in m:
            raise ValueError("sm: each [[material]] needs 'type' and [material.params]")
    check = cfg["check"]
    if check.get("node_at") not in ("axis_top", "axis_bottom") or "dof" not in check:
        raise ValueError("sm: check needs node_at = 'axis_top' or 'axis_bottom' and dof")
    if cfg["crosssection"].get("material") not in range(1, len(cfg["material"]) + 1):
        raise ValueError("sm: crosssection.material must be a valid material number")


def output_base(output):
    """Base name of the OOFEM output: 'dir/Prism-sm.in' -> 'Prism-sm'."""
    return output.rsplit(".", 1)[0].rsplit("/", 1)[-1]


def check_node(cfg):
    """Number of the node on the prism axis whose displacement is monitored.

    With node_at = "axis_top" this is the node at z = L/2 on the axis; its u_z (dof 3) is
    the shortening of half of the prism, so the strain is u_z / (L/2).
    """
    mesh = PrismMesh(cfg["size"], cfg["nel"], cfg["elem_offset"])
    return mesh.axis_node(top=cfg["check"]["node_at"] == "axis_top")


def build_sm(cfg):
    """Returns the text of the mechanical input file for the configuration dict ``cfg``."""
    validate(cfg)
    mesh = PrismMesh(cfg["size"], cfg["nel"], cfg["elem_offset"])
    node = check_node(cfg)
    dof = cfg["check"]["dof"]
    bcs, mats = cfg["boundary_condition"], cfg["material"]
    vtk = cfg.get("vtk", "vtkxml" in cfg)
    progress = cfg.get("progress")
    modules = int(vtk) + int(progress is not None)

    out = []
    w = out.append
    w("#generated by gen_prism_sm.py")
    w(f"{output_base(cfg['output'])}.out")
    w(cfg["description"])
    w("nonlinearstatic " + record(cfg["engngmodel"]) + f" nmodules {modules}")
    if vtk:
        w("vtkxml " + record(cfg["vtkxml"]))
    if progress is not None:
        # OOFEM writes <output>.out.progress.jsonl: one JSON record per solution step with
        # the displacement of the axis node (and per iteration, if 'iterations' is set)
        params = " ".join(filter(None, ["tstep_all", record(progress)]))
        w(f"progress {params} dofman_ids 1 {node} dofman_dofs 1 {dof}")
    w("domain 3d")
    w(f"OutputManager tstep_all dofman_output {{ {node} }} "
      f"element_output {cfg['output_manager']['element_output']}")
    w(f"ndofman {mesh.nnodes} nelem {mesh.nelem} ncrosssect 1 nmat {len(mats)} nbc {len(bcs)} "
      f"nic 0 nltf 1 nset {1 + len(bcs)} nxfemman 0")
    out += mesh.node_records()
    out += mesh.element_records(cfg["element_type"])
    w(f"SimpleCS 1 material {cfg['crosssection']['material']} set 1")
    for m_id, m in enumerate(mats, 1):
        w(f"{m['type']} {m_id} " + record(m["params"]))
    # boundary condition b_id acts on node set b_id + 1 (set 1 holds all elements)
    for b_id, bc in enumerate(bcs, 1):
        w(f"BoundaryCondition {b_id} loadTimeFunction {bc['loadTimeFunction']} "
          f"dofs {len(bc['dofs'])} " + " ".join(map(fmt, bc["dofs"])) +
          f" values {len(bc['values'])} " + " ".join(map(fmt, bc["values"])) +
          f" set {b_id + 1}")
    w("ConstantFunction 1 f(t) 1.0")
    w(f"set 1 elements {mesh.nelem} " + " ".join(map(str, mesh.element_ids())))
    for b_id, bc in enumerate(bcs, 1):
        ids = mesh.face_nodes(bc["face"])
        w(f"set {b_id + 1} nodes {len(ids)} " + " ".join(map(str, ids)))
    # extractor.py reads this block: time and the axis node displacement per step
    w("#%BEGIN_CHECK%")
    w("#TIME")
    w("##Node on axis for validating total strain")
    w(f"#NODE tStep 1 number {node} dof {dof} unknown d")
    w("#%END_CHECK%")
    w("")
    return "\n".join(out)


def main(argv=None):
    """Command line entry: reads a TOML configuration and writes the input file."""
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        sys.exit("usage: python3 -m sysbet.generators.prism_sm config.toml")
    with open(argv[0], "rb") as f:
        cfg = tomllib.load(f)
    try:
        text = build_sm(cfg)
    except ValueError as e:
        sys.exit(f"{argv[0]}: {e}")
    with open(cfg["output"], "w") as f:
        f.write(text)
    print(f"{cfg['output']} written", file=sys.stderr)


if __name__ == "__main__":
    main()
