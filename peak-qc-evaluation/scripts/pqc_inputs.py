#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: pqc_inputs.py
# Description:
# Discover and ingest results of the CAB standard report or PeakQC into one canonical table.
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""Discover and ingest peak-calling results of any pipeline into one canonical table.

Supported layouts (references/input-layouts.md)
-----------------------------------------------
universal_wrapper
    CAB standard report (auto-detected): ``Stats/*.StatsAll.dat`` per sample, ``Peaks/``,
    ``Coverage/<sample>.bw`` and an ``*.STDrep.<protocol>.html`` report.
peakqc
    CAB PeakQC delivery (auto-detected): ``Stats/summary_statistics[.extended].tsv`` (two
    column-name generations), ``Stats/FRiP_scores.tsv``, ``Peaks/``, ``Coverage/seqDepthNorm``
    and ``Coverage/spikeNorm``.
generic
    Results of any other pipeline (nf-core/chipseq, nf-core/atacseq, nf-core/cutandrun, ENCODE
    pipelines, hand-made MACS2/MACS3/SEACR runs, MultiQC exports). Routes, most reliable first:
    an explicit manifest (``--manifest``: sample, condition, replicate, target, assay, peaks,
    bigwig, bam, control), a metrics table (``--metricsTable``, column synonyms incl. MultiQC
    general statistics), or a results directory scanned for a MultiQC table, peak files and
    bigWigs named after the samples. ``--scanDir`` drafts a manifest from an unknown directory.

The output is ``samples.tsv`` (canonical columns), ``column_mapping.tsv`` and
``ingest_report.json`` (layout, route, column mapping, missing metrics, unmatched files and every
assumption made). Missing metrics are never filled in: the rules that need them are not
evaluated and the sample cannot be GOOD (INCONCLUSIVE).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

if __name__ == "__main__":  # bootstrap the cached skill environment before third-party imports
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from skill_env import bootstrap

    bootstrap()

import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pqc_common as pc  # noqa: E402
import pqc_peaks as pp  # noqa: E402

PEAK_NAME_PATTERNS = [
    # (regex on the file name after removing the sample prefix, type, mode, tier)
    (re.compile(r"\.macs2\.filter\.narrowPeak$"), "narrow", None, "HiQ"),
    (re.compile(r"\.sicer\.filter\.bed$"), "broad", None, "HiQ"),
    (re.compile(r"\.narrow_HiQ\.filter\.narrowPeak$"), "narrow", None, "HiQ"),
    (re.compile(r"\.broad_HiQ\.filter\.bed$"), "broad", None, "HiQ"),
    (re.compile(r"\.free_macs2\.filter\.narrowPeak$"), "narrow", None, "HiQ"),  # ATAC nucleosome-free fragments
    (re.compile(r"\.macs2\.filter\.broadPeak$"), "broad", None, "HiQ"),  # MACS2 --broad output (same naming as narrowPeak)
    (re.compile(r"\.broadPeak$"), "broad", None, "HiQ"),  # any other broadPeak file
]
# bigWig suffix preference per protocol (first match wins). CUT&RUN reports hold CRall (all fragments), s120bp (<120 bp,
# TF-sized) and b150bp (>150 bp, nucleosomal) tracks; the ATAC report holds nucleosome-free (.free) and nucleosomal (.nuc) tracks.
# PeakQC CUT&RUN deliveries name the spike-in track <sample>.CRall.spikein_scaled.bw.
BIGWIG_PREFERENCE = {"chip": [".bw", ".bigWig", ".bigwig"], "cutrun": [".CRall.bw", ".CRall.spikein_scaled.bw", ".bw", ".bigWig", ".bigwig"],
                     "cuttag": [".CRall.bw", ".CRall.spikein_scaled.bw", ".bw", ".bigWig", ".bigwig"], "atac": [".free.bw", ".bw", ".bigWig", ".bigwig"]}
PEAK_SUFFIX_GLOBS = ("*.narrowPeak", "*.broadPeak", "*.bed")
BIGWIG_GLOBS = ("*.bw", "*.bigWig", "*.bigwig")

# --- generic (non-CAB) inputs -------------------------------------------------------------------------------------
# Peak files of other pipelines, gzip allowed: MACS2/MACS3 (<name>_peaks.narrowPeak / .broadPeak), nf-core
# (<sample>.mLb.clN_peaks.narrowPeak, <sample>.seacr.peaks.stringent.bed), ENCODE (*.narrowPeak.gz) and SEACR
# (<name>.stringent.bed / .relaxed.bed). Plain '.bed' files are used only when declared in a manifest.
GENERIC_PEAK_GLOBS = ("*.narrowPeak", "*.broadPeak", "*.narrowPeak.gz", "*.broadPeak.gz", "*.bed", "*.bed.gz")
# Files that are never a sample's primary peak set: MACS summits/xls, gapped peaks, low-confidence tiers, ENCODE
# pseudo-replicate, pooled and relaxed p-value sets (ENCODE's rep*.pval0.01.500K.narrowPeak.gz holds 500,000 calls).
GENERIC_PEAK_EXCLUDE = re.compile(r"summits|FDR50|LoQ|_peaks\.xls|gappedPeak|pseudorep|\.pr[12]\.|pooled|pval0\.|unthresholded|\.tagAlign", re.I)
SEACR_RE = re.compile(r"seacr|\.(stringent|relaxed)\.bed(\.gz)?$", re.I)
SKIP_DIRS = {"work", ".nextflow", ".git", "pipeline_info", "__pycache__", "tmp", "multiqc_plots"}
MAX_SCAN_DEPTH = 6
MAX_SCAN_FILES = 200_000
GENERIC_SEPARATORS = (".", "_", "-")
ASSAY_ALIASES = {"chip": "chip", "chipseq": "chip", "cutrun": "cutrun", "cutandrun": "cutrun", "cut&run": "cutrun",
                 "cut&runseq": "cutrun", "cuttag": "cuttag", "cutandtag": "cuttag", "cut&tag": "cuttag", "atac": "atac",
                 "atacseq": "atac"}
# Manifest columns (canonical name -> accepted header aliases, matched after normalise_header()).
MANIFEST_COLUMNS: dict[str, list[str]] = {
    "sample": ["sample", "sample_name", "samplename", "sample_id", "sampleid", "id", "library", "library_id"],
    "condition": ["condition", "group", "treatment"],
    "replicate": ["replicate", "rep", "replicate_label", "replicate_id"],
    "target": ["target", "antibody", "antigen", "mark", "factor"],
    "assay": ["assay", "protocol", "experiment_type"],
    "peaks": ["peaks", "peak_file", "peak_files", "peakfile", "peak"],
    "peak_type": ["peak_type", "peaktype", "peak_format"],
    "bigwig": ["bigwig", "bigwig_file", "bigwig_path", "bw", "coverage", "signal"],
    "bam": ["bam", "bam_file", "bam_path"],
    "control": ["control", "control_sample", "control_name", "input"],
    "is_control": ["is_control", "control_flag"],
    "include": ["include"],
    "replicate_group": ["replicate_group"],
    "target_class": ["target_class"],
    "peak_mode": ["peak_mode"],
    "lab_id": ["lab_id"],
}
MANIFEST_PATH_COLUMNS = ("peaks", "bigwig", "bam")
# Canonical metrics whose absence is reported explicitly (rules that need them are not evaluated).
REPORTED_METRICS = {"total_reads": "total reads", "mapped_reads": "mapped reads", "mapping_pct": "alignment rate (%)",
                    "dup_pct": "duplication (%)", "usable_fragments": "usable fragments (depth)", "frag_len": "fragment length",
                    "nsc": "NSC", "rsc": "RSC", "nrf": "NRF", "pbc1": "PBC1", "pbc2": "PBC2", "frip": "FRiP",
                    "peaks_primary": "peak count", "tss_enrichment": "TSS enrichment", "mito_nondup_pct": "mitochondrial reads (%)"}
CORE_METRICS = {"usable_fragments": "depth", "mapping_pct": "mapping", "dup_pct": "duplication"}


def read_table(path: Path) -> pd.DataFrame:
    """Read a TSV or CSV file as strings.

    Args:
        path (Path): File with a header row. A '.csv' suffix selects comma separation, anything
            else is read as tab separated.

    Returns:
        pd.DataFrame: All cells as strings; empty header cells are dropped.

    Raises:
        FileNotFoundError: If the file is missing; the message names the path.
        ValueError: If the file has no rows.
    """
    if not path.is_file():
        raise FileNotFoundError(f"Expected a table at '{path}' but it does not exist.")
    sep = "," if path.suffix.lower() == ".csv" else "\t"
    df = pd.read_csv(path, sep=sep, dtype=str, keep_default_na=False)
    df = df.loc[:, [c for c in df.columns if str(c).strip() and not str(c).startswith("Unnamed")]]
    if df.empty:
        raise ValueError(f"'{path}' has a header but no data rows.")
    return df


def map_columns(columns: list[str], ambiguities: list[str] | None = None) -> dict[str, str]:
    """Map canonical metric names to the actual header present in a table.

    Headers are matched through pc.header_keys(), so MultiQC general-statistics headers
    ('Samtools_mqc-generalstats-samtools-mapped_passed') match by their metric part.

    Args:
        columns (list[str]): Raw header names.
        ambiguities (list[str] | None): When given, extended with a message for every canonical metric whose
            chosen alias matched more than one column (the first column is used).

    Returns:
        dict[str, str]: canonical name -> raw header, using the first synonym that is present.
    """
    keyed: dict[str, list[str]] = {}
    for c in columns:
        for key in pc.header_keys(c):
            keyed.setdefault(key, []).append(c)
    norm = {k: v[0] for k, v in keyed.items()}
    out: dict[str, str] = {}
    for canon, aliases in pc.COLUMN_SYNONYMS.items():
        for alias in aliases:
            if alias in norm:
                out[canon] = norm[alias]
                if ambiguities is not None and len(keyed[alias]) > 1:
                    ambiguities.append(f"{canon}: columns {keyed[alias]} all match '{alias}'; '{keyed[alias][0]}' was used. "
                                       "Pass a trimmed metrics table (and record it in column_renames.tsv) to choose another.")
                break
    # fragments < 2 kb: '<2kb' in legacy StatsAll.dat, 'fragments_lt2kb' in PeakQC CUT&RUN summary tables
    for alias in ("<2kb", "fragments_lt2kb"):
        if alias in norm:
            out["lt2kb"] = norm[alias]
            break
    return out


def detect_layout(root: Path) -> dict:
    """Identify which pipeline produced a results directory.

    Args:
        root (Path): Results directory.

    Returns:
        dict: ``layout`` ('peakqc', 'universal_wrapper' or 'generic'), ``protocol`` (guess or None),
        ``evidence`` (list of strings) and ``stats_files``.

    Raises:
        FileNotFoundError: If root is not a directory.
    """
    if not root.is_dir():
        raise FileNotFoundError(f"Expected a results directory at '{root}'.")
    stats = root / "Stats"
    evidence: list[str] = []
    layout, protocol = "generic", None
    ext = stats / "summary_statistics.extended.tsv"
    basic = stats / "summary_statistics.tsv"
    statsall = sorted(stats.glob("*.StatsAll.dat")) if stats.is_dir() else []
    if ext.is_file() or basic.is_file():
        layout, protocol = "peakqc", "chip"
        evidence.append("Stats/summary_statistics*.tsv present")
    elif statsall:
        layout = "universal_wrapper"
        evidence.append(f"{len(statsall)} Stats/*.StatsAll.dat files present")
    for html in sorted(root.glob("*.STDrep.*.html")) + sorted(root.glob("*STDrep*.html")):
        low = html.name.lower()
        evidence.append(f"report html: {html.name}")
        if "atac" in low:
            protocol = "atac"
        elif "cut-and-tag" in low or "cuttag" in low or "cut&tag" in low:
            protocol = "cuttag"
        elif "cut-and-run" in low or "cutrun" in low or "cut&run" in low:
            protocol = "cutrun"
        elif "chip" in low:
            protocol = "chip"
        break
    hints = layout_hints(root) if layout == "generic" else []
    return {"layout": layout, "protocol": protocol, "evidence": evidence, "stats_files": [str(p) for p in statsall], "hints": hints}


def layout_hints(root: Path) -> list[str]:
    """Name the pipeline that probably produced a non-CAB results directory (informational; nothing depends on it).

    Args:
        root (Path): Results directory.

    Returns:
        list[str]: Human-readable hints such as 'nf-core pipeline (pipeline_info/ present)'.
    """
    hints: list[str] = []
    checks = [
        ("pipeline_info", "nf-core / Nextflow pipeline (pipeline_info/ present)"),
        ("03_peak_calling", "nf-core/cutandrun layout (03_peak_calling/: SEACR or MACS2 peaks, bigWigs in 03_bed_to_bigwig)"),
        ("bwa/merged_library", "nf-core/atacseq or nf-core/chipseq layout (bwa/merged_library/: macs2 peaks, bigwig/)"),
        ("bwa/mergedLibrary", "nf-core/chipseq or nf-core/atacseq (older) layout (bwa/mergedLibrary/macs2/)"),
        ("bowtie2/merged_library", "nf-core/chipseq layout with bowtie2 (bowtie2/merged_library/)"),
        ("qc/qc.json", "ENCODE ChIP-seq/ATAC-seq pipeline output organised by croo (qc/qc.json; flatten it into a metrics table)"),
        ("qc.json", "ENCODE pipeline qc.json present (flatten it into a metrics table)"),
    ]
    for rel, text in checks:
        if (root / rel).exists():
            hints.append(text)
    if any(root.glob("call-*")):
        hints.append("ENCODE Cromwell execution directory (call-*/); use the croo-organised output or a manifest")
    mq = find_multiqc_tables(root)
    if mq:
        hints.append(f"MultiQC general-statistics table(s): {', '.join(str(p.relative_to(root)) for p in mq[:3])}")
    return hints


def count_peaks(path: Path) -> int:
    """Count data lines in a peak file.

    Args:
        path (Path): BED, narrowPeak or broadPeak file, plain or gzip-compressed.

    Returns:
        int: Number of non-empty lines that are not comments, 'track' or 'browser' lines.
    """
    n = 0
    with pc.open_text(path) as handle:
        for line in handle:
            if line.strip() and not line.startswith(("#", "track", "browser")):
                n += 1
    return n


BROKEN_LINKS: list[str] = []


def find_sample_files(samples: list[str], directory: Path, suffix_regex: re.Pattern | None = None,
                      globs: tuple[str, ...] = ("*",)) -> tuple[dict[str, list[Path]], list[Path]]:
    """Assign files in a directory to samples by name prefix.

    A file belongs to a sample when its name equals the sample name or starts with the sample name
    followed by '.', optionally behind a 'noC_' prefix. When several sample names match, the longest
    wins, so 'sample1' never claims files of 'sample10'.

    Args:
        samples (list[str]): Sample names.
        directory (Path): Directory scanned non-recursively.
        suffix_regex (re.Pattern | None): Optional filter applied to the file name.
        globs (tuple[str, ...]): File name globs to consider.

    Returns:
        tuple[dict[str, list[Path]], list[Path]]: Files per sample and files that matched no sample.
    """
    found: dict[str, list[Path]] = {s: [] for s in samples}
    unmatched: list[Path] = []
    if not directory.is_dir():
        return found, unmatched
    by_len = sorted(samples, key=len, reverse=True)
    files: list[Path] = []
    for g in globs:
        for p in directory.glob(g):
            if p.is_symlink() and not p.exists():
                # A dangling link must be reported, not skipped: it usually means the directory was moved.
                BROKEN_LINKS.append(f"{p} -> {p.readlink()}")
            elif p.is_file():
                files.append(p)
    for f in sorted(set(files)):
        if suffix_regex is not None and not suffix_regex.search(f.name):
            continue
        name = f.name[4:] if f.name.startswith("noC_") else f.name
        owner = None
        for s in by_len:
            if name == s or name.startswith(s + "."):
                owner = s
                break
        if owner is None:
            unmatched.append(f)
        else:
            found[owner].append(f)
    return found, unmatched


def classify_peak_file(path: Path, sample: str, protocol: str = "chip") -> tuple[str, str, str] | None:
    """Classify a peak file by caller type, control mode and confidence tier.

    Args:
        path (Path): Peak file.
        sample (str): Owning sample name.
        protocol (str): Protocol; ATAC has no control concept, so its calls are always 'noc'.

    Returns:
        tuple[str, str, str] | None: (type 'narrow'|'broad', mode 'ctrl'|'noc', tier 'HiQ').
        None for files that are not HiQ blacklist-filtered calls (FDR50/LoQ and unfiltered files
        are deliberately ignored so that counts are comparable between samples).
    """
    name = path.name
    mode = "noc" if (name.startswith("noC_") or protocol == "atac") else "ctrl"
    stem = name[4:] if name.startswith("noC_") else name
    if "FDR50" in stem or "LoQ" in stem:
        return None
    rest = stem[len(sample):] if stem.startswith(sample) else stem
    for rx, ptype, _, tier in PEAK_NAME_PATTERNS:
        if rx.search(rest):
            return ptype, mode, tier
    return None


def classify_cab_named(path: Path, sample: str, protocol: str = "chip") -> tuple[str, str, str] | None:
    """Classify a peak file only when it carries a CAB-specific name (used inside the generic route).

    The catch-all '.broadPeak' pattern is skipped so that a MACS '<name>_peaks.broadPeak' is typed by the generic rule
    (control mode from the declared control) instead of being assumed control-paired.

    Args:
        path (Path): Peak file.
        sample (str): Owning sample.
        protocol (str): Protocol.

    Returns:
        tuple[str, str, str] | None: As classify_peak_file, or None.
    """
    name = path.name[4:] if path.name.startswith("noC_") else path.name
    rest = name[len(sample):] if name.startswith(sample) else name
    if not any(rx.search(rest) for rx, *_ in PEAK_NAME_PATTERNS if rx.pattern != r"\.broadPeak$"):
        return None
    return classify_peak_file(path, sample, protocol)


def parse_universal_wrapper(root: Path, protocol: str | None) -> tuple[pd.DataFrame, list[str]]:
    """Read ``Stats/*.StatsAll.dat`` into a raw metrics table.

    Args:
        root (Path): Universal-wrapper results directory.
        protocol (str | None): Protocol; 'cutrun' selects fragment-based depth columns.

    Returns:
        tuple[pd.DataFrame, list[str]]: Canonically named table (one row per sample) and warnings.

    Raises:
        FileNotFoundError: If no StatsAll.dat files exist.
    """
    files = sorted((root / "Stats").glob("*.StatsAll.dat"))
    if not files:
        raise FileNotFoundError(f"Expected Stats/*.StatsAll.dat files under '{root}'; found none.")
    frames = [read_table(f) for f in files]
    raw = pd.concat(frames, ignore_index=True)
    return canonicalise(raw, protocol, source="StatsAll.dat")


def canonicalise(raw: pd.DataFrame, protocol: str | None, source: str) -> tuple[pd.DataFrame, list[str]]:
    """Rename raw columns to canonical metrics and convert numbers.

    Args:
        raw (pd.DataFrame): Raw string table.
        protocol (str | None): Protocol, used to choose the depth definition.
        source (str): Label recorded in notes.

    Returns:
        tuple[pd.DataFrame, list[str]]: DataFrame with columns 'sample', numeric canonical metrics, and
        string helper columns; and a list of warnings (units guessed, columns missing).
    """
    warnings: list[str] = []
    cmap = map_columns(list(raw.columns))
    if "sample" not in cmap:
        raise ValueError(f"No sample-name column found in the {source} table. Columns present: {list(raw.columns)}")
    out = pd.DataFrame({"sample": raw[cmap["sample"]].astype(str).str.strip()})
    numeric = ["total_reads", "mapped_reads", "nondup_mapped_reads", "mapping_pct", "dup_pct", "frag_len", "nsc", "rsc",
               "qtag", "nrf", "pbc1", "pbc2", "lorenz_auc", "gini_report", "spike_in_pct", "spike_scaling_factor",
               "scaling_factor", "tss_enrichment", "mito_pct", "short_frag_fraction", "library_size_picard", "final_read",
               "usable_fragments", "lt2kb", "chrm_mapped", "chrm_nondup"]
    count_cols = {"total_reads", "mapped_reads", "nondup_mapped_reads", "usable_fragments", "final_read", "lt2kb", "chrm_mapped", "chrm_nondup"}
    for name in numeric:
        if name in cmap:
            def parse_cell(v, col=cmap[name], nm=name):
                # StatsAll.dat can hold Inf (e.g. RSC on a library with ~0 usable reads). Treat it as missing
                # and warn, instead of aborting the whole ingest.
                try:
                    return pc.to_float(v)
                except ValueError as exc:
                    if "Non-finite" in str(exc):
                        warnings.append(f"Column '{col}' ({nm}) holds a non-finite value '{v}'; treated as missing for that sample.")
                        return None
                    raise
            try:
                out[name] = [parse_cell(v) for v in raw[cmap[name]]]
                if name in count_cols and pc.normalise_header(cmap[name]).endswith("_m"):
                    out[name] = [None if v is None else v * 1e6 for v in out[name]]
                    warnings.append(f"Column '{cmap[name]}' has an '_M' suffix and was multiplied by 1e6 (millions to counts).")
            except ValueError as exc:
                raise ValueError(f"Column '{cmap[name]}' ({name}) in {source}: {exc}") from exc
        else:
            out[name] = None
    # Depth definition: documented fallbacks, recorded per sample in 'depth_basis'.
    basis, usable = [], []
    for _, row in out.iterrows():
        if protocol in {"cutrun", "cuttag"} and pd.notna(row.get("lt2kb")):
            usable.append(row["lt2kb"]); basis.append("<2kb fragments (CAB CUT&RUN decision-table definition)")
        elif pd.notna(row.get("usable_fragments")):
            usable.append(row["usable_fragments"]); basis.append("usable-fragment column of the source table (FinalFragment / eligible_extended_read_records)")
        elif pd.notna(row.get("final_read")):
            usable.append(row["final_read"]); basis.append("FinalRead column (reads, not fragments)")
        elif pd.notna(row.get("nondup_mapped_reads")):
            usable.append(row["nondup_mapped_reads"]); basis.append("non-duplicate mapped reads (upper bound of usable fragments)")
        else:
            usable.append(None); basis.append("unavailable")
    if protocol == "atac":
        for k, (_, row) in enumerate(out.iterrows()):
            nd, cm = row.get("nondup_mapped_reads"), row.get("chrm_nondup")
            if pd.notna(nd):
                usable[k] = nd - (cm if pd.notna(cm) else 0.0)
                basis[k] = "non-duplicate non-mitochondrial aligned reads (NonDupMapped minus chrM_NonDupMapped; ENCODE ATAC depth definition)"
    # Mitochondrial fraction. chrM reads are typically 75-96% duplicates (a 16.5 kb genome is re-hit constantly), so the raw
    # share of all mapped reads overstates the loss of useful library. The rule uses the non-duplicate fraction
    # (chrM_NonDupMapped / NonDupMapped); the raw share stays in 'mito_pct' as an informational value.
    out["mito_nondup_pct"] = None
    mito_supplied = "mito_pct" in cmap
    for k, (_, row) in enumerate(out.iterrows()):
        ix = out.index[k]
        if pd.isna(row.get("mito_pct")) and pd.notna(row.get("chrm_mapped")) and pd.notna(row.get("mapped_reads")) and row["mapped_reads"] > 0:
            out.loc[ix, "mito_pct"] = 100.0 * row["chrm_mapped"] / row["mapped_reads"]
        if pd.notna(row.get("chrm_nondup")) and pd.notna(row.get("nondup_mapped_reads")) and row["nondup_mapped_reads"] > 0:
            out.loc[ix, "mito_nondup_pct"] = 100.0 * row["chrm_nondup"] / row["nondup_mapped_reads"]
        elif mito_supplied and pd.notna(row.get("mito_pct")):
            out.loc[ix, "mito_nondup_pct"] = row["mito_pct"]
    if mito_supplied and out["mito_nondup_pct"].notna().any() and not out["chrm_nondup"].notna().any():
        warnings.append("The mitochondrial percentage comes from a supplied column whose duplicate handling is unknown; it was used as the non-duplicate fraction. Supply chrM_NonDupMapped and NonDupMapped to compute it explicitly.")
    out["usable_fragments"] = usable
    out["depth_basis"] = basis
    # Derived metrics, only when the table has no column for them (recorded as warnings so the derivation is visible).
    if "mapping_pct" not in cmap and "mapped_reads" in cmap and "total_reads" in cmap:
        vals = []
        for _, row in out.iterrows():
            ok = pd.notna(row.get("mapped_reads")) and pd.notna(row.get("total_reads")) and row["total_reads"] > 0
            vals.append(100.0 * row["mapped_reads"] / row["total_reads"] if ok else None)
        out["mapping_pct"] = vals
        warnings.append(f"Alignment rate derived as 100 * '{cmap['mapped_reads']}' / '{cmap['total_reads']}' (no alignment-rate column). "
                        "Check that both count the same unit (reads, not read pairs).")
    if "dup_pct" not in cmap and "nondup_mapped_reads" in cmap and "mapped_reads" in cmap:
        vals = []
        for _, row in out.iterrows():
            ok = pd.notna(row.get("nondup_mapped_reads")) and pd.notna(row.get("mapped_reads")) and row["mapped_reads"] > 0
            vals.append(100.0 * (1.0 - row["nondup_mapped_reads"] / row["mapped_reads"]) if ok else None)
        out["dup_pct"] = vals
        warnings.append(f"Duplication derived as 100 * (1 - '{cmap['nondup_mapped_reads']}' / '{cmap['mapped_reads']}') (no duplication column).")
    # A duplication column that is a fraction by definition (Picard PERCENT_DUPLICATION, or 'fraction' in the name)
    # is converted to percent; any other all-<=1 column is left alone and warned about below.
    if "dup_pct" in cmap:
        key = pc.header_keys(cmap["dup_pct"])[-1]
        dvals = [v for v in out["dup_pct"] if v is not None and pd.notna(v)]
        if dvals and max(dvals) <= 1.0 and (key == "percent_duplication" or "fraction" in key or "frac" in key):
            out["dup_pct"] = [None if (v is None or pd.isna(v)) else 100.0 * v for v in out["dup_pct"]]
            warnings.append(f"Column '{cmap['dup_pct']}' holds duplication as a fraction (Picard PERCENT_DUPLICATION convention); multiplied by 100.")
    vals = [v for v in usable if v is not None and pd.notna(v)]
    if vals and max(vals) < 1e4 and protocol in {"cutrun", "cuttag"}:
        warnings.append("All depth values are below 10,000 fragments. They were NOT rescaled; if the source column is in millions, name it with an '_M' suffix (for example Final_Fragments_M) so that it is converted.")
    # Percent columns reported as fractions (0-1) are rejected loudly instead of rescaled silently.
    pv = [v for v in out["mapping_pct"] if v is not None and pd.notna(v)]
    if pv and max(pv) <= 1.0:
        raise ValueError("All alignment-rate values are <= 1, so they look like fractions rather than percent; the rules expect 0-100. Convert the column (multiply by 100) and rerun. Values found: " + ", ".join(f"{v:g}" for v in pv[:5]))
    dv = [v for v in out["dup_pct"] if v is not None and pd.notna(v)]
    if dv and max(dv) <= 1.0:
        warnings.append("All duplicate-rate values are <= 1: either the library is extremely clean or the column holds fractions instead of percent. Values were NOT rescaled; check the source.")
    for key in ("narrow_noc", "broad_noc", "narrow_ctrl", "broad_ctrl", "narrow_hiq_peak_count", "broad_hiq_peak_count",
                "narrow_hiq_frip", "broad_hiq_frip", "narrow_control_mode", "broad_control_mode", "frip_noc", "frip_ctrl",
                "frip_generic", "peak_count_generic", "peak_type_requested", "peak_type_called", "antigen", "cell_type", "group",
                "control_sample"):
        if key in cmap:
            out["tbl_" + key] = raw[cmap[key]].astype(str).str.strip().tolist()
    # FRiP is a fraction (0-1) in the rules. A FRiP column with any value above 1, or a percent-named column, holds
    # percent: it is converted (FRiP cannot exceed 1, so this is not a guess) and the conversion is recorded.
    for key in ("frip_noc", "frip_ctrl", "frip_generic"):
        col = "tbl_" + key
        if col not in out.columns:
            continue
        nums = []
        for v in out[col]:
            try:
                nums.append(pc.to_float(v))
            except ValueError:
                nums.append(None)
        finite = [v for v in nums if v is not None]
        pct_named = any(t in pc.header_keys(cmap[key])[-1] for t in ("pct", "percent"))
        if finite and (max(finite) > 1.0 or pct_named):
            if max(finite) > 100.0:
                raise ValueError(f"Column '{cmap[key]}' ({key}) has values above 100 ({max(finite):g}); FRiP must be a fraction (0-1) or a percent (0-100).")
            out[col] = ["NA" if v is None else repr(v / 100.0) for v in nums]
            warnings.append(f"Column '{cmap[key]}' holds FRiP in percent; divided by 100 (the rules use a fraction 0-1).")
    for key in ("frip_narrow_no_control", "frip_narrow_paired_control", "frip_broad_no_control", "frip_broad_paired_control"):
        for col in raw.columns:
            if pc.normalise_header(col) == key:
                out["tbl_" + key] = raw[col].astype(str).str.strip().tolist()
    return out, warnings


def parse_peakqc(root: Path, protocol: str | None = None) -> tuple[pd.DataFrame, list[str], str]:
    """Read PeakQC summary tables (either column generation).

    Args:
        root (Path): PeakQC delivery directory.
        protocol (str | None): Protocol of the run ('chip' when None); 'cutrun' / 'cuttag' take the depth from
            fragments_lt2kb.

    Returns:
        tuple[pd.DataFrame, list[str], str]: Canonical table, warnings, and the name of the table used.

    Raises:
        FileNotFoundError: If no summary table exists.
    """
    stats = root / "Stats"
    for name in ("summary_statistics.extended.tsv", "summary_statistics.tsv"):
        if (stats / name).is_file():
            raw = read_table(stats / name)
            df, warns = canonicalise(raw, protocol or "chip", name)
            if name == "summary_statistics.tsv" and "tbl_narrow_hiq_peak_count" in df.columns:
                warns.append("Only the basic summary table was found; HiQ peak counts and FRiP are comma-joined per control mode and are split using '*_control_mode_used'. Prefer the extended table.")
            return df, warns, name
    raise FileNotFoundError(f"Expected Stats/summary_statistics.extended.tsv or Stats/summary_statistics.tsv under '{root}'.")


def split_mode_values(values: str, modes: str) -> dict[str, str]:
    """Pair comma-joined values with comma-joined control modes.

    Args:
        values (str): For example '2462,5597'.
        modes (str): For example 'paired_control,no_control'.

    Returns:
        dict[str, str]: Mapping from mode ('paired_control' / 'no_control') to the value string; empty if the
        two lists differ in length (ambiguous, reported by the caller).
    """
    vs = [v.strip() for v in str(values).split(",")]
    ms = [m.strip() for m in str(modes).split(",")]
    if len(vs) != len(ms):
        return {}
    return dict(zip(ms, vs))


def load_frip_scores(root: Path) -> list[dict]:
    """Read ``Stats/FRiP_scores.tsv`` in either generation.

    Args:
        root (Path): PeakQC delivery directory.

    Returns:
        list[dict]: Rows with keys sample, mode ('ctrl'|'noc'), type ('narrow'|'broad'|None), frip (float|None).
    """
    path = root / "Stats" / "FRiP_scores.tsv"
    if not path.is_file():
        return []
    df = read_table(path)
    rows = []
    for _, r in df.iterrows():
        cols = {pc.normalise_header(c): c for c in df.columns}
        sample = r[cols.get("sample_name", cols.get("sample", df.columns[0]))]
        frip = pc.to_float(r[cols["frip"]]) if "frip" in cols else None
        mode_raw = (r[cols["control_mode"]] if "control_mode" in cols else r[cols["category"]] if "category" in cols else "").lower()
        mode = "noc" if mode_raw in {"noc", "no_control"} else "ctrl" if mode_raw in {"control", "paired_control"} else None
        ptype = None
        for ccol in ("peaks_bed", "peak_mode"):
            if ccol in cols:
                v = str(r[cols[ccol]]).lower()
                ptype = "narrow" if "narrow" in v else "broad" if "broad" in v else ptype
        rows.append({"sample": sample, "mode": mode, "type": ptype, "frip": frip})
    return rows


def primary_peak_file(files: dict, ptype: str | None, is_control: bool) -> Path | None:
    """Return the peak file select_primary would use for a peak type (control-paired first for IP samples)."""
    if ptype is None:
        return None
    for mode in (["noc"] if is_control else ["ctrl", "noc"]):
        if (ptype, mode) in files:
            return Path(files[(ptype, mode)])
    return None


def add_peak_mode_metrics(row: dict, files: dict) -> None:
    """Compare the observed peak-calling mode with the expected one and measure clustering of narrow calls.

    Sets peak_mode_match (1 = the primary peak set is in the expected mode, 0 = it is not, None = no expectation or no
    peaks), ctrl_noc_peak_ratio (control-paired over no-control count), and for a broad target called in narrow mode,
    narrow_cluster_frac3 and narrow_cluster_count (see pqc_peaks.cluster_summary).

    Args:
        row (dict): Sample row after select_primary (modified in place).
        files (dict): (type, mode) -> peak file path.
    """
    exp, obs = row.get("peak_mode_expected"), row.get("peak_type")
    row["peak_mode_match"] = None
    if exp in {"broad", "narrow", "mixed"} and obs:
        row["peak_mode_match"] = 1.0 if (exp == "mixed" or obs == exp) else 0.0
    called = sorted({k[0] for k in files})
    wanted = {"mixed": {"narrow", "broad"}, "broad": {"broad"}, "narrow": {"narrow"}}.get(exp, set())
    row["peak_modes_called"] = "+".join(called)
    row["peak_modes_missing"] = "+".join(sorted(wanted - set(called)))
    row["peak_modes_match"] = (len(wanted & set(called)) / len(wanted)) if wanted else None
    noc, ctrl = row.get("peaks_noc"), row.get("peaks_ctrl")
    row["ctrl_noc_peak_ratio"] = (ctrl / noc) if (ctrl is not None and noc) else None
    row["narrow_cluster_frac3"] = None
    row["narrow_cluster_count"] = None
    if exp == "broad" and obs == "narrow":
        path = primary_peak_file(files, "narrow", bool(row.get("is_control")))
        if path is not None and path.is_file():
            summary = pp.cluster_summary(pp.read_peaks(path, "narrow"))
            row["narrow_cluster_frac3"] = summary["frac_in_clusters"]
            row["narrow_cluster_count"] = summary["n_clusters"]


def select_primary(row: dict, files: dict[tuple[str, str], Path], counts: dict[tuple[str, str], int | None],
                   tbl: dict, frip_rows: list[dict], is_control: bool, target_class: str,
                   expected_mode: str | None = None) -> dict:
    """Choose the primary peak context and attach counts and FRiP.

    Policy (documented in references/ingest-contract.md): controls use the no-control call; other samples
    use the control-paired call when it exists, otherwise the no-control call. Broad marks prefer the broad
    caller, everything else prefers the narrow caller; the other caller is a fallback.

    Args:
        row (dict): Sample row to update (modified copy returned).
        files (dict): (type, mode) -> peak file path.
        counts (dict): (type, mode) -> peak count (None when unknown).
        tbl (dict): Table-derived helper values (tbl_* keys) for this sample.
        frip_rows (list[dict]): FRiP rows for this sample.
        is_control (bool): True for input/IgG samples.
        target_class (str): Target class from classify_target.

    Returns:
        dict: Copy of row with peaks_*, peak_type, peak_context, frip_*, frip_context set.
    """
    out = dict(row)
    if expected_mode is None:  # callers without a peak-mode expectation keep the target-class rule
        expected_mode = "broad" if target_class == "histone_broad" else "narrow"
    prefer_types = ["broad", "narrow"] if expected_mode == "broad" else ["narrow", "broad"]
    prefer_modes = ["noc"] if is_control else ["ctrl", "noc"]
    chosen = None
    for ptype in prefer_types:
        for mode in prefer_modes:
            if (ptype, mode) in counts and counts[(ptype, mode)] is not None:
                chosen = (ptype, mode)
                break
        if chosen:
            break
    out["peaks_noc"] = next((counts[k] for k in (("narrow", "noc"), ("broad", "noc")) if k in counts and k[0] == (chosen[0] if chosen else prefer_types[0])), None)
    out["peaks_ctrl"] = next((counts[k] for k in (("narrow", "ctrl"), ("broad", "ctrl")) if k in counts and k[0] == (chosen[0] if chosen else prefer_types[0])), None)
    known = [v for v in counts.values() if v is not None]
    out["peaks_any"] = max(known) if known else None
    if chosen:
        out["peak_type"], mode = chosen
        out["peak_context"] = f"{chosen[0]} {'control-paired' if mode == 'ctrl' else 'no-control'} HiQ"
        out["peaks_primary"] = counts[chosen]
    else:
        out["peak_type"], out["peak_context"], out["peaks_primary"] = None, "no peak file or count found", None
    # FRiP: explicit contexts first, then generic columns.
    frip, ctx = None, "not available"
    if chosen:
        ptype, mode = chosen
        key = f"tbl_frip_{ptype}_{'no_control' if mode == 'noc' else 'paired_control'}"
        if tbl.get(key) not in (None, "", "N/A", "n/a", "NA"):
            frip, ctx = pc.to_float(tbl[key]), f"{ptype} {mode} (summary table)"
        if frip is None:
            for r in frip_rows:
                if r["mode"] == mode and r["type"] in (None, ptype) and r["frip"] is not None:
                    frip, ctx = r["frip"], f"{r['type'] or ptype} {mode} (FRiP_scores.tsv)"
                    break
        if frip is None:
            mode_key = "tbl_frip_noc" if mode == "noc" else "tbl_frip_ctrl"
            if tbl.get(mode_key) not in (None, "", "N/A", "n/a", "NA"):
                frip, ctx = pc.to_float(tbl[mode_key]), f"{mode} (summary table, peak type not stated)"
        if frip is None:
            bk = f"tbl_{ptype}_hiq_frip"
            if tbl.get(bk) not in (None, "", "N/A", "n/a", "NA") and "," not in str(tbl.get(bk)):
                frip, ctx = pc.to_float(tbl[bk]), f"{ptype} (summary table basic column)"
    if frip is None and tbl.get("tbl_frip_generic") not in (None, "", "N/A", "n/a", "NA"):
        frip, ctx = pc.to_float(tbl["tbl_frip_generic"]), "generic FRiP column (context not stated)"
    out["frip"], out["frip_context"] = frip, ctx
    return out


def pick_bigwig(files: list[Path], protocol: str, override: str | None, sample: str, warnings: list[str]) -> tuple[Path | None, list[Path]]:
    """Choose one bigWig per sample by suffix preference.

    Args:
        files (list[Path]): bigWigs matched to the sample.
        protocol (str): Protocol, selecting BIGWIG_PREFERENCE.
        override (str | None): User suffix (for example '.s120bp.bw') that takes precedence.
        sample (str): Sample name (for warnings).
        warnings (list[str]): Warning list extended in place when the choice is ambiguous.

    Returns:
        tuple[Path | None, list[Path]]: Chosen file (None when no file) and the other candidates.
    """
    if not files:
        return None, []
    prefs = ([override] if override else []) + BIGWIG_PREFERENCE.get(protocol, [".bw"])
    for suffix in prefs:
        hits = sorted(f for f in files if f.name.endswith(suffix))
        if hits:
            if len(hits) > 1:
                warnings.append(f"{sample}: several bigWigs end with '{suffix}' ({[h.name for h in hits]}); the first was used.")
            return hits[0], [f for f in files if f != hits[0]]
    warnings.append(f"{sample}: bigWigs {[f.name for f in files]} match none of the preferred suffixes {prefs}; the first was used.")
    return sorted(files)[0], sorted(files)[1:]


def sample_key_token(name: str) -> str | None:
    """Return the trailing 'S<number>' token of a sample or lab-ID name, if any.

    Args:
        name (str): Sample or lab-ID stem.

    Returns:
        str | None: Upper-case token such as 'S247', or None.
    """
    m = re.search(r"(?:^|[_.\-])(S\d+)$", pc.strip_genome_suffix(name), flags=re.I)
    return m.group(1).upper() if m else None


def lab_id_stem(fname: str) -> str:
    """Reduce a report file name to its sample stem (drops pipeline suffixes and a 'noC_' prefix).

    Args:
        fname (str): File name from a lab-ID folder.

    Returns:
        str: Stem, for example 'Gata2_CST_S250'.
    """
    stem = re.sub(r"^noC_", "", fname)
    for suf in (".StatsAll.dat",):
        if stem.endswith(suf):
            return stem[: -len(suf)]
    return stem.split(".")[0]


def find_lab_ids(root: Path | None, samples: list[str], explicit_map: Path | None = None) -> tuple[dict[str, str], str]:
    """Find lab IDs for samples whose names carry no meaning.

    CAB reports can be accompanied by a sibling folder (for example '<report>_LabIDs' or '<report>/<name>_LabIDs') that repeats
    Stats/Peaks/Coverage under the lab's own names. Samples are paired with those names by the trailing 'S<number>' token,
    and only when the pairing is one-to-one. An explicit TSV (columns sample, lab_id) takes precedence.

    Args:
        root (Path | None): Report directory.
        samples (list[str]): Sample names from the metrics.
        explicit_map (Path | None): Optional TSV with 'sample' and 'lab_id' columns.

    Returns:
        tuple[dict[str, str], str]: Mapping sample -> lab ID (possibly empty) and a human-readable provenance string.
    """
    found: dict[str, str] = {}
    source = ""
    if root is not None and root.is_dir():
        cands: list[Path] = []
        for base in (root.parent, root):
            try:
                cands += [p for p in sorted(base.iterdir()) if p.is_dir() and p != root and "labid" in p.name.lower()]
            except OSError:
                continue
        for d in cands:
            stems: dict[str, set[str]] = {}
            for sub in ("Stats", "Peaks", "Coverage"):
                sd = d / sub
                if sd.is_dir():
                    for fp in sd.iterdir():
                        st = lab_id_stem(fp.name)
                        key = sample_key_token(st)
                        if key:
                            stems.setdefault(key, set()).add(st)
            skeys: dict[str, list[str]] = {}
            for s in samples:
                k = sample_key_token(s)
                if k:
                    skeys.setdefault(k, []).append(s)
            hit = {skeys[k][0]: sorted(v)[0] for k, v in stems.items() if k in skeys and len(skeys[k]) == 1 and len(v) == 1}
            if len(hit) > len(found):
                found, source = hit, f"lab-ID folder {d.name} (matched by trailing S-number)"
    if explicit_map is not None:
        tbl = read_table(explicit_map)
        tbl.columns = [pc.normalise_header(c) for c in tbl.columns]
        if not {"sample", "lab_id"} <= set(tbl.columns):
            raise ValueError(f"--labIdMap '{explicit_map}' needs columns 'sample' and 'lab_id'; found {list(tbl.columns)}.")
        for a, b in zip(tbl["sample"].astype(str), tbl["lab_id"].astype(str)):
            if a in samples and b.strip():
                found[a] = b.strip()
        source = f"--labIdMap {explicit_map.name}" + (f" over {source}" if source else "")
    return found, source


def suggest_from_lab_id(lab_id: str, targets_doc: dict) -> dict | None:
    """Suggest target, condition and class from a lab ID such as 'Gata2_CST_S250' (a hypothesis, always reviewed).

    The lab-ID tokens before the trailing S-number are read as '<target>[_<qualifier>...]'. A qualifier (antibody, clone,
    treatment) becomes the condition so that two antibodies against one target are not silently merged into one group.

    Args:
        lab_id (str): Lab ID.
        targets_doc (dict): targets.json contents.

    Returns:
        dict | None: Fields to overwrite in the sample row, or None when nothing usable is found.
    """
    base = re.sub(r"[_.\-]?S\d+$", "", lab_id, flags=re.I).strip("_.- ")
    toks = [t for t in re.split(r"[_]+", base) if t]
    if not toks:
        return None
    target = toks[0]
    cls, why = pc.classify_target(target, targets_doc)
    if cls == "unknown":
        return None
    cond = "_".join(toks[1:]) or "unspecified"
    return {"target": target, "target_class": cls, "target_source": "lab ID (suggested)", "condition": cond,
            "replicate_group": f"{target}|{cond}", "inference_confidence": "low"}


def pipeline_error_files(root: Path | None) -> list[str]:
    """List ERROR files written by the report pipeline in the results directory (for example ERROR.<run>.txt).

    Args:
        root (Path | None): Results directory.

    Returns:
        list[str]: File names, sorted; empty when there is no directory.
    """
    if root is None or not root.is_dir():
        return []
    return sorted(p.name for p in root.parent.glob("ERROR*.txt") if p.is_file()) + sorted(p.name for p in root.glob("ERROR*") if p.is_file())


# --- generic inputs: file walking, manifest, metrics-row matching, peak classification, scanning ------------------------

def walk_files(root: Path, globs: tuple[str, ...], max_depth: int = MAX_SCAN_DEPTH) -> list[Path]:
    """List files under a directory tree that match any glob, with pruning and limits.

    Directories named in SKIP_DIRS (Nextflow work directories, .git, ...) are not entered; the walk stops at
    max_depth levels and after MAX_SCAN_FILES files so a mistaken root cannot scan a whole file system.

    Args:
        root (Path): Directory to walk.
        globs (tuple[str, ...]): fnmatch patterns on the file name (for example '*.narrowPeak').
        max_depth (int): Maximum directory depth below root (root itself is depth 0).

    Returns:
        list[Path]: Matching regular files, sorted. Dangling symlinks are recorded in BROKEN_LINKS and skipped.
    """
    import fnmatch

    out: list[Path] = []
    if not root.is_dir():
        return out
    seen = 0
    base_depth = len(root.resolve().parts)
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
        depth = len(Path(dirpath).resolve().parts) - base_depth
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".") and depth < max_depth]
        for fn in filenames:
            seen += 1
            if seen > MAX_SCAN_FILES:
                raise ValueError(f"More than {MAX_SCAN_FILES} files under '{root}'. Point --resultsDir/--peaksDir/--bigwigDir at the "
                                 "results folder of the pipeline (not a project or home directory), or use a manifest.")
            if any(fnmatch.fnmatch(fn, g) for g in globs):
                p = Path(dirpath) / fn
                if p.is_symlink() and not p.exists():
                    BROKEN_LINKS.append(f"{p} -> {os.readlink(p)}")
                elif p.is_file():
                    out.append(p)
    return sorted(set(out))


def find_multiqc_tables(root: Path) -> list[Path]:
    """Find MultiQC general-statistics exports below a directory.

    Args:
        root (Path): Directory to search (depth-limited walk).

    Returns:
        list[Path]: Paths of 'multiqc_general_stats.txt' files, sorted.
    """
    try:
        return walk_files(root, ("multiqc_general_stats.txt",))
    except ValueError:
        return []


def assign_files_to_samples(samples: list[str], files: list[Path], separators: tuple[str, ...] = GENERIC_SEPARATORS
                            ) -> tuple[dict[str, list[Path]], list[Path]]:
    """Assign files to samples by name: the file name equals the sample or starts with it plus a separator.

    The longest matching sample name wins, so 'WT_REP1' never claims files of 'WT_REP10'. A 'noC_' prefix is ignored.

    Args:
        samples (list[str]): Sample names.
        files (list[Path]): Candidate files.
        separators (tuple[str, ...]): Characters allowed right after the sample name ('.', '_', '-').

    Returns:
        tuple[dict[str, list[Path]], list[Path]]: Files per sample and files that matched no sample.
    """
    found: dict[str, list[Path]] = {s: [] for s in samples}
    unmatched: list[Path] = []
    by_len = sorted(samples, key=len, reverse=True)
    for f in files:
        name = f.name[4:] if f.name.startswith("noC_") else f.name
        owner = next((s for s in by_len if name == s or any(name.startswith(s + sep) for sep in separators)), None)
        if owner is None:
            unmatched.append(f)
        else:
            found[owner].append(f)
    return found, unmatched


def classify_generic_peak_file(path: Path, expected_mode: str | None, has_control: bool, is_control: bool,
                               type_hint: str | None = None, declared: bool = False) -> tuple[str, str, str] | None:
    """Classify a peak file of a non-CAB pipeline by peak type, control mode and caller.

    Peak type comes from the extension (.narrowPeak / .broadPeak, gzip allowed), from the manifest 'peak_type'
    (type_hint), or for SEACR and declared plain BED files from the expected peak mode of the target (broad
    targets -> broad, otherwise narrow). The control mode is 'noc' for controls, for 'noC_' files and for samples
    without a control, otherwise 'ctrl' (the caller cannot be asked whether a control was used; the assumption is
    written to peak_context).

    Args:
        path (Path): Peak file.
        expected_mode (str | None): Expected peak mode of the target (narrow, broad, mixed, control, unknown).
        has_control (bool): The sample has a declared control sample.
        is_control (bool): The sample is an input/IgG control.
        type_hint (str | None): 'narrow' or 'broad' from the manifest.
        declared (bool): The file was named in a manifest, so a plain '.bed' is accepted.

    Returns:
        tuple[str, str, str] | None: (type, mode, caller label) or None when the file is not a usable peak set.
    """
    name = path.name
    base = name[:-3] if name.endswith(".gz") else name
    if GENERIC_PEAK_EXCLUDE.search(name) and not declared:
        return None
    mode = "noc" if (name.startswith("noC_") or is_control or not has_control) else "ctrl"
    by_mode = "broad" if expected_mode == "broad" else "narrow"
    if base.endswith(".narrowPeak"):
        return "narrow", mode, "narrowPeak"
    if base.endswith(".broadPeak"):
        return "broad", mode, "broadPeak"
    if SEACR_RE.search(name):
        return (type_hint or by_mode), mode, "SEACR"
    if base.endswith(".bed") and declared:
        return (type_hint or by_mode), mode, "BED (declared in manifest)"
    return None


def normalise_assay(value: str) -> str | None:
    """Map an assay label such as 'ChIP-seq', 'CUT&RUN' or 'atac' to chip, cutrun, cuttag or atac.

    Args:
        value (str): Label from a manifest.

    Returns:
        str | None: Protocol key, or None when the label is blank.

    Raises:
        ValueError: If the label is not blank and not recognised.
    """
    text = str(value).strip()
    if text.lower() in pc.UNSET_VALUES:
        return None
    key = re.sub(r"[^a-z&]", "", text.lower())
    if key not in ASSAY_ALIASES:
        raise ValueError(f"Unrecognised assay '{value}'. Use one of chip, cutrun, cuttag, atac (ChIP-seq, CUT&RUN, CUT&Tag, ATAC-seq).")
    return ASSAY_ALIASES[key]


def read_manifest(path: Path) -> tuple[pd.DataFrame, dict]:
    """Read and validate a sample manifest (TSV or CSV), failing fast with actionable errors.

    Required column: sample. Optional: condition, replicate, target, assay, peaks (one or more paths separated by
    ';' or ','), peak_type (narrow or broad), bigwig, bam, control (a sample name in the manifest), is_control,
    include, replicate_group, target_class, peak_mode, lab_id, and any metric column (matched by synonyms).
    Relative paths are resolved against the manifest's directory.

    Args:
        path (Path): Manifest file.

    Returns:
        tuple[pd.DataFrame, dict]: Manifest with canonical column names (metric columns keep their names), and an
        info dict (path, columns, renames, per-sample paths, protocol, metadata completeness).

    Raises:
        ValueError: On a missing sample column, blank or duplicated sample names, missing files, unknown controls,
            invalid peak types, mixed assays, or two declared peak files of one type for one sample.
    """
    raw = read_table(path)
    alias_to_canon = {a: canon for canon, aliases in MANIFEST_COLUMNS.items() for a in aliases}
    renames: dict[str, str] = {}
    for col in raw.columns:
        canon = alias_to_canon.get(pc.normalise_header(col))
        if canon and canon not in renames.values():
            renames[col] = canon
    df = raw.rename(columns=renames)
    if "sample" not in df.columns:
        raise ValueError(f"Manifest '{path}' needs a 'sample' column (aliases: {MANIFEST_COLUMNS['sample']}); found {list(raw.columns)}.")
    df["sample"] = df["sample"].astype(str).str.strip()
    blank = [i + 2 for i, v in enumerate(df["sample"]) if not v]
    if blank:
        raise ValueError(f"Manifest '{path}' has blank sample names on line(s) {blank}.")
    dup = sorted({v for v in df["sample"] if (df["sample"] == v).sum() > 1})
    if dup:
        raise ValueError(f"Manifest '{path}' lists these samples more than once: {dup}. One row per library; put several peak files in one cell separated by ';'.")
    base = path.parent
    problems: list[str] = []
    per_sample: dict[str, dict] = {}
    for _, r in df.iterrows():
        s = r["sample"]
        rec: dict = {"peaks": [], "bigwig": None, "bam": None, "peak_type": None}
        for col in MANIFEST_PATH_COLUMNS:
            if col not in df.columns:
                continue
            cell = str(r[col]).strip()
            if cell.lower() in pc.UNSET_VALUES:
                continue
            parts = [x.strip() for x in re.split(r"[;,]", cell) if x.strip()] if col == "peaks" else [cell]
            if col != "peaks" and len(parts) != 1:
                problems.append(f"{s}: column '{col}' must hold one path")
            for part in parts:
                fp = Path(part).expanduser()
                fp = fp if fp.is_absolute() else (base / fp)
                if fp.is_symlink() and not fp.exists():
                    problems.append(f"{s}: {col} '{part}' is a dangling symlink")
                elif not fp.is_file():
                    problems.append(f"{s}: {col} '{part}' does not exist (resolved to {fp})")
                elif col == "peaks":
                    rec["peaks"].append(fp)
                else:
                    rec[col] = fp
        if "peak_type" in df.columns:
            pt = str(r["peak_type"]).strip().lower().replace("peak", "")
            if pt and pt not in pc.UNSET_VALUES:
                if pt not in {"narrow", "broad"}:
                    problems.append(f"{s}: peak_type '{r['peak_type']}' is not narrow or broad")
                else:
                    rec["peak_type"] = pt
        per_sample[s] = rec
    samples = set(df["sample"])
    if "control" in df.columns:
        for _, r in df.iterrows():
            c = str(r["control"]).strip()
            if c and c.lower() not in pc.UNSET_VALUES and c not in samples:
                problems.append(f"{r['sample']}: control '{c}' is not a sample of the manifest (controls need their own row)")
            if c == r["sample"]:
                problems.append(f"{r['sample']}: a sample cannot be its own control")
    assays: set[str] = set()
    if "assay" in df.columns:
        for _, r in df.iterrows():
            try:
                a = normalise_assay(r["assay"])
            except ValueError as exc:
                problems.append(f"{r['sample']}: {exc}")
                continue
            if a:
                assays.add(a)
                df.loc[df["sample"] == r["sample"], "assay"] = a
    if len(assays) > 1:
        problems.append(f"the manifest mixes assays {sorted(assays)}; evaluate each assay in its own run (one manifest per assay)")
    if problems:
        raise ValueError(f"Manifest '{path}' is invalid ({len(problems)} problem(s)):\n  - " + "\n  - ".join(problems[:40])
                         + "\nFix the manifest (see references/input-layouts.md, section 'Manifest') and rerun.")

    def filled(col: str, r: pd.Series) -> bool:
        return col in df.columns and str(r[col]).strip().lower() not in pc.UNSET_VALUES

    def ctrl(r: pd.Series) -> bool:
        return filled("is_control", r) and str(r["is_control"]).strip().lower() in {"yes", "true", "1", "y"}

    complete = all((filled("target", r) or ctrl(r)) and (filled("condition", r) or ctrl(r)) for _, r in df.iterrows())
    info = {"path": str(path), "columns": list(raw.columns), "renames": renames, "n_samples": len(df),
            "protocol": next(iter(assays)) if assays else None, "metadata_complete": complete, "per_sample": per_sample,
            "ignored_columns": [c for c in raw.columns if c not in renames and not map_columns([c])]}
    return df, info


def match_metric_rows(samples: list[str], names: list[str]) -> tuple[dict[str, list[int]], list[str]]:
    """Match rows of a metrics table to manifest samples.

    A row belongs to a sample when its name equals the sample, or starts with the sample followed by '.', '_' or '-'
    (MultiQC rows such as 'WT_REP1_R1' or 'WT_REP1.mLb.clN'); the longest sample name wins.

    Args:
        samples (list[str]): Manifest sample names.
        names (list[str]): Row names of the metrics table.

    Returns:
        tuple[dict[str, list[int]], list[str]]: Row indices per sample (exact matches first) and unmatched row names.
    """
    out: dict[str, list[int]] = {s: [] for s in samples}
    unmatched: list[str] = []
    by_len = sorted(samples, key=len, reverse=True)
    for i, n in enumerate(names):
        n = str(n).strip()
        owner = next((s for s in by_len if n == s or any(n.startswith(s + sep) for sep in GENERIC_SEPARATORS)), None)
        if owner is None:
            unmatched.append(n)
        elif n == owner:
            out[owner].insert(0, i)
        else:
            out[owner].append(i)
    return out, unmatched


def merge_manifest_metrics(manifest: pd.DataFrame, metrics: pd.DataFrame, source: str, warnings: list[str]) -> tuple[pd.DataFrame, dict]:
    """Add metric columns of a metrics table to the manifest rows (raw strings, before canonicalise()).

    Metric columns whose canonical metric is already supplied by the manifest are dropped (the manifest wins).
    When several rows match one sample (MultiQC writes one row per tool input, for example per read file), the first
    non-missing value of each column is used (exact sample-name rows first) and the merge is recorded.

    Args:
        manifest (pd.DataFrame): Manifest with canonical columns.
        metrics (pd.DataFrame): Raw metrics table (strings).
        source (str): Name of the metrics file (for messages).
        warnings (list[str]): Extended in place.

    Returns:
        tuple[pd.DataFrame, dict]: Combined raw table and a merge record (rows per sample, unmatched rows).

    Raises:
        ValueError: If the metrics table has no sample column.
    """
    mmap = map_columns(list(metrics.columns))
    if "sample" not in mmap:
        raise ValueError(f"No sample-name column found in the metrics table {source}. Columns present: {list(metrics.columns)}")
    have = set(map_columns(list(manifest.columns)))
    keep = [c for canon, c in mmap.items() if canon != "sample" and canon not in have]
    keep += [c for c in metrics.columns if pc.normalise_header(c) in ("<2kb", "fragments_lt2kb") and c not in keep]
    rows, unmatched = match_metric_rows(manifest["sample"].tolist(), metrics[mmap["sample"]].tolist())
    out = manifest.copy()
    merged: dict[str, list[str]] = {}
    for col in keep:
        target = col if col not in out.columns else f"{col} ({source})"
        vals = []
        for s in out["sample"]:
            v = ""
            for i in rows[s]:
                cell = str(metrics.iloc[i][col]).strip()
                if cell.lower() not in pc.UNSET_VALUES:
                    v = cell
                    break
            vals.append(v)
        out[target] = vals
    for s, idx in rows.items():
        if len(idx) > 1:
            merged[s] = [str(metrics.iloc[i][mmap["sample"]]) for i in idx]
    missing = [s for s, idx in rows.items() if not idx]
    if merged:
        warnings.append(f"{len(merged)} sample(s) match several rows of {source} (for example {next(iter(merged))}: {merged[next(iter(merged))][:4]}); "
                        "the first non-missing value per column was used (rows named exactly like the sample first). Check ingest_report.json 'metric_rows_merged'.")
    if missing:
        warnings.append(f"{len(missing)} manifest sample(s) have no row in {source}: {missing[:8]}. Their metrics are missing (rules not evaluated).")
    return out, {"metrics_table": source, "rows_per_sample": {s: len(i) for s, i in rows.items()}, "metric_rows_merged": merged,
                 "unmatched_metric_rows": unmatched[:100], "samples_without_metric_rows": missing}


def column_mapping_records(columns: list[str], source: str) -> tuple[list[dict], list[str], list[str]]:
    """Describe how the columns of a table map to canonical metrics.

    Args:
        columns (list[str]): Raw header names.
        source (str): File label written to each record.

    Returns:
        tuple[list[dict], list[str], list[str]]: Records (canonical, source_column, source), unmapped columns, and
        ambiguity messages.
    """
    amb: list[str] = []
    cmap = map_columns(columns, amb)
    used = set(cmap.values())
    recs = [{"canonical": k, "source_column": v, "source": source} for k, v in cmap.items()]
    unmapped = [c for c in columns if c not in used and pc.normalise_header(c) not in ("<2kb", "fragments_lt2kb")
                and pc.normalise_header(c) not in {a for al in MANIFEST_COLUMNS.values() for a in al}]
    return recs, unmapped, amb


def missing_metric_summary(df: pd.DataFrame) -> dict:
    """List the reported metrics that are absent for every sample, and per sample.

    Args:
        df (pd.DataFrame): samples.tsv content.

    Returns:
        dict: {'all_samples': [metric labels missing everywhere], 'core_missing': [...], 'per_sample': {sample: [labels]}}.
    """
    all_missing, per_sample = [], {}
    for key, label in REPORTED_METRICS.items():
        if key not in df.columns or df[key].isna().all():
            all_missing.append(label)
    for _, r in df.iterrows():
        miss = [label for key, label in REPORTED_METRICS.items() if key not in df.columns or pd.isna(r.get(key))]
        per_sample[str(r["sample"])] = miss
    core = [label for key, label in REPORTED_METRICS.items() if key in CORE_METRICS and label in all_missing]
    if "peaks_primary" in df.columns and df["peaks_primary"].isna().all() and ("frip" not in df.columns or df["frip"].isna().all()):
        core.append("enrichment (FRiP, peak count, TSS enrichment or signal concentration) unless bigWigs give signal concentration")
    return {"all_samples": all_missing, "core_missing": core, "per_sample": per_sample}


def sample_stem(name: str) -> str:
    """Reduce a peak or bigWig file name to the probable sample name (for drafting a manifest only).

    Args:
        name (str): File name such as 'WT_REP1.mLb.clN_peaks.narrowPeak', 'WT_REP1_peaks.broadPeak.gz' or 'WT_REP1.bigWig'.

    Returns:
        str: Stem such as 'WT_REP1'.
    """
    stem = name[4:] if name.startswith("noC_") else name
    stem = stem.split(".")[0]
    return re.sub(r"_peaks$", "", stem)


def scan_directory(root: Path) -> tuple[pd.DataFrame, dict]:
    """Inventory an unknown results directory and draft a manifest for review.

    Finds peak files (narrowPeak, broadPeak, SEACR BED; gzip allowed), bigWigs and candidate metrics tables
    (MultiQC general statistics, and TSV/CSV files whose header maps a sample column plus at least three metrics),
    and groups peaks and bigWigs by the probable sample name. Nothing is evaluated.

    Args:
        root (Path): Directory to scan (depth-limited, Nextflow work directories skipped).

    Returns:
        tuple[pd.DataFrame, dict]: Draft manifest (metadata columns left blank for the reviewer) and a discovery
        record (layout hints, files per kind, metrics-table candidates with their column mapping).

    Raises:
        FileNotFoundError: If root is not a directory.
    """
    if not root.is_dir():
        raise FileNotFoundError(f"Expected a directory to scan at '{root}'.")
    peaks = [p for p in walk_files(root, GENERIC_PEAK_GLOBS) if not GENERIC_PEAK_EXCLUDE.search(p.name)
             and (p.name.removesuffix(".gz").endswith(("Peak")) or SEACR_RE.search(p.name) or re.search(r"\.filter\.bed$|_HiQ", p.name))]
    bws = walk_files(root, BIGWIG_GLOBS)
    candidates = []
    for t in walk_files(root, ("*.tsv", "*.csv", "*.txt")):
        if t.stat().st_size > 20_000_000 or len(candidates) >= 50:
            continue
        try:
            head = pd.read_csv(t, sep="," if t.suffix == ".csv" else "\t", nrows=5, dtype=str)
        except Exception:  # noqa: BLE001 - any unreadable file is simply not a candidate
            continue
        cmap = map_columns(list(head.columns))
        metrics = sorted(k for k in cmap if k in REPORTED_METRICS or k in {"frip_generic", "peak_count_generic", "final_read"})
        if "sample" in cmap and (len(metrics) >= 3 or t.name == "multiqc_general_stats.txt"):
            candidates.append({"path": str(t), "sample_column": cmap["sample"], "metrics": {k: cmap[k] for k in metrics},
                               "multiqc": pc.is_multiqc_table(head.columns)})
    groups: dict[str, dict[str, list[str]]] = {}
    for p in peaks:
        groups.setdefault(sample_stem(p.name), {"peaks": [], "bigwig": []})["peaks"].append(str(p))
    for b in bws:
        groups.setdefault(sample_stem(b.name), {"peaks": [], "bigwig": []})["bigwig"].append(str(b))
    rows = []
    for s, g in sorted(groups.items()):
        rows.append({"sample": s, "condition": "", "replicate": "", "target": "", "assay": "", "peaks": ";".join(g["peaks"]),
                     "peak_type": "", "bigwig": g["bigwig"][0] if len(g["bigwig"]) == 1 else ";".join(g["bigwig"]),
                     "bam": "", "control": "", "is_control": ""})
    draft = pd.DataFrame(rows, columns=["sample", "condition", "replicate", "target", "assay", "peaks", "peak_type", "bigwig", "bam", "control", "is_control"])
    record = {"root": str(root), "layout": detect_layout(root), "n_peak_files": len(peaks), "n_bigwigs": len(bws),
              "metrics_table_candidates": candidates, "broken_symlinks": sorted(set(BROKEN_LINKS)),
              "needs_review": ["fill condition, replicate, target, assay and control for every row",
                               "keep ONE bigWig per row (several were found where the cell holds ';')",
                               "remove peak files that are not the primary set (relaxed, pooled, replicated/IDR sets)",
                               "rename 'sample' to match the metrics table rows"]}
    return draft, record


def apply_metadata_row(row: dict, srow: pd.Series, columns: list[str], targets_doc: dict, warnings: list[str],
                       sample: str, label: str) -> list[str]:
    """Apply user-declared metadata (sample sheet or manifest row) to a sample row.

    Args:
        row (dict): Sample row (modified in place).
        srow (pd.Series): Declared values for this sample (canonical column names).
        columns (list[str]): Columns present in the declaring table.
        targets_doc (dict): targets.json contents.
        warnings (list[str]): Extended in place.
        sample (str): Sample name (for messages).
        label (str): 'sample sheet' or 'manifest' (recorded in target_source and notes).

    Returns:
        list[str]: Names of the fields that were set.
    """
    user_fields: list[str] = []

    def val(col: str) -> str:
        return str(srow[col]).strip() if col in columns else ""

    for col, key in (("target", "target"), ("condition", "condition"), ("replicate_group", "replicate_group"),
                     ("control_sample", "control_sample"), ("assay", "assay")):
        if val(col) not in {"", "NA", "n/a"} and val(col).lower() not in pc.UNSET_VALUES:
            row[key] = val(col)
            user_fields.append(key)
    if val("replicate") and val("replicate").lower() not in pc.UNSET_VALUES:
        row["replicate_label"] = val("replicate")
    if val("is_control"):
        row["is_control_user"] = val("is_control").lower() in {"yes", "true", "1", "y"}
    if "target" in user_fields:
        row["target_class"], why = pc.classify_target(row["target"], targets_doc)
        row["inference_notes"] = (row.get("inference_notes") or "") + f"; {label} target -> class {row['target_class']} ({why})"
        row["target_source"] = label
    if val("target_class").lower() not in pc.UNSET_VALUES:
        tc = val("target_class")
        if tc not in pc.KNOWN_TARGET_CLASSES:
            warnings.append(f"{label} target_class '{tc}' for {sample} is not one of {sorted(pc.KNOWN_TARGET_CLASSES)}; it is used as given.")
        row["target_class"] = tc
        user_fields.append("target_class")
    if val("peak_mode").lower() not in pc.UNSET_VALUES:
        row["peak_mode_user"] = val("peak_mode").lower()
        user_fields.append("peak_mode")
        if row["peak_mode_user"] not in pc.PEAK_MODES:
            warnings.append(f"{label} peak_mode '{row['peak_mode_user']}' for {sample} is not one of {sorted(pc.PEAK_MODES)}; the list-based expectation is used.")
            row.pop("peak_mode_user")
    if val("lab_id").lower() not in pc.UNSET_VALUES:
        row["lab_id"] = val("lab_id")
    if val("include").lower() in {"no", "false", "0", "n"}:
        row["excluded_by_user"] = True
    return user_fields


def build_samples(root: Path | None, layout: dict, protocol: str, metrics: pd.DataFrame, warnings: list[str],
                  peaks_dir: Path | None, coverage_dir: Path | None, coverage_set: str, targets_doc: dict,
                  sample_sheet: Path | None, frip_rows: list[dict], bigwig_suffix: str | None = None,
                  lab_ids: dict[str, str] | None = None, manifest: tuple[pd.DataFrame, dict] | None = None) -> tuple[pd.DataFrame, dict]:
    """Combine metrics, peak files, bigWigs and metadata into the canonical table.

    Args:
        root (Path | None): Results directory (None in generic mode without one).
        layout (dict): Output of detect_layout.
        protocol (str): 'chip', 'cutrun', 'cuttag' or 'atac'.
        metrics (pd.DataFrame): Canonical metrics from canonicalise().
        warnings (list[str]): Warnings gathered so far (extended in place).
        peaks_dir (Path | None): Directory with peak files.
        coverage_dir (Path | None): Directory with bigWigs.
        coverage_set (str): 'auto', 'seqDepthNorm', 'spikeNorm' or 'root'.
        targets_doc (dict): targets.json contents.
        sample_sheet (Path | None): Optional user sheet that overrides inference.
        frip_rows (list[dict]): Rows from load_frip_scores.
        bigwig_suffix (str | None): Preferred bigWig suffix.
        lab_ids (dict[str, str] | None): Sample -> lab ID.
        manifest (tuple[pd.DataFrame, dict] | None): Output of read_manifest(); its metadata sits between inference
            and the sample sheet, and its declared peak/bigWig paths take precedence over directory discovery.

    Returns:
        tuple[pd.DataFrame, dict]: Sample table and the ingest report.
    """
    lab_ids = lab_ids or {}
    generic = layout.get("layout") == "generic"
    man_df, man_info = manifest if manifest is not None else (None, {"per_sample": {}})
    man_paths = man_info.get("per_sample", {})
    samples = metrics["sample"].tolist()
    if len(set(samples)) != len(samples):
        dup = sorted({s for s in samples if samples.count(s) > 1})
        raise ValueError(f"Sample names are not unique in the metrics table: {dup}")
    report: dict = {"layout": layout, "protocol": protocol, "warnings": warnings, "unmatched_peak_files": [],
                    "unmatched_bigwigs": [], "peak_count_mismatches": [], "sample_sheet": str(sample_sheet) if sample_sheet else None}
    if generic:
        # Other pipelines nest their outputs (nf-core: <aligner>/merged_library/macs2/narrow_peak/), so the generic route
        # walks the directory tree and allows '.', '_' or '-' after the sample name (MACS: <name>_peaks.narrowPeak).
        peak_files, unm = assign_files_to_samples(samples, walk_files(peaks_dir, GENERIC_PEAK_GLOBS)) if peaks_dir else ({s: [] for s in samples}, [])
        unm = [p for p in unm if classify_cab_named(p, "", protocol) or classify_generic_peak_file(p, None, False, False) is not None]
    else:
        peak_files, unm = find_sample_files(samples, peaks_dir, globs=PEAK_SUFFIX_GLOBS) if peaks_dir else ({s: [] for s in samples}, [])
        unm = [p for p in unm if classify_peak_file(p, "", protocol) is not None]
    for s, rec in man_paths.items():
        if rec.get("peaks") and s in peak_files:
            peak_files[s] = list(rec["peaks"])  # declared files replace discovered ones for this sample
    report["unmatched_peak_files"] = [p.name for p in unm][:50]
    # Peak files that match a sample but carry no recognised caller/mode name are ignored; say so, so a broad call saved
    # under a plain name (for example <sample>.bed) is not lost silently. FDR50 and LoQ files are ignored on purpose, and
    # so are the optional CUT&RUN SEACR sets (*.seacr_*), which are reported from the summary table, not graded.
    if generic:
        unrecognised = sorted({p.name for s, files_s in peak_files.items() for p in files_s if not man_paths.get(s, {}).get("peaks")
                               and classify_cab_named(p, s, protocol) is None and classify_generic_peak_file(p, None, False, False) is None
                               and not GENERIC_PEAK_EXCLUDE.search(p.name)})
    else:
        unrecognised = sorted({p.name for s, files_s in peak_files.items() for p in files_s
                               if classify_peak_file(p, s, protocol) is None and not re.search(r"FDR50|LoQ|\.seacr_", p.name)})
    report["unrecognised_peak_files"] = unrecognised[:50]
    report["pipeline_error_files"] = pipeline_error_files(root)
    if report["pipeline_error_files"]:
        warnings.append(f"SERIOUS: {len(report['pipeline_error_files'])} pipeline ERROR file(s) found next to the results (for example {report['pipeline_error_files'][0]}). Read them before trusting the run.")
    if unrecognised:
        warnings.append(f"{len(unrecognised)} peak file(s) have no recognised caller or mode name and were ignored (for example {unrecognised[0]}). "
                        "A broad call saved under a plain name must be renamed (for example *.macs2.filter.broadPeak or *.sicer.filter.bed) or the pattern added.")
    bw_main: dict[str, list[Path]] = {s: [] for s in samples}
    bw_spike: dict[str, list[Path]] = {s: [] for s in samples}
    if coverage_dir and coverage_dir.is_dir() and generic:
        bw_main, unm_bw = assign_files_to_samples(samples, walk_files(coverage_dir, BIGWIG_GLOBS))
        report["unmatched_bigwigs"] = [p.name for p in unm_bw][:50]
    elif coverage_dir and coverage_dir.is_dir():
        sub_seq, sub_spk = coverage_dir / "seqDepthNorm", coverage_dir / "spikeNorm"
        if sub_seq.is_dir() or sub_spk.is_dir():
            bw_main, unm_bw = find_sample_files(samples, sub_seq, globs=("*.bw", "*.bigWig", "*.bigwig"))
            bw_spike, _ = find_sample_files(samples, sub_spk, globs=("*.bw", "*.bigWig", "*.bigwig"))
        else:
            bw_main, unm_bw = find_sample_files(samples, coverage_dir, globs=("*.bw", "*.bigWig", "*.bigwig"))
        report["unmatched_bigwigs"] = [p.name for p in unm_bw][:50]
    rows = []
    sheet = None
    if sample_sheet:
        sheet = read_table(sample_sheet)
        sheet.columns = [pc.normalise_header(c) for c in sheet.columns]
        if "sample" not in sheet.columns:
            raise ValueError(f"The sample sheet '{sample_sheet}' needs a 'sample' column; found {list(sheet.columns)}.")
        missing = sorted(set(sheet["sample"]) - set(samples))
        if missing:
            raise ValueError(f"Samples in the sample sheet that are absent from the results: {missing}. Names must match the report exactly.")
        sheet = sheet.set_index("sample")
    man_meta = None
    if man_df is not None:
        man_meta = man_df.rename(columns={"control": "control_sample"}).set_index("sample")
    for _, mrow in metrics.iterrows():
        s = mrow["sample"]
        tbl = {k: mrow[k] for k in metrics.columns if k.startswith("tbl_")}
        inferred = pc.infer_sample_fields(s, targets_doc, antigen=tbl.get("tbl_antigen"))
        row = {k: (None if (isinstance(v, float) and pd.isna(v)) else v) for k, v in mrow.items() if not k.startswith("tbl_") and k != "lt2kb"}
        row.update(inferred)
        row["assay"] = protocol
        row["lab_id"] = lab_ids.get(s, "")
        if row["lab_id"] and row["target"] == "unknown":
            sug = suggest_from_lab_id(row["lab_id"], targets_doc)
            if sug:
                row.update(sug)
                row["inference_notes"] = (row.get("inference_notes") or "") + f"; target/condition SUGGESTED from lab ID '{row['lab_id']}' (review)"
        user_fields: list[str] = []
        man_fields: list[str] = []
        if man_meta is not None and s in man_meta.index:
            man_fields = apply_metadata_row(row, man_meta.loc[s], list(man_meta.columns), targets_doc, warnings, s, "manifest")
        if sheet is not None and s in sheet.index:
            user_fields = apply_metadata_row(row, sheet.loc[s], list(sheet.columns), targets_doc, warnings, s, "sample sheet")
        if man_fields and not user_fields:
            row["inference_confidence"] = "manifest (" + ",".join(man_fields) + ")"
        user_fields = sorted(set(user_fields) | set(man_fields)) if user_fields else user_fields
        if user_fields:
            row["inference_confidence"] = "user (" + ",".join(user_fields) + ")"
        if protocol == "atac" and row["target"] == "unknown" and "target" not in user_fields and "target" not in man_fields:
            row["target"], row["target_source"], row["target_class"] = "ATAC", "assay (ATAC-seq has no antigen)", "accessibility"
            row["inference_confidence"] = "high" if not user_fields else row["inference_confidence"]
        if row.get("lab_id") and row["target"] == "unknown" and row.get("target_source") != "lab ID (suggested)" and "target" not in user_fields + man_fields:
            sug = suggest_from_lab_id(row["lab_id"], targets_doc)
            if sug:
                row.update(sug)
        row["is_control"] = bool(row.pop("is_control_user", row["target_class"] == "control"))
        if row["is_control"] and row["target_class"] != "control":
            row["target_class"] = "control"
        if tbl.get("tbl_control_sample") not in (None, "", "N/A", "n/a", "NA", "control") and not row.get("control_sample"):
            row["control_sample"] = tbl["tbl_control_sample"]
        row["control_sample"] = row.get("control_sample") or ""
        row["peak_mode_expected"], row["peak_mode_source"] = pc.expected_peak_mode(row["target"], row["target_class"], row.pop("peak_mode_user", None))
        row["assay_class"] = pc.assay_class(row["assay"], row["target_class"], row["peak_mode_expected"])
        # Peak files and counts for HiQ contexts.
        files: dict[tuple[str, str], Path] = {}
        counts: dict[tuple[str, str], int | None] = {}
        callers: dict[tuple[str, str], str] = {}
        if generic:
            declared = bool(man_paths.get(s, {}).get("peaks"))
            hint = man_paths.get(s, {}).get("peak_type")
            cands: dict[tuple[str, str], list[tuple[Path, str]]] = {}
            for p in peak_files.get(s, []):
                cab = classify_cab_named(p, s, protocol)
                cls = (cab[0], cab[1], "CAB file naming") if cab else classify_generic_peak_file(
                    p, row["peak_mode_expected"], bool(row["control_sample"]), row["is_control"], hint, declared)
                if cls is None:
                    if declared:
                        raise ValueError(f"Manifest peak file '{p}' of {s} is not a narrowPeak, broadPeak, SEACR or BED file.")
                    continue
                cands.setdefault(cls[:2], []).append((p, cls[2]))
            for key, lst in cands.items():
                if len(lst) > 1 and all(c == "SEACR" for _, c in lst):
                    strict = [x for x in lst if "stringent" in x[0].name]
                    lst = strict[:1] if len(strict) == 1 else lst
                if len(lst) > 1:
                    if declared:
                        raise ValueError(f"Manifest declares {len(lst)} {key[0]} peak files for {s} ({[x[0].name for x in lst]}); give one file per peak type.")
                    report.setdefault("ambiguous_peak_files", {})[s] = [str(x[0]) for x in lst]
                    warnings.append(f"{s}: {len(lst)} candidate {key[0]} peak files were found ({[x[0].name for x in lst][:4]}); none was used. "
                                    "Name the primary peak file in a manifest (--manifest, column 'peaks').")
                    continue
                files[key] = lst[0][0]
                callers[key] = lst[0][1]
                counts[key] = count_peaks(lst[0][0])
                if lst[0][1] == "SEACR" and not hint:
                    warnings.append(f"{s}: SEACR peaks ({lst[0][0].name}) were typed '{key[0]}' from the target's expected peak mode; the FRiP and "
                                    "peak-count limits were set for MACS-style calls, so read them as indicative.")
                if lst[0][1].startswith("BED") and not hint:
                    warnings.append(f"{s}: declared BED peaks ({lst[0][0].name}) have no peak_type; typed '{key[0]}' from the target's expected peak mode.")
        else:
            for p in peak_files.get(s, []):
                cls = classify_peak_file(p, s, protocol)
                if cls is None:
                    continue
                ptype, mode, _ = cls
                files[(ptype, mode)] = p
                counts[(ptype, mode)] = count_peaks(p)
        for ptype in ("narrow", "broad"):
            for mode, tkey in (("noc", f"tbl_{ptype}_noc"), ("ctrl", f"tbl_{ptype}_ctrl")):
                tv = tbl.get(tkey)
                if tv not in (None, "", "N/A", "n/a", "NA") and "," not in str(tv):
                    tcount = int(pc.to_float(tv))
                    if (ptype, mode) in counts and counts[(ptype, mode)] != tcount:
                        report["peak_count_mismatches"].append({"sample": s, "context": f"{ptype} {mode}", "file": counts[(ptype, mode)], "table": tcount})
                    counts.setdefault((ptype, mode), tcount)
            mode_vals = split_mode_values(tbl.get(f"tbl_{ptype}_hiq_peak_count", ""), tbl.get(f"tbl_{ptype}_control_mode", ""))
            for mname, mode in (("paired_control", "ctrl"), ("no_control", "noc")):
                if mname in mode_vals and mode_vals[mname] not in ("N/A", "n/a", ""):
                    counts.setdefault((ptype, mode), int(pc.to_float(mode_vals[mname])))
        pcount = tbl.get("tbl_peak_count_generic")
        if not counts and pcount not in (None, "", "N/A", "n/a", "NA") and pc.to_float(pcount) is not None:
            ptype = man_paths.get(s, {}).get("peak_type") or ("broad" if row["peak_mode_expected"] == "broad" else "narrow")
            mode = "noc" if (row["is_control"] or not row["control_sample"]) else "ctrl"
            counts[(ptype, mode)] = int(pc.to_float(pcount))
            row["peak_count_source"] = "metrics table (no peak file; type and control mode assumed)"
        s_frip = [r for r in frip_rows if r["sample"] == s]
        row = select_primary(row, files, counts, tbl, s_frip, row["is_control"], row["target_class"], row["peak_mode_expected"])
        add_peak_mode_metrics(row, files)
        if generic and row.get("peak_type") and callers:
            key = next((k for k in callers if k[0] == row["peak_type"]), None)
            if key is not None:
                row["peak_context"] = f"{key[0]} {'control-paired' if key[1] == 'ctrl' else 'no-control'} ({callers[key]}; control mode assumed from the declared control)"
        row["peak_files"] = json.dumps({f"{k[0]}_{k[1]}": str(v) for k, v in files.items()})
        row["n_peak_files"] = len(files) if (peaks_dir is not None or man_paths.get(s, {}).get("peaks")) else None  # None = not checked
        if generic and row["is_control"] and not files:
            row["n_peak_files"] = None  # other pipelines often call no peaks on inputs/IgG; not an integrity problem there
        main_all = bw_main.get(s, [])
        spk_all = bw_spike.get(s, [])
        if man_paths.get(s, {}).get("bigwig"):
            main_all = [man_paths[s]["bigwig"]]
        if coverage_set == "spikeNorm":
            main_all, spk_all = spk_all, main_all
        chosen, others = pick_bigwig(main_all, protocol, bigwig_suffix, s, warnings)
        spk, _ = pick_bigwig(spk_all, protocol, None, s, warnings)
        row["bigwig"] = str(chosen) if chosen else ""
        row["bigwig_alternatives"] = json.dumps([str(o) for o in others])
        row["bigwig_spike"] = str(spk) if spk else ""
        row["replicate_group"] = row.get("replicate_group") or (f"{row['target']}|{row['condition']}" if row["target"] != "unknown" else f"unknown|{row['condition']}")
        rows.append(row)
    df = pd.DataFrame(rows)
    # A complete standard report has a peak file for every library. A sample with no peak file AND no peak count in the
    # summary table is a serious integrity problem. A sample whose table records a count but has no file is not: the
    # pipeline delivers only non-empty HiQ filtered files, so a legitimate 0 (for example an IgG whose few peaks all fall
    # in the blacklist) has a count of 0 and no file in Peaks/.
    if peaks_dir is not None or any(r.get("peaks") for r in man_paths.values()):
        no_file = [r["sample"] for r in rows if r.get("n_peak_files") == 0]
        report["samples_without_peak_files"] = [r["sample"] for r in rows if r.get("n_peak_files") == 0 and r.get("peaks_any") is None]
        report["samples_with_zero_peaks_no_file"] = [s for s in no_file if s not in report["samples_without_peak_files"]]
    else:
        report["samples_without_peak_files"], report["samples_with_zero_peaks_no_file"] = [], []
    if report["samples_without_peak_files"] and generic:
        n_miss = len(report["samples_without_peak_files"])
        warnings.append(f"SERIOUS: no peak file found or declared for {n_miss} of {len(samples)} sample(s) ({', '.join(report['samples_without_peak_files'][:6])}"
                        f"{'...' if n_miss > 6 else ''}). Name the primary peak file in the manifest 'peaks' column (or check that peak calling ran). "
                        "The peak-based rules cannot be evaluated for these samples.")
    elif report["samples_without_peak_files"]:
        n_miss = len(report["samples_without_peak_files"])
        warnings.append(f"SERIOUS: no peak file and no peak count for {n_miss} of {len(samples)} sample(s) ({', '.join(report['samples_without_peak_files'][:6])}"
                        f"{'...' if n_miss > 6 else ''}). This is unusual for a complete run. Check the pipeline logs for scheduler memory kills, "
                        "empty intermediate files and any ERROR file, and check whether peak outputs were moved. The peak-based rules cannot be evaluated for these samples.")
    if report["samples_with_zero_peaks_no_file"]:
        z = report["samples_with_zero_peaks_no_file"]
        warnings.append(f"{len(z)} sample(s) have 0 HiQ peaks after the blacklist filter according to the summary table, so no peak file was delivered "
                        f"({', '.join(z[:6])}{'...' if len(z) > 6 else ''}); they are graded with 0 peaks.")
    if "lab_id" not in df.columns:
        df["lab_id"] = ""
    df["lab_id"] = df["lab_id"].fillna("")
    n_lab = int((df["lab_id"] != "").sum())
    report["n_lab_ids"] = n_lab
    if 0 < n_lab < len(df):
        warnings.append(f"Only {n_lab} of {len(df)} samples have a lab ID; labels in the figures fall back to the original name for the rest.")
    if "excluded_by_user" not in df.columns:
        df["excluded_by_user"] = False
    df["excluded_by_user"] = df["excluded_by_user"].fillna(False).astype(bool)
    if BROKEN_LINKS:
        report["broken_symlinks"] = sorted(set(BROKEN_LINKS))
        warnings.append(f"{len(set(BROKEN_LINKS))} peak/bigWig symlink(s) are dangling and were NOT used (listed in ingest_report.json 'broken_symlinks'); the affected samples lack that evidence. Repair the links or pass --peaksDir/--bigwigDir pointing at real files.")
    report["n_samples"] = len(df)
    report["n_with_bigwig"] = int((df["bigwig"] != "").sum())
    report["n_with_peaks"] = int(df["peaks_primary"].notna().sum())
    report["n_unknown_target"] = int((df["target"] == "unknown").sum())
    return df, report


def ingest(results_dir: Path | None, protocol: str | None, metrics_table: Path | None, peaks_dir: Path | None,
           bigwig_dir: Path | None, coverage_set: str, sample_sheet: Path | None, targets_path: Path | None,
           bigwig_suffix: str | None = None, lab_id_map: Path | None = None, manifest: Path | None = None) -> tuple[pd.DataFrame, dict]:
    """Run the full ingest for any supported layout.

    Route selection (logged and written to ingest_report.json 'input_route'):

    1. ``manifest`` given -> manifest route (samples, metadata and file paths from the manifest; metrics from its
       metric columns, ``metrics_table`` or a single MultiQC table found under ``results_dir``).
    2. ``metrics_table`` given -> metrics-table route (samples are the table rows; files discovered by name).
    3. ``results_dir`` with a CAB layout -> CAB standard report or CAB PeakQC route.
    4. ``results_dir`` without a CAB layout -> discovery route (one MultiQC general-statistics table plus peak files
       and bigWigs named after its samples).

    Args:
        results_dir (Path | None): Results directory of any pipeline (None with a manifest or metrics table only).
        protocol (str | None): Protocol override ('chip', 'cutrun', 'cuttag', 'atac').
        metrics_table (Path | None): Generic metrics table (TSV/CSV, MultiQC general statistics accepted).
        peaks_dir (Path | None): Peak directory override (walked recursively in the generic routes).
        bigwig_dir (Path | None): bigWig directory override (walked recursively in the generic routes).
        coverage_set (str): 'auto', 'seqDepthNorm', 'spikeNorm' (CAB PeakQC only).
        sample_sheet (Path | None): User sample sheet (highest metadata precedence).
        targets_path (Path | None): targets.json override.
        bigwig_suffix (str | None): Preferred bigWig suffix when a sample has several (for example '.s120bp.bw').
        lab_id_map (Path | None): Optional TSV (sample, lab_id); otherwise a sibling '*LabIDs*' folder is searched.
        manifest (Path | None): Sample manifest (see read_manifest()).

    Returns:
        tuple[pd.DataFrame, dict]: Samples table and ingest report.

    Raises:
        ValueError: If the protocol cannot be determined, the samples cannot be identified, or inputs are inconsistent.
    """
    targets_doc = pc.load_targets(targets_path)
    warnings: list[str] = []
    frip_rows: list[dict] = []
    BROKEN_LINKS.clear()
    man = None
    merge_record: dict = {}
    mapping_records: list[dict] = []
    unmapped: list[str] = []
    ambiguous: list[str] = []
    root = results_dir
    if results_dir is not None and not results_dir.is_dir():
        raise FileNotFoundError(f"--resultsDir '{results_dir}' is not a directory.")
    cab_layout = detect_layout(results_dir) if results_dir is not None else None
    if manifest is not None or metrics_table is not None or (cab_layout is not None and cab_layout["layout"] == "generic"):
        layout = {"layout": "generic", "protocol": None, "evidence": [], "stats_files": [],
                  "hints": (cab_layout or {}).get("hints", [])}
        metrics_raw, used = None, None
        if metrics_table is not None:
            metrics_raw, used = read_table(metrics_table), metrics_table.name
            layout["evidence"].append(f"metrics table {metrics_table}")
        elif results_dir is not None:
            found = find_multiqc_tables(results_dir)
            if len(found) > 1:
                raise ValueError(f"Several MultiQC general-statistics tables under '{results_dir}': {[str(f) for f in found[:6]]}. "
                                 "Pass the right one with --metricsTable.")
            if found:
                metrics_raw, used = read_table(found[0]), str(found[0].relative_to(results_dir))
                layout["evidence"].append(f"MultiQC general statistics found: {used}")
        if manifest is not None:
            man = read_manifest(manifest)
            route = "manifest"
            layout["evidence"].append(f"manifest {manifest} ({man[1]['n_samples']} samples)")
            raw = man[0]
            mapping_records += column_mapping_records([c for c in raw.columns], manifest.name)[0]
            if metrics_raw is not None:
                raw, merge_record = merge_manifest_metrics(raw, metrics_raw, used, warnings)
                recs, unmapped, ambiguous = column_mapping_records(list(metrics_raw.columns), used)
                mapping_records += recs
            src = f"manifest {manifest.name}" + (f" + {used}" if used else "")
            if man[1]["protocol"]:
                if protocol and protocol != man[1]["protocol"]:
                    raise ValueError(f"--protocol {protocol} contradicts the manifest assay '{man[1]['protocol']}'. Fix one of them.")
                protocol = man[1]["protocol"]
        elif metrics_raw is not None:
            route = "metrics_table" if metrics_table is not None else "discovery"
            raw, src = metrics_raw, used
            recs, unmapped, ambiguous = column_mapping_records(list(raw.columns), used)
            mapping_records += recs
            if pc.is_multiqc_table(raw.columns):
                warnings.append("The metrics table is a MultiQC general-statistics export: its rows are named per tool input (for example per read "
                                "file), so one library may appear as several samples. Prefer a manifest (--manifest) that names each library once.")
        else:
            raise ValueError(f"'{results_dir}' is neither a CAB standard report (Stats/*.StatsAll.dat) nor a CAB PeakQC delivery "
                             "(Stats/summary_statistics*.tsv), and no metrics table was found or given, so the samples cannot be identified. "
                             "Draft a manifest with 'pqc_inputs.py --scanDir <dir> --outDir <runDir>/prepared', review it, and pass --manifest "
                             "(or pass --metricsTable).")
        metrics, w = canonicalise(raw, protocol, src)
        warnings += w
        warnings += ambiguous
        used = src
    else:
        if results_dir is None:
            raise ValueError("Provide --resultsDir, --manifest or --metricsTable.")
        layout = cab_layout
        route = "cab_standard_report" if layout["layout"] == "universal_wrapper" else "cab_peakqc"
        protocol = protocol or layout["protocol"]
        if layout["layout"] == "peakqc":
            metrics, w, used = parse_peakqc(results_dir, protocol)
            frip_rows = load_frip_scores(results_dir)
            src_file = results_dir / "Stats" / used
            mapping_records += column_mapping_records(list(read_table(src_file).columns), used)[0]
        else:
            metrics, w = parse_universal_wrapper(results_dir, protocol)
            used = "Stats/*.StatsAll.dat"
            first = sorted((results_dir / "Stats").glob("*.StatsAll.dat"))[0]
            mapping_records += column_mapping_records(list(read_table(first).columns), used)[0]
        warnings += w
    protocol = protocol or layout.get("protocol")
    if protocol not in {"chip", "cutrun", "cuttag", "atac"}:
        raise ValueError("The protocol could not be determined from the inputs. Pass --protocol chip|cutrun|cuttag|atac (or fill the manifest 'assay' column).")
    if layout["protocol"] and protocol != layout["protocol"]:
        warnings.append(f"--protocol {protocol} overrides the protocol detected from the report ({layout['protocol']}).")
    if layout["layout"] == "generic":
        if peaks_dir is None and root is not None:
            peaks_dir = root / "Peaks" if (root / "Peaks").is_dir() else root
        if bigwig_dir is None and root is not None:
            bigwig_dir = root / "Coverage" if (root / "Coverage").is_dir() else root
    else:
        if peaks_dir is None and root is not None and (root / "Peaks").is_dir():
            peaks_dir = root / "Peaks"
        if bigwig_dir is None and root is not None and (root / "Coverage").is_dir():
            bigwig_dir = root / "Coverage"
    lab_ids, lab_src = find_lab_ids(root, metrics["sample"].astype(str).tolist(), lab_id_map)
    if lab_ids:
        warnings.append(f"Lab IDs for {len(lab_ids)} sample(s) taken from {lab_src}; they are used in figure labels and as a SUGGESTION for target/condition (review the sample sheet).")
    df, report = build_samples(root, layout, protocol, metrics, warnings, peaks_dir, bigwig_dir, coverage_set, targets_doc, sample_sheet,
                               frip_rows, bigwig_suffix, lab_ids, man)
    report["input_route"] = route
    report["lab_id_source"] = lab_src
    existing = []
    if root is not None and root.is_dir() and layout["layout"] != "generic":
        for pat in ("supplementaryFiles/PCA*", "supplementaryFiles/correlationHeatmaps*", "Reports/MultiQC/*.html", "*.STDrep.*.html"):
            existing += [str(p.relative_to(root)) for p in sorted(root.glob(pat))][:5]
    report["existing_signal_plots"] = existing
    report["metrics_source"] = used
    report["peaks_dir"] = str(peaks_dir) if peaks_dir else None
    report["bigwig_dir"] = str(bigwig_dir) if bigwig_dir else None
    report["coverage_set"] = coverage_set
    report["column_mapping"] = mapping_records
    report["unmapped_columns"] = unmapped[:100]
    report["metric_merge"] = merge_record
    if man is not None:
        report["manifest"] = {k: v for k, v in man[1].items() if k != "per_sample"}
    miss = missing_metric_summary(df)
    report["metrics_missing"] = miss
    if miss["all_samples"]:
        warnings.append(f"Metrics absent for every sample (rules NOT evaluated, never assumed to pass): {', '.join(miss['all_samples'])}.")
    if miss["core_missing"]:
        warnings.append(f"Core evidence missing for every sample: {', '.join(miss['core_missing'])}. Samples cannot be rated GOOD (INCONCLUSIVE at best) "
                        "until these metrics are supplied (add the column to the metrics table or manifest; see references/input-layouts.md).")
    return df, report


def write_outputs(df: pd.DataFrame, report: dict, out_dir: Path) -> None:
    """Write samples.tsv, sampleSheet.draft.tsv and ingest_report.json.

    Args:
        df (pd.DataFrame): Samples table.
        report (dict): Ingest report.
        out_dir (Path): Output directory (created).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_dir / "samples.tsv", sep="\t", index=False, na_rep="NA")
    draft = df[["sample", "lab_id", "target", "target_class", "peak_mode_expected", "condition", "replicate_group", "is_control", "control_sample", "assay",
                "inference_confidence", "inference_notes"]].copy()
    draft["include"] = "yes"
    ctrls = df.loc[df["is_control"].astype(bool), "sample"].tolist()
    if len(ctrls) == 1:
        blank = (draft["control_sample"].fillna("") == "") & ~df["is_control"].astype(bool) & (df["target"] != "unknown")
        draft.loc[blank, "control_sample"] = ctrls[0]
        draft.loc[blank, "inference_notes"] = draft.loc[blank, "inference_notes"].fillna("") + f"; control_sample prefilled with the only control ({ctrls[0]}), review"
    draft["is_control"] = draft["is_control"].map({True: "yes", False: "no"})
    draft.to_csv(out_dir / "sampleSheet.draft.tsv", sep="\t", index=False)
    pd.DataFrame(report.get("column_mapping", []), columns=["canonical", "source_column", "source"]).to_csv(
        out_dir / "column_mapping.tsv", sep="\t", index=False)
    pc.write_json(out_dir / "ingest_report.json", report)


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point.

    Args:
        argv (list[str] | None): Argument list; defaults to sys.argv[1:].

    Returns:
        int: Exit status (0 on success, 2 on invalid input).
    """
    ap = argparse.ArgumentParser(description="Ingest peak-calling results of any pipeline into samples.tsv (CAB standard report and CAB PeakQC "
                                             "layouts are auto-detected; other pipelines through --manifest, --metricsTable or directory discovery), "
                                             "or draft a manifest from an unknown directory with --scanDir.")
    ap.add_argument("--resultsDir", type=Path, help="Results directory of any pipeline (CAB layouts are auto-detected).")
    ap.add_argument("--outDir", type=Path, required=True, help="Output directory for samples.tsv, column_mapping.tsv and ingest_report.json "
                                                                "(with --scanDir: manifest.draft.tsv and discovery.json). The log goes to <outDir>/logs/pqc_inputs.log.")
    ap.add_argument("--manifest", type=Path, help="Sample manifest TSV/CSV: sample, condition, replicate, target, assay, peaks, peak_type, bigwig, bam, control "
                                                  "(+ optional metric columns). Most reliable route for non-CAB pipelines.")
    ap.add_argument("--scanDir", type=Path, help="Inventory this directory and write a draft manifest for review; nothing is evaluated.")
    ap.add_argument("--protocol", choices=["chip", "cutrun", "cuttag", "atac"], help="Override the detected protocol.")
    ap.add_argument("--metricsTable", type=Path, help="Metrics TSV/CSV (column synonyms, MultiQC general statistics accepted).")
    ap.add_argument("--peaksDir", type=Path, help="Directory with peak files (default: <resultsDir>/Peaks, or <resultsDir> walked recursively for non-CAB layouts).")
    ap.add_argument("--bigwigDir", type=Path, help="Directory with bigWig files (default: <resultsDir>/Coverage, or <resultsDir> walked recursively for non-CAB layouts).")
    ap.add_argument("--coverageSet", choices=["auto", "seqDepthNorm", "spikeNorm"], default="auto", help="CAB PeakQC bigWig set to use for signal comparisons (default auto = seqDepthNorm).")
    ap.add_argument("--bigwigSuffix", help="Preferred bigWig suffix when a sample has several (CUT&RUN reports: .CRall.bw default, .s120bp.bw for TF-sized fragments, .b150bp.bw nucleosomal; ATAC: .free.bw default, .nuc.bw).")
    ap.add_argument("--sampleSheet", type=Path, help="Reviewed sample sheet that overrides inferred and manifest metadata.")
    ap.add_argument("--labIdMap", type=Path, help="TSV (sample, lab_id) giving meaningful names; otherwise a sibling '*LabIDs*' folder is searched.")
    ap.add_argument("--targets", type=Path, help="Override assets/targets.json.")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)
    pc.set_log_file(args.outDir / "logs" / "pqc_inputs.log")
    log = pc.get_logger("pqc_inputs", args.verbose)
    log.info("pqc_inputs %s %s; command: %s", pc.SKILL_NAME, pc.SKILL_VERSION, " ".join(sys.argv))
    try:
        if args.scanDir is not None:
            draft, record = scan_directory(args.scanDir)
            args.outDir.mkdir(parents=True, exist_ok=True)
            draft.to_csv(args.outDir / "manifest.draft.tsv", sep="\t", index=False)
            pc.write_json(args.outDir / "discovery.json", record)
            log.info("Scanned %s: %d peak files, %d bigWigs, %d metrics-table candidate(s), %d draft manifest rows -> %s",
                     args.scanDir, record["n_peak_files"], record["n_bigwigs"], len(record["metrics_table_candidates"]), len(draft),
                     args.outDir / "manifest.draft.tsv")
            for h in record["layout"].get("hints", []):
                log.info("Layout hint: %s", h)
            log.warning("The draft manifest is a starting point: fill condition, replicate, target, assay and control, keep one primary peak file "
                        "and one bigWig per library, and have the user confirm it before use.")
            return 0
        df, report = ingest(args.resultsDir, args.protocol, args.metricsTable, args.peaksDir, args.bigwigDir, args.coverageSet, args.sampleSheet,
                            args.targets, args.bigwigSuffix, args.labIdMap, args.manifest)
    except (ValueError, FileNotFoundError) as exc:
        log.error("Ingest failed: %s", exc)
        return 2
    write_outputs(df, report, args.outDir)
    log_ingest_summary(log, report)
    return 0


def log_ingest_summary(log, report: dict) -> None:
    """Log the detected layout, route, column mapping, missing metrics and warnings of an ingest.

    Args:
        log (logging.Logger): Logger.
        report (dict): Ingest report from ingest().
    """
    lay = report["layout"]
    log.info("Layout: %s; input route: %s; protocol: %s; metrics from: %s", lay["layout"], report.get("input_route"), report["protocol"], report.get("metrics_source"))
    for e in lay.get("evidence", []):
        log.info("Layout evidence: %s", e)
    for h in lay.get("hints", []):
        log.info("Layout hint: %s", h)
    mapped = ", ".join(f"{r['canonical']}<-'{r['source_column']}'" for r in report.get("column_mapping", []) if r["canonical"] != "sample")
    log.info("Column mapping: %s", mapped or "none")
    if report.get("unmapped_columns"):
        log.info("Columns not used: %s", ", ".join(report["unmapped_columns"][:30]))
    log.info("Ingested %d samples; %d with bigWig, %d with peaks, %d with unknown target.",
             report["n_samples"], report["n_with_bigwig"], report["n_with_peaks"], report["n_unknown_target"])
    for w in report["warnings"]:
        log.warning(w)


if __name__ == "__main__":
    raise SystemExit(main())
