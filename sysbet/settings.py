"""Application settings: OOFEM executable and working directory.

The settings are stored as JSON in ``~/.config/sysbet/settings.json`` (or in
``$XDG_CONFIG_HOME/sysbet``).  The OOFEM executable is resolved in this order:

1. environment variable ``OOFEM_EXE``,
2. ``oofem_exe`` in the settings file,
3. ``oofem`` found on PATH.

Note: the analysis uses the DSS sparse solver (lstype 4, smtype 8 in the mechanical
input), so the OOFEM build must be configured with USE_DSS=ON.
"""
import json
import os
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path


def config_dir():
    """Directory of the settings file."""
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "sysbet"


@dataclass
class Settings:
    oofem_exe: str = ""            # empty = resolve from OOFEM_EXE or PATH
    workdir: str = str(Path.home() / "sysbet-runs")   # run directories are created here

    def resolve_oofem(self):
        """Path of the OOFEM executable, or None if it cannot be found."""
        for candidate in (os.environ.get("OOFEM_EXE"), self.oofem_exe):
            if candidate and Path(candidate).is_file():
                return str(candidate)
        return shutil.which("oofem")

    @classmethod
    def load(cls, path=None):
        """Loads the settings; missing file or unknown keys give defaults."""
        path = Path(path) if path else config_dir() / "settings.json"
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            return cls()
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def save(self, path=None):
        path = Path(path) if path else config_dir() / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2))
