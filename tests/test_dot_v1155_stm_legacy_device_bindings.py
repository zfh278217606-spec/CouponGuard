"""v1.99.55（dot 02:41 STM legacy）：公开 STM 目标 DC1/SCREW 7 个焊盘
经 project.json Device→Footprint 唯一映射输出 source-only 候选，不升几何。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def test_public_stm_legacy_device_target_7_source_only_bindings():
    path = (ROOT / "benchmark" / "samples"
            / "stm32-course-board-87f2af34"
            / "ProPrj_stm32_board.epro")
    ir = parser.parse_project(path)
    bindings = ir.get("footprint_instance_pad_bindings", [])
    target = [b for b in bindings
              if b.get("component_id") in
              ("e31", "e77", "e78", "e79", "e80")]
    assert len(target) == 7
    assert len([b for b in target if b["component_id"] == "e31"]) == 3
    assert {(b["component_id"], b["local_id"], b["number"], b["net"],
             b["footprint_document"]) for b in target} == {
        (f"e{i}", "e2e2", "1", "GND",
         "FOOTPRINT/909c5e4a73b246f99532306956270fc7.efoo")
        for i in (77, 78, 79, 80)
    } | {
        ("e31", "e1", "1", "$2N821",
         "FOOTPRINT/3e24b29633214ddca974a99785a3a112.efoo"),
        ("e31", "e2", "2", "GND",
         "FOOTPRINT/3e24b29633214ddca974a99785a3a112.efoo"),
        ("e31", "e3", "3", "GND",
         "FOOTPRINT/3e24b29633214ddca974a99785a3a112.efoo"),
    }
    assert all(b["layout"] == "epro-footprint-pad-binding"
               and b["source_only_candidate"] is True
               and b["geometry_complete"] is False
               and b["hole_classification_unknown"] is True
               and "layer_code" not in b for b in target)
    assert len(bindings) == 121
    assert ir["geometry_complete"] is False
    assert "_project_devices" not in (ir.get("archive") or {})
