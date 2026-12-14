#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: mqc_generic.py
# Description:
# Pipeline-agnostic inputs for methylation-qc-evaluation: manifest, metrics tables with column synonyms, report parsers.
#########################################################################
"""Pipeline-agnostic inputs: a per-sample manifest, metrics tables with column-synonym mapping and report-text parsers.

Every value ends up under a *canonical* metric name (the column names of the CAB TwistBFX-style summary table, so the
rule engine is the same for every layout). Supported sources:

* manifest (TSV): reviewed sample sheet columns plus per-sample file paths (CpG table, Bismark reports, M-bias, Qualimap,
  Picard metrics, ...);
* metrics tables (TSV/CSV, one row per sample): any column whose normalised name is a known synonym (Bismark, MultiQC
  general statistics, Picard, Qualimap, generic spellings), plus explicit renames from ``column_renames.tsv``;
* report text: Bismark alignment, deduplication and splitting reports, Bismark M-bias.txt, Qualimap genome_results.txt,
  Picard metrics (duplication, alignment summary, WGS, HsMetrics, insert size, GC bias), MethylDackel M-bias tables.

Nothing is guessed: a metric that no source provides stays missing, the rule that needs it is reported as not assessed
and a missing core metric makes the verdict INCONCLUSIVE. Malformed manifests and out-of-range values stop the run.
"""

from __future__ import annotations

import gzip
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from mqc_common import PROTOCOLS, SCOPES, QCInputError, is_missing, to_float

# ----------------------------------------------------------------------------- canonical metrics
# name -> (kind, description). kind fixes the unit and the allowed range: pct 0-100, frac 0-1, count/x/bp >= 0.
CANONICAL: dict[str, tuple[str, str]] = {
    "number_of_raw_reads": ("count", "raw reads or read pairs before trimming"),
    "number_of_reads_after_trimming": ("count", "reads or read pairs after trimming"),
    "raw_mapping_rate": ("pct", "percent of reads aligned to the target genome"),
    "properly_paired_reads": ("pct", "percent of aligned reads in proper pairs"),
    "analysis_ready_retention": ("pct", "percent of aligned reads kept after deduplication and filters"),
    "duplication_rate": ("frac", "duplicate fraction of aligned reads (0-1)"),
    "mapped_to_chrM_prc": ("pct", "percent of aligned reads on chrM"),
    "sequencing_depth": ("x", "mean genome (or target) depth"),
    "methylation_percentage_CpG_nuclear": ("pct", "global CpG methylation, nuclear chromosomes"),
    "methylation_percentage_CpG_all": ("pct", "global CpG methylation, all contigs"),
    "methylation_percentage_nonCpG": ("pct", "non-CpG (CHG+CHH) methylation, conversion proxy"),
    "methylation_percentage_CHG": ("pct", "CHG methylation"),
    "methylation_percentage_CHH": ("pct", "CHH methylation"),
    "average_insert_size": ("bp", "mean insert size"),
    "median_insert_size": ("bp", "median insert size"),
    "spike_lambda_methylation_pct": ("pct", "methylation of the lambda control"),
    "spike_puc19_methylation_pct": ("pct", "methylation of the pUC19 control"),
    "target_on_rate": ("frac", "on-target fraction of aligned bases (Picard PCT_SELECTED_BASES)"),
    "mean_target_coverage": ("x", "mean coverage over capture targets"),
    "pct_target_bases_20x": ("frac", "fraction of target bases at >=20x"),
    "cpg_coverage_min10x": ("frac", "fraction of panel CpGs at >=10x (targeted designs)"),
    "cpg_coverage_min30x": ("frac", "fraction of panel CpGs at >=30x (targeted designs)"),
    "reported_cpg_mean_cov": ("x", "mean CpG depth reported by the producing tool"),
    "reported_cpg_ge10_frac": ("frac", "fraction of CpGs at >=10x reported by the producing tool (denominator defined by that tool)"),
}

# Normalised column name -> (canonical, scale, offset): value = offset + scale * raw.
# Names are normalised by normalise_column(): MultiQC "...generalstats-<tool>-<metric>" prefixes dropped, lower case,
# non-alphanumerics to "_". Tool-specific keys come first; ambiguous names are listed in AMBIGUOUS and never mapped.
SYNONYMS: dict[str, tuple[str, float, float]] = {}


def add_synonyms(canonical: str, names: list[str], scale: float = 1.0, offset: float = 0.0) -> None:
    """Register synonyms for one canonical metric.

    Args:
        canonical (str): Canonical metric name (key of CANONICAL).
        names (list[str]): Normalised column names.
        scale (float): Multiplier applied to the raw value.
        offset (float): Added after scaling (100 with scale -1 turns a conversion % into a methylation %).

    Returns:
        None.
    """
    for n in names:
        SYNONYMS[n] = (canonical, scale, offset)


add_synonyms("number_of_raw_reads", ["number_of_raw_reads", "raw_reads", "total_reads", "reads_total", "bismark_total_reads",
                                     "sequence_pairs_analysed", "sequences_analysed", "input_reads"])
add_synonyms("number_of_reads_after_trimming", ["number_of_reads_after_trimming", "reads_after_trimming", "trimmed_reads", "reads_passing_trimming"])
add_synonyms("raw_mapping_rate", ["raw_mapping_rate", "mapping_rate", "mapping_pct", "mapping_percent", "percent_mapped", "pct_mapped",
                                  "percent_aligned", "alignment_rate", "mapping_efficiency", "bismark_percent_aligned",
                                  "qualimap_percentage_aligned", "percentage_aligned", "mapped_pct"])
add_synonyms("raw_mapping_rate", ["pct_pf_reads_aligned", "picard_pct_pf_reads_aligned", "mapping_frac"], scale=100.0)
add_synonyms("properly_paired_reads", ["properly_paired_reads", "properly_paired_pct", "percent_properly_paired", "proper_pairs_pct"])
add_synonyms("analysis_ready_retention", ["analysis_ready_retention", "retention_pct", "dedup_reads_percent", "bismark_dedup_reads_percent"])
add_synonyms("duplication_rate", ["duplication_rate", "dup_rate", "duplication_frac", "percent_duplication", "picard_percent_duplication"])
add_synonyms("duplication_rate", ["duplication_pct", "duplication_percent", "percent_duplicated", "pct_duplicated", "dup_reads_percent",
                                  "bismark_dup_reads_percent", "bismark_percent_duplicated", "duplicates_pct"], scale=0.01)
add_synonyms("mapped_to_chrM_prc", ["mapped_to_chrm_prc", "chrm_pct", "percent_chrm", "chrm_percent", "mito_pct", "mt_pct"])
add_synonyms("sequencing_depth", ["sequencing_depth", "mean_coverage", "mean_depth", "genome_depth", "mean_coveragedata",
                                  "qualimap_mean_coverage", "picard_mean_coverage", "depth"])
add_synonyms("methylation_percentage_CpG_nuclear", ["methylation_percentage_cpg_nuclear", "cpg_methylation_nuclear_pct"])
add_synonyms("methylation_percentage_CpG_all", ["methylation_percentage_cpg_all", "methylation_percentage_cpg", "cpg_methylation_pct",
                                                "cpg_meth_pct", "percent_cpg_meth", "bismark_percent_cpg_meth", "c_methylated_in_cpg_context",
                                                "meth_cpg_pct", "cpg_methylation", "global_cpg_methylation"])
add_synonyms("methylation_percentage_nonCpG", ["methylation_percentage_noncpg", "noncpg_methylation_pct", "non_cpg_methylation_pct",
                                               "ch_methylation_pct", "noncpg_pct"])
add_synonyms("methylation_percentage_nonCpG", ["noncpg_conversion_pct", "conversion_rate_noncpg", "noncpg_conversion_rate"], scale=-1.0, offset=100.0)
add_synonyms("methylation_percentage_CHG", ["methylation_percentage_chg", "chg_methylation_pct", "chg_meth_pct", "percent_chg_meth",
                                            "bismark_percent_chg_meth", "c_methylated_in_chg_context", "meth_chg_pct"])
add_synonyms("methylation_percentage_CHH", ["methylation_percentage_chh", "chh_methylation_pct", "chh_meth_pct", "percent_chh_meth",
                                            "bismark_percent_chh_meth", "c_methylated_in_chh_context", "meth_chh_pct"])
add_synonyms("average_insert_size", ["average_insert_size", "mean_insert_size", "insert_size_mean", "qualimap_mean_insert_size"])
add_synonyms("median_insert_size", ["median_insert_size", "insert_size_median", "qualimap_median_insert_size"])
add_synonyms("spike_lambda_methylation_pct", ["spike_lambda_methylation_pct", "lambda_methylation_pct", "lambda_meth_pct", "lambda_pct_methylated",
                                              "lambda_methylation"])
add_synonyms("spike_lambda_methylation_pct", ["lambda_conversion_pct", "lambda_conversion_rate", "lambda_conversion"], scale=-1.0, offset=100.0)
add_synonyms("spike_puc19_methylation_pct", ["spike_puc19_methylation_pct", "puc19_methylation_pct", "puc19_meth_pct", "puc19_pct_methylated",
                                             "puc19_methylation"])
add_synonyms("target_on_rate", ["target_on_rate", "pct_selected_bases", "picard_pct_selected_bases", "on_target_frac"])
add_synonyms("target_on_rate", ["on_target_pct", "percent_on_target", "on_target_percent", "pct_on_target"], scale=0.01)
add_synonyms("mean_target_coverage", ["mean_target_coverage", "target_mean_coverage", "picard_mean_target_coverage", "on_bait_sequencing_depth"])
add_synonyms("pct_target_bases_20x", ["pct_target_bases_20x", "picard_pct_target_bases_20x", "target_bases_20x_frac"])
add_synonyms("pct_target_bases_20x", ["target_bases_20x_pct"], scale=0.01)
add_synonyms("cpg_coverage_min10x", ["cpg_coverage_min10x", "panel_cpg_ge10x_frac"])
add_synonyms("cpg_coverage_min30x", ["cpg_coverage_min30x", "panel_cpg_ge30x_frac"])
add_synonyms("reported_cpg_mean_cov", ["reported_cpg_mean_cov", "mean_cpg_depth", "mean_cpg_coverage", "cpg_mean_coverage", "cpg_mean_depth"])
add_synonyms("reported_cpg_ge10_frac", ["reported_cpg_ge10_frac", "cpg_ge10x_frac", "frac_cpg_ge10x"])
add_synonyms("reported_cpg_ge10_frac", ["pct_cpg_ge10x", "cpg_ge10x_pct", "percent_cpg_ge10x", "cpg_10x_pct"], scale=0.01)

# Names that look like a QC metric but have more than one meaning; they are logged and never mapped automatically.
AMBIGUOUS = {
    "conversion_rate": "bisulfite/enzymatic conversion rate: declare it in column_renames.tsv as noncpg_conversion_pct (non-CpG based) or lambda_conversion_pct (lambda based)",
    "conversion_efficiency": "declare it as noncpg_conversion_pct or lambda_conversion_pct in column_renames.tsv",
    "percent_duplicates": "FastQC sequence duplication is not alignment duplication; map an alignment-level duplication column instead",
    "fastqc_percent_duplicates": "FastQC sequence duplication is not alignment duplication",
    "percent_trimmed": "cutadapt reports trimmed bases, not reads kept",
    "cutadapt_percent_trimmed": "cutadapt reports trimmed bases, not reads kept",
}

TOOL_PREFIXES = {"bismark", "qualimap", "picard", "methyldackel", "biscuit", "samtools", "mosdepth", "bwameth", "fastqc", "cutadapt", "fastp",
                 "preseq", "trimgalore", "trim_galore"}
READ_LEVEL_TOOLS = {"fastqc", "cutadapt", "fastp", "trimgalore", "preseq"}

SAMPLE_COLUMNS = ("sample", "sample_id", "sample_name", "id", "library", "library_id")

# Manifest: canonical column -> accepted spellings (normalised).
MANIFEST_COLUMNS = {
    "ID": ["id", "sample", "sample_id"],
    "GROUP": ["group", "replicate_group", "condition"],
    "REPLICATE": ["replicate", "rep"],
    "PROTOCOL": ["protocol", "chemistry", "conversion_chemistry"],
    "SCOPE": ["scope", "library_type", "design"],
    "NAME": ["name", "label", "display_name"],
    "ROLE": ["role"],
    "INCLUDED": ["included"],
    "PAIRED": ["paired"],
    "EXPECTED_CPG_MIN": ["expected_cpg_min"],
    "EXPECTED_CPG_MAX": ["expected_cpg_max"],
    "CH_METHYLATION_EXPECTED": ["ch_methylation_expected"],
    "INVERTED": ["inverted"],
    "INFERRED": ["inferred"],
}
# Manifest file columns -> internal file kind (the kinds used by the inventory and metric readers).
FILE_COLUMNS = {
    "cpg_processed": ["cpg", "cpg_table", "cpg_bedgraph", "cpg_cov", "coverage_file", "cpg_report", "methylation_calls", "bismark_cov"],
    "chg": ["chg", "chg_bedgraph"],
    "chh": ["chh", "chh_bedgraph"],
    "bam": ["bam"],
    "mbias": ["mbias", "mbias_table", "m_bias"],
    "mbias_log": ["mbias_log"],
    "bismark_report": ["bismark_report", "alignment_report", "bismark_alignment_report"],
    "dedup_report": ["dedup_report", "deduplication_report", "bismark_dedup_report"],
    "splitting_report": ["splitting_report", "bismark_splitting_report", "methylation_extractor_report"],
    "qualimap": ["qualimap", "qualimap_genome_results", "genome_results"],
    "picard_dup": ["picard_dup", "markdup_metrics", "picard_markdup", "duplication_metrics"],
    "picard_align": ["picard_align", "alignment_summary_metrics"],
    "picard_wgs": ["picard_wgs", "wgs_metrics"],
    "picard_hs": ["picard_hs", "hs_metrics", "hsmetrics"],
    "picard_insert": ["picard_insert", "insert_size_metrics"],
    "picard_gc": ["picard_gc", "gc_bias_metrics", "gc_bias_summary_metrics"],
    "trimming": ["trimming", "trimming_report"],
    "fastqc": ["fastqc"],
    "vcf": ["vcf", "snp_vcf"],
}
FORMAT_COLUMN = ["cpg_format", "cpg_table_format"]
CPG_FORMATS = ("bedgraph", "bismark_cov", "cpg_report", "biscuit_bed")
FILE_KINDS = list(FILE_COLUMNS) + ["cpg_raw", "spike_bdg", "finalstats", "markdup_stat"]

PROTOCOL_SYNONYMS = {"bs": "bs", "bisulfite": "bs", "bisulphite": "bs", "wgbs": "bs", "rrbs": "bs", "bs_seq": "bs", "bsseq": "bs",
                     "pbat": "bs", "emseq": "emseq", "em_seq": "emseq", "enzymatic": "emseq", "taps": "taps", "5base": "5base",
                     "5_base": "5base", "illumina_5base": "5base", "illumina_5_base": "5base"}
SCOPE_SYNONYMS = {"wgs": "wgs", "wg": "wgs", "whole_genome": "wgs", "genome_wide": "wgs", "wgem": "wgs", "targeted": "targeted",
                  "target": "targeted", "capture": "targeted", "panel": "targeted", "amplicon": "targeted", "twist": "targeted"}


def normalise(text: str) -> str:
    """Lower-case a name and turn every run of non-alphanumerics into one underscore.

    Args:
        text (str): Column or value text.

    Returns:
        str: Normalised token, e.g. ``"Mapping Efficiency (%)"`` -> ``"mapping_efficiency"``.
    """
    return re.sub(r"[^a-z0-9]+", "_", str(text).strip().lower()).strip("_")


def normalise_column(name: str) -> str:
    """Normalise a metrics-table column; drops the MultiQC general-statistics prefix.

    ``Bismark_mqc-generalstats-bismark-percent_aligned`` -> ``bismark_percent_aligned``.

    Args:
        name (str): Column header.

    Returns:
        str: Normalised key used to look up SYNONYMS.
    """
    text = re.sub(r"^.*?generalstats[-_]", "", str(name).strip(), flags=re.I)
    return normalise(text)


# ----------------------------------------------------------------------------- loaded inputs
@dataclass
class Delivery:
    """Everything the evaluation reads, independent of the pipeline layout.

    Attributes:
        root (Path | None): Delivery or base directory (None for a manifest without one).
        layout (str): ``twistbfx`` (auto-detected CAB layout) or ``manifest`` (generic route).
        summary (pd.DataFrame): Canonical metric columns, indexed by sample ID (string cells, as in the TwistBFX table).
        files (dict): sample -> kind -> list of paths.
        cpg_format (dict): sample -> CpG table format (bedgraph, bismark_cov, cpg_report, biscuit_bed).
        spikes (pd.DataFrame | None): Control rows (sample, contig, observed_methylation_percentage, total_coverage, spike_min_cov).
        sources (list[dict]): One record per (sample, metric) value: value, source file/column.
        notes (list[str]): Log lines describing detection and mapping.
        hashed (list[Path]): Input tables hashed into the provenance block.
        mapping (list[dict]): Metrics-table column mapping (file, column, canonical, scale, offset, how).
    """

    root: Path | None
    layout: str
    summary: pd.DataFrame
    files: dict
    cpg_format: dict
    spikes: pd.DataFrame | None
    sources: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    hashed: list = field(default_factory=list)
    mapping: list = field(default_factory=list)


# ----------------------------------------------------------------------------- value checks
def checked_value(raw, canonical: str, scale: float, offset: float, where: str) -> float:
    """Convert a raw cell to the canonical unit and check its range.

    Args:
        raw: Table cell or parsed number.
        canonical (str): Canonical metric name.
        scale (float): Multiplier.
        offset (float): Additive offset after scaling.
        where (str): Human-readable origin used in error messages.

    Returns:
        float: Value in canonical units, or NaN when the cell is empty/NA.

    Raises:
        QCInputError: When the value is infinite or outside the range of its kind (pct 0-100, frac 0-1, others >= 0).
    """
    v = to_float(str(raw).replace(",", "").rstrip("%Xx")) if isinstance(raw, str) else to_float(raw)
    if is_missing(v):
        return float("nan")
    if math.isinf(v):
        raise QCInputError(f"{where}: non-finite value {raw!r} for {canonical}; fix the source table")
    v = offset + scale * v
    kind = CANONICAL[canonical][0]
    lo, hi = {"pct": (0.0, 100.0), "frac": (0.0, 1.0)}.get(kind, (0.0, float("inf")))
    if not lo - 1e-9 <= v <= hi + 1e-9:
        hint = {"frac": " (a fraction 0-1 is expected; if the column holds percent, map it with scale 0.01 in column_renames.tsv)",
                "pct": " (a percentage 0-100 is expected; if the column holds a fraction, map it with scale 100 in column_renames.tsv)"}.get(kind, "")
        raise QCInputError(f"{where}: {canonical} = {v:g} is outside {lo:g}-{hi:g}{hint}")
    return v


def load_column_renames(path: Path | None) -> list[dict]:
    """Read ``column_renames.tsv``: original, canonical, optional scale, optional offset, optional file (basename).

    Args:
        path (Path | None): TSV path or None.

    Returns:
        list[dict]: One dict per rename with normalised ``original`` and validated ``canonical`` (or ``ignore``).

    Raises:
        QCInputError: When columns are missing, a canonical name is unknown or a scale is not numeric.
    """
    if path is None:
        return []
    df = pd.read_csv(path, sep="\t", dtype=str, comment="#").fillna("")
    df.columns = [normalise(c) for c in df.columns]
    for col in ("original", "canonical"):
        if col not in df.columns:
            raise QCInputError(f"{path}: column_renames.tsv needs the columns original and canonical (optional: scale, offset, file); found {list(df.columns)}")
    out = []
    for i, r in df.iterrows():
        canon = r["canonical"].strip()
        if canon != "ignore" and canon not in CANONICAL:
            raise QCInputError(f"{path} row {i + 2}: unknown canonical metric {canon!r}; allowed: ignore, {', '.join(CANONICAL)}")
        scale = to_float(r.get("scale", "") or 1)
        offset = to_float(r.get("offset", "") or 0)
        if is_missing(scale) or is_missing(offset):
            raise QCInputError(f"{path} row {i + 2}: scale/offset must be numbers")
        out.append({"original": r["original"].strip(), "key": normalise_column(r["original"]), "canonical": canon, "scale": scale,
                    "offset": offset, "file": r.get("file", "").strip()})
    return out


def map_column(column: str, file_name: str, renames: list[dict]) -> tuple[str | None, float, float, str]:
    """Resolve one metrics-table column to a canonical metric.

    Args:
        column (str): Original header.
        file_name (str): Basename of the table (renames may be file-specific).
        renames (list[dict]): Output of load_column_renames.

    Returns:
        tuple: (canonical or None, scale, offset, how) where how is ``rename``, ``synonym``, ``ambiguous`` or ``unmapped``.
    """
    key = normalise_column(column)
    for r in renames:
        if (r["original"] == column or r["key"] == key) and (not r["file"] or r["file"] == file_name):
            return (None if r["canonical"] == "ignore" else r["canonical"]), r["scale"], r["offset"], "rename"
    tool, _, rest = key.partition("_")
    bare = rest if tool in TOOL_PREFIXES and rest else key
    if key in AMBIGUOUS or bare in AMBIGUOUS:
        return None, 1.0, 0.0, "ambiguous"
    if tool in READ_LEVEL_TOOLS:  # read-level QC (FastQC, cutadapt, fastp) never fills alignment metrics
        return None, 1.0, 0.0, "unmapped"
    for k in (key, bare):
        if k in SYNONYMS:
            c, s, o = SYNONYMS[k]
            return c, s, o, "synonym"
    return None, 1.0, 0.0, "unmapped"


def read_table(path: Path) -> pd.DataFrame:
    """Read a TSV or CSV (by extension; ``.csv`` is comma-separated) with string cells.

    Args:
        path (Path): Table path.

    Returns:
        pd.DataFrame: Table with stripped headers.
    """
    sep = "," if str(path).lower().endswith((".csv", ".csv.gz")) else "\t"
    df = pd.read_csv(path, sep=sep, dtype=str, comment=None).fillna("")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def load_metrics_table(path: Path, samples: list[str], renames: list[dict], notes: list[str]) -> tuple[dict, list[dict]]:
    """Map a one-row-per-sample metrics table onto canonical metrics.

    Args:
        path (Path): TSV/CSV table (own export, MultiQC ``multiqc_general_stats.txt``, ``multiqc_bismark_*.txt``, ...).
        samples (list[str]): Sample IDs of the reviewed manifest/sheet.
        renames (list[dict]): Explicit column renames.
        notes (list[str]): Log lines (appended).

    Returns:
        tuple: (values: sample -> canonical -> float, mapping records for ``tables/input_mapping.tsv``).

    Raises:
        QCInputError: When no sample column is found, sample rows are duplicated or a value is out of range.
    """
    path = Path(path)
    df = read_table(path)
    keys = {normalise(c): c for c in df.columns}
    sample_col = next((keys[k] for k in SAMPLE_COLUMNS if k in keys), None)
    for r in renames:
        if r["canonical"] == "ignore" and r["original"] == sample_col:
            sample_col = None
    if sample_col is None:
        raise QCInputError(f"{path}: no sample column (expected one of {', '.join(SAMPLE_COLUMNS)}, case-insensitive); rename it to 'sample'")
    ids = df[sample_col].str.strip()
    dup = sorted(set(ids[ids.duplicated()]))
    if dup:
        raise QCInputError(f"{path}: sample(s) {', '.join(dup[:5])} occur in more than one row (MultiQC tables can list one row per read "
                           "file); write a one-row-per-sample table under <runDir>/prepared/ and pass that")
    values: dict = {}
    mapping = []
    unmatched = sorted(set(ids) - set(samples))
    if unmatched:
        notes.append(f"{path.name}: {len(unmatched)} row(s) do not match a sample ID and are ignored: {', '.join(unmatched[:8])}")
    absent = [s for s in samples if s not in set(ids)]
    if absent:
        notes.append(f"{path.name}: no row for sample(s) {', '.join(absent[:8])}; their metrics from this table are missing")
    for col in df.columns:
        if col == sample_col:
            continue
        canon, scale, offset, how = map_column(col, path.name, renames)
        mapping.append({"file": str(path), "column": col, "canonical": canon or "", "scale": scale, "offset": offset, "how": how})
        if how == "ambiguous":
            k = normalise_column(col)
            reason = AMBIGUOUS.get(k) or AMBIGUOUS.get(k.partition("_")[2], "ambiguous name")
            notes.append(f"{path.name}: column {col!r} not used: {reason}")
        if canon is None:
            continue
        for sid, raw in zip(ids, df[col]):
            if sid in samples:
                v = checked_value(raw, canon, scale, offset, f"{path.name} column {col!r} sample {sid}")
                if not is_missing(v):
                    values.setdefault(sid, {})[canon] = (v, f"{path.name}:{col}")
    mapped = sorted({m["canonical"] for m in mapping if m["canonical"]})
    notes.append(f"{path.name}: mapped {len(mapped)} canonical metric(s): {', '.join(mapped) if mapped else 'none'}")
    unmapped = [m["column"] for m in mapping if m["how"] == "unmapped"]
    if unmapped:
        notes.append(f"{path.name}: {len(unmapped)} column(s) not recognised (add them to column_renames.tsv if they hold a QC metric): "
                     + ", ".join(unmapped[:12]) + (" ..." if len(unmapped) > 12 else ""))
    return values, mapping


# ----------------------------------------------------------------------------- report parsers
def read_text(path: Path) -> str:
    """Read a plain or gzipped text file.

    Args:
        path (Path): File path.

    Returns:
        str: Decoded text.
    """
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", errors="replace") as fh:
        return fh.read()


def grab(text: str, pattern: str) -> float:
    """First number captured by a regex (commas removed), NaN when absent.

    Args:
        text (str): Report text.
        pattern (str): Regex with one capture group.

    Returns:
        float: Parsed number or NaN.
    """
    m = re.search(pattern, text, flags=re.M)
    return to_float(m.group(1).replace(",", "")) if m else float("nan")


def bismark_methylation_block(text: str) -> dict:
    """Context methylation from the 'Total methylated C's in ...' counts of a Bismark alignment or splitting report.

    Non-CpG methylation is the count-weighted CHG+CHH value (methylated / (methylated + unmethylated)); when only the
    percentages are printed, the CHG and CHH percentages are returned and no non-CpG value is invented.

    Args:
        text (str): Report text.

    Returns:
        dict: canonical -> value (percent).
    """
    out = {}
    counts = {}
    for ctx in ("CpG", "CHG", "CHH"):
        counts[ctx] = (grab(text, rf"Total methylated C's in {ctx} context:\s*([\d,]+)"), grab(text, rf"Total unmethylated C's in {ctx} context:\s*([\d,]+)"))
        pct = grab(text, rf"C methylated in {ctx} context:\s*([\d.]+)%")
        m, u = counts[ctx]
        if is_missing(pct) and not is_missing(m) and not is_missing(u) and m + u > 0:
            pct = 100.0 * m / (m + u)
        key = {"CpG": "methylation_percentage_CpG_all", "CHG": "methylation_percentage_CHG", "CHH": "methylation_percentage_CHH"}[ctx]
        if not is_missing(pct):
            out[key] = pct
    vals = [counts["CHG"][0], counts["CHG"][1], counts["CHH"][0], counts["CHH"][1]]
    if not any(is_missing(v) for v in vals) and sum(vals) > 0:
        out["methylation_percentage_nonCpG"] = 100.0 * (vals[0] + vals[2]) / sum(vals)
    return out


def parse_bismark_alignment(path: Path) -> dict:
    """Bismark alignment report (``*_PE_report.txt`` / ``*_SE_report.txt``).

    Args:
        path (Path): Report path.

    Returns:
        dict: canonical -> value (raw reads, mapping efficiency, context methylation).
    """
    text = read_text(path)
    out = {"number_of_raw_reads": grab(text, r"^(?:Sequence pairs|Sequences) analysed in total:\s*([\d,]+)"),
           "raw_mapping_rate": grab(text, r"^Mapping efficiency:\s*([\d.]+)%")}
    out.update(bismark_methylation_block(text))
    return {k: v for k, v in out.items() if not is_missing(v)}


def parse_bismark_dedup(path: Path) -> dict:
    """Bismark deduplication report: duplicate fraction and the share of alignments kept.

    Args:
        path (Path): Report path.

    Returns:
        dict: canonical -> value.
    """
    text = read_text(path)
    pct = grab(text, r"Total number duplicated alignments removed:\s*[\d,]+\s*\(([\d.]+)%\)")
    left = grab(text, r"Total count of deduplicated leftover sequences:\s*[\d,]+\s*\(([\d.]+)%")
    out = {}
    if not is_missing(pct):
        out["duplication_rate"] = pct / 100.0
    if not is_missing(left):
        out["analysis_ready_retention"] = left
    return out


def parse_bismark_splitting(path: Path) -> dict:
    """Bismark methylation-extractor splitting report (context methylation after deduplication).

    Args:
        path (Path): Report path.

    Returns:
        dict: canonical -> value.
    """
    return bismark_methylation_block(read_text(path))


def parse_qualimap(path: Path) -> dict:
    """Qualimap bamqc ``genome_results.txt``: mean coverage, insert size and flagged duplication.

    The mapped-read percentage is not used: Qualimap usually runs on a BAM that holds mapped (often deduplicated) reads
    only, where it reads ~100% and says nothing about the aligner's mapping rate.

    Args:
        path (Path): Report path.

    Returns:
        dict: canonical -> value.
    """
    text = read_text(path)
    out = {"sequencing_depth": grab(text, r"mean coverageData\s*=\s*([\d.,]+)X"),
           "average_insert_size": grab(text, r"mean insert size\s*=\s*([\d.,]+)"),
           "median_insert_size": grab(text, r"median insert size\s*=\s*([\d.,]+)")}
    dup = grab(text, r"duplication rate\s*=\s*([\d.]+)%")
    if not is_missing(dup) and dup > 0:  # 0% on a deduplicated BAM is not a duplication measurement
        out["duplication_rate"] = dup / 100.0
    return {k: v for k, v in out.items() if not is_missing(v)}


def parse_picard_rows(path: Path, klass_hint: str) -> list[dict]:
    """All data rows of the Picard metrics class whose header contains ``klass_hint``.

    Args:
        path (Path): Picard metrics file.
        klass_hint (str): Substring of the ``## METRICS CLASS`` line, e.g. ``DuplicationMetrics``.

    Returns:
        list[dict]: Rows as header -> text.
    """
    lines = read_text(path).splitlines()
    for i, ln in enumerate(lines):
        if ln.startswith("## METRICS CLASS") and klass_hint in ln and i + 1 < len(lines):
            head = lines[i + 1].split("\t")
            rows = []
            for row in lines[i + 2:]:
                if not row.strip() or row.startswith("#"):
                    break
                rows.append(dict(zip(head, row.split("\t"))))
            return rows
    return []


def parse_picard_kind(kind: str, path: Path) -> dict:
    """Canonical metrics from one Picard file kind.

    Args:
        kind (str): ``picard_dup``, ``picard_align`` or ``picard_wgs`` (HsMetrics, insert size and GC are read elsewhere).
        path (Path): Metrics file.

    Returns:
        dict: canonical -> value.
    """
    out = {}
    if kind == "picard_dup":
        rows = parse_picard_rows(path, "DuplicationMetrics")
        if rows:
            out["duplication_rate"] = to_float(rows[0].get("PERCENT_DUPLICATION"))
    elif kind == "picard_align":
        rows = parse_picard_rows(path, "AlignmentSummaryMetrics")
        row = next((r for r in rows if r.get("CATEGORY") in ("PAIR", "UNPAIRED")), rows[-1] if rows else {})
        if row:
            out["raw_mapping_rate"] = 100.0 * to_float(row.get("PCT_PF_READS_ALIGNED"))
    elif kind == "picard_wgs":
        rows = parse_picard_rows(path, "WgsMetrics")
        if rows:
            out["sequencing_depth"] = to_float(rows[0].get("MEAN_COVERAGE"))
    return {k: v for k, v in out.items() if not is_missing(v)}


def parse_bismark_ignore(path: Path) -> dict | None:
    """Read-position trimming applied by the Bismark methylation extractor, from its splitting report.

    ``--ignore N`` / ``--ignore_r2 N`` print "Ignoring first N bp of Read 1/2"; ``--ignore_3prime N`` /
    ``--ignore_3prime_r2 N`` print "Ignoring last N bp of Read 1/2". Bounds use the MethylDackel convention (first
    included position, last included position; 0 = no limit) with a negative last position meaning "read length minus N".

    Args:
        path (Path): Splitting report.

    Returns:
        dict | None: {"ALL": (r1_first, r1_last, r2_first, r2_last)}, or None when the file is not a splitting report.
    """
    text = read_text(path)
    if "Bismark Extractor" not in text and "methylation call strings processed" not in text:
        return None
    b = [0, 0, 0, 0]
    for m in re.finditer(r"Ignoring (first|last) (\d+) bp of Read ([12])", text):
        n, read = int(m.group(2)), int(m.group(3))
        idx = (0 if read == 1 else 2) + (0 if m.group(1) == "first" else 1)
        b[idx] = n + 1 if m.group(1) == "first" else -n
    return {"ALL": tuple(b)}


def parse_bismark_mbias(path: Path) -> pd.DataFrame:
    """Bismark ``*.M-bias.txt`` CpG sections as a strand/read/pos/nM/nU frame (strand ``ALL``: Bismark pools strands).

    Args:
        path (Path): M-bias report.

    Returns:
        pd.DataFrame: Columns strand, read, pos, nM, nU.

    Raises:
        QCInputError: When no CpG context section is found.
    """
    rows, read = [], None
    for ln in read_text(path).splitlines():
        m = re.match(r"^CpG context \(R([12])\)", ln)
        if m:
            read = int(m.group(1))
            continue
        if re.match(r"^(CHG|CHH) context", ln):
            read = None
            continue
        f = ln.split("\t")
        if read and len(f) >= 3 and f[0].strip().isdigit():
            rows.append({"strand": "ALL", "read": read, "pos": int(f[0]), "nM": int(to_float(f[1]) or 0), "nU": int(to_float(f[2]) or 0)})
    if not rows:
        raise QCInputError(f"{path}: no 'CpG context (R1)' section; expected a Bismark M-bias.txt")
    return pd.DataFrame(rows)


def read_mbias(path: Path) -> pd.DataFrame:
    """M-bias table in MethylDackel/TwistBFX form (Strand, Read, Position, nMethylated, nUnmethylated) or Bismark M-bias.txt.

    Args:
        path (Path): M-bias file.

    Returns:
        pd.DataFrame: Columns strand, read, pos, nM, nU.
    """
    with (gzip.open(path, "rt") if str(path).endswith(".gz") else open(path)) as fh:
        head = fh.readline()
    if head.startswith("CpG context") or "M-bias" in Path(path).name:
        return parse_bismark_mbias(path)
    df = pd.read_csv(path, sep="\t")
    df.columns = ["strand", "read", "pos", "nM", "nU"]
    return df


# ----------------------------------------------------------------------------- CpG tables
def detect_cpg_format(path: Path) -> str:
    """Format of a per-CpG table from its name and first data line.

    bedgraph: chrom, start(0-based), end, pct, nMeth, nUnmeth (MethylDackel, TwistBFX processed tables);
    bismark_cov: chrom, start(1-based), end, pct, nMeth, nUnmeth (Bismark ``.cov``);
    cpg_report: chrom, pos(1-based), strand, nMeth, nUnmeth, context, trinucleotide (Bismark ``CpG_report.txt``);
    biscuit_bed: chrom, start(0-based), end, beta(0-1), coverage (Biscuit ``vcf2bed -t cg``).

    Args:
        path (Path): Table path.

    Returns:
        str: One of CPG_FORMATS.

    Raises:
        QCInputError: When the table has no per-site counts (for example a 4-column bedGraph) or is unrecognised.
    """
    name = Path(path).name
    if "CpG_report" in name or "cytosine_report" in name.lower():
        return "cpg_report"
    if re.search(r"\.cov(\.gz)?$", name):
        return "bismark_cov"
    opener = gzip.open if name.endswith(".gz") else open
    with opener(path, "rt") as fh:
        for ln in fh:
            if ln.startswith(("track", "browser", "#")) or not ln.strip():
                continue
            f = ln.rstrip("\n").split("\t")
            break
        else:
            raise QCInputError(f"{path}: CpG table is empty")
    if len(f) >= 7 and f[2] in ("+", "-"):
        return "cpg_report"
    if len(f) >= 6:
        return "bedgraph"
    if len(f) == 5 and 0 <= to_float(f[3]) <= 1:
        return "biscuit_bed"
    raise QCInputError(f"{path}: cannot read per-CpG counts from a {len(f)}-column table (need methylated and unmethylated counts, "
                       "e.g. MethylDackel bedGraph, Bismark .cov or CpG_report, Biscuit CpG bed); set cpg_format in the manifest if the "
                       "layout is one of " + ", ".join(CPG_FORMATS))


def read_cpg_table(path: Path, fmt: str = "bedgraph", chroms: set[str] | None = None, inverted: bool = False) -> pd.DataFrame:
    """Read a per-CpG table into chrom, start (0-based), nM, nU; sites without coverage are dropped.

    Args:
        path (Path): Table path (plain or gzipped).
        fmt (str): One of CPG_FORMATS.
        chroms (set[str] | None): Keep only these chromosomes.
        inverted (bool): Swap methylated and unmethylated counts (percent-unmodified deliveries).

    Returns:
        pd.DataFrame: Columns chrom (category), start (int64, 0-based), nM, nU (int64).

    Raises:
        QCInputError: For an unknown format.
    """
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt") as fh:
        first = fh.readline().split("\t")
    skip = 1 if first and first[0].startswith(("track", "browser", "#")) else 0
    common = {"sep": "\t", "header": None, "skiprows": skip, "engine": "c"}
    if fmt in ("bedgraph", "bismark_cov"):
        df = pd.read_csv(path, usecols=[0, 1, 4, 5], names=["chrom", "start", "nM", "nU"],
                         dtype={"chrom": "category", "start": "int64", "nM": "int64", "nU": "int64"}, **common)
        if fmt == "bismark_cov":
            df["start"] -= 1
    elif fmt == "cpg_report":
        df = pd.read_csv(path, usecols=[0, 1, 3, 4], names=["chrom", "start", "nM", "nU"],
                         dtype={"chrom": "category", "start": "int64", "nM": "int64", "nU": "int64"}, **common)
        df["start"] -= 1
    elif fmt == "biscuit_bed":
        raw = pd.read_csv(path, usecols=[0, 1, 3, 4], names=["chrom", "start", "beta", "cov"],
                          dtype={"chrom": "category", "start": "int64", "beta": "float64", "cov": "int64"}, **common)
        nm = (raw["beta"] * raw["cov"]).round().astype("int64")
        df = pd.DataFrame({"chrom": raw["chrom"], "start": raw["start"], "nM": nm, "nU": raw["cov"] - nm})
    else:
        raise QCInputError(f"unknown CpG table format {fmt!r}; allowed: {', '.join(CPG_FORMATS)}")
    df = df[(df["nM"] + df["nU"]) > 0]
    if chroms:
        df = df[df["chrom"].isin(chroms)]
    if inverted:
        df[["nM", "nU"]] = df[["nU", "nM"]].values
    return df.reset_index(drop=True)


# Contigs left out of the genome-wide CHG/CHH sums: mitochondria and spike-in / technical controls (their non-CpG
# methylation is not a property of the sample's nuclear DNA, and a methylated control would inflate the value).
# No accession patterns (NC_...): RefSeq-named genomes use them for every nuclear chromosome.
CONTEXT_EXCLUDE_RE = re.compile(r"^(chrM|MT|M|chrMT)$|spike|technical|lambda|puc19|phix", re.IGNORECASE)


def open_text_stream(path: Path):
    """Open a plain or gzipped text file for streaming; gzip goes through ``pigz -dc`` when it is on PATH (2-3x faster).

    Args:
        path (Path): File path.

    Returns:
        tuple: (binary file object, subprocess.Popen or None). Close the file and wait on the process when done.
    """
    import shutil
    import subprocess
    if str(path).endswith(".gz"):
        pigz = shutil.which("pigz")
        if pigz:
            proc = subprocess.Popen([pigz, "-dc", str(path)], stdout=subprocess.PIPE)
            return proc.stdout, proc
        return gzip.open(path, "rb"), None
    return open(path, "rb"), None


def context_counts(path: Path, chroms: set[str] | None = None, inverted: bool = False, chunk_rows: int = 5_000_000) -> dict:
    """Sum methylated and unmethylated calls of a MethylDackel CHG or CHH bedGraph over nuclear contigs.

    The file is streamed in chunks (a WGS CHH bedGraph has billions of rows), so memory stays at a few hundred MB.
    Columns are chrom, start, end, percent, nM, nU (MethylDackel ``extract --CHG/--CHH`` output); a ``track`` line is skipped.
    Contigs matching ``CONTEXT_EXCLUDE_RE`` (chrM, spike-in and technical controls) are counted separately and not summed.

    Args:
        path (Path): bedGraph path (plain or gzipped).
        chroms (set[str] | None): Keep only these chromosomes (quick look); None = all nuclear contigs.
        inverted (bool): Swap methylated and unmethylated counts (percent-unmodified deliveries).
        chunk_rows (int): Rows per chunk.

    Returns:
        dict: meth, unmeth (int, calls on kept contigs), excluded_calls (int), rows (int), pct (float, 100*meth/(meth+unmeth),
        NaN without calls).

    Raises:
        QCInputError: When the file has no parsable rows or the decompressor fails.
    """
    with (gzip.open(path, "rt") if str(path).endswith(".gz") else open(path, "rt")) as fh:
        first = fh.readline().split("\t")
    skip = 1 if first and first[0].startswith(("track", "browser", "#")) else 0
    fh, proc = open_text_stream(path)
    meth = unmeth = excluded = rows = 0
    try:
        reader = pd.read_csv(fh, sep="\t", header=None, skiprows=skip, usecols=[0, 4, 5], names=["chrom", "nM", "nU"],
                             dtype={"chrom": "str", "nM": "float64", "nU": "float64"}, chunksize=chunk_rows, engine="c")
        for ch in reader:
            ch = ch.dropna(subset=["nM", "nU"])
            rows += len(ch)
            drop = ch["chrom"].str.contains(CONTEXT_EXCLUDE_RE)
            if chroms:
                drop |= ~ch["chrom"].isin(chroms)
            excluded += int((ch.loc[drop, "nM"] + ch.loc[drop, "nU"]).sum())
            keep = ch[~drop]
            meth += int(keep["nM"].sum())
            unmeth += int(keep["nU"].sum())
    finally:
        fh.close()
        if proc is not None and proc.wait() != 0:
            raise QCInputError(f"pigz failed on {path} (exit {proc.returncode}); check that the file is a complete gzip stream")
    if rows == 0:
        raise QCInputError(f"no rows parsed from {path}; expected a MethylDackel bedGraph (chrom, start, end, pct, nM, nU)")
    if inverted:
        meth, unmeth = unmeth, meth
    total = meth + unmeth
    return {"meth": meth, "unmeth": unmeth, "excluded_calls": excluded, "rows": rows,
            "pct": 100.0 * meth / total if total else math.nan}


def cpg_strand_mode(path: Path, fmt: str) -> str:
    """'both' when C and G of a CpG are separate rows, 'merged' when one row spans the dinucleotide.

    Args:
        path (Path): CpG table.
        fmt (str): Table format.

    Returns:
        str: ``merged`` or ``both``.
    """
    if fmt == "cpg_report":
        return "both"
    opener = gzip.open if str(path).endswith(".gz") else open
    widths = []
    with opener(path, "rt") as fh:
        for ln in fh:
            if ln.startswith(("track", "browser", "#")):
                continue
            f = ln.split("\t")
            widths.append(int(f[2]) - int(f[1]) + (1 if fmt == "bismark_cov" else 0))
            if len(widths) >= 20000:
                break
    if not widths:
        return "merged"
    return "merged" if sorted(widths)[len(widths) // 2] >= 2 else "both"


# ----------------------------------------------------------------------------- manifest
def rename_manifest_columns(df: pd.DataFrame, path: Path) -> tuple[pd.DataFrame, dict, str | None, list[str]]:
    """Split manifest columns into sheet columns, file columns and the optional CpG-format column.

    Args:
        df (pd.DataFrame): Raw manifest.
        path (Path): Manifest path (for messages).

    Returns:
        tuple: (sheet columns renamed to canonical, file kind -> original column, format column or None, ignored columns).

    Raises:
        QCInputError: When two columns map to the same canonical name.
    """
    sheet_map, file_map, fmt_col, ignored = {}, {}, None, []
    lookup = {syn: canon for canon, syns in MANIFEST_COLUMNS.items() for syn in syns}
    flookup = {syn: kind for kind, syns in FILE_COLUMNS.items() for syn in syns}
    for col in df.columns:
        key = normalise(col)
        if key in lookup:
            canon = lookup[key]
            if canon in sheet_map.values():
                raise QCInputError(f"{path}: more than one column means {canon} ({col!r}); keep one")
            sheet_map[col] = canon
        elif key in flookup:
            kind = flookup[key]
            if kind in file_map:
                raise QCInputError(f"{path}: more than one column gives the {kind} file ({file_map[kind]!r}, {col!r}); keep one")
            file_map[kind] = col
        elif key in FORMAT_COLUMN:
            fmt_col = col
        else:
            ignored.append(col)
    return df.rename(columns=sheet_map), file_map, fmt_col, ignored


def map_vocab(df: pd.DataFrame, col: str, vocab: dict, allowed: tuple, path: Path, hint: str) -> None:
    """Map PROTOCOL/SCOPE spellings onto the allowed vocabulary in place; unknown values stop the run.

    Args:
        df (pd.DataFrame): Manifest with canonical columns.
        col (str): Column to map.
        vocab (dict): Normalised spelling -> allowed value.
        allowed (tuple): Allowed values (for the message).
        path (Path): Manifest path.
        hint (str): Extra advice appended to the error.

    Returns:
        None.

    Raises:
        QCInputError: When a value is not recognised.
    """
    if col not in df.columns:
        return
    mapped = df[col].map(lambda x: vocab.get(normalise(x), "") if str(x).strip() else "")
    bad = sorted(set(df.loc[(mapped == "") & (df[col].str.strip() != ""), col]))
    if bad:
        raise QCInputError(f"{path}: {col} value(s) {bad} not recognised; use one of {', '.join(allowed)}{hint}")
    df[col] = mapped.where(mapped != "", df[col])


def load_manifest(path: Path, base: Path | None = None) -> tuple[pd.DataFrame, dict, dict, list[str]]:
    """Read and validate a generic manifest: reviewed sample-sheet columns plus per-sample file paths.

    Relative paths are resolved against ``base`` (``--deliveryDir``) or, without it, the manifest's directory.

    Args:
        path (Path): Manifest TSV.
        base (Path | None): Base directory for relative paths.

    Returns:
        tuple: (sheet DataFrame ready for ``load_sample_sheet`` validation, files: sample -> kind -> [Path],
        cpg_format: sample -> format, notes).

    Raises:
        QCInputError: Missing required columns, unknown PROTOCOL/SCOPE values, missing files or bad CpG formats.
    """
    path = Path(path)
    if not path.is_file():
        raise QCInputError(f"manifest not found: {path}")
    df = pd.read_csv(path, sep="\t", dtype=str, comment="#").fillna("")
    df.columns = [str(c).strip() for c in df.columns]
    df, file_map, fmt_col, ignored = rename_manifest_columns(df, path)
    notes = []
    if ignored:
        notes.append(f"manifest: column(s) not used: {', '.join(ignored)} (allowed file columns: {', '.join(FILE_COLUMNS)})")
    for col in df.columns:
        df[col] = df[col].astype(str).str.strip()
    missing = [c for c in ("ID", "GROUP", "PROTOCOL", "SCOPE") if c not in df.columns]
    if missing:
        raise QCInputError(f"{path}: manifest lacks required column(s) {', '.join(missing)}; required: sample (ID), group, protocol "
                           f"({'|'.join(PROTOCOLS)}), library_type/scope ({'|'.join(SCOPES)}); see references/input-contract.md")
    map_vocab(df, "PROTOCOL", PROTOCOL_SYNONYMS, PROTOCOLS, path, " (bisulfite/WGBS/RRBS/PBAT -> bs, EM-seq -> emseq)")
    map_vocab(df, "SCOPE", SCOPE_SYNONYMS, SCOPES, path, " (whole-genome -> wgs; capture/panel/amplicon -> targeted). RRBS: use targeted "
              "with --refCpgCount for an absolute CpG baseline, after agreeing this with the analyst")
    base = Path(base) if base else path.parent
    files: dict = {}
    fmts: dict = {}
    problems = []
    for _, r in df.iterrows():
        sid = r["ID"]
        files[sid] = {k: [] for k in FILE_KINDS}
        for kind, col in file_map.items():
            cell = r.get(col, "")
            for part in [p.strip() for p in str(cell).split(";") if p.strip()]:
                p = Path(part).expanduser()
                p = p if p.is_absolute() else base / p
                if not p.exists():
                    problems.append(f"{sid}: {col} -> {p} does not exist")
                else:
                    files[sid][kind].append(p)
        cpg = files[sid]["cpg_processed"]
        if len(cpg) > 1:
            problems.append(f"{sid}: give one CpG table per sample (found {len(cpg)})")
        if cpg and len(cpg) == 1:
            given = normalise(r.get(fmt_col, "")) if fmt_col else ""
            if given and given not in CPG_FORMATS:
                problems.append(f"{sid}: cpg_format {given!r} not one of {', '.join(CPG_FORMATS)}")
            else:
                try:
                    fmts[sid] = given or detect_cpg_format(cpg[0])
                except QCInputError as exc:
                    problems.append(f"{sid}: {exc}")
    if problems:
        raise QCInputError(f"{path}: manifest problems (fix and rerun):\n  - " + "\n  - ".join(problems))
    keep = [c for c in df.columns if c in MANIFEST_COLUMNS]
    return df[keep], files, fmts, notes


def summary_from_sources(samples: list[str], files: dict, tables: list[Path], renames: list[dict],
                         base_summary: pd.DataFrame | None = None) -> tuple[pd.DataFrame, list[dict], list[dict], list[str]]:
    """Collect canonical metrics per sample from report files and metrics tables.

    Precedence (later wins, every override is logged): delivered summary table (TwistBFX layout) < parsed report files
    (Qualimap < Picard alignment/WGS < Bismark alignment < Picard/Bismark deduplication < Bismark splitting report) < metrics
    tables in the order given.

    Args:
        samples (list[str]): Sample IDs.
        files (dict): sample -> kind -> [Path].
        tables (list[Path]): Metrics tables.
        renames (list[dict]): Explicit column renames.
        base_summary (pd.DataFrame | None): Summary table already delivered (TwistBFX), indexed by sample.

    Returns:
        tuple: (summary DataFrame indexed by sample with canonical columns as strings, source records, mapping records, notes).
    """
    notes: list[str] = []
    values: dict = {s: {} for s in samples}
    sources: list[dict] = []

    def put(sample: str, canon: str, value: float, src: str) -> None:
        old = values[sample].get(canon)
        if old is not None and not math.isclose(old[0], value, rel_tol=0.01, abs_tol=1e-6):
            notes.append(f"{sample}: {canon} {old[0]:g} from {old[1]} replaced by {value:g} from {src}")
        values[sample][canon] = (value, src)

    if base_summary is not None:
        for s in samples:
            if s in base_summary.index:
                for c in base_summary.columns:
                    v = to_float(base_summary.loc[s, c])
                    if not is_missing(v):
                        values[s][c] = (v, f"summary table:{c}")
    # Qualimap usually runs on the deduplicated BAM (mapping 100%, duplication 0), so it ranks below every other source.
    parsers = [("qualimap", parse_qualimap), ("picard_align", lambda p: parse_picard_kind("picard_align", p)),
               ("picard_wgs", lambda p: parse_picard_kind("picard_wgs", p)), ("bismark_report", parse_bismark_alignment),
               ("picard_dup", lambda p: parse_picard_kind("picard_dup", p)), ("dedup_report", parse_bismark_dedup),
               ("splitting_report", parse_bismark_splitting)]
    for s in samples:
        for kind, fn in parsers:
            for p in files.get(s, {}).get(kind, []):
                try:
                    parsed = fn(p)
                except (OSError, UnicodeDecodeError, ValueError) as exc:
                    raise QCInputError(f"{s}: could not parse {kind} file {p}: {exc}") from exc
                if not parsed:
                    notes.append(f"{s}: no metric recognised in {kind} file {p.name}")
                for canon, v in parsed.items():
                    put(s, canon, checked_value(v, canon, 1.0, 0.0, f"{p.name}"), f"{p.name}")
    mapping: list[dict] = []
    for t in tables:
        vals, mp = load_metrics_table(t, samples, renames, notes)
        mapping += mp
        for s, d in vals.items():
            for canon, (v, src) in d.items():
                put(s, canon, v, src)
    for s in samples:
        d = values[s]
        if "methylation_percentage_CpG_nuclear" not in d and "methylation_percentage_CpG_all" in d and base_summary is None:
            v, src = d["methylation_percentage_CpG_all"]
            d["methylation_percentage_CpG_nuclear"] = (v, f"{src} (all contigs; no nuclear-only value given)")
        if "methylation_percentage_nonCpG" not in d and "methylation_percentage_CHG" in d and "methylation_percentage_CHH" in d:
            (g, gs), (h, hs) = d["methylation_percentage_CHG"], d["methylation_percentage_CHH"]
            d["methylation_percentage_nonCpG"] = (max(g, h), f"max of CHG ({gs}) and CHH ({hs}); counts not available, so the higher context is used")
            notes.append(f"{s}: non-CpG methylation taken as the higher of CHG and CHH ({max(g, h):.3g}%) because per-context counts were not given")
        for canon, (v, src) in d.items():
            sources.append({"sample": s, "metric": canon, "value": v, "source": src})
    cols = sorted({c for d in values.values() for c in d})
    summary = pd.DataFrame({c: [("" if c not in values[s] else repr(float(values[s][c][0]))) for s in samples] for c in cols}, index=samples)
    summary.insert(0, "sample", samples)
    return summary, sources, mapping, notes


def spikes_from_summary(summary: pd.DataFrame) -> pd.DataFrame | None:
    """Control rows from canonical lambda/pUC19 methylation values (coverage unknown, so every reported value is usable).

    Args:
        summary (pd.DataFrame): Canonical summary.

    Returns:
        pd.DataFrame | None: Rows in the spike-in metrics shape, or None when no control value was given.
    """
    rows = []
    for s in summary.index:
        for col, contig in (("spike_lambda_methylation_pct", "lambda"), ("spike_puc19_methylation_pct", "pUC19")):
            v = to_float(summary.loc[s, col]) if col in summary.columns else float("nan")
            if not is_missing(v):
                rows.append({"sample": s, "contig": contig, "control_class": "reported", "total_coverage": float("nan"),
                             "spike_min_cov": float("nan"), "observed_methylation_percentage": v, "status": "reported in metrics table"})
    return pd.DataFrame(rows) if rows else None


def missing_metric_report(summary: pd.DataFrame, samples: list[str], scope: dict) -> list[str]:
    """Log lines naming the canonical metrics no source provided, per sample.

    Args:
        summary (pd.DataFrame): Canonical summary.
        samples (list[str]): Sample IDs.
        scope (dict): sample -> wgs|targeted (target metrics are only expected for targeted samples).

    Returns:
        list[str]: One line per sample with missing metrics.
    """
    core = ["number_of_raw_reads", "raw_mapping_rate", "duplication_rate", "sequencing_depth", "methylation_percentage_CpG_nuclear",
            "methylation_percentage_nonCpG"]
    target = ["mean_target_coverage", "target_on_rate", "cpg_coverage_min10x"]
    out = []
    for s in samples:
        want = core + (target if scope.get(s) == "targeted" else [])
        miss = [c for c in want if c not in summary.columns or is_missing(to_float(summary.loc[s, c]))]
        if miss:
            out.append(f"{s}: not provided by any input: {', '.join(miss)} (rules needing them are reported as not assessed)")
    return out


# ----------------------------------------------------------------------------- propose a manifest from an unknown directory
KIND_PATTERNS = [  # (kind, regex on the file name); first match wins
    ("chg", r"_CHG[._].*bedGraph(\.gz)?$|CHG.*\.bedGraph(\.gz)?$"),
    ("chh", r"_CHH[._].*bedGraph(\.gz)?$|CHH.*\.bedGraph(\.gz)?$"),
    ("cpg_processed", r"CpG_report\.txt(\.gz)?$|\.cov(\.gz)?$|CpG.*\.bedGraph(\.gz)?$|\.bedGraph(\.gz)?$|_cg\.bed(\.gz)?$"),
    ("bismark_report", r"_(PE|SE)_report\.txt$"),
    ("dedup_report", r"deduplication_report\.txt$"),
    ("splitting_report", r"_splitting_report\.txt$"),
    ("mbias", r"M-bias\.txt$|_mbias(Data)?\.(tsv|txt)$"),
    ("mbias_log", r"_mbias\.log$"),
    ("qualimap", r"^genome_results\.txt$"),
    ("picard_hs", r"hs_?metrics|HsMetrics"),
    ("picard_wgs", r"wgs_?metrics|WgsMetrics"),
    ("picard_insert", r"insert_size_metrics"),
    ("picard_gc", r"gc_bias\.summary_metrics"),
    ("picard_align", r"alignment_summary_metrics"),
    ("picard_dup", r"(markdup|MarkDuplicates|duplication).*metrics"),
    ("trimming", r"trimming_report\.txt$"),
    ("bam", r"\.bam$"),
]
SUFFIX_TOKENS = r"([._-](R?[12]|val_[12]|trimmed|bismark(_bt2|_hisat2)?|bt2|pe|se|PE_report|SE_report|deduplicated|dedup|sorted|markdup|md|merged|" \
                r"CpG|CHG|CHH|bwameth|filtered|bismark_bt2_pe|report|cov|txt|gz|bedGraph|bed|bam|tsv|metrics|M-bias|mbias|mbiasData|" \
                r"splitting_report|deduplication_report|CpG_report|alignment_summary_metrics|insert_size_metrics|gc_bias|summary_metrics|" \
                r"hs_metrics|wgs_metrics|MarkDuplicates|markdup_metrics|processed|methylation|calls))+$"


def sample_from_name(path: Path, kind: str) -> str:
    """Sample name guessed from a file name by stripping known tool suffixes (Qualimap: the parent folder).

    Args:
        path (Path): File path.
        kind (str): File kind.

    Returns:
        str: Guessed sample name.
    """
    if kind == "qualimap":
        return path.parent.name
    name = path.name
    prev = None
    while prev != name:
        prev = name
        name = re.sub(SUFFIX_TOKENS, "", name, flags=re.I)
    return name or path.name


def propose_manifest(root: Path, out: Path, max_files: int = 200000) -> dict:
    """Write a DRAFT manifest from recognisable file names under ``root`` (with an INFERRED column the run refuses).

    Args:
        root (Path): Directory to scan recursively.
        out (Path): Draft manifest TSV.
        max_files (int): Stop scanning after this many files.

    Returns:
        dict: {"samples": n, "metrics_tables": [paths], "unassigned": n}.

    Raises:
        QCInputError: When the directory does not exist or nothing recognisable is found.
    """
    root = Path(root).resolve()
    if not root.is_dir():
        raise QCInputError(f"not a directory: {root}")
    found: dict = {}
    tables, n = [], 0
    for p in root.rglob("*"):
        n += 1
        if n > max_files:
            break
        if not p.is_file():
            continue
        if re.match(r"multiqc_(general_stats|bismark_\w+)\.txt$", p.name):
            tables.append(str(p))
            continue
        for kind, pat in KIND_PATTERNS:
            if re.search(pat, p.name, flags=0 if kind.startswith("picard") else re.I):
                if kind == "cpg_processed" and re.search(r"CH[GH]", p.name):
                    break
                found.setdefault(sample_from_name(p, kind), {}).setdefault(kind, []).append(p)
                break
    if not found:
        raise QCInputError(f"no recognisable methylation QC file under {root}; write the manifest by hand (references/input-contract.md)")
    rows = []
    kinds = [k for k, _ in KIND_PATTERNS]
    for s in sorted(found):
        group = re.sub(r"[-_.]?(rep|replicate|r)\d+$", "", s, flags=re.I) or s
        low = s.lower()
        proto = next((p for pat, p in ((r"em-?seq|enzymatic", "emseq"), (r"taps", "taps"), (r"5-?base", "5base"),
                                       (r"wgbs|bisulf|rrbs|bs-?seq|(^|[-_])bs([-_]|$)", "bs")) if re.search(pat, low)), "")
        row = {"sample": s, "group": group, "protocol": proto, "library_type": "wgs"}
        for k in kinds:
            if k in found[s]:
                row[k if k != "cpg_processed" else "cpg"] = ";".join(sorted(str(p) for p in found[s][k]))
        row["inferred"] = "REVIEW: sample, group, protocol and library_type are guesses from file names; check paths, delete this column"
        rows.append(row)
    out.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    df = df[[c for c in ["sample", "group", "protocol", "library_type", "cpg"] + kinds if c in df.columns] + ["inferred"]]
    df.to_csv(out, sep="\t", index=False)
    return {"samples": len(rows), "metrics_tables": tables, "scanned_files": n}

