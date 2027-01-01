"""v1.99.19（dot 02:38 Origin）：PCB-only 不同显式 hex Footprint ID 不再折叠 name-only，标 ambiguous_pcb_footprint。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402

A = "a" * 32
B = "c" * 32


def _part(doc, ref):
    return {"document": doc, "doc_kind": "pcb", "designator": "U1",
            "device_name": None, "footprint": None,
            "footprint_ref": ref, "footprint_name": None,
            "footprint_join_status": None, "attributes": {}}


def test_pcb_only_different_hex_footprints_flagged_ambiguous_not_name_only():
    rows = parser._pcb_group_for_check(
        [_part("p1", A), _part("p2", B)], {}, {"p1": 1, "p2": 2})
    assert len(rows) == 1
    cand = rows[0]["package_pitch_candidate"]
    assert cand["status"] == "unknown"
    assert cand["feeds_smt"] is False
    assert "ambiguous_pcb_footprint" in cand["unknown_reasons"]


def test_pcb_only_same_hex_reference_stays_name_only():
    rows = parser._pcb_group_for_check(
        [_part("p1", A), _part("p2", A)], {}, {"p1": 1, "p2": 2})
    assert rows == [{"name": "U1"}]
