"""v1.99.34（dot 02:38 Origin）：同 hex 引用但跨板局部 PAD 绑定签名不同 -> ambiguous，不折叠 name-only。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402

A = "a" * 32


def _part(doc, ref=A):
    return {"document": doc, "doc_kind": "pcb", "designator": "U1",
            "device_name": None, "footprint": None,
            "footprint_ref": ref, "footprint_name": None,
            "footprint_join_status": None, "attributes": {}}


def _sig(x, y=0):
    return (("e6", "1", "GND", x, y), ("e7", "2", "VCC", x, y))


def test_same_hex_ref_different_local_pad_signature_ambiguous():
    sig = {("p1", "U1"): _sig(0), ("p2", "U1"): _sig(100)}
    rows = parser._pcb_group_for_check(
        [_part("p1"), _part("p2")], {}, {"p1": 1, "p2": 2},
        instance_signatures=sig)
    assert len(rows) == 1
    cand = rows[0]["package_pitch_candidate"]
    assert cand["status"] == "unknown"
    assert cand["feeds_smt"] is False
    assert "ambiguous_pcb_footprint" in cand["unknown_reasons"]


def test_same_hex_ref_same_local_pad_signature_stays_name_only():
    sig = {("p1", "U1"): _sig(0), ("p2", "U1"): _sig(0)}
    rows = parser._pcb_group_for_check(
        [_part("p1"), _part("p2")], {}, {"p1": 1, "p2": 2},
        instance_signatures=sig)
    assert rows == [{"name": "U1"}]
