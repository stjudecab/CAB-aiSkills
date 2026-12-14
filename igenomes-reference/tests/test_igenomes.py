#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
# Part of the CAB-aiSkills `igenomes-reference` skill.
# Licensed under CC BY-NC-SA 4.0 (see repository LICENSE.txt).
"""Offline tests for igenomes_url.py and igenomes_fetch.py.

No network access: downloads use a synthetic tarball served through ``file://``.

    python -m pytest tests -q
"""

import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS))
import igenomes_fetch  # noqa: E402
import igenomes_url  # noqa: E402


def run(script: str, *args: str) -> subprocess.CompletedProcess:
    """Run a skill script with the current interpreter."""
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)


def makeToyBundle(tmp_path: Path, evil: bool = False) -> Path:
    """Create a tiny iGenomes-shaped tarball (optionally with a path-traversal member)."""
    archive = tmp_path / "src" / "Toy_species_UCSC_toy1.tar.gz"
    archive.parent.mkdir(parents=True)
    with tarfile.open(archive, "w:gz") as tar:
        for name, data in [
            ("Toy_species/UCSC/toy1/Sequence/Bowtie2Index/genome.1.bt2", b"bt2"),
            ("Toy_species/UCSC/toy1/Sequence/WholeGenomeFasta/genome.fa", b">chrT\nACGT\n"),
        ] + ([("../escape.txt", b"bad")] if evil else []):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return archive


def test_archive_url_pattern():
    assert igenomes_url.archiveUrl("Homo_sapiens", "UCSC", "hg38") == (
        "http://igenomes.illumina.com.s3-website-us-east-1.amazonaws.com/Homo_sapiens/UCSC/hg38/Homo_sapiens_UCSC_hg38.tar.gz"
    )


def test_aws_urls_file_and_folder():
    single = igenomes_url.awsUrls("Mus_musculus", "UCSC", "mm10", "Sequence/Bowtie2Index/genome.1.bt2")
    assert single["s3_uri"] == "s3://ngi-igenomes/igenomes/Mus_musculus/UCSC/mm10/Sequence/Bowtie2Index/genome.1.bt2"
    assert " cp " in single["aws_command"] and "--no-sign-request" in single["aws_command"]
    folder = igenomes_url.awsUrls("Mus_musculus", "UCSC", "mm10", "Sequence/Bowtie2Index")
    assert folder["s3_uri"].endswith("/Sequence/Bowtie2Index/") and " sync " in folder["aws_command"]


def test_bowtie2_prefix():
    prefix = igenomes_url.bowtie2IndexPrefix(Path("/refs"), "Homo_sapiens", "UCSC", "hg38")
    assert prefix.as_posix() == "/refs/Homo_sapiens/UCSC/hg38/Sequence/Bowtie2Index/genome"


def test_catalog_lists_all_rows():
    rows = igenomes_url.loadCatalog(SKILL_DIR / "assets" / "igenomes-catalog.tsv")
    assert len(rows) >= 20
    assert {"species_dir", "source", "build", "archive_size", "aws_mirror", "notes"} <= set(rows[0])
    result = run("igenomes_url.py", "--list-catalog")
    assert result.returncode == 0 and len(result.stdout.splitlines()) == len(rows)


def test_url_cli_json_without_probe():
    result = run("igenomes_url.py", "--species-dir", "Homo_sapiens", "--source", "UCSC", "--build", "hg38", "--json", "--extract-root", "/refs")
    record = json.loads(result.stdout)
    assert record["archive_url"].endswith("Homo_sapiens_UCSC_hg38.tar.gz")
    assert "http_status" not in record


def test_fetch_dry_run_downloads_nothing(tmp_path):
    archive = makeToyBundle(tmp_path)
    dest = tmp_path / "refs"
    runDir = tmp_path / "run"
    result = run("igenomes_fetch.py", "--url", archive.as_uri(), "--dest", str(dest), "--outputDir", str(runDir))
    assert result.returncode == 0, result.stderr
    assert not dest.exists()
    meta = json.loads((runDir / "run_metadata.json").read_text())
    assert meta["summary"]["status"] == "dry_run"
    assert meta["summary"]["content_length"] == archive.stat().st_size
    assert (runDir / "logs" / "igenomes_fetch.log").is_file() and (runDir / "logs" / "commands.log").is_file()


def test_fetch_confirmed_extracts_and_finds_index(tmp_path):
    archive = makeToyBundle(tmp_path)
    dest = tmp_path / "refs"
    runDir = tmp_path / "run"
    result = run("igenomes_fetch.py", "--url", archive.as_uri(), "--dest", str(dest), "--outputDir", str(runDir),
                 "--confirmDownload", "--agentRequest", "fetch the toy bundle")
    assert result.returncode == 0, result.stderr
    assert (dest / "Toy_species/UCSC/toy1/Sequence/Bowtie2Index/genome.1.bt2").is_file()
    assert not (dest / archive.name).exists(), "archive should be removed without --keep-archive"
    meta = json.loads((runDir / "run_metadata.json").read_text())
    assert meta["summary"]["status"] == "success"
    assert meta["summary"]["bowtie2_index_prefix"].endswith("Toy_species/UCSC/toy1/Sequence/Bowtie2Index/genome")
    assert (runDir / "agent_request.txt").read_text().strip() == "fetch the toy bundle"


def test_fetch_rejects_path_traversal(tmp_path):
    archive = makeToyBundle(tmp_path, evil=True)
    dest = tmp_path / "refs"
    result = run("igenomes_fetch.py", "--url", archive.as_uri(), "--dest", str(dest), "--outputDir", str(tmp_path / "run"), "--confirmDownload")
    assert result.returncode == 1
    assert "unsafe member" in result.stderr
    assert not (tmp_path / "escape.txt").exists()


def test_fetch_missing_source_args(tmp_path):
    result = run("igenomes_fetch.py", "--dest", str(tmp_path / "refs"), "--outputDir", str(tmp_path / "run"))
    assert result.returncode == 1
    assert "--url" in result.stderr


def test_unsafe_members_helper(tmp_path):
    archive = makeToyBundle(tmp_path, evil=True)
    with tarfile.open(archive, "r:gz") as tar:
        assert igenomes_fetch.unsafeMembers(tar, tmp_path / "refs") == ["../escape.txt"]
