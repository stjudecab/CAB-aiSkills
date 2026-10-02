from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import chipatlas_common as cc  # noqa: E402


def test_bigwig_url_template():
    url = cc.experiment_bigwig_url("hg38", "SRX123456")
    assert url == "https://chip-atlas.dbcls.jp/data/hg38/eachData/bw/SRX123456.bw"


def test_bed_url_template():
    url = cc.experiment_bed_url("hg38", "SRX123456", "1e-5")
    assert url.endswith("SRX123456.05.bed")
    assert "/bed05/" in url


def test_bisulfite_paths():
    methyl = cc.bisulfite_methyl_bigwig_url("hg38", "SRX1")
    cover = cc.bisulfite_cover_bigwig_url("hg38", "SRX1")
    assert "/bs/methyl/" in methyl
    assert "/bs/cover/" in cover
