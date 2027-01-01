"""Old .epro footprint vias, isolated from unplaced library records."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser
from via_in_pad import check_via_in_pad

REF = "a" * 32
PCB = "PCB/" + "b" * 32 + ".epcb"
LIB = f"FOOTPRINT/{REF}.efoo"
BOARD = [
    ["DOCTYPE", "PCB", "1.8"],
    ["COMPONENT", "e2", 0, 1, 100, -80, 90, {"Group ID": "", "Reuse Block": ""}, 0],
    ["ATTR", "e4", 0, "e2", 3, 100, -80, "Footprint", REF, 0, 0, "default",
     45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
    ["PAD_NET", "e2", "1", "GND", "e6"],
    ["PAD_NET", "e2", "e7", "GND", "e7"],
    ["VIA", "e7", 0, "GND", "", 100, 200, 12, 24, 0, None, None, 0],
]
FOOTPRINT = [
    ["DOCTYPE", "FOOTPRINT", "1.8"],
    ["PAD", "e6", 0, "", 1, "1", 0, 0, 0, None, ["RECT", 40, 40], [],
     0, 0, 0, 1, 0, None, None, None, None, 0],
    ["VIA", "e7", 0, "", "", 20, -30, 12, 24, 0, None, None, 0],
]


def parse(board=BOARD, lib=FOOTPRINT, extra=(), reverse=False):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "fixture.epro"
        entries = [(PCB, board), (LIB, lib), *extra]
        with zipfile.ZipFile(path, "w") as archive:
            for name, rows in (entries[::-1] if reverse else entries):
                archive.writestr(name, "\n".join(map(json.dumps, rows)))
        return parser.parse_project(path)


def placed(ir):
    return [v for v in ir.get("vias", []) if v["layout"] == "epro-footprint-via"]


class TestNestedVias(unittest.TestCase):
    def test_frozen_projects(self):
        for name, board_count, counts in [
            ("ProProject_ESP32S3_Brewpiless.epro", 78, {"e10": 12, "e31": 4}),
            ("ProPrj_stm32_board.epro", 504, {"e86": 4}),
            ("ProPrj_Origin.epro", 1139, {}),
        ]:
            path, = (ROOT / "benchmark/samples").rglob(name)
            ir = parser.parse_project(path)
            vias = placed(ir)
            self.assertEqual(len(vias), sum(counts.values()))
            for cid, n in counts.items():
                self.assertEqual(sum(v["component_id"] == cid for v in vias), n)
            self.assertEqual(ir["stats"]["vias"], board_count + len(vias))
            self.assertEqual(ir["stats"]["extraction_by_type"]["VIA"]["total"], board_count)
            self.assertFalse(ir["geometry_complete"])
            self.assertEqual(ir["via_in_pad_candidate"]["status"], "unknown")

    def test_transform_and_local_id_scope(self):
        for angle, xy in [(0, (120, -110)), (90, (130, -60))]:
            board = deepcopy(BOARD)
            board[1][6] = angle
            for reverse in (True, False):
                ir = parse(board, FOOTPRINT + [[]], reverse=reverse)
                v, = placed(ir)
                self.assertEqual((v["x_units"], v["y_units"]), xy)
                self.assertEqual((v["hole_diameter_mm"], v["pad_diameter_mm"]), (.3048, .6096))
                self.assertEqual((v["id"], v["net"]), ("e2/e7", "GND"))
                self.assertEqual(ir["vias"][0]["id"], "e7")
                self.assertFalse(ir["extraction_completeness"]["geometry"])
                self.assertTrue(any(w["source"] == LIB for w in ir["warnings"]))

    def test_no_unselected_or_unbound_geometry(self):
        for reverse in (True, False):
            for extra in [
                [("PCB/second.epcb", [["DOCTYPE", "PCB", "1.8"]])],
                [(f"copy/{REF}.efoo", FOOTPRINT)],
                [("x.epru", [["DOCTYPE", "PCB", "1.7"]])],
            ]:
                self.assertFalse(placed(parse(extra=extra, reverse=reverse)))
        for i in (1, 2, 3, 4):
            self.assertFalse(placed(parse(BOARD[:i] + BOARD[i+1:])))
            self.assertFalse(placed(parse(BOARD + [BOARD[i]])))
        bad = deepcopy(BOARD[2])
        bad[1], bad[8] = "e42", "d" * 32
        for rows in (BOARD + [bad], BOARD[:2] + [bad] + BOARD[2:]):
            self.assertFalse(placed(parse(rows)))

    def test_reused_library_keeps_instances_separate(self):
        second = deepcopy(BOARD[1:5])
        second[0][1], second[0][4] = "e12", -100
        second[1][1], second[1][3] = "e14", "e12"
        second[2][1] = second[3][1] = "e12"
        second[3][3] = "VCC"
        vs = placed(parse(BOARD + second))
        self.assertEqual([(v["id"], v["net"], v["x_units"]) for v in vs],
                         [("e2/e7", "GND", 130), ("e12/e7", "VCC", -70)])

    def test_bad_placement_or_pin_mismatch(self):
        for row, col, value in [
                (1, 3, True), (1, 3, 2), (1, 4, False), (1, 5, 1e308),
                (1, 6, 270), (1, 6, True), (1, 8, 1), (2, 8, []),
                (3, 2, "99"), (4, 4, "e6"), (4, 2, "e8")]:
            board = deepcopy(BOARD)
            board[row][col] = value
            self.assertFalse(placed(parse(board)), (row, col, value))
        for k in ("mirror", "unit", "Footprint"):
            board = deepcopy(BOARD)
            board[1][7][k] = "extra"
            self.assertFalse(placed(parse(board)))

    def test_bad_template_cannot_become_board_holes(self):
        for i, value in [(2, False), (3, "A"), (4, "blind"), (5, True), (6, "30"),
                         (7, 0), (7, 24), (8, 1e308), (9, True), (10, 0), (12, 1)]:
            fp = deepcopy(FOOTPRINT)
            fp[-1][i] = value
            self.assertFalse(placed(parse(lib=fp)), (i, value))
        for bad in (FOOTPRINT[-1], FOOTPRINT[0], None, ["VIA", "short"]):
            ir = parse(lib=FOOTPRINT + [bad])
            self.assertEqual([v["id"] for v in ir["vias"]], ["e7"])


def rect_lib():
    lib = deepcopy(FOOTPRINT)
    lib[1][10] = ["RECT", 100, 80, 0]
    return lib


class TestNestedRectangles(unittest.TestCase):
    def test_frozen_projects_count_only_local_hits(self):
        for filename, label, pad_id, count, dims, layers in [
            ("ProProject_ESP32S3_Brewpiless.epro", "U41.21", "e31/e33", 11,
             (3.250006, 3.250006), 4),
            ("ProPrj_stm32_board.epro", "U2.9", "e86/e34", 1,
             (3.098013, 2.410003), 2),
        ]:
            path, = (ROOT / "benchmark/samples").rglob(filename)
            ir = parser.parse_project(path)
            pad, = [p for p in ir["pads"] if p["layout"] == "epro-footprint-rect"]
            self.assertEqual((pad["name"], pad["id"], pad["net"]), (label, pad_id, "GND"))
            self.assertEqual((pad["pad_width_mm"], pad["pad_height_mm"]), dims)
            self.assertNotIn("pad_diameter_mm", pad)
            self.assertEqual(ir["stats"]["pads"], count)
            self.assertEqual(ir["stats"]["footprint_instance_pads"], 1)
            self.assertEqual(ir["stats"]["extraction_by_type"].get("PAD", {}).get("total", 0), count - 1)
            self.assertIs(ir["geometry_complete"], False)
            self.assertIs(ir["extraction_completeness"]["geometry"], False)
            self.assertEqual(ir["via_in_pad_candidate"]["status"], "unknown")
            self.assertIsNone(ir["board"]["via_in_pad"])
            local, incomplete = check_via_in_pad(ir)
            self.assertEqual((local["level"], local["via_in_pad_count"]), ("unknown", 4))
            self.assertIn(label, local["detail"])
            self.assertIn("geometry_complete=false", incomplete["detail"])
            # Explicit test overrides are separate from the untouched board.
            hit, fill, gap = check_via_in_pad(ir, layers=layers)
            self.assertEqual([r["level"] for r in (hit, fill, gap)], ["red", "unknown", "unknown"])
            self.assertEqual(hit["via_in_pad_count"], 4)
            self.assertEqual({v["pad"] for v in hit["via_in_pad_pairs"]}, {label})
            self.assertEqual(fill["rule_id"], "PCB-VIA-IN-PAD-FILL")

    def test_unverified_rectangles_never_become_circles(self):
        for index, value in [
            (2, False), (3, "VCC"), (4, True), (4, 2), (6, False), (7, 1), (8, 90),
            (9, ["ROUND", 2, 2]), (11, [1]), (12, 1), (14, False), (15, True),
            (17, 0), (21, 1), (10, None), (10, ["RECT", 50, 40]),
            (10, ["RECT", 50, 40, 1]), (10, ["RECT", 50, 40, False]),
            (10, ["RECT", 50, "40", 0]), (10, ["RECT", 0, 40, 0]),
            (10, ["RECT", 50, 1e308, 0]), (10, ["RECT", 50, 40, 0, 0]),
        ]:
            lib = rect_lib()
            lib[1][index] = value
            ir = parse(lib=lib)
            self.assertFalse(ir.get("pads"), (index, value))
            self.assertEqual(len(placed(ir)), 1)
            self.assertFalse(ir["geometry_complete"])

    def test_binding_requires_one_board_one_reference_and_all_pins(self):
        for reverse in (False, True):
            for extra in ([(f"copy/{REF}.efoo", rect_lib())],
                          [("PCB/second.epcb", [BOARD[0]])]):
                self.assertFalse(parse(lib=rect_lib(), extra=extra, reverse=reverse).get("pads"))
            for i in (1, 2, 3, 4):
                for rows in (BOARD[:i] + BOARD[i+1:], BOARD + [BOARD[i]]):
                    self.assertFalse(parse(rows, rect_lib(), reverse=reverse).get("pads"))
            for row, col, value in [(1, 3, 2), (1, 6, 0), (2, 8, "f"*32), (3, 2, "2"), (3, 4, "e7")]:
                board = deepcopy(BOARD)
                board[row][col] = value
                self.assertFalse(parse(board, rect_lib(), reverse=reverse).get("pads"))
        origin, = (ROOT / "benchmark/samples").rglob("ProPrj_Origin.epro")
        self.assertNotIn("footprint_instance_pads", parser.parse_project(origin)["stats"])

    def test_ambiguous_center_or_number_and_reused_footprint(self):
        for x, pin in ((0, "2"), (20, "1")):
            lib = rect_lib()
            other = deepcopy(lib[1])
            other[1], other[5], other[6] = "e9", pin, x
            board = BOARD + [["PAD_NET", "e2", pin, "GND", "e9"]]
            self.assertFalse(parse(board, lib + [other]).get("pads"))
        second = deepcopy(BOARD[1:5])
        second[0][1], second[0][4] = "e12", -100
        second[1][1], second[1][3] = "e14", "e12"
        second[2][1] = second[3][1] = "e12"
        second[2][3] = "VCC"
        for reverse in (False, True):
            ir = parse(BOARD + second, rect_lib(), reverse=reverse)
            self.assertEqual([(p["id"], p["net"], p["x_mm"]) for p in ir["pads"]],
                             [("e2/e6", "GND", 2.54), ("e12/e6", "VCC", -2.54)])

    def test_rectangle_edges_corners_and_through_span(self):
        ir = parse(lib=rect_lib())
        pad, = ir["pads"]
        via, = placed(ir)
        pad = dict(pad, x_mm=0, y_mm=0, pad_width_mm=4, pad_height_mm=2)
        # After rotation: half widths 1 and 2, drill radius 0.25.
        for x, y, full, overlap in [
                (.75, 1.75, 1, 0), (0, -1.7, 1, 0), (1.25, 0, 0, 0),
                (1.1, -2.1, 0, 1), (1.2, 2.2, 0, 0), (.8, 1, 0, 1), (1.5, 0, 0, 0)]:
            good = dict(via, x_mm=x, y_mm=y, hole_diameter_mm=.5, diameter_mm=.5)
            unknown = dict(good, via_span={"span_unknown": True})
            for vias in ([good, unknown], [unknown, good]):
                report = check_via_in_pad(dict(pads=[pad], vias=vias, geometry_complete=False))
                self.assertEqual(sum(r.get("via_in_pad_count", 0) for r in report), full, (x, y))
                self.assertEqual(sum(r.get("overlap_count", 0) for r in report), overlap, (x, y))
                self.assertEqual(report[-1]["level"], "unknown")

    def test_grid_distinguishes_rectangles_and_invalid_dimensions(self):
        ir = parse(lib=rect_lib())
        p, = ir["pads"]
        v, = placed(ir)
        thin = dict(p, pad_height_mm=.1)
        for pads in ([p, thin], [thin, p]):
            result = check_via_in_pad(dict(ir, pads=pads, vias=[v]))
            self.assertEqual(result[0]["via_in_pad_count"], 1)
        for bad in (dict(angle=0), dict(pad_width_mm=True), dict(pad_diameter_mm=3),
                    dict(shape="OVAL"), dict(layer_code=2), dict(pad_height_mm=1e308)):
            report = check_via_in_pad(dict(ir, pads=[dict(p, **bad)]), layers=2)
            self.assertEqual([r["level"] for r in report], ["unknown"])
