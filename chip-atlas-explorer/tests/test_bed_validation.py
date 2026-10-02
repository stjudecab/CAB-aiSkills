from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import chipatlas_common as cc  # noqa: E402


def test_rejects_malformed_bed():
    with tempfile.NamedTemporaryFile(mode="w", suffix=".bed", delete=False) as tmp:
        tmp.write("chr1\t10\t5\n")
        path = tmp.name
    with pytest.raises(ValueError):
        cc.load_bed_intervals(path)


def test_intersection_counts():
    query = [{"chrom": "chr1", "start": 10, "end": 20, "parts": ["chr1", "10", "20"]}]
    ref = [{"chrom": "chr1", "start": 15, "end": 25, "parts": ["chr1", "15", "25"]}]
    assert cc.intervals_overlap(10, 20, 15, 25, 1)
    assert not cc.intervals_overlap(10, 20, 25, 30, 1)
