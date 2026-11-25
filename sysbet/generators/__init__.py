"""Generators of OOFEM input files for the drying prism.

prism_mesh  shared uniform mesh of one eighth of the prism
prism_tm    moisture transport input (transienttransport)
prism_sm    mechanical input (nonlinearstatic)
staggered   master input coupling both (StaggeredProblem)
"""
from .prism_sm import build_sm
from .prism_tm import build_tm
from .staggered import build_staggered

__all__ = ["build_tm", "build_sm", "build_staggered"]
