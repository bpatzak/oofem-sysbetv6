"""Allows running the command line interface as python -m sysbet."""
import sys

from .cli import main

sys.exit(main())
