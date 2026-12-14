#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: motif_locate.py
# Description:
# Locate exact or IUPAC-degenerate motifs in a FASTA with `seqkit locate` and
# export sorted BED6 (optionally merged) plus a per-chromosome/strand summary.
#########################################################################

"""Locate DNA motifs genome-wide with seqkit and export sorted BED6.

The script

1. writes the requested motifs to ``<outputDir>/motifs.fa`` (one record per motif),
2. runs ``seqkit locate -f motifs.fa`` on the reference FASTA (IUPAC codes via
   ``-d``, case-insensitive via ``-i``, both strands unless
   ``--onlyPositiveStrand``),
3. converts seqkit's 1-based, inclusive ``start``/``end`` to 0-based,
   half-open BED (``bedStart = start - 1``, ``bedEnd = end``),
4. sorts the BED with ``LC_ALL=C sort -k1,1 -k2,2n -k3,3n -k6,6`` (or
   ``bedtools sort`` with ``--sortTool bedtools``),
5. optionally merges overlapping hits with ``bedtools merge``,
6. writes a hit-count summary TSV and the CAB-aiSkills audit trail
   (``logs/motif_locate.log``, ``logs/commands.log``, ``run_metadata.json``).

Example:
    python scripts/motif_locate.py \\
        --fasta genome.fa \\
        --motif EcoRI=GAATTC --motif WGATAR \\
        --outputPrefix agentResults/motif-seqkit-locate-RUNID/motifs \\
        --runId RUNID --agentRequestFile request.txt
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Iterable, Iterator, TextIO

SKILL_NAME = "motif-seqkit-locate"
SKILL_VERSION = "0.2.0"
SCRIPT_NAME = Path(__file__).name
SCRIPT_STEM = Path(__file__).stem
LOGGER = logging.getLogger(SCRIPT_STEM)
IUPAC_PATTERN = re.compile(r"^[ACGTURYSWKMBDHVNacgturyswkmbdhvn]+$")
MOTIF_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_.:+-]+$")
SEQKIT_COLUMNS = ["seqID", "patternName", "pattern", "strand", "start", "end"]
MERGE_MODES = ("none", "stranded", "unstranded")


class MotifLocateError(Exception):
    """Represent an invalid input or a failed external command."""


def runIdUtc() -> str:
    """Return a UTC run identifier in ``YYYYMMDDTHHMMSSZ`` form.

    Returns:
        str: Timestamp-based run ID.
    """
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def configureLogging(logPath: Path) -> None:
    """Configure console and file logging.

    Args:
        logPath (Path): Plain-text log file, created with its parent directory.
    """
    logPath.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(
        "###\t[%(asctime)s] %(filename)s:%(lineno)d: %(funcName)s %(levelname)s: %(message)s"
    )
    LOGGER.setLevel(logging.INFO)
    LOGGER.handlers.clear()
    fileHandler = logging.FileHandler(logPath, encoding="utf-8")
    fileHandler.setFormatter(formatter)
    consoleHandler = logging.StreamHandler(sys.stderr)
    consoleHandler.setFormatter(formatter)
    LOGGER.addHandler(fileHandler)
    LOGGER.addHandler(consoleHandler)
    LOGGER.propagate = False


def commandString(argv: list[str]) -> str:
    """Quote an argument vector for shell replay.

    Args:
        argv (list[str]): Arguments including the program name.

    Returns:
        str: Shell-quoted command line.
    """
    return " ".join(shlex.quote(str(value)) for value in argv)


def appendCommandLog(logsDir: Path, runId: str, command: str) -> Path:
    """Append one invocation block to ``logs/commands.log``.

    Args:
        logsDir (Path): Run ``logs/`` directory.
        runId (str): Run identifier.
        command (str): Exact command line.

    Returns:
        Path: Path to ``commands.log``.
    """
    logsDir.mkdir(parents=True, exist_ok=True)
    path = logsDir / "commands.log"
    stamp = dt.datetime.now(dt.timezone.utc).isoformat()
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"[{stamp}] run_id={runId}\n{command}\n\n")
    return path


def parseMotifArgument(value: str, index: int) -> tuple[str, str]:
    """Parse one ``--motif`` value of the form ``PATTERN`` or ``NAME=PATTERN``.

    Args:
        value (str): Raw CLI value.
        index (int): 1-based position, used only in error messages.

    Returns:
        tuple[str, str]: Motif name and upper-case pattern.

    Raises:
        MotifLocateError: When the name or pattern is invalid.
    """
    if "=" in value:
        name, pattern = value.split("=", 1)
    else:
        name, pattern = value, value
    name, pattern = name.strip(), pattern.strip()
    if not pattern or not IUPAC_PATTERN.match(pattern):
        raise MotifLocateError(
            f"--motif #{index} '{value}': pattern must contain only IUPAC DNA codes "
            "(A C G T U R Y S W K M B D H V N); found other characters or an empty pattern."
        )
    if not MOTIF_NAME_PATTERN.match(name):
        raise MotifLocateError(
            f"--motif #{index} '{value}': name must match [A-Za-z0-9_.:+-]+ "
            "(no spaces or tabs, because it becomes the BED name column)."
        )
    return name, pattern.upper()


def readMotifFasta(path: Path) -> list[tuple[str, str]]:
    """Read motifs from a FASTA file (header first word = name).

    Args:
        path (Path): Motif FASTA.

    Returns:
        list[tuple[str, str]]: ``(name, pattern)`` pairs.

    Raises:
        MotifLocateError: When the file is missing, empty, or malformed.
    """
    if not path.is_file():
        raise MotifLocateError(f"--motifFile not found: {path}")
    motifs: list[tuple[str, str]] = []
    name: str | None = None
    chunks: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith(">"):
            if name is not None:
                motifs.append((name, "".join(chunks)))
            name = line[1:].split()[0] if line[1:].split() else ""
            chunks = []
        elif name is None:
            raise MotifLocateError(f"{path}: sequence line before the first '>' header.")
        else:
            chunks.append(line)
    if name is not None:
        motifs.append((name, "".join(chunks)))
    if not motifs:
        raise MotifLocateError(f"{path}: no FASTA records found.")
    return [parseMotifArgument(f"{n}={p}", i) for i, (n, p) in enumerate(motifs, 1)]


def collectMotifs(motifArgs: list[str] | None, motifFile: Path | None) -> list[tuple[str, str]]:
    """Combine ``--motif`` and ``--motifFile`` inputs and check name uniqueness.

    Args:
        motifArgs (list[str] | None): Raw ``--motif`` values.
        motifFile (Path | None): Optional motif FASTA.

    Returns:
        list[tuple[str, str]]: Unique ``(name, pattern)`` pairs in input order.

    Raises:
        MotifLocateError: When no motif is given or names collide.
    """
    motifs = [parseMotifArgument(v, i) for i, v in enumerate(motifArgs or [], 1)]
    if motifFile is not None:
        motifs.extend(readMotifFasta(motifFile))
    if not motifs:
        raise MotifLocateError("Provide at least one --motif or a --motifFile.")
    counts = Counter(name for name, _ in motifs)
    duplicated = sorted(name for name, count in counts.items() if count > 1)
    if duplicated:
        raise MotifLocateError(
            "Motif names must be unique (they label BED rows); duplicated: " + ", ".join(duplicated)
        )
    return motifs


def writeMotifFasta(motifs: list[tuple[str, str]], path: Path) -> Path:
    """Write motifs as the FASTA pattern file passed to ``seqkit locate -f``.

    Args:
        motifs (list[tuple[str, str]]): ``(name, pattern)`` pairs.
        path (Path): Output FASTA path.

    Returns:
        Path: The written path.
    """
    path.write_text("".join(f">{name}\n{pattern}\n" for name, pattern in motifs), encoding="utf-8")
    return path


def buildSeqkitCommand(
    seqkit: str,
    fasta: Path,
    motifFasta: Path,
    onlyPositiveStrand: bool,
    threads: int,
) -> list[str]:
    """Build the ``seqkit locate`` argument vector.

    Args:
        seqkit (str): seqkit executable.
        fasta (Path): Reference FASTA (plain or gzip).
        motifFasta (Path): Motif FASTA for ``-f``.
        onlyPositiveStrand (bool): Add ``-P`` to search the + strand only.
        threads (int): Value for ``-j``.

    Returns:
        list[str]: Command arguments.
    """
    command = [seqkit, "locate", "-i", "-d", "-f", str(motifFasta), "-j", str(threads)]
    if onlyPositiveStrand:
        command.append("-P")
    command.append(str(fasta))
    return command


def seqkitRowsToBed(lines: Iterable[str]) -> Iterator[tuple[str, int, int, str, int, str]]:
    """Convert ``seqkit locate`` TSV rows to BED6 tuples.

    seqkit reports ``start`` and ``end`` as 1-based, inclusive coordinates on the
    forward strand for both ``+`` and ``-`` hits. BED is 0-based, half-open, so
    ``bedStart = start - 1`` and ``bedEnd = end``.

    Args:
        lines (Iterable[str]): seqkit TSV lines, header included.

    Yields:
        tuple[str, int, int, str, int, str]: ``(chrom, start, end, name, 0, strand)``.

    Raises:
        MotifLocateError: When the header or a row is malformed.
    """
    columnIndex: dict[str, int] | None = None
    for lineNumber, raw in enumerate(lines, 1):
        line = raw.rstrip("\n")
        if not line:
            continue
        fields = line.split("\t")
        if columnIndex is None:
            missing = [c for c in SEQKIT_COLUMNS if c not in fields]
            if missing:
                raise MotifLocateError(
                    "seqkit locate header lacks columns " + ", ".join(missing) + f"; got: {line}"
                )
            columnIndex = {name: fields.index(name) for name in SEQKIT_COLUMNS}
            continue
        try:
            start = int(fields[columnIndex["start"]])
            end = int(fields[columnIndex["end"]])
        except (IndexError, ValueError) as exc:
            raise MotifLocateError(f"seqkit output line {lineNumber} is malformed: {line}") from exc
        strand = fields[columnIndex["strand"]]
        if start < 1 or end < start or strand not in {"+", "-"}:
            raise MotifLocateError(
                f"seqkit output line {lineNumber} has invalid coordinates or strand: {line}"
            )
        yield (fields[columnIndex["seqID"]], start - 1, end, fields[columnIndex["patternName"]], 0, strand)


def writeBed(rows: Iterable[tuple[str, int, int, str, int, str]], handle: TextIO) -> Counter:
    """Write BED6 rows and count hits per motif, chromosome and strand.

    Args:
        rows (Iterable[tuple]): BED6 tuples.
        handle (TextIO): Writable text handle.

    Returns:
        Counter: Counts keyed by ``(motif, chrom, strand)``.
    """
    counts: Counter = Counter()
    for chrom, start, end, name, score, strand in rows:
        handle.write(f"{chrom}\t{start}\t{end}\t{name}\t{score}\t{strand}\n")
        counts[(name, chrom, strand)] += 1
    return counts


def runSeqkitToBed(command: list[str], bedPath: Path, rawTsvPath: Path | None) -> Counter:
    """Run seqkit, stream its TSV through the converter and write unsorted BED.

    Args:
        command (list[str]): seqkit command.
        bedPath (Path): Unsorted BED output.
        rawTsvPath (Path | None): When set, also keep the raw seqkit TSV here.

    Returns:
        Counter: Hit counts keyed by ``(motif, chrom, strand)``.

    Raises:
        MotifLocateError: When seqkit fails.
    """
    LOGGER.info("Running: %s", commandString(command))
    stderrPath = bedPath.with_suffix(".seqkit.stderr.txt")
    with stderrPath.open("w", encoding="utf-8") as stderrHandle:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=stderrHandle, text=True)
        assert process.stdout is not None
        rawHandle = rawTsvPath.open("w", encoding="utf-8") if rawTsvPath else None
        try:

            def teeLines() -> Iterator[str]:
                """Yield seqkit lines, copying them to the raw TSV when requested."""
                for line in process.stdout:  # type: ignore[union-attr]
                    if rawHandle:
                        rawHandle.write(line)
                    yield line

            with bedPath.open("w", encoding="utf-8") as bedHandle:
                counts = writeBed(seqkitRowsToBed(teeLines()), bedHandle)
        finally:
            if rawHandle:
                rawHandle.close()
            process.stdout.close()
            returnCode = process.wait()
    stderrText = stderrPath.read_text(encoding="utf-8").strip()
    stderrPath.unlink()
    if stderrText:
        LOGGER.info("seqkit stderr: %s", stderrText)
    if returnCode != 0:
        raise MotifLocateError(f"seqkit locate failed with exit code {returnCode}: {stderrText}")
    return counts


def sortBed(inputPath: Path, outputPath: Path, sortTool: str, bedtools: str | None) -> list[str]:
    """Sort BED by chromosome then start (and end, strand for ``sort``).

    Args:
        inputPath (Path): Unsorted BED.
        outputPath (Path): Sorted BED.
        sortTool (str): ``sort`` (GNU/BSD coreutils) or ``bedtools``.
        bedtools (str | None): bedtools executable when ``sortTool == 'bedtools'``.

    Returns:
        list[str]: The command that was run.

    Raises:
        MotifLocateError: When the sort command fails.
    """
    if sortTool == "bedtools":
        command = [str(bedtools), "sort", "-i", str(inputPath)]
        env = None
    else:
        command = ["sort", "-k1,1", "-k2,2n", "-k3,3n", "-k6,6", str(inputPath)]
        env = {**os.environ, "LC_ALL": "C"}
    LOGGER.info("Running: %s%s", "LC_ALL=C " if env else "", commandString(command))
    with outputPath.open("w", encoding="utf-8") as handle:
        completed = subprocess.run(command, stdout=handle, stderr=subprocess.PIPE, text=True, env=env)
    if completed.returncode != 0:
        raise MotifLocateError(f"BED sort failed ({completed.returncode}): {completed.stderr.strip()}")
    return (["LC_ALL=C"] if env else []) + command


def mergeBed(sortedPath: Path, outputPath: Path, mode: str, bedtools: str) -> list[str]:
    """Merge overlapping or book-ended hits with ``bedtools merge``.

    Output stays BED6: name = distinct motif names (comma-separated), score =
    number of merged hits, strand = strand (``stranded``) or ``.`` (``unstranded``).

    Args:
        sortedPath (Path): Sorted BED6.
        outputPath (Path): Merged BED6.
        mode (str): ``stranded`` or ``unstranded``.
        bedtools (str): bedtools executable.

    Returns:
        list[str]: The command that was run.

    Raises:
        MotifLocateError: When bedtools fails.
    """
    if mode == "stranded":
        command = [bedtools, "merge", "-s", "-i", str(sortedPath), "-c", "4,5,6", "-o", "distinct,count,distinct"]
    else:
        command = [bedtools, "merge", "-i", str(sortedPath), "-c", "4,5", "-o", "distinct,count"]
    LOGGER.info("Running: %s", commandString(command))
    completed = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if completed.returncode != 0:
        raise MotifLocateError(f"bedtools merge failed ({completed.returncode}): {completed.stderr.strip()}")
    with outputPath.open("w", encoding="utf-8") as handle:
        for line in completed.stdout.splitlines():
            if not line:
                continue
            fields = line.split("\t")
            if mode == "unstranded":
                fields.append(".")
            handle.write("\t".join(fields[:6]) + "\n")
    return command


def countBedRows(path: Path) -> int:
    """Count non-empty lines in a BED file.

    Args:
        path (Path): BED path.

    Returns:
        int: Number of rows.
    """
    with path.open(encoding="utf-8") as handle:
        return sum(1 for line in handle if line.strip())


def writeSummary(counts: Counter, motifs: list[tuple[str, str]], path: Path) -> dict:
    """Write the per-motif, per-chromosome, per-strand hit-count table.

    Args:
        counts (Counter): Counts keyed by ``(motif, chrom, strand)``.
        motifs (list[tuple[str, str]]): Motifs in input order (zero-hit motifs are reported).
        path (Path): Output TSV.

    Returns:
        dict: Total hits per motif and overall.
    """
    patterns = dict(motifs)
    totals = {name: 0 for name, _ in motifs}
    with path.open("w", encoding="utf-8") as handle:
        handle.write("motif\tpattern\tchrom\tstrand\thits\n")
        for (name, chrom, strand), hits in sorted(counts.items()):
            handle.write(f"{name}\t{patterns.get(name, '')}\t{chrom}\t{strand}\t{hits}\n")
            totals[name] = totals.get(name, 0) + hits
        for name, total in totals.items():
            if total == 0:
                handle.write(f"{name}\t{patterns.get(name, '')}\tNA\tNA\t0\n")
    return {"hits_per_motif": totals, "total_hits": sum(totals.values())}


def toolVersion(command: list[str]) -> str | None:
    """Return the first output line of a version command, or None.

    Args:
        command (list[str]): Version command.

    Returns:
        str | None: Version text.
    """
    try:
        completed = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    lines = completed.stdout.strip().splitlines()
    return lines[0].strip() if lines else None


def collectToolVersions(seqkit: str, bedtools: str | None) -> dict:
    """Collect resolved runtime versions.

    Args:
        seqkit (str): seqkit executable.
        bedtools (str | None): bedtools executable, if found.

    Returns:
        dict: Tool name to version/path.
    """
    return {
        "python": sys.version.split()[0],
        "python_full": sys.version.replace("\n", " "),
        "seqkit": toolVersion([seqkit, "version"]),
        "seqkit_path": shutil.which(seqkit),
        "bedtools": toolVersion([bedtools, "--version"]) if bedtools else None,
        "bedtools_path": shutil.which(bedtools) if bedtools else None,
        "sort": toolVersion(["sort", "--version"]),
        "script": Path(__file__).resolve().as_posix(),
    }


def writeAgentFile(outputDir: Path, fileName: str, inline: str | None, sourceFile: Path | None) -> Path | None:
    """Write ``agent_request.txt`` or ``agent_workflow.md`` into the run directory.

    Args:
        outputDir (Path): Run directory.
        fileName (str): Target file name.
        inline (str | None): Inline text.
        sourceFile (Path | None): File to copy.

    Returns:
        Path | None: Written path, or None when nothing was supplied.

    Raises:
        MotifLocateError: When ``sourceFile`` is missing.
    """
    target = outputDir / fileName
    if sourceFile is not None:
        if not sourceFile.is_file():
            raise MotifLocateError(f"Agent file not found: {sourceFile}")
        if sourceFile.resolve() != target.resolve():
            shutil.copyfile(sourceFile, target)
        return target
    if inline is not None:
        target.write_text(inline if inline.endswith("\n") else inline + "\n", encoding="utf-8")
        return target
    return target if target.is_file() else None


def writeRunMetadata(path: Path, metadata: dict) -> None:
    """Write ``run_metadata.json`` atomically.

    Args:
        path (Path): Destination.
        metadata (dict): JSON-serializable record.
    """
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def buildParser() -> argparse.ArgumentParser:
    """Build the command-line parser.

    Returns:
        argparse.ArgumentParser: Configured parser.
    """
    parser = argparse.ArgumentParser(
        description="Locate exact or IUPAC motifs in a FASTA with seqkit locate and write sorted BED6.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--fasta", type=Path, required=True, help="Reference FASTA (plain or .gz).")
    parser.add_argument(
        "--motif",
        action="append",
        help="Motif as PATTERN or NAME=PATTERN (IUPAC DNA codes); repeatable. NAME becomes the BED name.",
    )
    parser.add_argument("--motifFile", type=Path, help="FASTA of motifs; header first word = motif name.")
    parser.add_argument(
        "--outputPrefix",
        required=True,
        help="Output prefix (path without extension), e.g. <runDir>/motifs -> motifs.bed, motifs.summary.tsv.",
    )
    parser.add_argument(
        "--onlyPositiveStrand", action="store_true", help="Search the + strand only (seqkit -P)."
    )
    parser.add_argument(
        "--merge",
        choices=MERGE_MODES,
        default="none",
        help="Also write <prefix>.merged.bed merging overlapping hits per strand or across strands.",
    )
    parser.add_argument(
        "--sortTool", choices=("sort", "bedtools"), default="sort", help="Tool used to sort the BED."
    )
    parser.add_argument("--threads", type=int, default=1, help="seqkit threads (-j).")
    parser.add_argument("--keepRawTsv", action="store_true", help="Keep seqkit's raw TSV as <prefix>.seqkit.tsv.")
    parser.add_argument("--seqkit", default="seqkit", help="seqkit executable.")
    parser.add_argument("--bedtools", default="bedtools", help="bedtools executable (merge / bedtools sort).")
    parser.add_argument("--overwrite", action="store_true", help="Replace existing outputs for this prefix.")
    repro = parser.add_argument_group("reproducibility")
    repro.add_argument("--outputDir", type=Path, help="Run directory (default: parent of --outputPrefix).")
    repro.add_argument("--runId", help="UTC run ID YYYYMMDDTHHMMSSZ (default: now).")
    repro.add_argument("--agentRequest", help="Inline verbatim user request.")
    repro.add_argument("--agentRequestFile", type=Path, help="File with the verbatim user request.")
    repro.add_argument("--agentWorkflow", help="Inline agent workflow notes (markdown).")
    repro.add_argument("--agentWorkflowFile", type=Path, help="File with agent workflow notes.")
    return parser


def run(args: argparse.Namespace, argv: list[str]) -> int:
    """Execute the motif search with an initialized parser namespace.

    Args:
        args (argparse.Namespace): Parsed arguments.
        argv (list[str]): Full argv used for the command record.

    Returns:
        int: Process exit code.
    """
    prefix = Path(args.outputPrefix).expanduser().absolute()
    outputDir = (args.outputDir.expanduser().absolute() if args.outputDir else prefix.parent)
    runId = args.runId or os.environ.get("MOTIF_SEQKIT_LOCATE_RUN_ID") or runIdUtc()
    outputDir.mkdir(parents=True, exist_ok=True)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    logsDir = outputDir / "logs"
    logPath = logsDir / f"{SCRIPT_STEM}.log"
    configureLogging(logPath)
    command = commandString([sys.executable, *argv])
    commandsLog = appendCommandLog(logsDir, runId, command)
    startedUtc = dt.datetime.now(dt.timezone.utc).isoformat()
    LOGGER.info("Run ID: %s", runId)
    LOGGER.info("Command: %s", command)
    LOGGER.info("Working directory: %s", Path.cwd())
    LOGGER.info("Output directory: %s", outputDir)

    bedPath = Path(f"{prefix}.bed")
    mergedPath = Path(f"{prefix}.merged.bed")
    summaryPath = Path(f"{prefix}.summary.tsv")
    rawTsvPath = Path(f"{prefix}.seqkit.tsv") if args.keepRawTsv else None
    motifFastaPath = outputDir / "motifs.fa"
    planned = [bedPath, summaryPath] + ([mergedPath] if args.merge != "none" else []) + ([rawTsvPath] if rawTsvPath else [])
    existing = [p for p in planned if p and p.exists()]
    if existing and not args.overwrite:
        raise MotifLocateError(
            "Outputs already exist (pass --overwrite or choose a new run directory): "
            + ", ".join(str(p) for p in existing)
        )

    fasta = args.fasta.expanduser().absolute()
    if not fasta.is_file():
        raise MotifLocateError(f"--fasta not found: {fasta} (expected a FASTA or FASTA.gz file).")
    if args.threads < 1:
        raise MotifLocateError(f"--threads must be >= 1; got {args.threads}.")
    seqkit = shutil.which(args.seqkit)
    if not seqkit:
        raise MotifLocateError(
            f"seqkit not found ('{args.seqkit}'). Run `bash scripts/ensure_env.sh` or pass --seqkit."
        )
    bedtools = shutil.which(args.bedtools)
    if (args.merge != "none" or args.sortTool == "bedtools") and not bedtools:
        raise MotifLocateError(
            f"bedtools not found ('{args.bedtools}') but required for --merge/--sortTool bedtools."
        )
    motifs = collectMotifs(args.motif, args.motifFile.expanduser().absolute() if args.motifFile else None)
    versions = collectToolVersions(seqkit, bedtools)
    LOGGER.info("Tool versions: %s", json.dumps(versions))
    requestFile = writeAgentFile(outputDir, "agent_request.txt", args.agentRequest, args.agentRequestFile)
    workflowFile = writeAgentFile(outputDir, "agent_workflow.md", args.agentWorkflow, args.agentWorkflowFile)
    if requestFile is None:
        LOGGER.warning("No agent request supplied; agent_request.txt is missing from the run directory.")
    if workflowFile is None:
        LOGGER.warning("No agent workflow supplied; agent_workflow.md is missing from the run directory.")

    writeMotifFasta(motifs, motifFastaPath)
    LOGGER.info("Motifs (%d): %s", len(motifs), ", ".join(f"{n}={p}" for n, p in motifs))
    seqkitCommand = buildSeqkitCommand(seqkit, fasta, motifFastaPath, args.onlyPositiveStrand, args.threads)
    unsortedPath = Path(f"{prefix}.unsorted.bed.tmp")
    executed = [commandString(seqkitCommand) + " | <seqkit TSV -> BED6: start-1, end>"]
    try:
        counts = runSeqkitToBed(seqkitCommand, unsortedPath, rawTsvPath)
        executed.append(commandString(sortBed(unsortedPath, bedPath, args.sortTool, bedtools)))
    finally:
        if unsortedPath.exists():
            unsortedPath.unlink()
    summary = writeSummary(counts, motifs, summaryPath)
    summary["bed_rows"] = countBedRows(bedPath)
    if args.merge != "none":
        executed.append(commandString(mergeBed(bedPath, mergedPath, args.merge, str(bedtools))))
        summary["merged_bed_rows"] = countBedRows(mergedPath)
    if summary["total_hits"] == 0:
        LOGGER.warning("No motif hits found; check the pattern, FASTA and strand settings.")
    LOGGER.info("Summary: %s", json.dumps(summary))

    outputs = [p for p in [bedPath, mergedPath, summaryPath, rawTsvPath, motifFastaPath] if p and p.exists()]
    metadata = {
        "skill": SKILL_NAME,
        "skill_version": SKILL_VERSION,
        "script": SCRIPT_NAME,
        "run_id": runId,
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "started_utc": startedUtc,
        "command": command,
        "external_commands": executed,
        "working_directory": str(Path.cwd()),
        "inputs": [{"label": "fasta", "path": str(fasta)}]
        + ([{"label": "motifFile", "path": str(args.motifFile.expanduser().absolute())}] if args.motifFile else []),
        "output_directory": str(outputDir),
        "output_prefix": str(prefix),
        "parameters": {
            "motifs": [{"name": n, "pattern": p} for n, p in motifs],
            "degenerate_iupac": True,
            "ignore_case": True,
            "only_positive_strand": args.onlyPositiveStrand,
            "merge": args.merge,
            "sort_tool": args.sortTool,
            "threads": args.threads,
            "keep_raw_tsv": args.keepRawTsv,
            "coordinate_conversion": "seqkit 1-based inclusive -> BED 0-based half-open (start-1, end)",
        },
        "tool_versions": versions,
        "summary": summary,
        "outputs": [str(p) for p in outputs],
        "agent_request_file": str(requestFile) if requestFile else None,
        "agent_workflow_file": str(workflowFile) if workflowFile else None,
        "logs": {f"{SCRIPT_STEM}.log": str(logPath), "commands.log": str(commandsLog)},
        "attribution": {
            "method": "Motif matching by SeqKit locate (Shen et al. 2016, 2024); sorting/merging by coreutils sort or BEDTools (Quinlan & Hall 2010).",
            "skill_package": f"CAB-aiSkills {SKILL_NAME} {SKILL_VERSION}",
            "note": "The agent chose motifs, FASTA and options; this script ran seqkit, converted coordinates, sorted, merged and summarized.",
        },
    }
    writeRunMetadata(outputDir / "run_metadata.json", metadata)
    LOGGER.info("Wrote %s", ", ".join(str(p) for p in outputs))
    LOGGER.info("Run metadata: %s", outputDir / "run_metadata.json")
    LOGGER.info("Completed successfully.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, bootstrap the skill environment and run.

    Args:
        argv (list[str] | None): Arguments excluding the program name (default: ``sys.argv[1:]``).

    Returns:
        int: Exit code (0 success, 2 input or command error).
    """
    if argv is None:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from skill_env import bootstrap

        bootstrap()
        argv = sys.argv[1:]
    parser = buildParser()
    args = parser.parse_args(argv)
    try:
        return run(args, [str(Path(__file__).resolve()), *argv])
    except MotifLocateError as exc:
        if LOGGER.handlers:
            LOGGER.error("%s", exc)
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
