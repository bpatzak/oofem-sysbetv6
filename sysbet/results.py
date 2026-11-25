"""Simulation results: parsing of the extractor output and strain computation.

``extractor.py -f Prism-sm.in`` prints one row per solution step with the values listed
in the CHECK block of Prism-sm.in: the time [days] (#TIME) and the displacement u_z [m]
of the node on the prism axis at z = L/2 (#NODE ... dof 3).

Only one eighth of the prism is modelled and z = 0 is a symmetry plane, so u_z of the
axis-top node is the length change of half of the prism; the (average axial) strain is
therefore u_z / (L/2).  Shrinkage gives negative values.
"""
from dataclasses import dataclass

import numpy as np


@dataclass
class StrainHistory:
    """Strain-time curve of one specimen."""
    label: str
    t: np.ndarray        # time [days]
    u: np.ndarray        # axis-top displacement u_z [m]
    strain: np.ndarray   # u_z / (L/2) [-]


def parse_extractor_output(text):
    """Returns arrays (t, u) from the extractor output ('time  u_z' per line)."""
    rows = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        try:
            rows.append((float(parts[0]), float(parts[1])))
        except ValueError:      # '---' = value missing in that step
            continue
    arr = np.array(rows, dtype=float).reshape(-1, 2)
    return arr[:, 0], arr[:, 1]


def strain_history(label, t, u, half_height):
    """Builds the strain history from times and axis-top displacements."""
    t = np.asarray(t, dtype=float)
    u = np.asarray(u, dtype=float)
    return StrainHistory(label, t, u, u / half_height)


def write_csv(path, history):
    """Writes the history as CSV: time [d], strain [-], u_z [m]."""
    data = np.column_stack([history.t, history.strain, history.u])
    np.savetxt(path, data, delimiter=",", fmt="%.8e",
               header=f"{history.label}\ntime_d,strain,uz_m", comments="# ")
