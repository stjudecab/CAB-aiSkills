#!/usr/bin/env python3
# Copyright (c) 2026 Wojciech Rosikiewicz && St Jude Children's Research Hospital.
"""Summarize bigWig signal over BED intervals."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import skill_env  # noqa: E402

skill_env.bootstrap()

import chipatlas_common as cc  # noqa: E402
import run_common as rc  # noqa: E402

try:
    import pyBigWig
except ImportError:
    pyBigWig = None  # type: ignore


def summarize_interval(
    bw: Any,
    chrom: str,
    start: int,
    end: int,
    clip: bool,
    chrom_sizes: Dict[str, int],
) -> Dict[str, Any]:
    if chrom not in chrom_sizes:
        return {"chrom": chrom, "start": start, "end": end, "status": "missing_chromosome"}
    chrom_len = chrom_sizes[chrom]
    if end > chrom_len and not clip:
        return {"chrom": chrom, "start": start, "end": end, "status": "out_of_bounds"}
    if clip:
        end = min(end, chrom_len)
        start = min(start, end)
    try:
        stats = bw.stats(chrom, start, end, type="mean", nBins=1)
        mean_val = stats[0] if stats else None
        vals = bw.values(chrom, start, end)
        if vals is None:
            vals = []
        valid = [v for v in vals if v is not None]
        coverage = len(valid) / max(end - start, 1)
        return {
            "chrom": chrom,
            "start": start,
            "end": end,
            "mean": mean_val,
            "max": max(valid) if valid else None,
            "sum": sum(valid) if valid else None,
            "coverage_fraction": coverage,
            "valid_bases": len(valid),
            "status": "ok",
        }
    except Exception as exc:  # noqa: BLE001
        return {"chrom": chrom, "start": start, "end": end, "status": "error", "notes": str(exc)}


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Summarize bigWig signal over BED intervals")
    parser.add_argument("--bed", required=True)
    parser.add_argument("--bigwig", required=True)
    parser.add_argument("--genome", required=True)
    parser.add_argument("--outputPrefix", required=True)
    parser.add_argument("--clipOutOfBounds", action="store_true")
    parser.add_argument("--baseUrl", default=cc.DEFAULT_BASE_URL)
    rc.add_reproducibility_arguments(parser)
    args = parser.parse_args(argv)

    if pyBigWig is None:
        print("pyBigWig is required; run scripts/ensure_env.sh", file=sys.stderr)
        return 1

    client = cc.ChipAtlasHTTPClient(args.baseUrl)
    try:
        genome = client.validate_genome(args.genome)
    except cc.GenomeValidationError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    intervals = cc.load_bed_intervals(args.bed)
    bw = pyBigWig.open(args.bigwig)
    chrom_sizes = bw.chroms()

    rows: List[Dict[str, Any]] = []
    for item in intervals:
        rows.append(
            summarize_interval(
                bw,
                item["chrom"],
                item["start"],
                item["end"],
                args.clipOutOfBounds,
                chrom_sizes,
            )
        )
    bw.close()

    out_dir, run_id = rc.resolve_output_dir(args)
    rc.write_agent_artifacts(out_dir, args)
    prefix = Path(args.outputPrefix)
    if not prefix.is_absolute():
        prefix = out_dir / "results" / prefix.name
    prefix.parent.mkdir(parents=True, exist_ok=True)
    out_path = prefix.parent / f"{prefix.name}_bigwig_summary.json"
    payload = {"genome": genome, "bigwig": args.bigwig, "intervals": rows}
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")

    rc.write_run_metadata(out_dir, run_id, "summarize_bigwig_signal.py", {"genome": genome, "summary": str(out_path)})
    print(json.dumps({"output": str(out_path), "genome": genome}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
