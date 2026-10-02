#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
"""Reproducibility helpers for chip-atlas-explorer runs."""

from __future__ import annotations

import argparse
import json
import logging
import os
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

SKILL_NAME = "chip-atlas-explorer"


def run_id_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def default_run_root() -> Path:
    root = os.environ.get("SKILL_RUN_ROOT", str(Path.home() / ".cache" / "cursor-skill-runs"))
    return Path(root).expanduser()


def create_run_directory(run_id: Optional[str] = None) -> Path:
    rid = run_id or run_id_utc()
    run_dir = default_run_root() / SKILL_NAME / f"{SKILL_NAME}-{rid}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "results").mkdir(exist_ok=True)
    (run_dir / "prepared").mkdir(exist_ok=True)
    (run_dir / "logs").mkdir(exist_ok=True)
    return run_dir


def command_line_string() -> str:
    return "python " + " ".join(shlex.quote(str(part)) for part in sys.argv)


def configure_logging(log_file: Optional[Path] = None) -> None:
    root = logging.getLogger()
    for handler in root.handlers[:]:
        root.removeHandler(handler)
        handler.close()
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file))
    formatter = logging.Formatter(
        "[%(asctime)s] %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    for handler in handlers:
        handler.setFormatter(formatter)
        root.addHandler(handler)
    root.setLevel(logging.INFO)


def append_command_log(commands_log: Path, run_id: str, command: str) -> None:
    commands_log.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).isoformat()
    with open(commands_log, "a", encoding="utf-8") as handle:
        handle.write(f"[{timestamp}] run_id={run_id}\n{command}\n\n")


def read_optional_text(
    inline: Optional[str],
    file_path: Optional[str],
    env_var: Optional[str] = None,
) -> Optional[str]:
    if inline:
        return inline.strip()
    if file_path:
        return Path(file_path).expanduser().read_text(encoding="utf-8").strip()
    if env_var and os.environ.get(env_var):
        return os.environ[env_var].strip()
    return None


def write_optional_text(output_dir: Path, filename: str, content: Optional[str]) -> Optional[Path]:
    if not content:
        return None
    out_path = output_dir / filename
    out_path.write_text(content.rstrip() + "\n", encoding="utf-8")
    return out_path


def add_reproducibility_arguments(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("reproducibility")
    group.add_argument("--runId", default="", help="UTC run ID (YYYYMMDDTHHMMSSZ).")
    group.add_argument("--outputDir", default="", help="Run directory for artifacts.")
    group.add_argument("--agentRequest", default="")
    group.add_argument("--agentRequestFile", default="")
    group.add_argument("--agentWorkflow", default="")
    group.add_argument("--agentWorkflowFile", default="")


def write_agent_artifacts(output_dir: Path, args: argparse.Namespace) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    request = read_optional_text(
        args.agentRequest or None,
        args.agentRequestFile or None,
        "CHIP_ATLAS_EXPLORER_AGENT_REQUEST",
    )
    write_optional_text(output_dir, "agent_request.txt", request)
    workflow = read_optional_text(
        args.agentWorkflow or None,
        args.agentWorkflowFile or None,
        "CHIP_ATLAS_EXPLORER_AGENT_WORKFLOW",
    )
    write_optional_text(output_dir, "agent_workflow.md", workflow)


def write_run_metadata(
    output_dir: Path,
    run_id: str,
    script_name: str,
    extra: Optional[Dict[str, Any]] = None,
) -> Path:
    meta: Dict[str, Any] = {
        "skill": SKILL_NAME,
        "run_id": run_id,
        "script": script_name,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "command": command_line_string(),
    }
    if extra:
        meta.update(extra)
    path = output_dir / "run_metadata.json"
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(meta, handle, indent=2)
        handle.write("\n")
    return path


def resolve_output_dir(args: argparse.Namespace) -> tuple[Path, str]:
    run_id = args.runId or run_id_utc()
    if args.outputDir:
        out = Path(args.outputDir).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        (out / "logs").mkdir(exist_ok=True)
        return out, run_id
    out = create_run_directory(run_id)
    return out, run_id
