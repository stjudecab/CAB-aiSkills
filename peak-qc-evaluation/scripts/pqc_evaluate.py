#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: pqc_evaluate.py
# Description:
# End-to-end driver: ingest -> assess -> replicates -> context -> assess -> report.
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""End-to-end driver: ingest -> assess -> replicates -> context -> assess -> report.

The driver enforces one review gate. Target, condition, replicate group and control are inferred from sample names,
which is a hypothesis; unless a reviewed ``--sampleSheet`` is given, a ``--manifest`` declares target and condition for
every sample, or ``--acceptInferred`` is set (recorded), the driver stops after ingest, prints the inferred table and exits
with status 3. Invalid inputs (malformed manifest, unknown layout, missing files) exit with status 2 and an actionable
message. The log is written to ``<outDir>/logs/pqc_evaluate.log``.
"""

from __future__ import annotations

import argparse
import platform
import shutil
import sys
from pathlib import Path

if __name__ == "__main__":  # bootstrap the cached skill environment before third-party imports
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from skill_env import bootstrap

    bootstrap()

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pqc_assess  # noqa: E402
import pqc_common as pc  # noqa: E402
import pqc_context  # noqa: E402
import pqc_inputs  # noqa: E402
import pqc_replicates  # noqa: E402
import pqc_report  # noqa: E402

EXIT_REVIEW = 3


def versions() -> dict[str, str]:
    """Collect interpreter and library versions for provenance.

    Returns:
        dict[str, str]: Package name -> version ('missing' when not importable).
    """
    out = {"python": platform.python_version()}
    for mod in ("numpy", "pandas", "scipy", "matplotlib", "pyBigWig", "adjustText"):
        try:
            m = __import__(mod)
            out[mod] = getattr(m, "__version__", "unknown")
        except ImportError:
            out[mod] = "missing"
    return out


def print_inferred(df: pd.DataFrame) -> None:
    """Print the inferred metadata so the reviewer can confirm it.

    Args:
        df (pd.DataFrame): samples.tsv content.
    """
    cols = ["sample", "lab_id", "target", "target_class", "condition", "replicate_group", "is_control", "inference_confidence"]
    print(df[[c for c in cols if c in df.columns]].to_string(index=False))
    unk = df[(df["target"] != "unknown") & (df["target_class"] == "unknown")]
    if len(unk):
        print("\nWARNING: target known but class unresolved for: " + ", ".join(unk["sample"]))
    groups = df.groupby("replicate_group").size()
    print("\nInferred replicate groups (n): " + "; ".join(f"{g} ({n})" for g, n in groups.items()))


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point.

    Args:
        argv (list[str] | None): Argument list; defaults to sys.argv[1:].

    Returns:
        int: 0 on success, 3 when metadata review is required, non-zero on errors.
    """
    ap = argparse.ArgumentParser(description="Evaluate sample QC and replicate reproducibility for a peak-based protocol (ChIP-seq, CUT&RUN, CUT&Tag, ATAC-seq) "
                                             "from any peak-calling pipeline. CAB standard report and CAB PeakQC layouts are auto-detected.")
    ap.add_argument("--resultsDir", type=Path, help="Results directory of any pipeline (CAB layouts auto-detected; others are scanned for a MultiQC table, peaks and bigWigs).")
    ap.add_argument("--manifest", type=Path, help="Sample manifest TSV/CSV (sample, condition, replicate, target, assay, peaks, peak_type, bigwig, bam, control, "
                                                  "+ optional metric columns); see references/input-layouts.md.")
    ap.add_argument("--outDir", type=Path, required=True, help="Run directory (created). Must not already contain a report unless --overwrite.")
    ap.add_argument("--protocol", choices=["chip", "cutrun", "cuttag", "atac"])
    ap.add_argument("--metricsTable", type=Path, help="Metrics TSV/CSV (column synonyms incl. MultiQC general statistics).")
    ap.add_argument("--peaksDir", type=Path, help="Peak directory (walked recursively for non-CAB layouts).")
    ap.add_argument("--bigwigDir", type=Path, help="bigWig directory (walked recursively for non-CAB layouts).")
    ap.add_argument("--bigwigSuffix", help="Preferred bigWig suffix when a sample has several (.CRall.bw, .s120bp.bw, .b150bp.bw, .free.bw, .nuc.bw).")
    ap.add_argument("--coverageSet", choices=["auto", "seqDepthNorm", "spikeNorm"], default="auto")
    ap.add_argument("--sampleSheet", type=Path, help="Reviewed sample sheet (columns: sample, target, condition, replicate_group, is_control, control_sample, include).")
    ap.add_argument("--labIdMap", type=Path, help="TSV (sample, lab_id); otherwise a sibling '*LabIDs*' folder is searched. Lab IDs label the figures as 'name (labID)'.")
    ap.add_argument("--acceptInferred", action="store_true", help="Proceed with inferred metadata without a sample sheet; recorded in the report parameters.")
    ap.add_argument("--genome", help="Genome build (hg19, hg38, mm9, mm10) for TSS-enrichment limits.")
    ap.add_argument("--thresholds", type=Path)
    ap.add_argument("--expectedPeakCounts", type=Path)
    ap.add_argument("--binSize", type=int)
    ap.add_argument("--chroms")
    ap.add_argument("--genomeFraction", type=float, default=1.0)
    ap.add_argument("--seed", type=int, default=20261104)
    ap.add_argument("--blacklistBed", type=Path)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--noCache", action="store_true", help="Do not reuse per-sample bin vectors from an earlier run in <outDir>/replicates/bin_cache.")
    ap.add_argument("--skipSignal", action="store_true", help="Skip bigWig-based analysis (peak concordance only).")
    ap.add_argument("--stateBed", type=Path, help="Cell-type-matched chromatin-state BED enabling the context stage.")
    ap.add_argument("--stateScheme", choices=["auto", "roadmap15", "custom"], default="auto")
    ap.add_argument("--stateNames", type=Path)
    ap.add_argument("--cellType", default="unspecified")
    ap.add_argument("--expectedStates", type=Path)
    ap.add_argument("--labelMode", choices=["sample", "labId", "both"], default="sample",
                    help="Sample names in the figures: full sample name (default), lab ID only, or both.")
    ap.add_argument("--chiprScript", help="reproducible_peaks.py of the reproducible-peaks skill (default: CHIPR_SKILL_SCRIPT or PATH).")
    ap.add_argument("--chiprBinDir", help="Directory holding the chipr executable (default: CHIPR_BIN_DIR or PATH).")
    ap.add_argument("--noChipr", action="store_true", help="Do not run ChIP-R reproducible peaks.")
    ap.add_argument("--publishDir", type=Path, default=None, help="Write the deliverables (QC_report.html, QC_report.md, summary.json, tables/, figures/) here instead of <outDir>/report.")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)
    run = args.outDir
    pc.set_log_file(run / "logs" / "pqc_evaluate.log")
    log = pc.get_logger("pqc_evaluate", args.verbose)
    log.info("%s %s pqc_evaluate; command: %s; working directory: %s", pc.SKILL_NAME, pc.SKILL_VERSION, " ".join(sys.argv), Path.cwd())
    log.info("Versions: %s", versions())
    if ((run / "report" / "report.html").exists() or (args.publishDir and (args.publishDir / "QC_report.html").exists())) and not args.overwrite:
        log.error("'%s' already holds a report. Choose a new --outDir or pass --overwrite.", run)
        return 2
    run.mkdir(parents=True, exist_ok=True)
    thr_src = args.thresholds or pc.ASSET_DIR / "thresholds.json"
    shutil.copyfile(thr_src, run / "thresholds.used.json")
    thr = run / "thresholds.used.json"

    # 1. ingest
    try:
        df, report = pqc_inputs.ingest(args.resultsDir, args.protocol, args.metricsTable, args.peaksDir, args.bigwigDir, args.coverageSet,
                                       args.sampleSheet, None, args.bigwigSuffix, args.labIdMap, args.manifest)
    except (ValueError, FileNotFoundError) as exc:
        log.error("Ingest failed: %s", exc)
        return 2
    pqc_inputs.write_outputs(df, report, run / "inputs")
    pqc_inputs.log_ingest_summary(log, report)
    declared = bool(report.get("manifest", {}).get("metadata_complete"))
    if args.sampleSheet is None and not args.acceptInferred and declared:
        log.info("Metadata (target, condition) declared by the manifest for every sample; it replaces the review stop. "
                 "An agent-drafted manifest must have been confirmed by the user.")
    if args.sampleSheet is None and not args.acceptInferred and not declared:
        print_inferred(df)
        log.warning("Sample metadata is inferred from names. Review %s, save it as a sample sheet, and rerun with --sampleSheet (or --acceptInferred to accept it as is).", run / "inputs" / "sampleSheet.draft.tsv")
        return EXIT_REVIEW
    if args.sampleSheet is None and not declared:
        print_inferred(df)
        log.warning("Proceeding with INFERRED metadata (--acceptInferred); this is recorded in run_parameters.json.")
    params = {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()}
    params["versions"] = versions()
    params["metadata_source"] = ("reviewed sample sheet" if args.sampleSheet else "manifest (declared target and condition)" if declared
                                 else "inferred from names (accepted)")
    params["input_route"] = report.get("input_route")
    pc.write_json(run / "run_parameters.json", params)
    samples = run / "inputs" / "samples.tsv"

    # 2. first assessment (controls resolution for the signal stage)
    asd1 = run / "assessment" / "pass1"
    pqc_assess.main(["--samples", str(samples), "--outDir", str(asd1), "--thresholds", str(thr)] + (["--genome", args.genome] if args.genome else []) + (["--expectedPeakCounts", str(args.expectedPeakCounts)] if args.expectedPeakCounts else []))

    # 3. replicate reproducibility
    rargs = ["--samples", str(samples), "--outDir", str(run / "replicates"), "--assessment", str(asd1 / "assessment.json"), "--thresholds", str(thr), "--labelMode", args.labelMode,
             "--genomeFraction", str(args.genomeFraction), "--seed", str(args.seed), "--threads", str(args.threads)]
    for flag, val in (("--binSize", args.binSize), ("--chroms", args.chroms), ("--blacklistBed", args.blacklistBed)):
        if val:
            rargs += [flag, str(val)]
    if args.skipSignal:
        rargs.append("--skipSignal")
    if args.noCache:
        rargs.append("--noCache")
    for flag, val in (("--chiprScript", args.chiprScript), ("--chiprBinDir", args.chiprBinDir)):
        if val:
            rargs += [flag, str(val)]
    if args.noChipr:
        rargs.append("--noChipr")
    pqc_replicates.main(rargs)

    # 4. optional chromatin context
    cargs = None
    if args.stateBed:
        cargs = ["--samples", str(samples), "--outDir", str(run / "context"), "--stateBed", str(args.stateBed), "--stateScheme", args.stateScheme, "--cellType", args.cellType, "--thresholds", str(thr)]
        for flag, val in (("--stateNames", args.stateNames), ("--expectedStates", args.expectedStates)):
            if val:
                cargs += [flag, str(val)]
        pqc_context.main(cargs)

    # 5. final assessment with signal profile, replicates and context
    fargs = ["--samples", str(samples), "--outDir", str(run / "assessment"), "--thresholds", str(thr)]
    if (run / "replicates" / "signal_profile.tsv").is_file():
        fargs += ["--signalProfile", str(run / "replicates" / "signal_profile.tsv")]
    if (run / "replicates" / "replicates.json").is_file():
        fargs += ["--replicates", str(run / "replicates" / "replicates.json")]
    if args.stateBed:
        fargs += ["--context", str(run / "context" / "context.json")]
    if args.genome:
        fargs += ["--genome", args.genome]
    if args.expectedPeakCounts:
        fargs += ["--expectedPeakCounts", str(args.expectedPeakCounts)]
    pqc_assess.main(fargs)

    # 6. report
    summary = pqc_report.build(run, args.publishDir)
    log.info("Done. Report: %s", summary["files"]["html"])
    log.info("Verdicts: %s", summary["verdict_counts"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
