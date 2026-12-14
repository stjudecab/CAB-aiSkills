#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
# Part of the CAB-aiSkills `colorblind-sim` skill.
# Licensed under CC BY-NC-SA 4.0 (see repository LICENSE.txt).
"""Bootstrap the persistent skill venv before running CLI scripts.

The reusable environment lives outside the repo at:
    ~/.cache/cursor-skills/colorblind-sim/venv/

Set COLORBLIND_SIM_SKIP_ENV_BOOTSTRAP=1 to bypass (e.g. pytest).
Keep this module importable on old host interpreters (Python 3.6+): it runs
before the re-exec into the skill venv.
Rebuild with: scripts/ensure_env.sh --force-rebuild
"""

import os
import subprocess
import sys
from pathlib import Path

ENV_ACTIVE_VAR = "COLORBLIND_SIM_ENV_ACTIVE"
SKIP_VAR = "COLORBLIND_SIM_SKIP_ENV_BOOTSTRAP"


def ensureEnvScript() -> Path:
    """Return the path to ``ensure_env.sh``.

    Returns:
        Path: Absolute path to the shell helper.
    """
    return Path(__file__).resolve().parent / "ensure_env.sh"


def runEnsureEnv(*args: str) -> str:
    """Run ``ensure_env.sh`` and return trimmed stdout.

    Args:
        *args: Arguments forwarded to ``ensure_env.sh``.

    Returns:
        str: Trimmed stdout from the helper.

    Raises:
        RuntimeError: When the helper script is missing.
        subprocess.CalledProcessError: When the helper exits non-zero.
    """
    script = ensureEnvScript()
    if not script.is_file():
        raise RuntimeError(f"Missing environment helper: {script}")
    completed = subprocess.run(
        ["bash", str(script), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
    )
    return completed.stdout.strip()


def prependEnvBinToPath(prefix: str) -> None:
    """Prepend ``<prefix>/bin`` to ``PATH`` when not already first.

    Args:
        prefix (str): Venv environment prefix.
    """
    bin_dir = str(Path(prefix) / "bin")
    path = os.environ.get("PATH", "")
    path_entries = path.split(os.pathsep) if path else []
    if not path_entries or path_entries[0] != bin_dir:
        os.environ["PATH"] = os.pathsep.join([bin_dir, path]) if path else bin_dir


def bootstrap() -> None:
    """Ensure the persistent skill env and re-exec with its Python if needed.

    When the current interpreter already matches the cached env, only ``PATH`` is
    updated so ``cbviz`` / ``cbviz-fast`` resolve. Otherwise this process is
    replaced via ``os.execve`` using the cached interpreter.
    """
    if os.environ.get(ENV_ACTIVE_VAR) == "1":
        return
    if os.environ.get(SKIP_VAR) == "1":
        return

    python_path = runEnsureEnv("--print-python")
    prefix = runEnsureEnv("--print-prefix")
    # Compare environments, not interpreter files: a venv's bin/python is a
    # symlink to the host interpreter, so resolving both paths would wrongly
    # match the host Python and skip the re-exec.
    target = Path(python_path)

    if Path(sys.prefix).resolve() == Path(prefix).resolve():
        os.environ[ENV_ACTIVE_VAR] = "1"
        prependEnvBinToPath(prefix)
        return

    env = os.environ.copy()
    env[ENV_ACTIVE_VAR] = "1"
    prependEnvBinToPath(prefix)
    env["PATH"] = os.environ["PATH"]
    os.execve(str(target), [str(target), *sys.argv], env)
