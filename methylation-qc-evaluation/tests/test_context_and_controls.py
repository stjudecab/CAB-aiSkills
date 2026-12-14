#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: test_context_and_controls.py
# Description:
# Tests of the CHG/CHH derivation from bedGraphs and of the control-outlier finding.
#########################################################################
"""Tests of CHG/CHH methylation derived from per-context bedGraphs and of the within-run control-outlier finding.

All inputs are synthetic (the TwistBFX-style delivery of scripts/test_mqc.py plus small CHG/CHH bedGraphs written here).
Run: python -m pytest tests -q
"""

import gzip
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mqc  # noqa: E402
import mqc_generic as G  # noqa: E402
from test_mqc import make_delivery, write_sheet  # noqa: E402  (synthetic TwistBFX delivery of the original tests)

RULES = Path(__file__).resolve().parent.parent / "assets" / "rules.json"


def write_context(path: Path, meth: int, unmeth: int, n: int = 200, extra: bool = True, track: bool = True) -> None:
    """Write a MethylDackel-style CHG/CHH bedGraph: n nuclear rows with meth/unmeth calls, plus chrM and a spike contig."""
    with gzip.open(path, "wt") as fh:
        if track:
            fh.write('track type="bedGraph" description="CHG"\n')
        for i in range(n):
            fh.write(f"chr1\t{10 * i}\t{10 * i + 1}\t0\t{meth}\t{unmeth}\n")
        if extra:  # left out of the sums
            fh.write("chrM\t5\t6\t100\t1000\t0\n")
            fh.write("spike_lambda_NC_001416.1\t5\t6\t100\t5000\t0\n")


def add_context_files(d: Path, samples: list[str], chg=(1, 199), chh=(1, 399)) -> None:
    (d / "METHYLATION/Coverage_bdg").mkdir(parents=True, exist_ok=True)
    for s in samples:
        write_context(d / f"METHYLATION/Coverage_bdg/{s}_CHG.bedGraph.gz", *chg)
        write_context(d / f"METHYLATION/Coverage_bdg/{s}_CHH.bedGraph.gz", *chh)


def evaluate(tmp: Path, d: Path, sheet: Path, *extra) -> tuple[int, Path]:
    out = tmp / "out"
    return mqc.main(["evaluate", "--deliveryDir", str(d), "--sampleSheet", str(sheet), "--rules", str(RULES), "--outDir", str(out), "--skipCpg", *extra]), out


def table(out: Path, name: str) -> pd.DataFrame:
    return pd.read_csv(out / f"tables/{name}.tsv", sep="\t")


def test_context_counts_sum_nuclear_calls_and_skip_controls(tmp_path):
    p = tmp_path / "x_CHG.bedGraph.gz"
    write_context(p, 1, 99, n=10)
    c = G.context_counts(p)
    assert (c["meth"], c["unmeth"], c["rows"]) == (10, 990, 12)
    assert c["excluded_calls"] == 6000 and abs(c["pct"] - 1.0) < 1e-9
    assert G.context_counts(p, inverted=True)["pct"] == 99.0
    assert G.context_counts(p, chroms={"chr2"})["meth"] == 0  # subset without rows: no calls, pct NaN
    write_context(p, 1, 99, n=10, track=False, extra=False)
    assert G.context_counts(p)["rows"] == 10


def test_refseq_named_chromosomes_are_kept(tmp_path):
    p = tmp_path / "x_CHH.bedGraph.gz"
    with gzip.open(p, "wt") as fh:
        fh.write("NC_000001.11\t1\t2\t0\t2\t98\n")
    assert G.context_counts(p)["meth"] == 2


def test_chg_chh_are_derived_and_inventory_says_derived(tmp_path, capfd):
    names = ["s1", "s2"]
    d = make_delivery(tmp_path, names)
    add_context_files(d, names)
    rc, out = evaluate(tmp_path, d, write_sheet(tmp_path, names), "--threads", "2")
    assert rc == 0
    m = table(out, "sample_metrics").set_index("ID")
    assert abs(m.loc["s1", "chg_pct"] - 0.5) < 1e-9 and abs(m.loc["s1", "chh_pct"] - 0.25) < 1e-9
    assert m.loc["s1", "noncpg_pct"] == 0.2  # the delivered non-CpG value is kept
    inv = table(out, "evidence_inventory")
    assert (inv[inv["test"] == "context_conversion"]["status"] == "DERIVED").all()
    src = table(out, "input_sources")
    assert src["source"].str.startswith("derived:").sum() == 4
    assert (out / "derived/context_cache.json").exists()
    capfd.readouterr()
    rc, _ = evaluate(tmp_path, d, write_sheet(tmp_path, names))
    assert rc == 0 and "derived CHG/CHH statistics reused from cache" in capfd.readouterr().err


def test_context_off_lists_the_gap(tmp_path):
    names = ["s1", "s2"]
    d = make_delivery(tmp_path, names)
    add_context_files(d, names)
    rc, out = evaluate(tmp_path, d, write_sheet(tmp_path, names), "--contextConversion", "off")
    inv = table(out, "evidence_inventory")
    sel = inv[inv["test"] == "context_conversion"]
    assert rc == 0 and (sel["status"] == "MISSING_RUNNABLE").all() and sel["fill"].str.contains("contextConversion").all()
    assert table(out, "sample_metrics")["chg_pct"].isna().all()


def test_missing_noncpg_is_filled_from_the_bedgraphs_and_judged(tmp_path):
    names = ["s1", "s2"]
    d = make_delivery(tmp_path, names)
    st = d / "STATS/metadata_summary_table.tsv"
    pd.read_csv(st, sep="\t").drop(columns=["methylation_percentage_nonCpG"]).to_csv(st, sep="\t", index=False)
    add_context_files(d, names, chg=(10, 90), chh=(10, 90))  # 10% non-CpG: a conversion failure
    rc, out = evaluate(tmp_path, d, write_sheet(tmp_path, names))
    s = json.loads((out / "summary.json").read_text())
    m = table(out, "sample_metrics").set_index("ID")
    assert rc == 0 and abs(m.loc["s1", "noncpg_pct"] - 10.0) < 1e-9
    assert s["verdicts"]["s1"] == "POOR"
    assert any(i["rule"] == "conversion_noncpg" and i["status"] == "FAIL" for i in s["issues"]["s1"])


def test_unreadable_bedgraph_is_derived_failed_and_run_goes_on(tmp_path):
    names = ["s1", "s2"]
    d = make_delivery(tmp_path, names)
    add_context_files(d, names)
    (d / "METHYLATION/Coverage_bdg/s2_CHH.bedGraph.gz").write_bytes(b"\x1f\x8bnot a gzip stream")
    rc, out = evaluate(tmp_path, d, write_sheet(tmp_path, names))
    inv = table(out, "evidence_inventory").set_index(["test", "sample"])["status"]
    assert rc == 0 and inv[("context_conversion", "s1")] == "DERIVED" and inv[("context_conversion", "s2")] == "DERIVED_FAILED"
    s = json.loads((out / "summary.json").read_text())
    assert any("could not be read" in f["message"] for f in s["findings"])


def test_control_outlier_is_reported_without_expectations_and_changes_no_verdict(tmp_path):
    names = ["s1", "s2", "s3", "s4"]
    d = make_delivery(tmp_path, names)
    sp = d / "STATS/spikeIn_control_metrics.tsv"
    t = pd.read_csv(sp, sep="\t")
    t.loc[(t["sample"] == "s3") & (t["contig"] == "spike_lambda"), "observed_methylation_percentage"] = 90.0
    t.to_csv(sp, sep="\t", index=False)
    rc, out = evaluate(tmp_path, d, write_sheet(tmp_path, names))
    s = json.loads((out / "summary.json").read_text())
    msgs = [f["message"] for f in s["findings"] if f["scope"] == "controls"]
    assert rc == 0 and any("spike_lambda in s3 reads 90.0%" in m for m in msgs)
    assert not any("pUC19" in m for m in msgs)
    t.loc[(t["sample"] == "s3") & (t["contig"] == "spike_lambda"), "observed_methylation_percentage"] = 0.3
    t.to_csv(sp, sep="\t", index=False)
    rc, out2 = evaluate(tmp_path / "b", d, write_sheet(tmp_path, names))
    s2 = json.loads((out2 / "summary.json").read_text())
    assert s2["verdicts"] == s["verdicts"]
    assert not any("outlier" in f["message"] for f in s2["findings"])
