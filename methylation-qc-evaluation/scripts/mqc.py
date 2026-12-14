#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: mqc.py
# Description:
# Per-sample QC evaluation of DNA methylation sequencing (bisulfite, EM-seq, TAPS, Illumina 5-base), any pipeline.
#########################################################################
"""Per-sample QC evaluation of DNA methylation sequencing (BS-seq/WGBS/RRBS/capture, EM-seq, TAPS, Illumina 5-base).

Inputs come from any pipeline: a CAB TwistBFX-style delivery is auto-detected (--deliveryDir + --sampleSheet); every other
layout (nf-core/methylseq Bismark or bwa-meth, Bismark, MethylDackel, Biscuit, MultiQC, Picard, Qualimap, own tables) is
described by a reviewed --manifest plus optional --metricsTable files and --columnRenames (references/input-contract.md).

Subcommands
  propose-sheet     --deliveryDir D --out sheet.tsv          DRAFT sample sheet for a TwistBFX-style delivery (review it)
  propose-manifest  --deliveryDir D --out manifest.tsv       DRAFT manifest from recognisable file names (review it)
  inventory         (--deliveryDir D --sampleSheet S | --manifest M) --out T   which QC tests are available, derivable, missing
  evaluate          (--deliveryDir D --sampleSheet S | --manifest M [--deliveryDir BASE]) --rules assets/rules.json --outDir O

Sample sheet / manifest: ID, GROUP, PROTOCOL (bs|emseq|taps|5base), SCOPE (wgs|targeted) required; NAME, ROLE, INCLUDED,
PAIRED, EXPECTED_CPG_MIN/MAX, CH_METHYLATION_EXPECTED, INVERTED optional; a manifest adds per-sample file columns.
Exit status: 0 success, 2 inconsistent or invalid inputs.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
if __name__ == "__main__":  # re-exec inside the persistent skill environment before importing numpy/pandas
    from skill_env import bootstrap

    bootstrap()

import argparse  # noqa: E402
import json  # noqa: E402
import logging  # noqa: E402
import shlex  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from importlib import metadata  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import mqc_assess as assess  # noqa: E402
import mqc_generic as gen  # noqa: E402
import mqc_inputs as inp  # noqa: E402
import mqc_metrics as met  # noqa: E402
import mqc_plots as plots  # noqa: E402
import mqc_reference as ref  # noqa: E402
import mqc_report as report_mod  # noqa: E402
from mqc_common import SKILL_NAME, SKILL_VERSION, QCInputError, is_missing, load_rules, sha256  # noqa: E402

LOG = logging.getLogger("mqc")
PAIR_COLUMNS = ["a", "b", "shared_sites", "pearson", "mean_abs_diff_pp"]


def package_version(pkg: str) -> str:
    """Installed version of a Python package.

    Args:
        pkg (str): Distribution name.

    Returns:
        str: Version or ``unknown``.
    """
    try:
        return metadata.version(pkg)
    except metadata.PackageNotFoundError:
        return "unknown"


def file_signature(paths: list[Path]) -> list[list]:
    """Cache signature of files (path, size, mtime in ns).

    Args:
        paths (list[Path]): Files.

    Returns:
        list[list]: One [path, size, mtime_ns] per file.
    """
    return [[str(p), p.stat().st_size, p.stat().st_mtime_ns] for p in paths]


def configure_logging(out: Path | None) -> Path | None:
    """Log to stderr and, when an output directory is given, to ``<out>/logs/mqc.log``.

    Args:
        out (Path | None): Output directory.

    Returns:
        Path | None: Log file path.
    """
    LOG.setLevel(logging.INFO)
    for h in list(LOG.handlers):
        LOG.removeHandler(h)
        h.close()
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    LOG.addHandler(console)
    LOG.propagate = False
    if out is None:
        return None
    log_path = out / "logs" / "mqc.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setFormatter(logging.Formatter("###\t[%(asctime)s] %(filename)s:%(lineno)d: %(funcName)s %(levelname)s: %(message)s"))
    LOG.addHandler(fh)
    return log_path


def append_command_log(out: Path, argv: list[str]) -> None:
    """Append the exact invocation to ``<out>/logs/commands.log`` (skipped inside a run-recorder directory).

    The run recorder (scripts/record_run.py) owns ``logs/commands.log`` of its run directory and validates it against its
    structured logs, so when ``out`` is a recorder run directory the invocation is only written to the script log.

    Args:
        out (Path): Output directory.
        argv (list[str]): Command-line arguments.

    Returns:
        None.
    """
    line = " ".join(shlex.quote(a) for a in [sys.executable, str(Path(__file__).resolve()), *argv])
    if (out / ".run-state.json").exists():
        LOG.info("output directory is a run-recorder directory; command recorded there by record_run.py")
        return
    path = out / "logs" / "commands.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(f"[{datetime.now(timezone.utc).isoformat()}]\n{line}\n\n")


def load_inputs(args) -> tuple[pd.DataFrame, gen.Delivery]:
    """Detect the input layout and load the reviewed sheet plus every metric source.

    Args:
        args (argparse.Namespace): Parsed CLI arguments (deliveryDir, sampleSheet, manifest, metricsTable, columnRenames).

    Returns:
        tuple: (validated sheet, mqc_generic.Delivery).

    Raises:
        QCInputError: When the layout cannot be determined or inputs are malformed.
    """
    renames = gen.load_column_renames(args.columnRenames)
    tables = list(args.metricsTable or [])
    for t in tables:
        if not Path(t).is_file():
            raise QCInputError(f"metrics table not found: {t}")
    if args.manifest:
        sheet, dl = inp.load_generic(args.manifest, args.deliveryDir, tables, renames)
    else:
        if args.deliveryDir is None or args.sampleSheet is None:
            raise QCInputError("give --deliveryDir with --sampleSheet (CAB TwistBFX-style delivery) or --manifest (any pipeline)")
        delivery = Path(args.deliveryDir).resolve()
        if inp.twistbfx_stats_dir(delivery) is None:
            inp.find_stats_dir(delivery)  # raises with advice to build a manifest
        sheet = inp.load_sample_sheet(args.sampleSheet)
        dl = inp.load_twistbfx(delivery, list(sheet.index), tables, renames)
        dl.hashed.append(Path(args.sampleSheet))
    for line in dl.notes:
        LOG.info(line)
    return sheet, dl


def derive_cpg(dl: gen.Delivery, sheet: pd.DataFrame, out: Path, chroms: set[str] | None, min_cov: int) -> tuple[dict, pd.DataFrame, int, dict]:
    """CpG statistics per sample, pairwise concordance and the union site count; cached in ``out/derived`` by file signature.

    Args:
        dl (mqc_generic.Delivery): Loaded inputs.
        sheet (pd.DataFrame): Validated sheet.
        out (Path): Output directory.
        chroms (set[str] | None): Chromosome subset.
        min_cov (int): Minimum reads in both samples for concordance.

    Returns:
        tuple: (stats per sample, pairs DataFrame, union site count, sample -> read succeeded).
    """
    files = {s: dl.files[s]["cpg_processed"] for s in sheet.index}
    usable = [s for s in sheet.index if files[s] and sheet.loc[s, "ROLE"] == "sample"]  # control-only libraries are not part of the CpG cohort
    derived_dir = out / "derived"
    derived_dir.mkdir(parents=True, exist_ok=True)
    cache_path = derived_dir / "cpg_cache.json"
    sig = {"files": {s: file_signature(files[s][:1]) for s in usable}, "chroms": sorted(chroms) if chroms else None, "min_cov": min_cov,
           "inverted": {s: sheet.loc[s, "INVERTED"] for s in usable}, "formats": {s: dl.cpg_format.get(s, "bedgraph") for s in usable}}
    if cache_path.exists():
        cached = json.loads(cache_path.read_text())
        if cached.get("sig") == sig:
            LOG.info("derived CpG statistics reused from cache")
            return cached["stats"], pd.DataFrame(cached["pairs"], columns=PAIR_COLUMNS), cached["union"], {s: True for s in usable}
    tables, stats, union = {}, {}, np.array([], dtype=np.int64)
    ok = {}
    for s in usable:
        fmt = dl.cpg_format.get(s, "bedgraph")
        LOG.info(f"reading CpG table of {s} ({fmt}): {files[s][0]}")
        try:
            tables[s] = gen.read_cpg_table(files[s][0], fmt, chroms, sheet.loc[s, "INVERTED"] == "yes")
            stats[s] = met.cpg_stats(tables[s])
            ok[s] = True
        except Exception as exc:  # noqa: BLE001  (a broken table is reported as DERIVED_FAILED, the run goes on)
            LOG.warning(f"CpG table of {s} could not be read: {exc}")
            ok[s] = False
    cidx = {c: i for i, c in enumerate(sorted({c for t in tables.values() for c in t["chrom"].astype(str).unique()}))}
    for t in tables.values():
        union = np.union1d(union, met.site_keys(t, cidx))
    pairs = met.pairwise_concordance(tables, min_cov) if len(tables) > 1 else pd.DataFrame(columns=PAIR_COLUMNS)
    cache_path.write_text(json.dumps({"sig": sig, "stats": stats, "pairs": pairs.to_dict("records"), "union": int(union.size)}))
    return stats, pairs, int(union.size), ok


def context_task(task: tuple) -> tuple:
    """Worker for ``derive_context``: count one CHG or CHH bedGraph (module level so a process pool can pickle it).

    Args:
        task (tuple): (sample, context, path, chroms, inverted).

    Returns:
        tuple: (sample, context, counts dict or None, error message or None).
    """
    s, ctx, path, chroms, inverted = task
    try:
        return s, ctx, gen.context_counts(Path(path), chroms, inverted), None
    except Exception as exc:  # noqa: BLE001  (reported per sample as DERIVED_FAILED)
        return s, ctx, None, str(exc)


def derive_context(dl: gen.Delivery, sheet: pd.DataFrame, out: Path, chroms: set[str] | None, threads: int) -> tuple[dict, dict]:
    """CHG and CHH methylation per sample from the per-context bedGraphs; cached in ``out/derived`` by file signature.

    Each file is streamed once (a WGS CHH bedGraph has billions of rows: about 20-30 min of CPU per 45x WGS sample and
    context pair with pigz); ``threads`` files are read in parallel. Control-only libraries are included (their non-CpG level is shown).

    Args:
        dl (mqc_generic.Delivery): Loaded inputs.
        sheet (pd.DataFrame): Validated sheet.
        out (Path): Output directory.
        chroms (set[str] | None): Chromosome subset.
        threads (int): Files read in parallel (processes).

    Returns:
        tuple: (sample -> {"CHG": counts, "CHH": counts}, sample -> derivation succeeded). Samples without both files are absent.
    """
    files = {s: (dl.files[s].get("chg"), dl.files[s].get("chh")) for s in sheet.index}
    usable = [s for s in sheet.index if files[s][0] and files[s][1]]
    if not usable:
        return {}, {}
    derived_dir = out / "derived"
    derived_dir.mkdir(parents=True, exist_ok=True)
    cache_path = derived_dir / "context_cache.json"
    sig = {"files": {s: file_signature([files[s][0][0], files[s][1][0]]) for s in usable}, "chroms": sorted(chroms) if chroms else None,
           "inverted": {s: sheet.loc[s, "INVERTED"] for s in usable}, "exclude": gen.CONTEXT_EXCLUDE_RE.pattern}
    if cache_path.exists():
        cached = json.loads(cache_path.read_text())
        if cached.get("sig") == sig:
            LOG.info("derived CHG/CHH statistics reused from cache")
            return cached["counts"], cached["ok"]
    tasks = [(s, ctx, str(files[s][i][0]), chroms, sheet.loc[s, "INVERTED"] == "yes") for s in usable for i, ctx in enumerate(("CHG", "CHH"))]
    LOG.info(f"reading {len(tasks)} CHG/CHH bedGraphs with {threads} worker(s); a WGS CHH file takes minutes")
    results = []
    if threads > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=threads) as pool:
            results = list(pool.map(context_task, tasks))
    else:
        results = [context_task(t) for t in tasks]
    counts, ok = {}, {s: True for s in usable}
    for s, ctx, c, err in results:
        if err:
            LOG.warning(f"{ctx} bedGraph of {s} could not be read: {err}")
            ok[s] = False
        else:
            counts.setdefault(s, {})[ctx] = c
            LOG.info(f"{s} {ctx}: {c['pct']:.3f}% methylated ({c['meth'] + c['unmeth']:,} calls; {c['excluded_calls']:,} calls on chrM/control contigs left out)")
    counts = {s: d for s, d in counts.items() if ok[s]}
    cache_path.write_text(json.dumps({"sig": sig, "counts": counts, "ok": ok}))
    return counts, ok


def control_outlier_note(ctrl_rows: list[dict], sheet: pd.DataFrame, min_dev_pp: float = 20.0) -> str | None:
    """Flag a control whose methylation in one sample is far from the rest of the run (works without control expectations).

    Controls are judged only against declared expectations, so without ``--controls`` a single contaminated or mislabelled
    library (for example a methylated control appearing in one sample) would go unnoticed. This compares every usable control
    value of a biological sample with the median of the same control across biological samples (at least three values) and
    reports deviations of ``min_dev_pp`` percentage points or more. Informational: no verdict changes.

    Args:
        ctrl_rows (list[dict]): Control detail rows (sample, contig, observed_pct, usable).
        sheet (pd.DataFrame): Validated sheet (NAME, ROLE).
        min_dev_pp (float): Deviation from the run median that is reported (percentage points).

    Returns:
        str | None: Dataset finding or None.
    """
    by = {}
    for r in ctrl_rows:
        if r["usable"] and not is_missing(r["observed_pct"]) and sheet.loc[r["sample"], "ROLE"] == "sample":
            by.setdefault(r["contig"], []).append((r["sample"], float(r["observed_pct"])))
    hits = []
    for contig, vals in sorted(by.items()):
        if len(vals) < 3:
            continue
        med = float(np.median([v for _, v in vals]))
        for s, v in vals:
            if abs(v - med) >= min_dev_pp:
                hits.append(f"{contig} in {sheet.loc[s, 'NAME']} reads {v:.1f}% vs a run median of {med:.1f}% (n={len(vals)})")
    if not hits:
        return None
    return ("Control outlier(s) within the run (not judged; independent of control expectations): " + "; ".join(hits) +
            f". A deviation of >= {min_dev_pp:g} percentage points from the other libraries suggests control DNA from another "
            "source (for example a methylated control carried into this library), a labelling error or very low coverage; check "
            "the library preparation record before using this control for that sample.")


def control_polarity_note(ctrl_rows: list[dict]) -> str | None:
    """Plausibility check on lambda/pUC19: the NEB and Illumina convention is lambda unmethylated and pUC19 methylated.

    Args:
        ctrl_rows (list[dict]): Control detail rows.

    Returns:
        str | None: Dataset finding when lambda looks methylated and pUC19 unmethylated.
    """
    by = {}
    for r in ctrl_rows:
        if r["usable"]:
            c = r["contig"].lower()
            by.setdefault(r["sample"], {})["lambda" if "lambda" in c else "puc19" if "puc19" in c else r["contig"]] = r["observed_pct"]
    rev = [s for s, d in by.items() if "lambda" in d and "puc19" in d and d["lambda"] > 50 and d["puc19"] < 50]
    if rev:
        return (f"Controls look reversed relative to the NEB EM-seq / Illumina convention (unmethylated lambda, CpG-methylated pUC19) in {len(rev)} sample(s): "
                "lambda is highly methylated and pUC19 is near zero. This pattern is expected only if the kit used methylated lambda (as some bisulfite kits do) "
                "or the control labels are swapped. Confirm the control design before using --controlProfile neb_emseq; lambda/pUC19 were not judged here.")
    return None


def run(args) -> dict:
    """Evaluate every sample and write the report bundle.

    Args:
        args (argparse.Namespace): Parsed ``evaluate`` arguments.

    Returns:
        dict: summary.json content.

    Raises:
        QCInputError: For inconsistent or invalid inputs.
    """
    out = Path(args.outDir).resolve()
    rules = load_rules(args.rules)
    assets = Path(args.rules).resolve().parent
    sheet, dl = load_inputs(args)
    LOG.info(f"samples: {len(sheet)} ({', '.join(sorted(sheet['PROTOCOL'].unique()))}; {', '.join(sorted(sheet['SCOPE'].unique()))})")
    summary = dl.summary
    unlisted = [s for s in summary.index if s not in sheet.index] if dl.layout == "twistbfx" else []
    table = met.load_control_profile(args.controls, None) + met.named_profile(assets, args.controlProfile)
    has_ctrl_exp = bool(table)

    metrics = met.library_metrics(summary, sheet, dl.files, dl.spikes, table)
    metrics = sheet[["NAME", "GROUP", "PROTOCOL", "SCOPE"]].join(metrics)
    ctrl_rows = [{"sample": s, **d} for s in metrics.index for d in metrics.loc[s, "ctrl_detail"]]

    mb = {s: met.mbias_metrics(dl.files[s]) for s in metrics.index}
    for k in ("mbias_max_dev_pp", "mbias_trimmed_frac", "mbias_bounds_known"):
        metrics[k] = [mb[s][k] for s in metrics.index]

    chroms = set(args.chroms.split(",")) if args.chroms else None
    ctx_counts, ctx_ok, ctx_findings = {}, {}, []
    if args.contextConversion != "off":
        ctx_counts, ctx_ok = derive_context(dl, sheet, out, chroms, max(1, args.threads))
    for s, d in ctx_counts.items():
        # Delivered CHG / CHH values win; derived ones fill the gap. The combined non-CpG value (count-weighted CHG+CHH)
        # is used only when the delivery has none, so the conversion rule is never judged on two different definitions.
        src = {c: str(dl.files[s]["chg" if c == "CHG" else "chh"][0]) for c in ("CHG", "CHH")}
        for col, c in (("chg_pct", "CHG"), ("chh_pct", "CHH")):
            if is_missing(metrics.loc[s, col]):
                metrics.loc[s, col] = d[c]["pct"]
                dl.sources.append({"sample": s, "metric": f"methylation_percentage_{c}", "value": d[c]["pct"], "source": f"derived: {src[c]}"})
        m_ = d["CHG"]["meth"] + d["CHH"]["meth"]
        n_ = m_ + d["CHG"]["unmeth"] + d["CHH"]["unmeth"]
        combined = 100.0 * m_ / n_ if n_ else float("nan")
        if is_missing(metrics.loc[s, "noncpg_pct"]):
            metrics.loc[s, "noncpg_pct"] = combined
            dl.sources.append({"sample": s, "metric": "methylation_percentage_nonCpG", "value": combined, "source": "derived: count-weighted CHG+CHH bedGraphs"})
        elif not is_missing(combined) and abs(combined - metrics.loc[s, "noncpg_pct"]) > 0.5:
            ctx_findings.append(f"{metrics.loc[s, 'NAME']}: delivered {metrics.loc[s, 'noncpg_pct']:.2f}% vs {combined:.2f}% from the CHG/CHH bedGraphs")
    cpg_stats, pairs, union_n, ok = {}, pd.DataFrame(columns=PAIR_COLUMNS), 0, {}
    if not args.skipCpg:
        cpg_stats, pairs, union_n, ok = derive_cpg(dl, sheet, out, chroms, args.minCov)
    for col in ("cpg_mean_cov", "cpg_median_cov", "meth_low_frac", "meth_high_frac", "meth_mid_frac", "autosome_range_pp", "cpg_ge10_frac", "cpg_ge1_frac", "cpg_ref_count"):
        metrics[col] = float("nan")
    metrics["cpg_baseline_absolute"] = False
    counts_doc = ref.load_counts(assets)
    genome, genome_how = (args.genome, "given with --genome") if args.genome != "auto" else (ref.detect_genome(dl.root) if dl.root else (None, "not detected"))
    first = next(((dl.files[s]["cpg_processed"][0], dl.cpg_format.get(s, "bedgraph")) for s in cpg_stats if dl.files[s]["cpg_processed"]), None)
    mode = args.cpgStrandMode if args.cpgStrandMode != "auto" else (gen.cpg_strand_mode(*first) if first else "merged")
    cpg_denom = {}
    for s, st in cpg_stats.items():
        panel_n = inp.num(summary, s, "on_target_cpg_reference_count")
        d = ref.resolve(sheet.loc[s, "SCOPE"], panel_n, genome, mode, counts_doc, args.refCpgCount, bool(chroms), union_n)
        cpg_denom[s] = d
        for k in ("cpg_mean_cov", "cpg_median_cov", "meth_low_frac", "meth_high_frac", "meth_mid_frac", "autosome_range_pp"):
            metrics.loc[s, k] = st[k]
        metrics.loc[s, "cpg_ge10_frac"] = st["cpg_sites_ge10"] / d["n"]
        metrics.loc[s, "cpg_ge1_frac"] = st["cpg_sites_ge1"] / d["n"]
        metrics.loc[s, "cpg_ref_count"] = d["n"]
        metrics.loc[s, "cpg_baseline_absolute"] = d["absolute"]
    reported_cpg = []
    for s in metrics.index:  # no CpG table: show tool-reported CpG coverage, never judged (its denominator is the tool's)
        if s not in cpg_stats and not is_missing(metrics.loc[s, "reported_cpg_ge10_frac"]):
            metrics.loc[s, "cpg_ge10_frac"] = metrics.loc[s, "reported_cpg_ge10_frac"]
            reported_cpg.append(metrics.loc[s, "NAME"])
        if s not in cpg_stats and not is_missing(metrics.loc[s, "reported_cpg_mean_cov"]):
            metrics.loc[s, "cpg_mean_cov"] = metrics.loc[s, "reported_cpg_mean_cov"]
    groups, per_sample = met.replicate_summary(pairs, sheet)
    metrics["replicate_pearson"] = per_sample

    verdicts, long_results = assess.evaluate_samples(metrics, sheet, rules)
    rep_rule = next(r for r in rules["rules"] if r["id"] == "replicate")
    groups = assess.group_verdicts(groups, rep_rule)

    derived_ok = {"mbias": all(not is_missing(mb[s]["mbias_max_dev_pp"]) for s in metrics.index if dl.files[s]["mbias"]),
                  "cpg_coverage": all(ok.values()) if ok else False,
                  "meth_distribution": all(ok.values()) if ok else False,
                  "replicate_concordance": (all(ok.values()) and len(ok) > 1) if ok else False,
                  "context_conversion": ctx_ok}
    modc = {s: not is_missing(metrics.loc[s, "ctrl_meth_min"]) for s in sheet.index
            if sheet.loc[s, "PROTOCOL"] in assess.DIRECT_PROTOCOLS and sheet.loc[s, "ROLE"] == "sample"}
    inventory = inp.build_inventory(dl, list(sheet.index), dl.spikes is not None, derived_ok, bool((sheet["SCOPE"] == "targeted").any()), modc)
    if args.skipCpg:  # derived tests were not attempted
        inventory.loc[inventory["test"].isin(["cpg_coverage", "meth_distribution", "replicate_concordance"]), "status"] = "MISSING_RUNNABLE"
    if args.contextConversion == "off":
        sel = (inventory["test"] == "context_conversion") & (inventory["status"] == "DERIVED")
        inventory.loc[sel, "status"] = "MISSING_RUNNABLE"
        inventory.loc[sel, "fill"] = "rerun evaluate without --contextConversion off (reads the CHG/CHH bedGraphs)"
    findings = assess.dataset_findings(metrics, verdicts, groups, sheet, unlisted, inventory, has_ctrl_exp, control_polarity_note(ctrl_rows))
    findings.insert(0, {"scope": "inputs", "message": dl.notes[0][0].upper() + dl.notes[0][1:] + "."})
    outlier = control_outlier_note(ctrl_rows, sheet)
    if outlier:
        findings.append({"scope": "controls", "message": outlier})
    if ctx_counts:
        findings.append({"scope": "conversion", "message": f"CHG and CHH methylation derived from the per-context bedGraphs for {len(ctx_counts)} sample(s) "
                         "(nuclear contigs; chrM and spike-in/technical contigs left out). Shown per context; the non-CpG rule still uses the "
                         "delivered non-CpG value when there is one."})
    if ctx_findings:
        findings.append({"scope": "conversion", "message": "Delivered non-CpG methylation differs by more than 0.5 percentage points from the "
                         "count-weighted CHG+CHH value of the bedGraphs for: " + "; ".join(ctx_findings) + ". Check which contigs the pipeline included."})
    failed_ctx = [metrics.loc[s, "NAME"] for s, v in ctx_ok.items() if not v]
    if failed_ctx:
        findings.append({"scope": "conversion", "message": "CHG/CHH bedGraphs could not be read for: " + ", ".join(failed_ctx) + " (see logs/mqc.log)."})
    missing_lines = gen.missing_metric_report(summary, list(sheet.index), sheet["SCOPE"].to_dict())
    for line in missing_lines:
        LOG.warning(line)
    if missing_lines:
        findings.append({"scope": "missing metrics", "message": f"{len(missing_lines)} sample(s) lack metrics that no input provided; the rules "
                         "that need them are reported as not assessed (a missing core metric gives INCONCLUSIVE). See logs/mqc.log and "
                         "tables/input_sources.tsv. First: " + missing_lines[0]})
    if reported_cpg:
        findings.append({"scope": "CpG baseline", "message": "No CpG table for " + ", ".join(reported_cpg) + ": the CpG >=10x fraction is the value "
                         "reported in the metrics table, whose denominator is defined by the producing tool; it is shown but not judged."})
    bases = {}
    for s, d in cpg_denom.items():
        bases.setdefault(d["basis"], []).append(metrics.loc[s, "NAME"])
    for b_, who in bases.items():
        absolute = not b_.startswith("run union")
        findings.append({"scope": "CpG baseline", "message": ("The CpG coverage curves and fractions use " + b_ + f" as '1' ({len(who)} sample(s))." +
                         ("" if absolute else " Because this baseline is relative, a run of uniformly poor samples would look fine here; the CpG coverage rule is shown but not judged for them. Give --genome, --refCpgCount or a delivery with a panel CpG count for an absolute baseline."))})
    low = [metrics.loc[s, "NAME"] for s in metrics.index if sheet.loc[s, "ROLE"] == "sample" and not is_missing(metrics.loc[s, "target_frac_of_aligned"]) and metrics.loc[s, "target_frac_of_aligned"] < 0.5]
    if low:
        findings.append({"scope": "aligned records", "message": f"Fewer than half of the aligned records fall on the target genome for: {', '.join(low)}. In spike mode the pipeline's mapped-read metrics count target-genome reads only while total_mapped_reads_unfiltered counts every aligned record (controls included), so these samples are mostly control or contaminant reads. If that is intended, mark them ROLE=control_library."})

    figs = {"depth": plots.figure_depth_mapping(out, metrics, verdicts, rules)}
    if cpg_stats:
        figs["cpg"] = plots.figure_cpg_coverage(out, cpg_stats, metrics)
    mbc = {s: mb[s] for s in metrics.index if mb[s]["mbias_curves"]}
    if mbc:
        figs["mbias"] = plots.figure_mbias(out, mbc, metrics)
    figs["controls"] = plots.figure_controls(out, ctrl_rows, metrics)
    if len(pairs):
        figs["replicates"] = plots.figure_replicates(out, pairs, metrics)

    prov = {"skill": f"{SKILL_NAME} {SKILL_VERSION}", "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "input layout": dl.layout, "rules SHA-256": sha256(args.rules),
            "versions": ", ".join(f"{p} {package_version(p)}" for p in ("numpy", "pandas", "matplotlib")) + f", python {sys.version.split()[0]}",
            "CpG union size": union_n, "CpG chromosomes": ",".join(sorted(chroms)) if chroms else "all",
            "CpG table formats": ", ".join(sorted(set(dl.cpg_format.get(s, "") for s in cpg_stats))) or "none read",
            "genome build": f"{genome} ({genome_how})" if genome else f"not detected ({genome_how})", "CpG table strand mode": mode,
            "CpG reference counts": "assets/reference_cpg_counts.json (counted 2026-11-19)"}
    for p in dl.hashed:
        prov[f"{Path(p).name} SHA-256"] = sha256(p)
    params = {"deliveryDir": str(args.deliveryDir) if args.deliveryDir else None, "sampleSheet": str(args.sampleSheet) if args.sampleSheet else None,
              "manifest": str(args.manifest) if args.manifest else None, "metricsTable": ";".join(str(t) for t in args.metricsTable or []) or None,
              "columnRenames": str(args.columnRenames) if args.columnRenames else None, "rules": str(args.rules),
              "controls": str(args.controls) if args.controls else None, "controlProfile": args.controlProfile, "chroms": args.chroms,
              "minCov": args.minCov, "skipCpg": args.skipCpg, "contextConversion": args.contextConversion, "threads": args.threads, "genome": args.genome, "refCpgCount": args.refCpgCount, "cpgStrandMode": args.cpgStrandMode}
    run_name = args.runName or (Path(args.deliveryDir).name if args.deliveryDir else Path(args.manifest).stem)
    ctx = {"out": out, "run_name": run_name, "metrics": metrics, "verdicts": verdicts, "long_results": long_results, "groups": groups,
           "pairs": pairs, "inventory": inventory, "ctrl_rows": ctrl_rows, "sheet": sheet, "cpg_stats": cpg_stats, "cpg_denom": cpg_denom, "mbias": mb,
           "findings": findings, "rules": rules, "figures": figs, "provenance": prov, "params": params,
           "input_sources": pd.DataFrame(dl.sources, columns=["sample", "metric", "value", "source"]),
           "input_mapping": pd.DataFrame(dl.mapping, columns=["file", "column", "canonical", "scale", "offset", "how"]), "input_notes": dl.notes}
    return report_mod.build(ctx)


def cmd_inventory(args) -> int:
    """Write the evidence inventory without judging samples.

    Args:
        args (argparse.Namespace): Parsed ``inventory`` arguments.

    Returns:
        int: Exit status 0.
    """
    sheet, dl = load_inputs(args)
    inv = inp.build_inventory(dl, list(sheet.index), dl.spikes is not None, {}, bool((sheet["SCOPE"] == "targeted").any()))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    inv.to_csv(args.out, sep="\t", index=False)
    LOG.info("inventory written to %s\n%s", args.out, inv.groupby(["test", "status"]).size().unstack(fill_value=0).to_string())
    return 0


def add_input_args(p: argparse.ArgumentParser) -> None:
    """Input-layout arguments shared by ``inventory`` and ``evaluate``.

    Args:
        p (argparse.ArgumentParser): Sub-parser.

    Returns:
        None.
    """
    g = p.add_argument_group("inputs (TwistBFX-style delivery: --deliveryDir + --sampleSheet; any pipeline: --manifest)")
    g.add_argument("--deliveryDir", type=Path, default=None, help="CAB TwistBFX-style delivery (auto-detected), or the base directory for relative manifest paths")
    g.add_argument("--sampleSheet", type=Path, default=None, help="reviewed sample sheet for a TwistBFX-style delivery")
    g.add_argument("--manifest", type=Path, default=None, help="reviewed manifest: sample sheet columns plus per-sample file paths (any pipeline)")
    g.add_argument("--metricsTable", type=Path, action="append", default=None,
                   help="per-sample metrics table (TSV/CSV; own export or MultiQC general stats); repeatable, later tables override earlier values")
    g.add_argument("--columnRenames", type=Path, default=None, help="column_renames.tsv: original, canonical[, scale, offset, file] for metrics-table columns")


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point.

    Args:
        argv (list[str] | None): Arguments (default sys.argv[1:]).

    Returns:
        int: 0 on success, 2 on invalid inputs.
    """
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("propose-sheet", help="draft sample sheet for a TwistBFX-style delivery")
    p.add_argument("--deliveryDir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("propose-manifest", help="draft manifest from recognisable file names under a directory (any pipeline)")
    p.add_argument("--deliveryDir", type=Path, required=True, help="directory to scan recursively")
    p.add_argument("--out", type=Path, required=True, help="draft manifest TSV (write it into the run directory)")
    p.add_argument("--maxFiles", type=int, default=200000, help="stop scanning after this many files (default 200000)")
    p = sub.add_parser("inventory", help="list available, derivable and missing QC evidence")
    add_input_args(p)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("evaluate", help="judge every sample and write the report")
    add_input_args(p)
    p.add_argument("--rules", type=Path, required=True)
    p.add_argument("--controls", type=Path, default=None, help="TSV: pattern (regex on contig), expected (methylated|unmethylated|informational|pct:N), tier (kit|generic)")
    p.add_argument("--controlProfile", default=None, help="named profile from assets/control_profiles.json (neb_emseq, bacterial_unmethylated, zymo_graded)")
    p.add_argument("--chroms", default=None, help="comma-separated chromosomes for the CpG-table derivations (quick look; default all)")
    p.add_argument("--genome", default="auto", choices=["auto", "hg19", "hg38", "mm10", "mm39"], help="genome build for the CpG reference count (auto: from additionalFiles/target.chrom.sizes or a config folder of the delivery)")
    p.add_argument("--refCpgCount", type=int, default=None, help="baseline CpG count to use as '1' (overrides genome and panel counts; use for custom panels)")
    p.add_argument("--cpgStrandMode", default="auto", choices=["auto", "merged", "both"], help="merged: one site per CpG; both: C and G are separate sites (reference count doubled)")
    p.add_argument("--minCov", type=int, default=10, help="minimum coverage in both samples for replicate concordance (ENCODE: 10)")
    p.add_argument("--skipCpg", action="store_true", help="do not read the CpG tables (coverage, distribution and concordance are then reported as missing)")
    p.add_argument("--contextConversion", default="auto", choices=["auto", "off"],
                   help="auto (default): derive CHG and CHH methylation from per-sample CHG/CHH bedGraphs when present (WGS: minutes per "
                        "sample, cached in outDir/derived); off: skip (the inventory then lists context_conversion as missing)")
    p.add_argument("--threads", type=int, default=1, help="bedGraphs read in parallel for --contextConversion (processes; default 1)")
    p.add_argument("--runName", default=None)
    p.add_argument("--outDir", type=Path, required=True)
    args = ap.parse_args(argv)
    out = Path(args.outDir).resolve() if getattr(args, "outDir", None) else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
    log_path = configure_logging(out)
    if out:
        append_command_log(out, list(argv if argv is not None else sys.argv[1:]))
        LOG.info(f"{SKILL_NAME} {SKILL_VERSION}; python {sys.version.split()[0]}; numpy {np.__version__}; pandas {pd.__version__}")
        LOG.info(f"working directory {Path.cwd()}; output directory {out}; log {log_path}")
    try:
        if args.cmd == "propose-sheet":
            stats = inp.find_stats_dir(args.deliveryDir)
            inp.propose_sheet(list(inp.load_summary(stats).index), args.out)
            LOG.info(f"DRAFT sheet written to {args.out}; review PROTOCOL, GROUP and SCOPE, then delete the INFERRED column")
            return 0
        if args.cmd == "propose-manifest":
            res = gen.propose_manifest(args.deliveryDir, args.out, args.maxFiles)
            LOG.info(f"DRAFT manifest with {res['samples']} sample(s) written to {args.out} ({res['scanned_files']} files scanned); review sample, group, "
                     "protocol, library_type and every path, then delete the inferred column")
            for t in res["metrics_tables"]:
                LOG.info(f"candidate metrics table (pass with --metricsTable after checking one row per sample): {t}")
            return 0
        if args.cmd == "inventory":
            return cmd_inventory(args)
        summ = run(args)
    except QCInputError as exc:
        LOG.error(f"QC input error: {exc}")
        return 2
    LOG.info(f"verdicts: {summ['verdict_counts']}; report {summ['files']['html']}")
    print(json.dumps({"verdict_counts": summ["verdict_counts"], "html": summ["files"]["html"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
