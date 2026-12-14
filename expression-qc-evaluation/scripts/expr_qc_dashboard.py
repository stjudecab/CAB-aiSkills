#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: expr_qc_dashboard.py
# Description:
# Interactive HTML dashboard of expression-qc-evaluation.
#########################################################################
"""Interactive HTML dashboard of expression-qc-evaluation.

Builds the JSON data object (samples, metrics, rule results, PCA, RLE, replicate matrix, evidence inventory, rules) and renders it with the
shared dashboard core (qc_dashboard_core.py, assets/dashboard_core.js and .css) plus this skill's domain module (assets/dashboard_expr.js).
The layout, navigation, tables, scorecards and charts match the other CAB-aiSkills *-qc-evaluation reports.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import expr_qc_assess as assess
import qc_dashboard_core as core
from expr_qc_common import (GROUP_COLOURS, SKILL_VERSION, STATUS_COLOURS, VERDICT_COLOURS, VERDICT_MEANING, VERDICT_ORDER, is_missing)

ASSETS = Path(__file__).resolve().parent.parent / "assets"
RTYPES = ["isogenic", "anisogenic"]

# key, label, unit, category, decimals, divisor (display units), table column shown
METRICS = [
    ("reads_raw", "Total input reads", "M", "Yield", 1, 1e6), ("aligned_reads", "Mapped reads", "M", "Yield", 1, 1e6),
    ("aligned_fragments", "Aligned reads or mate-pairs", "M", "Yield", 1, 1e6), ("mapped_pct", "Reads aligned", "%", "Alignment", 1, 1),
    ("dup_pct", "Duplicate reads", "%", "Alignment", 1, 1), ("expected_strand_pct", "Reads in the expected orientation", "%", "Strandedness", 1, 1),
    ("strand_dominant_fraction", "Dominant strand fraction", "frac", "Strandedness", 3, 1),
    ("rrna_pct", "Ribosomal RNA bases", "%", "Composition", 2, 1), ("intergenic_pct", "Intergenic bases", "%", "Composition", 1, 1),
    ("exonic_pct", "Exonic bases (coding + UTR)", "%", "Composition", 1, 1), ("intron_pct", "Intronic bases", "%", "Composition", 1, 1),
    ("genes_detected_ds", "Genes detected at a common depth", "genes", "Expression", 0, 1), ("genes_detected_ratio", "Detection relative to run", "ratio", "Expression", 3, 1),
    ("quantified_ratio", "Quantified fraction relative to run", "ratio", "Expression", 3, 1), ("mito_pct", "Mitochondrial counts", "%", "Expression", 2, 1),
    ("protein_coding_pct", "Protein-coding counts", "%", "Expression", 1, 1), ("top10_gene_pct", "Top 10 genes' share of counts", "%", "Expression", 1, 1),
    ("rle_median_abs", "|median RLE|", "log2", "Structure", 3, 1), ("replicate_spearman", "Replicate Spearman", "rho", "Structure", 3, 1),
    ("pca_outlier_ratio", "PCA outlier ratio", "ratio", "Structure", 2, 1), ("tin_median", "Median TIN (RSeQC)", "", "Expression", 1, 1),
    ("counted_fragments", "Counted fragments", "M", "Yield", 1, 1e6),
    ("unique_mapped_pct", "Uniquely mapped reads", "%", "Alignment", 1, 1), ("multi_mapped_pct", "Multi-mapped reads", "%", "Alignment", 1, 1),
    ("five_three_bias", "5'-3' coverage bias", "ratio", "Expression", 2, 1), ("genes_detected_reported", "Genes detected (pipeline)", "genes", "Expression", 0, 1),
    ("coding_pct", "Coding bases", "%", "Composition", 1, 1), ("utr_pct", "UTR bases", "%", "Composition", 1, 1),
    ("reverse_stranded_pct", "Reverse-stranded reads", "%", "Strandedness", 1, 1), ("forward_stranded_pct", "Forward-stranded reads", "%", "Strandedness", 1, 1),
    ("strand_unassigned_pct", "Unassigned strand reads", "%", "Strandedness", 1, 1),
]
HIDE_IN_TABLE = {"intron_pct", "quantified_ratio", "protein_coding_pct", "top10_gene_pct", "counted_fragments", "unique_mapped_pct",
                 "multi_mapped_pct", "five_three_bias", "genes_detected_reported", "tin_median", "pca_outlier_ratio",
                 "strand_dominant_fraction", "reads_raw", "aligned_reads", "coding_pct", "utr_pct", "reverse_stranded_pct",
                 "forward_stranded_pct", "strand_unassigned_pct"}
INV_MEANING = {"AVAILABLE": "read from existing delivery files", "DERIVED": "derived by this skill from delivered files", "DERIVED_FAILED": "derivation failed",
               "MISSING_RUNNABLE": "missing; the command is shown", "MISSING_NEEDS_INPUT": "missing; needs an input the delivery lacks",
               "NOT_APPLICABLE": "not applicable to this design", "AVAILABLE_NOT_PARSED": "in the delivery, not parsed here"}
LIMITATIONS = [
    "Verdicts are deterministic rules on delivered and derived metrics; a flag is a prompt to look, not a verdict on the experiment.",
    "Limit lines carry their own evidence grade: C is the CAB Automapper mapping-status criteria, A is ENCODE or GTEx (PanKbase) standards, V is community or pipeline-default practice (capped at WARN) and L is a lab-style default needing local review. No consortium cutoff was found for duplication, exonic fraction, gene detection or transcript integrity.",
    "No BAM-level metric was computed. Transcript integrity (RSeQC tin.py), gene-body coverage and 3' bias, insert size and an independent strandedness check (infer_experiment.py) need BAM files; pass their outputs with --rseqcDir.",
    "No contamination screen, sample-identity or sex check, or batch-effect test was run; use FastQ-Screen and the metadata for those.",
    "Metrics absent from the pipeline outputs are not assessed: the rules that need them show NA and a core rule without evidence prevents a GOOD verdict. Metrics from different tools (for example Salmon transcriptome mapping versus genome alignment) are not identical measures; the Provenance page lists the source of every metric.",
    "Replicate groups, targets and expected strandedness come from the reviewed sample sheet; if they are wrong the replicate and strand sections are wrong. With two replicates the atypical sample cannot be named from the metrics alone.",
    "Correlations use the supplied counts converted to log2 CPM (or log2 TPM+1 when only TPM was supplied), not TMM-normalised values; composition bias is reported by the RLE rule.",
]
DESC = {
 "reads_raw": "Total input reads (or read pairs, depending on the tool) as reported by the pipeline (CAB Automapper criterion: at least 90 M).",
 "aligned_reads": "Mapped reads, mates counted separately, as reported by the pipeline (CAB Automapper criterion: at least 60 M).",
 "aligned_fragments": "Aligned reads or read pairs (from the pipeline, or mapped reads halved when PAIRED=yes): the depth the ENCODE rule is applied to.",
 "mapped_pct": "Share of reads aligned to the genome.",
 "dup_pct": "Share of reads marked as duplicates (CAB criterion: at most 50%).",
 "expected_strand_pct": "Share of reads in the orientation expected from the library protocol (CAB criterion: at least 75%).",
 "strand_dominant_fraction": "Fraction of strand-assigned reads in the dominant orientation (1 = fully stranded, 0.5 = unstranded).",
 "rrna_pct": "Share of aligned bases in ribosomal RNA (CAB criterion: at most 15%).",
 "intergenic_pct": "Share of aligned bases outside genes; high values suggest genomic DNA contamination.",
 "exonic_pct": "Share of aligned bases in coding sequence and UTRs.",
 "intron_pct": "Share of aligned bases in introns (high in nascent or total RNA).",
 "genes_detected_ds": "Genes with at least 5 reads after downsampling every sample to the same depth: library complexity at equal depth.",
 "genes_detected_ratio": "Genes detected at a common depth divided by the run median.",
 "quantified_ratio": "Counted fragments per aligned fragment divided by the run median; low values mean reads that align but are not assigned to genes.",
 "mito_pct": "Share of counts from mitochondrial genes; high values can mean stressed or dying cells.",
 "protein_coding_pct": "Share of counts in protein-coding genes (depends on poly(A) selection versus ribo-depletion).",
 "top10_gene_pct": "Share of counts taken by the ten most abundant genes; a few dominant genes distort normalisation.",
 "rle_median_abs": "Absolute median of the relative log expression: how far the sample's typical gene sits from the gene median after normalisation.",
 "replicate_spearman": "Gene-level Spearman correlation with the other replicates of the group (ENCODE: above 0.9 isogenic, above 0.8 anisogenic).",
 "pca_outlier_ratio": "Distance of the sample from the centroid of its group in PC1/PC2 divided by the mean distance of the other members; defined for groups of three or more.",
 "tin_median": "Median transcript integrity number from RSeQC tin.py (needs --rseqcDir).",
 "counted_fragments": "Fragments counted across all genes of the count matrix (not available for TPM/CPM input).",
 "unique_mapped_pct": "Share of reads aligned to one locus (STAR or MultiQC).",
 "multi_mapped_pct": "Share of reads aligned to several loci (informational).",
 "five_three_bias": "5'-3' coverage bias from Qualimap or Picard (near 1 = even coverage; informational).",
 "genes_detected_reported": "Genes detected as reported by the pipeline (informational; the rule uses detection at a common depth).",
 "coding_pct": "Share of aligned bases in coding sequence.",
 "utr_pct": "Share of aligned bases in UTRs.",
 "reverse_stranded_pct": "Share of reads assigned to the reverse (dUTP) orientation.",
 "forward_stranded_pct": "Share of reads assigned to the forward orientation.",
 "strand_unassigned_pct": "Share of reads that could not be assigned to a strand."
}

UI = {"catKey": "treatment", "catLabel": "treatment", "cats": None, "lineKeyLabel": "replicate type",
      "design": [{"key": "target", "label": "Target", "desc": "siRNA or knockdown target of the sample (SCR is the control)."}, {"key": "treatment", "label": "Treatment", "desc": "Treatment of the sample (colour and marker category)."},
                 {"key": "strand", "label": "Expected strand", "desc": "Library strandedness recorded in the sample sheet (reverse, forward or unstranded)."},
                 {"key": "rtype", "label": "Replicate type", "desc": "isogenic or anisogenic replicates; sets the replicate concordance limits."}],
      "defaultExplorer": "aligned_fragments", "defaultX": "mapped_pct", "defaultY": "dup_pct",
      "pageLabels": {"library": "Library quality", "replicates": "Replicates"},
      "libraryLead": "Compare samples on any metric, with the rule limits drawn in; composition, strandedness and gene detection are in the other tabs. Every chart is interactive: hover for values, click a sample to open its evidence, toggle legend entries, export as SVG or PNG.",
      "scatterCaption": "Any metric against any other, e.g. alignment rate vs duplication, library size vs genes detected. Dashed lines = rule limits.",
      "groupCaption": "Bar = share of samples per verdict; chip = replicate concordance (lowest pairwise gene-level Spearman within the group).",
      "replicateLead": "Gene-level Spearman correlation of log2 CPM between samples. ENCODE and GTEx (PanKbase) expect above 0.9 between isogenic replicates and above 0.8 between anisogenic replicates; cross-group pairs are shown for context but not judged.",
      "replicateEmpty": "Fewer than two samples: concordance was not derived."}


def metricStatus(data, keys: list[str], ids: list[str]) -> dict:
    """AVAILABLE for samples with a value for any of ``keys`` in the input metrics, else MISSING_NEEDS_INPUT."""
    out = {}
    for s in ids:
        has = any(k in data.metrics.columns and not is_missing(pd.to_numeric(pd.Series([data.metrics.loc[s, k]]), errors="coerce").iloc[0])
                  for k in keys)
        out[s] = "AVAILABLE" if has else "MISSING_NEEDS_INPUT"
    return out


def inventoryTests(ctx: dict, metrics: pd.DataFrame) -> list[dict]:
    """Which QC tests exist for each sample, which this skill derived and which are missing (with the command that would fill them)."""
    ids = list(metrics.index)
    infer, tin = set(ctx.get("rseqc_infer", [])), set(ctx.get("rseqc_tin", []))
    groups = ctx["groups"]
    single = {s for g, r in groups.iterrows() if r["n"] == 1 for s in metrics.index[metrics["group"] == g]}
    has_targets = ctx.get("knock") is not None
    data = ctx.get("inputs")
    mtype = data.matrix_type if data else "counts"
    tests = [
        ("alignment", "Alignment metrics (reads, alignment rate)", "Supply STAR Log.final.out, MultiQC tables or a metrics table (--metrics)",
         metricStatus(data, ["aligned_fragments", "aligned_reads"], ids) if data else {s: "AVAILABLE" for s in ids}),
        ("duplication", "Duplicate rate", "picard MarkDuplicates I=<sample.bam> O=<dedup.bam> M=<metrics.txt> ; pass the metrics with --metrics",
         metricStatus(data, ["dup_pct"], ids) if data else {s: "AVAILABLE" for s in ids}),
        ("composition", "Genomic region shares (exonic, intronic, intergenic, rRNA)",
         "read_distribution.py -i <sample.bam> -r <genes.bed12> (RSeQC) or picard CollectRnaSeqMetrics; pass the MultiQC table with --metrics",
         metricStatus(data, ["exonic_pct", "coding_pct", "intron_pct", "intergenic_pct", "rrna_pct"], ids) if data else {s: "AVAILABLE" for s in ids}),
        ("strand_reported", "Pipeline-reported strand fractions", "infer_experiment.py -r <genes.bed12> -i <sample.bam> (RSeQC)",
         metricStatus(data, ["reverse_stranded_pct", "forward_stranded_pct"], ids) if data else {s: "AVAILABLE" for s in ids}),
        ("expression", f"Gene expression matrix ({mtype})", "", {s: "AVAILABLE" for s in ids}),
        ("detection_ds", "Genes detected at a common depth (downsampled)", "Needs a count matrix (not TPM/CPM)",
         {s: ("DERIVED" if mtype == "counts" else "MISSING_NEEDS_INPUT") for s in ids}),
        ("replicate", "Replicate concordance (gene-level Spearman)", "", {s: ("NOT_APPLICABLE" if s in single else "DERIVED") for s in ids}),
        ("pca_rle", "PCA and relative log expression", "", {s: "DERIVED" for s in ids}),
        ("knockdown", "Target-gene knockdown check",
         "Provide --targets (TSV: target, gene_symbol) and TARGET/TREATMENT in the sample sheet.",
         {s: ("DERIVED" if has_targets and metrics.loc[s, "target"] != "" else "NOT_APPLICABLE" if metrics.loc[s, "target"] == "" else "MISSING_NEEDS_INPUT") for s in ids}),
        ("rseqc_infer", "Independent strandedness (RSeQC infer_experiment.py)",
         "infer_experiment.py -r <genes.bed12> -i <sample.bam> > <ID>.infer_experiment.txt ; pass the folder with --rseqcDir",
         {s: ("AVAILABLE" if s in infer else "MISSING_RUNNABLE") for s in ids}),
        ("rseqc_tin", "Transcript integrity (RSeQC tin.py)", "tin.py -r <genes.bed12> -i <sample.bam> ; save the summary as <ID>.summary.txt in --rseqcDir",
         {s: ("AVAILABLE" if s in tin else "MISSING_RUNNABLE") for s in ids}),
        ("gene_body", "Gene-body coverage and 3' bias", "geneBody_coverage.py -r <genes.bed12> -i <sample.bam> -o <prefix> (RSeQC)", {s: "MISSING_RUNNABLE" for s in ids}),
        ("insert_size", "Insert-size distribution (paired-end)", "picard CollectInsertSizeMetrics I=<sample.bam> O=<out.txt> H=<hist.pdf>", {s: "MISSING_RUNNABLE" for s in ids}),
        ("contamination", "Contamination screen (FastQ-Screen)", "fastq_screen --conf <fastq_screen.conf> <sample.fastq.gz>", {s: "MISSING_RUNNABLE" for s in ids}),
        ("identity", "Sample identity and sex check", "Needs a genotype, sex or marker-gene expectation from the sample metadata", {s: "MISSING_NEEDS_INPUT" for s in ids}),
    ]
    return [{"id": t, "title": title, "fill": fill, "status": st} for t, title, fill, st in tests]


def build_data(ctx: dict) -> dict:
    """Build the JSON data object rendered by the shared dashboard core."""
    m, v, groups, rules = ctx["metrics"], ctx["verdicts"], ctx["groups"], ctx["rules"]
    scores, pct, cor, dev = ctx["scores"], ctx["pct"], ctx["cor"], ctx["dev"]
    has_treat = bool((m["treatment"] != "").any())
    ui = {**UI, "catKey": "treatment" if has_treat else None, "cats": sorted(set(m["treatment"])) if has_treat else []}
    extra_design = [{"key": k, "label": lab, "desc": desc} for k, lab, desc in
                    (("batch", "Batch", "Batch recorded in the sample sheet."), ("replicate", "Replicate", "Replicate label from the sample sheet."))
                    if k in m.columns and (m[k] != "").any()]
    ui["design"] = UI["design"] + extra_design
    keys = [(k, lab, u, c, d, div) for k, lab, u, c, d, div in METRICS if k in m.columns]
    pcs = [("PC%d" % (i + 1), f"PC{i + 1} ({pct[i]:.1f}% of variance)", "", "PCA", 2, 1) for i in range(min(3, scores.shape[1]))]
    qs = dev.quantile([0.05, 0.25, 0.5, 0.75, 0.95]).T
    samples = []
    for s in m.index:
        met = {}
        for k, _lab, _u, _c, _d, div in keys:
            val = m.loc[s, k]
            met[k] = None if isinstance(val, str) or is_missing(val) else core.jf(float(val) / div)
        for k, *_ in pcs:
            met[k] = core.jf(scores.loc[s, k])
        res, issues, not_eval = core.result_records(v.loc[s])
        samples.append({"id": s, "name": m.loc[s, "name"], "group": m.loc[s, "group"], "treatment": m.loc[s, "treatment"], "target": m.loc[s, "target"],
                        "strand": m.loc[s, "expected_strand"], "rtype": m.loc[s, "replicate_type"], "lk": m.loc[s, "replicate_type"], "protocol": m.loc[s, "treatment"],
                        "included": m.loc[s, "included"], "role": "sample", "batch": m.loc[s, "batch"] if "batch" in m.columns else "",
                        "replicate": m.loc[s, "replicate"] if "replicate" in m.columns else "", "verdict": v.loc[s, "verdict"], "nFail": int(v.loc[s, "n_fail"]), "nWarn": int(v.loc[s, "n_warn"]),
                        "metrics": met, "notEval": not_eval, "results": res, "issues": issues,
                        "strandObs": m.loc[s, "strand_observed"], "strandSource": m.loc[s, "strand_source"],
                        "rle": [core.jf(x) for x in qs.loc[s].tolist()]})
    rule_out = []
    for r in rules["rules"]:
        if r["scope"] not in ("sample", "group"):
            continue
        lines = {}
        for rt in RTYPES:
            ln = assess.ruleLimits(r, rt if r["id"] == "replicate" else None)
            lines[rt] = {"warn": core.jf(ln.get("warn")), "fail": core.jf(ln.get("fail")), "critical": core.jf(ln.get("critical")),
                         "grades": r.get("lineGrades", {}), "note": ""}
        rule_out.append(core.rule_record(r, lines))
    kd = []
    if ctx.get("knock") is not None:
        k = rules["knockdownRules"][0]
        rule_out.append(core.rule_record({**k, "scope": "knockdown", "severity": "major", "core": False}, {rt: {"warn": k["warn"], "fail": k["fail"], "grades": {}, "note": ""} for rt in RTYPES}))
        for r in ctx["knock"].itertuples():
            kd.append({"target": r.target, "gene": r.gene_symbol, "treatment": r.treatment, "log2fc": core.jf(r.log2fc), "nKd": int(r.n_kd), "nCtrl": int(r.n_ctrl),
                       "status": r.status, "message": r.message})
    ids = list(cor.index)
    mat = cor.values.astype(float)
    pair_rows = []
    for i, a in enumerate(ids):
        for j in range(i + 1, len(ids)):
            b = ids[j]
            pair_rows.append({"a": m.loc[a, "name"], "b": m.loc[b, "name"], "same": bool(m.loc[a, "group"] == m.loc[b, "group"]), "r": core.jf(mat[i, j])})
    g = groups.reset_index()
    group_rows = []
    for _, r in g.iterrows():
        ln = assess.ruleLimits(next(x for x in rules["rules"] if x["id"] == "replicate"), r["replicate_type"])
        names = ";".join(m.loc[s, "name"] for s in r["members"].split(";"))
        group_rows.append({"group": r["group"], "n": int(r["n"]), "members": names, "min_pairwise": core.jf(r["min_pairwise"]), "median_pairwise": core.jf(r["median_pairwise"]),
                           "verdict": r["verdict"], "note": r.get("note", ""), "replicate_type": r["replicate_type"], "outliers": r.get("outliers", "") or "",
                           "warn_line": core.jf(ln.get("warn")), "fail_line": core.jf(ln.get("fail"))})
    inv = inventoryTests(ctx, m)
    files = [{"path": "QC_report.md", "note": "Markdown summary"}, {"path": "summary.json", "note": "machine-readable summary"},
             {"path": "tables/qc_metrics_per_sample.tsv", "note": "all metrics per sample"}, {"path": "tables/sample_verdicts.tsv", "note": "verdicts"},
             {"path": "tables/rule_results.tsv", "note": "every rule result"}, {"path": "tables/replicate_groups.tsv", "note": "replicate concordance"},
             {"path": "tables/sample_correlation_spearman.tsv", "note": "sample correlation matrix"}, {"path": "tables/pca_scores.tsv", "note": "PCA scores"},
             {"path": "tables/input_inventory.tsv", "note": "canonical metrics, sample coverage and source file/column"}]
    files += [{"path": Path(f["png"]).relative_to(ctx["out"]).as_posix(), "note": "300-dpi PNG"} for f in ctx["figures"].values() if f]
    files += [{"path": Path(f["pdf"]).relative_to(ctx["out"]).as_posix(), "note": "vector PDF"} for f in ctx["figures"].values() if f]
    return {"meta": {"title": f"Bulk RNA-seq QC: {ctx['run_name']}", "run": ctx["run_name"], "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                     "version": SKILL_VERSION},
            "verdictOrder": VERDICT_ORDER, "verdictColours": VERDICT_COLOURS, "verdictMeaning": VERDICT_MEANING, "statusColours": STATUS_COLOURS,
            "groupColours": GROUP_COLOURS, "protocols": RTYPES, "lineKeys": RTYPES, "valueLabels": {"role": {"sample": "sample"}}, "ui": ui,
            "metricDefs": [{"key": k, "label": lab, "unit": u, "cat": c, "dec": d, "hideInTable": k in HIDE_IN_TABLE, "desc": DESC.get(k, "")} for k, lab, u, c, d, _ in keys]
            + [{"key": k, "label": lab, "unit": u, "cat": c, "dec": d, "hideInTable": True} for k, lab, u, c, d, _ in pcs],
            "samples": samples, "rules": rule_out, "groups": group_rows,
            "pairs": {"label": "Spearman rho", "short": "rho", "ids": ids, "matrix": [[core.jf(x) for x in r] for r in mat], "order": core.upgma_order(mat) if len(ids) else []},
            "pairRows": pair_rows, "inventory": {"tests": inv}, "invMeaning": INV_MEANING, "knockdown": kd, "pcaPct": [core.jf(x) for x in pct[:3]],
            "findings": ctx["findings"], "grades": rules["evidenceGrades"], "policy": rules["verdictPolicy"], "refs": rules["references"], "limitations": LIMITATIONS,
            "provenance": {k: str(x) for k, x in ctx["provenance"].items()}, "params": {k: ("none" if x is None else str(x)) for k, x in ctx["params"].items()}, "files": files}


def render(ctx: dict, out: Path) -> Path:
    """Write QC_report.html into ``out`` and return its path."""
    data = build_data(ctx)
    return core.render(out, data, ASSETS, "Bulk RNA-seq QC", "expression-qc-evaluation", SKILL_VERSION, "dashboard_expr.js", logo=ASSETS / "logo.svg",
                       subtitle=f"{len(ctx['groups'])} replicate groups &middot; ")
