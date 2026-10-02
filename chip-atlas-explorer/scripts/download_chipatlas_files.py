#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
"""Controlled downloads from resolved URL manifests."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import skill_env  # noqa: E402

skill_env.bootstrap()

import run_common as rc  # noqa: E402

DEFAULT_SIZE_THRESHOLD = 50 * 1024 * 1024  # 50 MiB


def load_manifest(path: str) -> List[Dict[str, str]]:
    p = Path(path)
    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "manifest" in data:
            return data["manifest"]
        if isinstance(data, list):
            return data
        return [data]
    rows: List[Dict[str, str]] = []
    with open(p, encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for row in reader:
            rows.append(dict(row))
    return rows


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_one(
    url: str,
    dest: Path,
    resume: bool,
    overwrite: bool,
    session: requests.Session,
) -> Dict[str, Any]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not overwrite:
        return {"url": url, "local_path": str(dest), "status": "skipped_exists"}
    headers: Dict[str, str] = {}
    mode = "wb"
    if resume and dest.exists():
        offset = dest.stat().st_size
        headers["Range"] = f"bytes={offset}-"
        mode = "ab"
    response = session.get(url, headers=headers, stream=True, timeout=120)
    response.raise_for_status()
    with open(dest, mode) as handle:
        for chunk in response.iter_content(1024 * 1024):
            if chunk:
                handle.write(chunk)
    return {"url": url, "local_path": str(dest), "status": "downloaded", "bytes": dest.stat().st_size}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Download ChIP-Atlas files from manifest")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--outputDir", required=True, help="Directory for downloaded files")
    parser.add_argument("--dryRun", action="store_true", default=True)
    parser.add_argument("--execute", action="store_true", help="Actually download (disables default dry-run)")
    parser.add_argument("--confirmLargeDownloads", action="store_true")
    parser.add_argument("--maxFiles", type=int, default=0)
    parser.add_argument("--maxBytes", type=int, default=0)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--sha256", action="store_true")
    parser.add_argument("--sizeThresholdBytes", type=int, default=DEFAULT_SIZE_THRESHOLD)
    rc.add_reproducibility_arguments(parser)
    args = parser.parse_args(argv)

    dry_run = args.dryRun and not args.execute
    rows = load_manifest(args.manifest)
    if args.maxFiles > 0:
        rows = rows[: args.maxFiles]

    out_dir = Path(args.outputDir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    run_id = args.runId or rc.run_id_utc()
    logs = out_dir / "logs"
    logs.mkdir(exist_ok=True)
    rc.append_command_log(logs / "commands.log", run_id, rc.command_line_string())

    manifest_out: List[Dict[str, Any]] = []
    session = requests.Session()
    total_bytes = 0

    for idx, row in enumerate(rows):
        url = row.get("url") or ""
        if not url:
            continue
        genome = row.get("genome", "")
        name = row.get("expid") or f"file_{idx}"
        dest = out_dir / genome / f"{name}.dat"
        size_hint = int(row.get("content_length") or 0)
        if size_hint > args.sizeThresholdBytes and not args.confirmLargeDownloads:
            manifest_out.append(
                {
                    "url": url,
                    "genome": genome,
                    "status": "blocked_large",
                    "notes": "exceeds threshold; pass --confirmLargeDownloads",
                }
            )
            continue
        if args.maxBytes and total_bytes + size_hint > args.maxBytes:
            manifest_out.append({"url": url, "status": "blocked_max_bytes"})
            continue
        if dry_run:
            manifest_out.append({"url": url, "genome": genome, "planned_path": str(dest), "status": "dry_run"})
            continue
        try:
            result = download_one(url, dest, args.resume, args.overwrite, session)
            if args.sha256 and dest.exists():
                result["sha256"] = sha256_file(dest)
            manifest_out.append(result)
            total_bytes += dest.stat().st_size if dest.exists() else 0
        except Exception as exc:  # noqa: BLE001
            manifest_out.append({"url": url, "status": "error", "notes": str(exc)})

    manifest_path = out_dir / "download_manifest.tsv"
    with open(manifest_path, "w", encoding="utf-8", newline="") as handle:
        if manifest_out:
            writer = csv.DictWriter(handle, fieldnames=sorted({k for row in manifest_out for k in row}), delimiter="\t")
            writer.writeheader()
            writer.writerows(manifest_out)

    rc.write_run_metadata(
        out_dir,
        run_id,
        "download_chipatlas_files.py",
        {"dry_run": dry_run, "files": len(manifest_out), "download_manifest": str(manifest_path)},
    )
    print(json.dumps({"download_manifest": str(manifest_path), "dry_run": dry_run}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
