# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
# Part of the CAB-aiSkills `methylation-benchmark` skill. Released under the
# CreativeCommons BY-NC-SA 4.0 International License.
# File Name: mbench_ingest.py
"""Adapters that read one arm's delivery (CpG calls, library metrics, M-bias) into the common benchmark format.

Supported adapters (``ADAPTER`` column of the design sheet):
    twistbfx        TwistBFX-style delivery: METHYLATION/Coverage_bdgProc[_onTarget]/<id>_CpG.processed.bedGraph.gz
                    (chrom, C 0-based, end, pct, nM, nU; strands merged; reverse-chemistry channels already swapped),
                    STATS/metadata_summary_table[.extended].tsv, STATS/MBias/<id>_mbiasData.tsv + _mbias.log,
                    STATS/spikeIn_control_metrics.tsv.
    nfcore_methylseq  nf-core/methylseq outdir. CpG calls from rastair (TAPS: rastair/call/<id>.rastair_call.txt, per
                    strand, columns unmod/mod) or Bismark/MethylDackel coverage files; library metrics from
                    <aligner>/alignments/samtools_stats (*.stats, *.flagstat, *.idxstats), Picard MarkDuplicates
                    metrics and Trim Galore reports; M-bias from rastair/mbias + mbiasparser.
    bedgraph        Any MethylDackel-style table (chrom, start 0-based, end, pct, nM, nU) given in CPG_FILE.
    bismark_cov     Bismark coverage file (chrom, start 1-based, end, pct, nM, nU) given in CPG_FILE.
    bedmethyl       bedMethyl-style table given in CPG_FILE: chrom, start (0-based), end, name, score, strand, ...,
                    col 10 = coverage, col 11 = percent modified (ENCODE WGBS bedMethyl and ENCODE4 gemBS "bed9+"
                    CpG files, modkit pileup). nM = round(coverage x pct / 100); rows with a context column
                    (col 12/13) other than CG are dropped.

Every adapter returns per-CpG counts on the reference CpG index (strands merged: a call on the G of a CpG is moved to
its C), library metrics with standard names (see LIBRARY_METRICS) and an M-bias table (strand, read, pos 1-based, nM, nU).
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl

from mbench_common import LOG, BenchInputError

NaN = float("nan")

# Standard library-metric names: (description, unit). The compute step adds CpG-derived metrics computed identically
# for every arm from the projected counts.
LIBRARY_METRICS: dict[str, tuple[str, str]] = {
    "raw_reads": ("Sequenced reads (R1+R2)", "reads"),
    "reads_after_trimming": ("Reads entering alignment", "reads"),
    "trim_retention_pct": ("Reads kept by trimming", "%"),
    "mapped_reads": ("Primary mapped reads", "reads"),
    "mapping_rate_pct": ("Primary mapped / reads entering alignment", "%"),
    "properly_paired_pct": ("Properly paired reads", "%"),
    "duplication_fraction": ("Picard PERCENT_DUPLICATION", "fraction"),
    "chrM_pct": ("Mapped reads on chrM", "%"),
    "insert_size_mean": ("Mean insert size", "bp"),
    "read_length_mean": ("Mean aligned read length", "bp"),
    "error_rate": ("samtools mismatch rate", "fraction"),
    "mapq0_pct": ("Reads with MAPQ 0", "%"),
    "delivered_depth": ("Delivered mean depth (pipeline definition)", "x"),
    "delivered_cpg_meth_pct": ("Delivered global CpG methylation (pipeline definition)", "%"),
    "noncpg_meth_pct": ("Non-CpG (CHG+CHH) methylation", "%"),
}


# ----------------------------------------------------------------------------- design sheet
DESIGN_REQUIRED = ("ARM", "SAMPLE_KEY", "SAMPLE_ID", "GROUP", "ADAPTER")


def load_design(path: Path) -> pd.DataFrame:
    """Read and validate the design sheet (one row per sample x arm).

    Required columns: ARM, SAMPLE_KEY (the biological sample/library shared across arms), SAMPLE_ID (name inside
    the arm's delivery), GROUP (replicate group), ADAPTER. Optional: DELIVERY_DIR, CPG_FILE, LABEL, ROLE
    (sample|control_library), INVERTED (yes when the table reports unmodified fraction), INCLUDED (yes|no),
    COUNTS_ID (stem of the ingested count files; default ``<ARM>__<SAMPLE_KEY>``).

    Args:
        path (Path): Design TSV.

    Returns:
        pd.DataFrame: Validated design.

    Raises:
        BenchInputError: On missing columns, duplicates, unknown adapters or missing delivery paths.
    """
    df = pd.read_csv(path, sep="\t", dtype=str, comment="#").fillna("")
    df.columns = [c.strip().upper() for c in df.columns]
    miss = [c for c in DESIGN_REQUIRED if c not in df.columns]
    if miss:
        raise BenchInputError(f"design sheet {path} lacks column(s) {miss}; found {list(df.columns)}")
    for c, d in (("LABEL", ""), ("ROLE", "sample"), ("INVERTED", "no"), ("INCLUDED", "yes"), ("DELIVERY_DIR", ""),
                 ("CPG_FILE", ""), ("COUNTS_ID", "")):
        if c not in df.columns:
            df[c] = d
        df[c] = df[c].replace("", d)
    df["LABEL"] = np.where(df["LABEL"] == "", df["SAMPLE_KEY"], df["LABEL"])
    # COUNTS_ID: stem of the count vector in <workDir>/{counts,library,mbias}; lets several designs reuse one ingest.
    df["COUNTS_ID"] = np.where(df["COUNTS_ID"] == "", df["ARM"] + "__" + df["SAMPLE_KEY"], df["COUNTS_ID"])
    if df.duplicated(["ARM", "SAMPLE_KEY"]).any():
        raise BenchInputError("design sheet has duplicated (ARM, SAMPLE_KEY) rows")
    bad = sorted(set(df["ADAPTER"]) - set(ADAPTERS))
    if bad:
        raise BenchInputError(f"unknown ADAPTER value(s) {bad}; allowed: {', '.join(ADAPTERS)}")
    for _, r in df.iterrows():
        if r["CPG_FILE"] == "" and r["DELIVERY_DIR"] == "":
            raise BenchInputError(f"row {r['ARM']}/{r['SAMPLE_KEY']}: give DELIVERY_DIR or CPG_FILE")
        p = Path(r["CPG_FILE"] or r["DELIVERY_DIR"])
        if not p.exists():
            raise BenchInputError(f"row {r['ARM']}/{r['SAMPLE_KEY']}: path does not exist: {p}")
    return df


# ----------------------------------------------------------------------------- projection onto the reference
def project(chroms: list[str], offsets: np.ndarray, ref_pos: np.ndarray, chrom: np.ndarray, pos: np.ndarray,
            n_meth: np.ndarray, n_unmeth: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict]:
    """Accumulate per-cytosine calls onto the reference CpG index, merging strands.

    A call is assigned to reference CpG i when its 0-based position equals the CpG's C (+ strand) or the following G
    (- strand). Calls at other positions (non-reference CpGs created by SNPs, contigs outside the index) are counted
    and dropped.

    Args:
        chroms (list[str]): Reference chromosomes.
        offsets (np.ndarray): Index offsets [n_chrom+1].
        ref_pos (np.ndarray): Reference CpG C positions [n_cpg].
        chrom (np.ndarray): Chromosome of each call, shape [n_calls].
        pos (np.ndarray): 0-based position of each call, shape [n_calls].
        n_meth (np.ndarray): Methylated counts per call.
        n_unmeth (np.ndarray): Unmethylated counts per call.

    Returns:
        tuple[np.ndarray, np.ndarray, dict]: nM [n_cpg], nU [n_cpg] (uint32) and projection statistics.
    """
    n = ref_pos.size
    out_m = np.zeros(n, dtype=np.uint64)
    out_u = np.zeros(n, dtype=np.uint64)
    stats = {"calls_total": int(pos.size), "calls_matched_C": 0, "calls_matched_G": 0, "calls_off_reference": 0,
             "reads_off_reference": 0}
    chrom = np.asarray(chrom)
    for ci, c in enumerate(chroms):
        sel = np.flatnonzero(chrom == c)
        if sel.size == 0:
            continue
        a, b = offsets[ci], offsets[ci + 1]
        rp = ref_pos[a:b]
        p = pos[sel].astype(np.int64)
        j = np.searchsorted(rp, p)
        jc = np.clip(j, 0, rp.size - 1)
        hit_c = rp[jc] == p
        jg = np.clip(np.searchsorted(rp, p - 1), 0, rp.size - 1)
        hit_g = (~hit_c) & (rp[jg] == p - 1)
        k = np.where(hit_c, jc, jg)
        ok = hit_c | hit_g
        np.add.at(out_m, a + k[ok], n_meth[sel][ok].astype(np.uint64))
        np.add.at(out_u, a + k[ok], n_unmeth[sel][ok].astype(np.uint64))
        stats["calls_matched_C"] += int(hit_c.sum())
        stats["calls_matched_G"] += int(hit_g.sum())
        stats["calls_off_reference"] += int((~ok).sum())
        stats["reads_off_reference"] += int((n_meth[sel][~ok].astype(np.int64) + n_unmeth[sel][~ok]).sum())
    on_index = np.isin(chrom, np.asarray(chroms))
    stats["calls_other_contigs"] = int((~on_index).sum())
    if out_m.max(initial=0) > np.iinfo(np.uint32).max or out_u.max(initial=0) > np.iinfo(np.uint32).max:
        raise OverflowError("per-CpG count exceeds uint32")
    return out_m.astype(np.uint32), out_u.astype(np.uint32), stats


# ----------------------------------------------------------------------------- CpG readers
def read_bedgraph(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Read a MethylDackel-style table: chrom, start (0-based C), end, pct, nM, nU; optional track header.

    Args:
        path (Path): Table (gzip allowed).

    Returns:
        tuple[np.ndarray, ...]: chrom, pos, nM, nU.
    """
    df = pl.read_csv(path, separator="\t", has_header=False, comment_prefix="track", columns=[0, 1, 4, 5],
                     new_columns=["chrom", "pos", "nM", "nU"],
                     schema_overrides={"column_1": pl.Utf8, "column_2": pl.Int64, "column_5": pl.Int64, "column_6": pl.Int64})
    return df["chrom"].to_numpy(), df["pos"].to_numpy(), df["nM"].to_numpy(), df["nU"].to_numpy()


def read_bismark_cov(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Read a Bismark coverage file (chrom, start 1-based, end, pct, nM, nU).

    Args:
        path (Path): ``.bismark.cov[.gz]``.

    Returns:
        tuple[np.ndarray, ...]: chrom, pos (0-based), nM, nU.
    """
    c, p, m, u = read_bedgraph(path)
    return c, p - 1, m, u


def read_rastair(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Read a rastair ``call`` table (TAPS): #chr, start, end, name, beta_est, strand, unmod, mod, ...

    For TAPS, ``mod`` counts reads showing the C-to-T change at a modified (5mC/5hmC) cytosine, so nM = mod and
    nU = unmod. Rows of the - strand are reported at the G of the CpG; :func:`project` moves them to the C.

    Args:
        path (Path): ``<id>.rastair_call.txt``.

    Returns:
        tuple[np.ndarray, ...]: chrom, pos (0-based), nM, nU.
    """
    df = pl.read_csv(path, separator="\t", has_header=True, columns=["#chr", "start", "unmod", "mod"],
                     schema_overrides={"#chr": pl.Utf8, "start": pl.Int64, "unmod": pl.Int64, "mod": pl.Int64})
    df = df.filter((pl.col("unmod") + pl.col("mod")) > 0)
    return df["#chr"].to_numpy(), df["start"].to_numpy(), df["mod"].to_numpy(), df["unmod"].to_numpy()


def read_bedmethyl(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Read a bedMethyl-style table (ENCODE WGBS CpG files, modkit pileup).

    Columns used: 1 chrom, 2 start (0-based C of the call, either strand), 10 coverage, 11 percent modified. ENCODE4
    gemBS files carry the reference and called context in columns 12-13; rows whose reference context is not CG are
    dropped. ``nM = round(coverage * pct / 100)`` (the percentage is rounded in the file, so nM may differ by one
    read from the original count).

    Args:
        path (Path): Table (gzip allowed).

    Returns:
        tuple[np.ndarray, ...]: chrom, pos, nM, nU.
    """
    head = pl.read_csv(path, separator="\t", has_header=False, comment_prefix="track", n_rows=5)
    cols = [0, 1, 9, 10] + ([11] if head.width >= 12 else [])
    df = pl.read_csv(path, separator="\t", has_header=False, comment_prefix="track", columns=cols,
                     schema_overrides={"column_1": pl.Utf8, "column_2": pl.Int64, "column_10": pl.Int64,
                                       "column_11": pl.Float64, "column_12": pl.Utf8}, quote_char=None)
    # Column 12 is a context column when every value is a context name (CG, CHG, CHH) or a 2-3 nt sequence; keep CpGs.
    if "column_12" in df.columns and df["column_12"].dtype == pl.Utf8 and df["column_12"].str.contains("^[ACGTNH]{2,3}$").all():
        df = df.filter(pl.col("column_12").str.starts_with("CG"))
    df = df.filter(pl.col("column_10") > 0)
    cov = df["column_10"].to_numpy()
    nm = np.rint(cov * df["column_11"].to_numpy() / 100).astype(np.int64)
    return df["column_1"].to_numpy(), df["column_2"].to_numpy(), nm, cov - nm


def cpg_file_for(row: pd.Series) -> tuple[Path, str]:
    """Locate the CpG table of one design row.

    Args:
        row (pd.Series): Design row.

    Returns:
        tuple[Path, str]: File and reader name (bedgraph | bismark_cov | rastair | bedmethyl).

    Raises:
        BenchInputError: When no table is found.
    """
    if row["CPG_FILE"]:
        p = Path(row["CPG_FILE"])
        kind = {"bismark_cov": "bismark_cov", "bedmethyl": "bedmethyl"}.get(
            row["ADAPTER"], "rastair" if "rastair" in p.name else "bedgraph")
        return p, kind
    d, s = Path(row["DELIVERY_DIR"]), row["SAMPLE_ID"]
    if row["ADAPTER"] == "twistbfx":
        for sub in ("Coverage_bdgProc", "Coverage_bdgProc_onTarget"):
            hits = sorted((d / "METHYLATION" / sub).glob(f"{s}_CpG*.bedGraph*"))
            if hits:
                return hits[0], "bedgraph"
    if row["ADAPTER"] == "nfcore_methylseq":
        for pat, kind in ((f"rastair/call/{s}.rastair_call.txt", "rastair"),
                          (f"methyldackel/{s}*CpG.bedGraph*", "bedgraph"),
                          (f"*/methylation_calls/methylation_coverage/{s}*.bismark.cov.gz", "bismark_cov")):
            hits = sorted(d.glob(pat))
            if hits:
                return hits[0], kind
    raise BenchInputError(f"no CpG table for {row['ARM']}/{s} under {d}")


def ingest_counts(row: pd.Series, chroms: list[str], offsets: np.ndarray, ref_pos: np.ndarray
                  ) -> tuple[np.ndarray, np.ndarray, dict]:
    """Read and project the CpG calls of one design row.

    Args:
        row (pd.Series): Design row.
        chroms (list[str]): Reference chromosomes.
        offsets (np.ndarray): Index offsets.
        ref_pos (np.ndarray): Reference CpG positions.

    Returns:
        tuple[np.ndarray, np.ndarray, dict]: nM, nU on the reference index and provenance metadata.
    """
    path, kind = cpg_file_for(row)
    LOG.info("reading %s (%s) for %s/%s", path, kind, row["ARM"], row["SAMPLE_KEY"])
    reader = {"bedgraph": read_bedgraph, "bismark_cov": read_bismark_cov, "rastair": read_rastair,
              "bedmethyl": read_bedmethyl}[kind]
    c, p, m, u = reader(path)
    if row["INVERTED"] == "yes":
        m, u = u, m
    nm, nu, st = project(chroms, offsets, ref_pos, c, p, m, u)
    meta = {"arm": row["ARM"], "sample_key": row["SAMPLE_KEY"], "sample_id": row["SAMPLE_ID"], "source": str(path),
            "reader": kind, "inverted": row["INVERTED"] == "yes", **st}
    return nm, nu, meta


# ----------------------------------------------------------------------------- library metrics
def f(x) -> float:
    """Convert a delivered value to float (NaN for blanks, 'n/a', 'NA').

    Args:
        x: Any scalar.

    Returns:
        float: Parsed value or NaN.
    """
    try:
        v = float(str(x).replace(",", ""))
        return v
    except (TypeError, ValueError):
        return NaN


def twistbfx_metrics(row: pd.Series) -> dict:
    """Library metrics from a TwistBFX summary table.

    Args:
        row (pd.Series): Design row.

    Returns:
        dict: Standard metric name to value.
    """
    st = Path(row["DELIVERY_DIR"]) / "STATS"
    tab = st / "metadata_summary_table.extended.tsv"
    if not tab.exists():
        tab = st / "metadata_summary_table.tsv"
    df = pd.read_csv(tab, sep="\t", dtype=str).set_index("sample")
    if row["SAMPLE_ID"] not in df.index:
        raise BenchInputError(f"{row['SAMPLE_ID']} not in {tab}")
    r = df.loc[row["SAMPLE_ID"]]
    g = lambda c: f(r[c]) if c in r.index else NaN  # noqa: E731
    raw, trimmed, into = g("number_of_raw_reads"), g("number_of_reads_after_trimming"), g("reads_into_mapping")
    return {
        "raw_reads": raw, "reads_after_trimming": into if not np.isnan(into) else trimmed,
        "trim_retention_pct": 100 * trimmed / raw if raw else NaN,
        "mapped_reads": g("raw_reads_mapped"), "mapping_rate_pct": g("raw_mapping_rate"),
        "properly_paired_pct": g("properly_paired_reads"), "duplication_fraction": g("picard_duplication_rate"),
        "chrM_pct": g("mapped_to_chrM_prc"), "insert_size_mean": g("average_insert_size"),
        "read_length_mean": g("average_read_length"), "error_rate": NaN, "mapq0_pct": NaN,
        "delivered_depth": g("sequencing_depth"), "delivered_cpg_meth_pct": g("methylation_percentage_CpG_nuclear"),
        "noncpg_meth_pct": g("methylation_percentage_nonCpG"),
    }


def samtools_sn(path: Path) -> dict[str, float]:
    """Parse the SN section of ``samtools stats``.

    Args:
        path (Path): ``.stats`` file.

    Returns:
        dict[str, float]: Field name (without trailing colon) to value.
    """
    out = {}
    for line in path.read_text().splitlines():
        if line.startswith("SN\t"):
            parts = line.split("\t")
            out[parts[1].rstrip(":")] = f(parts[2])
    return out


def picard_dup(path: Path) -> dict[str, float]:
    """First row of a Picard DuplicationMetrics file.

    Args:
        path (Path): MarkDuplicates metrics.

    Returns:
        dict[str, float]: Column to value.
    """
    lines = path.read_text().splitlines()
    for i, ln in enumerate(lines):
        if ln.startswith("## METRICS CLASS"):
            return {h: f(v) for h, v in zip(lines[i + 1].split("\t"), lines[i + 2].split("\t"))}
    return {}


def nfcore_metrics(row: pd.Series) -> dict:
    """Library metrics from an nf-core/methylseq outdir (samtools stats of the aligned BAM before deduplication,
    Picard MarkDuplicates, idxstats, Trim Galore reports).

    Depth follows the TwistBFX definition (aligned bases incl. duplicates / genome size) with genome size = sum of
    the primary chromosome lengths in idxstats (chr1-22, X, Y, M).

    Args:
        row (pd.Series): Design row.

    Returns:
        dict: Standard metric name to value.
    """
    d, s = Path(row["DELIVERY_DIR"]), row["SAMPLE_ID"]
    stats = sorted(d.glob(f"*/alignments/samtools_stats/{s}.stats"))
    out = {k: NaN for k in LIBRARY_METRICS}
    if stats:
        sn = samtools_sn(stats[0])
        seqs = sn.get("raw total sequences", NaN)
        out.update({"reads_after_trimming": seqs, "mapped_reads": sn.get("reads mapped", NaN),
                    "mapping_rate_pct": 100 * sn.get("reads mapped", NaN) / seqs if seqs else NaN,
                    "properly_paired_pct": sn.get("percentage of properly paired reads (%)", NaN),
                    "insert_size_mean": sn.get("insert size average", NaN),
                    "read_length_mean": sn.get("average length", NaN), "error_rate": sn.get("error rate", NaN),
                    "mapq0_pct": 100 * sn.get("reads MQ0", NaN) / seqs if seqs else NaN})
        idx = stats[0].with_suffix(".idxstats")
        if idx.exists():
            ix = pd.read_csv(idx, sep="\t", header=None, names=["chrom", "len", "mapped", "unmapped"])
            prim = ix[ix.chrom.str.fullmatch(r"chr([0-9]+|X|Y|M)")]
            mapped = ix["mapped"].sum()
            out["chrM_pct"] = 100 * ix.loc[ix.chrom == "chrM", "mapped"].sum() / mapped if mapped else NaN
            out["delivered_depth"] = sn.get("bases mapped (cigar)", NaN) / prim["len"].sum()
    dup = sorted(d.glob(f"*/deduplicated/picard_metrics/{s}*MarkDuplicates.metrics.txt"))
    if dup:
        out["duplication_fraction"] = picard_dup(dup[0]).get("PERCENT_DUPLICATION", NaN)
    reports = sorted(d.glob(f"trimgalore/logs/{s}_1*trimming_report.txt"))
    if reports:
        txt = reports[0].read_text()
        m = re.search(r"Total reads processed:\s+([\d,]+)", txt)
        if m:
            out["raw_reads"] = 2 * f(m.group(1))
            if not np.isnan(out["reads_after_trimming"]):
                out["trim_retention_pct"] = 100 * out["reads_after_trimming"] / out["raw_reads"]
    return out


def library_metrics(row: pd.Series) -> dict:
    """Dispatch to the adapter's library-metric reader.

    For ``INVERTED=yes`` rows the delivered methylation percentages (CpG and non-CpG) were computed on swapped
    channels, so they are reported as 100 - value.

    Args:
        row (pd.Series): Design row.

    Returns:
        dict: Standard metrics (NaN when the adapter cannot provide one).
    """
    if row["ADAPTER"] == "twistbfx" and row["DELIVERY_DIR"]:
        out = twistbfx_metrics(row)
    elif row["ADAPTER"] == "nfcore_methylseq" and row["DELIVERY_DIR"]:
        out = nfcore_metrics(row)
    else:
        return {k: NaN for k in LIBRARY_METRICS}
    if row.get("INVERTED", "no") == "yes":
        for k in ("delivered_cpg_meth_pct", "noncpg_meth_pct"):
            if k in out and not np.isnan(out[k]):
                out[k] = 100 - out[k]
    return out


def inversion_check(row: pd.Series, lib: dict, nm: np.ndarray, nu: np.ndarray) -> str | None:
    """Flag a design row whose counts look channel-swapped (modified and unmodified exchanged).

    In mammalian DNA non-CpG methylation is below a few percent and global CpG methylation is usually 40-85%. Counts
    read through the wrong chemistry (for example TAPS or Illumina 5-base mapped without reverse chemistry) show
    non-CpG "methylation" near 100% and inverted CpG levels. The check uses the delivered non-CpG level (after the
    INVERTED correction) when available, else the global CpG level from the counts.

    Args:
        row (pd.Series): Design row.
        lib (dict): Library metrics (already corrected for INVERTED).
        nm (np.ndarray): Methylated counts on the reference index (after INVERTED).
        nu (np.ndarray): Unmethylated counts.

    Returns:
        str | None: Warning text, or None when the row looks consistent.
    """
    nonc = lib.get("noncpg_meth_pct", NaN)
    tot = float(nm.sum()) + float(nu.sum())
    cpg = 100 * float(nm.sum()) / tot if tot else NaN
    tag = f"{row['ARM']}/{row['SAMPLE_KEY']} (INVERTED={row.get('INVERTED', 'no')})"
    if not np.isnan(nonc) and nonc > 50:
        return (f"{tag}: non-CpG methylation {nonc:.1f}% after the INVERTED setting; the counts look channel-swapped "
                f"(global CpG {cpg:.1f}%). Check the chemistry and set INVERTED accordingly.")
    if np.isnan(nonc) and not np.isnan(cpg) and cpg < 30 and row.get("ROLE", "sample") == "sample":
        return (f"{tag}: global CpG methylation {cpg:.1f}% with no non-CpG metric to confirm; verify that the counts "
                "are not channel-swapped (unusual for mammalian DNA unless hypomethylated, e.g. some cancer lines).")
    return None


# ----------------------------------------------------------------------------- M-bias
def mbias_table(row: pd.Series) -> tuple[pd.DataFrame | None, dict]:
    """M-bias per read position and the inclusion bounds the pipeline applied.

    Args:
        row (pd.Series): Design row.

    Returns:
        tuple[pd.DataFrame | None, dict]: Table (strand OT/OB, read 1/2, pos 1-based, nM, nU) or None, and bounds
        {strand: (r1_first, r1_last, r2_first, r2_last)} in MethylDackel convention (1-based, 0 = no limit).
    """
    if not row["DELIVERY_DIR"]:
        return None, {}
    d, s = Path(row["DELIVERY_DIR"]), row["SAMPLE_ID"]
    if row["ADAPTER"] == "twistbfx":
        t = d / "STATS" / "MBias" / f"{s}_mbiasData.tsv"
        if not t.exists():
            return None, {}
        df = pd.read_csv(t, sep="\t")
        df.columns = ["strand", "read", "pos", "nM", "nU"]
        bounds = {}
        log = d / "STATS" / "MBias" / f"{s}_mbias.log"
        if log.exists():
            for line in log.read_text().splitlines():
                if line.startswith("Parsed inclusion options"):
                    for m in re.finditer(r"--(OT|OB)\s+(\d+),(\d+),(\d+),(\d+)", line):
                        bounds[m.group(1)] = tuple(int(v) for v in m.groups()[1:])
        if row["INVERTED"] == "yes":
            df[["nM", "nU"]] = df[["nU", "nM"]].values
        return df, bounds
    if row["ADAPTER"] == "nfcore_methylseq":
        t = d / "rastair" / "mbias" / f"{s}.rastair_mbias.txt"
        if not t.exists():
            return None, {}
        raw = pd.read_csv(t, sep="\t")
        raw.columns = ["pos", "type", "unmod", "mod", "beta"]
        st = raw["type"].str.split("/", expand=True)
        df = pd.DataFrame({"strand": st[0], "read": st[1].astype(int), "pos": raw["pos"] + 1, "nM": raw["mod"],
                           "nU": raw["unmod"]})
        bounds = {}
        csv = d / "rastair" / "mbiasparser" / f"{s}.rastair_mbias_processed.csv"
        if csv.exists():
            lines = [ln.strip() for ln in csv.read_text().splitlines() if ln.strip()]
            for strand, ln in zip(("OT", "OB"), lines[:2]):
                r1s, r1e, r2s, r2e = (int(v) for v in ln.split(","))
                rl = int(df["pos"].max())
                # rastair trims n bases from read start/end; convert to MethylDackel first/last included position.
                bounds[strand] = (r1s + 1 if r1s else 0, rl - r1e if r1e else 0, r2s + 1 if r2s else 0, rl - r2e if r2e else 0)
        return df, bounds
    return None, {}


ADAPTERS = ("twistbfx", "nfcore_methylseq", "bedgraph", "bismark_cov", "bedmethyl")
