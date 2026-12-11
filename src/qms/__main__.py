"""Allow running the package as ``python -m qms``."""

from qms.cli import main

import sys

if __name__ == "__main__":
    sys.exit(main())