"""v1.99.57（Origin 16-hex 库）：公开 Origin 85 个 16-hex footprint 库输出
132 个 source-only 绑定；C25 同封装仅跨板网络名不同不误判歧义，27 例显式
不同封装仍 ambiguous，无数值 pitch。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def test_public_origin_16hex_bindings_and_net_only_not_ambiguous():
    path = next((ROOT / "benchmark" / "samples").glob(
        "origin-my-user04-*/*.epro"))
    ir = parser.parse_project(path)
    bindings = ir.get("footprint_instance_pad_bindings", [])
    assert len(bindings) == 132
    assert all(b["layout"] == "epro-footprint-pad-binding"
               and b["source_only_candidate"] is True
               and b["geometry_complete"] is False
               and b["hole_classification_unknown"] is True
               and "layer_code" not in b for b in bindings)
    assert all(len(b["footprint_document"].split("/")[-1].split(".")[0]) == 16
               for b in bindings)
    assert ir["geometry_complete"] is False
    assert not ir.get("pads")
    out = parser.board_to_check_input(ir)
    amb = {c["name"] for c in out["components"]
           if "ambiguous_pcb_footprint" in
           ((c.get("package_pitch_candidate") or {}).get(
               "unknown_reasons", []))}
    assert len(amb) == 27
    assert "C25" not in amb
