#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
"""Resolve ChIP-Atlas data URLs for experiments or assembled peak conditions."""

from __future__ import annotations

import argparse
import csv
import json
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import skill_env  # noqa: E402

skill_env.bootstrap()

import chipatlas_common as cc  # noqa: E402
import run_common as rc  # noqa: E402

try:
    from validate_remote_urls import validate_url  # noqa: E402
except ImportError:
    validate_url = None  # type: ignore


MODES = [
    "assembled-bed",
    "experiment-bigwig",
    "experiment-bed",
    "experiment-bigbed",
    "bisulfite-methyl-bigwig",
    "bisulfite-cover-bigwig",
    "target-genes",
    "colocalization",
]

MANIFEST_COLUMNS = [
    "record_id",
    "genome",
    "data_type",
    "assay_class",
    "antigen",
    "cell_type_class",
    "cell_type_subclass",
    "qval",
    "expid",
    "url",
    "url_protocol",
    "status",
    "content_length",
    "validation_method",
    "notes",
]


def load_expids(expid: str, expids_file: str) -> List[str]:
    ids: List[str] = []
    if expid:
        ids.append(expid.strip())
    if expids_file:
        for line in Path(expids_file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                ids.append(line.split()[0])
    return ids


def resolve_assembled_bed(client: cc.ChipAtlasHTTPClient, args: argparse.Namespace) -> Dict[str, Any]:
    condition = {
        "genome": args.genome,
        "agClass": args.agClass,
        "agSubClass": args.agSubClass,
        "clClass": args.clClass,
        "clSubClass": args.clSubClass or "-",
        "qval": client.validate_qval_for_genome(args.genome, args.qval),
    }
    result = client.get_bed_download_url(condition)
    url = None
    if isinstance(result.data, dict):
        url = result.data.get("url")
    return {
        "url": url,
        "url_protocol": "https" if url and url.startswith("https") else ("ftp" if url and url.startswith("ftp") else ""),
        "genome": args.genome,
        "data_type": "assembled-bed",
        "qval_normalized": condition["qval"],
        "source_endpoint": result.source_endpoint,
        "notes": "" if url else "download returned null url; check hierarchy and qval",
    }


def resolve_experiment_urls(
    mode: str,
    genome: str,
    expids: List[str],
    qval: str,
) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    for exp in expids:
        if mode == "experiment-bigwig":
            url = cc.experiment_bigwig_url(genome, exp)
            data_type = "experiment-bigwig"
        elif mode == "experiment-bed":
            url = cc.experiment_bed_url(genome, exp, qval)
            data_type = "experiment-bed"
        elif mode == "experiment-bigbed":
            url = cc.experiment_bigbed_url(genome, exp, qval)
            data_type = "experiment-bigbed"
        elif mode == "bisulfite-methyl-bigwig":
            url = cc.bisulfite_methyl_bigwig_url(genome, exp)
            data_type = "bisulfite-methyl-bigwig"
        elif mode == "bisulfite-cover-bigwig":
            url = cc.bisulfite_cover_bigwig_url(genome, exp)
            data_type = "bisulfite-cover-bigwig"
        else:
            raise cc.ChipAtlasError(f"Unsupported experiment mode: {mode}")
        records.append(
            {
                "url": url,
                "url_protocol": "https",
                "genome": genome,
                "data_type": data_type,
                "expid": exp,
                "qval_normalized": cc.normalize_qval(qval) if "bed" in mode or "bigbed" in mode else "",
            }
        )
    return records


def build_manifest_row(record: Dict[str, Any], args: argparse.Namespace, validation: Optional[Dict[str, Any]]) -> Dict[str, str]:
    status = ""
    content_length = ""
    method = ""
    notes = record.get("notes", "")
    if validation:
        status = str(validation.get("http_status", validation.get("status", "")))
        content_length = str(validation.get("content_length", ""))
        method = str(validation.get("validation_method", ""))
        if validation.get("notes"):
            notes = (notes + " " + validation["notes"]).strip()
    return {
        "record_id": str(uuid.uuid4()),
        "genome": record.get("genome", args.genome),
        "data_type": record.get("data_type", args.mode),
        "assay_class": args.agClass,
        "antigen": args.agSubClass,
        "cell_type_class": args.clClass,
        "cell_type_subclass": args.clSubClass or "-",
        "qval": record.get("qval_normalized", args.qval),
        "expid": record.get("expid", ""),
        "url": record.get("url") or "",
        "url_protocol": record.get("url_protocol", ""),
        "status": status,
        "content_length": content_length,
        "validation_method": method,
        "notes": notes,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Resolve ChIP-Atlas file URLs")
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--genome", required=True)
    parser.add_argument("--expid", default="")
    parser.add_argument("--expidsFile", default="")
    parser.add_argument("--agClass", default="")
    parser.add_argument("--agSubClass", default="")
    parser.add_argument("--clClass", default="")
    parser.add_argument("--clSubClass", default="-")
    parser.add_argument("--qval", default="05")
    parser.add_argument("--dataType", default="")
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--preferProtocol", choices=["https", "ftp", "any"], default="https")
    parser.add_argument("--baseUrl", default=cc.DEFAULT_BASE_URL)
    parser.add_argument("--output", default="")
    parser.add_argument("--format", choices=["json", "tsv"], default="json")
    parser.add_argument("--timeoutSeconds", type=float, default=60.0)
    rc.add_reproducibility_arguments(parser)
    args = parser.parse_args(argv)

    client = cc.ChipAtlasHTTPClient(args.baseUrl, timeout_seconds=args.timeoutSeconds)
    try:
        args.genome = client.validate_genome(args.genome)
    except cc.GenomeValidationError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    records: List[Dict[str, Any]] = []
    if args.mode == "assembled-bed":
        if not all([args.agClass, args.agSubClass, args.clClass]):
            print("assembled-bed requires --agClass, --agSubClass, --clClass", file=sys.stderr)
            return 2
        records.append(resolve_assembled_bed(client, args))
    elif args.mode == "target-genes":
        if not args.agSubClass:
            print("target-genes requires --agSubClass (protein name)", file=sys.stderr)
            return 2
        url = cc.target_genes_url(args.genome, args.agSubClass)
        records.append({"url": url, "url_protocol": "https", "genome": args.genome, "data_type": "target-genes"})
    elif args.mode == "colocalization":
        if not args.agSubClass or not args.clClass:
            print("colocalization requires --agSubClass (protein) and --clClass", file=sys.stderr)
            return 2
        url = cc.colocalization_url(args.genome, args.agSubClass, args.clClass)
        records.append({"url": url, "url_protocol": "https", "genome": args.genome, "data_type": "colocalization"})
    else:
        expids = load_expids(args.expid, args.expidsFile)
        if not expids:
            print(f"{args.mode} requires --expid or --expidsFile", file=sys.stderr)
            return 2
        qval = client.validate_qval_for_genome(args.genome, args.qval)
        records = resolve_experiment_urls(args.mode, args.genome, expids, qval)

    manifest_rows: List[Dict[str, str]] = []
    for record in records:
        validation = None
        if args.validate and record.get("url") and validate_url is not None:
            validation = validate_url(record["url"], timeout=args.timeoutSeconds)
        manifest_rows.append(build_manifest_row(record, args, validation))

    out_dir, run_id = rc.resolve_output_dir(args)
    rc.write_agent_artifacts(out_dir, args)
    rc.configure_logging(out_dir / "logs" / "resolve_chipatlas_urls.log")
    rc.append_command_log(out_dir / "logs" / "commands.log", run_id, rc.command_line_string())

    out_path = Path(args.output) if args.output else out_dir / "resolved_urls.tsv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_COLUMNS, delimiter="\t")
        writer.writeheader()
        for row in manifest_rows:
            writer.writerow(row)

    rc.write_run_metadata(
        out_dir,
        run_id,
        "resolve_chipatlas_urls.py",
        {"resolved_url_count": len(manifest_rows), "mode": args.mode, "genome": args.genome},
    )

    if args.format == "json":
        payload = {"manifest": manifest_rows, "manifest_path": str(out_path), "genome": args.genome}
        print(json.dumps(payload, indent=2))
    else:
        print(str(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
