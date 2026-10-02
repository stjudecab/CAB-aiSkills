from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

from resolve_chipatlas_urls import MANIFEST_COLUMNS  # noqa: E402


def test_manifest_includes_genome_column():
    assert "genome" in MANIFEST_COLUMNS
    assert "url" in MANIFEST_COLUMNS


def test_qval_normalization_maps_scientific_notation():
    import chipatlas_common as cc

    assert cc.normalize_qval("1e-5") == "05"
    assert cc.normalize_qval("1E-05") == "05"
    assert cc.normalize_qval("1e-10") == "10"
