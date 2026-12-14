#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: conftest.py
# Description:
# Pytest setup for the bundled tests.
#########################################################################
"""Pytest setup: use the current interpreter (no re-exec into the cached skill environment) and import the bundled scripts."""

import os
import sys
from pathlib import Path

os.environ.setdefault("METHYLATION_QC_EVALUATION_SKIP_ENV_BOOTSTRAP", "1")
os.environ.setdefault("MPLCONFIGDIR", str(Path(os.environ.get("TMPDIR", "/tmp")) / "mqc-mplconfig"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
