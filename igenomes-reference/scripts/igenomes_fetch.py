#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: igenomes_fetch.py
# Description:
# Plan (default) or perform an iGenomes download + safe extraction, with audit trail.
#########################################################################
"""Plan or perform an iGenomes download and extraction (stdlib only).

Default is a **dry run**: one HEAD request, a disk-space check, and a printed
plan. Nothing is downloaded unless ``--confirmDownload`` is given, because
iGenomes bundles are large (hg38 UCSC ~15 GiB, hg19 UCSC ~42 GiB).

With ``--confirmDownload``:

1. Stream the URL to ``<dest>/<name>.part`` (resumes an interrupted ``.part``
   with an HTTP Range request), check the size against Content-Length, and
   rename to ``<dest>/<name>``.
2. For ``.tar.gz`` / ``.tgz`` archives, extract into ``<dest>`` after
   rejecting members that are absolute, contain ``..``, or are links/devices
   pointing outside ``<dest>``; then look for
   ``*/Sequence/Bowtie2Index/genome.1.bt2`` and delete the archive unless
   ``--keep-archive``. Other files (e.g. one AWS iGenomes index file) are only
   downloaded.

Every run (dry or not) writes ``logs/igenomes_fetch.log``, ``logs/commands.log``,
optional ``agent_request.txt`` / ``agent_workflow.md``, and ``run_metadata.json``
under ``--outputDir`` (default ``./agentResults/igenomes-reference-<runId>``).
"""

import argparse
import logging
import os
import shutil
import sys
import tarfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from igenomes_url import archiveUrl, humanBytes  # noqa: E402
from run_logging import (  # noqa: E402
    addReproducibilityArguments,
    appendCommandLog,
    commandLineString,
    configureLogging,
    runIdUtc,
    writeAgentArtifacts,
    writeRunMetadata,
)

SKILL_NAME = "igenomes-reference"
LOGGER = logging.getLogger("igenomes_fetch")
CHUNK = 8 * 1024 * 1024
# Extraction roughly doubles the footprint (archive + tree) until the archive is removed.
SPACE_FACTOR = 2.2


def headRequest(url: str, timeout: float = 60.0) -> Dict[str, Optional[str]]:
    """Return status and size for *url* without downloading it.

    Args:
        url (str): ``http(s)://`` or ``file://`` URL.
        timeout (float): Seconds.

    Returns:
        Dict[str, Optional[str]]: ``status`` (str code, ``"0"`` on network error) and ``length``.
    """
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=timeout) as response:
            return {"status": str(getattr(response, "status", None) or 200), "length": response.headers.get("Content-Length")}
    except urllib.error.HTTPError as exc:
        return {"status": str(exc.code), "length": None}
    except (urllib.error.URLError, OSError) as exc:
        LOGGER.error("HEAD %s failed: %s", url, exc)
        return {"status": "0", "length": None}


def downloadWithResume(url: str, target: Path, expected: Optional[int]) -> int:
    """Stream *url* to *target* via ``<target>.part``, resuming when possible.

    Args:
        url (str): Source URL.
        target (Path): Final file path.
        expected (Optional[int]): Expected size in bytes (Content-Length), if known.

    Returns:
        int: Final size in bytes.

    Raises:
        IOError: If the final size differs from *expected*.
    """
    part = target.with_name(target.name + ".part")
    offset = part.stat().st_size if part.exists() else 0
    request = urllib.request.Request(url)
    if offset and url.startswith(("http://", "https://")):
        request.add_header("Range", f"bytes={offset}-")
        LOGGER.info("Resuming %s at %s", part.name, humanBytes(str(offset)))
    else:
        offset = 0
    with urllib.request.urlopen(request, timeout=120) as response:
        status = getattr(response, "status", 200)
        mode = "ab" if offset and status == 206 else "wb"
        if offset and status != 206:
            LOGGER.warning("Server ignored the Range request (HTTP %s); restarting from 0.", status)
        written = offset if mode == "ab" else 0
        nextReport = written + 1024 ** 3
        with open(part, mode) as handle:
            while True:
                chunk = response.read(CHUNK)
                if not chunk:
                    break
                handle.write(chunk)
                written += len(chunk)
                if written >= nextReport:
                    LOGGER.info("Downloaded %s of %s", humanBytes(str(written)), humanBytes(str(expected)) if expected else "unknown")
                    nextReport += 1024 ** 3
    size = part.stat().st_size
    if expected is not None and size != expected:
        raise IOError(f"Downloaded {size} bytes but Content-Length was {expected}; rerun to resume, or delete {part}.")
    part.rename(target)
    return size


def unsafeMembers(archive: tarfile.TarFile, dest: Path) -> List[str]:
    """List archive members that would escape *dest* or create special files.

    Args:
        archive (tarfile.TarFile): Open archive.
        dest (Path): Extraction root.

    Returns:
        List[str]: Offending member names (empty when safe).
    """
    root = dest.resolve()
    bad = []
    for member in archive.getmembers():
        target = (root / member.name).resolve()
        if member.name.startswith("/") or ".." in Path(member.name).parts or not str(target).startswith(str(root)):
            bad.append(member.name)
        elif member.issym() or member.islnk():
            linkTarget = (target.parent / member.linkname).resolve() if member.issym() else (root / member.linkname).resolve()
            if not str(linkTarget).startswith(str(root)):
                bad.append(f"{member.name} -> {member.linkname}")
        elif member.isdev() or member.isfifo():
            bad.append(member.name)
    return bad


def extractArchive(archivePath: Path, dest: Path) -> int:
    """Safely extract a gzip tarball into *dest*.

    Args:
        archivePath (Path): ``.tar.gz`` file.
        dest (Path): Extraction root.

    Returns:
        int: Number of members extracted.

    Raises:
        ValueError: If any member is unsafe.
    """
    with tarfile.open(archivePath, "r:gz") as archive:
        bad = unsafeMembers(archive, dest)
        if bad:
            raise ValueError(f"Refusing to extract {len(bad)} unsafe member(s), e.g. {bad[:3]}")
        members = archive.getmembers()
        if hasattr(tarfile, "data_filter"):
            archive.extractall(dest, filter="data")  # Python >=3.12 (and security backports): extra safety net
        else:
            archive.extractall(dest)
    return len(members)


def findBowtie2Sentinel(dest: Path) -> Optional[str]:
    """Return the first ``Sequence/Bowtie2Index/genome.1.bt2`` under *dest*.

    Args:
        dest (Path): Extraction root.

    Returns:
        Optional[str]: Index prefix (path without ``.1.bt2``), or ``None``.
    """
    for path in sorted(dest.glob("*/*/*/Sequence/Bowtie2Index/genome.1.bt2")):
        return str(path)[: -len(".1.bt2")]
    return None


def buildParser() -> argparse.ArgumentParser:
    """Build the CLI parser.

    Returns:
        argparse.ArgumentParser: Configured parser.
    """
    parser = argparse.ArgumentParser(description="Plan (default) or perform an iGenomes download and safe extraction.")
    src = parser.add_argument_group("source (give --url, or species/source/build for the Illumina tarball)")
    src.add_argument("--url", default="", help="http(s):// or file:// URL from igenomes_url.py")
    src.add_argument("--species-dir", default="", help="e.g. Homo_sapiens")
    src.add_argument("--source", default="", help="UCSC, NCBI, or Ensembl")
    src.add_argument("--build", default="", help="e.g. hg38")
    parser.add_argument("--dest", required=True, help="Reference root to download into and extract under (created if missing)")
    parser.add_argument("--confirmDownload", action="store_true", help="Actually download and extract. Without it: dry run (HEAD + disk check only).")
    parser.add_argument("--keep-archive", action="store_true", help="Keep the tarball after successful extraction")
    parser.add_argument("--skip-index-check", action="store_true", help="Do not look for Bowtie2Index/genome.1.bt2 after extraction")
    parser.add_argument("--ignoreSpaceCheck", action="store_true", help="Proceed even if free space looks insufficient")
    addReproducibilityArguments(parser)
    return parser


def main() -> int:
    """Run the CLI.

    Returns:
        int: 0 on success or dry run, 1 on validation/download/extraction failure.
    """
    args = buildParser().parse_args()
    runId = args.runId or runIdUtc()
    outputDir = Path(args.outputDir).expanduser().resolve() if args.outputDir else (Path.cwd() / "agentResults" / f"{SKILL_NAME}-{runId}")
    logFile = outputDir / "logs" / "igenomes_fetch.log"
    commandsLog = outputDir / "logs" / "commands.log"
    configureLogging(logFile)
    appendCommandLog(commandsLog, runId, commandLineString())
    LOGGER.info("Run ID: %s", runId)
    LOGGER.info("Command: %s", commandLineString())
    LOGGER.info("Working directory: %s", os.getcwd())
    requestPath, workflowPath = writeAgentArtifacts(
        outputDir, args, requestEnvVar="IGENOMES_REFERENCE_AGENT_REQUEST", workflowEnvVar="IGENOMES_REFERENCE_AGENT_WORKFLOW"
    )

    if args.url:
        url = args.url
    elif args.species_dir and args.source and args.build:
        url = archiveUrl(args.species_dir, args.source, args.build)
    else:
        LOGGER.error("Give --url or all of --species-dir, --source, --build.")
        return 1
    dest = Path(args.dest).expanduser().resolve()
    name = Path(url.split("?", 1)[0]).name
    isArchive = name.endswith((".tar.gz", ".tgz"))
    target = dest / name

    head = headRequest(url)
    expected = int(head["length"]) if head["length"] and head["length"].isdigit() else None
    probeDir = dest if dest.exists() else next((p for p in dest.parents if p.exists()), Path("/"))
    free = shutil.disk_usage(str(probeDir)).free
    need = int(expected * (SPACE_FACTOR if isArchive else 1.05)) if expected else None
    plan = {
        "url": url, "http_status": head["status"], "content_length": expected, "content_length_human": humanBytes(head["length"]),
        "dest": str(dest), "target": str(target), "is_archive": isArchive,
        "free_bytes": free, "free_human": humanBytes(str(free)), "estimated_need_bytes": need,
        "mode": "download" if args.confirmDownload else "dry_run",
    }
    for key, value in plan.items():
        LOGGER.info("plan %s=%s", key, value)

    status = "dry_run"
    summary: Dict[str, object] = dict(plan)
    outputs: List[str] = []
    exitCode = 0
    if head["status"] != "200":
        LOGGER.error("URL is not reachable (HTTP %s); check species/source/build with igenomes_url.py --probe.", head["status"])
        status, exitCode = "failed", 1
    elif need is not None and need > free and not args.ignoreSpaceCheck:
        LOGGER.error("Not enough free space at %s: need about %s, have %s (use another --dest or --ignoreSpaceCheck).",
                     probeDir, humanBytes(str(need)), humanBytes(str(free)))
        status, exitCode = "failed", 1
    elif not args.confirmDownload:
        LOGGER.info("Dry run only. Re-run with --confirmDownload to download %s to %s.", humanBytes(head["length"]), dest)
    else:
        try:
            dest.mkdir(parents=True, exist_ok=True)
            if target.exists() and (expected is None or target.stat().st_size == expected):
                LOGGER.info("Reusing existing complete download: %s", target)
            else:
                size = downloadWithResume(url, target, expected)
                LOGGER.info("Downloaded %s (%s)", target, humanBytes(str(size)))
            if isArchive:
                summary["members_extracted"] = extractArchive(target, dest)
                LOGGER.info("Extracted %s members into %s", summary["members_extracted"], dest)
                if not args.skip_index_check:
                    prefix = findBowtie2Sentinel(dest)
                    summary["bowtie2_index_prefix"] = prefix
                    if prefix:
                        LOGGER.info("bowtie2_index_prefix=%s", prefix)
                    else:
                        LOGGER.warning("No */Sequence/Bowtie2Index/genome.1.bt2 under %s; other indexes may still be usable.", dest)
                if not args.keep_archive:
                    target.unlink()
                    LOGGER.info("Removed archive %s", target)
                else:
                    outputs.append(str(target))
                outputs.append(str(dest))
            else:
                outputs.append(str(target))
            status = "success"
        except (OSError, IOError, ValueError, tarfile.TarError, urllib.error.URLError) as exc:
            LOGGER.error("Fetch failed: %s", exc)
            status, exitCode = "failed", 1

    summary["status"] = status
    writeRunMetadata(
        outputDir / "run_metadata.json",
        skill=SKILL_NAME,
        script=Path(__file__).name,
        runId=runId,
        inputs=[{"url": url, "role": "igenomes_source"}],
        outputDirectory=outputDir,
        outputPrefix=None,
        parameters={"dest": str(dest), "confirmDownload": args.confirmDownload, "keepArchive": args.keep_archive,
                    "skipIndexCheck": args.skip_index_check, "ignoreSpaceCheck": args.ignoreSpaceCheck,
                    "speciesDir": args.species_dir, "source": args.source, "build": args.build},
        toolVersions={"python": sys.version.split()[0], "script": Path(__file__).resolve().as_posix()},
        summary=summary,
        outputs=[p for p in outputs if Path(p).exists()],
        agentRequestFile=requestPath,
        agentWorkflowFile=workflowPath,
        logs={"igenomes_fetch.log": str(logFile), "commands.log": str(commandsLog)},
        attribution={
            "method": "Illumina iGenomes / AWS iGenomes reference bundles (third-party data; cite per references/citations.md)",
            "skill_package": "CAB-aiSkills igenomes-reference 0.2.0",
            "note": "Agent selected the build and approved the download; the script only transfers and extracts files.",
        },
        citationKeys=["illumina-igenomes", "aws-igenomes"],
    )
    LOGGER.info("run_metadata.json: %s", outputDir / "run_metadata.json")
    return exitCode


if __name__ == "__main__":
    sys.exit(main())
