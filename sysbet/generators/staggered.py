"""Master input of the staggered hygro-mechanical analysis (see template/Prism-tmsm.in)."""


def build_staggered(tm_input, sm_input, output="Prism-tmsm.out",
                    description="Hygro-mechanical behavior"):
    """Returns the text of the StaggeredProblem input.

    The transport problem (prob1) is solved first in every step and defines the time
    steps (timeDefinedByProb 1); nsteps of the master is therefore only formal.  The
    mechanical problem (prob2) takes the humidity field exported by the transport problem.
    """
    return (f"{output}\n{description}\n"
            f'StaggeredProblem nsteps 4 timeDefinedByProb 1 prob1 "{tm_input}" '
            f'prob2 "{sm_input}"\n')
