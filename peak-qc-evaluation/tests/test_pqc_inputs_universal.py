#!/usr/bin/env python3
#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: test_pqc_inputs_universal.py
# Description:
# Tests of the universal input routes: CAB auto-detection, manifest, MultiQC metrics, discovery, missing metrics.
# Part of the CAB-aiSkills peak-qc-evaluation skill.
#########################################################################

"""Tests of the universal input routes: CAB auto-detection, manifest, MultiQC metrics, discovery, missing metrics.

Run from the skill directory: ``python -m pytest tests -q`` (or ``python -m unittest discover -s tests``). The fixtures under
``tests/fixtures/`` are synthetic (``tests/fixtures/make_fixtures.py``).
"""

from __future__ import annotations

import gzip
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

os.environ.setdefault("PEAK_QC_EVALUATION_SKIP_ENV_BOOTSTRAP", "1")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import pqc_common as pc  # noqa: E402
import pqc_evaluate as pe  # noqa: E402
import pqc_inputs as pi  # noqa: E402
import pqc_peaks as pk  # noqa: E402

FIX = HERE / "fixtures"
NFCORE = FIX / "nfcore_chipseq_like"
CUTRUN = FIX / "handmade_cutrun"


def ingest(**kw):
    """Call pqc_inputs.ingest with keyword defaults."""
    args = dict(results_dir=None, protocol=None, metrics_table=None, peaks_dir=None, bigwig_dir=None, coverage_set="auto",
                sample_sheet=None, targets_path=None, bigwig_suffix=None, lab_id_map=None, manifest=None)
    args.update(kw)
    return pi.ingest(**args)


class CabLayoutStillDetectedTests(unittest.TestCase):
    def test_universal_wrapper_report_is_auto_detected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for sub in ("Stats", "Peaks", "Coverage"):
                (root / sub).mkdir()
            (root / "X.STDrep.ChIP-Seq.html").write_text("<html></html>")
            (root / "Stats" / "S1_H3K4me3.StatsAll.dat").write_text(
                "Sample\tReads\tMapped\tNonDupMapped\tMpd%\tDup%\tFinalRead\tFragmentSize\tQtag\tRSC\n"
                "S1_H3K4me3\t40000000\t39000000\t34000000\t97.5%\t12%\t30000000\t190\t2\t1.4\n")
            (root / "Peaks" / "S1_H3K4me3.macs2.filter.narrowPeak").write_text("chr1\t10\t90\tp\t5\t.\t1\t5\t3\t40\n")
            (root / "Peaks" / "S1_H3K4me3_peaks.narrowPeak").write_text("chr1\t10\t90\tp\t5\t.\t1\t5\t3\t40\n")  # not CAB-named
            lay = pi.detect_layout(root)
            self.assertEqual(lay["layout"], "universal_wrapper")
            self.assertEqual(lay["protocol"], "chip")
            df, rep = ingest(results_dir=root)
            self.assertEqual(rep["input_route"], "cab_standard_report")
            self.assertEqual(df.iloc[0]["peaks_primary"], 1)
            self.assertIn("control-paired HiQ", df.iloc[0]["peak_context"])  # CAB semantics unchanged
            self.assertTrue(any(r["canonical"] == "mapping_pct" for r in rep["column_mapping"]))

    def test_peakqc_delivery_is_auto_detected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "Stats").mkdir()
            (root / "Stats" / "summary_statistics.tsv").write_text(
                "sampleName\tantigen\tReads\tMapped\tNonDupMapped\tMpd%\tDup%\tFinalFragment\tQtag\tRSC\n"
                "sampleA\tCTCF\t30000000\t29000000\t26000000\t96.7\t10.5\t25000000\t2\t1.5\n")
            df, rep = ingest(results_dir=root)
            self.assertEqual(rep["layout"]["layout"], "peakqc")
            self.assertEqual(rep["input_route"], "cab_peakqc")


class MultiqcMappingTests(unittest.TestCase):
    def test_multiqc_headers_map_by_metric_part(self):
        cols = ["Sample", "FastQC_mqc-generalstats-fastqc-total_sequences", "Samtools_mqc-generalstats-samtools-mapped_passed",
                "Picard_mqc-generalstats-picard-PERCENT_DUPLICATION", "phantompeakqualtools_mqc-generalstats-phantompeakqualtools-NSC",
                "phantompeakqualtools_mqc-generalstats-phantompeakqualtools-RSC",
                "phantompeakqualtools_mqc-generalstats-phantompeakqualtools-Estimated_Fragment_Length_bp", "samtools-flagstat_total"]
        cmap = pi.map_columns(cols)
        self.assertEqual(cmap["sample"], "Sample")
        self.assertEqual(cmap["mapped_reads"], cols[2])
        self.assertEqual(cmap["dup_pct"], cols[3])
        self.assertEqual(cmap["nsc"], cols[4])
        self.assertEqual(cmap["rsc"], cols[5])
        self.assertEqual(cmap["frag_len"], cols[6])
        self.assertEqual(cmap["total_reads"], cols[7])  # flagstat_total outranks FastQC total_sequences
        self.assertTrue(pc.is_multiqc_table(cols))

    def test_generic_synonyms_and_unit_conversions(self):
        raw = pi.read_table(CUTRUN / "metrics.csv")
        df, warns = pi.canonicalise(raw, "cutrun", "metrics.csv")
        r = df.set_index("sample").loc["H3K27me3_rep1"]
        self.assertAlmostEqual(r["mapping_pct"], 96.1)
        self.assertAlmostEqual(r["dup_pct"], 12.0)             # 'Duplication Fraction' 0.12 -> percent
        self.assertEqual(r["usable_fragments"], 7_600_000)     # 'Usable Reads'
        self.assertAlmostEqual(float(r["tbl_frip_generic"]), 0.385)  # 'FRiP (%)' 38.5 -> fraction
        self.assertTrue(any("FRiP in percent" in w for w in warns))
        self.assertTrue(any("fraction" in w for w in warns))

    def test_frip_above_100_is_rejected(self):
        raw = pd.DataFrame({"sample": ["a"], "frip": ["150"]})
        with self.assertRaises(ValueError):
            pi.canonicalise(raw, "chip", "t")


class ManifestRouteTests(unittest.TestCase):
    def test_manifest_with_auto_found_multiqc(self):
        df, rep = ingest(results_dir=NFCORE, manifest=NFCORE / "manifest.tsv")
        self.assertEqual(rep["input_route"], "manifest")
        self.assertTrue(rep["manifest"]["metadata_complete"])
        self.assertEqual(rep["protocol"], "chip")  # from the manifest 'assay' column (ChIP-seq)
        d = df.set_index("sample")
        self.assertEqual(sorted(d.index), ["WT_CTCF_REP1", "WT_CTCF_REP2", "WT_CTCF_REP3", "WT_INPUT_REP1"])
        self.assertEqual(d.loc["WT_CTCF_REP1", "target"], "CTCF")
        self.assertEqual(d.loc["WT_CTCF_REP1", "control_sample"], "WT_INPUT_REP1")
        self.assertTrue(bool(d.loc["WT_INPUT_REP1", "is_control"]))
        self.assertEqual(d.loc["WT_CTCF_REP1", "usable_fragments"], 26_000_000)    # manifest metric column
        self.assertAlmostEqual(d.loc["WT_CTCF_REP1", "dup_pct"], 8.1)              # Picard fraction from MultiQC
        self.assertAlmostEqual(d.loc["WT_CTCF_REP1", "mapping_pct"], 100 * 30_100_000 / 31_000_000)  # derived
        self.assertAlmostEqual(d.loc["WT_CTCF_REP1", "frip"], 0.061)
        self.assertEqual(d.loc["WT_CTCF_REP1", "peak_type"], "narrow")
        self.assertIn("control-paired", d.loc["WT_CTCF_REP1", "peak_context"])
        self.assertTrue(d.loc["WT_CTCF_REP1", "bigwig"].endswith("WT_CTCF_REP1.bigWig"))
        self.assertNotIn("summits", d.loc["WT_CTCF_REP1", "peak_files"])
        self.assertEqual(rep["samples_without_peak_files"], [])  # an input without peaks is not an integrity problem here
        self.assertIn("WT_CTCF_REP1", rep["metric_merge"]["metric_rows_merged"])
        self.assertIn("NRF", rep["metrics_missing"]["all_samples"])

    def test_manifest_evaluation_skips_review_gate_and_logs(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "run"
            code = pe.main(["--resultsDir", str(NFCORE), "--manifest", str(NFCORE / "manifest.tsv"), "--outDir", str(out),
                            "--skipSignal", "--noChipr", "--threads", "1"])
            self.assertEqual(code, 0)
            params = json.loads((out / "run_parameters.json").read_text())
            self.assertEqual(params["metadata_source"], "manifest (declared target and condition)")
            self.assertEqual(params["input_route"], "manifest")
            self.assertTrue((out / "inputs" / "column_mapping.tsv").is_file())
            log = (out / "logs" / "pqc_evaluate.log").read_text()
            self.assertIn("input route: manifest", log)
            self.assertIn("Column mapping:", log)
            self.assertTrue((out / "report" / "report.html").is_file())

    def test_incomplete_manifest_still_stops_for_review(self):
        with tempfile.TemporaryDirectory() as d:
            m = Path(d) / "m.tsv"
            peaks = NFCORE / "bwa/merged_library/macs2/narrow_peak"
            m.write_text("sample\tpeaks\n" + "".join(f"WT_CTCF_REP{i}\t{peaks}/WT_CTCF_REP{i}_peaks.narrowPeak\n" for i in (1, 2)))
            code = pe.main(["--manifest", str(m), "--outDir", str(Path(d) / "run"), "--protocol", "chip", "--skipSignal", "--noChipr"])
            self.assertEqual(code, pe.EXIT_REVIEW)


class MalformedManifestTests(unittest.TestCase):
    def write(self, d: Path, text: str) -> Path:
        p = d / "manifest.tsv"
        p.write_text(text)
        return p

    def assert_invalid(self, text: str, needle: str):
        with tempfile.TemporaryDirectory() as d:
            p = self.write(Path(d), text)
            with self.assertRaises(ValueError) as ctx:
                pi.read_manifest(p)
            self.assertIn(needle, str(ctx.exception))

    def test_missing_sample_column(self):
        self.assert_invalid("name_of_lib\ttarget\nA\tCTCF\n", "needs a 'sample' column")

    def test_duplicate_samples(self):
        self.assert_invalid("sample\ttarget\nA\tCTCF\nA\tCTCF\n", "more than once")

    def test_missing_file(self):
        self.assert_invalid("sample\tpeaks\nA\tno/such/file.narrowPeak\n", "does not exist")

    def test_unknown_control(self):
        self.assert_invalid("sample\tcontrol\nA\tInputX\n", "is not a sample of the manifest")

    def test_mixed_assays(self):
        self.assert_invalid("sample\tassay\nA\tChIP-seq\nB\tATAC-seq\n", "mixes assays")

    def test_bad_assay_and_peak_type(self):
        self.assert_invalid("sample\tassay\nA\tRNA-seq\n", "Unrecognised assay")
        self.assert_invalid("sample\tpeak_type\nA\tgapped\n", "not narrow or broad")

    def test_cli_returns_2_with_actionable_message(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.write(Path(d), "sample\tpeaks\nA\tmissing.bed\n")
            self.assertEqual(pi.main(["--manifest", str(p), "--outDir", str(Path(d) / "out"), "--protocol", "chip"]), 2)
            self.assertIn("does not exist", (Path(d) / "out" / "logs" / "pqc_inputs.log").read_text())


class MetricsTableAndDiscoveryTests(unittest.TestCase):
    def test_metrics_table_route_with_seacr_peaks(self):
        df, rep = ingest(metrics_table=CUTRUN / "metrics.csv", peaks_dir=CUTRUN / "seacr", protocol="cutrun")
        self.assertEqual(rep["input_route"], "metrics_table")
        d = df.set_index("sample")
        self.assertIn("stringent", d.loc["H3K27me3_rep1", "peak_files"])   # stringent preferred over relaxed
        self.assertNotIn("relaxed", d.loc["H3K27me3_rep1", "peak_files"])
        self.assertEqual(d.loc["H3K27me3_rep1", "peak_type"], "broad")    # broad target -> SEACR typed broad
        self.assertIn("SEACR", d.loc["H3K27me3_rep1", "peak_context"])
        self.assertEqual(d.loc["IgG_rep1", "target_class"], "control")
        self.assertTrue(any("SEACR peaks" in w for w in rep["warnings"]))

    def test_discovery_route_without_manifest(self):
        df, rep = ingest(results_dir=NFCORE, protocol="chip")  # no assay information in a bare directory: --protocol is required
        self.assertEqual(rep["input_route"], "discovery")
        self.assertIn("multiqc_general_stats.txt", rep["metrics_source"])
        self.assertTrue(any("MultiQC general-statistics export" in w for w in rep["warnings"]))
        self.assertTrue(any("nf-core" in h for h in rep["layout"]["hints"]))
        d = df.set_index("sample")
        self.assertTrue(d.loc["WT_CTCF_REP1", "bigwig"].endswith("WT_CTCF_REP1.bigWig"))
        self.assertGreater(d.loc["WT_CTCF_REP1", "peaks_primary"], 0)  # MACS _peaks.narrowPeak found by name, summits ignored

    def test_unknown_directory_without_metrics_fails_fast(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "x_peaks.narrowPeak").write_text("chr1\t1\t10\n")
            with self.assertRaises(ValueError) as ctx:
                ingest(results_dir=Path(d), protocol="chip")
            self.assertIn("--scanDir", str(ctx.exception))

    def test_scan_directory_drafts_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            code = pi.main(["--scanDir", str(NFCORE), "--outDir", str(Path(d) / "prepared")])
            self.assertEqual(code, 0)
            draft = pd.read_csv(Path(d) / "prepared" / "manifest.draft.tsv", sep="\t", keep_default_na=False)
            self.assertEqual(sorted(draft["sample"]), ["WT_CTCF_REP1", "WT_CTCF_REP2", "WT_CTCF_REP3", "WT_INPUT_REP1"])
            rep1 = draft.set_index("sample").loc["WT_CTCF_REP1"]
            self.assertTrue(rep1["peaks"].endswith("WT_CTCF_REP1_peaks.narrowPeak"))
            self.assertTrue(rep1["bigwig"].endswith("WT_CTCF_REP1.bigWig"))
            disc = json.loads((Path(d) / "prepared" / "discovery.json").read_text())
            self.assertTrue(any(c["path"].endswith("multiqc_general_stats.txt") for c in disc["metrics_table_candidates"]))


class MissingMetricTests(unittest.TestCase):
    def test_missing_metrics_give_inconclusive_never_good(self):
        with tempfile.TemporaryDirectory() as d:
            peaks = NFCORE / "bwa/merged_library/macs2/narrow_peak"
            m = Path(d) / "manifest.tsv"
            m.write_text("sample\tcondition\ttarget\tassay\tpeaks\n"
                         + "".join(f"WT_CTCF_REP{i}\tWT\tCTCF\tchip\t{peaks}/WT_CTCF_REP{i}_peaks.narrowPeak\n" for i in (1, 2, 3)))
            df, rep = ingest(manifest=m)
            core = " ".join(rep["metrics_missing"]["core_missing"])
            for word in ("usable fragments", "alignment rate", "duplication"):
                self.assertIn(word, core)
            self.assertTrue(any("never assumed to pass" in w for w in rep["warnings"]))
            out = Path(d) / "run"
            self.assertEqual(pe.main(["--manifest", str(m), "--outDir", str(out), "--skipSignal", "--noChipr"]), 0)
            verdicts = pd.read_csv(out / "assessment" / "verdicts.tsv", sep="\t")
            self.assertNotIn("GOOD", set(verdicts["verdict"]))
            self.assertNotIn("ACCEPTABLE", set(verdicts["verdict"]))
            self.assertTrue((verdicts["verdict"].isin(["INCONCLUSIVE", "CAUTION", "POOR"])).all())


class GzipPeakTests(unittest.TestCase):
    def test_gzip_narrowpeak_is_counted_and_read(self):
        with tempfile.TemporaryDirectory() as d:
            src = NFCORE / "bwa/merged_library/macs2/narrow_peak/WT_CTCF_REP1_peaks.narrowPeak"
            gz = Path(d) / "WT_CTCF_REP1.narrowPeak.gz"
            with open(src, "rb") as fin, gzip.open(gz, "wb") as fout:
                shutil.copyfileobj(fin, fout)
            n = pi.count_peaks(src)
            self.assertEqual(pi.count_peaks(gz), n)
            peaks = pk.read_peaks(gz)
            self.assertEqual(len(peaks), n)
            self.assertTrue(peaks["score"].notna().all())  # narrowPeak score column detected through '.gz'


if __name__ == "__main__":
    unittest.main()
