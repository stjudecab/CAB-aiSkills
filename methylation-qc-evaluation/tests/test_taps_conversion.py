#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: test_taps_conversion.py
# Description:
# Tests of the TAPS / 5-base conversion logic (non-CpG background vs methylated-control conversion).
#########################################################################
"""TAPS and Illumina 5-base convert modified cytosines, so their non-CpG level is a false-positive background and
conversion is judged only on a CpG-methylated control. Inputs are the synthetic delivery of scripts/test_mqc.py.
Run: python -m pytest tests -q
"""

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from test_mqc import make_delivery, run_eval, write_sheet  # noqa: E402


def results(out: Path) -> pd.DataFrame:
    return pd.read_csv(out / "tables/rule_results.tsv", sep="\t", keep_default_na=False)  # status "NA" stays a string


def inventory(out: Path) -> pd.Series:
    return pd.read_csv(out / "tables/evidence_inventory.tsv", sep="\t").set_index(["test", "sample"])["status"]


@pytest.mark.parametrize("protocol", ["taps", "5base"])
def test_without_methylated_control_conversion_is_unverified_and_verdict_capped(tmp_path, protocol):
    names = ["s1", "s2"]
    d = make_delivery(tmp_path, names)
    rc, out = run_eval(tmp_path, d, write_sheet(tmp_path, names, protocol), "--skipCpg")
    s = json.loads((out / "summary.json").read_text())
    r = results(out)
    assert rc == 0
    assert "conversion_noncpg" not in set(r["rule"]) and (r.loc[r["rule"] == "background_noncpg", "status"] == "PASS").all()
    meth = r[r["rule"] == "ctrl_meth"]
    assert len(meth) == 2 and (meth["status"] == "NA").all() and meth["message"].str.contains("unverified").all()
    assert set(s["verdicts"].values()) <= {"ACCEPTABLE", "CAUTION"} and "GOOD" not in s["verdicts"].values()
    assert inventory(out)[("modc_conversion", "s1")] == "MISSING_NEEDS_INPUT"
    conv = " ".join(f["message"] for f in s["findings"] if f["scope"] == "conversion")
    assert "false-positive background" in conv and "capped at ACCEPTABLE" in conv
    assert "rests on the non-CpG measurement" not in conv


def test_same_delivery_as_emseq_is_not_capped(tmp_path):
    names = ["s1", "s2"]
    d = make_delivery(tmp_path, names)
    rc_e, out_e = run_eval(tmp_path / "e", d, write_sheet(tmp_path, names, "emseq"), "--skipCpg")
    rc_t, out_t = run_eval(tmp_path / "t", d, write_sheet(tmp_path, names, "taps"), "--skipCpg")
    ve = json.loads((out_e / "summary.json").read_text())["verdicts"]
    vt = json.loads((out_t / "summary.json").read_text())["verdicts"]
    assert rc_e == rc_t == 0
    assert ve == {"s1": "GOOD", "s2": "GOOD"} and vt == {"s1": "ACCEPTABLE", "s2": "ACCEPTABLE"}
    assert inventory(out_e)[("modc_conversion", "s1")] == "NOT_APPLICABLE"
    assert "conversion_noncpg" in set(results(out_e)["rule"]) and "background_noncpg" not in set(results(out_e)["rule"])


def test_judged_methylated_control_verifies_taps_conversion(tmp_path):
    names = ["s1", "s2"]
    d = make_delivery(tmp_path, names)
    rc, out = run_eval(tmp_path, d, write_sheet(tmp_path, names, "taps"), "--skipCpg", "--controlProfile", "neb_emseq")
    s = json.loads((out / "summary.json").read_text())
    r = results(out)
    assert rc == 0 and (r.loc[r["rule"] == "ctrl_meth", "status"] == "PASS").all()
    assert s["verdicts"] == {"s1": "GOOD", "s2": "GOOD"}
    assert inventory(out)[("modc_conversion", "s2")] == "AVAILABLE"
    assert not any("capped" in f["message"] for f in s["findings"])


def test_high_taps_background_fails_as_background_not_conversion(tmp_path):
    names = ["s1", "s2"]
    d = make_delivery(tmp_path, names, low_conv="s2", spikes=False)  # s2: 6% non-CpG calls
    rc, out = run_eval(tmp_path, d, write_sheet(tmp_path, names, "taps"), "--skipCpg")
    s = json.loads((out / "summary.json").read_text())
    bad = [i for i in s["issues"]["s2"] if i["rule"] == "background_noncpg"]
    assert rc == 0 and s["verdicts"]["s2"] == "POOR"
    assert bad and bad[0]["status"] == "FAIL" and "false-positive" in bad[0]["message"] and "conversion," not in bad[0]["message"]
