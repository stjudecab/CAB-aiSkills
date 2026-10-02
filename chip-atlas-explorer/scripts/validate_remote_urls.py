#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
"""Validate remote HTTP/HTTPS/FTP URLs without full downloads."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from ftplib import FTP
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import requests

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import skill_env  # noqa: E402

skill_env.bootstrap()

import run_common as rc  # noqa: E402


def validate_http(url: str, timeout: float, allow_full: bool) -> Dict[str, Any]:
    headers = {}
    method = "HEAD"
    try:
        response = requests.head(url, timeout=timeout, allow_redirects=True)
        if response.status_code >= 400 or response.status_code == 405:
            headers["Range"] = "bytes=0-0"
            method = "GET-range"
            response = requests.get(url, headers=headers, timeout=timeout, stream=True)
            if not allow_full:
                next(response.iter_content(1), None)
        content_length = response.headers.get("Content-Length", "")
        return {
            "url": url,
            "http_status": response.status_code,
            "content_length": content_length,
            "validation_method": method,
            "validation_status": "ok" if response.status_code < 400 else "error",
            "notes": "",
        }
    except requests.RequestException as exc:
        return {
            "url": url,
            "http_status": "",
            "content_length": "",
            "validation_method": method,
            "validation_status": "error",
            "notes": str(exc),
        }


def validate_ftp(url: str, timeout: float) -> Dict[str, Any]:
    parsed = urlparse(url)
    try:
        ftp = FTP()
        ftp.connect(parsed.hostname or "", parsed.port or 21, timeout=timeout)
        ftp.login()
        path = parsed.path or "/"
        size = ftp.size(path)
        ftp.quit()
        return {
            "url": url,
            "http_status": "200",
            "content_length": str(size) if size is not None else "",
            "validation_method": "FTP-SIZE",
            "validation_status": "ok" if size is not None else "unknown",
            "notes": "",
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "url": url,
            "http_status": "",
            "content_length": "",
            "validation_method": "FTP",
            "validation_status": "error",
            "notes": str(exc),
        }


def validate_url(url: str, timeout: float = 60.0, allow_full: bool = False) -> Dict[str, Any]:
    scheme = urlparse(url).scheme.lower()
    if scheme in ("http", "https"):
        return validate_http(url, timeout, allow_full)
    if scheme == "ftp":
        return validate_ftp(url, timeout)
    return {
        "url": url,
        "validation_status": "error",
        "notes": f"Unsupported scheme: {scheme}",
    }


def load_urls(manifest: str, url_column: str) -> List[str]:
    path = Path(manifest)
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "manifest" in data:
            rows = data["manifest"]
        elif isinstance(data, list):
            rows = data
        else:
            rows = [data]
        return [str(row.get(url_column) or row.get("url")) for row in rows if row.get(url_column) or row.get("url")]
    urls: List[str] = []
    with open(path, encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for row in reader:
            val = row.get(url_column) or row.get("url")
            if val:
                urls.append(val)
    return urls


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Validate remote URLs")
    parser.add_argument("--manifest", default="", help="TSV/JSON manifest with url column")
    parser.add_argument("--url", action="append", default=[], help="Single URL (repeatable)")
    parser.add_argument("--urlColumn", default="url")
    parser.add_argument("--allowFullCheck", action="store_true")
    parser.add_argument("--output", default="")
    parser.add_argument("--format", choices=["json", "tsv"], default="json")
    parser.add_argument("--timeoutSeconds", type=float, default=60.0)
    rc.add_reproducibility_arguments(parser)
    args = parser.parse_args(argv)

    urls = list(args.url)
    if args.manifest:
        urls.extend(load_urls(args.manifest, args.urlColumn))
    if not urls:
        print("Provide --url and/or --manifest", file=sys.stderr)
        return 2

    results = [validate_url(u, timeout=args.timeoutSeconds, allow_full=args.allowFullCheck) for u in urls]

    out_dir, run_id = rc.resolve_output_dir(args)
    rc.write_agent_artifacts(out_dir, args)
    rc.append_command_log(out_dir / "logs" / "commands.log", run_id, rc.command_line_string())
    out_path = Path(args.output) if args.output else out_dir / "results" / "url_validation.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump({"results": results}, handle, indent=2)
        handle.write("\n")
    rc.write_run_metadata(out_dir, run_id, "validate_remote_urls.py", {"url_count": len(results)})

    if args.format == "json":
        print(json.dumps({"results": results, "output": str(out_path)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
