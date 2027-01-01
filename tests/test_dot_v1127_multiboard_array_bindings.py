"""v1.99.41（dot 02:38 Origin 多板）：同 archive 多 PCB 的 source-only pad binding 独立提取，不混板。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402

REF = "a" * 32
P1 = "PCB/" + "b" * 32 + ".epcb"
P2 = "PCB/" + "d" * 32 + ".epcb"
LIB = f"FOOTPRINT/{REF}.efoo"


def _board(net1, net2):
    return [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Footprint", REF, 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["ATTR", "e5", 0, "e2", 3, 100, -80, "Designator", "U1", 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["PAD_NET", "e2", "1", net1, "e6", 0],
        ["PAD_NET", "e2", "2", net2, "e7", 0],
        ["PAD_NET", "e2", "", "", "e99", 0],
    ]


def test_multi_pcb_archive_emits_independent_source_only_bindings():
    lib = [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["PAD", "e6", 0, "", 1, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
        ["PAD", "e7", 0, "", 1, "2", 100, 0, 100, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "multi.epro"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(P1, "\n".join(map(json.dumps, _board("GND", "VCC"))))
            z.writestr(P2, "\n".join(map(json.dumps, _board("A", "B"))))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
        ir = parser.parse_project(path)
    pads = ir.get("footprint_instance_pad_bindings", [])
    assert len(pads) == 4
    assert {b["document"] for b in pads} == {P1, P2}
    assert len({b["id"] for b in pads}) == 4
    assert all(b["geometry_complete"] is False for b in pads)
    # 同 ref/位号但跨板绑定签名不同 -> unknown ambiguous，不折叠 name-only。
    check = parser.board_to_check_input(ir)
    rows = [c for c in check["components"] if c.get("name") == "U1"]
    assert rows and any(
        r.get("package_pitch_candidate", {}).get("status") == "unknown"
        and "ambiguous_pcb_footprint" in r["package_pitch_candidate"].get("unknown_reasons", [])
        for r in rows)


def test_multi_pcb_archive_invalid_second_board_drops_whole_batch():
    lib = [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["PAD", "e6", 0, "", 1, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]
    bad_board = [
        ["DOCTYPE", "PCB", "1.8"],
        ["COMPONENT", "e2", 0, 1, 100, -80, 0,
         {"Group ID": "", "Reuse Block": ""}, 0],
        ["ATTR", "e4", 0, "e2", 3, 100, -80, "Footprint", REF, 0, 0,
         "default", 45, 6, 0, 0, 3, 450, 0, 0, 0, 0],
        ["PAD_NET", "e2", 1, "GND", "e6", 0],
    ]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "multi_bad.epro"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(P1, "\n".join(map(json.dumps, _board("GND", "VCC"))))
            z.writestr(P2, "\n".join(map(json.dumps, bad_board)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib)))
        ir = parser.parse_project(path)
    assert ir.get("footprint_instance_pad_bindings", []) == []


def test_multi_pcb_same_designator_different_explicit_refs_ambiguous_end_to_end():
    ref_b = "c" * 32
    lib_a = [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["PAD", "e6", 0, "", 1, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
        ["PAD", "e7", 0, "", 1, "2", 100, 0, 100, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]
    lib_b = [
        ["DOCTYPE", "FOOTPRINT", "1.8"],
        ["PAD", "e6", 0, "", 1, "1", 0, 0, 0, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
        ["PAD", "e7", 0, "", 1, "2", 200, 0, 200, None,
         ["RECT", 40, 40], [], 0, 0, 0, 1, 0, None, None, None, None, 0],
    ]
    board_b = _board("A", "B")
    board_b[-1] = ["PAD_NET", "e2", "1", "A", "e6", 0]
    board_b.append(["PAD_NET", "e2", "2", "B", "e7", 0])
    board_b.append(["PAD_NET", "e2", "", "", "e99", 0])
    board_b[2] = ["ATTR", "e4", 0, "e2", 3, 100, -80,
                  "Footprint", ref_b, 0, 0, "default", 45, 6, 0, 0, 3,
                  450, 0, 0, 0, 0]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "multi_diff_ref.epro"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(P1, "\n".join(map(json.dumps, _board("GND", "VCC"))))
            z.writestr(P2, "\n".join(map(json.dumps, board_b)))
            z.writestr(LIB, "\n".join(map(json.dumps, lib_a)))
            z.writestr(f"FOOTPRINT/{ref_b}.efoo",
                       "\n".join(map(json.dumps, lib_b)))
        ir = parser.parse_project(path)
    check = parser.board_to_check_input(ir)
    rows = [c for c in check["components"] if c.get("name") == "U1"]
    assert rows and any(
        r.get("package_pitch_candidate", {}).get("status") == "unknown"
        and "ambiguous_pcb_footprint" in r["package_pitch_candidate"].get(
            "unknown_reasons", [])
        for r in rows)
