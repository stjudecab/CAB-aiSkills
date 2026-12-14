#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: expr_qc_layouts.py
# Description:
# Universal input layer: layout detection, metric-table synonym mapping, count/TPM matrices and per-sample quant files.
#########################################################################
"""Universal input layer of expression-qc-evaluation.

Turns the outputs of any bulk RNA-seq pipeline into one internal representation (``ExpressionInputs``):

* a gene x sample expression matrix with its type (``counts``, ``cpm`` or ``tpm``), gene symbols and biotypes when known;
* a sample x metric table with canonical metric names (``assets/metric_synonyms.json``) and the source of every metric;
* the detected layout, the files used and notes that are logged and shown in the report.

Supported routes (see ``references/input-contract.md``): the CAB Automapper standard RNA-seq layout (auto-detected), an
nf-core/rnaseq results folder (auto-detected), and a generic route made of a sample sheet (manifest) plus a count/TPM matrix
or per-sample quantification files and optional metric tables. Missing metrics stay missing (NaN) and are reported as not
assessed; nothing is filled with a passing default.
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path

import numpy as np
import pandas as pd

from expr_qc_common import QCInputError
from expr_qc_inputs import load_rseqc_dir, normalizeHeader, parse_automapper_report

LOG = logging.getLogger("expr_qc")
ASSETS = Path(__file__).resolve().parent.parent / "assets"
SYNONYMS_PATH = ASSETS / "metric_synonyms.json"
NAN = float("nan")

MQC_PREFIX = re.compile(r"^.*?_mqc-generalstats-[^-]+-")
ID_COLUMNS = ["gene_id", "geneid", "gene", "id", "ensembl_gene_id", "ensembl_id", "name", "target_id", "feature", "feature_id",
              "transcript_id"]
SYMBOL_COLUMNS = ["gene_name", "genesymbol", "gene_symbol", "symbol", "external_gene_name", "hgnc_symbol", "mgi_symbol"]
BIOTYPE_COLUMNS = ["gene_biotype", "gene_type", "biotype", "transcript_biotype"]
ANNOTATION_COLUMNS = {"chr", "chrom", "chromosome", "start", "end", "strand", "length", "effective_length", "efflength",
                      "eff_length", "transcript_id_s", "transcript_ids", "transcript_id", "annotationlevel", "description",
                      "tx_ids", "gene_ids", "level"}
SAMPLE_SUFFIXES = re.compile(r"([._](bam|sam|cram|sorted|sortedbycoord\.out|markdup|dedup|log\.final\.out|genes\.results|"
                             r"isoforms\.results|infer_experiment\.txt|summary\.txt|counts?|txt|tsv)|[._]?aligned(\.sortedbycoord)?\.out)$",
                             re.IGNORECASE)
NFCORE_MATRICES = ["salmon.merged.gene_counts.tsv", "rsem.merged.gene_counts.tsv", "*.merged.gene_counts.tsv",
                   "salmon.merged.gene_counts_length_scaled.tsv", "salmon.merged.gene_tpm.tsv", "rsem.merged.gene_tpm.tsv",
                   "*.merged.gene_tpm.tsv"]
MULTIQC_TABLES = ["multiqc_general_stats.txt", "multiqc_star.txt", "multiqc_salmon.txt", "multiqc_rseqc_infer_experiment.txt",
                  "multiqc_rseqc_read_distribution.txt", "multiqc_picard_RnaSeqMetrics.txt", "multiqc_picard_dups.txt",
                  "multiqc_qualimap_rnaseq*.txt", "multiqc_samtools_flagstat.txt", "multiqc_samtools_stats.txt",
                  "multiqc_sortmerna.txt"]
SKIP_DIRS = {"work", ".nextflow", "__pycache__", ".git", "tmp", "temp"}


@dataclass
class MatrixResult:
    """An expression matrix with gene annotation and its value type."""

    values: pd.DataFrame
    symbols: pd.Series
    biotypes: pd.Series | None
    matrix_type: str
    source: str
    notes: list[str] = field(default_factory=list)


@dataclass
class ExpressionInputs:
    """Everything the evaluation needs, independent of the pipeline that produced it."""

    layout: str
    counts: pd.DataFrame
    symbols: pd.Series
    biotypes: pd.Series | None
    matrix_type: str
    metrics: pd.DataFrame
    metric_sources: dict[str, str]
    files: list[tuple[str, Path]]
    notes: list[str]
    infer: dict
    tin: dict
    unlisted: list[str]
    strand_label: str
    cab_criteria: bool


# ------------------------------------------------------------------ helpers ----

def note(notes: list[str], message: str, level: int = logging.INFO) -> None:
    """Log a message and keep it for the report.

    Args:
        notes: List collecting notes for the report.
        message: Text.
        level: Logging level.
    """
    LOG.log(level, message)
    notes.append(message)


def normalizeMetricName(name: str) -> tuple[str, bool]:
    """Normalise a metric column name and say whether it carried a MultiQC general-stats prefix.

    Args:
        name: Raw header.

    Returns:
        tuple[str, bool]: (normalised key, True when the MultiQC prefix was removed).
    """
    raw = str(name)
    stripped = MQC_PREFIX.sub("", raw)
    return normalizeHeader(stripped), stripped != raw


def loadSynonyms(path: Path | None = None) -> dict:
    """Read the synonym table and pre-normalise every synonym.

    Args:
        path: JSON file; defaults to ``assets/metric_synonyms.json``.

    Returns:
        dict: The table with ``norm`` keys added to every synonym entry.

    Raises:
        QCInputError: When a plain synonym is listed under two canonical metrics.
    """
    doc = json.loads(Path(path or SYNONYMS_PATH).read_text(encoding="utf-8"))
    owner: dict[str, str] = {}
    for canonical, spec in doc["canonical"].items():
        for syn in spec["synonyms"]:
            if "name" in syn:
                syn["norm"] = normalizeHeader(syn["name"])
                if owner.setdefault(syn["norm"], canonical) != canonical:
                    raise QCInputError(f"synonym {syn['name']!r} is listed for {owner[syn['norm']]} and {canonical}")
            else:
                syn["norm_sum"] = [normalizeHeader(x) for x in syn["sum"]]
    doc["sample_norm"] = [normalizeHeader(x) for x in doc["sampleColumns"]]
    return doc


def loadColumnRenames(path: Path | None, synonyms: dict) -> list[dict]:
    """Read ``column_renames.tsv`` (source_column, canonical, optional scale and file).

    Args:
        path: TSV file or None.
        synonyms: Synonym table (to validate canonical names).

    Returns:
        list[dict]: Rename records.

    Raises:
        QCInputError: On missing columns, unknown canonical names or a non-numeric scale.
    """
    if path is None:
        return []
    table = pd.read_csv(path, sep="\t", dtype=str, comment="#").fillna("")
    need = {"source_column", "canonical"}
    if not need <= set(table.columns):
        raise QCInputError(f"{Path(path).name} needs columns source_column and canonical (optional: scale, file); "
                           f"found {list(table.columns)}")
    valid = set(synonyms["canonical"])
    out = []
    for i, row in table.iterrows():
        if row["canonical"] not in valid:
            raise QCInputError(f"{Path(path).name} row {i + 2}: unknown canonical metric {row['canonical']!r}; "
                               f"valid names: {', '.join(sorted(valid))}")
        scale = row.get("scale", "") or "1"
        if scale == "fraction":
            scale = "100"
        try:
            factor = float(scale)
        except ValueError as exc:
            raise QCInputError(f"{Path(path).name} row {i + 2}: scale must be a number or 'fraction', got {scale!r}") from exc
        out.append({"source": row["source_column"], "canonical": row["canonical"], "scale": factor,
                    "file": row.get("file", "") or "*"})
    return out


def readDelimited(path: Path) -> pd.DataFrame:
    """Read a TSV or CSV table (delimiter from the extension, else sniffed from the header line).

    Args:
        path: Table file.

    Returns:
        pd.DataFrame: Table with string columns kept as read.
    """
    path = Path(path)
    with open(path, encoding="utf-8") as fh:
        first = next((ln for ln in fh if ln.strip() and not ln.startswith("#")), "")
    sep = "," if path.suffix.lower() == ".csv" or ("\t" not in first and "," in first) else "\t"
    return pd.read_csv(path, sep=sep, dtype=str, skip_blank_lines=True).fillna("")


def toNumber(series: pd.Series) -> pd.Series:
    """Coerce strings such as '93.1%', '1,234' or 'NA' to floats (unparseable values become NaN).

    Args:
        series: Raw values.

    Returns:
        pd.Series: Floats.
    """
    text = series.astype(str).str.replace(",", "", regex=False).str.replace("%", "", regex=False).str.strip()
    return pd.to_numeric(text, errors="coerce")


def cleanSampleName(name: str) -> str:
    """Strip folders and common pipeline suffixes from a sample name (BAM paths in featureCounts headers and similar).

    Args:
        name: Raw sample name.

    Returns:
        str: Cleaned name.
    """
    text = str(name).replace("\\", "/").rstrip("/").split("/")[-1]
    previous = None
    while previous != text:
        previous = text
        text = SAMPLE_SUFFIXES.sub("", text)
    return text


def resolveSampleNames(names: list[str], sheet: pd.DataFrame, what: str) -> dict[str, str]:
    """Map names found in an input to sample-sheet IDs: exact ID, then ALIAS, then the cleaned name.

    Args:
        names: Names in the input (matrix columns, table rows).
        sheet: Sample sheet indexed by ID (ALIAS holds ';'-separated alternative names).
        what: Input description for messages.

    Returns:
        dict[str, str]: Input name -> sheet ID for every name that matched.

    Raises:
        QCInputError: When two input names map to the same sample.
    """
    alias = {}
    for sid, value in sheet["ALIAS"].items() if "ALIAS" in sheet.columns else []:
        for a in str(value).split(";"):
            if a.strip():
                alias[a.strip()] = sid
    ids = set(sheet.index)
    out: dict[str, str] = {}
    for n in names:
        key = str(n)
        if key in ids:
            out[key] = key
        elif key in alias:
            out[key] = alias[key]
        else:
            c = cleanSampleName(key)
            if c in ids:
                out[key] = c
            elif c in alias:
                out[key] = alias[c]
    seen: dict[str, str] = {}
    for n, sid in out.items():
        if sid in seen:
            raise QCInputError(f"{what}: names {seen[sid]!r} and {n!r} both map to sample {sid}; add ALIAS values or rename columns")
        seen[sid] = n
    return out


# ---------------------------------------------------------- metric tables ----

def findSampleColumn(table: pd.DataFrame, synonyms: dict, sheet: pd.DataFrame, source: str) -> str:
    """Pick the column holding sample names (a known header, else the first column if its values match the sheet).

    Args:
        table: Metrics table.
        synonyms: Synonym table.
        sheet: Sample sheet.
        source: File label for messages.

    Returns:
        str: Column name.

    Raises:
        QCInputError: When no sample column can be identified.
    """
    norm = {normalizeHeader(c): c for c in table.columns}
    for key in synonyms["sample_norm"]:
        if key in norm:
            return norm[key]
    first = table.columns[0]
    if resolveSampleNames(list(table[first]), sheet, source):
        return first
    raise QCInputError(f"{source}: no sample column (accepted headers: {', '.join(synonyms['sampleColumns'])}) and the first "
                       f"column's values match no sample-sheet ID")


def mapMetricsTable(table: pd.DataFrame, source: str, synonyms: dict, renames: list[dict], sheet: pd.DataFrame,
                    notes: list[str], sample_col: str | None = None) -> tuple[pd.DataFrame, dict[str, str]]:
    """Map one per-sample metrics table to canonical metric columns indexed by sample-sheet ID.

    Args:
        table: Raw table (strings).
        source: Label of the table (file name) for logs and provenance.
        synonyms: Synonym table from ``loadSynonyms``.
        renames: Records from ``loadColumnRenames``; applied before the synonyms.
        sheet: Sample sheet indexed by ID.
        notes: Report notes (appended).
        sample_col: Sample column when known.

    Returns:
        tuple: (canonical metrics indexed by ID, canonical -> 'source:column' description).

    Raises:
        QCInputError: When rows match no sample or percentages fall outside 0-100 after scaling.
    """
    sample_col = sample_col or findSampleColumn(table, synonyms, sheet, source)
    names = resolveSampleNames(list(table[sample_col].astype(str)), sheet, source)
    if not names:
        raise QCInputError(f"{source}: none of its sample names ({', '.join(map(str, table[sample_col].head(5)))} ...) match the "
                           f"sample sheet IDs ({', '.join(list(sheet.index)[:5])} ...); add ALIAS values to the sheet")
    rows = table[table[sample_col].astype(str).isin(names)].copy()
    rows.index = [names[str(n)] for n in rows[sample_col].astype(str)]
    unmatched = sorted(set(table[sample_col].astype(str)) - set(names))
    if unmatched:
        LOG.info("%s: %d row(s) not in the sample sheet ignored (%s%s)", source, len(unmatched), ", ".join(unmatched[:6]),
                 " ..." if len(unmatched) > 6 else "")
    by_norm: dict[str, str] = {}
    general_stats = False
    for col in table.columns:
        if col == sample_col:
            continue
        key, prefixed = normalizeMetricName(col)
        general_stats = general_stats or prefixed
        by_norm.setdefault(key, col)
    out = pd.DataFrame(index=sheet.index)
    sources: dict[str, str] = {}
    used: set[str] = set()
    for r in renames:
        if not fnmatch(Path(source).name, r["file"]):
            continue
        col = r["source"] if r["source"] in table.columns else by_norm.get(normalizeHeader(r["source"]))
        if col is None:
            continue
        if synonyms["canonical"][r["canonical"]]["unit"] == "label":
            values = rows[col].astype(str).str.strip().str.lower()
        else:
            values = toNumber(rows[col]) * r["scale"]
        out[r["canonical"]] = values.reindex(out.index)
        sources[r["canonical"]] = f"{source}:{col} (column_renames.tsv, x{r['scale']:g})"
        used.add(col)
    for canonical, spec in synonyms["canonical"].items():
        if canonical in sources:
            continue
        for syn in spec["synonyms"]:
            if "norm" in syn:
                col = by_norm.get(syn["norm"])
                if col is None:
                    continue
                if spec["unit"] == "label":
                    values = rows[col].astype(str).str.strip().str.lower().replace({"": np.nan})
                    label = f"{source}:{col}"
                else:
                    values = toNumber(rows[col])
                    if values.notna().sum() == 0:
                        continue
                    label = f"{source}:{col}"
                    if syn.get("scale") == "fraction":
                        if general_stats:
                            note(notes, f"{source}: {col} skipped for {canonical}: MultiQC general statistics do not state whether "
                                 "it is a fraction or a percentage; use the tool's own multiqc_*.txt table or column_renames.tsv.",
                                 logging.INFO)
                            continue
                        if values.max() <= 1.0:
                            values = values * 100.0
                            label += " (fraction x100)"
                        else:
                            note(notes, f"{source}: {col} has values above 1, read as percentages (not rescaled).", logging.WARNING)
                used.add(col)
            else:
                cols = [by_norm.get(n) for n in syn["norm_sum"]]
                if any(c is None for c in cols):
                    continue
                values = sum(toNumber(rows[c]) for c in cols)
                if values.notna().sum() == 0:
                    continue
                label = f"{source}:{'+'.join(cols)}"
                used.update(cols)
            out[canonical] = values.reindex(out.index)
            sources[canonical] = label
            break
    for canonical, spec in synonyms["canonical"].items():
        if spec["unit"] != "percent" or canonical not in out.columns:
            continue
        v = pd.to_numeric(out[canonical], errors="coerce")
        bad = v[(v < -0.01) | (v > 100.5)]
        if len(bad):
            raise QCInputError(f"{sources[canonical]} mapped to {canonical} has values outside 0-100 (e.g. {bad.iloc[0]:g} for "
                               f"{bad.index[0]}); fix the unit with a scale in column_renames.tsv")
        if canonical in ("mapped_pct", "unique_mapped_pct") and v.notna().any() and v.max() <= 1.0:
            note(notes, f"{sources[canonical]}: every value is <= 1; if these are fractions, add scale=fraction in "
                 "column_renames.tsv (otherwise they are read as < 1% aligned).", logging.WARNING)
    ignored = [c for c in table.columns if c != sample_col and c not in used]
    if ignored:
        LOG.info("%s: columns not mapped to a canonical metric: %s%s", source, ", ".join(map(str, ignored[:15])),
                 " ..." if len(ignored) > 15 else "")
    return out, sources


def mergeMetricFrames(frames: list[tuple[pd.DataFrame, dict[str, str]]], index: pd.Index) -> tuple[pd.DataFrame, dict[str, str]]:
    """Merge canonical metric tables; per sample and metric the first source with a value wins.

    Args:
        frames: (table, sources) pairs in priority order.
        index: Sample IDs.

    Returns:
        tuple: (merged table, canonical -> '; '-joined sources that contributed).
    """
    merged = pd.DataFrame(index=index)
    contributed: dict[str, list[str]] = {}
    for table, sources in frames:
        for col in table.columns:
            new = table[col].reindex(index)
            if col not in merged.columns:
                merged[col] = new
                if new.notna().any():
                    contributed.setdefault(col, []).append(sources.get(col, "?"))
                continue
            fill = merged[col].isna() & new.notna()
            if fill.any():
                merged[col] = merged[col].astype(object).where(~fill, new)
                contributed.setdefault(col, []).append(sources.get(col, "?"))
    return merged, {k: "; ".join(dict.fromkeys(v)) for k, v in contributed.items()}


def parseStarLog(path: Path) -> dict[str, str]:
    """Key/value pairs of a STAR ``Log.final.out`` (keys normalised, values as text).

    Args:
        path: Log file.

    Returns:
        dict[str, str]: Normalised key -> value.

    Raises:
        QCInputError: When the file has no 'Uniquely mapped reads' line.
    """
    out = {}
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        if "|" in line:
            k, v = line.split("|", 1)
            out[normalizeHeader(k)] = v.strip()
    if "uniquely_mapped_reads_number" not in out:
        raise QCInputError(f"not a STAR Log.final.out (no 'Uniquely mapped reads number' line): {path}")
    return out


def parseSalmonDir(path: Path) -> dict[str, float]:
    """Mapping and strand metrics of a Salmon quantification folder (aux_info/meta_info.json, lib_format_counts.json).

    Args:
        path: Salmon output folder.

    Returns:
        dict[str, float]: num_processed, num_mapped, percent_mapped and forward/reverse percentages when present.
    """
    path = Path(path)
    out: dict[str, float] = {}
    meta = path / "aux_info" / "meta_info.json"
    if meta.is_file():
        info = json.loads(meta.read_text(encoding="utf-8"))
        for k in ("num_processed", "num_mapped", "percent_mapped"):
            if k in info:
                out[k] = float(info[k])
    lib = path / "lib_format_counts.json"
    if lib.is_file():
        counts = json.loads(lib.read_text(encoding="utf-8"))
        fmt = {k: float(v) for k, v in counts.items() if re.fullmatch(r"[IMO]?S[FR]|[IMO]?U", k) and isinstance(v, (int, float))}
        total = sum(fmt.values())
        if total > 0:
            out["forward_stranded_pct"] = sum(v for k, v in fmt.items() if k.endswith("SF")) / total * 100
            out["reverse_stranded_pct"] = sum(v for k, v in fmt.items() if k.endswith("SR")) / total * 100
    return out


# ------------------------------------------------------- expression matrix ----

def detectMatrixType(values: pd.DataFrame, path_hint: str, requested: str, notes: list[str]) -> str:
    """Decide whether a matrix holds counts, CPM or TPM (FPKM/RPKM are converted to TPM by the caller).

    Args:
        values: Numeric genes x samples matrix.
        path_hint: File name (``tpm``/``cpm``/``fpkm`` in the name is used as a hint).
        requested: ``auto`` or an explicit type.
        notes: Report notes.

    Returns:
        str: ``counts``, ``cpm``, ``tpm`` or ``fpkm``.

    Raises:
        QCInputError: For negative or log-transformed values.
    """
    v = values.to_numpy(dtype=float)
    if np.isnan(v).any():
        raise QCInputError(f"{path_hint}: matrix has missing values; fill absent genes with 0 or remove them")
    if (v < 0).any():
        raise QCInputError(f"{path_hint}: matrix has negative values (log-transformed or batch-corrected?); supply raw counts or TPM")
    if requested != "auto":
        note(notes, f"Matrix type set by --matrixType: {requested}.")
        return requested
    name = Path(path_hint).name.lower()
    sums = v.sum(axis=0)
    integer_share = float(np.mean(np.isclose(v[v > 0], np.round(v[v > 0])))) if (v > 0).any() else 1.0
    if v.max() < 30 and integer_share < 0.5 and np.median(sums) < 1e5:
        raise QCInputError(f"{path_hint}: values look log-transformed (max {v.max():.1f}); supply raw counts or TPM")
    if "fpkm" in name or "rpkm" in name:
        return "fpkm"
    if integer_share > 0.999:
        return "counts"
    if "cpm" in name:
        return "cpm"
    if "tpm" in name:
        return "tpm"
    if np.all(np.abs(sums - 1e6) < 2e4):
        note(notes, f"{name}: every column sums to 1e6, read as TPM (pass --matrixType cpm if these are CPM values).", logging.WARNING)
        return "tpm"
    note(notes, f"{name}: non-integer values with varying column sums, read as estimated counts "
         f"({integer_share:.0%} of non-zero values are integers).")
    return "counts"


def pickColumn(norm: dict[str, str], candidates: list[str]) -> str | None:
    """First raw column whose normalised name is in ``candidates``.

    Args:
        norm: normalised -> raw column name.
        candidates: Accepted normalised names in priority order.

    Returns:
        str | None: Raw column name.
    """
    return next((norm[c] for c in candidates if c in norm), None)


def readExpressionMatrix(path: Path, requested: str, sheet: pd.DataFrame, notes: list[str]) -> MatrixResult:
    """Read a gene x sample matrix (featureCounts, nf-core merged tables, RSEM/CAB tables, any TSV/CSV).

    Args:
        path: Matrix file.
        requested: ``auto``, ``counts``, ``cpm``, ``tpm`` or ``fpkm``.
        sheet: Sample sheet (sample columns are renamed to sheet IDs where they match).
        notes: Report notes.

    Returns:
        MatrixResult: Values (genes x samples), symbols, biotypes and type.

    Raises:
        QCInputError: On unreadable, non-numeric or ambiguous tables.
    """
    path = Path(path)
    if not path.is_file():
        raise QCInputError(f"matrix not found: {path}")
    with open(path, encoding="utf-8") as fh:
        lines = [ln for ln in fh if ln.strip()]
    comments = [ln for ln in lines if ln.startswith("#")]
    body = [ln for ln in lines if not ln.startswith("#")]
    if not body:
        raise QCInputError(f"{path.name}: empty matrix")
    sep = "," if path.suffix.lower() == ".csv" or ("\t" not in body[0] and "," in body[0]) else "\t"
    from io import StringIO
    table = pd.read_csv(StringIO("".join(body)), sep=sep, dtype=str)
    featurecounts = any("featureCounts" in c for c in comments) or {"Geneid", "Chr", "Start", "End", "Strand", "Length"} <= set(table.columns)
    norm = {}
    for c in table.columns:
        norm.setdefault(normalizeHeader(c), c)
    id_col = pickColumn(norm, ID_COLUMNS) or table.columns[0]
    sym_col = pickColumn(norm, SYMBOL_COLUMNS)
    bio_col = pickColumn(norm, BIOTYPE_COLUMNS)
    drop = {id_col, sym_col, bio_col} | {c for c in table.columns if normalizeHeader(c) in ANNOTATION_COLUMNS}
    sample_cols = [c for c in table.columns if c not in drop]
    if not sample_cols:
        raise QCInputError(f"{path.name}: no sample columns after the gene annotation columns")
    numeric = table[sample_cols].apply(lambda s: pd.to_numeric(s, errors="coerce"))
    bad = [c for c in sample_cols if numeric[c].isna().mean() > 0.5]
    if bad:
        raise QCInputError(f"{path.name}: non-numeric column(s) {bad[:5]} are neither sample columns nor a known annotation "
                           f"column; remove them or rename the gene id/symbol columns (accepted: {', '.join(ID_COLUMNS[:4])}, "
                           f"{', '.join(SYMBOL_COLUMNS[:3])}, {', '.join(BIOTYPE_COLUMNS[:2])})")
    numeric = numeric.fillna(0.0)
    numeric.index = table[id_col].astype(str)
    if numeric.index.duplicated().any():
        n = int(numeric.index.duplicated().sum())
        note(notes, f"{path.name}: {n} duplicated gene id(s) summed.", logging.WARNING)
    symbols = pd.Series(table[sym_col].astype(str).values if sym_col else table[id_col].astype(str).values, index=numeric.index)
    biotypes = pd.Series(table[bio_col].astype(str).values, index=numeric.index) if bio_col else None
    if numeric.index.duplicated().any():
        symbols = symbols[~symbols.index.duplicated()]
        biotypes = biotypes[~biotypes.index.duplicated()] if biotypes is not None else None
        numeric = numeric.groupby(level=0, sort=False).sum()
    names = resolveSampleNames(sample_cols, sheet, path.name)
    numeric = numeric.rename(columns=names)
    mtype = detectMatrixType(numeric, path.name, requested, notes)
    if mtype == "fpkm":
        numeric = numeric / numeric.sum() * 1e6
        note(notes, f"{path.name}: FPKM/RPKM rescaled to TPM (column sums 1e6).")
        mtype = "tpm"
    kind = "featureCounts" if featurecounts else "matrix"
    note(notes, f"Expression matrix {path.name} ({kind}): {numeric.shape[0]} genes x {numeric.shape[1]} samples, type {mtype}, "
         f"gene id column {id_col!r}, symbol column {sym_col or 'none (gene ids used)'}, biotype column {bio_col or 'none'}.")
    return MatrixResult(numeric, symbols, biotypes, mtype, str(path))


def loadTx2Gene(path: Path | None) -> tuple[pd.Series, pd.Series | None] | None:
    """Read a transcript-to-gene table (two or three columns: transcript, gene[, symbol]; header optional).

    Args:
        path: TSV/CSV file or None.

    Returns:
        tuple | None: (transcript -> gene, gene -> symbol or None).
    """
    if path is None:
        return None
    table = pd.read_csv(path, sep=None, engine="python", header=None, dtype=str)
    if table.shape[1] < 2:
        raise QCInputError(f"{Path(path).name}: tx2gene needs at least two columns (transcript, gene)")
    first = normalizeHeader(table.iloc[0, 0])
    if first in ("transcript_id", "tx", "transcript", "target_id", "tx_id", "txname", "name"):
        table = table.iloc[1:]
    tx = pd.Series(table.iloc[:, 1].values, index=table.iloc[:, 0].values)
    sym = None
    if table.shape[1] >= 3:
        sym = pd.Series(table.iloc[:, 2].values, index=table.iloc[:, 1].values)
        sym = sym[~sym.index.duplicated()]
    return tx, sym


def readQuantFile(path: Path, tx2gene: tuple | None) -> tuple[pd.Series, pd.Series | None, str]:
    """Gene-level counts of one sample from a per-sample quantification file or folder.

    Supports Salmon (quant.genes.sf, or quant.sf with tx2gene), kallisto abundance.tsv (with tx2gene), RSEM
    ``*.genes.results`` and ``*.isoforms.results``, HTSeq-count (two columns, ``__`` rows dropped), single-sample
    featureCounts and STAR ``ReadsPerGene.out.tab`` (column chosen by the caller).

    Args:
        path: File or folder.
        tx2gene: Result of ``loadTx2Gene`` or None.

    Returns:
        tuple: (counts by gene, symbols by gene or None, description of the format).

    Raises:
        QCInputError: For transcript-level input without tx2gene or an unknown format.
    """
    path = Path(path)
    if path.is_dir():
        for name in ("quant.genes.sf", "quant.sf", "abundance.tsv"):
            if (path / name).is_file():
                return readQuantFile(path / name, tx2gene)
        hits = sorted(path.glob("*.genes.results")) or sorted(path.glob("*ReadsPerGene.out.tab"))
        if hits:
            return readQuantFile(hits[0], tx2gene)
        raise QCInputError(f"{path}: no quant.genes.sf, quant.sf, abundance.tsv, *.genes.results or ReadsPerGene.out.tab inside")
    name = path.name
    with open(path, encoding="utf-8") as fh:
        head = [next(fh, "") for _ in range(3)]
    if name.endswith("ReadsPerGene.out.tab"):
        raise QCInputError(f"{name}: STAR ReadsPerGene files need the strand column; build a count matrix (column 2 unstranded, "
                           "3 forward, 4 reverse) and pass it with --matrix")
    if head[0].startswith("#") or head[0].startswith("Geneid"):
        table = pd.read_csv(path, sep="\t", comment="#", dtype=str)
        return pd.to_numeric(table.iloc[:, -1]).set_axis(table["Geneid"].astype(str)), None, "featureCounts (single sample)"
    first = head[0].rstrip("\n").split("\t")
    if len(first) == 2 and re.fullmatch(r"[0-9.eE+-]+", first[1].strip()):
        table = pd.read_csv(path, sep="\t", header=None, dtype=str)
        table = table[~table[0].str.startswith("__")]
        return pd.to_numeric(table[1]).set_axis(table[0].astype(str)), None, "HTSeq-count"
    table = pd.read_csv(path, sep="\t", dtype=str)
    cols = set(table.columns)
    if {"gene_id", "expected_count"} <= cols and "transcript_id" not in cols:
        return pd.to_numeric(table["expected_count"]).set_axis(table["gene_id"].astype(str)), None, "RSEM genes.results"
    if {"gene_id", "expected_count", "transcript_id"} <= cols:
        s = pd.to_numeric(table["expected_count"]).groupby(table["gene_id"].astype(str)).sum()
        return s, None, "RSEM isoforms.results summed by gene"
    if {"gene_id", "transcript_id(s)", "expected_count"} <= cols:
        return pd.to_numeric(table["expected_count"]).set_axis(table["gene_id"].astype(str)), None, "RSEM genes.results"
    if {"Name", "NumReads"} <= cols or {"target_id", "est_counts"} <= cols:
        idc, valc = ("Name", "NumReads") if "NumReads" in cols else ("target_id", "est_counts")
        values = pd.to_numeric(table[valc]).set_axis(table[idc].astype(str))
        tool = "Salmon" if valc == "NumReads" else "kallisto"
        if name == "quant.genes.sf":
            return values, None, "Salmon quant.genes.sf"
        if tx2gene is None:
            raise QCInputError(f"{path}: {tool} {name} is transcript-level; pass --tx2gene <transcript-to-gene TSV> or use gene-level "
                               "output (Salmon quant.genes.sf, or the pipeline's merged gene matrix with --matrix)")
        tx, sym = tx2gene
        genes = tx.reindex(values.index)
        missing = int(genes.isna().sum())
        if missing > 0.1 * len(values):
            raise QCInputError(f"{path}: {missing} of {len(values)} transcripts are absent from tx2gene; wrong annotation?")
        return values[genes.notna()].groupby(genes[genes.notna()].values).sum(), sym, f"{tool} {name} summed by gene (tx2gene)"
    raise QCInputError(f"{path}: unknown quantification format (columns {list(table.columns)[:6]}); build a gene x sample matrix "
                       "and pass it with --matrix")


def mergeQuantFiles(paths: dict[str, str], tx2gene: tuple | None, requested: str, notes: list[str]) -> MatrixResult:
    """Merge per-sample quantification files (sample sheet QUANT column) into one gene x sample count matrix.

    Args:
        paths: Sample ID -> file or folder.
        tx2gene: Result of ``loadTx2Gene`` or None.
        requested: Matrix type override (``auto`` keeps counts).
        notes: Report notes.

    Returns:
        MatrixResult: Merged counts (genes absent from a sample are 0).
    """
    series, kinds, symbols = {}, set(), None
    for sid, p in paths.items():
        values, sym, kind = readQuantFile(Path(p), tx2gene)
        series[sid] = values.groupby(level=0).sum()
        kinds.add(kind)
        symbols = sym if sym is not None else symbols
    gene_sets = [set(s.index) for s in series.values()]
    union = set().union(*gene_sets)
    if any(len(g) < 0.9 * len(union) for g in gene_sets):
        note(notes, "Per-sample quantification files cover different gene sets (more than 10% differ); absent genes set to 0. "
             "Check that every sample used the same annotation.", logging.WARNING)
    matrix = pd.DataFrame(series).fillna(0.0)
    mtype = "counts" if requested == "auto" else requested
    sym = symbols.reindex(matrix.index).fillna(pd.Series(matrix.index, index=matrix.index)) if symbols is not None \
        else pd.Series(matrix.index, index=matrix.index)
    note(notes, f"Merged {len(paths)} per-sample quantification files ({'; '.join(sorted(kinds))}): {matrix.shape[0]} genes, type {mtype}.")
    return MatrixResult(matrix, sym.astype(str), None, mtype, "per-sample QUANT files")


# ----------------------------------------------------------------- layouts ----

def walkFiles(root: Path, max_depth: int = 5) -> list[Path]:
    """Files under ``root`` up to ``max_depth`` levels, skipping Nextflow work folders and hidden folders.

    Args:
        root: Folder.
        max_depth: Deepest level.

    Returns:
        list[Path]: Files in sorted order.
    """
    out = []
    root = Path(root)
    for current, dirs, files in os.walk(root):
        depth = len(Path(current).relative_to(root).parts)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") and depth < max_depth)
        out.extend(Path(current) / f for f in sorted(files))
    return out


def detectLayout(input_dir: Path) -> dict:
    """Identify the layout of a results folder and the files to use.

    Args:
        input_dir: Folder.

    Returns:
        dict: ``layout`` ('cab', 'nfcore' or 'unknown') plus ``report``, ``matrix``, ``metrics`` and ``rseqc_dir`` entries.
    """
    root = Path(input_dir)
    if not root.is_dir():
        raise QCInputError(f"input folder not found: {root}")
    reports = sorted(root.glob("*.report"))
    rsem = sorted(root.glob("*_RSEM_gene_count*.txt"))
    if len(reports) == 1 and len(rsem) == 1:
        return {"layout": "cab", "report": reports[0], "matrix": rsem[0], "metrics": [], "rseqc_dir": None}
    files = walkFiles(root)
    matrix = None
    for pattern in NFCORE_MATRICES:
        hits = [f for f in files if fnmatch(f.name, pattern)]
        if hits:
            matrix = hits[0]
            if len(hits) > 1:
                LOG.info("Several %s files; using %s (others: %s)", pattern, hits[0], ", ".join(str(h) for h in hits[1:4]))
            break
    mqc_dirs = sorted({f.parent for f in files if f.parent.name == "multiqc_data"})
    if matrix is not None:
        aligner = matrix.parent.name
        preferred = [d for d in mqc_dirs if aligner in d.parts]
        mqc_dirs = preferred or mqc_dirs
    metrics = []
    if mqc_dirs:
        for pattern in MULTIQC_TABLES:
            metrics += sorted(f for f in mqc_dirs[0].iterdir() if fnmatch(f.name, pattern))
    rseqc = None
    if matrix is not None and (matrix.parent / "rseqc").is_dir():
        rseqc = matrix.parent / "rseqc"
    if matrix is not None or metrics:
        return {"layout": "nfcore", "report": None, "matrix": matrix, "metrics": metrics, "rseqc_dir": rseqc}
    candidates = [f for f in files if re.search(r"(count|tpm|abundance|quant|genes\.results|multiqc_general_stats)", f.name, re.I)][:12]
    return {"layout": "unknown", "report": None, "matrix": None, "metrics": [], "rseqc_dir": None, "candidates": candidates}


def deriveMissingMetrics(metrics: pd.DataFrame, sources: dict[str, str], notes: list[str]) -> None:
    """Fill clearly derivable metrics and say so (never with a passing default).

    The alignment rate falls back to the uniquely mapped percentage (a lower bound: it can only make a sample look worse).

    Args:
        metrics: Canonical metrics (modified in place).
        sources: Metric sources (modified in place).
        notes: Report notes.
    """
    if "unique_mapped_pct" in metrics.columns:
        need = metrics.get("mapped_pct", pd.Series(NAN, index=metrics.index)).isna() & metrics["unique_mapped_pct"].notna()
        if need.any():
            if "mapped_pct" not in metrics.columns:
                metrics["mapped_pct"] = NAN
            metrics.loc[need, "mapped_pct"] = metrics.loc[need, "unique_mapped_pct"]
            sources["mapped_pct"] = (sources.get("mapped_pct", "") + "; " if "mapped_pct" in sources else "") + \
                "uniquely mapped % only (lower bound)"
            note(notes, f"Alignment rate taken from the uniquely mapped percentage for {int(need.sum())} sample(s): a lower bound "
                 "that ignores multi-mapped reads.", logging.WARNING)


def loadInputs(sheet: pd.DataFrame, sheet_path: Path, srm_dir: Path | None = None, input_dir: Path | None = None,
               matrix: Path | None = None, metrics_files: list[Path] | None = None, column_renames: Path | None = None,
               matrix_type: str = "auto", tx2gene: Path | None = None, rseqc_dir: Path | None = None,
               cab_criteria: str = "auto", synonyms_path: Path | None = None) -> ExpressionInputs:
    """Detect the layout, read every input and return the pipeline-independent representation.

    Priority when sources overlap: explicit flags (``--matrix``, ``--metrics`` in the given order) over metric columns typed
    into the sample sheet, over per-sample files listed in the sheet, over files discovered in ``--inputDir``.

    Args:
        sheet: Sample sheet from ``load_sample_sheet`` (indexed by ID).
        sheet_path: Its path (provenance).
        srm_dir: CAB Automapper folder (legacy flag; forces the CAB layout).
        input_dir: Any results folder; the layout is auto-detected.
        matrix: Count/TPM matrix file.
        metrics_files: Per-sample metric tables.
        column_renames: ``column_renames.tsv``.
        matrix_type: ``auto``, ``counts``, ``cpm``, ``tpm`` or ``fpkm``.
        tx2gene: Transcript-to-gene table for transcript-level quantification files.
        rseqc_dir: Folder with RSeQC outputs.
        cab_criteria: ``auto`` (on for the CAB layout), ``on`` or ``off``.
        synonyms_path: Alternative synonym table.

    Returns:
        ExpressionInputs: Matrix, metrics, provenance and notes.

    Raises:
        QCInputError: When no expression matrix can be found or inputs disagree.
    """
    notes: list[str] = []
    synonyms = loadSynonyms(synonyms_path)
    renames = loadColumnRenames(column_renames, synonyms)
    files: list[tuple[str, Path]] = [("sample sheet", Path(sheet_path))]
    if column_renames:
        files.append(("column renames", Path(column_renames)))
    detected = {"layout": "manifest", "report": None, "matrix": None, "metrics": [], "rseqc_dir": None}
    if srm_dir is not None:
        detected = detectLayout(srm_dir)
        if detected["layout"] != "cab":
            raise QCInputError("expected exactly one *.report and one *_RSEM_gene_count*.txt in --srmDir "
                               f"({srm_dir}); for other pipelines use --inputDir, --matrix or --metrics")
    elif input_dir is not None:
        detected = detectLayout(input_dir)
        if detected["layout"] == "unknown" and matrix is None and "QUANT" not in sheet.columns:
            cands = "\n  ".join(str(c) for c in detected.get("candidates", [])) or "(none)"
            raise QCInputError(f"could not recognise the layout of {input_dir} (neither a CAB Automapper folder nor nf-core/rnaseq "
                               f"results). Candidate files:\n  {cands}\nBuild a sample sheet with QUANT paths or pass --matrix and "
                               "--metrics explicitly (see references/input-contract.md).")
    layout = detected["layout"]
    if layout == "unknown":
        layout = "manifest"
    note(notes, f"Detected input layout: {layout}" + (f" ({input_dir or srm_dir})" if (input_dir or srm_dir) else "") + ".")

    # expression matrix
    if matrix is not None:
        mres = readExpressionMatrix(matrix, matrix_type, sheet, notes)
        files.append(("expression matrix", Path(matrix)))
    elif "QUANT" in sheet.columns and (sheet["QUANT"] != "").any():
        missing = list(sheet.index[sheet["QUANT"] == ""])
        if missing:
            raise QCInputError(f"QUANT path missing for {missing}; give every sample a quantification file or use --matrix")
        mres = mergeQuantFiles(dict(sheet["QUANT"]), loadTx2Gene(tx2gene), matrix_type, notes)
        files += [(f"quant {s}", Path(p)) for s, p in sheet["QUANT"].items()]
    elif detected.get("matrix") is not None:
        mres = readExpressionMatrix(detected["matrix"], matrix_type, sheet, notes)
        files.append(("expression matrix", Path(detected["matrix"])))
    else:
        raise QCInputError("no expression matrix: pass --matrix, add QUANT paths to the sample sheet, or point --inputDir at a "
                           "CAB Automapper or nf-core/rnaseq results folder")
    counts = mres.values

    # metric tables, highest priority first
    frames: list[tuple[pd.DataFrame, dict[str, str]]] = []
    for f in metrics_files or []:
        frames.append(mapMetricsTable(readDelimited(f), Path(f).name, synonyms, renames, sheet, notes))
        files.append(("metrics table", Path(f)))
    metric_cols = [c for c in sheet.attrs.get("metric_columns", []) if c in sheet.columns]
    if metric_cols:
        table = sheet[metric_cols].astype(str).copy()
        table.insert(0, "__sample__", list(sheet.index))
        table = table.reset_index(drop=True)
        mapped, src = mapMetricsTable(table, "sample sheet", synonyms, renames, sheet, notes, sample_col="__sample__")
        if src:
            frames.append((mapped, src))
    per_sample: dict[str, dict] = {}
    if "STAR_LOG" in sheet.columns:
        for s, p in sheet["STAR_LOG"].items():
            if p:
                per_sample.setdefault(s, {}).update(parseStarLog(Path(p)))
    salmon_dirs = {}
    if "SALMON_DIR" in sheet.columns:
        salmon_dirs.update({s: p for s, p in sheet["SALMON_DIR"].items() if p})
    if "QUANT" in sheet.columns:
        for s, p in sheet["QUANT"].items():
            d = Path(p) if p and Path(p).is_dir() else (Path(p).parent if p else None)
            if d is not None and (d / "aux_info" / "meta_info.json").is_file():
                salmon_dirs.setdefault(s, str(d))
    for s, d in salmon_dirs.items():
        per_sample.setdefault(s, {}).update({k: str(v) for k, v in parseSalmonDir(Path(d)).items()})
    if per_sample:
        table = pd.DataFrame.from_dict(per_sample, orient="index")
        table.insert(0, "__sample__", table.index)
        frames.append(mapMetricsTable(table.reset_index(drop=True), "per-sample STAR/Salmon logs", synonyms, renames, sheet, notes,
                                      sample_col="__sample__"))
    if layout == "cab":
        rep = parse_automapper_report(detected["report"])
        files.append(("CAB Automapper report", Path(detected["report"])))
        table = rep.reset_index().astype(str)
        frames.append(mapMetricsTable(table, Path(detected["report"]).name, synonyms, renames, sheet, notes, sample_col="SAMPLE"))
        rep_names, cnt_names = set(rep.index), set(counts.columns)
        if rep_names != cnt_names:
            raise QCInputError("report and RSEM samples differ: "
                               f"report-only={sorted(rep_names - cnt_names)} rsem-only={sorted(cnt_names - rep_names)}")
    for f in detected.get("metrics", []):
        try:
            frames.append(mapMetricsTable(readDelimited(f), f.name, synonyms, renames, sheet, notes))
            files.append(("metrics table (discovered)", f))
        except QCInputError as exc:
            note(notes, f"Skipped discovered table {f.name}: {exc}", logging.WARNING)
    metrics, sources = mergeMetricFrames(frames, sheet.index)
    deriveMissingMetrics(metrics, sources, notes)
    for c in ("report_status", "strandedness_observed"):
        if c in metrics.columns:
            metrics[c] = metrics[c].astype(object).where(metrics[c].notna(), "")

    missing_ids = sorted(set(sheet.index) - set(counts.columns))
    if missing_ids:
        raise QCInputError(f"sample sheet IDs not in the expression matrix: {missing_ids}; matrix columns: "
                           f"{list(counts.columns)[:8]} (add ALIAS values or fix IDs)")
    unlisted = sorted(set(counts.columns) - set(sheet.index))

    rdir = rseqc_dir or detected.get("rseqc_dir")
    infer, tin = load_rseqc_dir(rdir, list(sheet.index), sheet)
    if rdir is not None:
        files.append(("RSeQC folder", Path(rdir)))

    use_cab = cab_criteria == "on" or (cab_criteria == "auto" and layout == "cab")
    canonical = list(synonyms["canonical"])
    for c in canonical:
        n = int(metrics[c].replace("", np.nan).notna().sum()) if c in metrics.columns else 0
        LOG.info("Metric %-24s %3d/%d samples  source: %s", c, n, len(sheet), sources.get(c, "-"))
    absent = [c for c in canonical if c not in metrics.columns or metrics[c].replace("", np.nan).isna().all()]
    partial = [c for c in canonical if c in metrics.columns and 0 < metrics[c].replace("", np.nan).notna().sum() < len(sheet)
               and synonyms["canonical"][c]["unit"] != "label"]
    if absent:
        LOG.info("Canonical metrics absent from the inputs (some have fallbacks; see the 'not assessed' finding): %s", ", ".join(absent))
    if partial:
        note(notes, "Metrics present for only some samples: " + ", ".join(partial) + ".", logging.WARNING)
    if mres.matrix_type != "counts":
        note(notes, f"The expression matrix holds {mres.matrix_type.upper()} values: library size, gene detection at a common depth "
             "and the quantified fraction are not assessed" + ("; composition shares are TPM-weighted and not assessed" if
                                                                mres.matrix_type == "tpm" else "") + ".", logging.WARNING)
    note(notes, "CAB Automapper mapping-status criteria (cab_* rules): " + ("applied" if use_cab else "not applied") + ".")
    return ExpressionInputs(layout=layout, counts=counts, symbols=mres.symbols, biotypes=mres.biotypes, matrix_type=mres.matrix_type,
                            metrics=metrics, metric_sources=sources, files=files, notes=notes, infer=infer, tin=tin,
                            unlisted=unlisted, strand_label="Automapper" if layout == "cab" else "pipeline metrics",
                            cab_criteria=use_cab)
