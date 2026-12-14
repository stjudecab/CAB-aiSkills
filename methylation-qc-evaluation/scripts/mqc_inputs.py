#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: mqc_inputs.py
# Description:
# Sample sheet, layout detection, CAB TwistBFX-style delivery readers and the evidence inventory.
#########################################################################
"""Sample sheet, input-layout detection, readers for the CAB TwistBFX-style delivery and the evidence inventory.

Two layouts are supported (see references/input-contract.md):

* ``twistbfx``: auto-detected when the delivery directory holds ``STATS/metadata_summary_table[.extended].tsv``;
* ``manifest``: any other pipeline (nf-core/methylseq with Bismark or bwa-meth, Bismark, MethylDackel, Biscuit, MultiQC,
  Picard, Qualimap, own tables), described by a reviewed manifest and optional metrics tables (``mqc_generic``).

Both end in the same :class:`mqc_generic.Delivery`, so the metrics, rules and report do not depend on the layout. The
evidence inventory lists which QC tests can be sourced from the inputs, which this skill derives from them and which are
missing (with the command that would produce them).
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

import mqc_generic as gen
from mqc_common import PROTOCOLS, SCOPES, QCInputError, is_missing, to_float

REQUIRED_SHEET = ("ID", "GROUP", "PROTOCOL", "SCOPE")


# ----------------------------------------------------------------------------- sample sheet
def load_sample_sheet(path: Path) -> pd.DataFrame:
    """Read and validate a reviewed sample sheet (TSV).

    Args:
        path (Path): TSV with ID, GROUP, PROTOCOL (bs|emseq|taps|5base), SCOPE (wgs|targeted) and optional columns.

    Returns:
        pd.DataFrame: Validated sheet indexed by ID (see validate_sheet).

    Raises:
        QCInputError: When the sheet is a draft or a value is missing or invalid.
    """
    df = pd.read_csv(path, sep="\t", dtype=str, comment="#").fillna("")
    return validate_sheet(df)


def validate_sheet(df: pd.DataFrame) -> pd.DataFrame:
    """Validate sample-sheet columns and fill optional defaults.

    Args:
        df (pd.DataFrame): Sheet with string cells (column names in any case).

    Returns:
        pd.DataFrame: Sheet indexed by ID with upper-case columns, lower-case vocabularies and defaults
        (INCLUDED yes, PAIRED yes, CH_METHYLATION_EXPECTED no, INVERTED no, ROLE sample, NAME = ID).

    Raises:
        QCInputError: When the INFERRED draft column is present, a required column is missing, IDs or NAMEs repeat, or a
            vocabulary value is invalid.
    """
    df = df.copy()
    df.columns = [c.strip().upper() for c in df.columns]
    if "INFERRED" in df.columns:
        raise QCInputError("the sample sheet still has the INFERRED column of a draft: review PROTOCOL, GROUP and SCOPE, then delete the column")
    missing = [c for c in REQUIRED_SHEET if c not in df.columns]
    if missing:
        raise QCInputError(f"sample sheet lacks required column(s): {', '.join(missing)}")
    df = df.apply(lambda s: s.str.strip())
    if df["ID"].duplicated().any():
        raise QCInputError("duplicate ID in the sample sheet")
    for col, allowed in (("PROTOCOL", PROTOCOLS), ("SCOPE", SCOPES)):
        bad = sorted(set(df[col].str.lower()) - set(allowed))
        if bad:
            raise QCInputError(f"invalid {col} value(s) {bad}; allowed: {', '.join(allowed)}")
        df[col] = df[col].str.lower()
    if (df["GROUP"] == "").any():
        raise QCInputError("GROUP is empty for at least one sample")
    for col, default, allowed in (("INCLUDED", "yes", ("yes", "no")), ("PAIRED", "yes", ("yes", "no")),
                                  ("CH_METHYLATION_EXPECTED", "no", ("yes", "no")), ("INVERTED", "no", ("yes", "no"))):
        df[col] = df[col].str.lower() if col in df.columns else default
        df[col] = df[col].replace("", default)
        if (~df[col].isin(allowed)).any():
            raise QCInputError(f"invalid {col} value; allowed: {', '.join(allowed)}")
    df["ROLE"] = df["ROLE"].str.lower().replace("", "sample") if "ROLE" in df.columns else "sample"
    if (~df["ROLE"].isin(("sample", "control_library"))).any():
        raise QCInputError("invalid ROLE value; allowed: sample, control_library")
    if "NAME" not in df.columns:
        df["NAME"] = df["ID"]
    df["NAME"] = df["NAME"].where(df["NAME"] != "", df["ID"])
    if df["NAME"].duplicated().any():
        raise QCInputError("NAME must be unique")
    for col in ("EXPECTED_CPG_MIN", "EXPECTED_CPG_MAX"):
        df[col] = df[col].map(to_float) if col in df.columns else float("nan")
    return df.set_index("ID", drop=False)


def propose_sheet(summary_ids: list[str], out: Path) -> None:
    """Write a DRAFT sample sheet with values inferred from sample names.

    The run refuses it until the user edits it and removes the INFERRED marker column (the skill never accepts an
    inferred protocol or group silently).

    Args:
        summary_ids (list[str]): Sample names of the delivery summary table.
        out (Path): Draft TSV.

    Returns:
        None.
    """
    def guess(sample: str) -> str:
        s = sample.lower()
        for pat, p in ((r"em-?seq|enzymatic", "emseq"), (r"taps", "taps"), (r"5-?base", "5base"),
                       (r"wgbs|bisulf|(^|[-_])bs([-_]|$)|rrbs|bsseq|bs-seq", "bs")):
            if re.search(pat, s):
                return p
        return ""
    rows = []
    for s in summary_ids:
        group = re.sub(r"[-_.]?(rep|replicate|r)\d+$", "", s, flags=re.I)
        group = re.sub(r"(^|-)(GSE|GSM|SRX|SRR)\d+", "", group).strip("-_.") or group
        rows.append({"ID": s, "GROUP": group, "PROTOCOL": guess(s), "SCOPE": "wgs", "INCLUDED": "yes", "PAIRED": "yes",
                     "INFERRED": "REVIEW: PROTOCOL, GROUP and SCOPE are guesses from the sample name; delete this column when confirmed"})
    pd.DataFrame(rows).to_csv(out, sep="\t", index=False)


# ----------------------------------------------------------------------------- delivery tables
def twistbfx_stats_dir(delivery: Path) -> Path | None:
    """STATS directory of a TwistBFX-style delivery, or None when the layout is not TwistBFX.

    Args:
        delivery (Path): Delivery directory.

    Returns:
        Path | None: Directory holding metadata_summary_table[.extended].tsv.
    """
    for cand in (Path(delivery) / "STATS", Path(delivery)):
        if (cand / "metadata_summary_table.tsv").exists() or (cand / "metadata_summary_table.extended.tsv").exists():
            return cand
    return None


def find_stats_dir(delivery: Path) -> Path:
    """STATS directory of a TwistBFX-style delivery.

    Args:
        delivery (Path): Delivery directory.

    Returns:
        Path: Directory holding the summary table.

    Raises:
        QCInputError: When the directory is not a TwistBFX-style delivery (with advice to build a manifest).
    """
    stats = twistbfx_stats_dir(delivery)
    if stats is None:
        raise QCInputError(f"no STATS/metadata_summary_table[.extended].tsv under {delivery}: this is not a CAB TwistBFX-style delivery. "
                           "For any other pipeline pass --manifest (draft one with: mqc.py propose-manifest --deliveryDir <DIR> --out "
                           "<RUN_DIR>/manifest.tsv; see references/input-contract.md)")
    return stats


def summary_path(stats: Path) -> Path:
    """Extended summary table when present (superset), else the lean one.

    Args:
        stats (Path): STATS directory.

    Returns:
        Path: Summary table path.
    """
    ext = stats / "metadata_summary_table.extended.tsv"
    return ext if ext.exists() else stats / "metadata_summary_table.tsv"


def load_summary(stats: Path) -> pd.DataFrame:
    """Read the delivery summary table (extended when present), indexed by sample.

    Args:
        stats (Path): STATS directory.

    Returns:
        pd.DataFrame: String cells indexed by the ``sample`` column.

    Raises:
        QCInputError: When no summary table exists.
    """
    for name in ("metadata_summary_table.extended.tsv", "metadata_summary_table.tsv"):
        p = stats / name
        if p.exists():
            df = pd.read_csv(p, sep="\t", dtype=str)
            df = df.set_index("sample", drop=False)
            return df
    raise QCInputError("summary table not found")


def num(df: pd.DataFrame, sample: str, col: str) -> float:
    """Numeric cell of the summary table, NaN when the column or sample is absent.

    Args:
        df (pd.DataFrame): Summary indexed by sample.
        sample (str): Sample ID.
        col (str): Column name.

    Returns:
        float: Value or NaN.
    """
    if col not in df.columns or sample not in df.index:
        return float("nan")
    return to_float(df.loc[sample, col])


def load_spike_metrics(stats: Path) -> pd.DataFrame | None:
    """TwistBFX ``spikeIn_control_metrics.tsv`` with numeric columns, or None when absent.

    Args:
        stats (Path): STATS directory.

    Returns:
        pd.DataFrame | None: Control rows.
    """
    p = stats / "spikeIn_control_metrics.tsv"
    if not p.exists():
        return None
    df = pd.read_csv(p, sep="\t", dtype=str)
    for c in ("reference_length", "methylated_readouts", "unmethylated_readouts", "total_coverage", "spike_min_cov",
              "observed_methylation_percentage"):
        if c in df.columns:
            df[c] = df[c].map(to_float)
    return df


def parse_mbias_tsv(path: Path) -> pd.DataFrame:
    """M-bias table (MethylDackel/TwistBFX tab form or Bismark M-bias.txt) as strand, read, pos, nM, nU.

    Args:
        path (Path): M-bias file.

    Returns:
        pd.DataFrame: One row per strand, read and position.
    """
    return gen.read_mbias(path)


def parse_mbias_bounds(log: Path) -> dict[str, tuple[int, int, int, int]]:
    """MethylDackel inclusion bounds from an M-bias log (``Parsed inclusion options: --OT a,b,c,d --OB a,b,c,d``).

    Only *applied* (parsed) options count; MethylDackel's "Suggested inclusion options" are not evidence of trimming.

    Args:
        log (Path): Log file.

    Returns:
        dict: strand -> (R1 first included position (1-based, 0 = all), R1 last, R2 first, R2 last (0 = no limit)).
    """
    out: dict[str, tuple[int, int, int, int]] = {}
    if not log.exists():
        return out
    for line in log.read_text().splitlines():
        if line.startswith("Parsed inclusion options"):
            for m in re.finditer(r"--(OT|OB|CTOT|CTOB)\s+(\d+),(\d+),(\d+),(\d+)", line):
                out[m.group(1)] = tuple(int(v) for v in m.groups()[1:])  # type: ignore[assignment]
    return out


def parse_picard_metrics(path: Path, klass_hint: str) -> dict[str, float | str]:
    """First data row of the Picard metrics class whose header line contains ``klass_hint``.

    Args:
        path (Path): Picard metrics file.
        klass_hint (str): Substring of the ``## METRICS CLASS`` line.

    Returns:
        dict: Header -> float (numeric cells) or text.
    """
    if not path.exists():
        return {}
    lines = path.read_text().splitlines()
    for i, ln in enumerate(lines):
        if ln.startswith("## METRICS CLASS") and klass_hint in ln and i + 2 < len(lines):
            head, row = lines[i + 1].split("\t"), lines[i + 2].split("\t")
            return {h: (to_float(v) if not pd.isna(to_float(v)) else v) for h, v in zip(head, row)}
    return {}


def read_bedgraph_cpg(path: Path, chroms: set[str] | None = None, inverted: bool = False) -> pd.DataFrame:
    """Processed CpG table (chrom, start, end, pct, nM, nU; TwistBFX Coverage_bdgProc or MethylDackel bedGraph).

    Args:
        path (Path): Table path.
        chroms (set[str] | None): Keep only these chromosomes.
        inverted (bool): Swap methylated and unmethylated counts.

    Returns:
        pd.DataFrame: chrom, start, nM, nU.
    """
    return gen.read_cpg_table(path, "bedgraph", chroms, inverted)


def load_twistbfx(delivery: Path, samples: list[str], tables: list[Path] | None = None, renames: list[dict] | None = None) -> gen.Delivery:
    """Load a CAB TwistBFX-style delivery into the layout-independent Delivery object.

    Args:
        delivery (Path): Delivery directory (STATS/, METHYLATION/, BAMFILES/).
        samples (list[str]): Sample IDs of the reviewed sheet.
        tables (list[Path] | None): Extra metrics tables (override delivered values; logged).
        renames (list[dict] | None): Column renames for those tables.

    Returns:
        mqc_generic.Delivery: layout ``twistbfx``.

    Raises:
        QCInputError: When the summary table is absent or a sheet sample is missing from it.
    """
    stats = find_stats_dir(delivery)
    summary = load_summary(stats)
    missing = [s for s in samples if s not in summary.index]
    if missing:
        raise QCInputError(f"sample(s) in the sample sheet but not in the delivery summary table: {', '.join(missing)}")
    files = {s: sample_files(delivery, s) for s in samples}
    notes = [f"layout: CAB TwistBFX-style delivery (summary table {summary_path(stats).name})"]
    hashed = [summary_path(stats)]
    sources, mapping = [], []
    if tables:
        merged, sources, mapping, extra = gen.summary_from_sources(samples, {s: {} for s in samples}, tables, renames or [], summary)
        notes += extra
        hashed += [Path(t) for t in tables]
        summary = summary.copy()
        for c in merged.columns:
            if c == "sample":
                continue
            col = merged[c].reindex(summary.index)
            summary[c] = col.where(col.notna() & (col != ""), summary[c] if c in summary.columns else "")
    else:
        for s in samples:
            for c in summary.columns:
                v = to_float(summary.loc[s, c])
                if c != "sample" and not is_missing(v):
                    sources.append({"sample": s, "metric": c, "value": v, "source": f"{summary_path(stats).name}:{c}"})
    return gen.Delivery(root=Path(delivery), layout="twistbfx", summary=summary, files=files, cpg_format={s: "bedgraph" for s in samples},
                        spikes=load_spike_metrics(stats), sources=sources, notes=notes, hashed=hashed, mapping=mapping)


def load_generic(manifest: Path, base: Path | None, tables: list[Path] | None, renames: list[dict] | None) -> tuple[pd.DataFrame, gen.Delivery]:
    """Load the manifest route: reviewed sheet columns, per-sample files, parsed reports and metrics tables.

    Args:
        manifest (Path): Manifest TSV.
        base (Path | None): Base directory for relative paths (``--deliveryDir``).
        tables (list[Path] | None): Metrics tables.
        renames (list[dict] | None): Column renames.

    Returns:
        tuple: (validated sheet, mqc_generic.Delivery with layout ``manifest``).

    Raises:
        QCInputError: For malformed manifests, missing files or out-of-range values.
    """
    raw, files, fmts, notes = gen.load_manifest(manifest, base)
    sheet = validate_sheet(raw)
    samples = list(sheet.index)
    summary, sources, mapping, extra = gen.summary_from_sources(samples, files, list(tables or []), renames or [])
    kinds = sorted({k for s in samples for k, v in files[s].items() if v})
    notes = [f"layout: generic manifest ({Path(manifest).name}; {len(samples)} samples; file kinds: {', '.join(kinds) or 'none'}; "
             f"metrics tables: {', '.join(Path(t).name for t in tables or []) or 'none'})"] + notes + extra
    dl = gen.Delivery(root=Path(base) if base else Path(manifest).resolve().parent, layout="manifest", summary=summary, files=files,
                      cpg_format=fmts, spikes=gen.spikes_from_summary(summary), sources=sources, notes=notes,
                      hashed=[Path(manifest)] + [Path(t) for t in tables or []])
    dl.mapping = mapping
    return sheet, dl


# ----------------------------------------------------------------------------- inventory
def sample_files(delivery: Path, sample: str) -> dict[str, list[Path]]:
    """Per-sample artifacts of a TwistBFX-style delivery, by file kind (every kind of mqc_generic.FILE_KINDS is present).

    Args:
        delivery (Path): Delivery directory.
        sample (str): Sample ID.

    Returns:
        dict: kind -> sorted list of paths (empty when absent).
    """
    delivery = Path(delivery)
    g = lambda pattern: sorted(delivery.glob(pattern.replace("{s}", sample)))  # noqa: E731
    return {k: [] for k in gen.FILE_KINDS} | {
        "bam": g("BAMFILES/{s}*.bam"),
        "cpg_processed": g("METHYLATION/Coverage_bdgProc/{s}*CpG*.bedGraph*") + g("METHYLATION/Coverage_bdgProc_onTarget/{s}*CpG*.bedGraph*"),
        "cpg_raw": g("METHYLATION/Coverage_bdg/{s}_CpG.bedGraph*"),
        "chg": g("METHYLATION/Coverage_bdg/{s}_CHG.bedGraph*"),
        "chh": g("METHYLATION/Coverage_bdg/{s}_CHH.bedGraph*"),
        "spike_bdg": g("METHYLATION/Coverage_spikeIn/{s}*"),
        "mbias": g("STATS/MBias/{s}_mbiasData.tsv"),
        "mbias_log": g("STATS/MBias/{s}_mbias.log"),
        "finalstats": g("STATS/MethExtract/{s}.finalStats.txt"),
        "markdup_stat": g("STATS/MAPPING/{s}.markdup.stat.txt"),
        "picard_insert": g("STATS/PICARD/{s}*insert_size_metrics"),
        "picard_gc": g("STATS/PICARD/{s}*gc_bias.summary_metrics"),
        "picard_align": g("STATS/PICARD/{s}*alignment_summary_metrics"),
        "picard_hs": g("STATS/PICARD/{s}.picard_collecthsmetrics_raw_metrics"),
        "picard_dup": g("STATS/PICARD/{s}*picard_markdup_raw_metrics"),
        "fastqc": g("STATS/FASTQC/RAW/{s}*_fastqc.zip"),
        "trimming": g("STATS/TRIMMING/{s}*trimming_report.txt"),
        "vcf": g("VCF/{s}*biscuit.vcf.gz"),
    }


# test id, title, kind of source, requirement (files kinds all needed), how derived/filled
CATALOG = [
    # id, title, status when sources exist, sources (kinds or 'table:<col>'), missing-fill command (for MISSING)
    ("yield_trim", "Read yield and trimming retention", "AVAILABLE", ["table:number_of_raw_reads"], None),
    ("mapping", "Mapping rate, proper pairs, post-filter retention", "AVAILABLE", ["table:raw_mapping_rate"], None),
    ("duplication", "Duplication rate", "AVAILABLE", ["table:duplication_rate"], None),
    ("depth", "Genome-wide (or on-target) sequencing depth", "AVAILABLE", ["table:sequencing_depth"], None),
    ("chrM", "Mitochondrial read fraction", "AVAILABLE", ["table:mapped_to_chrM_prc"], None),
    ("global_cpg", "Global CpG methylation (nuclear)", "AVAILABLE", ["table:methylation_percentage_CpG_nuclear"], None),
    ("conv_noncpg", "Non-CpG (CHG+CHH) methylation (BS / EM-seq: conversion proxy; TAPS / 5-base: false-positive background)",
     "AVAILABLE", ["table:methylation_percentage_nonCpG"], None),
    ("modc_conversion", "Conversion of modified cytosines on a CpG-methylated control (TAPS / 5-base)", "AVAILABLE", ["modc:"],
     "spike a CpG-methylated control (for example M.SssI-treated lambda or pUC19) and declare it with --controls or "
     "--controlProfile; cannot be derived from non-CpG cytosines"),
    ("controls", "Spike-in / technical control methylation", "AVAILABLE", ["file:controls"],
     "needs spiked controls (lambda, pUC19, ...) in the library and their methylation per sample (pipeline spike-in table or "
     "lambda/pUC19 columns in a metrics table); cannot be derived"),
    ("insert_size", "Fragment (insert) size distribution", "AVAILABLE", ["sample:picard_insert|table:average_insert_size"], None),
    ("gc_bias", "GC bias and AT/GC dropout (Picard)", "AVAILABLE", ["sample:picard_gc"], None),
    ("mbias", "M-bias per read position (retained positions)", "DERIVED", ["sample:mbias"],
     "MethylDackel mbias <ref.fa> <bam> <prefix> --txt > <prefix>_mbias.tsv (or Bismark methylation extractor M-bias.txt)"),
    ("cpg_coverage", "CpG coverage distribution (mean, fraction >=1/5/10/30x)", "DERIVED", ["sample:cpg_processed"],
     "MethylDackel extract --mergeContext <ref.fa> <bam>"),
    ("meth_distribution", "CpG methylation distribution (bimodality, per-chromosome profile)", "DERIVED", ["sample:cpg_processed"],
     "MethylDackel extract --mergeContext <ref.fa> <bam>"),
    ("replicate_concordance", "Replicate concordance (Pearson of methylation at sites with >=10x in both)", "DERIVED",
     ["sample:cpg_processed"], "MethylDackel extract --mergeContext <ref.fa> <bam>"),
    ("target_enrichment", "On-target rate and target coverage (targeted designs only)", "AVAILABLE",
     ["sample:picard_hs|table:on_bait_sequencing_depth|table:mean_target_coverage|table:target_on_rate"],
     "picard CollectHsMetrics I=<bam> O=<out> R=<ref.fa> BAIT_INTERVALS=<bait.interval_list> TARGET_INTERVALS=<target.interval_list>"),
    ("context_conversion", "Separate CHG and CHH conversion", "DERIVED", ["sample:chg+chh"],
     "derived by `evaluate` from per-sample CHG and CHH bedGraphs (MethylDackel extract --CHG --CHH; TwistBFX "
     "METHYLATION/Coverage_bdg/<sample>_CHG|CHH.bedGraph.gz); without them give Bismark splitting reports or CHG and CHH columns "
     "in a metrics table"),
    ("per_read_nonconversion", "Per-read non-conversion (reads with >=3 methylated non-CpG calls)", "MISSING_RUNNABLE", ["sample:bam"],
     "bismark_methylation_extractor / MethylDackel per-read tools over a BAM subsample; fraction of reads failing the Bismark 3-call filter"),
    ("genomic_context", "Methylation at CpG islands, promoters, repeats (expected geography)", "MISSING_NEEDS_INPUT", ["input:annotation_bed"],
     "provide CGI / promoter / repeat BED files for the genome build; deepTools or bedtools intersect on the CpG table"),
    ("identity_snp", "Sample identity / contamination from SNP genotypes", "MISSING_NEEDS_INPUT", ["sample:vcf+input:reference_genotypes"],
     "compare SNP calls (for example Biscuit or Bis-SNP VCFs) against known genotypes (not shipped)"),
    ("fastqc", "Per-base read quality, adapters (FastQC / MultiQC)", "AVAILABLE_NOT_PARSED", ["sample:fastqc"],
     "open the MultiQC / FastQC report of the run; this skill does not parse FastQC output"),
]


def build_inventory(dl: gen.Delivery, samples: list[str], has_controls: bool, derived_ok: dict[str, bool | dict[str, bool]], scope_targeted: bool,
                    modc: dict[str, bool] | None = None) -> pd.DataFrame:
    """One row per (test, sample) saying where the evidence comes from.

    Status: AVAILABLE, DERIVED, DERIVED_FAILED, MISSING_RUNNABLE, MISSING_NEEDS_INPUT, NOT_APPLICABLE or AVAILABLE_NOT_PARSED.

    Args:
        dl (mqc_generic.Delivery): Loaded inputs (any layout).
        samples (list[str]): Sample IDs.
        has_controls (bool): Control (spike-in) values exist.
        derived_ok (dict[str, bool | dict[str, bool]]): test -> derivation succeeded (DERIVED tests only); a dict maps
            sample -> succeeded for per-sample derivations.
        scope_targeted (bool): At least one targeted sample (target_enrichment applies).
        modc (dict[str, bool] | None): TAPS / 5-base sample -> a CpG-methylated control was judged (``modc_conversion``);
            samples not listed are NOT_APPLICABLE.

    Returns:
        pd.DataFrame: Columns test, title, sample, status, fill.
    """
    rows = []
    summary = dl.summary
    for tid, title, base_status, sources, fill in CATALOG:
        for s in samples:
            files = dl.files.get(s, {})
            have = []
            for src in sources:
                ok = False
                for alt in src.split("|"):
                    kind, _, name = alt.partition(":")
                    if kind == "table":
                        ok |= not is_missing(num(summary, s, name))
                    elif kind == "file":
                        ok |= has_controls
                    elif kind == "modc":
                        ok = bool((modc or {}).get(s))
                    elif kind == "sample":
                        ok |= all(files.get(k) for k in name.split("+") if not k.startswith("input"))
                have.append(ok)
            if tid == "modc_conversion":
                status = "NOT_APPLICABLE" if s not in (modc or {}) else ("AVAILABLE" if have[0] else "MISSING_NEEDS_INPUT")
            elif tid == "target_enrichment" and not scope_targeted:
                status = "NOT_APPLICABLE"
            elif tid == "context_conversion" and not is_missing(num(summary, s, "methylation_percentage_CHG")) \
                    and not is_missing(num(summary, s, "methylation_percentage_CHH")):
                status = "AVAILABLE"
            elif tid == "controls" and not have[0]:
                status = "MISSING_NEEDS_INPUT"
            elif all(have):
                status = base_status
                done = derived_ok.get(tid, True)
                if isinstance(done, dict):  # per-sample derivation result (context_conversion)
                    done = done.get(s, True)
                if base_status == "DERIVED" and not done:
                    status = "DERIVED_FAILED"
            else:
                status = "MISSING_NEEDS_INPUT" if base_status == "MISSING_NEEDS_INPUT" else "MISSING_RUNNABLE"
            rows.append({"test": tid, "title": title, "sample": s, "status": status, "fill": fill or ""})
    return pd.DataFrame(rows)
