#########################################################################
# Copyright (c) 2026-~ Wojciech Rosikiewicz && St Jude
#
# This source code is released for free distribution under the terms of the
# CreativeCommons BY-NC-SA 4.0 International License
#
#*Author:       Wojciech Rosikiewicz < rosikiewicz [at] gmail DOT com >
# File Name: test_nfm_build.py
# Description:
# Unit tests for the nf-metro-workflow-diagram helper scripts.
# Part of the CAB-aiSkills `nf-metro-workflow-diagram` skill; copied unchanged into redraw kits.
#########################################################################
"""Unit tests for nfm_build.py (stdlib only). Run from the skill root:
    python -m unittest discover -s scripts -p "test_*.py" -v
"""
import copy
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent  # <skill>/scripts
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import nfm_build as build  # noqa: E402

SPEC_PATH = ROOT / "assets" / "example-diffpeak-spec.json"
PLACEMENT_PATH = ROOT / "assets" / "example-diffpeak-placement.json"
EXPECTED_MMD = ROOT / "assets" / "example-diffpeak-map.mmd"
PEAKQC_SPEC = ROOT / "assets" / "example-peakqc-spec.json"
PEAKQC_PLACEMENT = ROOT / "assets" / "example-peakqc-placement.json"
PEAKQC_MMD = ROOT / "assets" / "example-peakqc-map.mmd"


def loadExample():
    return json.loads(SPEC_PATH.read_text(encoding="utf-8"))


class SpecValidation(unittest.TestCase):
    def test_example_spec_is_valid(self):
        errors, _ = build.validateSpec(loadExample())
        self.assertEqual(errors, [])

    def test_island_section_is_an_error(self):
        spec = loadExample()
        # drop every cross edge that touches the peaks section: it must be flagged as an island
        owner = build.stationIndex(spec)
        spec["crossEdges"] = [e for e in spec["crossEdges"] if "s_peaks" not in (owner[e[0]], owner[e[2]])]
        errors, _ = build.validateSpec(spec)
        self.assertTrue(any("island" in e and "s_peaks" in e for e in errors), errors)

    def test_undeclared_line_is_an_error(self):
        spec = loadExample()
        spec["crossEdges"][0][1] = "nonexistent"
        errors, _ = build.validateSpec(spec)
        self.assertTrue(any("undeclared line 'nonexistent'" in e for e in errors), errors)

    def test_duplicate_station_is_an_error(self):
        spec = loadExample()
        spec["sections"][1]["stations"].append(copy.deepcopy(spec["sections"][0]["stations"][0]))
        errors, _ = build.validateSpec(spec)
        self.assertTrue(any("declared twice" in e for e in errors), errors)

    def test_label_with_brackets_is_an_error(self):
        spec = loadExample()
        spec["sections"][0]["stations"][0]["label"] = "Parse [config]"
        errors, _ = build.validateSpec(spec)
        self.assertTrue(any("label contains" in e for e in errors), errors)

    def test_cross_edge_inside_one_section_is_an_error(self):
        spec = loadExample()
        a, b = spec["sections"][0]["stations"][0]["id"], spec["sections"][0]["stations"][1]["id"]
        spec["crossEdges"].append([a, "core", b])
        errors, _ = build.validateSpec(spec)
        self.assertTrue(any("stays inside section" in e for e in errors), errors)


class Hints(unittest.TestCase):
    def test_lr_hints_follow_relative_cells(self):
        spec = loadExample()
        cells = {k: tuple(v) for k, v in json.loads(PLACEMENT_PATH.read_text())["cells"].items()}
        hints, rl = build.deriveHints(spec, build.expandCells(spec, cells), "lr")
        self.assertEqual(rl, set())
        self.assertIn("right", hints["s_counts"]["exit"])
        self.assertIn("left", hints["s_diff"]["entry"])
        # the diff section feeds the downstream section, which sits two rows below
        self.assertIn("bottom", hints["s_diff"]["exit"])

    def test_serpentine_rejects_same_row_edge_against_direction(self):
        spec = loadExample()
        cells = {k: tuple(v) for k, v in json.loads(PLACEMENT_PATH.read_text())["cells"].items()}
        cells["s_prep"], cells["s_viz"] = (3, 1), (0, 1)  # viz and prep share row 1 but flow the wrong way
        self.assertIsNone(build.deriveHints(spec, build.expandCells(spec, cells), "serp"))


class Output(unittest.TestCase):
    def test_build_reproduces_checked_in_example(self):
        spec = loadExample()
        cells = {k: tuple(v) for k, v in json.loads(PLACEMENT_PATH.read_text())["cells"].items()}
        text = build.buildMmd(spec, cells, "lr")
        self.assertEqual(text, EXPECTED_MMD.read_text(encoding="utf-8"))

    def test_stacked_sections_share_one_grid_line(self):
        spec = loadExample()
        cells = {k: tuple(v) for k, v in json.loads(PLACEMENT_PATH.read_text())["cells"].items()}
        text = build.buildMmd(spec, cells, "lr")
        self.assertIn("%%metro grid: s_config,s_peaks | 0,0", text)

    def test_every_edge_lists_its_lines(self):
        text = EXPECTED_MMD.read_text(encoding="utf-8")
        for line in text.splitlines():
            if "-->" in line:
                self.assertRegex(line, r"-->\|[a-z_, ]+\| ")

    def test_no_placement_means_no_grid(self):
        text = build.buildMmd(loadExample(), None)
        self.assertNotIn("%%metro grid:", text)


class LrModeRouting(unittest.TestCase):
    def test_lr_mode_rejects_same_row_edge_against_the_flow(self):
        spec = loadExample()
        cells = {k: tuple(v) for k, v in json.loads(PLACEMENT_PATH.read_text())["cells"].items()}
        cells["s_counts"], cells["s_diff"] = (2, 0), (1, 0)  # counts feeds diff, now to its left in the same row
        self.assertIsNone(build.deriveHints(spec, build.expandCells(spec, cells), "lr"))
        self.assertIsNone(build.buildMmd(spec, cells, "lr"))

    def test_lr_mode_allows_leftward_edge_to_a_lower_row(self):
        spec = loadExample()
        cells = {k: tuple(v) for k, v in json.loads(PLACEMENT_PATH.read_text())["cells"].items()}
        cells["s_diff"] = (1, 1)  # leftward and one row down: routed through the bottom side
        self.assertIsNotNone(build.deriveHints(spec, build.expandCells(spec, cells), "lr"))


class SecondExample(unittest.TestCase):
    def test_peakqc_example_is_valid_and_reproducible(self):
        spec = json.loads(PEAKQC_SPEC.read_text(encoding="utf-8"))
        errors, _ = build.validateSpec(spec)
        self.assertEqual(errors, [])
        placement = json.loads(PEAKQC_PLACEMENT.read_text(encoding="utf-8"))
        cells = {k: tuple(v) for k, v in placement["cells"].items()}
        self.assertEqual(build.buildMmd(spec, cells, placement["hintMode"]), PEAKQC_MMD.read_text(encoding="utf-8"))


class SweepHelpers(unittest.TestCase):
    def test_failure_category_normalizes_names_and_numbers(self):
        import nfm_sweep as sweep
        a = sweep.failureCategory("Error: map.mmd: section 'a' (grid column 3) feeds 'b' (column 1) backward", False, False)
        b = sweep.failureCategory("Error: map.mmd: section 'x' (grid column 2) feeds 'y' (column 0) backward", False, False)
        self.assertEqual(a, b)
        self.assertEqual(sweep.failureCategory("", True, True), "rendered but visibly broken")
        self.assertEqual(sweep.failureCategory("", True, False), "usable")

    def test_candidate_placements_cover_every_section_and_keep_fixed_cells(self):
        import nfm_sweep as sweep
        spec = json.loads(PEAKQC_SPEC.read_text(encoding="utf-8"))
        first = next(iter(sweep.candidatePlacements(spec, 4, 3, 5, 1)))
        self.assertEqual({s["id"] for s in spec["sections"]}, set(first))
        for sid, cell in spec["fixedCells"].items():
            self.assertEqual(list(first[sid]), cell)
        self.assertEqual(len(set(map(tuple, first.values()))), len(first))  # no two sections share a cell


class RedrawKit(unittest.TestCase):
    def makeKit(self, tmp, spec=SPEC_PATH, **kwargs):
        import make_redraw_kit as kit
        argv = ["--spec", str(spec), "--placement", str(PLACEMENT_PATH), "--outDir", str(tmp)]
        for key, value in kwargs.items():
            argv += [f"--{key}", str(value)] if value is not True else [f"--{key}"]
        return kit.main(argv)

    def test_kit_has_everything_needed_to_redraw(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.makeKit(tmp, skillVersion="0.3.0"), 0)
            kit = Path(tmp) / "redraw_kit"
            for name in ("diagram-spec.json", "placement.json", "redraw.sh", "README.md", "requirements.txt",
                         "python-requirement.txt", "kit.json", "scripts/nfm_build.py", "scripts/nfm_render.py",
                         "scripts/nfm_sweep.py"):
                self.assertTrue((kit / name).is_file(), name)
            self.assertTrue((kit / "redraw.sh").stat().st_mode & 0o100, "redraw.sh must be executable")
            self.assertEqual((kit / "scripts" / "nfm_build.py").read_bytes(), (HERE / "nfm_build.py").read_bytes())
            info = json.loads((kit / "kit.json").read_text())
            self.assertEqual(info["skillVersion"], "0.3.0")
            import hashlib
            self.assertEqual(info["specSha256"], hashlib.sha256(SPEC_PATH.read_bytes()).hexdigest())
            self.assertIn("nf-metro==", (kit / "requirements.txt").read_text())

    def test_kit_refuses_to_overwrite_unless_asked(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.makeKit(tmp), 0)
            self.assertEqual(self.makeKit(tmp), 2)
            self.assertEqual(self.makeKit(tmp, overwrite=True), 0)

    def test_kit_rejects_an_invalid_spec(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            spec = loadExample()
            spec["crossEdges"] = []  # leaves every section an island
            bad = Path(tmp) / "bad.json"
            bad.write_text(json.dumps(spec))
            self.assertEqual(self.makeKit(tmp, spec=bad), 2)
            self.assertFalse((Path(tmp) / "redraw_kit").exists())

    @unittest.skipUnless(shutil.which("nf-metro"), "nf-metro not on PATH")
    def test_generated_redraw_script_renders_the_map(self):
        import os
        import tempfile
        venv = Path(shutil.which("nf-metro")).resolve().parent.parent
        if not (venv / "bin" / "nf-metro").exists():
            self.skipTest("nf-metro is not inside a virtual environment layout")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.makeKit(tmp), 0)
            kit = Path(tmp) / "redraw_kit"
            result = subprocess.run(["bash", str(kit / "redraw.sh")], capture_output=True, text=True,
                                    env={**os.environ, "NFM_VENV": str(venv)})
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            produced = sorted(p.suffix for p in (kit / "output").iterdir() if p.stem == "Example_differential-peak")
            self.assertEqual(produced, [".html", ".mmd", ".png", ".svg"])


@unittest.skipUnless(shutil.which("nf-metro"), "nf-metro not on PATH")
class Integration(unittest.TestCase):
    def test_example_renders_cleanly(self):
        result = subprocess.run(["nf-metro", "validate", str(EXPECTED_MMD)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
