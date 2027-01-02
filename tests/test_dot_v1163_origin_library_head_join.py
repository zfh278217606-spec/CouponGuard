"""v1.99.63（dot 02:38 Origin）：数组 HEAD 记录读取 85 库 uuid/title，
库名不再 null；4 个重复焊盘号库保守 unknown，PCB 171 组件 join 166/5。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def test_public_origin_library_head_title_and_component_join():
    path = next((ROOT / "benchmark" / "samples").glob(
        "origin-my-user04-*/*.epro"))
    ir = parser.parse_project(path)
    fps = ir.get("footprints", [])
    assert len(fps) == 85
    assert all(f.get("name") and isinstance(f.get("name"), str)
               for f in fps)
    assert all(len(f.get("id", "")) == 16 for f in fps)
    status = {}
    for f in fps:
        status[f["status"]] = status.get(f["status"], 0) + 1
    assert status == {"extracted": 81, "unknown": 4}
    unknown = [f for f in fps if f["status"] == "unknown"]
    assert all(f["unknown_reasons"] == ["duplicate_pad_number"]
               for f in unknown)
    comps = [c for c in ir["components"] if c.get("doc_kind") == "pcb"]
    joins = {}
    for c in comps:
        joins[c["footprint_join_status"]] = \
            joins.get(c["footprint_join_status"], 0) + 1
    assert joins == {"candidate_unverified": 166, "unknown": 5}
    c2 = next(c for c in comps if c.get("designator") == "C2")
    assert c2["footprint_ref"] == "76a663a7bd50c949"
    assert c2["footprint_join_status"] == "candidate_unverified"
    assert c2["footprint_name"] is None
    assert ir["geometry_complete"] is False
    assert not ir.get("pads")
