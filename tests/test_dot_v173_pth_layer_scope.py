"""v1.73（dot 21:07）：元件侧与有效焊盘物理层分开记录。

FOC 37 个 native footprint-instance ROUND PTH 原 pad.layerId=12，
应记 layer_code=12（MULTI，贯穿 Top/Bottom）+ component_layer_code=1，
不得把元件顶层 layer_code=1 当焊盘物理层；SMD 171 个仍 layer_code=1。
"""
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402
import via_in_pad  # noqa: E402


def test_simplefoc_instance_pth_layer_scope():
    path = next((ROOT / "benchmark/samples").rglob("SimpleFOCShield_v4.epro2"))
    ir = eprj3_parser.parse_project(path)
    inst = [p for p in ir["pads"]
            if p.get("layout") == "native-footprint-instance"]
    assert len(inst) == 208
    pth = [p for p in inst if p.get("hole_type") == "ROUND"]
    assert len(pth) == 37
    assert all(p["layer_code"] == 12 for p in pth)
    assert all(p["component_layer_code"] == 1 for p in pth)
    assert all(p["pad_layer_code"] == 12 for p in pth)
    assert all(p["pad_layer_source"] == "local_layerId" for p in pth)
    smd = [p for p in inst if not p.get("hole_type")]
    assert len(smd) == 171
    assert all(p["layer_code"] == 1 for p in smd)
    assert Counter(p["component_layer_code"] for p in inst) == {1: 163, 2: 45}
    assert ir["geometry_complete"] is False
    assert ir["via_in_pad_candidate"]["status"] == "unknown"
    assert ir["board"]["via_in_pad"] is None


def test_layer12_treated_as_through_in_via_in_pad():
    assert via_in_pad._layer({"layer_code": 12}) is None
    assert via_in_pad._layer({"layer_code": 1}) == ("code", 1)
    assert via_in_pad._layer({"layer_code": 11}) is None
