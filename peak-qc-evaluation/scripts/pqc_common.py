#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: pqc_common.py
# Description:
# Shared helpers for peak-qc-evaluation.
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""Shared helpers for peak-qc-evaluation.

This module holds the canonical metric schema, the column-synonym tables that let one
code path read the CAB standard report, both generations of the CAB PeakQC summary
table, and generic metric tables from other pipelines (nf-core, ENCODE, MultiQC
general statistics, hand-made MACS2/MACS3/SEACR runs), plus sample-name inference helpers.
It has no side effects at import time.
"""

from __future__ import annotations

import gzip
import json
import logging
import math
import re
from pathlib import Path
from typing import Any, Iterable

SKILL_NAME = "peak-qc-evaluation"
SKILL_VERSION = "0.6.0"

SCRIPT_DIR = Path(__file__).resolve().parent
ASSET_DIR = SCRIPT_DIR.parent / "assets"

# Canonical per-sample metric columns written to samples.tsv. Units are given in the
# docstring of each ingest function and in references/input-layouts.md.
CANONICAL_METRICS = [
    "total_reads", "mapped_reads", "mapping_pct", "nondup_mapped_reads", "dup_pct",
    "usable_fragments", "frag_len", "nsc", "rsc", "qtag", "nrf", "pbc1", "pbc2",
    "frip_noc", "frip_ctrl", "frip", "frip_context",
    "peaks_noc", "peaks_ctrl", "peaks_primary", "peaks_any", "peak_type", "peak_context",
    "peak_mode_match", "peak_modes_match", "narrow_cluster_frac3", "narrow_cluster_count", "ctrl_noc_peak_ratio",
    "lorenz_auc", "gini_report", "spike_in_pct", "spike_scaling_factor", "scaling_factor",
    "tss_enrichment", "mito_pct", "mito_nondup_pct", "short_frag_fraction", "library_size_picard",
]

IDENTITY_COLUMNS = [
    "sample", "assay", "assay_class", "target", "target_source", "target_class", "condition",
    "replicate_group", "replicate_label", "is_control", "control_sample", "inference_confidence",
    "inference_notes", "peak_mode_expected", "peak_mode_source", "peak_modes_called", "peak_modes_missing",
]

PATH_COLUMNS = ["peak_files", "bigwig", "bigwig_spike", "bam"]

# Each canonical metric maps to lower-cased, punctuation-stripped header aliases.
# Keys are normalised with normalise_header(). Order encodes priority when two aliases exist: the CAB report and
# PeakQC names come first (their behaviour must not change), then generic names used by other pipelines, then the
# metric part of MultiQC general-statistics headers (see header_keys()). Never add an alias that can name a
# file-path column of the manifest (for example 'peaks' or 'bigwig').
COLUMN_SYNONYMS: dict[str, list[str]] = {
    "sample": ["sample", "samplename", "sample_name", "id", "name", "sample_id", "sampleid", "library", "library_id"],
    "total_reads": ["reads", "total_read_records", "total", "totalreads", "total_m", "total_reads", "raw_reads", "read_count",
                    "num_reads", "input_reads", "read_pairs", "total_read_pairs", "flagstat_total", "raw_total_sequences",
                    "total_sequences"],
    "mapped_reads": ["mapped", "primary_mapped_reads", "mappedreads", "mapped_reads", "aligned_reads", "reads_mapped",
                     "mapped_passed"],
    "nondup_mapped_reads": ["nondupmapped", "nonduplicate_mapped_reads", "nondup_mapped_reads", "uniquereads", "unique_reads_m",
                            "deduplicated_reads", "dedup_reads", "dedup_mapped_reads", "nodup_reads"],
    "mapping_pct": ["mpd", "mapping_pct", "mappingrate", "mapping_rate", "mapped_pct", "alignment_rate", "alignment_pct",
                    "aligned_pct", "pct_aligned", "percent_aligned", "pct_mapped", "mapped_percent", "percent_mapped",
                    "mapping_percent", "overall_alignment_rate", "reads_mapped_percent", "mapped_passed_pct"],
    "dup_pct": ["dup", "duplicate_pct", "duplicationrate", "duplication_rate", "dup_pct", "duplication_pct", "duplicate_rate",
                "pct_duplication", "pct_dup", "percent_duplicates", "dup_rate", "duplicates_pct", "percent_duplication",
                "duplication_fraction", "dup_fraction", "fraction_duplicates"],
    "usable_fragments": ["finalfragment", "eligible_extended_read_records", "final_fragments", "finalfragments", "final_fragments_m", "finalfragment_m", "usable_fragments",
                         "usable_reads", "usable_read_pairs", "filtered_fragments"],
    "final_read": ["finalread", "spp_final_reads", "final_reads", "final_reads_m"],
    "frag_len": ["fragmentsize", "fragsize", "estimated_fragment_length_bp", "fragment_size", "frag_len", "fragment_size_bp",
                 "fragment_length", "frag_length", "estimated_fragment_length", "est_frag_len", "fraglen"],
    "nsc": ["nsc", "normalized_strand_correlation", "normalised_strand_correlation", "nsc_score"],
    "rsc": ["rsc", "relative_strand_correlation", "rsc_score"],
    "qtag": ["qtag", "spp_quality_tag", "quality_tag"],
    "nrf": ["nrf", "non_redundant_fraction"],
    "pbc1": ["pbc1", "pbc_1"],
    "pbc2": ["pbc2", "pbc_2"],
    "frip_noc": ["frip_noc", "frip_primary", "narrow_hiq_frip_noc", "frip_no_control"],
    "frip_ctrl": ["frip_ctrl", "frip_paired_control"],
    "frip_generic": ["frip", "frip_score", "fraction_reads_in_peaks", "fraction_of_reads_in_peaks", "reads_in_peaks_fraction",
                     "frip_pct", "pct_reads_in_peaks", "percent_reads_in_peaks"],
    "peak_count_generic": ["peak_count", "n_peaks", "num_peaks", "number_of_peaks", "npeaks", "peak_number", "called_peaks"],
    "narrow_noc": ["narrow_noc_hiq", "narrow_hiq_peak_count_noc"],
    "broad_noc": ["broad_noc_hiq", "broad_hiq_peak_count_noc"],
    "narrow_ctrl": ["narrow_ctrl_hiq"],
    "broad_ctrl": ["broad_ctrl_hiq"],
    "narrow_hiq_peak_count": ["narrow_hiq_peak_count"],
    "broad_hiq_peak_count": ["broad_hiq_peak_count"],
    "narrow_hiq_frip": ["narrow_hiq_frip"],
    "broad_hiq_frip": ["broad_hiq_frip"],
    "narrow_control_mode": ["narrow_control_mode_used"],
    "broad_control_mode": ["broad_control_mode_used"],
    "lorenz_auc": ["lorenz_auc", "fingerprint_lorenz_auc"],
    "gini_report": ["gini_like", "fingerprint_gini_like"],
    "spike_in_pct": ["spikeinpercentage", "spike_in_pct"],
    "spike_scaling_factor": ["spike_in_scaling_factor"],
    "scaling_factor": ["scalingfactor", "sequence_depth_scaling_factor"],
    "tss_enrichment": ["tss_enrichment", "tssenrichment", "tss_score", "tsse", "tss_enrichment_score"],
    "mito_pct": ["perm", "mito_pct", "chrm_pct", "mitochondrial_pct", "pct_mito", "mt_pct", "percent_mito", "chrm_percent",
                 "pct_chrm", "mitochondrial_reads_pct"],
    "chrm_mapped": ["chrm_mapped", "chrm_mapped_reads"],
    "chrm_nondup": ["chrm_nondupmapped", "chrm_nonduplicate_mapped_reads"],
    "short_frag_fraction": ["short_frag_fraction", "fraction_fragments_20_120bp"],
    "library_size_picard": ["picard_estimated_library_size", "estimated_library_size"],
    "peak_type_requested": ["peaktype", "requested_peak_type"],
    "peak_type_called": ["actuallypeakcalled", "resolved_peak_types"],
    "antigen": ["antigen", "target", "mark", "antibody", "factor"],
    "cell_type": ["celltype", "celtype", "cell_type"],
    "group": ["group", "condition"],
    "control_sample": ["control_sample_name", "control", "controlsample", "control_sample"],
}

# Header cells of MultiQC general-statistics exports look like
# 'Samtools_mqc-generalstats-samtools-mapped_passed' (older MultiQC) or 'samtools-flagstat-mapped_passed' / with a
# 'generalstats' token (newer MultiQC). header_keys() strips that prefix so the metric part can match the synonyms.
MULTIQC_PREFIX_RE = re.compile(r"^.*?(?:_mqc_)?generalstats_[a-z0-9]+_")
MULTIQC_MODULES = ("fastqc", "cutadapt", "trim_galore", "fastp", "samtools", "picard", "bowtie2", "bwa", "star", "preseq",
                   "phantompeakqualtools", "deeptools", "macs2", "macs3", "featurecounts", "custom_content", "qualimap", "seacr")

HG_SUFFIX_RE = re.compile(r"\.(hg19|hg38|mm9|mm10|mm39|rn6|rn7|dm6|sacCer3|danRer11|t2t)$", re.I)
GENOME_TOKENS = {"hg19", "hg38", "mm9", "mm10", "mm39", "rn6", "rn7", "dm6", "t2t", "grch38", "grch37"}
REPLICATE_TOKEN_RE = re.compile(r"^(rep|r|replicate|biorep|br|tr|techrep)?[-_]?\d{1,2}$", re.I)
NUMERIC_ID_RE = re.compile(r"^\d{5,}$")
HISTONE_FULL_RE = re.compile(r"(?<![A-Za-z0-9])(H[1-4][AB]?)(\.?[A-Za-z0-9]{0,2}?)K(\d{1,2})(me[123]|ac|ub|ph)(?![A-Za-z0-9])", re.I)


def get_logger(name: str = "pqc", verbose: bool = False) -> logging.Logger:
    """Return a configured logger that writes to stderr.

    Args:
        name (str): Logger name.
        verbose (bool): When True the level is DEBUG, otherwise INFO.

    Returns:
        logging.Logger: Logger with a single stream handler.
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("###\t[%(asctime)s] %(name)s %(levelname)s: %(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.propagate = False
    if LOG_FILE["path"] is not None:
        add_file_log(logger, LOG_FILE["path"])
    return logger


# Run-scoped log file shared by every pqc_* logger of one process (set by the CLI entry points).
LOG_FILE: dict[str, Path | None] = {"path": None}


def set_log_file(log_path: Path | str) -> Path:
    """Route every pqc_* logger of this process to one plain-text log file (``<runDir>/logs/<script>.log``).

    Args:
        log_path (Path | str): Log file; created with its parent directories.

    Returns:
        Path: The log file path.
    """
    LOG_FILE["path"] = Path(log_path)
    for name in list(logging.root.manager.loggerDict):
        if name.startswith("pqc"):
            add_file_log(logging.getLogger(name), LOG_FILE["path"])
    return add_file_log(logging.getLogger("pqc"), LOG_FILE["path"])


def load_json(path: Path | str) -> Any:
    """Load a JSON file and fail with an actionable message.

    Args:
        path (Path | str): File to read.

    Returns:
        Any: Parsed JSON.

    Raises:
        FileNotFoundError: If the file does not exist; the message names the path.
        ValueError: If the file is not valid JSON; the message names the path and the parser error.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Expected a JSON file at '{path}' but it does not exist.")
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise ValueError(f"'{path}' is not valid JSON: {exc}") from exc


def load_thresholds(path: Path | str | None = None) -> dict:
    """Load the QC rule table.

    Args:
        path (Path | str | None): Optional override; defaults to assets/thresholds.json.

    Returns:
        dict: Parsed threshold document.
    """
    return load_json(path or ASSET_DIR / "thresholds.json")


def load_targets(path: Path | str | None = None) -> dict:
    """Load the target knowledge table.

    Args:
        path (Path | str | None): Optional override; defaults to assets/targets.json.

    Returns:
        dict: Parsed target document.
    """
    return load_json(path or ASSET_DIR / "targets.json")


def normalise_header(text: str) -> str:
    """Normalise a column header for synonym matching.

    Args:
        text (str): Raw header such as 'Mpd%' or 'FRiP_noC'.

    Returns:
        str: Lower-case header with '%' removed and spaces/dashes replaced by '_'.
    """
    out = str(text).strip().lower().replace("%", "").replace(" ", "_").replace("-", "_")
    out = re.sub(r"[()]", "", out)
    return out.strip("_")


def header_keys(text: str) -> list[str]:
    """Return the normalised lookup keys of a header, most specific first.

    The first key is normalise_header(text). For a MultiQC general-statistics header the metric part without the
    tool prefix is added (for example 'Samtools_mqc-generalstats-samtools-mapped_passed' gives
    'samtools_mqc_generalstats_samtools_mapped_passed' and 'mapped_passed').

    Args:
        text (str): Raw column header.

    Returns:
        list[str]: Distinct keys in priority order.
    """
    norm = normalise_header(text)
    keys = [norm]
    stripped = MULTIQC_PREFIX_RE.sub("", norm)
    if stripped != norm and stripped:
        keys.append(stripped)
    else:
        for mod in MULTIQC_MODULES:
            if norm.startswith(mod + "_") and len(norm) > len(mod) + 1:
                tail = norm[len(mod) + 1:]
                keys.append(tail)
                # 'samtools_flagstat_total' -> also 'flagstat_total' (kept) and 'total' is NOT added: too generic.
                break
    return list(dict.fromkeys(keys))


def is_multiqc_table(columns: Iterable[str]) -> bool:
    """Tell whether a header looks like a MultiQC general-statistics export.

    Args:
        columns (Iterable[str]): Raw header names.

    Returns:
        bool: True when any header carries the MultiQC 'generalstats' or '_mqc' token.
    """
    return any("generalstats" in normalise_header(c) or "_mqc" in normalise_header(c) for c in columns)


def open_text(path: Path | str):
    """Open a text file for reading, decompressing '.gz' files transparently.

    Args:
        path (Path | str): Plain or gzip-compressed text file (BED, narrowPeak, broadPeak, state BED).

    Returns:
        TextIO: Open handle in text mode; the caller closes it.
    """
    path = Path(path)
    if path.name.endswith(".gz"):
        return gzip.open(path, "rt")
    return open(path)


def add_file_log(logger: logging.Logger, log_path: Path | str) -> Path:
    """Attach a plain-text file handler so a script also logs under ``<runDir>/logs/``.

    Args:
        logger (logging.Logger): Logger returned by get_logger().
        log_path (Path | str): Log file; parent directories are created. Appends when the file exists.

    Returns:
        Path: The log file path.
    """
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    resolved = str(log_path.resolve())
    if not any(isinstance(h, logging.FileHandler) and getattr(h, "baseFilename", "") == resolved for h in logger.handlers):
        handler = logging.FileHandler(log_path)
        handler.setFormatter(logging.Formatter("###\t[%(asctime)s] %(filename)s:%(lineno)d: %(funcName)s %(levelname)s: %(message)s"))
        logger.addHandler(handler)
    return log_path


def to_float(value: Any) -> float | None:
    """Convert a table cell to float, treating placeholders as missing.

    Args:
        value (Any): Cell value; '12.5%', 'n/a', 'NA', 'skipped', '' and None are accepted.

    Returns:
        float | None: Parsed value, or None when missing. Percent signs are stripped but the
        value is not rescaled, so '99.5%' becomes 99.5.

    Raises:
        ValueError: If the cell is non-empty, not a recognised placeholder, and not numeric.
    """
    if value is None:
        return None
    text = str(value).strip()
    if text.lower() in {"", "n/a", "na", "nan", "none", "skipped", "-", "unknown", "null"}:
        return None
    text = text.rstrip("%").replace(",", "")
    try:
        out = float(text)
    except ValueError as exc:
        raise ValueError(f"Expected a number or a missing-value token but found '{value}'.") from exc
    if math.isinf(out) or math.isnan(out):
        raise ValueError(f"Non-finite value '{value}' encountered; refusing to continue.")
    return out


def strip_genome_suffix(name: str) -> str:
    """Remove a trailing '.hg38'-style genome suffix from a sample name.

    Args:
        name (str): Sample or file stem.

    Returns:
        str: Name without the genome suffix.
    """
    return HG_SUFFIX_RE.sub("", name)


def tokenise(name: str) -> list[str]:
    """Split a sample name into tokens on '_', '-', '.' and spaces.

    Args:
        name (str): Sample name.

    Returns:
        list[str]: Non-empty tokens.
    """
    return [t for t in re.split(r"[_\-.\s]+", name) if t]


def normalise_histone(text: str) -> str | None:
    """Return a canonical histone-mark name found in text, or None.

    Args:
        text (str): Any string, for example '1000011_GM12878_DMSO_H3K27me3'.

    Returns:
        str | None: Canonical name such as 'H3K27me3'. A bare 'K27ac' is read as 'H3K27ac'
        (documented assumption: histone H3 is implied when no histone is given).
    """
    m = HISTONE_FULL_RE.search(text)
    if m:
        return f"{m.group(1).upper()}{m.group(2).upper()}K{m.group(3)}{m.group(4).lower()}"
    m = re.search(r"(?<![A-Za-z0-9])K(\d{1,2})(me[123]|ac|ub|ph)(?![A-Za-z0-9])", text, re.I)
    if m:
        return f"H3K{m.group(1)}{m.group(2).lower()}"
    return None


def classify_target(target: str, targets_doc: dict) -> tuple[str, str]:
    """Classify a target as histone narrow/broad/mixed, TF, control or unknown.

    Args:
        target (str): Target name, for example 'H3K27me3', 'BRD4', 'Input'.
        targets_doc (dict): Contents of assets/targets.json.

    Returns:
        tuple[str, str]: (class, rationale). Class is one of 'histone_narrow', 'histone_broad',
        'histone_mixed', 'tf', 'control', 'unknown'.
    """
    low = target.lower()
    parts = [re.sub(r"\d+$", "", t) for t in re.split(r"[_\-.\s]+", low)]
    if any(tok == low or tok in parts for tok in targets_doc["controlTokens"]):
        return "control", "name matches a control token"
    marks_norm = {k.upper().replace(".", ""): k for k in targets_doc["histoneMarks"]}
    direct = marks_norm.get(target.upper().replace(".", "").strip())
    if direct:
        return targets_doc["histoneMarks"][direct]["class"], f"{direct} listed in targets.json"
    mark = normalise_histone(target)
    if mark and mark in targets_doc["histoneMarks"]:
        return targets_doc["histoneMarks"][mark]["class"], f"{mark} listed in targets.json"
    if mark:
        return "histone_broad", f"{mark} is a histone mark not listed in targets.json; defaulted to broad, confirm"
    if target.upper() in {h.upper() for h in targets_doc["broadNonHistoneHints"]}:
        return "tf", "known broad non-histone factor; treated as TF for depth, peak shape may be broad"
    if target in {"", "unknown", "n/a"}:
        return "unknown", "no target available"
    return "tf", "not a recognised histone mark or control; assumed DNA-/chromatin-binding protein (confirm)"


PEAK_MODES = {"narrow", "broad", "mixed"}


def normalise_target_name(text: str) -> str:
    """Normalise a target name for list matching (case, punctuation and spaces ignored)."""
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


PEAK_MODE_LISTS_CACHE: dict[str, set[str]] | None = None


def peak_mode_lists() -> dict[str, set[str]]:
    """Load the bundled broad and mixed peak-calling target lists (assets/known*PeakTargets.txt).

    Returns:
        dict[str, set[str]]: {'broad': normalised names, 'mixed': normalised names}. Every other target is narrow.
    """
    global PEAK_MODE_LISTS_CACHE
    if PEAK_MODE_LISTS_CACHE is None:
        lists = {}
        for mode in ("broad", "mixed"):
            path = ASSET_DIR / f"known{mode.capitalize()}PeakTargets.txt"
            lists[mode] = {normalise_target_name(x) for x in path.read_text().split() if x.strip()} if path.is_file() else set()
        PEAK_MODE_LISTS_CACHE = lists
    return PEAK_MODE_LISTS_CACHE


def expected_peak_mode(target: str, target_class: str, user_mode: str | None = None) -> tuple[str, str]:
    """Return the peak-calling mode the target calls for, and where that expectation comes from.

    Broad targets (H3K36me3 and similar) are called with broad peaks; mixed targets (H3K4me1, H3K27ac, BRD4, Pol II,
    ...) may be called either way; every other target is narrow, as in the lab's standard calling.

    Args:
        target (str): Target name from the sample sheet.
        target_class (str): Target class from classify_target.
        user_mode (str | None): 'narrow', 'broad' or 'mixed' supplied in the sample sheet; overrides the lists.

    Returns:
        tuple[str, str]: (mode, source). Mode is narrow, broad, mixed, control, or unknown.
    """
    if user_mode and str(user_mode).strip().lower() in PEAK_MODES:
        return str(user_mode).strip().lower(), "sample sheet (peak_mode)"
    if target_class == "control":
        return "control", "control sample"
    if target in {"", "unknown", "n/a"}:
        return "unknown", "target unknown"
    if target_class == "accessibility":
        return "narrow", "ATAC-seq peaks (narrow by default)"
    lists = peak_mode_lists()
    # Match the whole name first, then its leading token ('H3K36me2-DMSO-rep1' -> 'H3K36me2').
    keys = [normalise_target_name(target)] + [normalise_target_name(tok) for tok in re.split(r"[_\-.\s]+", target) if tok][:1]
    if any(k in lists["broad"] for k in keys):
        return "broad", "knownBroadPeakTargets.txt"
    if any(k in lists["mixed"] for k in keys):
        return "mixed", "knownMixedPeakTargets.txt (either mode accepted)"
    return "narrow", "not in the broad or mixed lists, so narrow"


def assay_class(protocol: str, target_class: str, expected_mode: str | None = None) -> str:
    """Map a protocol and target class to a rule-table assay class.

    Args:
        protocol (str): One of 'chip', 'cutrun', 'cuttag', 'atac'.
        target_class (str): Output of classify_target.
        expected_mode (str | None): Expected peak-calling mode (output of expected_peak_mode). A ChIP-seq non-histone
            protein expected in broad mode (for example ATRX in knownBroadPeakTargets.txt, or peak_mode=broad in the
            sample sheet) gets 'chip_tf_broad': TF depth limits, broad FRiP limit, no NSC/RSC rule.

    Returns:
        str: Key into thresholds.json 'assayClasses', or 'unknown' when no class applies.
    """
    if protocol == "atac":
        return "atac"
    if protocol not in {"chip", "cutrun", "cuttag"}:
        return "unknown"
    if target_class == "control":
        return f"{protocol}_control"
    if protocol == "chip":
        if target_class == "tf" and expected_mode == "broad":
            return "chip_tf_broad"
        return {"histone_narrow": "chip_histone_narrow", "histone_broad": "chip_histone_broad",
                "histone_mixed": "chip_histone_broad", "tf": "chip_tf"}.get(target_class, "unknown")
    return {"histone_narrow": f"{protocol}_histone", "histone_broad": f"{protocol}_histone",
            "histone_mixed": f"{protocol}_histone", "tf": f"{protocol}_tf"}.get(target_class, "unknown")


def infer_sample_fields(sample: str, targets_doc: dict, antigen: str | None = None) -> dict:
    """Infer target, condition and replicate label from a sample name.

    The result is a hypothesis for the user to confirm, never a final grouping.

    Args:
        sample (str): Sample name as it appears in the report.
        targets_doc (dict): Contents of assets/targets.json.
        antigen (str | None): Antigen column from the report when available (preferred).

    Returns:
        dict: Keys target, target_source, target_class, condition, replicate_label,
        inference_confidence ('high', 'medium', 'low') and inference_notes (list[str]).
    """
    notes: list[str] = []
    base = strip_genome_suffix(sample)
    tokens = tokenise(base)
    target = None
    source = "none"
    if antigen and antigen.strip().lower() not in {"", "n/a", "na", "unknown"}:
        target, source = antigen.strip(), "report antigen column"
    if target is None:
        mark = normalise_histone(base)
        if mark:
            target, source = mark, "histone pattern in sample name"
    if target is None:
        for tok in tokens:
            if re.sub(r"\d+$", "", tok.lower()) in targets_doc["controlTokens"]:
                target, source = tok, "control token in sample name"
                break
    if target is None:
        for tok in tokens:
            if tok.upper() in {h.upper() for h in targets_doc["broadNonHistoneHints"]}:
                target, source = tok, "known factor in sample name"
                break
    if target is None:
        target, source = "unknown", "none"
        notes.append("target could not be inferred from the name; supply it in the sample sheet")
    replicate_label = ""
    keep: list[str] = []
    for ti, tok in enumerate(tokens):
        if NUMERIC_ID_RE.match(tok):
            continue
        if re.fullmatch(r"\d{1,2}", tok):
            # A bare number is a replicate index only when it sits right before an 'IP' token (e.g. DMSO_BRD4_1_IP);
            # otherwise it may be a time point or dose and stays in the condition.
            if ti + 1 < len(tokens) and tokens[ti + 1].lower() == "ip":
                replicate_label = tok
                continue
            keep.append(tok)
            continue
        if tok.lower() in GENOME_TOKENS:
            continue
        if REPLICATE_TOKEN_RE.match(tok) and tok.lower() not in {"h3", "h4"}:
            replicate_label = tok
            continue
        if tok.lower() in {"ip", "chipseq", "chip", "cutrun", "cuttag", "atacseq", "atac", "bam", "sorted", "dedup"}:
            continue
        if tok.lower() == target.lower() or (normalise_histone(tok) and normalise_histone(tok) == normalise_histone(target)):
            continue
        keep.append(tok)
    condition = "_".join(keep)
    target_class, why = classify_target(target, targets_doc)
    notes.append(f"target class: {target_class} ({why})")
    if source.startswith("report"):
        confidence = "high"
    elif source in {"histone pattern in sample name", "control token in sample name"}:
        confidence = "medium"
    else:
        confidence = "low"
    return {"target": target, "target_source": source, "target_class": target_class, "condition": condition,
            "replicate_label": replicate_label, "inference_confidence": confidence, "inference_notes": "; ".join(notes)}


def robust_z(values: Iterable[float]) -> list[float]:
    """Compute a MAD-based robust z-score.

    Args:
        values (Iterable[float]): Finite numbers.

    Returns:
        list[float]: 0.6745*(x-median)/MAD for each value. When MAD is zero all scores are 0.0
        (no dispersion to judge against), which callers treat as 'no outlier'.
    """
    vals = [float(v) for v in values]
    if not vals:
        return []
    srt = sorted(vals)
    n = len(srt)
    med = srt[n // 2] if n % 2 else 0.5 * (srt[n // 2 - 1] + srt[n // 2])
    dev = sorted(abs(v - med) for v in vals)
    mad = dev[n // 2] if n % 2 else 0.5 * (dev[n // 2 - 1] + dev[n // 2])
    if mad == 0:
        return [0.0 for _ in vals]
    return [0.6745 * (v - med) / mad for v in vals]


def assert_finite(name: str, stage: str, values: Iterable[float]) -> None:
    """Raise if any value is NaN or infinite.

    Args:
        name (str): Variable or artifact name for the error message.
        stage (str): Stage name for the error message.
        values (Iterable[float]): Numbers to check.

    Raises:
        ValueError: If a non-finite value is present; the message names the variable and stage.
    """
    for v in values:
        if v is None or isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            raise ValueError(f"Non-finite value detected in '{name}' during '{stage}'. Refusing to continue.")


def jsonable(obj: Any) -> Any:
    """Convert numpy scalars and Paths to plain JSON types.

    Args:
        obj (Any): Object to convert.

    Returns:
        Any: JSON-serialisable structure. NaN becomes null and is never silently replaced by 0.
    """
    try:
        import numpy as np  # local import keeps this module light
    except ImportError:  # pragma: no cover
        np = None
    if isinstance(obj, dict):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, Path):
        return str(obj)
    if np is not None and isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    return obj


def write_json(path: Path | str, obj: Any) -> None:
    """Write JSON with stable key order.

    Args:
        path (Path | str): Output file; parent directories are created.
        obj (Any): Object to serialise through jsonable().
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(obj), indent=2, sort_keys=True) + "\n")


# --- Display labels ---------------------------------------------------------------------------------------------------
# Sample names from automated pipelines are often barcodes (for example CUTANA_i701_x_CUTANA_i501_S247) while the lab ID
# folder carries the meaningful name. Plots and reports show "<original name> (<lab ID>)" when a lab ID is known.
LAB_IDS: dict[str, str] = {}
KNOWN_TARGET_CLASSES = {"tf", "histone_narrow", "histone_broad", "histone_mixed", "control", "accessibility"}
UNSET_VALUES = {"", "unknown", "auto", "na", "n/a", "nan", "none", "-"}


def set_lab_ids(mapping: dict[str, str]) -> None:
    """Register the sample -> lab ID mapping used by display_label().

    Args:
        mapping (dict[str, str]): Original sample name -> lab ID (empty strings are ignored).
    """
    LAB_IDS.clear()
    LAB_IDS.update({k: v for k, v in mapping.items() if isinstance(v, str) and v.strip()})


def lab_ids_from_frame(df) -> dict[str, str]:
    """Extract the sample -> lab ID mapping from a samples table.

    Args:
        df: DataFrame with 'sample' and optionally 'lab_id'.

    Returns:
        dict[str, str]: Mapping of samples that have a lab ID.
    """
    if "lab_id" not in df.columns:
        return {}
    return {str(s): str(v) for s, v in zip(df["sample"], df["lab_id"]) if isinstance(v, str) and v.strip() and v.strip().upper() != "NA"}


def display_label(sample: str, max_original: int = 34, short: str | None = None) -> str:
    """Return '<original name> (<lab ID>)' when a lab ID is known, else the (optionally shortened) name.

    Args:
        sample (str): Original sample name.
        max_original (int): Longest original name kept before the middle is elided (lab ID is never cut).
        short (str | None): Pre-shortened form of the original name.

    Returns:
        str: Label for tables and figures.
    """
    base = short if short is not None else sample
    if len(base) > max_original:
        keep = (max_original - 3) // 2
        base = base[:keep] + "..." + base[-(max_original - 3 - keep):]
    lab = LAB_IDS.get(sample)
    return f"{base} ({lab})" if lab else base
