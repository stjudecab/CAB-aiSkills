#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
"""HTTP CLI for official ChIP-Atlas REST endpoints."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import skill_env  # noqa: E402

skill_env.bootstrap()

import chipatlas_common as cc  # noqa: E402
import run_common as rc  # noqa: E402


def add_client_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--baseUrl", default=cc.DEFAULT_BASE_URL)
    parser.add_argument("--genome", default="")
    parser.add_argument("--agClass", default="")
    parser.add_argument("--agSubClass", default="")
    parser.add_argument("--clClass", default="")
    parser.add_argument("--clSubClass", default="")
    parser.add_argument("--qval", default="05")
    parser.add_argument("--query", default="")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--expid", default="")
    parser.add_argument("--output", default="")
    parser.add_argument("--format", choices=["json", "tsv"], default="json")
    parser.add_argument("--timeoutSeconds", type=float, default=60.0)
    rc.add_reproducibility_arguments(parser)


def client_from_args(args: argparse.Namespace) -> cc.ChipAtlasHTTPClient:
    return cc.ChipAtlasHTTPClient(args.baseUrl, timeout_seconds=args.timeoutSeconds)


def emit(result: cc.EndpointResult, args: argparse.Namespace, extra: dict | None = None) -> int:
    payload = result.with_source()
    if extra:
        payload.update(extra)
    if args.outputDir or not args.output:
        out_dir, run_id = rc.resolve_output_dir(args)
        rc.write_agent_artifacts(out_dir, args)
        log = out_dir / "logs" / "chipatlas_client.log"
        rc.configure_logging(log)
        rc.append_command_log(out_dir / "logs" / "commands.log", run_id, rc.command_line_string())
        rc.write_run_metadata(out_dir, run_id, "chipatlas_client.py", {"source_endpoint": result.source_endpoint})
        out_path = args.output or str(out_dir / "results" / "chipatlas_response.json")
        cc.write_output(payload, out_path, args.format)
    else:
        cc.write_output(payload, args.output or None, args.format)
    return 0


def cmd_list_genomes(args: argparse.Namespace) -> int:
    result = client_from_args(args).list_genomes()
    return emit(result, args)


def cmd_list_experiment_types(args: argparse.Namespace) -> int:
    result = client_from_args(args).list_experiment_types()
    return emit(result, args)


def cmd_list_sample_types(args: argparse.Namespace) -> int:
    if not args.genome or not args.agClass:
        print("list-sample-types requires --genome and --agClass", file=sys.stderr)
        return 2
    result = client_from_args(args).list_sample_types(args.genome, args.agClass)
    return emit(result, args)


def cmd_list_antigens(args: argparse.Namespace) -> int:
    if not args.genome or not args.agClass or not args.clClass:
        print("list-antigens requires --genome, --agClass, and --clClass", file=sys.stderr)
        return 2
    result = client_from_args(args).list_antigens(args.genome, args.agClass, args.clClass)
    return emit(result, args)


def cmd_list_cell_types(args: argparse.Namespace) -> int:
    if not args.genome or not args.agClass or not args.clClass:
        print("list-cell-types requires --genome, --agClass, and --clClass", file=sys.stderr)
        return 2
    result = client_from_args(args).list_cell_types(args.genome, args.agClass, args.clClass)
    return emit(result, args)


def cmd_search_experiments(args: argparse.Namespace) -> int:
    if not args.query:
        print("search-experiments requires --query", file=sys.stderr)
        return 2
    client = client_from_args(args)
    result = client.search_experiments(args.query, genome=args.genome or None, limit=args.limit)
    return emit(result, args, {"search_endpoint": client._search_endpoint_used})


def cmd_get_experiment(args: argparse.Namespace) -> int:
    if not args.expid:
        print("get-experiment requires --expid", file=sys.stderr)
        return 2
    result = client_from_args(args).get_experiment_metadata(args.expid)
    return emit(result, args)


def cmd_get_colocalization_index(args: argparse.Namespace) -> int:
    if not args.genome:
        print("get-colocalization-index requires --genome", file=sys.stderr)
        return 2
    result = client_from_args(args).get_colocalization_index(args.genome)
    return emit(result, args)


def cmd_get_target_genes_index(args: argparse.Namespace) -> int:
    result = client_from_args(args).get_target_genes_index()
    return emit(result, args)


def cmd_get_bed_url(args: argparse.Namespace) -> int:
    fields = {
        "genome": args.genome,
        "agClass": args.agClass,
        "agSubClass": args.agSubClass,
        "clClass": args.clClass,
        "clSubClass": args.clSubClass or "-",
        "qval": args.qval,
    }
    missing = [k for k, v in fields.items() if not v and k not in ("clSubClass", "qval")]
    if missing:
        print(f"get-bed-url requires: {', '.join(missing)}", file=sys.stderr)
        return 2
    condition = dict(fields)
    result = client_from_args(args).get_bed_download_url(condition)
    return emit(result, args)


def cmd_get_qvalue_range(args: argparse.Namespace) -> int:
    if not args.genome:
        print("get-qvalue-range requires --genome", file=sys.stderr)
        return 2
    result = client_from_args(args).get_qvalue_range(args.genome)
    return emit(result, args)


def cmd_health(args: argparse.Namespace) -> int:
    result = client_from_args(args).health()
    return emit(result, args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ChIP-Atlas HTTP client")
    sub = parser.add_subparsers(dest="command")
    commands = {
        "list-genomes": cmd_list_genomes,
        "list-experiment-types": cmd_list_experiment_types,
        "list-sample-types": cmd_list_sample_types,
        "list-antigens": cmd_list_antigens,
        "list-cell-types": cmd_list_cell_types,
        "search-experiments": cmd_search_experiments,
        "get-experiment": cmd_get_experiment,
        "get-colocalization-index": cmd_get_colocalization_index,
        "get-target-genes-index": cmd_get_target_genes_index,
        "get-bed-url": cmd_get_bed_url,
        "get-qvalue-range": cmd_get_qvalue_range,
        "health": cmd_health,
    }
    for name, handler in commands.items():
        sub_parser = sub.add_parser(name)
        add_client_args(sub_parser)
        sub_parser.set_defaults(func=handler)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    try:
        return int(args.func(args))
    except cc.ChipAtlasError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"chipatlas_client: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
