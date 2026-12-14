#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
# Part of the CAB-aiSkills `merge-bigwig-average` skill.
# Licensed under CC BY-NC-SA 4.0 (see repository LICENSE.txt).
"""Tests for merge_bigwig_average.py and merge_bigwig.sh on bundled toy bedGraphs.

Run inside the skill environment:

    PREFIX="$(bash scripts/ensure_env.sh --print-prefix)"
    PATH="$PREFIX/bin:$PATH" MERGE_BIGWIG_AVERAGE_SKIP_ENV_BOOTSTRAP=1 "$PREFIX/bin/python" -m pytest tests -q

End-to-end tests skip when the UCSC utilities are not on PATH / UCSC_BINDIR.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_DIR / "scripts"
EXAMPLES = SKILL_DIR / "examples"
sys.path.insert(0, str(SCRIPTS))
import merge_bigwig_average as mba  # noqa: E402

HAS_UCSC = all(mba.resolveUcscTool(t) for t in mba.UCSC_TOOLS)
needsUcsc = pytest.mark.skipif(not HAS_UCSC, reason="UCSC bigWigMerge/bedGraphToBigWig/bigWigInfo not found; run bash scripts/ensure_env.sh")


def envWithSkip() -> dict:
    """Return a subprocess environment that skips the persistent-env bootstrap."""
    env = os.environ.copy()
    env["MERGE_BIGWIG_AVERAGE_SKIP_ENV_BOOTSTRAP"] = "1"
    return env


def makeBigwigs(tmp_path: Path) -> list:
    """Convert the bundled toy bedGraphs into bigWigs under *tmp_path*."""
    tool = mba.resolveUcscTool("bedGraphToBigWig")
    paths = []
    for name in ("rep1", "rep2"):
        out = tmp_path / f"{name}.bw"
        subprocess.run([tool, str(EXAMPLES / f"{name}.bedGraph"), str(EXAMPLES / "toy.chrom.sizes"), str(out)], check=True)
        paths.append(out)
    return paths


def runWrapper(*args: str) -> subprocess.CompletedProcess:
    """Run merge_bigwig_average.py with bootstrap disabled."""
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "merge_bigwig_average.py"), *args],
        env=envWithSkip(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
    )


def test_help():
    result = runWrapper("--help")
    assert result.returncode == 0
    assert "--chromSizes" in result.stdout and "--runId" in result.stdout


def test_shell_help_exits_zero():
    result = subprocess.run(["bash", str(SCRIPTS / "merge_bigwig.sh"), "-h"], stdout=subprocess.PIPE, universal_newlines=True)
    assert result.returncode == 0
    assert "SYNOPSIS" in result.stdout


@pytest.mark.parametrize("assembly", ["hg38", "hg19", "mm10", "mm9"])
def test_bundled_chrom_sizes_resolve_and_validate(assembly):
    path = mba.resolveChromSizes(assembly)
    assert path.endswith(f"{assembly}.chrom.sizes")
    assert mba.validateChromSizes(path) > 20


def test_chrom_sizes_auto_and_missing():
    assert mba.resolveChromSizes("auto") == "auto"
    with pytest.raises(FileNotFoundError, match="bundled assembly"):
        mba.resolveChromSizes("notAnAssembly")


def test_rejects_single_input(tmp_path):
    one = tmp_path / "a.bw"
    one.write_bytes(b"x")
    result = runWrapper("--output", str(tmp_path / "run" / "m.bw"), "--chromSizes", "auto", "--inputs", str(one))
    assert result.returncode == 1
    assert "at least two" in result.stderr


@needsUcsc
@pytest.mark.parametrize("chromSizes", ["auto", "toy"])
def test_end_to_end_mean(tmp_path, chromSizes):
    rep1, rep2 = makeBigwigs(tmp_path)
    runDir = tmp_path / "merge-bigwig-average-20261214T000000Z"
    sizes = "auto" if chromSizes == "auto" else str(EXAMPLES / "toy.chrom.sizes")
    result = runWrapper(
        "--output", str(runDir / "merged.bw"), "--chromSizes", sizes, "--inputs", str(rep1), str(rep2),
        "--runId", "20261214T000000Z", "--agentRequest", "average the toy replicates",
    )
    assert result.returncode == 0, result.stderr
    meta = json.loads((runDir / "run_metadata.json").read_text())
    info = meta["summary"]["output_bigwiginfo"]
    # Means per covered interval: 3, 6, 5, 3 (chrT1, 1 kb each) and 0.5 (chrT2, 500 bp).
    assert info["basesCovered"] == "4500"
    assert abs(float(info["mean"]) - 17250 / 4500) < 1e-4
    assert float(info["max"]) == pytest.approx(6.0)
    assert float(info["min"]) == pytest.approx(0.5)
    assert meta["skill"] == "merge-bigwig-average"
    assert (runDir / "logs" / "merge_bigwig_average.log").is_file()
    assert (runDir / "logs" / "commands.log").is_file()
    assert (runDir / "agent_request.txt").read_text().strip() == "average the toy replicates"
    assert (runDir / "merged.bw.chromSizes.txt").is_file() == (chromSizes == "auto")


@needsUcsc
def test_refuses_overwrite(tmp_path):
    rep1, rep2 = makeBigwigs(tmp_path)
    out = tmp_path / "run" / "merged.bw"
    assert runWrapper("--output", str(out), "--chromSizes", "auto", "--inputs", str(rep1), str(rep2)).returncode == 0
    second = runWrapper("--output", str(out), "--chromSizes", "auto", "--inputs", str(rep1), str(rep2))
    assert second.returncode == 1
    assert "--overwrite" in second.stderr
