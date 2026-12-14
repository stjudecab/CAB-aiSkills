#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
# Part of the CAB-aiSkills `colorblind-sim` skill.
# Licensed under CC BY-NC-SA 4.0 (see repository LICENSE.txt).
"""Run CBviz colorblindness simulation with optional format conversion.

Entry point. This file stays importable on old host interpreters (Python 3.6+)
so it can re-exec into the skill venv before the Python 3.10+ implementation in
``colorblind_sim_cli.py`` is imported.
"""

import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

if __name__ == "__main__":
    from skill_env import bootstrap

    bootstrap()

from colorblind_sim_cli import *  # noqa: E402,F401,F403  (re-export the CLI API)
from colorblind_sim_cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
