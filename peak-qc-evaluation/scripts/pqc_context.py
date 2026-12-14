#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: pqc_context.py
# Description:
# Chromatin-state context of peaks: is the genomic distribution what the target should show?
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""Chromatin-state context of peaks: is the genomic distribution what the target should show?

The user supplies a cell-type-matched ChromHMM-style state BED (for example a Roadmap 15-state hg38 dense file) and,
for targets without a bundled expectation (all transcription factors), an expectation JSON. The module never guesses
the cell type: without a state file it does nothing.

Method: each peak is assigned to the state with the largest base-pair overlap ('regions' mode, the lab's
BEDinContext default) and, separately, base-pair overlaps are summed per state ('bp' mode). Enrichment is the
bp-mode fraction divided by the state's share of the covered genome.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __name__ == "__main__":  # bootstrap the cached skill environment before third-party imports
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from skill_env import bootstrap

    bootstrap()

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pqc_common as pc  # noqa: E402
import pqc_peaks as pk  # noqa: E402


def load_states(path: Path, scheme: str, names_tsv: Path | None, targets_doc: dict) -> tuple[pd.DataFrame, dict[str, str], list[str]]:
    """Read a state BED (segments or dense) and name its states.

    Args:
        path (Path): BED with the state label in column 4.
        scheme (str): 'auto', 'roadmap15' or 'custom'. 'auto' uses roadmap15 when the labels are exactly 1..15 or E1..E15.
        names_tsv (Path | None): Two-column TSV (label, name) required for 'custom' schemes.
        targets_doc (dict): targets.json contents.

    Returns:
        tuple[pd.DataFrame, dict[str, str], list[str]]: States (chrom, start, end, state name), label->name map, warnings.

    Raises:
        ValueError: If labels cannot be named; the message lists the labels found.
    """
    if not path.is_file():
        raise FileNotFoundError(f"Expected a chromatin-state BED at '{path}'.")
    with pc.open_text(path) as handle:
        skip = 0
        for line in handle:
            if line.startswith(("track", "browser", "#")):
                skip += 1
            else:
                break
    df = pd.read_csv(path, sep="\t", header=None, skiprows=skip, dtype=str, usecols=[0, 1, 2, 3])
    df.columns = ["chrom", "start", "end", "label"]
    df["start"], df["end"] = df["start"].astype("int64"), df["end"].astype("int64")
    labels = sorted(df["label"].unique(), key=lambda x: (len(x), x))
    warnings: list[str] = []
    mapping: dict[str, str] = {}
    if names_tsv is not None:
        for line in names_tsv.read_text().splitlines():
            parts = line.split("\t")
            if len(parts) >= 2 and parts[0] and not parts[0].startswith("#"):
                mapping[parts[0]] = parts[1]
    elif scheme in {"auto", "roadmap15"}:
        n2n = targets_doc["stateSchemes"]["roadmap15"]["numberToName"]
        stripped = {l: l.lstrip("E") for l in labels}
        if set(stripped.values()) <= set(n2n) and len(labels) == 15 or scheme == "roadmap15":
            mapping = {l: n2n[stripped[l]] for l in labels if stripped[l] in n2n}
            warnings.append("States were named with the Roadmap 15-state core-marks scheme; confirm that the file is a Roadmap 15-state model.")
        else:
            # Names already given, such as 'TssA', are used as they are.
            known = {s for grp in targets_doc["stateGroups"].values() for s in grp}
            if all(l in known for l in labels if l):
                mapping = {l: l for l in labels}
    missing = [l for l in labels if l not in mapping]
    if missing:
        raise ValueError(f"Cannot name chromatin states {missing[:8]} (found {len(labels)} labels). Provide --stateNames (TSV: label<TAB>name) or use a Roadmap 15-state file.")
    df["state"] = df["label"].map(mapping)
    return df[["chrom", "start", "end", "state"]], mapping, warnings


def assign_largest_overlap(peaks: pd.DataFrame, states: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Assign peaks to states.

    Args:
        peaks (pd.DataFrame): Peaks (chrom, start, end).
        states (pd.DataFrame): Non-overlapping states (chrom, start, end, state).

    Returns:
        tuple[pd.Series, pd.Series]: (largest-overlap state per peak, with 'none' where no state overlaps;
        bp overlap per state summed over all peaks).
    """
    peaks = peaks.reset_index(drop=True)
    by_state_bp: dict[str, int] = {}
    chosen = np.full(len(peaks), "none", dtype=object)
    sgroups = {c: g.sort_values("start") for c, g in states.groupby("chrom")}
    for chrom, pg in peaks.groupby("chrom", sort=False):
        if chrom not in sgroups:
            continue
        sg = sgroups[chrom]
        ss, se, sn = sg["start"].to_numpy(), sg["end"].to_numpy(), sg["state"].to_numpy()
        lo = np.searchsorted(se, pg["start"].to_numpy(), side="right")
        hi = np.searchsorted(ss, pg["end"].to_numpy(), side="left")
        ps, pe = pg["start"].to_numpy(), pg["end"].to_numpy()
        for i, a, b, x, y in zip(pg.index, lo, hi, ps, pe):
            if b <= a:
                continue
            ov = np.minimum(se[a:b], y) - np.maximum(ss[a:b], x)
            ov = np.clip(ov, 0, None)
            if ov.sum() <= 0:
                continue
            names = sn[a:b]
            per: dict[str, int] = {}
            for nm, o in zip(names, ov):
                per[nm] = per.get(nm, 0) + int(o)
            best = max(per, key=per.get)
            chosen[i] = best
            for nm, o in per.items():
                by_state_bp[nm] = by_state_bp.get(nm, 0) + o
    return pd.Series(chosen, index=peaks.index), pd.Series(by_state_bp, dtype="float64")


def group_of(state: str, groups: dict[str, list[str]]) -> str:
    """Return the state-group label of a state name.

    Args:
        state (str): State name such as 'TssA'.
        groups (dict[str, list[str]]): targets.json stateGroups.

    Returns:
        str: Group label or 'other'.
    """
    for g, members in groups.items():
        if state in members:
            return g
    return "other"


def evaluate(frac_reg: dict[str, float], enrich: dict[str, float], exp: dict, cfg: dict) -> dict:
    """Judge composition against an expectation.

    Args:
        frac_reg (dict[str, float]): State-group -> fraction of peaks (largest overlap).
        enrich (dict[str, float]): State-group -> enrichment (observed bp fraction / genome bp fraction).
        exp (dict): {'expected': [groups], 'depleted': [groups]}.
        cfg (dict): thresholds['context'].

    Returns:
        dict: expected_fraction, depleted_fraction, expected_enrichment (bp-weighted mean over expected groups, NaN if
        none), status ('PASS', 'WARN', 'FAIL', 'NA') and the failed criteria.
    """
    if not exp.get("expected"):
        return {"status": "NA", "reason": "no expectation for this target (supply --expectedStates)"}
    ef = sum(frac_reg.get(g, 0.0) for g in exp["expected"])
    df_ = sum(frac_reg.get(g, 0.0) for g in exp.get("depleted", []))
    # Enrichment of the expected states, weighted by how many peaks each expected group holds, so that an expected group
    # without peaks does not drag the mean down.
    wts = [(frac_reg.get(g, 0.0), enrich[g]) for g in exp["expected"] if g in enrich and frac_reg.get(g, 0.0) > 0]
    en = float(sum(w * v for w, v in wts) / sum(w for w, _ in wts)) if wts else float("nan")
    broken = []
    if ef < cfg["expectedFractionMin"]:
        broken.append(f"only {100 * ef:.0f}% of peaks fall in the expected states (needs >= {100 * cfg['expectedFractionMin']:.0f}%)")
    if not np.isnan(en) and en < cfg["enrichmentFoldMin"]:
        broken.append(f"expected states are enriched only {en:.2f}-fold over the genome (needs >= {cfg['enrichmentFoldMin']:g})")
    if df_ > cfg["depletedFractionMax"]:
        broken.append(f"{100 * df_:.0f}% of peaks fall in states that should be depleted (limit {100 * cfg['depletedFractionMax']:.0f}%)")
    status = "PASS" if not broken else "WARN" if len(broken) == 1 else "FAIL"
    return {"status": status, "expected_fraction": ef, "depleted_fraction": df_, "expected_enrichment": en, "broken": broken}


def run(args: argparse.Namespace) -> int:
    """Run the chromatin-context analysis.

    Args:
        args (argparse.Namespace): Parsed arguments.

    Returns:
        int: Exit status.
    """
    import pqc_plots as plots
    log = pc.get_logger("pqc_context", args.verbose)
    targets_doc = pc.load_targets()
    cfg = pc.load_thresholds(args.thresholds)["context"]
    df = pd.read_csv(args.samples, sep="\t", na_values=["NA"], keep_default_na=False, dtype={"peak_files": str, "lab_id": str})
    pc.set_lab_ids(pc.lab_ids_from_frame(df))
    states, mapping, warns = load_states(args.stateBed, args.stateScheme, args.stateNames, targets_doc)
    for w in warns:
        log.warning(w)
    groups = targets_doc["stateGroups"]
    states["group"] = states["state"].map(lambda s: group_of(s, groups))
    genome_bp = (states["end"] - states["start"]).groupby(states["group"]).sum()
    genome_frac = (genome_bp / genome_bp.sum()).to_dict()
    expectations = {}
    for t, info in targets_doc["histoneMarks"].items():
        expectations[t.lower()] = {"expected": info["expected"], "depleted": info["depleted"]}
    if args.expectedStates:
        for t, info in pc.load_json(args.expectedStates).items():
            expectations[t.lower()] = {"expected": info.get("expected", []), "depleted": info.get("depleted", [])}
    out = args.outDir
    out.mkdir(parents=True, exist_ok=True)
    rows, results = [], {}
    if "excluded_by_user" in df.columns:
        df = df[~df["excluded_by_user"].astype(bool)]
    for _, r in df[~df["is_control"].astype(bool)].iterrows():
        files = json.loads(r["peak_files"]) if isinstance(r.get("peak_files"), str) and r["peak_files"] else {}
        key = f"{r['peak_type']}_ctrl" if f"{r['peak_type']}_ctrl" in files else f"{r['peak_type']}_noc"
        if key not in files:
            continue
        peaks = pk.read_peaks(files[key], r["peak_type"])
        peaks = peaks[peaks["chrom"].isin(set(states["chrom"]))].reset_index(drop=True)
        if len(peaks) == 0:
            continue
        if len(peaks) > args.maxPeaks:
            peaks = pk.top_n(peaks, args.maxPeaks) if not peaks["score"].isna().any() else peaks.sample(args.maxPeaks, random_state=1)
            peaks = peaks.reset_index(drop=True)
        chosen, bp = assign_largest_overlap(peaks, states)
        grp_reg = chosen.map(lambda s: group_of(s, groups) if s != "none" else "none")
        frac_reg = (grp_reg.value_counts(normalize=True)).to_dict()
        bp_g = {}
        for st, v in bp.items():
            bp_g[group_of(st, groups)] = bp_g.get(group_of(st, groups), 0.0) + v
        tot_bp = sum(bp_g.values())
        enrich = {g: (bp_g.get(g, 0.0) / tot_bp) / genome_frac[g] for g in genome_frac if genome_frac[g] > 0 and tot_bp > 0}
        exp = expectations.get(str(r["target"]).lower(), {"expected": [], "depleted": []})
        ccfg = {**cfg, **cfg.get("perClass", {}).get(str(r["target_class"]), {})}
        ev = evaluate(frac_reg, enrich, exp, ccfg)
        results[r["sample"]] = {"target": r["target"], "n_peaks": len(peaks), "fractions": frac_reg, "enrichment": enrich, "expectation": exp, **ev}
        rows.append({"sample": r["sample"], "target": r["target"], "n_peaks": len(peaks), **{f"frac_{g}": v for g, v in frac_reg.items()},
                     **{f"enrich_{g}": v for g, v in enrich.items()}, "status": ev["status"], "expected_fraction": ev.get("expected_fraction"),
                     "depleted_fraction": ev.get("depleted_fraction"), "expected_enrichment": ev.get("expected_enrichment")})
        log.info("%s: %s (%s)", r["sample"], ev["status"], "; ".join(ev.get("broken", [])) or ev.get("reason", "ok"))
    table = pd.DataFrame(rows)
    table.to_csv(out / "context.tsv", sep="\t", index=False, na_rep="NA")
    fig_paths = {}
    if len(table) and not args.noPlots:
        order = ["promoter_active", "enhancer", "transcribed", "bivalent", "polycomb", "heterochromatin", "znf_repeats", "quiescent", "other", "none"]
        colours = {"promoter_active": "#D55E00", "enhancer": "#E69F00", "transcribed": "#009E73", "bivalent": "#CC79A7", "polycomb": "#0072B2",
                   "heterochromatin": "#000000", "znf_repeats": "#56B4E9", "quiescent": "#BBBBBB", "other": "#F0E442", "none": "#FFFFFF"}
        for t, g in table.groupby("target"):
            frac = g.set_index("sample")[[c for c in g.columns if c.startswith("frac_")]].rename(columns=lambda c: c[5:]).fillna(0.0)
            fig_paths[t] = plots.context_figure(out, t, frac, order, colours)
    pc.write_json(out / "context.json", {"state_file": str(args.stateBed), "cell_type_label": args.cellType, "scheme": args.stateScheme, "label_map": mapping,
                                          "genome_group_fraction": genome_frac, "thresholds": cfg, "samples": results, "figures": fig_paths, "warnings": warns})
    return 0


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point.

    Args:
        argv (list[str] | None): Argument list; defaults to sys.argv[1:].

    Returns:
        int: Exit status.
    """
    ap = argparse.ArgumentParser(description="Annotate peaks to chromatin states and compare with the expected geography of the target.")
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--outDir", type=Path, required=True)
    ap.add_argument("--stateBed", type=Path, required=True, help="Cell-type-matched chromatin-state BED (state label in column 4).")
    ap.add_argument("--stateScheme", choices=["auto", "roadmap15", "custom"], default="auto")
    ap.add_argument("--stateNames", type=Path, help="TSV label<TAB>name for non-Roadmap schemes (names should use the targets.json vocabulary: TssA, Enh, ReprPC, ...).")
    ap.add_argument("--cellType", default="unspecified", help="Cell-type label recorded in the report. The state file must match the sample's cell type; this is not verified.")
    ap.add_argument("--expectedStates", type=Path, help='JSON {"BRD4": {"expected": ["promoter_active","enhancer"], "depleted": ["polycomb","heterochromatin","quiescent"]}}')
    ap.add_argument("--thresholds", type=Path)
    ap.add_argument("--maxPeaks", type=int, default=100000, help="Cap on peaks per sample (top by score) to bound run time.")
    ap.add_argument("--noPlots", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    return run(ap.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
