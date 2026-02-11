# main.py
from __future__ import annotations

import sys

from interface_adapters.controllers.cli_controller import run_cli


if __name__ == "__main__":
    raise SystemExit(run_cli(sys.argv[1:]))
