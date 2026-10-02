#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
"""Orchestrate common ChIP-Atlas exploration workflows."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import skill_env  # noqa: E402

skill_env.bootstrap()

import chipatlas_common as cc  # noqa: E402
import run_common as rc  # noqa: E402

WORKFLOWS = [
    "find-datasets",
    "retrieve-peaks",
    "intersect-user-bed",
    "check-binding-around-regions",
    "resolve-experiment-files",
    "target-genes",
    "colocalization",
]


def run_script(script: str, argv: list[str]) -> subprocess.CompletedProcess[str]:
    py = sys.executable
    cmd = [py, str(SCRIPT_DIR / script), *argv]
    return subprocess.run(cmd, check=False, capture_output=True, text=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ChIP-Atlas workflow orchestrator")
    parser.add_argument("workflow", choices=WORKFLOWS)
    parser.add_argument("--genome", default="")
    parser.add_argument("--query", default="")
    parser.add_argument("--agClass", default="")
    parser.add_argument("--agSubClass", default="")
    parser.add_argument("--clClass", default="")
    parser.add_argument("--clSubClass", default="-")
    parser.add_argument("--qval", default="05")
    parser.add_argument("--queryBed", default="")
    parser.add_argument("--chipAtlasBed", default="")
    parser.add_argument("--expid", default="")
    parser.add_argument("--baseUrl", default=cc.DEFAULT_BASE_URL)
    rc.add_reproducibility_arguments(parser)
    args = parser.parse_args(argv)

    out_dir, run_id = rc.resolve_output_dir(args)
    rc.write_agent_artifacts(out_dir, args)
    rc.append_command_log(out_dir / "logs" / "commands.log", run_id, rc.command_line_string())

    steps: list[dict] = []

    if args.workflow == "find-datasets":
        if not args.query:
            print("find-datasets requires --query", file=sys.stderr)
            return 2
        proc = run_script(
            "chipatlas_client.py",
            [
                "search-experiments",
                "--query",
                args.query,
                "--genome",
                args.genome,
                "--outputDir",
                str(out_dir),
                "--baseUrl",
                args.baseUrl,
            ],
        )
        steps.append({"step": "search-experiments", "returncode": proc.returncode, "stdout": proc.stdout[-2000:]})
    elif args.workflow == "retrieve-peaks":
        proc = run_script(
            "resolve_chipatlas_urls.py",
            [
                "assembled-bed",
                "--genome",
                args.genome,
                "--agClass",
                args.agClass,
                "--agSubClass",
                args.agSubClass,
                "--clClass",
                args.clClass,
                "--clSubClass",
                args.clSubClass,
                "--qval",
                args.qval,
                "--outputDir",
                str(out_dir),
            ],
        )
        steps.append({"step": "resolve-assembled-bed", "returncode": proc.returncode})
    elif args.workflow == "intersect-user-bed":
        if not all([args.queryBed, args.chipAtlasBed, args.genome]):
            print("intersect-user-bed requires --queryBed, --chipAtlasBed, --genome", file=sys.stderr)
            return 2
        proc = run_script(
            "intersect_bed.py",
            [
                "--queryBed",
                args.queryBed,
                "--chipAtlasBed",
                args.chipAtlasBed,
                "--genome",
                args.genome,
                "--outputPrefix",
                "intersect",
                "--outputDir",
                str(out_dir),
            ],
        )
        steps.append({"step": "intersect", "returncode": proc.returncode})
    elif args.workflow == "resolve-experiment-files":
        proc = run_script(
            "resolve_chipatlas_urls.py",
            [
                "experiment-bigwig",
                "--genome",
                args.genome,
                "--expid",
                args.expid,
                "--outputDir",
                str(out_dir),
            ],
        )
        steps.append({"step": "resolve-bigwig", "returncode": proc.returncode})
    elif args.workflow in ("target-genes", "colocalization"):
        mode = "target-genes" if args.workflow == "target-genes" else "colocalization"
        proc = run_script(
            "resolve_chipatlas_urls.py",
            [
                mode,
                "--genome",
                args.genome,
                "--agSubClass",
                args.agSubClass,
                "--clClass",
                args.clClass,
                "--outputDir",
                str(out_dir),
            ],
        )
        steps.append({"step": mode, "returncode": proc.returncode})
    else:
        print(f"Workflow {args.workflow} is documented; chain retrieve-peaks + intersect manually.", file=sys.stderr)
        return 2

    rc.write_run_metadata(
        out_dir,
        run_id,
        "run_query_workflow.py",
        {"workflow": args.workflow, "steps": steps, "genome": args.genome},
    )
    print(json.dumps({"workflow": args.workflow, "run_dir": str(out_dir), "steps": steps}, indent=2))
    return 0 if all(s.get("returncode", 1) == 0 for s in steps) else 1


if __name__ == "__main__":
    raise SystemExit(main())
