#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: expr_qc_inputs.py
# Description:
# Sample sheet (manifest), CAB Automapper .report and RSeQC readers for expression-qc-evaluation.
#########################################################################
"""Sample sheet, CAB Automapper ``.report`` and RSeQC readers for expression-qc-evaluation.

The sample sheet doubles as the input manifest: besides the design columns (ID, GROUP, EXPECTED_STRAND, ...) it may hold
per-sample paths (QUANT, STAR_LOG, SALMON_DIR, INFER_EXPERIMENT, TIN_SUMMARY) and metric columns. Column names are matched
case-insensitively through ``SHEET_SYNONYMS`` so nf-core-style sheets (``sample``, ``condition``, ``strandedness``) work.
Generic pipeline outputs (count matrices, metric tables, per-sample quantification files) are read by ``expr_qc_layouts``.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import pandas as pd

from expr_qc_common import QCInputError

LOG = logging.getLogger("expr_qc")

VALID_STRAND = {"reverse", "forward", "unstranded"}
SHEET_REQUIRED = ("ID", "GROUP", "EXPECTED_STRAND")
SHEET_OPTIONAL_DEFAULTS = {"NAME": "", "TARGET": "", "TREATMENT": "", "INCLUDED": "yes",
                           "REPLICATE_TYPE": "isogenic", "PAIRED": "unknown", "REPLICATE": "", "BATCH": "", "ALIAS": ""}
PATH_COLUMNS = ("QUANT", "STAR_LOG", "SALMON_DIR", "INFER_EXPERIMENT", "TIN_SUMMARY")

# canonical sheet column -> accepted (normalised) header names, first match wins
SHEET_SYNONYMS = {
    "ID": ["id", "sample", "sample_id", "sampleid", "sample_name"],
    "GROUP": ["group", "condition", "replicate_group", "sample_group"],
    "EXPECTED_STRAND": ["expected_strand", "strandedness", "strand", "library_strandedness", "protocol_strand"],
    "NAME": ["name", "label", "display_name"],
    "TARGET": ["target", "knockdown_target"],
    "TREATMENT": ["treatment"],
    "INCLUDED": ["included", "include"],
    "REPLICATE_TYPE": ["replicate_type"],
    "PAIRED": ["paired", "paired_end", "read_layout", "layout"],
    "REPLICATE": ["replicate", "rep"],
    "BATCH": ["batch"],
    "ALIAS": ["alias", "aliases", "pipeline_id"],
    "QUANT": ["quant", "quant_file", "quant_dir", "counts_file", "abundance"],
    "STAR_LOG": ["star_log", "star_log_final", "log_final_out"],
    "SALMON_DIR": ["salmon_dir", "salmon_quant_dir"],
    "INFER_EXPERIMENT": ["infer_experiment", "rseqc_infer", "infer_experiment_file"],
    "TIN_SUMMARY": ["tin_summary", "tin", "tin_file"],
}
IGNORED_SHEET_COLUMNS = {"fastq_1", "fastq_2", "fastq1", "fastq2", "bam", "bam_file", "seq_platform", "seq_center"}

STRAND_ALIASES = {
    "reverse": "reverse", "rev": "reverse", "r": "reverse", "sr": "reverse", "isr": "reverse", "fr-firststrand": "reverse",
    "firststrand": "reverse", "first_strand": "reverse", "rf": "reverse", "2": "reverse", "antisense": "reverse", "dutp": "reverse",
    "forward": "forward", "fwd": "forward", "f": "forward", "sf": "forward", "isf": "forward", "fr-secondstrand": "forward",
    "secondstrand": "forward", "second_strand": "forward", "fr": "forward", "1": "forward", "sense": "forward", "yes": "forward",
    "unstranded": "unstranded", "none": "unstranded", "u": "unstranded", "iu": "unstranded", "fr-unstranded": "unstranded",
    "0": "unstranded", "no": "unstranded", "non-stranded": "unstranded", "nonstranded": "unstranded",
}
PAIRED_ALIASES = {"yes": "yes", "y": "yes", "true": "yes", "pe": "yes", "paired": "yes", "paired-end": "yes", "1": "yes",
                  "no": "no", "n": "no", "false": "no", "se": "no", "single": "no", "single-end": "no", "0": "no",
                  "unknown": "unknown", "na": "unknown", "": "unknown"}


def normalizeHeader(name: str) -> str:
    """Normalise a column header for synonym matching ('%' -> 'pct', other runs of symbols -> '_', lower case).

    Args:
        name: Raw column header.

    Returns:
        str: Normalised key, for example ``'MAPPED (%)'`` -> ``'mapped_pct'``.
    """
    text = str(name).strip().replace("%", " pct ")
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def resolveSheetColumns(columns: list[str]) -> tuple[dict[str, str], list[str]]:
    """Map raw sample-sheet headers to canonical sheet columns.

    Args:
        columns: Raw headers of the sheet.

    Returns:
        tuple: (canonical -> raw header, raw headers not used as design or path columns).
    """
    by_norm: dict[str, str] = {}
    for col in columns:
        by_norm.setdefault(normalizeHeader(col), col)
    mapping: dict[str, str] = {}
    for canonical, names in SHEET_SYNONYMS.items():
        for n in names:
            if n in by_norm and by_norm[n] not in mapping.values():
                mapping[canonical] = by_norm[n]
                break
    extra = [c for c in columns if c not in mapping.values()]
    return mapping, extra


def normalizeStrand(value: str, sample: str) -> str:
    """Translate an expected-strandedness value (also nf-core, Salmon, HTSeq and featureCounts spellings).

    Args:
        value: Raw value from the sheet.
        sample: Sample ID for the error message.

    Returns:
        str: ``reverse``, ``forward`` or ``unstranded``.

    Raises:
        QCInputError: For ``auto``, empty or unknown values.
    """
    key = str(value).strip().lower()
    if key == "auto":
        raise QCInputError(f"EXPECTED_STRAND of sample {sample} is 'auto': that is a pipeline setting, not a protocol record. "
                           "Set reverse, forward or unstranded from the library-prep record (dUTP / TruSeq Stranded = reverse).")
    if key not in STRAND_ALIASES:
        raise QCInputError(f"EXPECTED_STRAND of sample {sample} is {value!r}; use reverse, forward or unstranded "
                           "(accepted aliases: ISR/SR/fr-firststrand/2 = reverse, ISF/SF/fr-secondstrand/1 = forward, IU/U/0/none = unstranded).")
    return STRAND_ALIASES[key]


def load_sample_sheet(path: Path) -> pd.DataFrame:
    """Read and validate the reviewed sample sheet (manifest), indexed by ID.

    Accepts TSV or CSV. Optional columns get defaults; path columns are resolved relative to the sheet's folder and must
    exist. Columns that are neither design nor path columns are kept under ``attrs['metric_columns']`` so that metric values
    typed into the sheet can be mapped like any other metrics table.

    Args:
        path: Sample sheet file.

    Returns:
        pd.DataFrame: One row per sample with canonical columns.

    Raises:
        QCInputError: On a missing required column, duplicate IDs, invalid values or missing files.
    """
    path = Path(path)
    if not path.is_file():
        raise QCInputError(f"sample sheet not found: {path}")
    sep = "," if path.suffix.lower() == ".csv" else "\t"
    raw = pd.read_csv(path, sep=sep, dtype=str, comment=None).fillna("")
    if raw.shape[1] == 1 and sep == "\t" and "," in raw.columns[0]:
        raw = pd.read_csv(path, sep=",", dtype=str).fillna("")
    mapping, extra = resolveSheetColumns(list(raw.columns))
    for col in SHEET_REQUIRED:
        if col not in mapping:
            accepted = ", ".join(SHEET_SYNONYMS[col])
            raise QCInputError(f"sample sheet {path.name} lacks required column {col} (accepted headers: {accepted}); "
                               f"found: {', '.join(raw.columns)}")
    sheet = pd.DataFrame({canonical: raw[col].astype(str).str.strip() for canonical, col in mapping.items()})
    metric_cols = [c for c in extra if normalizeHeader(c) not in IGNORED_SHEET_COLUMNS]
    ignored = [c for c in extra if c not in metric_cols]
    if ignored:
        LOG.info("Sample sheet: ignored columns %s", ", ".join(ignored))
    for col, default in SHEET_OPTIONAL_DEFAULTS.items():
        if col not in sheet.columns:
            sheet[col] = default
        sheet[col] = sheet[col].where(sheet[col] != "", default)
    if (sheet["ID"] == "").any():
        raise QCInputError(f"empty ID in sample sheet {path.name} (rows {list(sheet.index[sheet['ID'] == ''] + 2)})")
    dup = sorted(set(sheet.loc[sheet["ID"].duplicated(), "ID"]))
    if dup:
        raise QCInputError(f"duplicate ID in sample sheet: {dup}. Use one row per sample (nf-core sheets list one row per "
                           "FASTQ pair; collapse technical runs into one row).")
    if (sheet["GROUP"] == "").any():
        raise QCInputError(f"empty GROUP in sample sheet for {list(sheet.loc[sheet['GROUP'] == '', 'ID'])}; every sample needs a "
                           "replicate group (biological replicates share a group).")
    sheet["EXPECTED_STRAND"] = [normalizeStrand(v, s) for v, s in zip(sheet["EXPECTED_STRAND"], sheet["ID"])]
    bad = sorted({v for v in sheet["PAIRED"] if v.lower() not in PAIRED_ALIASES})
    if bad:
        raise QCInputError(f"PAIRED must be yes, no or unknown (aliases PE/SE, true/false), got {bad}")
    sheet["PAIRED"] = [PAIRED_ALIASES[v.lower()] for v in sheet["PAIRED"]]
    for col, allowed in (("INCLUDED", {"yes", "no"}), ("REPLICATE_TYPE", {"isogenic", "anisogenic"})):
        bad = sorted(set(sheet[col].str.lower()) - allowed)
        if bad:
            raise QCInputError(f"{col} must be one of {sorted(allowed)}, got {bad}")
        sheet[col] = sheet[col].str.lower()
    sheet["NAME"] = sheet["NAME"].where(sheet["NAME"] != "", sheet["ID"])
    if sheet["NAME"].duplicated().any():
        raise QCInputError("duplicate NAME in sample sheet (labels must be unique)")
    base = path.resolve().parent
    missing = []
    for col in PATH_COLUMNS:
        if col not in sheet.columns:
            continue
        resolved = []
        for sample, value in zip(sheet["ID"], sheet[col]):
            if not value:
                resolved.append("")
                continue
            p = Path(value).expanduser()
            p = p if p.is_absolute() else base / p
            if not p.exists():
                missing.append(f"{sample}:{col}={value}")
            resolved.append(str(p))
        sheet[col] = resolved
    if missing:
        raise QCInputError("sample sheet paths do not exist (relative paths are read from the sheet's folder): "
                           + "; ".join(missing[:10]) + (" ..." if len(missing) > 10 else ""))
    for col in metric_cols:
        sheet[col] = raw[col].astype(str).str.strip().values
    out = sheet.set_index("ID")
    out.attrs["metric_columns"] = list(metric_cols)
    return out


def parse_automapper_report(path: Path) -> pd.DataFrame:
    """Per-sample table of a CAB Automapper ``.report``, indexed by SAMPLE.

    The report may hold several markdown tables; the first whose header has a SAMPLE column is used.
    Numeric columns become floats; SAMPLE and STATUS stay strings.

    Args:
        path: The ``.report`` file.

    Returns:
        pd.DataFrame: Report table indexed by sample name.

    Raises:
        QCInputError: When no SAMPLE table is found, it is empty or names repeat.
    """
    raw = Path(path).read_text(encoding="utf-8").splitlines()
    header_idx = next((i for i, line in enumerate(raw) if line.startswith("|") and "SAMPLE" in line), None)
    if header_idx is None:
        raise QCInputError(f"no SAMPLE table in report: {path}")
    header = [c.strip() for c in raw[header_idx].strip().strip("|").split("|")]
    body = []
    for line in raw[header_idx + 2:]:  # skip the separator row
        if not line.startswith("|"):
            break
        body.append([c.strip() for c in line.strip().strip("|").split("|")])
    if not body:
        raise QCInputError(f"report table has no rows: {path}")
    df = pd.DataFrame([dict(zip(header, row)) for row in body])
    for col in df.columns:
        if col not in ("SAMPLE", "STATUS"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
    if df["SAMPLE"].duplicated().any():
        raise QCInputError("duplicate SAMPLE names in report")
    return df.set_index("SAMPLE")


def check_names(report: pd.DataFrame, counts: pd.DataFrame, sheet: pd.DataFrame) -> list[str]:
    """Stop on a name mismatch between the CAB report, the count table and the sheet.

    Args:
        report: Report table indexed by sample.
        counts: Count matrix (genes x samples).
        sheet: Sample sheet indexed by ID.

    Returns:
        list[str]: Run samples that the sheet does not list.

    Raises:
        QCInputError: When report and count samples differ or a sheet ID is absent from the run.
    """
    rep_names, cnt_names = set(report.index), set(counts.columns)
    if rep_names != cnt_names:
        raise QCInputError("report and RSEM samples differ: "
                           f"report-only={sorted(rep_names - cnt_names)} rsem-only={sorted(cnt_names - rep_names)}")
    missing = sorted(set(sheet.index) - rep_names)
    if missing:
        raise QCInputError(f"sample sheet IDs not in the run: {missing}")
    return sorted(rep_names - set(sheet.index))


# ------------------------------------------------------------------ RSeQC ----

FRACTION_PATTERN = re.compile(r'Fraction of reads explained by "([^"]+)":\s*([0-9.eE+-]+)')
FAILED_PATTERN = re.compile(r"Fraction of reads failed to determine:\s*([0-9.eE+-]+)")
FORWARD_PATTERNS = {"1++,1--,2+-,2-+", "++,--"}
REVERSE_PATTERNS = {"1+-,1-+,2++,2--", "+-,-+"}


def parse_infer_experiment(text: str) -> dict:
    """Parse RSeQC ``infer_experiment.py`` output.

    Returns paired (bool), failed fraction, forward and reverse fractions, the fraction of strand-assigned reads that
    follow the dominant orientation and the dominant strand label ('forward', 'reverse' or 'unstranded' when the two are
    within 0.6/0.4 of each other). Orientation labels follow the RSeQC documentation; sources disagree for single-end
    reads, so the SE assignment should be confirmed against the manual.

    Args:
        text: File content.

    Returns:
        dict: Parsed fractions and labels.

    Raises:
        QCInputError: When the text is not an infer_experiment output.
    """
    paired = "PairEnd" in text
    if not paired and "SingleEnd" not in text:
        raise QCInputError("not an infer_experiment.py output (no PairEnd/SingleEnd line)")
    forward = reverse = None
    for pattern, value in FRACTION_PATTERN.findall(text):
        key = pattern.replace(" ", "")
        if key in FORWARD_PATTERNS:
            forward = float(value)
        elif key in REVERSE_PATTERNS:
            reverse = float(value)
    failed = FAILED_PATTERN.search(text)
    if forward is None or reverse is None:
        raise QCInputError("infer_experiment output lacks the two orientation fractions")
    assigned = forward + reverse
    dominant = max(forward, reverse) / assigned if assigned > 0 else float("nan")
    strand = "unstranded" if not assigned or dominant < 0.6 else ("forward" if forward >= reverse else "reverse")
    return {"paired": paired, "failed": float(failed.group(1)) if failed else float("nan"),
            "forward": forward, "reverse": reverse, "dominant_fraction": dominant, "strand": strand}


def parse_tin_summary(text: str) -> float:
    """Median TIN from an RSeQC ``tin.py`` ``*.summary.txt`` (header: Bam_file TIN(mean) TIN(median) TIN(stdev)).

    Args:
        text: File content.

    Returns:
        float: Median TIN.

    Raises:
        QCInputError: When the text is not a tin.py summary.
    """
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2 or "TIN(median)" not in lines[0]:
        raise QCInputError("not a tin.py summary file")
    header = lines[0].split("\t")
    values = lines[1].split("\t")
    return float(values[header.index("TIN(median)")])


def findSampleFile(directory: Path, name: str, max_depth: int = 4) -> Path | None:
    """Find ``name`` directly in ``directory`` or in its sub-folders (nf-core keeps RSeQC outputs one or two levels down).

    Args:
        directory: Folder to search.
        name: File name.
        max_depth: Deepest sub-folder level searched.

    Returns:
        Path | None: First match in sorted order, or None.
    """
    direct = directory / name
    if direct.is_file():
        return direct
    for depth in range(1, max_depth + 1):
        hits = sorted(directory.glob("/".join(["*"] * depth) + "/" + name))
        hits = [h for h in hits if h.is_file() and "work" not in h.relative_to(directory).parts]
        if hits:
            return hits[0]
    return None


def load_rseqc_dir(directory: Path | None, samples: list[str], sheet: pd.DataFrame | None = None) -> tuple[dict, dict]:
    """Per-sample RSeQC results: ``<ID>.infer_experiment.txt`` and ``<ID>.summary.txt`` in a folder or the sheet paths.

    Args:
        directory: Folder searched (also sub-folders up to four levels), or None.
        samples: Sample IDs.
        sheet: Sample sheet; INFER_EXPERIMENT and TIN_SUMMARY paths take precedence over the folder.

    Returns:
        tuple[dict, dict]: (infer_experiment results by sample, median TIN by sample).
    """
    infer, tin = {}, {}
    for s in samples:
        f = t = None
        if sheet is not None and "INFER_EXPERIMENT" in sheet.columns and sheet.loc[s, "INFER_EXPERIMENT"]:
            f = Path(sheet.loc[s, "INFER_EXPERIMENT"])
        if sheet is not None and "TIN_SUMMARY" in sheet.columns and sheet.loc[s, "TIN_SUMMARY"]:
            t = Path(sheet.loc[s, "TIN_SUMMARY"])
        if directory is not None:
            f = f or findSampleFile(Path(directory), f"{s}.infer_experiment.txt")
            t = t or findSampleFile(Path(directory), f"{s}.summary.txt")
        if f is not None and f.is_file():
            infer[s] = parse_infer_experiment(f.read_text(encoding="utf-8"))
        if t is not None and t.is_file():
            tin[s] = parse_tin_summary(t.read_text(encoding="utf-8"))
    return infer, tin
