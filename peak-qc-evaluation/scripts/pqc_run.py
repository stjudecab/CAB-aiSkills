#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: pqc_run.py
# Description:
# Recorded end-to-end run: one command that satisfies the forge run-record contract.
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""Recorded end-to-end run: one command that satisfies the forge run-record contract.

``pqc_evaluate.py`` is the analysis driver; ``record_run.py`` is the reproducibility recorder. Calling the recorder by hand
needs seven separate declarations (parameters, consumed inputs, produced outputs, an environment snapshot inside the run
directory, version records, a summary that equals the recorded parameters, no composed skills). This wrapper does all of it, so a
run needs only the inputs (a results directory, a manifest or a metrics table), an output root and, after the review stop, the
reviewed sample sheet. A manifest that declares target and condition for every sample replaces the review stop.

Typical use::

    python pqc_run.py --resultsDir <REPORT> --outputRoot <OUT> --protocol cuttag      # stops (exit 3) for sample-sheet review
    python pqc_run.py --runDir <OUT>/peak-qc-evaluation-<id> --resultsDir <REPORT> --sampleSheet <SHEET> --protocol cuttag
    python pqc_run.py --manifest <MANIFEST.tsv> [--metricsTable <TABLE>] --outputRoot <OUT>    # any pipeline, declared metadata

Never edit files under the run directory by hand: the recorder cross-checks its logs and the run is marked invalid when they
disagree. Rerun the step instead.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

if __name__ == "__main__":  # bootstrap the cached skill environment before third-party imports
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from skill_env import bootstrap

    bootstrap()

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parent
RECORDER = HERE / "record_run.py"
DRIVER = HERE / "pqc_evaluate.py"
EXIT_REVIEW = 3
PACKAGES = (("adjusttext", "adjustText"), ("matplotlib-base", "matplotlib"), ("numpy", "numpy"), ("pandas", "pandas"), ("pybigwig", "pyBigWig"),
            ("scipy", "scipy"))
INPUT_FLAGS = {"resultsDir": "--resultsDir", "manifest": "--manifest", "metricsTable": "--metricsTable", "peaksDir": "--peaksDir",
               "bigwigDir": "--bigwigDir"}


def run_recorder(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    """Call record_run.py with the current interpreter.

    Args:
        *args (str): Arguments after the script name.
        check (bool): Raise on a non-zero exit status.

    Returns:
        subprocess.CompletedProcess: Completed process (stdout/stderr captured as text).
    """
    return subprocess.run([sys.executable, str(RECORDER), *args], text=True, capture_output=True, check=check)


def snapshot_environment(out: Path) -> None:
    """Write a conda explicit environment file from the active prefix without needing a conda executable.

    Each ``conda-meta/*.json`` record carries the package URL and md5, which is exactly what ``conda list --explicit --md5``
    prints.

    Args:
        out (Path): File to write.

    Raises:
        SystemExit: If the interpreter is not in a conda prefix.
    """
    meta = Path(sys.prefix) / "conda-meta"
    if not meta.is_dir():
        raise SystemExit(f"{sys.prefix} has no conda-meta directory; use a conda environment (see environment.yml).")
    lines = ["# This file may be used to create an environment using:", "# $ conda create --name <env> --file <this file>",
             f"# platform: {sys.platform}", "@EXPLICIT"]
    recs = []
    for f in sorted(meta.glob("*.json")):
        d = json.loads(f.read_text())
        if d.get("url"):
            recs.append(d["url"] + (f"#{d['md5']}" if d.get("md5") else ""))
    if not recs:
        raise SystemExit("No package URLs found in conda-meta; cannot write an explicit environment file.")
    out.write_text("\n".join(lines + recs) + "\n")


def package_versions() -> list[dict]:
    """Resolve the interpreter and dependency versions for the summary.

    Returns:
        list[dict]: Version records in the recorder's summary format.
    """
    import importlib

    recs = [{"name": "python", "version": ".".join(map(str, sys.version_info[:3])), "kind": "interpreter", "path": sys.executable,
             "versionCommand": "python --version"}]
    for name, mod in PACKAGES:
        m = importlib.import_module(mod)
        recs.append({"name": name, "version": m.__version__, "kind": "package", "path": sys.prefix,
                     "versionCommand": f'python -c "import {mod}; print({mod}.__version__)"'})
    return recs


def passthrough_parameters(args: argparse.Namespace) -> dict:
    """Collect the effective analysis parameters (explicit values and defaults that change output).

    Args:
        args (argparse.Namespace): Parsed wrapper arguments.

    Returns:
        dict: Parameter name -> JSON-serialisable value.
    """
    keys = ["protocol", "genome", "genomeFraction", "threads", "binSize", "bigwigSuffix", "coverageSet", "seed", "cellType", "skipSignal", "noCache"]
    out = {k: getattr(args, k) for k in keys if getattr(args, k, None) not in (None, False)}
    for k in ("stateBed", "stateNames", "expectedStates", "expectedPeakCounts", "blacklistBed", "thresholds", "labIdMap", "peaksDir", "bigwigDir"):
        v = getattr(args, k, None)
        if v:
            out[k] = str(v)
    return out


def driver_command(args: argparse.Namespace, qc: Path, with_sheet: bool, pub: Path | None = None) -> list[str]:
    """Build the pqc_evaluate.py command line.

    Args:
        args (argparse.Namespace): Parsed wrapper arguments.
        qc (Path): Output directory of the analysis.
        with_sheet (bool): Add the reviewed sample sheet and --overwrite (evaluation step).
        pub (Path | None): Deliverable directory (<runDir>/QC_results) passed as --publishDir.

    Returns:
        list[str]: Command.
    """
    cmd = [sys.executable, str(DRIVER), "--outDir", str(qc)]
    for key, flag in INPUT_FLAGS.items():
        if getattr(args, key, None):
            cmd += [flag, str(getattr(args, key))]
    simple = {"protocol": "--protocol", "genome": "--genome", "genomeFraction": "--genomeFraction", "threads": "--threads", "binSize": "--binSize",
              "bigwigSuffix": "--bigwigSuffix", "coverageSet": "--coverageSet", "seed": "--seed", "cellType": "--cellType", "stateBed": "--stateBed",
              "stateNames": "--stateNames", "expectedStates": "--expectedStates", "expectedPeakCounts": "--expectedPeakCounts",
              "blacklistBed": "--blacklistBed", "thresholds": "--thresholds", "labIdMap": "--labIdMap"}
    for key, flag in simple.items():
        v = getattr(args, key, None)
        if v not in (None, False):
            cmd += [flag, str(v)]
    for key, flag in (("skipSignal", "--skipSignal"), ("noCache", "--noCache"), ("noChipr", "--noChipr")):
        if getattr(args, key, False):
            cmd.append(flag)
    if getattr(args, "labelMode", None):
        cmd += ["--labelMode", args.labelMode]
    for key, flag in (("chiprScript", "--chiprScript"), ("chiprBinDir", "--chiprBinDir")):
        if getattr(args, key, None):
            cmd += [flag, str(getattr(args, key))]
    if with_sheet and getattr(args, "sampleSheet", None):
        cmd += ["--sampleSheet", str(args.sampleSheet), "--overwrite"]
    elif with_sheet:
        cmd.append("--overwrite")
    if pub is not None:
        cmd += ["--publishDir", str(pub)]
    return cmd


def build_summary(args: argparse.Namespace, qc: Path, params: dict, env_snapshot: Path, pub: Path) -> dict:
    """Compose the structured run summary from the analysis outputs.

    Args:
        args (argparse.Namespace): Parsed wrapper arguments.
        qc (Path): Analysis (working) output directory.
        params (dict): Effective parameters recorded on the evaluation step.
        env_snapshot (Path): Environment snapshot inside the run directory.

    Returns:
        dict: Summary in the record_run.py format.
    """
    s = json.loads((pub / "summary.json").read_text())
    counts = ", ".join(f"{k} {v}" for k, v in s["verdict_counts"].items() if v)
    findings = [f"{s['n_samples']} samples: {counts}"]
    for x in s["needs_attention"]:
        findings.append(f"{x.get('label', x['sample'])} {x['verdict']}: " + " ".join(x["issues"][:3]))
    findings += [f"Dataset-level: {d['message']}" for d in s["dataset_findings"]]
    findings += [f"Replicate group {g['group']}: {g['verdict']}" for g in s["replicate_groups"]]
    if s["inconclusive"]:
        findings.append("INCONCLUSIVE (missing core evidence): " + ", ".join(s["inconclusive"]))
    return {
        "status": "success",
        "whatWasDone": ["Ingested the results and stopped for sample-sheet review", "Evaluated per-sample rules, replicate reproducibility and (when configured) chromatin context with the reviewed sheet",
                        "Wrote the HTML/Markdown report and figures"],
        "findings": findings,
        "parameters": params,
        "inputs": input_records(args),
        "outputs": [{"name": "qc_results", "path": str(pub), "description": "QC_report.html (interactive dashboard), QC_report.md, summary.json, tables/, figures/"},
                    {"name": "qc", "path": str(qc), "description": "working directory: inputs/, assessment/, replicates/ (bin cache), context/"}],
        "environmentSnapshot": {"path": str(env_snapshot), "format": "conda-explicit", "method": "conda-meta package URLs of the active prefix"},
        "skillsUsed": [],
        "versions": package_versions(),
        "warnings": [],
        "assumptions": ["Metadata (target, condition, replicate group, control) comes from the reviewed sample sheet"
                        if getattr(args, "sampleSheet", None) else "Metadata (target, condition, replicate group, control) is declared by the manifest"],
        "manualSteps": ["Sample-sheet review (designed stop of pqc_evaluate.py)"],
        "limitations": ["Deterministic rules, no IDR, no LLM judgement; see references/validation-evidence.md"],
    }


def input_records(args: argparse.Namespace) -> list[dict]:
    """List the input files and directories of the run for the summary.

    Args:
        args (argparse.Namespace): Parsed wrapper arguments.

    Returns:
        list[dict]: Records with name, path and description for every input that was given.
    """
    desc = {"resultsDir": "Results directory (CAB layout auto-detected, otherwise scanned)", "manifest": "Sample manifest",
            "metricsTable": "Metrics table", "peaksDir": "Peak directory", "bigwigDir": "bigWig directory", "sampleSheet": "Reviewed sample sheet"}
    return [{"name": k, "path": str(getattr(args, k)), "description": d} for k, d in desc.items() if getattr(args, k, None)]


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point.

    Args:
        argv (list[str] | None): Argument list; defaults to sys.argv[1:].

    Returns:
        int: 0 on success, 3 when sample-sheet review is required, non-zero on errors.
    """
    ap = argparse.ArgumentParser(description="Recorded run of pqc_evaluate.py (init, ingest, evaluate, environment snapshot, finalize, validate).")
    ap.add_argument("--resultsDir", type=Path, help="Results directory of any pipeline (CAB standard report / PeakQC auto-detected).")
    ap.add_argument("--manifest", type=Path, help="Sample manifest (see references/input-layouts.md); declared target+condition replace the review stop.")
    ap.add_argument("--metricsTable", type=Path, help="Metrics TSV/CSV (column synonyms, MultiQC general statistics accepted).")
    ap.add_argument("--peaksDir", type=Path, help="Peak directory override.")
    ap.add_argument("--bigwigDir", type=Path, help="bigWig directory override.")
    ap.add_argument("--outputRoot", type=Path, help="Where the run directory is created (new run).")
    ap.add_argument("--runDir", type=Path, help="Existing run directory to continue after the review stop.")
    ap.add_argument("--sampleSheet", type=Path, help="Reviewed sample sheet; without it the run stops after ingest (exit 3).")
    repro = ap.add_argument_group("reproducibility")
    repro.add_argument("--request", "--agentRequest", dest="request", default="", help="Verbatim text of the user's request, stored as agent_request.txt (new run).")
    repro.add_argument("--agentRequestFile", type=Path, help="File holding the verbatim user request (copied as agent_request.txt; new run).")
    repro.add_argument("--agentWorkflowFile", type=Path, help="Agent workflow notes (copied as agent_workflow.md; new run).")
    repro.add_argument("--runId", help="UTC run ID YYYYMMDDTHHMMSSZ (default: generated); the run directory is <outputRoot>/peak-qc-evaluation-<runId>.")
    ap.add_argument("--protocol", choices=["chip", "cutrun", "cuttag", "atac"])
    ap.add_argument("--genome")
    ap.add_argument("--genomeFraction", type=float)
    ap.add_argument("--threads", type=int)
    ap.add_argument("--binSize", type=int)
    ap.add_argument("--bigwigSuffix")
    ap.add_argument("--coverageSet", choices=["auto", "seqDepthNorm", "spikeNorm"])
    ap.add_argument("--seed", type=int)
    ap.add_argument("--cellType")
    ap.add_argument("--stateBed", type=Path)
    ap.add_argument("--stateNames", type=Path)
    ap.add_argument("--expectedStates", type=Path)
    ap.add_argument("--expectedPeakCounts", type=Path)
    ap.add_argument("--blacklistBed", type=Path)
    ap.add_argument("--thresholds", type=Path)
    ap.add_argument("--labIdMap", type=Path)
    ap.add_argument("--skipSignal", action="store_true")
    ap.add_argument("--noCache", action="store_true")
    ap.add_argument("--labelMode", choices=["sample", "labId", "both"], help="Sample names in the figures (default sample: the full sample name).")
    ap.add_argument("--chiprScript", help="reproducible_peaks.py of the reproducible-peaks skill (default: CHIPR_SKILL_SCRIPT or PATH).")
    ap.add_argument("--chiprBinDir", help="Directory holding the chipr executable (default: CHIPR_BIN_DIR or PATH).")
    ap.add_argument("--noChipr", action="store_true", help="Do not run ChIP-R reproducible peaks.")
    args = ap.parse_args(argv)
    if bool(args.outputRoot) == bool(args.runDir):
        ap.error("Give exactly one of --outputRoot (new run) or --runDir (continue a run).")
    if not (args.resultsDir or args.manifest or args.metricsTable):
        ap.error("Give at least one input: --resultsDir, --manifest or --metricsTable.")

    if args.runDir is None:
        args.outputRoot.mkdir(parents=True, exist_ok=True)
        if args.agentRequestFile:
            req = args.agentRequestFile
        else:
            req = args.outputRoot / f"agent_request.{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}.txt"
            what = args.resultsDir or args.manifest or args.metricsTable
            req.write_text((args.request or f"Evaluate peak-based QC of {what} with peak-qc-evaluation.") + "\n")
        init = ["init", "--outputRoot", str(args.outputRoot), "--skillDir", str(SKILL_DIR), "--requestFile", str(req), "--requestCapture", "verbatim"]
        if args.agentWorkflowFile:
            init += ["--workflowFile", str(args.agentWorkflowFile)]
        if args.runId:
            init += ["--runId", args.runId]
        r = run_recorder(*init)
        run_dir = Path(r.stdout.strip().splitlines()[-1])
    else:
        run_dir = args.runDir
    qc = run_dir / "qc"
    pub = run_dir / "QC_results"  # deliverables inside the run directory, one QC_results per run
    print(f"run directory: {run_dir}")

    def step(step_id: str, desc: str, cmd: list[str], category: str = "workflow", extra: list[str] | None = None, check: bool = True) -> int:
        """Execute one command through the recorder and relay its output."""
        p = run_recorder("exec", "--runDir", str(run_dir), "--stepId", step_id, "--category", category, "--description", desc, *(extra or []), "--", *cmd, check=False)
        sys.stdout.write(p.stdout[-4000:])
        sys.stderr.write(p.stderr[-4000:])
        if check and p.returncode != 0:
            raise SystemExit(f"step {step_id} failed with status {p.returncode}")
        return p.returncode

    consumes: list[str] = []
    for key in INPUT_FLAGS:
        if getattr(args, key, None):
            consumes += ["--consumes", str(getattr(args, key))]
    declared = False
    if args.sampleSheet is None and args.manifest is not None:
        sys.path.insert(0, str(HERE))
        import pqc_inputs  # noqa: E402 - local import keeps the wrapper light when no manifest is given

        try:
            declared = bool(pqc_inputs.read_manifest(args.manifest)[1]["metadata_complete"])
        except (ValueError, FileNotFoundError) as exc:
            raise SystemExit(f"Manifest error: {exc}")
    if args.sampleSheet is None and not declared:
        rc = step("ingest", "Ingest the results and draft a sample sheet (designed stop at the review gate, exit 3)",
                  driver_command(args, qc, False), extra=consumes, check=False)
        if rc == EXIT_REVIEW:
            print(f"\nReview {qc / 'inputs' / 'sampleSheet.draft.tsv'}: fill target, target_class (or leave blank), condition, replicate_group, "
                  f"control_sample, include. Save it and rerun with:\n  --runDir {run_dir} --sampleSheet <SHEET>")
        return rc or 0

    params = passthrough_parameters(args)
    extra = consumes + (["--consumes", str(args.sampleSheet)] if args.sampleSheet else []) + ["--produces", str(qc), "--produces", str(pub)]
    for k, v in params.items():
        extra += ["--parameter", f"{k}={json.dumps(v)}"]
    retry: list[str] = []
    log_file = run_dir / "logs" / "commands.jsonl"
    if log_file.is_file():
        for line in log_file.read_text().splitlines():
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("stepId") == "ingest" and rec.get("status") != "success":
                retry = ["--retryOf", "ingest"]
    step("evaluate", "Evaluate samples, replicates and context with the reviewed sample sheet" if args.sampleSheet else
         "Evaluate samples, replicates and context with the metadata declared by the manifest", driver_command(args, qc, True, pub), extra=extra + retry)
    env = run_dir / "env-explicit.txt"
    step("environment", "Snapshot the resolved conda environment", [sys.executable, str(Path(__file__).resolve()), "--snapshotEnvTo", str(env)],
         category="environment", extra=["--produces", str(env)])
    json_path = run_dir / "run_summary_input.json"
    json_path.write_text(json.dumps(build_summary(args, qc, params, env, pub), indent=2) + "\n")
    f = run_recorder("finalize", "--runDir", str(run_dir), "--summaryFile", str(json_path), check=False)
    sys.stdout.write(f.stdout[-2000:])
    sys.stderr.write(f.stderr[-2000:])
    v = run_recorder("validate", "--runDir", str(run_dir), check=False)
    sys.stdout.write(v.stdout[-1000:])
    sys.stderr.write(v.stderr[-1000:])
    print(f"report: {pub / 'QC_report.html'}")
    return f.returncode or v.returncode


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--snapshotEnvTo":
        snapshot_environment(Path(sys.argv[2]))
        raise SystemExit(0)
    raise SystemExit(main())
