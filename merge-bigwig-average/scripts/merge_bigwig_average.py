#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: merge_bigwig_average.py
# Description:
# Audited wrapper around merge_bigwig.sh: average N bigWig tracks into one.
#########################################################################
"""Average two or more bigWig tracks into one bigWig, with a full audit trail.

The arithmetic is done by the bundled ``merge_bigwig.sh``: UCSC ``bigWigMerge``
sums signal per base across the inputs (bases missing from a track count as 0),
``awk`` multiplies by 1/N so the value is the mean of the N tracks, GNU ``sort``
orders the bedGraph, and ``bedGraphToBigWig`` writes the output.

This wrapper adds what the shell helper lacks: input validation, bundled
chrom.sizes aliases (``hg38``, ``hg19``, ``mm10``, ``mm9``), refusal to
overwrite, ``logs/merge_bigwig_average.log``, ``logs/commands.log``,
``agent_request.txt`` / ``agent_workflow.md``, and ``run_metadata.json`` with
resolved tool paths/versions and a ``bigWigInfo`` summary of the output.

Example:
    python scripts/merge_bigwig_average.py \
        --output agentResults/merge-bigwig-average-RUNID/merged.bw \
        --chromSizes auto --inputs rep1.bw rep2.bw --runId RUNID
"""

import argparse
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

SKILL_NAME = "merge-bigwig-average"
SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
CHROM_SIZES_DIR = SKILL_DIR / "assets" / "chrSizes"
MERGE_SCRIPT = SCRIPT_DIR / "merge_bigwig.sh"
UCSC_TOOLS = ("bigWigMerge", "bedGraphToBigWig", "bigWigInfo")
LOGGER = logging.getLogger("merge_bigwig_average")


def bundledAssemblies() -> List[str]:
    """Return assembly names with a bundled chrom.sizes file.

    Returns:
        List[str]: Sorted assembly names (e.g. ``hg38``).
    """
    return sorted(p.name[: -len(".chrom.sizes")] for p in CHROM_SIZES_DIR.glob("*.chrom.sizes"))


def resolveChromSizes(value: str) -> str:
    """Resolve ``--chromSizes`` to ``auto`` or an existing chrom.sizes path.

    Args:
        value (str): ``auto``, a bundled assembly name, or a file path.

    Returns:
        str: ``auto`` or an absolute file path.

    Raises:
        FileNotFoundError: If the value is neither ``auto``, a bundled assembly,
            nor an existing file.
    """
    if value == "auto":
        return value
    bundled = CHROM_SIZES_DIR / f"{value}.chrom.sizes"
    if bundled.is_file():
        return str(bundled)
    path = Path(value).expanduser()
    if path.is_file():
        return str(path.resolve())
    raise FileNotFoundError(
        f"--chromSizes {value!r} is not 'auto', a bundled assembly ({', '.join(bundledAssemblies())}), "
        "or an existing tab-separated chrom.sizes file."
    )


def validateChromSizes(path: str) -> int:
    """Check that a chrom.sizes file has name<TAB>positive-integer rows.

    Args:
        path (str): chrom.sizes path.

    Returns:
        int: Number of chromosomes listed.

    Raises:
        ValueError: If a row is malformed or the file is empty.
    """
    count = 0
    with open(path, encoding="utf-8") as handle:
        for lineNo, line in enumerate(handle, 1):
            if not line.strip():
                continue
            fields = line.rstrip("\n").split("\t")
            if len(fields) < 2 or not fields[1].isdigit() or int(fields[1]) <= 0:
                raise ValueError(f"{path}:{lineNo}: expected '<chrom>\\t<length>', found {line.strip()!r}")
            count += 1
    if count == 0:
        raise ValueError(f"chrom.sizes file is empty: {path}")
    return count


def resolveUcscTool(name: str) -> Optional[str]:
    """Locate a UCSC kent utility the same way ``merge_bigwig.sh`` does.

    Args:
        name (str): Executable name.

    Returns:
        Optional[str]: Absolute path, or ``None`` when not found.
    """
    binDir = os.environ.get("UCSC_BINDIR")
    if binDir and os.access(os.path.join(binDir, name), os.X_OK):
        return os.path.join(binDir, name)
    return shutil.which(name)


def ucscToolVersion(path: str) -> str:
    """Return the version string a kent utility prints in its usage text.

    Args:
        path (str): Executable path.

    Returns:
        str: e.g. ``"v2"`` / ``"2.10"`` or ``"unknown"``.
    """
    try:
        completed = subprocess.run([path], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    match = re.search(r"\b(?:v(?:ersion)?\s*)(\d+(?:\.\d+)*)", completed.stdout)
    return match.group(1) if match else "unknown"


def collectToolVersions() -> Dict[str, str]:
    """Collect resolved tool paths and versions.

    Returns:
        Dict[str, str]: Tool name to ``version (path)`` plus Python and script paths.
    """
    versions = {
        "python": sys.version.split()[0],
        "script": Path(__file__).resolve().as_posix(),
        "merge_bigwig.sh": MERGE_SCRIPT.as_posix(),
    }
    for tool in UCSC_TOOLS:
        path = resolveUcscTool(tool)
        versions[tool] = f"{ucscToolVersion(path)} ({path})" if path else "absent"
    sortPath = shutil.which("sort")
    if sortPath:
        first = subprocess.run([sortPath, "--version"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
        versions["sort"] = (first.stdout.splitlines() or ["unknown"])[0] + f" ({sortPath})"
    return versions


def bigwigSummary(path: Path) -> Dict[str, str]:
    """Parse ``bigWigInfo`` output for a bigWig.

    Args:
        path (Path): bigWig file.

    Returns:
        Dict[str, str]: Keys such as ``chromCount``, ``basesCovered``, ``mean``, ``min``, ``max``, ``std``.
    """
    tool = resolveUcscTool("bigWigInfo")
    if not tool:
        return {}
    completed = subprocess.run([tool, str(path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    summary = {}
    for line in completed.stdout.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            summary[key.strip()] = value.strip().replace(",", "")
    return summary


def buildParser() -> argparse.ArgumentParser:
    """Build the CLI parser.

    Returns:
        argparse.ArgumentParser: Configured parser.
    """
    parser = argparse.ArgumentParser(description="Average two or more bigWig tracks (mean per base) with an audit trail.")
    parser.add_argument("--output", required=True, help="Output bigWig path (inside the run directory).")
    parser.add_argument("--chromSizes", required=True, help="'auto' (union of input chromosome sizes), a bundled assembly (hg38, hg19, mm10, mm9), or a chrom.sizes path.")
    parser.add_argument("--inputs", nargs="+", required=True, help="Two or more input bigWig files on the same assembly.")
    parser.add_argument("--sortMemGb", type=float, default=1.0, help="Memory for GNU sort in GB (-g). [1]")
    parser.add_argument("--tmpDir", default="", help="Temporary directory for the intermediate bedGraph and sort (-T). Default: <outputDir>/tmp.")
    parser.add_argument("--overwrite", action="store_true", help="Replace an existing output bigWig.")
    sys.path.insert(0, str(SCRIPT_DIR))
    from run_logging import addReproducibilityArguments

    addReproducibilityArguments(parser)
    return parser


def main() -> int:
    """Run the CLI.

    Returns:
        int: 0 on success, 1 on validation or merge failure.
    """
    sys.path.insert(0, str(SCRIPT_DIR))
    from skill_env import bootstrap

    bootstrap()
    from run_logging import appendCommandLog, commandLineString, configureLogging, runIdUtc, writeAgentArtifacts, writeRunMetadata

    args = buildParser().parse_args()
    output = Path(args.output).expanduser().resolve()
    outputDir = Path(args.outputDir).expanduser().resolve() if args.outputDir else output.parent
    runId = args.runId or runIdUtc()
    logFile = outputDir / "logs" / "merge_bigwig_average.log"
    commandsLog = outputDir / "logs" / "commands.log"
    configureLogging(logFile)
    appendCommandLog(commandsLog, runId, commandLineString())
    LOGGER.info("Run ID: %s", runId)
    LOGGER.info("Command: %s", commandLineString())
    LOGGER.info("Working directory: %s", os.getcwd())
    LOGGER.info("Output directory: %s", outputDir)
    toolVersions = collectToolVersions()
    LOGGER.info("Tool versions: %s", toolVersions)
    requestPath, workflowPath = writeAgentArtifacts(
        outputDir, args,
        requestEnvVar="MERGE_BIGWIG_AVERAGE_AGENT_REQUEST",
        workflowEnvVar="MERGE_BIGWIG_AVERAGE_AGENT_WORKFLOW",
    )

    inputs = [Path(p).expanduser().resolve() for p in args.inputs]
    try:
        if len(inputs) < 2:
            raise ValueError(f"Need at least two input bigWigs; got {len(inputs)}.")
        missing = [str(p) for p in inputs if not p.is_file()]
        if missing:
            raise FileNotFoundError(f"Input bigWig(s) not found: {', '.join(missing)}")
        if len(set(inputs)) != len(inputs):
            raise ValueError("The same bigWig is listed more than once; each input is weighted equally, so duplicates bias the mean.")
        if output in inputs:
            raise ValueError("--output must not be one of the inputs.")
        if output.exists() and not args.overwrite:
            raise FileExistsError(f"Output exists: {output}. Pass --overwrite or choose a new run directory.")
        absent = [t for t in UCSC_TOOLS if not resolveUcscTool(t)]
        if absent:
            raise RuntimeError(f"UCSC tools not found: {', '.join(absent)}. Run 'bash scripts/ensure_env.sh' or set UCSC_BINDIR.")
        chromSizes = resolveChromSizes(args.chromSizes)
        nChrom = validateChromSizes(chromSizes) if chromSizes != "auto" else None
        if args.sortMemGb <= 0:
            raise ValueError("--sortMemGb must be > 0.")
    except (ValueError, FileNotFoundError, FileExistsError, RuntimeError) as exc:
        LOGGER.error("%s", exc)
        return 1

    tmpDir = Path(args.tmpDir).expanduser().resolve() if args.tmpDir else outputDir / "tmp"
    tmpDir.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        output.unlink()
    cmd = ["bash", str(MERGE_SCRIPT), "-g", str(args.sortMemGb), "-T", str(tmpDir), str(output), chromSizes, *map(str, inputs)]
    LOGGER.info("Running: %s", " ".join(cmd))
    process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    for line in process.stdout:
        LOGGER.info("merge_bigwig.sh: %s", line.rstrip())
    returnCode = process.wait()
    if not args.tmpDir:
        shutil.rmtree(tmpDir, ignore_errors=True)
    if returnCode != 0 or not output.is_file() or output.stat().st_size == 0:
        LOGGER.error("merge_bigwig.sh failed (exit %s); see %s", returnCode, logFile)
        return 1

    autoSizes = Path(str(output) + ".chromSizes.txt")
    outputs = [str(output)] + ([str(autoSizes)] if chromSizes == "auto" and autoSizes.is_file() else [])
    summary = {
        "n_inputs": len(inputs),
        "norm_factor": 1.0 / len(inputs),
        "chrom_sizes_rows": nChrom if nChrom is not None else (validateChromSizes(str(autoSizes)) if autoSizes.is_file() else None),
        "output_bigwiginfo": bigwigSummary(output),
    }
    LOGGER.info("Output summary: %s", summary["output_bigwiginfo"])
    writeRunMetadata(
        outputDir / "run_metadata.json",
        skill=SKILL_NAME,
        script=Path(__file__).name,
        runId=runId,
        inputs=[{"path": str(p), "role": "input_bigwig"} for p in inputs]
        + ([{"path": chromSizes, "role": "chrom_sizes"}] if chromSizes != "auto" else []),
        outputDirectory=outputDir,
        outputPrefix=str(output),
        parameters={"chromSizes": args.chromSizes, "chromSizesResolved": chromSizes, "sortMemGb": args.sortMemGb,
                    "tmpDir": str(tmpDir), "overwrite": args.overwrite, "aggregation": "mean (sum / N; missing bases = 0)"},
        toolVersions=toolVersions,
        summary=summary,
        outputs=[p for p in outputs if Path(p).exists()],
        agentRequestFile=requestPath,
        agentWorkflowFile=workflowPath,
        logs={"merge_bigwig_average.log": str(logFile), "commands.log": str(commandsLog)},
        attribution={
            "method": "UCSC bigWigMerge + bedGraphToBigWig (Kent et al. 2010), scaled by 1/N to a per-base mean",
            "skill_package": "CAB-aiSkills merge-bigwig-average 0.2.0",
            "note": "Agent chose inputs and chrom sizes; merge_bigwig.sh (after W. Resch) and kent utilities did the arithmetic.",
        },
        citationKeys=["ucsc-bigwig", "resch-merge-bigwig"],
    )
    LOGGER.info("Wrote %s and %s", output, outputDir / "run_metadata.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
