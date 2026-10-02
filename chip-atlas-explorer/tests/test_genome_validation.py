from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import chipatlas_common as cc  # noqa: E402


def test_rejects_empty_genome():
    client = cc.ChipAtlasHTTPClient()
    with patch.object(client, "get_genomes", return_value=["hg38", "hg19"]):
        with pytest.raises(cc.GenomeValidationError):
            client.validate_genome("")


def test_rejects_unknown_genome():
    client = cc.ChipAtlasHTTPClient()
    with patch.object(client, "get_genomes", return_value=["hg38"]):
        with pytest.raises(cc.GenomeValidationError):
            client.validate_genome("mm10")


def test_accepts_known_genome():
    client = cc.ChipAtlasHTTPClient()
    with patch.object(client, "get_genomes", return_value=["hg38", "hg19"]):
        assert client.validate_genome("hg38") == "hg38"
