#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: mbench.py
# Description:
# CLI driver of the CAB-aiSkills methylation-benchmark skill.
#########################################################################
"""mbench: benchmark two or more DNA-methylation profiling arms (pipelines, protocols, kits) on the same samples.

Subcommands:
    reference       Build the reference CpG index and genomic-context annotation (once per genome build).
    ingest          Project each design row's CpG calls onto the reference; read library metrics and M-bias.
    export-twistbfx Write a TwistBFX-style delivery view of an ingested arm (for methylation-qc-evaluation).
    compute         Compute all benchmark tables and curve data.
    plots           Render publication figures (PNG 300 dpi + PDF).
    report          Write the self-contained HTML report and Markdown summary.
    all             compute + plots + report.

Exit status: 0 success, 2 invalid inputs.
"""

from __future__ import annotations

import argparse
import json
import logging
import multiprocessing
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

if __name__ == "__main__":
    # Re-exec inside the persistent skill environment (~/.cache/cursor-skills/methylation-benchmark/)
    # before the scientific imports below; METHYLATION_BENCHMARK_SKIP_ENV_BOOTSTRAP=1 bypasses this.
    from skill_env import bootstrap  # noqa: E402

    bootstrap()

from mbench_common import LOG, PRIMARY_CHROMS_HUMAN, PRIMARY_CHROMS_MOUSE, BenchInputError, save_counts, setup_logging, write_json  # noqa: E402
import mbench_ingest as ing  # noqa: E402
import mbench_reference as ref  # noqa: E402

VERSION = "0.4.0"
SKILL_NAME = "methylation-benchmark"


def cmd_reference(a: argparse.Namespace) -> None:
    """Build the reference (see mbench_reference.build_reference).

    Args:
        a (argparse.Namespace): Parsed arguments.

    Returns:
        None.
    """
    chroms = a.chroms.split(",") if a.chroms else (PRIMARY_CHROMS_MOUSE if a.genome.startswith("mm") else PRIMARY_CHROMS_HUMAN)
    ref.build_reference(Path(a.fasta), Path(a.refDir), chroms, Path(a.cgi), Path(a.rmsk), Path(a.gtf),
                        Path(a.ccre) if a.ccre else None, a.genome)


def worker_logging(verbose: bool, log_file: str | None) -> None:
    """Initializer of spawned ingest workers: same log format, level and log file as the parent.

    Args:
        verbose (bool): DEBUG instead of INFO.
        log_file (str | None): Parent's ``<runDir>/logs/mbench.log`` or None.

    Returns:
        None.
    """
    setup_logging(verbose, Path(log_file) if log_file else None)


def ingest_one(args: tuple) -> dict:
    """Worker: ingest one design row (counts, library metrics, M-bias).

    Args:
        args (tuple): (row dict, reference dir, output dir).

    Returns:
        dict: Provenance metadata of the projection.
    """
    row, ref_dir, out = args
    row = pd.Series(row)
    chroms, offsets, pos = ref.load_reference(Path(ref_dir))
    nm, nu, meta = ing.ingest_counts(row, chroms, offsets, pos)
    lib = ing.library_metrics(row)
    warn = ing.inversion_check(row, lib, nm, nu)
    if warn:
        LOG.warning(warn)
        meta["inversion_warning"] = warn
    on_idx = meta["calls_total"] - meta.get("calls_other_contigs", 0)
    if on_idx and meta["calls_off_reference"] / on_idx > 0.05:
        cw = (f"{row['ARM']}/{row['SAMPLE_KEY']}: {100 * meta['calls_off_reference'] / on_idx:.1f}% of calls on indexed "
              f"chromosomes are not at a reference CpG (C or G); check the coordinate basis (0- vs 1-based), the genome "
              f"build and the adapter")
        LOG.warning(cw)
        meta["coordinate_warning"] = cw
    stem = row["COUNTS_ID"]
    save_counts(Path(out) / "counts" / f"{stem}.npz", nm, nu, meta)
    mb, bounds = ing.mbias_table(row)
    write_json(Path(out) / "library" / f"{stem}.json", lib)
    if mb is not None:
        mb.to_csv(Path(out) / "mbias" / f"{stem}.tsv", sep="\t", index=False)
        write_json(Path(out) / "mbias" / f"{stem}.bounds.json", bounds)
    LOG.info("ingested %s/%s: %s", row["ARM"], row["SAMPLE_KEY"], {k: meta[k] for k in meta if k.startswith("calls")})
    return meta


def cmd_ingest(a: argparse.Namespace) -> None:
    """Ingest all (or selected) design rows in parallel.

    Args:
        a (argparse.Namespace): Parsed arguments.

    Returns:
        None.
    """
    design = ing.load_design(Path(a.design))
    out = Path(a.outDir)
    for sub in ("counts", "library", "mbias"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    rows = design
    if a.arm:
        rows = rows[rows["ARM"] == a.arm]
    if a.sampleKey:
        rows = rows[rows["SAMPLE_KEY"].isin(a.sampleKey.split(","))]
    pending = [r for r in rows.to_dict("records")
            if a.force or not (out / "counts" / f"{r['COUNTS_ID']}.npz").exists()]
    LOG.info("ingesting %d of %d rows with %d workers", len(pending), len(rows), a.workers)
    # spawn, not fork: a forked worker deadlocks inside polars when the parent has already started polars' thread
    # pool (fork copies the locks but not the threads). Spawned workers rebuild the parent's logging.
    log_file = next((h.baseFilename for h in logging.getLogger().handlers if isinstance(h, logging.FileHandler)), None)
    with ProcessPoolExecutor(max_workers=a.workers, mp_context=multiprocessing.get_context("spawn"),
                             initializer=worker_logging,
                             initargs=(logging.getLogger().level <= logging.DEBUG, log_file)) as ex:
        metas = list(ex.map(ingest_one, [(r, a.refDir, str(out)) for r in pending]))
    log = out / "ingest_log.jsonl"
    with open(log, "a") as fh:
        for m in metas:
            fh.write(json.dumps({**m, "time_utc": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")}) + "\n")


def cmd_export_twistbfx(a: argparse.Namespace) -> None:
    """Write a TwistBFX-style delivery view of one arm so methylation-qc-evaluation can read it.

    Written: METHYLATION/Coverage_bdgProc/<id>_CpG.processed.bedGraph.gz (covered reference CpGs, strands merged),
    STATS/metadata_summary_table.tsv (library metrics mapped to TwistBFX column names; CpG methylation and depth
    recomputed from the counts), STATS/MBias/<id>_mbiasData.tsv and <id>_mbias.log (inclusion bounds), and a README
    stating that the view is derived. BAMs are not linked.

    Args:
        a (argparse.Namespace): Parsed arguments.

    Returns:
        None.
    """
    import gzip

    design = ing.load_design(Path(a.design))
    rows = design[design["ARM"] == a.arm]
    if rows.empty:
        raise BenchInputError(f"arm {a.arm} not in design")
    chroms, offsets, pos = ref.load_reference(Path(a.refDir))
    work, view = Path(a.workDir), Path(a.viewDir)
    (view / "METHYLATION" / "Coverage_bdgProc").mkdir(parents=True, exist_ok=True)
    (view / "STATS" / "MBias").mkdir(parents=True, exist_ok=True)
    chrom_arr = np.repeat(np.array(chroms), np.diff(offsets))
    nuclear = ~np.isin(chrom_arr, ["chrM"])
    summary = []
    for _, r in rows.iterrows():
        from mbench_common import load_counts
        nm, nu, _ = load_counts(work / "counts" / f"{r['COUNTS_ID']}.npz")
        d = nm.astype(np.int64) + nu
        cov = d > 0
        bg = view / "METHYLATION" / "Coverage_bdgProc" / f"{r['SAMPLE_ID']}_CpG.processed.bedGraph.gz"
        if a.force or not bg.exists():
            df = pd.DataFrame({"chrom": chrom_arr[cov], "start": pos[cov], "end": pos[cov] + 2,
                               "pct": np.round(100 * nm[cov] / d[cov], 2), "nM": nm[cov], "nU": nu[cov]})
            with gzip.open(bg, "wt", compresslevel=3) as fh:
                df.to_csv(fh, sep="\t", header=False, index=False)
        lib = json.loads((work / "library" / f"{r['COUNTS_ID']}.json").read_text())
        nuc = nuclear & cov
        summary.append({
            "sample": r["SAMPLE_ID"], "number_of_raw_reads": lib.get("raw_reads"),
            "number_of_reads_after_trimming": lib.get("reads_after_trimming"),
            "raw_reads_mapped": lib.get("mapped_reads"), "raw_mapping_rate": lib.get("mapping_rate_pct"),
            "properly_paired_reads": lib.get("properly_paired_pct"),
            "picard_duplication_rate": lib.get("duplication_fraction"), "duplication_rate": lib.get("duplication_fraction"),
            "mapped_to_chrM_prc": lib.get("chrM_pct"), "average_insert_size": lib.get("insert_size_mean"),
            "average_read_length": lib.get("read_length_mean"), "sequencing_depth": lib.get("delivered_depth"),
            "methylation_percentage_CpG_all": round(100 * nm[cov].sum() / max(d[cov].sum(), 1), 2),
            "methylation_percentage_CpG_nuclear": round(100 * nm[nuc].sum() / max(d[nuc].sum(), 1), 2),
            "methylation_percentage_CpG_chrM": round(100 * nm[~nuclear].sum() / max(d[~nuclear].sum(), 1), 2),
            "methylation_percentage_nonCpG": lib.get("noncpg_meth_pct"), "conversion_efficiency_nonCpG": "n/a"})
        mb = work / "mbias" / f"{r['COUNTS_ID']}.tsv"
        if mb.exists():
            t = pd.read_csv(mb, sep="\t")
            t.to_csv(view / "STATS" / "MBias" / f"{r['SAMPLE_ID']}_mbiasData.tsv", sep="\t", index=False,
                     header=["Strand", "Read", "Position", "nMethylated", "nUnmethylated"])
            bj = json.loads((work / "mbias" / f"{r['COUNTS_ID']}.bounds.json").read_text())
            if bj:
                opts = " ".join(f"--{k} {','.join(str(x) for x in v)}" for k, v in bj.items())
                (view / "STATS" / "MBias" / f"{r['SAMPLE_ID']}_mbias.log").write_text(
                    f"Parsed inclusion options: {opts}\n# derived by mbench export-twistbfx from the pipeline's own "
                    f"trimming bounds (not a MethylDackel run)\n")
    pd.DataFrame(summary).to_csv(view / "STATS" / "metadata_summary_table.tsv", sep="\t", index=False, na_rep="NA")
    (view / "README.md").write_text(
        f"# Derived TwistBFX-style view of arm `{a.arm}`\n\nWritten {datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ} by "
        f"mbench {VERSION} export-twistbfx from `{work}` (design `{a.design}`).\n\n"
        "- CpG tables are the arm's own calls projected onto the reference CpG index (strands merged).\n"
        "- `STATS/metadata_summary_table.tsv` maps the arm's library metrics to TwistBFX column names; global CpG "
        "methylation is recomputed from the projected counts; `sequencing_depth` = aligned bases (with duplicates) / "
        "primary genome length.\n- No BAMs, Picard insert/GC metrics, non-CpG calls or spike-in tables are present.\n")
    LOG.info("wrote TwistBFX view for %s at %s", a.arm, view)


def cmd_study(a: argparse.Namespace) -> None:
    """Run ``study plan|run|summarize`` (see ``mbench_study``).

    Args:
        a (argparse.Namespace): Parsed arguments.

    Returns:
        None.

    Raises:
        BenchInputError: Invalid study sheet, config or plan.
    """
    import mbench_study as ms
    try:
        ms.main_study(a)
    except ms.StudyError as e:
        raise BenchInputError(str(e)) from e


def cmd_compute(a: argparse.Namespace) -> None:
    """Compute all benchmark tables (``<outDir>/tables``) and curve data (``<outDir>/data/bench_data.json``).

    Args:
        a (argparse.Namespace): Parsed arguments.

    Returns:
        None.
    """
    import mbench_compute as cmp

    design = ing.load_design(Path(a.design))
    chroms, offsets, pos = ref.load_reference(Path(a.refDir))
    ctx = ref.load_context(Path(a.refDir))
    work, out = Path(a.workDir), Path(a.outDir)
    (out / "tables").mkdir(parents=True, exist_ok=True)
    b = cmp.Bench(design, work / "counts", chroms, offsets, ctx)
    if a.referenceArm and a.referenceArm not in b.arms:
        raise BenchInputError(f"--referenceArm {a.referenceArm} not among arms {b.arms}")
    if a.regions:
        mask, label = cmp.regions_mask(chroms, offsets, pos, Path(a.regions))
        b.restrict(mask, label)
    if a.thinTo:
        if a.thinTo != "auto":
            try:
                float(a.thinTo)
            except ValueError:
                raise BenchInputError(f"--thinTo must be a number or 'auto', got {a.thinTo}")
        skip = tuple(x for x in (a.thinSkipArms or "").split(",") if x)
        cmp_thin = b.thin_to(a.thinTo, cmp.RNG_SEED + 7, skip)
        cmp_thin.to_csv(out / "tables" / "thinning.tsv", sep="\t", index=False)
    pairs = cmp.arm_pairs(b, a.referenceArm)
    bp = cmp.pool_by_group(b) if a.pairBy == "group" else b
    lib = {}
    for key in b.keys(None):
        p = work / "library" / f"{b.stem[key]}.json"
        lib[key] = json.loads(p.read_text()) if p.exists() else {}
    ss, ss_curves = cmp.sample_arm_stats(b, a.minCov)
    libtab = cmp.library_table(design, lib, ss)
    libtab.to_csv(out / "tables" / "sample_arm_metrics.tsv", sep="\t", index=False)
    deltas = cmp.metric_deltas(libtab, pairs)
    deltas.to_csv(out / "tables" / "metric_deltas.tsv", sep="\t", index=False)
    pw, thr, pw_curves = cmp.pairwise_stats(bp, pairs, a.depthMatch)
    pw.to_csv(out / "tables" / "pairwise_concordance.tsv", sep="\t", index=False)
    thr.to_csv(out / "tables" / "concordance_by_threshold.tsv", sep="\t", index=False)
    ctx_t, ctx_p = cmp.context_stats(b, pairs, a.minCov)
    if a.pairBy == "group":
        ctx_p = cmp.context_stats(bp, pairs, a.minCov)[1]
    ctx_t.to_csv(out / "tables" / "context_metrics.tsv", sep="\t", index=False)
    ctx_p.to_csv(out / "tables" / "context_concordance.tsv", sep="\t", index=False)
    prof = cmp.profile_stats(b, a.minCov, a.geneFlank, a.geneFlankBins, a.geneBodyBins)
    cross = cmp.cross_sample(b, 10)
    rep = cmp.replicate_stats(b)
    rep.to_csv(out / "tables" / "replicate_concordance.tsv", sep="\t", index=False)
    cvw = cmp.cross_vs_within(b, pairs)
    cvw.to_csv(out / "tables" / "protocol_vs_replicate.tsv", sep="\t", index=False)
    mb = {}
    for key in b.keys(None):
        t = work / "mbias" / f"{b.stem[key]}.tsv"
        if t.exists():
            mb[key] = (pd.read_csv(t, sep="\t"), json.loads((work / "mbias" / f"{b.stem[key]}.bounds.json").read_text()))
    mbs, mb_curves = cmp.mbias_stats(mb)
    mbs.to_csv(out / "tables" / "mbias_summary.tsv", sep="\t", index=False)
    meta = {"version": VERSION, "run_utc": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"), "mode": a.mode,
            "arms": b.arms, "reference_arm": a.referenceArm, "pairs": pairs, "min_cov": a.minCov,
            "n_cpg_nuclear": int(b.nuclear.sum()), "gene_profile": prof["gene_body"]["layout"],
            "depth_match": a.depthMatch, "regions": b.universe["regions"], "thin_to": b.universe["thin_to"],
            "thin_skip_arms": a.thinSkipArms,
            "pair_by": a.pairBy, "pooled_design_rows": bp.design.to_dict("records") if a.pairBy == "group" else None,
            "design": str(Path(a.design).resolve()), "work_dir": str(work.resolve()),
            "ref_dir": str(Path(a.refDir).resolve()), "title": a.title,
            "reference_manifest": json.loads((Path(a.refDir) / "reference_manifest.json").read_text()),
            "design_rows": design.to_dict("records"), "projection": {"|".join(k): v for k, v in b.meta.items()}}
    write_json(out / "data" / "bench_data.json", {"meta": meta, "sample_curves": ss_curves, "pair_curves": pw_curves,
                                                   "profiles": prof, "cross_sample": cross, "mbias": mb_curves})
    LOG.info("compute done: %s", out)


def build_parser() -> argparse.ArgumentParser:
    """Command-line interface.

    Returns:
        argparse.ArgumentParser: Parser with all subcommands.
    """
    p = argparse.ArgumentParser(prog="mbench.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--version", action="version", version=VERSION)
    p.add_argument("--runDir", default=None,
                   help="run directory of this skill run; the log is also written to <runDir>/logs/mbench.log "
                        "(default: stderr only; the run recorder captures stderr)")
    sp = p.add_subparsers(dest="cmd", required=True)

    r = sp.add_parser("reference", help="build CpG index + context annotation")
    r.add_argument("--fasta", required=True)
    r.add_argument("--refDir", required=True)
    r.add_argument("--genome", required=True, help="label, e.g. hg38")
    r.add_argument("--cgi", required=True, help="UCSC cpgIslandExt.txt.gz or BED")
    r.add_argument("--rmsk", required=True, help="UCSC rmsk.txt.gz or BED with class")
    r.add_argument("--gtf", required=True, help="GENCODE GTF")
    r.add_argument("--ccre", default=None, help="ENCODE SCREEN cCRE BED")
    r.add_argument("--chroms", default=None, help="comma list (default: primary chromosomes of the genome)")
    r.set_defaults(fn=cmd_reference)

    i = sp.add_parser("ingest", help="project CpG calls and read library metrics")
    i.add_argument("--design", required=True)
    i.add_argument("--refDir", required=True)
    i.add_argument("--outDir", required=True, help="work directory (counts/, library/, mbias/)")
    i.add_argument("--workers", type=int, default=4)
    i.add_argument("--arm", default=None)
    i.add_argument("--sampleKey", default=None, help="comma list")
    i.add_argument("--force", action="store_true")
    i.set_defaults(fn=cmd_ingest)

    e = sp.add_parser("export-twistbfx", help="TwistBFX-style delivery view of one arm for methylation-qc-evaluation")
    e.add_argument("--design", required=True)
    e.add_argument("--refDir", required=True)
    e.add_argument("--workDir", required=True)
    e.add_argument("--arm", required=True)
    e.add_argument("--viewDir", required=True)
    e.add_argument("--force", action="store_true")
    e.set_defaults(fn=cmd_export_twistbfx)

    st = sp.add_parser("study", help="many question-specific benchmarks from one library sheet + JSON study config")
    ssp = st.add_subparsers(dest="studyCmd", required=True)
    sp_plan = ssp.add_parser("plan", help="write the canonical ingest design, one design per question and study_plan.json")
    sp_plan.add_argument("--sheet", required=True, help="study sheet: one row per library (LIB_ID, PROTOCOL, BIOSAMPLE, ...)")
    sp_plan.add_argument("--config", required=True, help="study config JSON (questions)")
    sp_plan.add_argument("--studyDir", required=True, help="output root of the study")
    sp_plan.add_argument("--refDir", required=True)
    sp_plan.add_argument("--workDir", required=True, help="shared ingest work directory (counts/)")
    sp_run = ssp.add_parser("run", help="ingest once, then run every question (windows questions in-process)")
    sp_run.add_argument("--studyDir", required=True)
    sp_run.add_argument("--only", default=None, help="comma list of step names (ingest and/or question names)")
    sp_run.add_argument("--skipIngest", action="store_true", help="counts already present in workDir")
    sp_run.add_argument("--dryRun", action="store_true", help="write and print study_commands.sh only (for a batch scheduler)")
    sp_sum = ssp.add_parser("summarize", help="cross-question tables, figures and study_summary.md")
    sp_sum.add_argument("--studyDir", required=True)
    for x in (sp_plan, sp_run, sp_sum):
        x.set_defaults(fn=cmd_study)

    for name, fn in (("compute", cmd_compute), ("plots", None), ("report", None), ("all", None)):
        c = sp.add_parser(name)
        c.add_argument("--design", required=True)
        c.add_argument("--refDir", required=True)
        c.add_argument("--workDir", required=True)
        c.add_argument("--outDir", required=True)
        c.add_argument("--mode", choices=("pipeline", "protocol"), default="pipeline",
                       help="pipeline = same reads, different processing; protocol = different libraries")
        c.add_argument("--referenceArm", default=None, help="arm used as A in every pair (default: all pairs)")
        c.add_argument("--minCov", type=int, default=5, help="coverage for site-level methylation statistics")
        c.add_argument("--geneFlank", type=int, default=2000, help="gene-body profile: flank length in bp (max 5000)")
        c.add_argument("--geneFlankBins", type=int, default=20, help="gene-body profile: bins per flank")
        c.add_argument("--geneBodyBins", type=int, default=50, help="gene-body profile: bins for the scaled body")
        c.add_argument("--depthMatch", action="store_true", help="add depth-matched (binomial thinning) concordance")
        c.add_argument("--regions", default=None,
                       help="BED: restrict every statistic to CpGs inside these intervals (e.g. a capture panel when "
                            "capture and whole-genome arms are compared)")
        c.add_argument("--thinTo", default=None,
                       help="binomially down-sample every vector to this mean CpG depth over the universe before any "
                            "statistic ('auto' = shallowest ROLE=sample vector); vectors below it stay as they are")
        c.add_argument("--thinSkipArms", default=None,
                       help="comma list of arms left at native depth by --thinTo and ignored for 'auto' (e.g. a "
                            "low-depth public reference arm)")
        c.add_argument("--pairBy", choices=("sample", "group"), default="sample",
                       help="pair arms by SAMPLE_KEY (default) or pool the replicate libraries of each (ARM, GROUP) "
                            "and pair by GROUP (protocol mode with replicates)")
        c.add_argument("--title", default="DNA methylation benchmark")
        c.set_defaults(fn=fn, name=name)
    return p


def main(argv: list[str] | None = None) -> int:
    """Entry point.

    Args:
        argv (list[str] | None): Arguments (default sys.argv).

    Returns:
        int: Exit status.
    """
    a = build_parser().parse_args(argv)
    log_file = Path(a.runDir).resolve() / "logs" / "mbench.log" if a.runDir else None
    setup_logging(a.verbose, log_file)
    LOG.info("%s mbench %s: %s", SKILL_NAME, VERSION, " ".join([Path(sys.argv[0]).name] + (argv if argv is not None else sys.argv[1:])))
    LOG.info("cwd %s; python %s; numpy %s; pandas %s", Path.cwd(), sys.version.split()[0], np.__version__, pd.__version__)
    if log_file:
        LOG.info("log file: %s", log_file)
    try:
        if a.cmd in ("plots", "report", "all"):
            import mbench_plots as pl
            import mbench_report as rp
            if a.cmd == "all":
                cmd_compute(a)
            if a.cmd in ("plots", "all"):
                pl.render_all(Path(a.outDir))
            if a.cmd in ("report", "all"):
                rp.write_report(Path(a.outDir))
        else:
            a.fn(a)
    except BenchInputError as e:
        LOG.error("input error: %s", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
