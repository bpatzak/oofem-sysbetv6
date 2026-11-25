"""Study definition: specimens and analysis parameters.

A :class:`Study` holds the specimens (prisms that differ only in their dimensions) and the
parameters shared by all of them.  The shared parameters are the package defaults
(sysbet/defaults/prism_tm.toml and prism_sm.toml) modified by the override dicts
``tm_overrides`` and ``sm_overrides``.  The overrides are the place where further
parameters (e.g. C1, rh_env, times, material constants) can be exposed to the user later,
without touching the generators.

:meth:`Study.configs_for` returns the complete transport and mechanical configurations of
one specimen; the specimen dimensions always override ``size`` in both, so the transport
and mechanical meshes of a specimen are always the same.
"""
import copy
import json
import re
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path

DEFAULTS_DIR = Path(__file__).resolve().parent / "defaults"

#: Input file names used in every run directory (the staggered master refers to them).
TM_INPUT = "Prism-tm.in"
SM_INPUT = "Prism-sm.in"
MASTER_INPUT = "Prism-tmsm.in"


@dataclass
class Specimen:
    """One prism: full dimensions a x b x L in metres (L is the height, along z)."""
    name: str
    a: float
    b: float
    L: float
    enabled: bool = True

    @property
    def size(self):
        return [self.a, self.b, self.L]

    @property
    def half_height(self):
        """L/2: the axis-top node displacement divided by it gives the strain."""
        return self.L / 2

    @property
    def dirname(self):
        """Directory-safe version of the name (used for the run directory)."""
        return re.sub(r"[^\w.-]+", "_", self.name).strip("._") or "specimen"


def default_specimens():
    """The two default sizes: 100x100x400 mm and 150x150x700 mm."""
    return [Specimen("small 100x100x400", 0.10, 0.10, 0.40),
            Specimen("large 150x150x700", 0.15, 0.15, 0.70)]


def load_defaults():
    """Returns fresh copies of the default (tm, sm) configuration dicts."""
    with open(DEFAULTS_DIR / "prism_tm.toml", "rb") as f:
        tm = tomllib.load(f)
    with open(DEFAULTS_DIR / "prism_sm.toml", "rb") as f:
        sm = tomllib.load(f)
    return tm, sm


def deep_merge(base, overrides):
    """Returns base updated recursively by overrides (nested dicts merged, others replaced)."""
    out = copy.deepcopy(base)
    for k, v in overrides.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


@dataclass
class Study:
    """Specimens, shared parameter overrides, options and experimental data files."""
    specimens: list = field(default_factory=default_specimens)
    vtk: bool = False                  # write VTK output in both sub-problems
    tm_overrides: dict = field(default_factory=dict)
    sm_overrides: dict = field(default_factory=dict)
    experiments: list = field(default_factory=list)   # paths of experimental CSV files
    # experimental series assigned to a specimen (drawn in its colour for comparison):
    # "<csv path>::<series label>" -> specimen name
    experiment_links: dict = field(default_factory=dict)

    def enabled_specimens(self):
        return [s for s in self.specimens if s.enabled]

    def configs_for(self, specimen):
        """Complete (tm, sm) configuration dicts for one specimen."""
        tm, sm = load_defaults()
        tm = deep_merge(tm, self.tm_overrides)
        sm = deep_merge(sm, self.sm_overrides)
        for cfg, name in ((tm, TM_INPUT), (sm, SM_INPUT)):
            cfg["size"] = specimen.size
            cfg["output"] = name
            cfg["vtk"] = self.vtk
        return tm, sm

    def nsteps(self):
        """Number of solution steps (the transport time list defines them)."""
        tm = deep_merge(load_defaults()[0], self.tm_overrides)
        return len(tm["times"])

    # ------------------------------------------------------------------ persistence
    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, d):
        d = dict(d)
        d["specimens"] = [Specimen(**s) for s in d.get("specimens", [])]
        return cls(**d)

    def save(self, path):
        """Saves the study as JSON."""
        Path(path).write_text(json.dumps(self.to_dict(), indent=2))

    @classmethod
    def load(cls, path):
        """Loads a study saved by :meth:`save`."""
        return cls.from_dict(json.loads(Path(path).read_text()))
