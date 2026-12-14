#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: test_mqc.py
# Description:
# Unit and end-to-end tests on synthetic TwistBFX-style deliveries.
#########################################################################
"""Unit and end-to-end tests on synthetic deliveries (no real data). Run: python -m pytest scripts/test_mqc.py"""

import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mqc  # noqa: E402
import mqc_assess as A  # noqa: E402
import mqc_inputs as I  # noqa: E402
import mqc_metrics as M  # noqa: E402
from mqc_common import QCInputError, load_rules  # noqa: E402

RULES = Path(__file__).resolve().parent.parent / "assets/rules.json"
FAILCAP = {"V": "WARN", "I": "INFO"}


def rule(rid):
    return next(r for r in load_rules(RULES)["rules"] if r["id"] == rid)


# ---------------------------------------------------------------- engine
def test_judge_lines_and_grades():
    r = rule("depth")
    assert A.judge(r, 35, FAILCAP)["status"] == "PASS"
    assert A.judge(r, 20, FAILCAP)["status"] == "WARN"
    res = A.judge(r, 3, FAILCAP)
    assert res["status"] == "FAIL" and res["grade"] == "B"


def test_noncpg_conversion_uses_cab_97_percent_standard():
    r = A.effective_rule(rule("conversion_noncpg"), "emseq")
    assert r["grade"] == "C" and r["fail"] == 3.0 and r["warn"] is None
    assert A.judge(r, 2.9, FAILCAP, {"conv": 97.1})["status"] == "PASS"
    res = A.judge(r, 3.5, FAILCAP, {"conv": 96.5})
    assert res["status"] == "FAIL" and res["grade"] == "C" and res["severity"] == "critical"
    assert "97" in res["message"]


def test_grade_v_is_capped_at_warn():
    res = A.judge(rule("ctrl_unmeth_generic"), 9.0, FAILCAP)
    assert res["status"] == "WARN" and "capped" in res["message"]


def test_range_rule_warns_only_outside():
    r = rule("cpg_global")
    assert A.judge(r, 50, FAILCAP)["status"] == "PASS"
    assert A.judge(r, 85, FAILCAP)["status"] == "WARN"
    assert A.judge(r, 85, FAILCAP, {"low": 40, "high": 90})["status"] == "PASS"


def test_verdict_policy():
    mk = lambda st, sev="minor", core=False, missing=False: {"status": st, "severity": sev, "core": core, "missing": missing, "rule": "x"}  # noqa: E731
    assert A.verdict([mk("PASS")])[0] == "GOOD"
    assert A.verdict([mk("WARN")])[0] == "ACCEPTABLE"
    assert A.verdict([mk("WARN")] * 3)[0] == "CAUTION"
    assert A.verdict([mk("FAIL")])[0] == "CAUTION"
    assert A.verdict([mk("FAIL", "critical")])[0] == "POOR"
    assert A.verdict([mk("NA", core=True, missing=True), mk("PASS")])[0] == "INCONCLUSIVE"


def test_applicability_by_protocol_and_scope():
    assert not A.applies(rule("depth"), "bs", "targeted")
    assert A.applies(rule("target_depth"), "emseq", "targeted")
    assert not A.applies(rule("target_depth"), "emseq", "wgs")


def test_group_verdict_two_replicates_never_named():
    g = pd.DataFrame({"n": [2], "min_pairwise": [0.5], "median_pairwise": [0.5], "members": ["a;b"]}, index=["G"])
    out = A.group_verdicts(g, rule("replicate"))
    assert out.loc["G", "verdict"] == "DISCORDANT" and "cannot be named" in out.loc["G", "note"]
    single = pd.DataFrame({"n": [1], "min_pairwise": [float("nan")], "median_pairwise": [float("nan")], "members": ["a"]}, index=["S"])
    assert A.group_verdicts(single, rule("replicate")).loc["S", "verdict"] == "NO_REPLICATE"


# ---------------------------------------------------------------- inputs
def sheet_file(tmp_path, rows, header="ID\tGROUP\tPROTOCOL\tSCOPE"):
    p = tmp_path / "sheet.tsv"
    p.write_text(header + "\n" + "\n".join(rows) + "\n")
    return p


def test_sheet_requires_protocol_and_scope(tmp_path):
    with pytest.raises(QCInputError, match="PROTOCOL"):
        I.load_sample_sheet(sheet_file(tmp_path, ["a\tg"], "ID\tGROUP"))
    with pytest.raises(QCInputError, match="invalid PROTOCOL"):
        I.load_sample_sheet(sheet_file(tmp_path, ["a\tg\tbisulphite\twgs"]))
    with pytest.raises(QCInputError, match="duplicate"):
        I.load_sample_sheet(sheet_file(tmp_path, ["a\tg\tbs\twgs", "a\tg\tbs\twgs"]))


def test_draft_sheet_is_refused_until_reviewed(tmp_path):
    p = tmp_path / "draft.tsv"
    I.propose_sheet(["GSE1-GSM1-X_EM-seq_Rep1", "GSE1-GSM2-X_EM-seq_Rep2", "foo_TAPS_1"], p)
    d = pd.read_csv(p, sep="\t")
    assert list(d["PROTOCOL"][:2]) == ["emseq", "emseq"] and d["GROUP"][0] == d["GROUP"][1]
    with pytest.raises(QCInputError, match="INFERRED"):
        I.load_sample_sheet(p)


def test_mbias_bounds_parser(tmp_path):
    log = tmp_path / "x_mbias.log"
    log.write_text("Parsed inclusion options: --OT 0,0,0,107 --OB 3,0,5,0\n")
    assert I.parse_mbias_bounds(log) == {"OT": (0, 0, 0, 107), "OB": (3, 0, 5, 0)}


def test_control_expectations():
    table = [{"pattern": "lambda", "expected": "unmethylated", "tier": "kit"}, {"pattern": "zymo", "expected": "informational", "tier": "kit"}]
    assert M.expectation("spike_lambda_NC_001416.1", table) == ("unmethylated", "kit")
    assert M.expectation("spike_Zymo_D5500_amp3.25prcM", table) == ("pct:25", "kit")
    assert M.expectation("phiX174", table) == ("informational", "generic")


# ---------------------------------------------------------------- synthetic delivery
def make_delivery(tmp_path, samples, low_conv=None, spikes=True, targeted=False):
    d = tmp_path / "delivery"
    for sub in ("STATS/MBias", "STATS/PICARD", "METHYLATION/Coverage_bdgProc"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    rows = []
    rng = np.random.default_rng(1)
    base = np.sort(rng.choice(2_000_000, 6000, replace=False)) * 2
    truth = rng.choice([2.0, 98.0, 50.0], size=base.size, p=[0.4, 0.45, 0.15])
    for i, s in enumerate(samples):
        nonc = 0.2 if s != low_conv else 6.0
        rows.append({"sample": s, "number_of_raw_reads": 1e8, "number_of_reads_after_trimming": 1e8, "raw_mapping_rate": 85, "properly_paired_reads": 90,
                     "analysis_ready_retention": 80, "duplication_rate": 0.1, "mapped_to_chrM_prc": 0.3, "sequencing_depth": 35 - 3 * i,
                     "methylation_percentage_CpG_nuclear": 55, "methylation_percentage_nonCpG": nonc, "average_insert_size": 200})
        cov = rng.integers(8, 40, base.size)
        pct = np.clip(truth + rng.normal(0, 4, base.size), 0, 100)
        nM = np.round(cov * pct / 100).astype(int)
        with gzip.open(d / f"METHYLATION/Coverage_bdgProc/{s}_CpG.processed.bedGraph.gz", "wt") as fh:
            for st, c, m in zip(base, cov, nM):
                fh.write(f"chr1\t{st}\t{st + 2}\t{100 * m / c:.2f}\t{m}\t{c - m}\n")
        (d / f"STATS/MBias/{s}_mbiasData.tsv").write_text("Strand\tRead\tPosition\tnMethylated\tnUnmethylated\n" + "".join(
            f"{st}\t{rd}\t{p}\t{int(5000 * (0.6 + (0.2 if p < 4 else 0)))}\t{int(5000 * 0.4)}\n" for st in ("OT", "OB") for rd in (1, 2) for p in range(1, 101)))
        (d / f"STATS/MBias/{s}_mbias.log").write_text("Parsed inclusion options: --OT 4,0,4,0 --OB 4,0,4,0\n")
    pd.DataFrame(rows).to_csv(d / "STATS/metadata_summary_table.tsv", sep="\t", index=False)
    if spikes:
        sp = [{"sample": s, "contig": c, "control_class": "spike", "reference_length": 100, "methylated_readouts": 0, "unmethylated_readouts": 1,
               "total_coverage": 5000, "spike_min_cov": 500, "observed_methylation_percentage": v, "status": "PASS"}
              for s in samples for c, v in (("spike_lambda", 0.3 if s != low_conv else 8.0), ("spike_pUC19", 97.0))]
        pd.DataFrame(sp).to_csv(d / "STATS/spikeIn_control_metrics.tsv", sep="\t", index=False)
    return d


def write_sheet(tmp_path, samples, protocol="emseq"):
    return sheet_file(tmp_path, [f"{s}\tG\t{protocol}\twgs" for s in samples])


def run_eval(tmp_path, d, sheet, *extra):
    out = tmp_path / "out"
    rc = mqc.main(["evaluate", "--deliveryDir", str(d), "--sampleSheet", str(sheet), "--rules", str(RULES), "--outDir", str(out), *extra])
    return rc, out


def test_end_to_end_good_run(tmp_path):
    names = ["s1", "s2"]
    d = make_delivery(tmp_path, names)
    rc, out = run_eval(tmp_path, d, write_sheet(tmp_path, names), "--controlProfile", "neb_emseq")
    assert rc == 0
    s = json.loads((out / "summary.json").read_text())
    assert (out / "QC_report.html").exists() and (out / "tables/evidence_inventory.tsv").exists()
    inv = pd.read_csv(out / "tables/evidence_inventory.tsv", sep="\t")
    st = inv[inv["sample"] == "s1"].set_index("test")["status"]
    assert st["cpg_coverage"] == "DERIVED" and st["mbias"] == "DERIVED" and st["context_conversion"] == "MISSING_RUNNABLE"
    assert st["genomic_context"] == "MISSING_NEEDS_INPUT" and st["target_enrichment"] == "NOT_APPLICABLE"
    pairs = pd.read_csv(out / "tables/replicate_pairs.tsv", sep="\t")
    assert pairs["pearson"].iloc[0] > 0.9
    assert all(v in ("GOOD", "ACCEPTABLE") for v in s["verdicts"].values())


def test_poor_conversion_is_flagged_by_kit_control(tmp_path):
    names = ["s1", "s2"]
    d = make_delivery(tmp_path, names, low_conv="s2")
    rc, out = run_eval(tmp_path, d, write_sheet(tmp_path, names), "--controlProfile", "neb_emseq", "--skipCpg")
    s = json.loads((out / "summary.json").read_text())
    assert rc == 0 and s["verdicts"]["s2"] == "POOR" and s["verdicts"]["s1"] != "POOR"
    assert any(i["rule"] == "ctrl_unmeth_kit" and i["status"] == "FAIL" for i in s["issues"]["s2"])
    inv = pd.read_csv(out / "tables/evidence_inventory.tsv", sep="\t")
    assert (inv[inv["test"] == "cpg_coverage"]["status"] == "MISSING_RUNNABLE").all()


def test_without_control_expectations_controls_are_not_judged(tmp_path):
    names = ["s1", "s2"]
    d = make_delivery(tmp_path, names, low_conv="s2")
    rc, out = run_eval(tmp_path, d, write_sheet(tmp_path, names), "--skipCpg")
    s = json.loads((out / "summary.json").read_text())
    assert not any(i["rule"].startswith("ctrl_") for v in s["issues"].values() for i in v)
    assert any("No control expectations" in f["message"] for f in s["findings"])


def test_unknown_sample_and_bad_profile_stop_the_run(tmp_path):
    d = make_delivery(tmp_path, ["s1"])
    assert run_eval(tmp_path, d, write_sheet(tmp_path, ["zzz"]), "--skipCpg")[0] == 2
    assert run_eval(tmp_path, d, write_sheet(tmp_path, ["s1"]), "--controlProfile", "nope", "--skipCpg")[0] == 2


def test_missing_core_metric_is_inconclusive(tmp_path):
    d = make_delivery(tmp_path, ["s1"], spikes=False)
    t = pd.read_csv(d / "STATS/metadata_summary_table.tsv", sep="\t").drop(columns=["raw_mapping_rate"])
    t.to_csv(d / "STATS/metadata_summary_table.tsv", sep="\t", index=False)
    rc, out = run_eval(tmp_path, d, write_sheet(tmp_path, ["s1"]), "--skipCpg")
    assert json.loads((out / "summary.json").read_text())["verdicts"]["s1"] == "INCONCLUSIVE"


def test_ch_methylation_expected_skips_conversion_proxy(tmp_path):
    d = make_delivery(tmp_path, ["s1"], low_conv="s1", spikes=False)
    sheet = sheet_file(tmp_path, ["s1\tG\temseq\twgs\tyes"], "ID\tGROUP\tPROTOCOL\tSCOPE\tCH_METHYLATION_EXPECTED")
    rc, out = run_eval(tmp_path, d, sheet, "--skipCpg")
    s = json.loads((out / "summary.json").read_text())
    assert not any(i["rule"] == "conversion_noncpg" for i in s["issues"]["s1"])


def test_inverted_polarity_flips_percentages(tmp_path):
    d = make_delivery(tmp_path, ["s1"], spikes=False)
    t = pd.read_csv(d / "STATS/metadata_summary_table.tsv", sep="\t")
    t["methylation_percentage_nonCpG"] = 99.8
    t["methylation_percentage_CpG_nuclear"] = 45.0
    t.to_csv(d / "STATS/metadata_summary_table.tsv", sep="\t", index=False)
    sheet = sheet_file(tmp_path, ["s1\tG\ttaps\twgs\tyes"], "ID\tGROUP\tPROTOCOL\tSCOPE\tINVERTED")
    rc, out = run_eval(tmp_path, d, sheet, "--skipCpg")
    m = pd.read_csv(out / "tables/sample_metrics.tsv", sep="\t", index_col=0)
    assert abs(m.iloc[0]["noncpg_pct"] - 0.2) < 1e-6 and abs(m.iloc[0]["cpg_nuclear_pct"] - 55.0) < 1e-6


def test_mbias_flags_residual_bias_inside_retained_positions(tmp_path):
    d = make_delivery(tmp_path, ["s1"])
    res = M.mbias_metrics(d, "s1")
    assert res["mbias_bounds_known"] and res["mbias_max_dev_pp"] < 1.0  # positions 1-3 (biased) are trimmed by the log bounds
    (d / "STATS/MBias/s1_mbias.log").unlink()
    assert M.mbias_metrics(d, "s1")["mbias_max_dev_pp"] > 5  # without bounds the biased start counts


def test_targeted_scope_uses_target_rules(tmp_path):
    d = make_delivery(tmp_path, ["s1"], spikes=False)
    (d / "STATS/PICARD/s1.picard_collecthsmetrics_raw_metrics").write_text(
        "## METRICS CLASS\tpicard.analysis.directed.HsMetrics\nPCT_SELECTED_BASES\tMEAN_TARGET_COVERAGE\tPCT_TARGET_BASES_20X\n0.8\t12\t0.4\n")
    sheet = sheet_file(tmp_path, ["s1\tG\tbs\ttargeted"])
    rc, out = run_eval(tmp_path, d, sheet, "--skipCpg")
    s = json.loads((out / "summary.json").read_text())
    rules_hit = {i["rule"] for i in s["issues"]["s1"]}
    assert "target_depth" in rules_hit and "depth" not in rules_hit


# ---------------------------------------------------------------- dashboard
def test_upgma_order_groups_similar_samples():
    import mqc_dashboard as DB
    m = np.array([[1, .99, .5, .5], [.99, 1, .5, .5], [.5, .5, 1, .98], [.5, .5, .98, 1]], dtype=float)
    order = DB.upgma_order(m)
    assert sorted(order) == [0, 1, 2, 3]
    assert abs(order.index(0) - order.index(1)) == 1 and abs(order.index(2) - order.index(3)) == 1


def test_dashboard_html_is_self_contained_and_data_valid(tmp_path):
    names = [f"s{i}" for i in range(6)]
    d = make_delivery(tmp_path, names)
    sheet = sheet_file(tmp_path, [f"{n}\tG{i // 2}\t{'emseq' if i % 2 else 'bs'}\twgs" for i, n in enumerate(names)])
    rc, out = run_eval(tmp_path, d, sheet, "--controlProfile", "neb_emseq")
    assert rc == 0
    page = (out / "QC_report.html").read_text()
    assert "window.QCDATA=" in page and "src=\"http" not in page and "href=\"http" not in page.split("<script>")[0]
    blob = page.split("window.QCDATA=", 1)[1].split(";</script>", 1)[0].replace("<\\/", "</")
    data = json.loads(blob)
    assert len(data["samples"]) == 6 and len(data["pairs"]["ids"]) == 6 and len(data["pairs"]["order"]) == 6
    assert {t["id"] for t in data["inventory"]["tests"]} >= {"mbias", "cpg_coverage", "context_conversion"}
    assert all(set(r["lines"]) <= set(data["protocols"]) for r in data["rules"])
    assert all("covY" in s and len(s["covY"]) == 100 for s in data["samples"])


# ---------------------------------------------------------------- targeted TWIST delivery and control libraries
def test_control_library_is_judged_only_on_controls(tmp_path):
    names = ["s1", "ctl"]
    d = make_delivery(tmp_path, names)
    t = pd.read_csv(d / "STATS/metadata_summary_table.tsv", sep="\t")
    t.loc[t["sample"] == "ctl", ["raw_mapping_rate", "sequencing_depth"]] = [0.1, 0.0004]
    t.to_csv(d / "STATS/metadata_summary_table.tsv", sep="\t", index=False)
    sheet = sheet_file(tmp_path, ["s1\tG1\temseq\twgs\tsample", "ctl\tCTL\temseq\twgs\tcontrol_library"], "ID\tGROUP\tPROTOCOL\tSCOPE\tROLE")
    rc, out = run_eval(tmp_path, d, sheet, "--controlProfile", "neb_emseq", "--skipCpg")
    s = json.loads((out / "summary.json").read_text())
    rules_ctl = {i["rule"] for i in s["issues"]["ctl"]}
    assert rc == 0 and not rules_ctl & {"depth", "mapping_rate"} and s["verdicts"]["ctl"] != "POOR"
    assert any(f["scope"] == "control libraries" for f in s["findings"])
    rr = pd.read_csv(out / "tables/rule_results.tsv", sep="\t", keep_default_na=False)
    lib = rr[(rr["sample"] == "ctl") & ~rr["rule"].str.startswith("ctrl_")]
    assert len(lib) > 5 and set(lib["status"]) <= {"INFO", "NA"}  # library rules are shown, never judged
    assert any("not judged" in m for m in lib["message"])


def test_invalid_role_stops_the_run(tmp_path):
    d = make_delivery(tmp_path, ["s1"])
    sheet = sheet_file(tmp_path, ["s1\tG\temseq\twgs\tspikein"], "ID\tGROUP\tPROTOCOL\tSCOPE\tROLE")
    assert run_eval(tmp_path, d, sheet, "--skipCpg")[0] == 2


def test_targeted_delivery_uses_on_target_columns_and_directory(tmp_path):
    d = make_delivery(tmp_path, ["s1", "s2"], spikes=False)
    t = pd.read_csv(d / "STATS/metadata_summary_table.tsv", sep="\t").drop(columns=["methylation_percentage_nonCpG", "methylation_percentage_CpG_nuclear"])
    t["methylation_percentage_nonCpG_onTarget"] = [0.3, 0.4]
    t["methylation_percentage_CpG_onTarget_nuclear"] = [41.0, 42.0]
    t["cpg_coverage_min10x"] = [0.99, 0.6]
    t["on_bait_sequencing_depth"] = [150.0, 120.0]
    t["raw_mapping_rate_onTarget"] = [78.0, 75.0]
    t.to_csv(d / "STATS/metadata_summary_table.tsv", sep="\t", index=False)
    (d / "METHYLATION/Coverage_bdgProc_onTarget").mkdir()
    for f in (d / "METHYLATION/Coverage_bdgProc").glob("*.gz"):
        f.rename(d / "METHYLATION/Coverage_bdgProc_onTarget" / f.name)
    sheet = sheet_file(tmp_path, ["s1\tG\temseq\ttargeted", "s2\tG\temseq\ttargeted"])
    rc, out = run_eval(tmp_path, d, sheet)
    assert rc == 0
    m = pd.read_csv(out / "tables/sample_metrics.tsv", sep="\t", index_col=0)
    assert abs(m.loc["s1", "noncpg_pct"] - 0.3) < 1e-9 and abs(m.loc["s2", "cpg_nuclear_pct"] - 42.0) < 1e-9
    assert m.loc["s1", "target_mean_cov"] == 150.0 and m.loc["s2", "target_cpg_ge10_frac"] == 0.6
    pairs = pd.read_csv(out / "tables/replicate_pairs.tsv", sep="\t")
    assert len(pairs) == 1 and pairs["pearson"].iloc[0] > 0.9
    s = json.loads((out / "summary.json").read_text())
    assert any(i["rule"] == "target_cpg_10x" and i["status"] == "FAIL" for i in s["issues"]["s2"]) and s["verdicts"]["s2"] == "CAUTION"
    assert not any(i["rule"] == "depth" for i in s["issues"]["s2"])


# ---------------------------------------------------------------- CpG baselines
def run_cpg(tmp_path, *extra, protocol="emseq", scope="wgs", names=("s1", "s2")):
    d = make_delivery(tmp_path, list(names), spikes=False)
    sheet = sheet_file(tmp_path, [f"{n}\tG\t{protocol}\t{scope}" for n in names])
    rc, out = run_eval(tmp_path, d, sheet, *extra)
    assert rc == 0
    m = pd.read_csv(out / "tables/sample_metrics.tsv", sep="\t", index_col=0)
    return d, out, m, json.loads((out / "summary.json").read_text())


def test_without_genome_baseline_is_relative_and_rule_is_not_judged(tmp_path):
    _, out, m, s = run_cpg(tmp_path)
    assert not any(i["rule"] == "cpg_ge10" for v in s["issues"].values() for i in v)
    assert any(f["scope"] == "CpG baseline" and "relative" in f["message"] for f in s["findings"])
    rr = pd.read_csv(out / "tables/rule_results.tsv", sep="\t")
    assert set(rr[rr["rule"] == "cpg_ge10"]["status"]) == {"INFO"}


def test_genome_reference_count_is_the_baseline_and_strand_mode_doubles_it(tmp_path):
    _, out, m, s = run_cpg(tmp_path, "--genome", "hg38", "--cpgStrandMode", "merged")
    assert m["cpg_ref_count"].iloc[0] == 29401360 and m["cpg_ge10_frac"].iloc[0] < 0.001
    assert any(i["rule"] == "cpg_ge10" and i["status"] == "FAIL" for i in s["issues"]["s1"])  # 6k CpGs of 29M is a failed baseline
    import shutil
    shutil.rmtree(tmp_path / "out")
    (tmp_path / "delivery").rename(tmp_path / "delivery_old")
    shutil.rmtree(tmp_path / "delivery_old")
    _, out2, m2, _ = run_cpg(tmp_path, "--genome", "mm39", "--cpgStrandMode", "both")
    assert m2["cpg_ref_count"].iloc[0] == 2 * 21889219


def test_user_count_overrides_and_custom_targeted_falls_back(tmp_path):
    _, out, m, s = run_cpg(tmp_path, "--refCpgCount", "12000", scope="targeted")
    assert m["cpg_ref_count"].iloc[0] == 12000 and abs(m["cpg_ge1_frac"].iloc[0] - 0.5) < 0.01
    import shutil
    shutil.rmtree(tmp_path / "out"); shutil.rmtree(tmp_path / "delivery")
    _, out2, m2, s2 = run_cpg(tmp_path, scope="targeted")
    assert any("custom or unknown panel" in f["message"] for f in s2["findings"] if f["scope"] == "CpG baseline")


def test_targeted_uses_delivered_panel_count(tmp_path):
    d = make_delivery(tmp_path, ["s1", "s2"], spikes=False)
    t = pd.read_csv(d / "STATS/metadata_summary_table.tsv", sep="\t")
    t["on_target_cpg_reference_count"] = 8000
    t.to_csv(d / "STATS/metadata_summary_table.tsv", sep="\t", index=False)
    sheet = sheet_file(tmp_path, ["s1\tG\temseq\ttargeted", "s2\tG\temseq\ttargeted"])
    rc, out = run_eval(tmp_path, d, sheet)
    m = pd.read_csv(out / "tables/sample_metrics.tsv", sep="\t", index_col=0)
    assert rc == 0 and (m["cpg_ref_count"] == 8000).all()


def test_reference_detection_helpers(tmp_path):
    import mqc_reference as R
    (tmp_path / "additionalFiles").mkdir()
    (tmp_path / "additionalFiles/target.chrom.sizes").write_text("chr1\t195154279\nchr2\t182113224\n")
    assert R.detect_genome(tmp_path)[0] == "mm39"
    tbl = tmp_path / "t.tsv"
    tbl.write_text("chr1\t10\t12\t50\t1\t1\n" * 50)
    assert R.strand_mode(tbl) == "merged"
    tbl.write_text("chr1\t10\t11\t50\t1\t1\n" * 50)
    assert R.strand_mode(tbl) == "both"
    c = R.load_counts(Path(__file__).resolve().parent.parent / "assets")
    assert c["genomes"]["hg38"]["nuclear_cpg_sites"] == 29401360 and abs(c["panels"]["twistbfx_emseq_hg38"]["cpg_sites"] - c["panels"]["twistbfx_emseq_hg38"]["computed_from_bed"]) < 5000


def test_control_library_is_left_out_of_cpg_cohort(tmp_path):
    names = ["s1", "s2", "ctl"]
    d = make_delivery(tmp_path, names, spikes=False)
    sheet = sheet_file(tmp_path, ["s1\tG\temseq\twgs\tsample", "s2\tG\temseq\twgs\tsample", "ctl\tC\temseq\twgs\tcontrol_library"], "ID\tGROUP\tPROTOCOL\tSCOPE\tROLE")
    rc, out = run_eval(tmp_path, d, sheet, "--genome", "hg19")
    page = (out / "QC_report.html").read_text()
    blob = json.loads(page.split("window.QCDATA=", 1)[1].split(";</script>", 1)[0].replace("<\\/", "</"))
    by = {x["id"]: x for x in blob["samples"]}
    assert rc == 0 and "covY" not in by["ctl"] and "mbias" not in by["ctl"] and "covY" in by["s1"] and len(blob["pairs"]["ids"]) == 2


def test_every_judged_rule_has_fixed_axis_and_known_refs():
    rules = load_rules(RULES)
    ref_ids = {r["id"] for r in rules["references"]}
    for r in rules["rules"]:
        lines = [r.get(k) for k in ("warn", "fail", "warnLow", "warnHigh")]
        for ov in r.get("protocolOverrides", {}).values():
            lines += [ov.get("warn"), ov.get("fail")]
        lines = [x for x in lines if x is not None]
        if lines:
            lo, hi = r["axis"]
            assert lo < hi and all(lo <= x <= hi for x in lines), r["id"]
        assert set(r.get("refs", [])) <= ref_ids, r["id"]


def test_shared_dashboard_core_matches_manifest():
    import hashlib
    root = Path(__file__).resolve().parent.parent
    manifest = json.loads((root / "assets" / "core_manifest.json").read_text())
    for rel, digest in manifest["files"].items():
        assert hashlib.sha256((root / rel).read_bytes()).hexdigest() == digest, rel + " differs from the shared core manifest"
