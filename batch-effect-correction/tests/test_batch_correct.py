#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
# Part of the CAB-aiSkills `batch-effect-correction` skill.
# Licensed under CC BY-NC-SA 4.0 (see repository LICENSE.txt).
"""Tests for scripts/batch_correct.py and scripts/batch_correct.R on bundled synthetic data.

Run inside the skill environment:

    BATCH_EFFECT_CORRECTION_SKIP_ENV_BOOTSTRAP=1 \
      "$(bash scripts/ensure_env.sh --print-python)" -m pytest tests -q

Tests that need InMoose or Rscript + sva skip with a reason when absent.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pd = pytest.importorskip("pandas")
np = pytest.importorskip("numpy")

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPT_PY = SKILL_DIR / "scripts" / "batch_correct.py"
SCRIPT_R = SKILL_DIR / "scripts" / "batch_correct.R"
COUNTS = SKILL_DIR / "examples" / "synthetic_counts.tsv"
META = SKILL_DIR / "examples" / "sample_metadata.tsv"
POSITIONAL = SKILL_DIR / "examples" / "positional_design.tsv"

sys.path.insert(0, str(SKILL_DIR / "scripts"))
import batch_correct  # noqa: E402


def envWithSkip() -> dict:
    """Return a subprocess environment that skips the persistent-env bootstrap."""
    env = os.environ.copy()
    env["BATCH_EFFECT_CORRECTION_SKIP_ENV_BOOTSTRAP"] = "1"
    return env


def hasInmoose() -> bool:
    """Return True when InMoose is importable."""
    try:
        import inmoose  # noqa: F401
    except ImportError:
        return False
    return True


def hasRBackend() -> bool:
    """Return True when Rscript with sva, limma and optparse is available."""
    rscript = shutil.which("Rscript")
    if not rscript:
        return False
    probe = subprocess.run(
        [rscript, "-e", "suppressPackageStartupMessages({library(sva);library(limma);library(optparse)})"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return probe.returncode == 0


def runPy(tmp_path: Path, *extra: str) -> subprocess.CompletedProcess:
    """Run batch_correct.py on the bundled example with extra flags."""
    out = tmp_path / "corrected.tsv"
    cmd = [sys.executable, str(SCRIPT_PY), "-i", str(COUNTS), "-m", str(META), "-o", str(out), *extra]
    return subprocess.run(cmd, env=envWithSkip(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)


def batchGap(frame) -> float:
    """Mean absolute runA-vs-runB difference of per-feature log2 means within control samples."""
    logs = np.log2(frame[["s1", "s2", "s5", "s6"]] + 1.0)
    return float((logs[["s1", "s2"]].mean(axis=1) - logs[["s5", "s6"]].mean(axis=1)).abs().mean())


def test_help_runs():
    result = subprocess.run([sys.executable, str(SCRIPT_PY), "--help"], env=envWithSkip(), stdout=subprocess.PIPE, universal_newlines=True)
    assert result.returncode == 0
    assert "--method" in result.stdout and "--outputDir" in result.stdout


def test_load_matrix_rejects_non_numeric(tmp_path):
    bad = tmp_path / "bad.tsv"
    bad.write_text("feature_id\ta\tb\nf1\t1\tNA\nf2\t3\t4\n")
    with pytest.raises(ValueError, match="non-numeric or empty"):
        batch_correct.loadMatrix(bad, 0, "\t")


def test_load_metadata_positional_renames_columns():
    meta = batch_correct.loadMetadata(POSITIONAL, "sample", "batch", "group", "contrast", "diffpeak", "\t")
    assert list(meta.columns[:4]) == ["contrast", "batch", "group", "sample"]


def test_missing_batch_column_is_reported(tmp_path):
    meta = tmp_path / "meta.tsv"
    meta.write_text("sample\tgroup\ns1\tcontrol\n")
    with pytest.raises(ValueError, match="missing required column 'batch'"):
        batch_correct.loadMetadata(meta, "sample", "batch", "group", "contrast", "standard", "\t")


def test_single_batch_fails(tmp_path):
    meta = tmp_path / "meta.tsv"
    rows = ["sample\tbatch\tgroup"] + [f"s{i}\trunA\tcontrol" for i in range(1, 9)]
    meta.write_text("\n".join(rows) + "\n")
    out = tmp_path / "o.tsv"
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PY), "-i", str(COUNTS), "-m", str(meta), "-o", str(out)],
        env=envWithSkip(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
    )
    assert result.returncode == 1
    assert "batch levels" in result.stderr


@pytest.mark.skipif(not hasInmoose(), reason="InMoose not installed; run bash scripts/ensure_env.sh")
def test_python_combat_on_counts_reduces_batch_gap(tmp_path):
    result = runPy(tmp_path, "--data-scale", "counts")
    assert result.returncode == 0, result.stderr
    raw = pd.read_csv(COUNTS, sep="\t", index_col=0)
    corrected = pd.read_csv(tmp_path / "corrected.tsv", sep="\t", index_col=0)
    assert corrected.shape == raw.shape
    assert list(corrected.columns) == list(raw.columns)
    assert (corrected.values >= 0).all()
    assert np.issubdtype(corrected.values.dtype, np.integer)
    assert batchGap(corrected) < batchGap(raw)
    assert (tmp_path / "logs" / "batch_correct.log").is_file()


@pytest.mark.skipif(not hasInmoose(), reason="InMoose not installed; run bash scripts/ensure_env.sh")
def test_python_combat_seq_positional_design(tmp_path):
    out = tmp_path / "seq.tsv"
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PY), "-i", str(COUNTS), "-m", str(POSITIONAL), "--design-format", "diffpeak",
         "--method", "combat_seq", "--data-scale", "counts", "-o", str(out)],
        env=envWithSkip(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
    )
    assert result.returncode == 0, result.stderr
    corrected = pd.read_csv(out, sep="\t", index_col=0)
    assert np.issubdtype(corrected.values.dtype, np.integer)
    assert batchGap(corrected) < batchGap(pd.read_csv(COUNTS, sep="\t", index_col=0))


@pytest.mark.skipif(not (hasInmoose() and hasRBackend()), reason="needs both InMoose and Rscript with sva/limma")
def test_python_and_r_combat_seq_full_agree(tmp_path):
    pyOut = tmp_path / "py.tsv"
    rOut = tmp_path / "r.tsv"
    py = subprocess.run(
        [sys.executable, str(SCRIPT_PY), "-i", str(COUNTS), "-m", str(META), "-o", str(pyOut),
         "--method", "combat_seq", "--data-scale", "counts", "--full-mod"],
        env=envWithSkip(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
    )
    assert py.returncode == 0, py.stderr
    r = subprocess.run(
        [shutil.which("Rscript"), str(SCRIPT_R), "-i", str(COUNTS), "-m", str(META), "-o", str(rOut), "--method", "combatSeq_full"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
    )
    assert r.returncode == 0, r.stderr
    pyDf = pd.read_csv(pyOut, sep="\t", index_col=0)
    rDf = pd.read_csv(rOut, sep="\t", index_col=0)
    # Integer counts after rounding: allow off-by-one from floating-point differences.
    assert (pyDf - rDf).abs().max().max() <= 1


@pytest.mark.skipif(not hasRBackend(), reason="Rscript with sva/limma/optparse not available")
@pytest.mark.parametrize("method", ["combat", "limma", "combatSeq", "combatSeq_full"])
def test_r_methods_run(tmp_path, method):
    out = tmp_path / f"{method}.tsv"
    r = subprocess.run(
        [shutil.which("Rscript"), str(SCRIPT_R), "-i", str(COUNTS), "-m", str(META), "-o", str(out), "--method", method],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
    )
    assert r.returncode == 0, r.stderr
    corrected = pd.read_csv(out, sep="\t", index_col=0)
    raw = pd.read_csv(COUNTS, sep="\t", index_col=0)
    assert corrected.shape == raw.shape
    assert batchGap(corrected) < batchGap(raw)
