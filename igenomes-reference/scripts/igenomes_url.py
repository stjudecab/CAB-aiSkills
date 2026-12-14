#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: igenomes_url.py
# Description:
# Build and optionally HEAD-probe Illumina iGenomes / AWS iGenomes URLs (read-only).
#########################################################################
"""Build and optionally probe Illumina iGenomes and AWS iGenomes URLs.

Read-only helper: it lists the bundled catalog, prints archive URLs, expected
Bowtie2 index prefixes, and (with ``--probe``) sends one HTTP HEAD request. It
never downloads data; use ``igenomes_fetch.py --confirmDownload`` for that.

Mirrors:

* ``illumina`` (default): one ``<Species>_<Source>_<Build>.tar.gz`` per build on
  the Illumina S3 website host (full bundle; hg38 UCSC is ~16 GB).
* ``aws``: the AWS iGenomes copy (``s3://ngi-igenomes/igenomes/``, maintained by
  the nf-core community) with per-file access, so a single index can be fetched
  without the whole bundle.

Example:
    python scripts/igenomes_url.py --species-dir Homo_sapiens --source UCSC --build hg38 --probe
    python scripts/igenomes_url.py --species-dir Mus_musculus --source UCSC --build mm10 \
        --mirror aws --awsPath Sequence/Bowtie2Index/genome.1.bt2 --probe
"""

import argparse
import csv
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

BASE_URL = "http://igenomes.illumina.com.s3-website-us-east-1.amazonaws.com"
AWS_S3_ROOT = "s3://ngi-igenomes/igenomes"
AWS_HTTPS_ROOT = "https://ngi-igenomes.s3.amazonaws.com/igenomes"
AWS_REGION = "eu-west-1"
DEFAULT_AWS_PATH = "Sequence/WholeGenomeFasta/genome.fa"


def tarballName(speciesDir: str, source: str, build: str) -> str:
    """Return the Illumina iGenomes tarball file name.

    Args:
        speciesDir (str): Species folder, e.g. ``Homo_sapiens``.
        source (str): ``UCSC``, ``NCBI`` or ``Ensembl``.
        build (str): Build folder, e.g. ``hg38``.

    Returns:
        str: ``<species>_<source>_<build>.tar.gz``.
    """
    return f"{speciesDir}_{source}_{build}.tar.gz"


def archiveUrl(speciesDir: str, source: str, build: str) -> str:
    """Return the Illumina iGenomes tarball URL.

    Args:
        speciesDir (str): Species folder.
        source (str): Annotation source.
        build (str): Build folder.

    Returns:
        str: HTTP URL of the tarball.
    """
    return f"{BASE_URL}/{speciesDir}/{source}/{build}/{tarballName(speciesDir, source, build)}"


def awsUrls(speciesDir: str, source: str, build: str, relPath: str = "") -> Dict[str, str]:
    """Return AWS iGenomes S3 and HTTPS locations for a build (or a path in it).

    Args:
        speciesDir (str): Species folder.
        source (str): Annotation source.
        build (str): Build folder.
        relPath (str): Optional file or folder below the build folder
            (folders end with ``/`` or have no file extension).

    Returns:
        Dict[str, str]: ``s3_uri``, ``https_url`` and ``aws_command`` (``aws s3 cp`` for a
        file, ``aws s3 sync`` for a folder; anonymous access, no AWS account needed).
    """
    base = f"{speciesDir}/{source}/{build}"
    rel = relPath.strip("/")
    isFile = bool(rel) and not relPath.endswith("/") and "." in rel.rsplit("/", 1)[-1]
    suffix = f"/{rel}" if isFile else (f"/{rel}/" if rel else "/")
    s3Uri = f"{AWS_S3_ROOT}/{base}{suffix}"
    verb = "cp" if isFile else "sync"
    return {
        "s3_uri": s3Uri,
        "https_url": f"{AWS_HTTPS_ROOT}/{base}{suffix}",
        "aws_command": f"aws s3 --no-sign-request --region {AWS_REGION} {verb} {s3Uri} <DEST>/{base}{suffix}",
    }


def bowtie2IndexPrefix(extractRoot: Path, speciesDir: str, source: str, build: str) -> Path:
    """Return the expected Bowtie2 index prefix after extraction.

    Args:
        extractRoot (Path): Directory the tarball was extracted into.
        speciesDir (str): Species folder.
        source (str): Annotation source.
        build (str): Build folder.

    Returns:
        Path: ``<root>/<species>/<source>/<build>/Sequence/Bowtie2Index/genome``.
    """
    return extractRoot / speciesDir / source / build / "Sequence" / "Bowtie2Index" / "genome"


def probe(url: str, timeout: float = 30.0) -> Tuple[int, Optional[str]]:
    """Send one HTTP HEAD request.

    Args:
        url (str): URL to probe.
        timeout (float): Seconds before giving up.

    Returns:
        Tuple[int, Optional[str]]: HTTP status (0 on network error) and Content-Length.
    """
    request = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return getattr(response, "status", 200), response.headers.get("Content-Length")
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except urllib.error.URLError as exc:
        print(f"URL error: {exc.reason}", file=sys.stderr)
        return 0, None


def loadCatalog(path: Path) -> List[Dict[str, str]]:
    """Read the tab-separated catalog.

    Args:
        path (Path): Catalog with columns species_dir, source, build, notes.

    Returns:
        List[Dict[str, str]]: One dict per row.
    """
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def humanBytes(value: Optional[str]) -> str:
    """Format a byte count for display.

    Args:
        value (Optional[str]): Byte count as text.

    Returns:
        str: e.g. ``15.9 GiB`` or ``unknown``.
    """
    if not value or not str(value).isdigit():
        return "unknown"
    size = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024 or unit == "TiB":
            return f"{size:.1f} {unit}"
        size /= 1024
    return "unknown"


def buildParser() -> argparse.ArgumentParser:
    """Build the CLI parser.

    Returns:
        argparse.ArgumentParser: Configured parser.
    """
    parser = argparse.ArgumentParser(description="Build and optionally HEAD-probe iGenomes URLs (never downloads).")
    parser.add_argument("--species-dir", help="iGenomes species folder, e.g. Homo_sapiens")
    parser.add_argument("--source", help="UCSC, NCBI, or Ensembl")
    parser.add_argument("--build", help="Build folder, e.g. hg38, mm10, GRCh38")
    parser.add_argument("--catalog", type=Path, help="Catalog TSV (default: assets/igenomes-catalog.tsv)")
    parser.add_argument("--list-catalog", action="store_true", help="Print catalog entries with their URLs")
    parser.add_argument("--probe", action="store_true", help="HEAD-request the URL; exit 2 unless HTTP 200")
    parser.add_argument("--extract-root", type=Path, help="Print the expected Bowtie2 index prefix under this extraction root")
    parser.add_argument("--mirror", choices=["illumina", "aws"], default="illumina", help="illumina: full tarball; aws: AWS iGenomes per-file layout [illumina]")
    parser.add_argument("--awsPath", default="", help=f"With --mirror aws: path below the build folder to print/probe [probe default: {DEFAULT_AWS_PATH}]")
    parser.add_argument("--json", action="store_true", help="Print one JSON object instead of key=value lines")
    return parser


def main() -> int:
    """Run the CLI.

    Returns:
        int: 0 on success, 1 on bad input, 2 when a probe is not HTTP 200.
    """
    parser = buildParser()
    args = parser.parse_args()
    skillRoot = Path(__file__).resolve().parents[1]
    catalogPath = args.catalog or skillRoot / "assets" / "igenomes-catalog.tsv"

    if args.list_catalog:
        if not catalogPath.is_file():
            print(f"Catalog not found: {catalogPath}", file=sys.stderr)
            return 1
        rows = loadCatalog(catalogPath)
        for row in rows:
            url = archiveUrl(row["species_dir"], row["source"], row["build"]) if args.mirror == "illumina" \
                else awsUrls(row["species_dir"], row["source"], row["build"])["s3_uri"]
            print(f"{row['species_dir']}\t{row['source']}\t{row['build']}\t{url}\t{row.get('notes', '')}")
        return 0

    if not (args.species_dir and args.source and args.build):
        parser.error("Provide --species-dir, --source, and --build (or --list-catalog)")

    record: Dict[str, object] = {"mirror": args.mirror}
    if args.mirror == "illumina":
        url = archiveUrl(args.species_dir, args.source, args.build)
        record["archive_url"] = url
    else:
        aws = awsUrls(args.species_dir, args.source, args.build, args.awsPath)
        record.update(aws)
        # S3 has no folder objects: probe the given file, or genome.fa when a folder was given.
        probeRel = args.awsPath if not aws["s3_uri"].endswith("/") else DEFAULT_AWS_PATH
        url = awsUrls(args.species_dir, args.source, args.build, probeRel)["https_url"]
        record["probe_url"] = url
    if args.extract_root is not None:
        record["bowtie2_index_prefix"] = str(bowtie2IndexPrefix(args.extract_root, args.species_dir, args.source, args.build))

    exitCode = 0
    if args.probe:
        status, length = probe(url)
        record["http_status"] = status
        record["content_length"] = int(length) if length and length.isdigit() else None
        record["content_length_human"] = humanBytes(length)
        exitCode = 0 if status == 200 else 2

    if args.json:
        print(json.dumps(record, indent=2))
    else:
        if "archive_url" in record:
            print(record["archive_url"])
        for key, value in record.items():
            if key not in ("archive_url", "mirror") and value is not None:
                print(f"{key}={value}")
    return exitCode


if __name__ == "__main__":
    raise SystemExit(main())
