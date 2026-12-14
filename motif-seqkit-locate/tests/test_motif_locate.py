"""Tests for scripts/motif_locate.py.

Coordinate expectations were derived by hand from ``examples/synthetic_genome.fa``
(1-based inclusive positions -> BED 0-based half-open) and, when seqkit is
installed, are also checked against ``seqkit locate --bed`` output.
"""

import io
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import motif_locate as ml

SKILL_DIR = Path(__file__).resolve().parents[1]
FASTA = SKILL_DIR / "examples" / "synthetic_genome.fa"
MOTIFS = SKILL_DIR / "examples" / "motifs.fa"

# Hand-made seqkit locate TSV (1-based, inclusive) for the synthetic genome.
SEQKIT_TSV = """seqID\tpatternName\tpattern\tstrand\tstart\tend\tmatched
chrA\tGATA_like\tWGATAR\t+\t5\t10\tTGATAA
chrA\tGATA_like\tWGATAR\t-\t16\t21\tTGATAA
chrA\tEcoRI\tGAATTC\t+\t25\t30\tGAATTC
chrA\tEcoRI\tGAATTC\t-\t25\t30\tGAATTC
chrB\tGATA_like\tWGATAR\t+\t2\t7\ttgatag
chrB\tGATA_like\tWGATAR\t-\t19\t24\ttgatag
chrB\tEcoRI\tGAATTC\t+\t26\t31\tGAATTC
chrB\tEcoRI\tGAATTC\t-\t26\t31\tGAATTC
"""

EXPECTED_SORTED_BED = [
    "chrA\t4\t10\tGATA_like\t0\t+",
    "chrA\t15\t21\tGATA_like\t0\t-",
    "chrA\t24\t30\tEcoRI\t0\t+",
    "chrA\t24\t30\tEcoRI\t0\t-",
    "chrB\t1\t7\tGATA_like\t0\t+",
    "chrB\t18\t24\tGATA_like\t0\t-",
    "chrB\t25\t31\tEcoRI\t0\t+",
    "chrB\t25\t31\tEcoRI\t0\t-",
]

HAVE_TOOLS = shutil.which("seqkit") is not None and shutil.which("bedtools") is not None
needsTools = pytest.mark.skipif(not HAVE_TOOLS, reason="seqkit and bedtools not on PATH; run via scripts/run_with_skill_env.sh")


def sequenceAt(fasta: Path, chrom: str, start: int, end: int) -> str:
    """Return the forward-strand sequence of a BED interval from a small FASTA."""
    records, name = {}, None
    for line in fasta.read_text().splitlines():
        if line.startswith(">"):
            name = line[1:].split()[0]
            records[name] = ""
        elif name:
            records[name] += line.strip()
    return records[chrom][start:end].upper()


def reverseComplement(sequence: str) -> str:
    """Reverse-complement a DNA string."""
    return sequence.translate(str.maketrans("ACGTN", "TGCAN"))[::-1]


def test_converter_shifts_start_only():
    rows = list(ml.seqkitRowsToBed(io.StringIO(SEQKIT_TSV)))
    assert rows[0] == ("chrA", 4, 10, "GATA_like", 0, "+")
    assert rows[1] == ("chrA", 15, 21, "GATA_like", 0, "-")
    assert sorted("\t".join(map(str, r)) for r in rows) == sorted(EXPECTED_SORTED_BED)


def test_converted_intervals_contain_the_motif_on_both_strands():
    for chrom, start, end, name, _, strand in ml.seqkitRowsToBed(io.StringIO(SEQKIT_TSV)):
        forward = sequenceAt(FASTA, chrom, start, end)
        oriented = forward if strand == "+" else reverseComplement(forward)
        if name == "EcoRI":
            assert oriented == "GAATTC"
        else:
            assert oriented[1:5] == "GATA" and oriented[0] in "AT" and oriented[5] in "AG"


def test_converter_rejects_bad_header_and_rows():
    with pytest.raises(ml.MotifLocateError):
        list(ml.seqkitRowsToBed(io.StringIO("a\tb\n")))
    bad = SEQKIT_TSV.splitlines()[0] + "\nchrA\tm\tACGT\t+\t0\t4\tACGT\n"
    with pytest.raises(ml.MotifLocateError):
        list(ml.seqkitRowsToBed(io.StringIO(bad)))


def test_motif_parsing_and_validation(tmp_path):
    assert ml.parseMotifArgument("gatc", 1) == ("gatc", "GATC")
    assert ml.parseMotifArgument("Eco=gaattc", 1) == ("Eco", "GAATTC")
    with pytest.raises(ml.MotifLocateError):
        ml.parseMotifArgument("GAT*C", 1)
    with pytest.raises(ml.MotifLocateError):
        ml.parseMotifArgument("bad name=ACGT", 1)
    with pytest.raises(ml.MotifLocateError):
        ml.collectMotifs(["X=ACGT", "X=TTTT"], None)
    assert ml.collectMotifs(None, MOTIFS) == [("GATA_like", "WGATAR"), ("EcoRI", "GAATTC")]


def test_seqkit_command_flags():
    command = ml.buildSeqkitCommand("seqkit", Path("g.fa"), Path("m.fa"), True, 4)
    assert command[:2] == ["seqkit", "locate"]
    assert {"-i", "-d", "-P"} <= set(command)
    assert "-P" not in ml.buildSeqkitCommand("seqkit", Path("g.fa"), Path("m.fa"), False, 1)


@needsTools
def test_end_to_end_matches_hand_coordinates_and_seqkit_bed(tmp_path):
    prefix = tmp_path / "run" / "hits"
    code = ml.main([
        "--fasta", str(FASTA), "--motifFile", str(MOTIFS), "--outputPrefix", str(prefix),
        "--merge", "stranded", "--runId", "20260101T000000Z",
        "--agentRequest", "find motifs", "--agentWorkflow", "test",
    ])
    assert code == 0
    bed = Path(f"{prefix}.bed").read_text().splitlines()
    assert bed == EXPECTED_SORTED_BED
    # seqkit's own BED6 output must agree with our TSV conversion.
    native = subprocess.run(
        ["seqkit", "locate", "-i", "-d", "-f", str(MOTIFS), "--bed", str(FASTA)],
        check=True, capture_output=True, text=True,
    ).stdout.splitlines()
    assert sorted(bed) == sorted(native)
    runDir = tmp_path / "run"
    for name in ("run_metadata.json", "agent_request.txt", "agent_workflow.md", "logs/commands.log",
                 "logs/motif_locate.log", "hits.summary.tsv", "hits.merged.bed", "motifs.fa"):
        assert (runDir / name).is_file(), name
    metadata = json.loads((runDir / "run_metadata.json").read_text())
    assert metadata["skill"] == "motif-seqkit-locate"
    assert metadata["run_id"] == "20260101T000000Z"
    assert metadata["summary"]["hits_per_motif"] == {"GATA_like": 4, "EcoRI": 4}
    assert metadata["tool_versions"]["seqkit"].startswith("seqkit")
    merged = Path(f"{prefix}.merged.bed").read_text().splitlines()
    assert "chrA\t24\t30\tEcoRI\t1\t+" in merged and len(merged) == 8
    summary = Path(f"{prefix}.summary.tsv").read_text().splitlines()
    assert summary[0] == "motif\tpattern\tchrom\tstrand\thits"


@needsTools
def test_positive_strand_only_and_unstranded_merge(tmp_path):
    prefix = tmp_path / "hits"
    assert ml.main([
        "--fasta", str(FASTA), "--motif", "EcoRI=GAATTC", "--onlyPositiveStrand",
        "--outputPrefix", str(prefix), "--sortTool", "bedtools", "--merge", "unstranded",
    ]) == 0
    assert Path(f"{prefix}.bed").read_text().splitlines() == [
        "chrA\t24\t30\tEcoRI\t0\t+", "chrB\t25\t31\tEcoRI\t0\t+",
    ]
    assert Path(f"{prefix}.merged.bed").read_text().splitlines()[0] == "chrA\t24\t30\tEcoRI\t1\t."
    # Re-running into the same prefix without --overwrite must fail.
    assert ml.main(["--fasta", str(FASTA), "--motif", "GAATTC", "--outputPrefix", str(prefix)]) == 2


@needsTools
def test_zero_hits_reports_motif(tmp_path):
    prefix = tmp_path / "none"
    assert ml.main(["--fasta", str(FASTA), "--motif", "Absent=ACACACACAC", "--outputPrefix", str(prefix)]) == 0
    assert Path(f"{prefix}.bed").read_text() == ""
    assert "Absent\tACACACACAC\tNA\tNA\t0" in Path(f"{prefix}.summary.tsv").read_text()


def test_missing_fasta_fails_cleanly(tmp_path):
    code = ml.main(["--fasta", str(tmp_path / "nope.fa"), "--motif", "ACGT",
                    "--outputPrefix", str(tmp_path / "x"), "--seqkit", "true"])
    assert code == 2
