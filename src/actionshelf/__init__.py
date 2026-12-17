# SPDX-License-Identifier: Apache-2.0
"""actionshelf: pick the workflows a repository needs from a catalog, and keep them current."""

__version__ = "0.1.1"


def main() -> None:
    """Run the command line and exit with its status (the `actionshelf` script)."""
    import sys

    from actionshelf.cli import main as _main

    sys.exit(_main())
