#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: pqc_chipr.py
# Description:
# ChIP-R reproducible peaks per target and condition, delegated to the reproducible-peaks skill.
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""ChIP-R reproducible peaks per target and condition, delegated to the reproducible-peaks skill.

For every target and replicate group (one condition of one target) with two or more IP peak files, the peak files are
passed to the reproducible-peaks skill CLI (``reproducible_peaks.py``), which runs ChIP-R (Newell et al., bioRxiv 2020).
Groups are never pooled across targets or across conditions: a reproducible set only makes sense for replicates of the
same antibody and the same biological condition.

The skill script is located with ``--chiprScript`` or the ``CHIPR_SKILL_SCRIPT`` environment variable, else found on
PATH. The ChIP-R executable is found in ``--chiprBinDir`` (or ``CHIPR_BIN_DIR``) or on PATH. When either is missing the
group is recorded as NOT_RUN with the reason; nothing is guessed.
"""

from __future__ import annotations

import logging
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pqc_common as pc

ENV_SCRIPT = "CHIPR_SKILL_SCRIPT"
ENV_BIN = "CHIPR_BIN_DIR"


def safe_name(text: str) -> str:
    """Make a string safe for file and prefix names.

    Args:
        text (str): Arbitrary label.

    Returns:
        str: Label with characters outside [A-Za-z0-9_.-] replaced by '_'.
    """
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(text))


def find_script(explicit: str | None) -> Path | None:
    """Locate the reproducible-peaks skill CLI.

    Args:
        explicit (str | None): Path given on the command line.

    Returns:
        Path | None: Existing reproducible_peaks.py, or None.
    """
    for cand in (explicit, os.environ.get(ENV_SCRIPT)):
        if cand and Path(cand).is_file():
            return Path(cand).resolve()
    found = shutil.which("reproducible_peaks.py")
    return Path(found).resolve() if found else None


def chipr_env(bin_dir: str | None) -> tuple[dict[str, str], str | None]:
    """Build the environment for the skill subprocess so that ChIP-R is on PATH.

    Args:
        bin_dir (str | None): Directory that contains the ``chipr`` executable (a conda env's bin).

    Returns:
        tuple[dict[str, str], str | None]: Environment dictionary and the python interpreter to run the skill with
            (``<bin_dir>/python`` when present, else the current interpreter).
    """
    env = dict(os.environ)
    directory = bin_dir or os.environ.get(ENV_BIN)
    python = sys.executable
    if directory:
        env["PATH"] = f"{directory}{os.pathsep}{env.get('PATH', '')}"
        if (Path(directory) / "python").is_file():
            python = str(Path(directory) / "python")
    return env, python


def chipr_available(env: dict[str, str]) -> str | None:
    """Return the ChIP-R executable found on the given PATH, or None.

    Args:
        env (dict[str, str]): Environment used for the subprocess.

    Returns:
        str | None: Path of the executable.
    """
    for cmd in ("chipr", "chip-r", "ChIP-R"):
        found = shutil.which(cmd, path=env.get("PATH"))
        if found:
            return found
    return None


def count_lines(path: Path) -> int | None:
    """Count the non-empty, non-header lines of a BED file.

    Args:
        path (Path): BED file written by ChIP-R.

    Returns:
        int | None: Number of peak lines, or None when the file is absent.
    """
    if not path.is_file():
        return None
    with path.open() as fh:
        return sum(1 for line in fh if line.strip() and not line.startswith(("#", "track", "browser")))


def run_group(script: Path, env: dict[str, str], python: str, target: str, group: str, files: dict[str, str],
              out_dir: Path, log: logging.Logger) -> dict:
    """Run ChIP-R on the replicate peak files of one target and one condition.

    Args:
        script (Path): reproducible_peaks.py of the reproducible-peaks skill.
        env (dict[str, str]): Environment with ChIP-R on PATH.
        python (str): Interpreter for the skill script.
        target (str): Target label (for the record only).
        group (str): Replicate group (condition) label.
        files (dict[str, str]): Sample -> peak file path (IP samples of this target and group only).
        out_dir (Path): Directory for this group's ChIP-R outputs.
        log (logging.Logger): Logger.

    Returns:
        dict: Record with status (OK or FAILED), inputs, peak counts, command and the ChIP-R -m used.
    """
    prefix = f"{safe_name(target)}.{safe_name(group)}"
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [python, str(script), "--inputFiles", ",".join(str(Path(p).resolve()) for p in files.values()),
           "--outputDir", str(out_dir), "--outputPrefix", prefix, "--overwrite"]
    log.info("ChIP-R %s / %s: %d replicate peak files", target, group, len(files))
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env, check=False)
    rec = {"target": target, "group": group, "inputs": list(files), "n_inputs": len(files),
           "command": " ".join(shlex.quote(c) for c in cmd), "exit_code": proc.returncode, "prefix": prefix,
           "output_dir": str(out_dir)}
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-4:]
        rec.update({"status": "FAILED", "error": " | ".join(tail)})
        log.error("ChIP-R failed for %s / %s: %s", target, group, rec["error"])
        return rec
    optimal = out_dir / f"{prefix}_optimal.bed"
    rec.update({"status": "OK", "optimal_bed": str(optimal), "optimal_peaks": count_lines(optimal),
                "all_ranked_peaks": count_lines(out_dir / f"{prefix}_all.bed"),
                "min_entries": len(files) - 1})
    return rec


def run_all(groups: dict[tuple[str, str], dict[str, str]], out: Path, script_arg: str | None, bin_arg: str | None,
            log: logging.Logger) -> dict:
    """Run ChIP-R for every (target, replicate group) and write the record table.

    Args:
        groups (dict[tuple[str, str], dict[str, str]]): (target, group) -> {sample: peak file} for IP samples with peaks.
        out (Path): Replicate output directory; ChIP-R outputs go to out/chipr/<target>.<group>/.
        script_arg (str | None): Path to reproducible_peaks.py, or None to use the environment or PATH.
        bin_arg (str | None): Directory containing the chipr executable, or None.
        log (logging.Logger): Logger.

    Returns:
        dict: {'status': 'RUN'|'NOT_RUN', 'reason': str, 'groups': [record, ...]}. Also writes chipr_groups.tsv.
    """
    env, python = chipr_env(bin_arg)
    script = find_script(script_arg)
    if script is None:
        reason = (f"reproducible-peaks skill script not found: pass --chiprScript or set {ENV_SCRIPT}. "
                  "ChIP-R reproducible peaks were not computed.")
        log.warning(reason)
        return {"status": "NOT_RUN", "reason": reason, "groups": []}
    if chipr_available(env) is None:
        reason = (f"ChIP-R executable not found on PATH: pass --chiprBinDir or set {ENV_BIN}, or install with "
                  "'conda install bioconda::chip-r'. ChIP-R reproducible peaks were not computed.")
        log.warning(reason)
        return {"status": "NOT_RUN", "reason": reason, "groups": []}
    recs = []
    for (target, group), files in sorted(groups.items()):
        recs.append(run_group(script, env, python, target, group, files, out / "chipr" / f"{safe_name(target)}.{safe_name(group)}", log))
    import pandas as pd
    pd.DataFrame([{k: v for k, v in r.items() if k not in {"command"}} | {"inputs": ",".join(r["inputs"])} for r in recs]).to_csv(
        out / "chipr_groups.tsv", sep="\t", index=False, na_rep="NA")
    pc.write_json(out / "chipr_commands.json", {f"{r['target']} / {r['group']}": r["command"] for r in recs})
    return {"status": "RUN", "reason": f"{len(recs)} target-condition group(s) run with ChIP-R via {script.name}", "script": str(script), "groups": recs}
