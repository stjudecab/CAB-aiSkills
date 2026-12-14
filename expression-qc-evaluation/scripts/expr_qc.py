#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: expr_qc.py
# Description:
# Per-sample QC evaluation of bulk RNA-seq expression runs from any pipeline (driver).
#########################################################################
"""Per-sample QC evaluation of bulk RNA-seq expression runs from any pipeline.

Inputs (one route is enough; see references/input-contract.md)
  --sampleSheet  Reviewed sample sheet / manifest (TSV or CSV). Required: ID, GROUP, EXPECTED_STRAND (reverse | forward |
                 unstranded; nf-core 'sample', 'condition', 'strandedness' headers accepted). Optional: NAME, REPLICATE, BATCH,
                 TARGET, TREATMENT, INCLUDED, REPLICATE_TYPE, PAIRED, ALIAS, per-sample paths (QUANT, STAR_LOG, SALMON_DIR,
                 INFER_EXPERIMENT, TIN_SUMMARY) and metric columns.
  --inputDir     Any results folder; the CAB Automapper layout and nf-core/rnaseq results are auto-detected.
  --srmDir       CAB Automapper folder (one *.report and one *_RSEM_gene_count*.txt); forces the CAB layout.
  --matrix       Gene x sample count / CPM / TPM matrix (featureCounts, nf-core merged tables, RSEM tables, any TSV/CSV).
  --metrics      Per-sample metric table(s) (MultiQC general stats or multiqc_*.txt, hand-made tables); repeatable.
  --columnRenames column_renames.tsv (source_column, canonical[, scale, file]) for headers the synonym table does not know.
  --rules        Rule table (default assets/rules.json).
  --targets      TSV with columns target and gene_symbol (knockdown check; control label --control).
  --rseqcDir     Folder with RSeQC <ID>.infer_experiment.txt and <ID>.summary.txt (tin.py); sub-folders are searched.

Outputs (in --outDir)
  QC_report.html (interactive dashboard), QC_report.md, summary.json, tables/*.tsv (incl. input_inventory.tsv) and figures/.
  Audit trail in --outputDir (default --outDir): logs/expr_qc.log, logs/commands.log, agent_request.txt, agent_workflow.md and
  run_metadata.json. Inside a record_run.py run directory (.run-state.json present) only logs/expr_qc.log is written; the
  recorder owns commands.log and run_metadata.json.

Exit status: 0 success, 2 inconsistent or invalid inputs.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import shlex
import shutil
import sys
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

SKILL_NAME = "expression-qc-evaluation"
ENV_PREFIX = "EXPRESSION_QC_EVALUATION"
LOG = logging.getLogger("expr_qc")
LOG_FORMAT = "###\t[%(asctime)s] %(filename)s:%(lineno)d: %(funcName)s %(levelname)s: %(message)s"


def packageVersion(pkg: str) -> str:
    """Installed version of a Python package, or 'unknown'.

    Args:
        pkg: Distribution name.

    Returns:
        str: Version string.
    """
    try:
        return metadata.version(pkg)
    except metadata.PackageNotFoundError:
        return "unknown"


def runIdUtc() -> str:
    """UTC run ID in the ``YYYYMMDDTHHMMSSZ`` format.

    Returns:
        str: Run ID.
    """
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def configureLogging(log_dir: Path) -> logging.FileHandler:
    """Send the ``expr_qc`` logger to stderr and to ``<log_dir>/expr_qc.log``.

    Args:
        log_dir: Folder for the log file (created).

    Returns:
        logging.FileHandler: The file handler (closed by the caller).
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    for h in list(LOG.handlers):
        LOG.removeHandler(h)
        h.close()
    LOG.setLevel(logging.INFO)
    LOG.propagate = False
    fh = logging.FileHandler(log_dir / "expr_qc.log", mode="a", encoding="utf-8")
    fh.setFormatter(logging.Formatter(LOG_FORMAT))
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    LOG.addHandler(fh)
    LOG.addHandler(console)
    return fh


def appendCommandLog(log_dir: Path, run_id: str, command: str) -> Path:
    """Append the command to ``logs/commands.log``.

    Args:
        log_dir: Log folder.
        run_id: Run ID.
        command: Exact command line.

    Returns:
        Path: The commands log.
    """
    path = log_dir / "commands.log"
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(f"[{datetime.now(timezone.utc).isoformat()}] run_id={run_id}\n{command}\n\n")
    return path


def collectToolVersions() -> dict:
    """Resolved versions of Python and the libraries used.

    Returns:
        dict: Name -> version.
    """
    versions = {"python": sys.version.split()[0], "python_full": sys.version.replace("\n", " "),
                "script": Path(__file__).resolve().as_posix()}
    for pkg in ("numpy", "pandas", "scipy", "matplotlib", "adjustText"):
        versions[pkg] = packageVersion(pkg)
    return versions


def writeAgentFile(target: Path, text: str | None, source: Path | None) -> Path | None:
    """Write ``agent_request.txt`` or ``agent_workflow.md`` from inline text or a file.

    Args:
        target: Destination path.
        text: Inline content or None.
        source: File to copy or None.

    Returns:
        Path | None: The written file, or None when nothing was supplied.
    """
    if source is not None:
        if Path(source).resolve() != target.resolve():
            shutil.copyfile(source, target)
        return target
    if text:
        target.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
        return target
    return target if target.is_file() else None


def run(srm_dir: Path | None, sample_sheet: Path, rules_path: Path, out_dir: Path, targets: Path | None = None,
        rseqc_dir: Path | None = None, control: str = "SCR", run_name: str | None = None, input_dir: Path | None = None,
        matrix: Path | None = None, metrics_files: list[Path] | None = None, column_renames: Path | None = None,
        matrix_type: str = "auto", tx2gene: Path | None = None, cab_criteria: str = "auto", output_dir: Path | None = None,
        run_id: str | None = None, agent_request: str | None = None, agent_request_file: Path | None = None,
        agent_workflow: str | None = None, agent_workflow_file: Path | None = None, command: str | None = None) -> dict:
    """Run the full evaluation and write all outputs and the audit trail.

    Args:
        srm_dir: CAB Automapper folder (forces the CAB layout) or None.
        sample_sheet: Reviewed sample sheet / manifest.
        rules_path: Rule table.
        out_dir: Folder for the report, tables and figures.
        targets: Knockdown target TSV or None.
        rseqc_dir: RSeQC output folder or None.
        control: TARGET label of the control samples.
        run_name: Label shown in the report.
        input_dir: Results folder with an auto-detected layout.
        matrix: Expression matrix file.
        metrics_files: Metric tables.
        column_renames: column_renames.tsv.
        matrix_type: auto, counts, cpm, tpm or fpkm.
        tx2gene: Transcript-to-gene table.
        cab_criteria: auto, on or off.
        output_dir: Audit-trail folder (default ``out_dir``).
        run_id: Run ID (default: now, UTC).
        agent_request: Inline verbatim user request.
        agent_request_file: File with the user request.
        agent_workflow: Inline agent workflow notes.
        agent_workflow_file: File with the agent workflow notes.
        command: Exact command line (default: reconstructed from sys.argv).

    Returns:
        dict: The summary written to summary.json.

    Raises:
        QCInputError: On inconsistent or invalid inputs.
    """
    import pandas as pd

    import expr_qc_assess as assess
    import expr_qc_inputs as inputs
    import expr_qc_interactive as ix
    import expr_qc_layouts as layouts
    import expr_qc_metrics as met
    import expr_qc_plots as plots
    import expr_qc_report as report_mod
    from expr_qc_common import SKILL_VERSION, load_rules, sha256

    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    audit = Path(output_dir).resolve() if output_dir else out
    log_dir = audit / "logs"
    run_id = run_id or runIdUtc()
    recorder = (audit / ".run-state.json").is_file()
    command = command or shlex.join([sys.executable, *sys.argv])
    fh = configureLogging(log_dir)
    try:
        LOG.info("Run ID: %s", run_id)
        LOG.info("Command: %s", command)
        LOG.info("Working directory: %s", Path.cwd())
        LOG.info("Output directory: %s (audit trail: %s%s)", out, audit, ", record_run.py run" if recorder else "")
        versions = collectToolVersions()
        LOG.info("Tool versions: %s", ", ".join(f"{k} {v}" for k, v in versions.items() if k not in ("python_full", "script")))
        request_path = workflow_path = None
        if not recorder:
            appendCommandLog(log_dir, run_id, command)
            request_path = writeAgentFile(audit / "agent_request.txt", agent_request or os.environ.get(f"{ENV_PREFIX}_AGENT_REQUEST"),
                                          agent_request_file)
            workflow_path = writeAgentFile(audit / "agent_workflow.md", agent_workflow or os.environ.get(f"{ENV_PREFIX}_AGENT_WORKFLOW"),
                                           agent_workflow_file)
            if request_path is None:
                LOG.warning("No agent request supplied (--agentRequest/--agentRequestFile): agent_request.txt not written.")

        rules_path = Path(rules_path)
        rules_doc = load_rules(rules_path)
        sheet = inputs.load_sample_sheet(sample_sheet)
        samples = list(sheet.index)
        data = layouts.loadInputs(sheet, Path(sample_sheet), srm_dir=srm_dir, input_dir=input_dir, matrix=matrix,
                                  metrics_files=metrics_files, column_renames=column_renames, matrix_type=matrix_type,
                                  tx2gene=tx2gene, rseqc_dir=rseqc_dir, cab_criteria=cab_criteria)
        counts, infer, tin = data.counts, data.infer, data.tin
        LOG.info("Samples evaluated: %d (%d in the inputs but not in the sheet)", len(samples), len(data.unlisted))

        metrics = met.library_metrics(data.metrics, counts, data.symbols, data.biotypes, sheet, infer, tin,
                                      matrix_type=data.matrix_type, strand_label=data.strand_label)
        _, l2 = met.expression_matrices(counts, samples)
        cor = met.spearman_matrix(l2)
        dev, rle = met.rle_summary(l2)
        groups, per_sample, excl = met.replicate_stats(cor, sheet)
        scores, pct = met.pca_scores(l2)
        pca_ratio = met.pca_outlier_ratio(scores, sheet["GROUP"])
        metrics = metrics.join(rle).assign(replicate_spearman=per_sample, pca_outlier_ratio=pca_ratio)

        verdicts, long_results = assess.evaluate_samples(metrics, rules_doc, cab_criteria=data.cab_criteria)
        rep_rule = next(r for r in rules_doc["rules"] if r["id"] == "replicate")
        groups = assess.group_verdicts(groups, per_sample, excl, rep_rule)
        knock = None
        if targets is not None:
            knock = assess.evaluate_knockdown(met.knockdown_table(counts, data.symbols, sheet,
                                                                  pd.read_csv(targets, sep="\t", dtype=str), control), rules_doc)
        rseqc_via_table = "infer_experiment" in data.metric_sources.get("reverse_stranded_pct", "")
        findings = assess.dataset_findings(metrics, verdicts, groups, data.unlisted, bool(infer) or rseqc_via_table, rules_doc,
                                           strand_label=data.strand_label, input_notes=data.notes)
        gaps = assess.missing_rule_summary(verdicts, rules_doc)
        for g in gaps:
            LOG.warning("Rule %s not assessed for %d/%d samples: metric %s missing%s", g["rule"], g["n_missing"], g["n"], g["metric"],
                        " (core rule: no GOOD verdict possible)" if g["core"] else "")

        figs = {}
        for key, func, args in (("depth", plots.figure_depth_mapping, (out, metrics, verdicts, rules_doc)),
                                ("strand", plots.figure_strandedness, (out, metrics)),
                                ("composition", plots.figure_composition, (out, metrics)),
                                ("mapping_dup", plots.figure_mapping_dup, (out, metrics, verdicts, rules_doc)),
                                ("detection", plots.figure_detection, (out, metrics, verdicts)),
                                ("rle", plots.figure_rle, (out, dev, metrics, verdicts)),
                                ("pca", plots.figure_pca, (out, scores, pct, metrics, verdicts)),
                                ("correlation", plots.figure_correlation, (out, cor, metrics, ix.cluster_order(cor.values))),
                                ("replicates", plots.figure_replicates, (out, groups, rules_doc))):
            figs[key] = plots.safe_figure(key, func, *args)
        if knock is not None:
            figs["knockdown"] = plots.safe_figure("knockdown", plots.figure_knockdown, out, knock, rules_doc)

        inventory = pd.DataFrame([{"metric": c, "samples_with_value": int(pd.to_numeric(data.metrics[c], errors="coerce").notna().sum())
                                   if c in data.metrics.columns else 0, "source": data.metric_sources.get(c, "")}
                                  for c in layouts.loadSynonyms()["canonical"]])
        provenance = {"skill": f"{SKILL_NAME} {SKILL_VERSION}", "run ID": run_id,
                      "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "input layout": data.layout, "matrix type": data.matrix_type,
                      "rules SHA-256": sha256(rules_path),
                      "RSeQC files used": f"{len(infer)} infer_experiment, {len(tin)} TIN",
                      "versions": ", ".join(f"{p} {packageVersion(p)}" for p in ("numpy", "pandas", "scipy", "matplotlib", "adjustText"))}
        for label, path in data.files:
            if Path(path).is_file():
                provenance[f"{label} SHA-256"] = sha256(path)
        params = {"srmDir": str(srm_dir) if srm_dir else None, "inputDir": str(input_dir) if input_dir else None,
                  "sampleSheet": str(sample_sheet), "matrix": str(matrix) if matrix else None,
                  "metrics": ";".join(map(str, metrics_files)) if metrics_files else None,
                  "columnRenames": str(column_renames) if column_renames else None, "matrixType": matrix_type,
                  "tx2gene": str(tx2gene) if tx2gene else None, "cabCriteria": cab_criteria, "rules": str(rules_path),
                  "targets": str(targets) if targets else None, "rseqcDir": str(rseqc_dir) if rseqc_dir else None, "control": control}
        name = run_name or Path(srm_dir or input_dir or Path(sample_sheet).parent).name
        ctx = {"out": out, "run_name": name, "metrics": metrics, "verdicts": verdicts,
               "long_results": long_results, "groups": groups, "cor": cor, "scores": scores, "pct": pct, "dev": dev, "knock": knock,
               "findings": findings, "rules": rules_doc, "figures": figs, "provenance": provenance, "params": params,
               "rseqc_infer": list(infer), "rseqc_tin": list(tin), "inputs": data, "inventory_table": inventory}
        summary = report_mod.build(ctx)
        warnings = [f"rule {g['rule']} not assessed for {g['n_missing']}/{g['n']} samples (missing {g['metric']})" for g in gaps]
        warnings += [n for n in data.notes if n.startswith(("Metrics present", "Alignment rate taken", "The expression", "Skipped discovered"))]
        LOG.info("Verdicts: %s", ", ".join(f"{k} {v}" for k, v in summary["verdict_counts"].items()))
        if not recorder:
            outputs = [str(p) for p in sorted(out.rglob("*")) if p.is_file() and "logs" not in p.relative_to(out).parts
                       and p.name not in ("run_metadata.json", "agent_request.txt", "agent_workflow.md")]
            meta = {"skill": SKILL_NAME, "skill_version": SKILL_VERSION, "script": "expr_qc.py", "run_id": run_id,
                    "timestamp_utc": datetime.now(timezone.utc).isoformat(), "command": command, "working_directory": str(Path.cwd()),
                    "inputs": [{"label": label, "path": str(Path(p).resolve())} for label, p in data.files],
                    "output_directory": str(out), "output_prefix": str(out / "QC_report"), "parameters": params,
                    "tool_versions": versions,
                    "summary": {"n_samples": summary["n_samples"], "verdict_counts": summary["verdict_counts"],
                                "input_layout": data.layout, "matrix_type": data.matrix_type, "input_warnings": warnings},
                    "outputs": outputs,
                    "agent_request_file": str(request_path) if request_path else None,
                    "agent_workflow_file": str(workflow_path) if workflow_path else None,
                    "logs": {"expr_qc.log": str(log_dir / "expr_qc.log"), "commands.log": str(log_dir / "commands.log")},
                    "attribution": {"method": "Deterministic rule-based bulk RNA-seq QC (ENCODE/GTEx-referenced limits, RSeQC strandedness, "
                                              "gene-level Spearman replicate concordance, PCA, RLE); see references/citations.md",
                                    "skill_package": f"CAB-aiSkills {SKILL_NAME} {SKILL_VERSION}",
                                    "note": "The agent prepared the sample sheet and any column_renames.tsv; the script detected the layout, "
                                            "computed metrics, applied the rules and wrote the report."}}
            (audit / "run_metadata.json").write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
        LOG.info("Finished: %s", summary["files"]["html"])
        return summary
    except Exception as exc:
        LOG.error("Run failed: %s", exc)
        raise
    finally:
        LOG.removeHandler(fh)
        fh.close()


def buildParser() -> argparse.ArgumentParser:
    """Command-line interface.

    Returns:
        argparse.ArgumentParser: Parser.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = parser.add_argument_group("inputs")
    src.add_argument("--sampleSheet", type=Path, required=True, help="Reviewed sample sheet / manifest (TSV or CSV).")
    src.add_argument("--inputDir", type=Path, default=None, help="Results folder; CAB Automapper and nf-core/rnaseq layouts are auto-detected.")
    src.add_argument("--srmDir", type=Path, default=None, help="CAB Automapper folder (one *.report, one *_RSEM_gene_count*.txt).")
    src.add_argument("--matrix", type=Path, default=None, help="Gene x sample count/CPM/TPM matrix.")
    src.add_argument("--matrixType", choices=("auto", "counts", "cpm", "tpm", "fpkm"), default="auto",
                     help="Value type of the matrix (default auto-detect).")
    src.add_argument("--metrics", type=Path, action="append", default=None, help="Per-sample metric table; repeat for several.")
    src.add_argument("--columnRenames", type=Path, default=None, help="column_renames.tsv: source_column, canonical[, scale, file].")
    src.add_argument("--tx2gene", type=Path, default=None, help="Transcript-to-gene TSV for transcript-level QUANT files.")
    src.add_argument("--rseqcDir", type=Path, default=None, help="Folder with RSeQC <ID>.infer_experiment.txt / <ID>.summary.txt.")
    src.add_argument("--targets", type=Path, default=None, help="Knockdown targets TSV (target, gene_symbol).")
    src.add_argument("--control", default="SCR", help="TARGET label of the control samples for the knockdown check (default SCR).")
    src.add_argument("--cabCriteria", choices=("auto", "on", "off"), default="auto",
                     help="Apply the CAB Automapper raw/mapped-read criteria (default: only for the CAB layout).")
    src.add_argument("--rules", type=Path, default=SCRIPT_DIR.parent / "assets" / "rules.json", help="Rule table.")
    src.add_argument("--runName", default=None, help="Label shown in the report.")
    src.add_argument("--outDir", type=Path, required=True, help="Folder for the report, tables and figures.")
    rep = parser.add_argument_group("reproducibility")
    rep.add_argument("--outputDir", type=Path, default=None, help="Folder for logs/, run_metadata.json and agent files (default --outDir).")
    rep.add_argument("--runId", default=None, help="UTC run ID YYYYMMDDTHHMMSSZ (default: now).")
    rep.add_argument("--agentRequest", default=None, help="Inline verbatim user request.")
    rep.add_argument("--agentRequestFile", type=Path, default=None, help="File with the verbatim user request.")
    rep.add_argument("--agentWorkflow", default=None, help="Inline agent workflow notes (markdown).")
    rep.add_argument("--agentWorkflowFile", type=Path, default=None, help="File with the agent workflow notes.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point.

    Args:
        argv: Arguments (default sys.argv).

    Returns:
        int: Exit status (0 success, 2 input error).
    """
    from skill_env import bootstrap
    bootstrap()
    args = buildParser().parse_args(argv)
    from expr_qc_common import QCInputError
    if args.srmDir and args.inputDir:
        print("QC input error: give --srmDir or --inputDir, not both", file=sys.stderr)
        return 2
    command = shlex.join([sys.executable, str(Path(__file__).resolve()), *(argv if argv is not None else sys.argv[1:])])
    try:
        summary = run(args.srmDir, args.sampleSheet, args.rules, args.outDir, args.targets, args.rseqcDir, args.control, args.runName,
                      input_dir=args.inputDir, matrix=args.matrix, metrics_files=args.metrics, column_renames=args.columnRenames,
                      matrix_type=args.matrixType, tx2gene=args.tx2gene, cab_criteria=args.cabCriteria, output_dir=args.outputDir,
                      run_id=args.runId, agent_request=args.agentRequest, agent_request_file=args.agentRequestFile,
                      agent_workflow=args.agentWorkflow, agent_workflow_file=args.agentWorkflowFile, command=command)
    except QCInputError as exc:
        print(f"QC input error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"verdict_counts": summary["verdict_counts"], "html": summary["files"]["html"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
