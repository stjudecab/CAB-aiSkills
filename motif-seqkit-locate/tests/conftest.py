"""Pytest configuration for motif-seqkit-locate.

Tests import the CLI module directly and never trigger the persistent-environment
bootstrap (``MOTIF_SEQKIT_LOCATE_SKIP_ENV_BOOTSTRAP=1``). End-to-end tests need
``seqkit`` and ``bedtools`` on ``PATH`` (for example via
``bash scripts/run_with_skill_env.sh python -m pytest tests -q``) and are skipped
with a clear reason otherwise.
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("MOTIF_SEQKIT_LOCATE_SKIP_ENV_BOOTSTRAP", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
