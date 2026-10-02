#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
"""Bootstrap persistent Conda env for chip-atlas-explorer scripts."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ENV_ACTIVE_VAR = "CHIP_ATLAS_EXPLORER_ENV_ACTIVE"
SKIP_VAR = "CHIP_ATLAS_EXPLORER_SKIP_ENV_BOOTSTRAP"


def ensure_env_script() -> Path:
    return Path(__file__).resolve().parent / "ensure_env.sh"


def run_ensure_env(*args: str) -> str:
    script = ensure_env_script()
    if not script.is_file():
        raise RuntimeError(f"Missing environment helper: {script}")
    completed = subprocess.run(
        ["bash", str(script), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return completed.stdout.strip()


def prepend_env_bin(prefix: str) -> None:
    bin_dir = str(Path(prefix) / "bin")
    path = os.environ.get("PATH", "")
    entries = path.split(os.pathsep) if path else []
    if not entries or entries[0] != bin_dir:
        os.environ["PATH"] = os.pathsep.join([bin_dir, path]) if path else bin_dir


def bootstrap() -> None:
    if os.environ.get(ENV_ACTIVE_VAR) == "1":
        return
    if os.environ.get(SKIP_VAR) == "1":
        return
    python_path = run_ensure_env("--print-python")
    prefix = run_ensure_env("--print-prefix")
    current = Path(sys.executable).resolve()
    target = Path(python_path).resolve()
    if current == target:
        os.environ[ENV_ACTIVE_VAR] = "1"
        prepend_env_bin(prefix)
        return
    env = os.environ.copy()
    env[ENV_ACTIVE_VAR] = "1"
    prepend_env_bin(prefix)
    env["PATH"] = os.environ["PATH"]
    os.execve(str(target), [str(target), *sys.argv], env)
