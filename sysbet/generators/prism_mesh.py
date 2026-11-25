"""Uniform hexahedral mesh of one eighth of a rectangular prism.

The full prism has dimensions a x b x L (L is the height, along z).  Thanks to the three
symmetry planes only one eighth is modelled:

    x in [-a/4, a/4],  y in [-b/4, b/4],  z in [0, L/2]

(the eighth has dimensions a/2 x b/2 x L/2; it is shifted in x and y so that the
symmetry planes are the faces x_min, y_max and z_min, as in the original generators).
The prism axis is therefore the edge x = x_min, y = y_max.

The transport (tm) and mechanical (sm) inputs are both built from this class, so the two
meshes are identical node by node and element by element.  The mesh is uniform in every
direction (the mesh grading of the original template generators was removed on purpose).

Numbering (identical to the original gen_prism_tm.py / gen_prism_sm.py):
    node    (i, j, k) -> 1 + i + (nx+1) * (j + (ny+1) * k)
    element (i, j, k) -> elem_offset + 1 + i + nx * (j + ny * k)
Element connectivity follows the OOFEM LSpace / Brick1mt convention: nodes 1..4 form the
bottom face (z_k) counter-clockwise, nodes 5..8 the top face (z_k+1).
"""

FACES = ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax")


def uniform_coords(lo, hi, n):
    """Returns n+1 equidistant coordinates from lo to hi (both included)."""
    length = hi - lo
    return [lo + length * i / n for i in range(n + 1)]


class PrismMesh:
    """Uniform mesh of one eighth of a prism of size [a, b, L] with nel = [nx, ny, nz] elements."""

    def __init__(self, size, nel, elem_offset=0):
        a, b, L = size
        self.nx, self.ny, self.nz = nel
        self.elem_offset = elem_offset
        # one eighth of the prism, see the module docstring
        self.xs = uniform_coords(-a / 4, a / 4, self.nx)
        self.ys = uniform_coords(-b / 4, b / 4, self.ny)
        self.zs = uniform_coords(0.0, L / 2, self.nz)

    @property
    def nnodes(self):
        return (self.nx + 1) * (self.ny + 1) * (self.nz + 1)

    @property
    def nelem(self):
        return self.nx * self.ny * self.nz

    def nid(self, i, j, k):
        """Node number of the grid point (i, j, k)."""
        return 1 + i + (self.nx + 1) * (j + (self.ny + 1) * k)

    def eid(self, i, j, k):
        """Element number of the cell (i, j, k)."""
        return self.elem_offset + 1 + i + self.nx * (j + self.ny * k)

    def cells(self):
        """Yields (i, j, k) of all elements in the numbering order."""
        for k in range(self.nz):
            for j in range(self.ny):
                for i in range(self.nx):
                    yield i, j, k

    def element_ids(self):
        """List of all element numbers in the numbering order."""
        return [self.eid(i, j, k) for i, j, k in self.cells()]

    def connectivity(self, i, j, k):
        """The 8 node numbers of the cell (i, j, k): bottom face ccw, then top face ccw."""
        nid = self.nid
        return [nid(i, j, k), nid(i + 1, j, k), nid(i + 1, j + 1, k), nid(i, j + 1, k),
                nid(i, j, k + 1), nid(i + 1, j, k + 1), nid(i + 1, j + 1, k + 1),
                nid(i, j + 1, k + 1)]

    def node_records(self):
        """OOFEM 'node' records of all nodes, in the numbering order."""
        out = []
        for k, z in enumerate(self.zs):
            for j, y in enumerate(self.ys):
                for i, x in enumerate(self.xs):
                    out.append(f"node {self.nid(i, j, k)} coords 3 {x:.9g} {y:.9g} {z:.9g}")
        return out

    def element_records(self, element_type):
        """OOFEM element records ('<element_type> <id> nodes 8 ...') of all elements."""
        return [f"{element_type} {self.eid(i, j, k)} nodes 8 " +
                " ".join(map(str, self.connectivity(i, j, k)))
                for i, j, k in self.cells()]

    def face_nodes(self, face):
        """Sorted node numbers lying on one of the six faces of the modelled eighth."""
        if face not in FACES:
            raise ValueError(f"invalid face '{face}' (choose from {', '.join(FACES)})")
        nx, ny, nz = self.nx, self.ny, self.nz
        out = []
        for k in range(nz + 1):
            for j in range(ny + 1):
                for i in range(nx + 1):
                    if ((face == "xmin" and i == 0) or (face == "xmax" and i == nx) or
                            (face == "ymin" and j == 0) or (face == "ymax" and j == ny) or
                            (face == "zmin" and k == 0) or (face == "zmax" and k == nz)):
                        out.append(self.nid(i, j, k))
        return sorted(out)

    def cell_faces(self, i, j, k):
        """Faces of the modelled eighth touched by the cell (i, j, k), in the order of FACES."""
        touches = (i == 0, i == self.nx - 1, j == 0, j == self.ny - 1, k == 0, k == self.nz - 1)
        return [face for face, t in zip(FACES, touches) if t]

    def axis_node(self, top=True):
        """Node on the prism axis (edge x_min / y_max), at the top (z = L/2) or bottom (z = 0)."""
        return self.nid(0, self.ny, self.nz if top else 0)
