#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
"""Intersect user BED intervals with ChIP-Atlas peak BED files."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Set

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import skill_env  # noqa: E402

skill_env.bootstrap()

import chipatlas_common as cc  # noqa: E402
import run_common as rc  # noqa: E402


def chromosomes_in_bed(path: str) -> Set[str]:
    return {interval["chrom"] for interval in cc.load_bed_intervals(path)}


def check_chromosome_consistency(query_bed: str, ref_bed: str) -> None:
    q_chroms = chromosomes_in_bed(query_bed)
    r_chroms = chromosomes_in_bed(ref_bed)
    if q_chroms and r_chroms and not q_chroms.intersection(r_chroms):
        raise cc.ChipAtlasError(
            f"No overlapping chromosome names between query ({sorted(q_chroms)[:5]}...) "
            f"and reference ({sorted(r_chroms)[:5]}...). Check naming and genome assembly."
        )


def expand_intervals(intervals: List[Dict[str, Any]], bp: int) -> List[Dict[str, Any]]:
    if bp <= 0:
        return intervals
    expanded: List[Dict[str, Any]] = []
    for item in intervals:
        expanded.append(
            {
                **item,
                "start": max(0, item["start"] - bp),
                "end": item["end"] + bp,
            }
        )
    return expanded


def intersect_intervals(
    query: List[Dict[str, Any]],
    reference: List[Dict[str, Any]],
    min_overlap_bp: int,
    fraction_query: float,
    fraction_reference: float,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    overlaps: List[Dict[str, Any]] = []
    summary_rows: List[Dict[str, Any]] = []

    ref_by_chrom: Dict[str, List[Dict[str, Any]]] = {}
    for r in reference:
        ref_by_chrom.setdefault(r["chrom"], []).append(r)

    for q_idx, q in enumerate(query):
        matched = False
        overlap_bp = 0
        for r in ref_by_chrom.get(q["chrom"], []):
            if not cc.intervals_overlap(q["start"], q["end"], r["start"], r["end"], min_overlap_bp):
                continue
            fq = cc.fraction_overlap_query(q["start"], q["end"], r["start"], r["end"])
            fr = cc.fraction_overlap_query(r["start"], r["end"], q["start"], q["end"])
            if fraction_query and fq < fraction_query:
                continue
            if fraction_reference and fr < fraction_reference:
                continue
            matched = True
            overlap_bp = max(overlap_bp, min(q["end"], r["end"]) - max(q["start"], r["start"]))
            overlaps.append(
                {
                    "chrom": q["chrom"],
                    "start": q["start"],
                    "end": q["end"],
                    "ref_start": r["start"],
                    "ref_end": r["end"],
                }
            )
        summary_rows.append(
            {
                "query_index": q_idx,
                "chrom": q["chrom"],
                "start": q["start"],
                "end": q["end"],
                "has_overlap": matched,
                "overlap_bp": overlap_bp,
            }
        )

    no_overlap = [q for q, row in zip(query, summary_rows) if not row["has_overlap"]]
    return overlaps, no_overlap, summary_rows


def write_bed(path: Path, intervals: List[Dict[str, Any]], use_parts: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        for item in intervals:
            if use_parts and item.get("parts"):
                handle.write(item["line"] + "\n")
            else:
                ref = ""
                if "ref_start" in item:
                    ref = f"\t{item['ref_start']}\t{item['ref_end']}"
                handle.write(f"{item['chrom']}\t{item['start']}\t{item['end']}{ref}\n")


def sort_bed_with_bedtools(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("bedtools"):
        with open(dest, "w", encoding="utf-8") as out_handle:
            subprocess.run(
                ["bedtools", "sort", "-i", str(src)],
                check=True,
                stdout=out_handle,
            )
    else:
        dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Intersect query BED with ChIP-Atlas peaks")
    parser.add_argument("--queryBed", required=True)
    parser.add_argument("--chipAtlasBed", required=True)
    parser.add_argument("--genome", required=True)
    parser.add_argument("--outputPrefix", required=True)
    parser.add_argument("--minOverlapBp", type=int, default=1)
    parser.add_argument("--fractionQuery", type=float, default=0.0)
    parser.add_argument("--fractionReference", type=float, default=0.0)
    parser.add_argument("--expandQueryBp", type=int, default=0)
    parser.add_argument("--agClass", default="")
    parser.add_argument("--agSubClass", default="")
    parser.add_argument("--clClass", default="")
    parser.add_argument("--clSubClass", default="")
    parser.add_argument("--qval", default="05")
    parser.add_argument("--baseUrl", default=cc.DEFAULT_BASE_URL)
    rc.add_reproducibility_arguments(parser)
    args = parser.parse_args(argv)

    client = cc.ChipAtlasHTTPClient(args.baseUrl)
    try:
        genome = client.validate_genome(args.genome)
    except cc.GenomeValidationError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    out_dir, run_id = rc.resolve_output_dir(args)
    prepared = out_dir / "prepared"
    prepared.mkdir(parents=True, exist_ok=True)
    rc.write_agent_artifacts(out_dir, args)
    rc.configure_logging(out_dir / "logs" / "intersect_bed.log")
    rc.append_command_log(out_dir / "logs" / "commands.log", run_id, rc.command_line_string())

    query_sorted = prepared / "query.sorted.bed"
    ref_sorted = prepared / "chipatlas.sorted.bed"
    sort_bed_with_bedtools(Path(args.queryBed), query_sorted)
    sort_bed_with_bedtools(Path(args.chipAtlasBed), ref_sorted)

    check_chromosome_consistency(str(query_sorted), str(ref_sorted))
    query = cc.load_bed_intervals(str(query_sorted))
    reference = cc.load_bed_intervals(str(ref_sorted))
    query = expand_intervals(query, args.expandQueryBp)

    overlaps, no_overlap, summary_rows = intersect_intervals(
        query,
        reference,
        args.minOverlapBp,
        args.fractionQuery,
        args.fractionReference,
    )

    prefix = Path(args.outputPrefix)
    if not prefix.is_absolute():
        prefix = out_dir / "results" / prefix.name
    prefix.parent.mkdir(parents=True, exist_ok=True)
    result_dir = prefix.parent if prefix.suffix == ".bed" else prefix.parent
    overlaps_path = result_dir / "overlaps.bed"
    no_overlap_path = result_dir / "no_overlap_intervals.bed"
    summary_path = result_dir / "query_interval_summary.tsv"

    write_bed(overlaps_path, overlaps, use_parts=False)
    write_bed(no_overlap_path, no_overlap)

    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("query_index\tchrom\tstart\tend\thas_overlap\toverlap_bp\n")
        for row in summary_rows:
            handle.write(
                f"{row['query_index']}\t{row['chrom']}\t{row['start']}\t{row['end']}\t"
                f"{int(row['has_overlap'])}\t{row['overlap_bp']}\n"
            )

    query_with_overlap = sum(1 for row in summary_rows if row["has_overlap"])
    aggregate = {
        "genome": genome,
        "query_intervals_total": len(query),
        "query_intervals_with_overlap": query_with_overlap,
        "fraction_query_intervals_with_overlap": (query_with_overlap / len(query)) if query else 0.0,
        "chipatlas_peak_file": str(args.chipAtlasBed),
        "qval_threshold": cc.normalize_qval(args.qval),
        "agClass": args.agClass,
        "agSubClass": args.agSubClass,
        "clClass": args.clClass,
        "clSubClass": args.clSubClass,
        "coordinate_system": "BED 0-based half-open",
        "distinct_chipatlas_peaks_in_overlap": len(
            {(o["chrom"], o["ref_start"], o["ref_end"]) for o in overlaps}
        ),
    }
    agg_path = result_dir / "aggregate_summary.json"
    with open(agg_path, "w", encoding="utf-8") as handle:
        json.dump(aggregate, handle, indent=2)
        handle.write("\n")

    rc.write_run_metadata(out_dir, run_id, "intersect_bed.py", {"genome": genome, "aggregate_summary": str(agg_path)})
    print(json.dumps({"overlaps": str(overlaps_path), "aggregate_summary": str(agg_path), "genome": genome}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
