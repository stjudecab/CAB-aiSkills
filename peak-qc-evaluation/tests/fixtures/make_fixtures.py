#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: make_fixtures.py
# Description:
# Regenerate the synthetic, non-CAB input fixtures used by tests/test_pqc_inputs_universal.py.
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""Regenerate the synthetic, non-CAB input fixtures used by tests/test_pqc_inputs_universal.py.

All data are simulated (fixed seeds); no real sample is involved. Two layouts are written next to this file:

``nfcore_chipseq_like/``
    A CTCF ChIP-seq run laid out like nf-core/chipseq output: MACS2 ``<sample>_peaks.narrowPeak`` files (plus
    ``*_summits.bed`` that must be ignored), ``<sample>.bigWig`` tracks, a MultiQC general-statistics export with
    MultiQC-style headers, a ``pipeline_info/`` marker and a ``manifest.tsv``. Three IP replicates and one input.
``handmade_cutrun/``
    A hand-made CUT&RUN H3K27me3 run: SEACR ``*.stringent.bed`` and ``*.relaxed.bed`` per sample, an IgG, and a CSV
    metrics table with free-form headers ('Total Reads', 'Alignment Rate', 'Duplication Fraction', 'FRiP (%)').

Usage (needs numpy and pyBigWig): ``python tests/fixtures/make_fixtures.py``
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CHROMS = {"chr1": 2_000_000, "chr2": 1_000_000}
STEP = 500  # bigWig entry width (bp); equals the default TF bin width of the replicate analysis


def write_bigwig(path: Path, signal: dict[str, np.ndarray]) -> None:
    """Write fixed-step bigWig entries.

    Args:
        path (Path): Output bigWig.
        signal (dict[str, np.ndarray]): Per-chromosome values, one per STEP-bp bin.
    """
    import pyBigWig

    path.parent.mkdir(parents=True, exist_ok=True)
    bw = pyBigWig.open(str(path), "w")
    bw.addHeader(list(CHROMS.items()))
    for c, n in CHROMS.items():
        starts = np.arange(0, n, STEP, dtype=np.int64)
        bw.addEntries([c] * len(starts), [int(s) for s in starts], ends=[int(s + STEP) for s in starts],
                      values=[round(float(v), 3) for v in signal[c][: len(starts)]])
    bw.close()


def simulate(peaks: dict[str, np.ndarray], seed: int, amp: float) -> dict[str, np.ndarray]:
    """Simulate background plus enrichment at peak bins.

    Args:
        peaks (dict[str, np.ndarray]): Peak bin indices per chromosome.
        seed (int): Noise seed.
        amp (float): Enrichment amplitude.

    Returns:
        dict[str, np.ndarray]: Signal per bin.
    """
    rng = np.random.default_rng(seed)
    out = {}
    for c, n in CHROMS.items():
        s = rng.gamma(2.0, 0.25, n // STEP)
        for p in peaks.get(c, []):
            s[p:p + 2] += amp * (0.7 + 0.6 * rng.random())
        out[c] = s
    return out


def narrowpeak_lines(peaks: dict[str, np.ndarray], seed: int) -> str:
    """Format peak bins as narrowPeak lines (score columns decreasing with rank).

    Args:
        peaks (dict[str, np.ndarray]): Peak bin indices per chromosome.
        seed (int): Seed for the score jitter.

    Returns:
        str: narrowPeak text.
    """
    rng = np.random.default_rng(seed)
    lines = []
    k = 0
    for c in CHROMS:
        for p in sorted(peaks[c]):
            start = int(p) * STEP
            lines.append(f"{c}\t{start}\t{start + 2 * STEP}\tpeak_{k}\t{int(500 - k)}\t.\t{6 + rng.random():.3f}\t{30 - 0.1 * k:.3f}\t{25 - 0.1 * k:.3f}\t{STEP}")
            k += 1
    return "\n".join(lines) + "\n"


def make_nfcore_chipseq_like() -> None:
    """Write the nf-core/chipseq-like CTCF fixture."""
    root = HERE / "nfcore_chipseq_like"
    rng = np.random.default_rng(7)
    true_peaks = {c: rng.choice(n // STEP - 4, 60, replace=False) for c, n in CHROMS.items()}
    (root / "pipeline_info").mkdir(parents=True, exist_ok=True)
    (root / "pipeline_info" / "execution_trace.txt").write_text("task_id\tname\tstatus\n1\tMACS2_CALLPEAK\tCOMPLETED\n")
    pdir = root / "bwa" / "merged_library" / "macs2" / "narrow_peak"
    pdir.mkdir(parents=True, exist_ok=True)
    bdir = root / "bwa" / "merged_library" / "bigwig"
    reps = {"WT_CTCF_REP1": 11, "WT_CTCF_REP2": 12, "WT_CTCF_REP3": 13}
    for name, seed in reps.items():
        keep = {c: v[rng.random(len(v)) > 0.1] for c, v in true_peaks.items()}  # each replicate misses ~10% of peaks
        (pdir / f"{name}_peaks.narrowPeak").write_text(narrowpeak_lines(keep, seed))
        (pdir / f"{name}_summits.bed").write_text("chr1\t100\t101\tsummit_0\t30\n")
        write_bigwig(bdir / f"{name}.bigWig", simulate(true_peaks, seed, 25.0))
    write_bigwig(bdir / "WT_INPUT_REP1.bigWig", simulate({}, 14, 0.0))
    # MultiQC general statistics: one row per tool input (FastQC per read file, samtools/picard/phantompeakqualtools per library).
    hdr = ["Sample", "FastQC_mqc-generalstats-fastqc-total_sequences", "Samtools_mqc-generalstats-samtools-flagstat_total",
           "Samtools_mqc-generalstats-samtools-mapped_passed", "Picard_mqc-generalstats-picard-PERCENT_DUPLICATION",
           "phantompeakqualtools_mqc-generalstats-phantompeakqualtools-Estimated_Fragment_Length_bp",
           "phantompeakqualtools_mqc-generalstats-phantompeakqualtools-NSC", "phantompeakqualtools_mqc-generalstats-phantompeakqualtools-RSC",
           "FRiP_mqc-generalstats-frip-frip_score"]
    rows = []
    stats = {"WT_CTCF_REP1": (31_000_000, 30_100_000, 0.081, 210, 1.21, 1.35, 0.061),
             "WT_CTCF_REP2": (28_500_000, 27_700_000, 0.094, 205, 1.18, 1.22, 0.055),
             "WT_CTCF_REP3": (33_200_000, 32_000_000, 0.077, 215, 1.25, 1.41, 0.064),
             "WT_INPUT_REP1": (35_000_000, 34_100_000, 0.052, 180, 1.02, 0.45, 0.004)}
    for name, (tot, mapped, dup, fl, nsc, rsc, frip) in stats.items():
        rows.append([f"{name}_T1_R1", str(tot // 2), "", "", "", "", "", "", ""])
        rows.append([f"{name}_T1_R2", str(tot // 2), "", "", "", "", "", "", ""])
        rows.append([name, "", str(tot), str(mapped), f"{dup}", str(fl), f"{nsc}", f"{rsc}", f"{frip}"])
    mq = root / "multiqc" / "multiqc_data"
    mq.mkdir(parents=True, exist_ok=True)
    (mq / "multiqc_general_stats.txt").write_text("\t".join(hdr) + "\n" + "\n".join("\t".join(r) for r in rows) + "\n")
    manifest = ["sample\tcondition\treplicate\tantibody\tassay\tpeaks\tbigwig\tcontrol\tis_control\tusable_fragments"]
    usable = {"WT_CTCF_REP1": 26_000_000, "WT_CTCF_REP2": 24_100_000, "WT_CTCF_REP3": 28_900_000, "WT_INPUT_REP1": 31_500_000}
    for i, name in enumerate(reps, 1):
        manifest.append(f"{name}\tWT\t{i}\tCTCF\tChIP-seq\tbwa/merged_library/macs2/narrow_peak/{name}_peaks.narrowPeak\t"
                        f"bwa/merged_library/bigwig/{name}.bigWig\tWT_INPUT_REP1\tno\t{usable[name]}")
    manifest.append(f"WT_INPUT_REP1\tWT\t1\tInput\tChIP-seq\t\tbwa/merged_library/bigwig/WT_INPUT_REP1.bigWig\t\tyes\t{usable['WT_INPUT_REP1']}")
    (root / "manifest.tsv").write_text("\n".join(manifest) + "\n")


def make_handmade_cutrun() -> None:
    """Write the hand-made CUT&RUN / SEACR fixture (no bigWigs)."""
    root = HERE / "handmade_cutrun"
    sdir = root / "seacr"
    sdir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(21)
    domains = [(c, int(s)) for c, n in CHROMS.items() for s in rng.choice(n // 20_000 - 2, 25, replace=False) * 20_000]
    for name, keep in (("H3K27me3_rep1", 0.9), ("H3K27me3_rep2", 0.85), ("IgG_rep1", 0.0)):
        lines_s, lines_r = [], []
        for c, s in domains:
            if rng.random() < keep:
                lines_s.append(f"{c}\t{s}\t{s + 15_000}\t{rng.integers(200, 900)}\t{rng.integers(5, 40)}\t{c}:{s + 5000}-{s + 5200}")
                lines_r.append(f"{c}\t{s - 2000}\t{s + 17_000}\t{rng.integers(200, 900)}\t{rng.integers(5, 40)}\t{c}:{s + 5000}-{s + 5200}")
        if name.startswith("IgG"):
            lines_s = lines_s[:3] or ["chr1\t500000\t501000\t12\t3\tchr1:500400-500500"]
            lines_r = lines_s
        (sdir / f"{name}.seacr.peaks.stringent.bed").write_text("\n".join(lines_s) + "\n")
        (sdir / f"{name}.seacr.peaks.relaxed.bed").write_text("\n".join(lines_r) + "\n")
    (root / "metrics.csv").write_text(
        "Sample,Total Reads,Alignment Rate,Duplication Fraction,Usable Reads,FRiP (%)\n"
        "H3K27me3_rep1,9200000,96.1,0.12,7600000,38.5\n"
        "H3K27me3_rep2,8700000,95.4,0.15,7100000,34.9\n"
        "IgG_rep1,6100000,93.8,0.31,3900000,2.1\n")


if __name__ == "__main__":
    make_nfcore_chipseq_like()
    make_handmade_cutrun()
    print(f"fixtures written under {HERE}")
