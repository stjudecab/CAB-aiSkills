#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: test_generic_inputs.py
# Description:
# Tests of the pipeline-agnostic input route and the report logo.
#########################################################################
"""Tests of the pipeline-agnostic input route (manifest, metrics tables, report parsers) and of the report logo.

All inputs are synthetic: small report fixtures under tests/fixtures/ and CpG tables generated here.
Run: python -m pytest tests -q
"""

import gzip
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mqc  # noqa: E402
import mqc_generic as G  # noqa: E402
import mqc_inputs as I  # noqa: E402
from mqc_common import QCInputError  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "assets" / "rules.json"
FIX = Path(__file__).resolve().parent / "fixtures"
BISMARK = FIX / "bismark"


def write_cpg(path: Path, fmt: str, seed: int = 1, n: int = 5000) -> None:
    """Write a synthetic per-CpG table in one of the supported formats (same sites and methylation truth for every seed)."""
    rng = np.random.default_rng(0)
    starts = np.sort(rng.choice(1_500_000, n, replace=False)) * 2
    truth = rng.choice([2.0, 95.0, 50.0], size=n, p=[0.4, 0.45, 0.15])
    r2 = np.random.default_rng(seed)
    cov = r2.integers(8, 40, n)
    nm = np.round(cov * np.clip(truth + r2.normal(0, 4, n), 0, 100) / 100).astype(int)
    with gzip.open(path, "wt") as fh:
        if fmt == "bedgraph":
            fh.write('track type="bedGraph" description="synthetic CpG"\n')
        for st, c, m in zip(starts, cov, nm):
            if fmt == "bedgraph":
                fh.write(f"chr1\t{st}\t{st + 1}\t{100 * m / c:.0f}\t{m}\t{c - m}\n")
            elif fmt == "bismark_cov":
                fh.write(f"chr1\t{st + 1}\t{st + 1}\t{100 * m / c:.4f}\t{m}\t{c - m}\n")
            elif fmt == "cpg_report":
                fh.write(f"chr1\t{st + 1}\t+\t{m}\t{c - m}\tCG\tCGA\n")
            elif fmt == "biscuit_bed":
                fh.write(f"chr1\t{st}\t{st + 1}\t{m / c:.6f}\t{c}\n")


def bismark_set(tmp: Path, sample: str) -> dict:
    """Copy the Bismark fixture reports for one sample and add a Bismark .cov table."""
    d = tmp / "bismark" / sample
    d.mkdir(parents=True, exist_ok=True)
    out = {}
    for kind, src in (("bismark_report", "sampleA_rep1_R1_val_1_bismark_bt2_PE_report.txt"),
                      ("dedup_report", "sampleA_rep1_R1_val_1_bismark_bt2_pe.deduplication_report.txt"),
                      ("splitting_report", "sampleA_rep1_R1_val_1_bismark_bt2_pe.deduplicated_splitting_report.txt"),
                      ("mbias", "sampleA_rep1_R1_val_1_bismark_bt2_pe.deduplicated.M-bias.txt")):
        dst = d / src.replace("sampleA_rep1", sample)
        shutil.copy(BISMARK / src, dst)
        out[kind] = dst
    out["cpg"] = d / f"{sample}_R1_val_1_bismark_bt2_pe.deduplicated.bismark.cov.gz"
    write_cpg(out["cpg"], "bismark_cov", seed=len(sample) + ord(sample[-1]))
    q = tmp / "qualimap" / sample
    q.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIX / "qualimap/sampleA_rep1/genome_results.txt", q / "genome_results.txt")
    out["qualimap"] = q / "genome_results.txt"
    return out


def write_manifest(path: Path, rows: list[dict]) -> Path:
    pd.DataFrame(rows).to_csv(path, sep="\t", index=False)
    return path


def evaluate(tmp: Path, *args) -> tuple[int, Path]:
    out = tmp / "out"
    return mqc.main(["evaluate", "--rules", str(RULES), "--outDir", str(out), *args]), out


def summary(out: Path) -> dict:
    return json.loads((out / "summary.json").read_text())


def metrics(out: Path) -> pd.DataFrame:
    return pd.read_csv(out / "tables/sample_metrics.tsv", sep="\t", index_col=0)


# ---------------------------------------------------------------- column mapping and parsers
def test_multiqc_columns_normalise_to_synonyms():
    assert G.normalise_column("Bismark_mqc-generalstats-bismark-percent_aligned") == "bismark_percent_aligned"
    assert G.map_column("Bismark_mqc-generalstats-bismark-percent_duplicated", "x", [])[:2] == ("duplication_rate", 0.01)
    assert G.map_column("FastQC_mqc-generalstats-fastqc-percent_duplicates", "x", [])[3] == "ambiguous"
    assert G.map_column("conversion_rate", "x", [])[3] == "ambiguous"
    assert G.map_column("Mapping Efficiency", "x", [])[0] == "raw_mapping_rate"


def test_bismark_reports_are_parsed():
    a = G.parse_bismark_alignment(BISMARK / "sampleA_rep1_R1_val_1_bismark_bt2_PE_report.txt")
    assert a["number_of_raw_reads"] == 40_000_000 and a["raw_mapping_rate"] == 82.0
    assert abs(a["methylation_percentage_nonCpG"] - 100 * 3e6 / 955e6) < 1e-9  # count-weighted CHG+CHH
    d = G.parse_bismark_dedup(BISMARK / "sampleA_rep1_R1_val_1_bismark_bt2_pe.deduplication_report.txt")
    assert d == {"duplication_rate": 0.1, "analysis_ready_retention": 90.0}
    mb = G.read_mbias(BISMARK / "sampleA_rep1_R1_val_1_bismark_bt2_pe.deduplicated.M-bias.txt")
    assert set(mb["read"]) == {1, 2} and len(mb) == 200 and set(mb["strand"]) == {"ALL"}
    q = G.parse_qualimap(FIX / "qualimap/sampleA_rep1/genome_results.txt")
    assert q["sequencing_depth"] == 28.6 and "raw_mapping_rate" not in q and "duplication_rate" not in q


def test_bismark_ignore_options_set_the_retained_positions(tmp_path):
    import mqc_metrics as M
    rep = tmp_path / "x_splitting_report.txt"
    text = (BISMARK / "sampleA_rep1_R1_val_1_bismark_bt2_pe.deduplicated_splitting_report.txt").read_text()
    assert G.parse_bismark_ignore(BISMARK / "sampleA_rep1_R1_val_1_bismark_bt2_pe.deduplicated_splitting_report.txt") == {"ALL": (0, 0, 3, 0)}
    rep.write_text(text.replace("Ignoring first 2 bp of Read 2", "Ignoring first 3 bp of Read 1\nIgnoring first 3 bp of Read 2\nIgnoring last 1 bp of Read 1"))
    assert G.parse_bismark_ignore(rep) == {"ALL": (4, -1, 4, 0)}
    files = {"mbias": [BISMARK / "sampleA_rep1_R1_val_1_bismark_bt2_pe.deduplicated.M-bias.txt"], "splitting_report": [rep]}
    res = M.mbias_metrics(files)
    assert res["mbias_bounds_known"] and res["mbias_max_dev_pp"] < 1.0 and res["mbias_curves"]["ALL R1"]["hi"] == 99
    assert not M.mbias_metrics({"mbias": files["mbias"]})["mbias_bounds_known"]


@pytest.mark.parametrize("fmt", ["bedgraph", "bismark_cov", "cpg_report", "biscuit_bed"])
def test_cpg_formats_are_detected_and_read_identically(tmp_path, fmt):
    ref_p, p = tmp_path / "ref.bedGraph.gz", tmp_path / {"bedgraph": "s_CpG.bedGraph.gz", "bismark_cov": "s.bismark.cov.gz",
                                                         "cpg_report": "s.CpG_report.txt.gz", "biscuit_bed": "s_cg.bed.gz"}[fmt]
    write_cpg(ref_p, "bedgraph")
    write_cpg(p, fmt)
    assert G.detect_cpg_format(p) == fmt
    a, b = G.read_cpg_table(ref_p, "bedgraph"), G.read_cpg_table(p, fmt)
    assert (a["start"].to_numpy() == b["start"].to_numpy()).all() and ((a["nM"] + a["nU"]).to_numpy() == (b["nM"] + b["nU"]).to_numpy()).all()
    assert np.abs(a["nM"].to_numpy() - b["nM"].to_numpy()).max() <= 1


def test_table_without_counts_is_refused(tmp_path):
    p = tmp_path / "x.bedGraph"
    p.write_text("chr1\t10\t11\t50.0\n")
    with pytest.raises(QCInputError, match="counts"):
        G.detect_cpg_format(p)


# ---------------------------------------------------------------- layouts
def test_twistbfx_layout_is_still_auto_detected(tmp_path):
    from test_mqc import make_delivery, write_sheet  # synthetic TwistBFX delivery of the original tests
    d = make_delivery(tmp_path, ["s1", "s2"])
    rc, out = evaluate(tmp_path, "--deliveryDir", str(d), "--sampleSheet", str(write_sheet(tmp_path, ["s1", "s2"])), "--skipCpg")
    s = summary(out)
    assert rc == 0 and "TwistBFX" in s["input_notes"][0] and s["provenance"]["input layout"] == "twistbfx"
    assert (out / "logs/mqc.log").exists() and (out / "logs/commands.log").exists()


def test_non_twistbfx_directory_with_sample_sheet_asks_for_a_manifest(tmp_path, capsys):
    (tmp_path / "results").mkdir()
    sheet = tmp_path / "sheet.tsv"
    sheet.write_text("ID\tGROUP\tPROTOCOL\tSCOPE\ns1\tG\tbs\twgs\n")
    rc, _ = evaluate(tmp_path, "--deliveryDir", str(tmp_path / "results"), "--sampleSheet", str(sheet))
    assert rc == 2 and "--manifest" in capsys.readouterr().err


def test_generic_manifest_with_bismark_outputs(tmp_path):
    rows = []
    for s in ("sampleA_rep1", "sampleA_rep2"):
        f = bismark_set(tmp_path, s)
        rows.append({"sample": s, "group": "sampleA", "replicate": s[-1], "protocol": "WGBS", "library_type": "whole-genome",
                     "cpg": f["cpg"], "bismark_report": f["bismark_report"], "dedup_report": f["dedup_report"],
                     "splitting_report": f["splitting_report"], "mbias": f["mbias"], "qualimap": f["qualimap"]})
    man = write_manifest(tmp_path / "manifest.tsv", rows)
    rc, out = evaluate(tmp_path, "--manifest", str(man), "--genome", "hg38")
    assert rc == 0
    m = metrics(out)
    a = m.loc["sampleA_rep1"]
    assert a["PROTOCOL"] == "bs" and a["SCOPE"] == "wgs"
    assert a["raw_mapping_rate"] == 82.0 and abs(a["duplication_rate"] - 0.1) < 1e-12 and a["sequencing_depth"] == 28.6
    assert abs(a["noncpg_pct"] - 100 * 2.5e6 / 860e6) < 1e-6  # splitting report (after dedup) wins over the alignment report
    assert a["cpg_nuclear_pct"] == 78.8 and a["mbias_bounds_known"] and a["mbias_max_dev_pp"] > 20  # R1 positions 1-3 are not ignored
    inv = pd.read_csv(out / "tables/evidence_inventory.tsv", sep="\t").query("sample == 'sampleA_rep1'").set_index("test")["status"]
    assert inv["cpg_coverage"] == "DERIVED" and inv["mbias"] == "DERIVED" and inv["context_conversion"] == "AVAILABLE"
    assert inv["controls"] == "MISSING_NEEDS_INPUT"
    pairs = pd.read_csv(out / "tables/replicate_pairs.tsv", sep="\t")
    assert len(pairs) == 1 and pairs["pearson"].iloc[0] > 0.9
    src = pd.read_csv(out / "tables/input_sources.tsv", sep="\t")
    assert "deduplicated_splitting_report" in src.query("metric == 'methylation_percentage_CpG_all' and sample == 'sampleA_rep1'")["source"].iloc[0]
    s = summary(out)
    assert s["provenance"]["input layout"] == "manifest" and "bismark_cov" in s["provenance"]["CpG table formats"]
    assert s["provenance"]["CpG table strand mode"] == "both"
    assert "layout: generic manifest" in (out / "logs/mqc.log").read_text()


def test_multiqc_general_stats_and_missing_metrics(tmp_path):
    man = write_manifest(tmp_path / "manifest.tsv", [{"ID": s, "GROUP": "B", "PROTOCOL": "emseq", "SCOPE": "wgs"} for s in ("sampleB_rep1", "sampleB_rep2")])
    rc, out = evaluate(tmp_path, "--manifest", str(man), "--metricsTable", str(FIX / "multiqc_general_stats.txt"))
    assert rc == 0
    m = metrics(out)
    assert abs(m.loc["sampleB_rep1", "duplication_rate"] - 0.125) < 1e-12 and m.loc["sampleB_rep2", "sequencing_depth"] == 29.8
    assert m.loc["sampleB_rep1", "noncpg_pct"] == 0.9  # higher of CHG/CHH because counts are absent
    log = (out / "logs/mqc.log").read_text()
    assert "conversion_rate" in log and "not used" in log  # ambiguous column never mapped
    assert "unrelated_sample" in log and "higher of CHG and CHH" in log
    s = summary(out)
    assert any(f["scope"] == "missing metrics" for f in s["findings"])
    rr = pd.read_csv(out / "tables/rule_results.tsv", sep="\t", keep_default_na=False)
    assert set(rr[rr["rule"] == "chrM"]["status"]) == {"NA"}  # not provided: not assessed, never a pass
    inv = pd.read_csv(out / "tables/evidence_inventory.tsv", sep="\t").query("sample == 'sampleB_rep1'").set_index("test")["status"]
    assert inv["cpg_coverage"] == "MISSING_RUNNABLE" and inv["context_conversion"] == "AVAILABLE"


def test_missing_core_metric_gives_inconclusive_and_controls_from_table(tmp_path):
    man = write_manifest(tmp_path / "manifest.tsv", [{"sample": s, "group": "C", "chemistry": "EM-seq", "scope": "wgs"} for s in ("sampleC_rep1", "sampleC_rep2")])
    rc, out = evaluate(tmp_path, "--manifest", str(man), "--metricsTable", str(FIX / "metrics_table.tsv"),
                       "--columnRenames", str(FIX / "column_renames.tsv"), "--controlProfile", "neb_emseq")
    assert rc == 0
    s = summary(out)
    m = metrics(out)
    assert m.loc["sampleC_rep1", "ctrl_unmeth_kit_max"] == pytest.approx(0.4) and m.loc["sampleC_rep1", "ctrl_meth_min"] == 97.0
    assert m.loc["sampleC_rep1", "duplication_rate"] == pytest.approx(0.09)
    assert "mystery_metric" not in "".join(pd.read_csv(out / "tables/input_mapping.tsv", sep="\t", keep_default_na=False)["canonical"])
    # every core metric is present here, so drop one and the verdict must become INCONCLUSIVE
    t = pd.read_csv(FIX / "metrics_table.tsv", sep="\t").drop(columns=["mean_depth"])
    t.to_csv(tmp_path / "no_depth.tsv", sep="\t", index=False)
    shutil.rmtree(out)
    rc, out = evaluate(tmp_path, "--manifest", str(man), "--metricsTable", str(tmp_path / "no_depth.tsv"), "--columnRenames", str(FIX / "column_renames.tsv"))
    assert rc == 0 and set(summary(out)["verdicts"].values()) == {"INCONCLUSIVE"}
    assert "sequencing_depth" in (out / "logs/mqc.log").read_text()


@pytest.mark.parametrize("rows,needle", [
    ([{"sample": "x", "group": "g", "library_type": "wgs"}], "PROTOCOL"),
    ([{"sample": "x", "group": "g", "protocol": "nanopore", "library_type": "wgs"}], "not recognised"),
    ([{"sample": "x", "group": "g", "protocol": "bs", "library_type": "RRBS"}], "RRBS"),
    ([{"sample": "x", "group": "g", "protocol": "bs", "library_type": "wgs", "cpg": "does/not/exist.cov.gz"}], "does not exist"),
    ([{"sample": "x", "group": "g", "protocol": "bs", "library_type": "wgs", "inferred": "REVIEW"}], "INFERRED"),
    ([{"sample": "x", "group": "g", "protocol": "bs", "library_type": "wgs"}, {"sample": "x", "group": "g", "protocol": "bs", "library_type": "wgs"}], "duplicate"),
])
def test_malformed_manifest_fails_fast(tmp_path, capsys, rows, needle):
    man = write_manifest(tmp_path / "manifest.tsv", rows)
    rc, _ = evaluate(tmp_path, "--manifest", str(man))
    assert rc == 2 and needle in capsys.readouterr().err


def test_out_of_range_values_and_bad_renames_stop_the_run(tmp_path, capsys):
    man = write_manifest(tmp_path / "manifest.tsv", [{"sample": "s1", "group": "g", "protocol": "bs", "library_type": "wgs"}])
    (tmp_path / "m.tsv").write_text("sample\tduplication_rate\ns1\t12.5\n")
    assert evaluate(tmp_path, "--manifest", str(man), "--metricsTable", str(tmp_path / "m.tsv"))[0] == 2
    assert "scale 0.01" in capsys.readouterr().err
    (tmp_path / "r.tsv").write_text("original\tcanonical\nfoo\tbar_metric\n")
    assert evaluate(tmp_path, "--manifest", str(man), "--columnRenames", str(tmp_path / "r.tsv"))[0] == 2
    assert "unknown canonical metric" in capsys.readouterr().err
    (tmp_path / "d.tsv").write_text("Sample\tpercent_aligned\ns1_R1\t80\ns1_R1\t81\n")
    assert evaluate(tmp_path, "--manifest", str(man), "--metricsTable", str(tmp_path / "d.tsv"))[0] == 2


def test_propose_manifest_drafts_and_is_refused_until_reviewed(tmp_path):
    root = tmp_path / "results"
    for s in ("sampleA_rep1", "sampleA_rep2"):
        f = bismark_set(root, s)
    (root / "multiqc").mkdir()
    shutil.copy(FIX / "multiqc_general_stats.txt", root / "multiqc/multiqc_general_stats.txt")
    draft = tmp_path / "run" / "manifest.tsv"
    assert mqc.main(["propose-manifest", "--deliveryDir", str(root), "--out", str(draft)]) == 0
    d = pd.read_csv(draft, sep="\t")
    assert sorted(d["sample"]) == ["sampleA_rep1", "sampleA_rep2"] and set(d["group"]) == {"sampleA"}
    assert {"cpg", "bismark_report", "dedup_report", "splitting_report", "mbias", "qualimap"} <= set(d.columns) and "inferred" in d.columns
    assert evaluate(tmp_path, "--manifest", str(draft))[0] == 2  # still a draft
    d.drop(columns=["inferred"]).assign(protocol="bs").to_csv(draft, sep="\t", index=False)
    rc, out = evaluate(tmp_path, "--manifest", str(draft), "--skipCpg")
    assert rc == 0 and f["cpg"].exists()


def test_inventory_subcommand_with_manifest(tmp_path):
    f = bismark_set(tmp_path, "s1")
    man = write_manifest(tmp_path / "manifest.tsv", [{"sample": "s1", "group": "g", "protocol": "bs", "library_type": "wgs", "cpg": f["cpg"]}])
    assert mqc.main(["inventory", "--manifest", str(man), "--out", str(tmp_path / "inv.tsv")]) == 0
    inv = pd.read_csv(tmp_path / "inv.tsv", sep="\t").set_index("test")["status"]
    assert inv["cpg_coverage"] == "DERIVED" and inv["depth"] == "MISSING_RUNNABLE"


def test_load_generic_relative_paths_use_manifest_directory(tmp_path):
    f = bismark_set(tmp_path, "s1")
    man = write_manifest(tmp_path / "manifest.tsv", [{"sample": "s1", "group": "g", "protocol": "taps", "library_type": "capture",
                                                       "cpg": f["cpg"].relative_to(tmp_path)}])
    sheet, dl = I.load_generic(man, None, [], [])
    assert sheet.loc["s1", "SCOPE"] == "targeted" and dl.files["s1"]["cpg_processed"] == [f["cpg"]] and dl.cpg_format["s1"] == "bismark_cov"


# ---------------------------------------------------------------- report logo
def test_report_sidebar_shows_the_skill_logo(tmp_path):
    man = write_manifest(tmp_path / "manifest.tsv", [{"ID": "sampleB_rep1", "GROUP": "B", "PROTOCOL": "bs", "SCOPE": "wgs"}])
    rc, out = evaluate(tmp_path, "--manifest", str(man), "--metricsTable", str(FIX / "multiqc_general_stats.txt"))
    page = (out / "QC_report.html").read_text()
    head = page.split('<nav id="nav">', 1)[0]
    assert rc == 0 and '<svg class="logo"' in head and "methylation-qc-evaluation" in head
    assert "<script" not in head.split('<svg class="logo"', 1)[1]
