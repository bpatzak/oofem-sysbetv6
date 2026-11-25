#!/usr/bin/env python3
"""
Generator of OOFEM input files for the mechanical (nonlinearstatic) part of the
hygro-mechanical analysis of a drying concrete prism (LSpaceBB elements,
ConcreteFcmViscoelastic + MPS materials), see Prism-sm.in.

Usage:   python3 gen_prism_sm.py gen_prism_sm.toml
All parameters are read from the TOML file (see gen_prism_sm.toml, which describes the
original Prism-sm.in).  Comments in the TOML start with #.

Mesh numbering is identical to gen_prism_tm.py (transport): with the same size, nel,
ratio and dry the two meshes have the same node and element numbers.

TOML structure
  output, description, elem_offset            file name, title line, element number offset
  size, nel, ratio, dry             geometry/mesh (as in gen_prism_tm.py; "dry" only
                                              selects the grading direction when ratio > 1)
  element_type                                e.g. "LSpaceBB"
  [engngmodel]       key = value  -> "nonlinearstatic key value ..."
  [vtkxml]           optional export module (nmodules is computed)
  [output_manager]   element_output (raw string, e.g. "{ 0 }"); dofman_output is always the
                     [check] node, so only that node is exported
  [crosssection]     material = <id>
  [[material]]       type = "<OOFEM class>", [material.params] key = value
  [check]            node_at = "axis_top" | "axis_bottom", dof = <n>: node written to the
                     commented CHECK block (node on the prism axis, i.e. on the symmetry
                     edge x_min/y_max; always one eighth of the prism is modelled)
  [[boundary_condition]]  face = xmin|xmax|ymin|ymax|zmin|zmax, dofs = [..], values = [..],
                     loadTimeFunction = <id>   (applied to all nodes on that face)

Record syntax used for [engngmodel], [vtkxml] and [material.params]:
  key = 3        ->  key 3
  key = [1, 2]   ->  key 2 1 2        (OOFEM array: size, then values)
  key = true     ->  key              (flag)
  key = false    ->  (omitted)
  "w/c" = 0.4    ->  w/c 0.4          (quote keys containing special characters)
"""
import sys
import tomllib  # Python 3.11+

KEYS = ["output", "description", "elem_offset", "size", "nel", "ratio", "dry",
        "element_type", "engngmodel", "vtkxml", "output_manager", "crosssection",
        "material", "boundary_condition", "check"]
FACES = ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax")


def graded_coords(lo, hi, n, ratio, fine):
    """n+1 coordinates in [lo,hi]; element size varies linearly (same as gen_prism_tm.py)."""
    length = hi - lo
    if fine == "none" or ratio == 1.0 or n == 1:
        return [lo + length * i / n for i in range(n + 1)]
    h_fine = 2.0 * length / (n * (1.0 + ratio))
    h_coarse = ratio * h_fine
    h = [h_coarse + (h_fine - h_coarse) * i / (n - 1) for i in range(n)]
    if fine == "min":
        h.reverse()
    x = [lo]
    for s in h:
        x.append(x[-1] + s)
    x[-1] = hi
    return x


def fine_side(dry, axis):
    lo, hi = (axis + "min") in dry, (axis + "max") in dry
    return "min" if lo and not hi else "max" if hi and not lo else "none"


def fmt(v):
    if isinstance(v, bool):
        raise ValueError("bool not allowed here")
    if isinstance(v, float):
        return f"{v:.10g}"
    return str(v)


def record(tbl):
    """dict -> OOFEM record text (see module docstring)."""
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


def load_config(path):
    with open(path, "rb") as f:
        c = tomllib.load(f)
    bad = sorted(set(c) - set(KEYS) - {"vtkxml"})
    if bad:
        sys.exit(f"{path}: unknown key(s): {', '.join(bad)}")
    missing = [k for k in KEYS if k not in c and k != "vtkxml"]
    if missing:
        sys.exit(f"{path}: missing key(s): {', '.join(missing)}")
    for f in c["dry"]:
        if f not in FACES:
            sys.exit(f"invalid face '{f}' in dry (choose from {', '.join(FACES)})")
    for bc in c["boundary_condition"]:
        for k in ("face", "dofs", "values", "loadTimeFunction"):
            if k not in bc:
                sys.exit(f"boundary_condition: missing key '{k}'")
        if bc["face"] not in FACES:
            sys.exit(f"boundary_condition: invalid face '{bc['face']}'")
        if len(bc["dofs"]) != len(bc["values"]):
            sys.exit("boundary_condition: dofs and values must have the same length")
    for m in c["material"]:
        if "type" not in m or "params" not in m:
            sys.exit("each [[material]] needs 'type' and [material.params]")
    if c["check"].get("node_at") not in ("axis_top", "axis_bottom") or "dof" not in c["check"]:
        sys.exit("check needs node_at = 'axis_top' or 'axis_bottom' and dof")
    nmat = len(c["material"])
    if c["crosssection"].get("material") not in range(1, nmat + 1):
        sys.exit("crosssection.material must be a valid material number")
    return c


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python3 gen_prism_sm.py gen_prism_sm.toml")
    c = load_config(sys.argv[1])

    a, b, L = c["size"]
    nx, ny, nz = c["nel"]
    dry = set(c["dry"])
    xr, yr, zr = (-a / 4, a / 4), (-b / 4, b / 4), (0.0, L / 2)   # one eighth
    xs = graded_coords(*xr, nx, c["ratio"], fine_side(dry, "x"))
    ys = graded_coords(*yr, ny, c["ratio"], fine_side(dry, "y"))
    zs = graded_coords(*zr, nz, c["ratio"], fine_side(dry, "z"))

    def nid(i, j, k):
        return 1 + i + (nx + 1) * (j + (ny + 1) * k)

    def eid(i, j, k):
        return c["elem_offset"] + 1 + i + nx * (j + ny * k)

    nnodes, nelem = (nx + 1) * (ny + 1) * (nz + 1), nx * ny * nz

    def face_nodes(face):
        out = []
        for k in range(nz + 1):
            for j in range(ny + 1):
                for i in range(nx + 1):
                    if ((face == "xmin" and i == 0) or (face == "xmax" and i == nx) or
                            (face == "ymin" and j == 0) or (face == "ymax" and j == ny) or
                            (face == "zmin" and k == 0) or (face == "zmax" and k == nz)):
                        out.append(nid(i, j, k))
        return sorted(out)

    # node on the prism axis for the CHECK block
    ia, ja = 0, ny                        # symmetry planes x = x_min and y = y_max
    ka = nz if c["check"]["node_at"] == "axis_top" else 0
    check_node = nid(ia, ja, ka)

    bcs, mats = c["boundary_condition"], c["material"]
    modules = 1 if "vtkxml" in c else 0
    name = c["output"].rsplit(".", 1)[0].rsplit("/", 1)[-1]

    out = []
    w = out.append
    w("#generated by gen_prism_sm.py")
    w(f"{name}.out")
    w(c["description"])
    w("nonlinearstatic " + record(c["engngmodel"]) + f" nmodules {modules}")
    if modules:
        w("vtkxml " + record(c["vtkxml"]))
    w("domain 3d")
    om = c["output_manager"]
    w(f"OutputManager tstep_all dofman_output {{ {check_node} }} "
      f"element_output {om['element_output']}")
    w(f"ndofman {nnodes} nelem {nelem} ncrosssect 1 nmat {len(mats)} nbc {len(bcs)} nic 0 "
      f"nltf 1 nset {1 + len(bcs)} nxfemman 0")
    for k, z in enumerate(zs):
        for j, y in enumerate(ys):
            for i, x in enumerate(xs):
                w(f"node {nid(i, j, k)} coords 3 {x:.9g} {y:.9g} {z:.9g}")
    for k in range(nz):
        for j in range(ny):
            for i in range(nx):
                n = [nid(i, j, k), nid(i + 1, j, k), nid(i + 1, j + 1, k), nid(i, j + 1, k),
                     nid(i, j, k + 1), nid(i + 1, j, k + 1), nid(i + 1, j + 1, k + 1),
                     nid(i, j + 1, k + 1)]
                w(f"{c['element_type']} {eid(i, j, k)} nodes 8 " + " ".join(map(str, n)))
    w(f"SimpleCS 1 material {c['crosssection']['material']} set 1")
    for m_id, m in enumerate(mats, 1):
        w(f"{m['type']} {m_id} " + record(m["params"]))
    for b_id, bc in enumerate(bcs, 1):
        w(f"BoundaryCondition {b_id} loadTimeFunction {bc['loadTimeFunction']} "
          f"dofs {len(bc['dofs'])} " + " ".join(map(fmt, bc["dofs"])) +
          f" values {len(bc['values'])} " + " ".join(map(fmt, bc["values"])) +
          f" set {b_id + 1}")
    w("ConstantFunction 1 f(t) 1.0")
    w(f"set 1 elements {nelem} " + " ".join(str(eid(i, j, k)) for k in range(nz)
                                            for j in range(ny) for i in range(nx)))
    for b_id, bc in enumerate(bcs, 1):
        ids = face_nodes(bc["face"])
        w(f"set {b_id + 1} nodes {len(ids)} " + " ".join(map(str, ids)))
    w("#%BEGIN_CHECK%")
    w("#TIME")
    w("##Node on axis for validating total strain")
    w(f"#NODE tStep 1 number {check_node} dof {c['check']['dof']} unknown d")
    w("#%END_CHECK%")
    w("")
    with open(c["output"], "w") as f:
        f.write("\n".join(out))
    print(f"{c['output']}: {nnodes} nodes, {nelem} elements, {len(mats)} materials, "
          f"{len(bcs)} boundary conditions", file=sys.stderr)


if __name__ == "__main__":
    main()
