"""v0.52 dot 01:30 native keyed PAD_NET/NET/LAYER_PHYS 修复。

dot 2026-12-30 01:30 回报（9cc46ee）：72x92 native 四段 id
PAD_NET 独立 join 184/184 与官方网表零差，产品仍 0/184；
X86 混格式三段 6618 + 四段 6527，428 冲突键、4832 孤儿行、
45 未声明 net；NET 名在 header id[1]；LAYER_PHYS 层号在
header id[1]，material 不能作铜层判据（内层空字符串）。
样本为合成记录，不宣称真实工程提取率。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402


def _rec(rtype, rid, inner, ticket=1):
    return json.dumps({"type": rtype, "id": rid, "ticket": ticket}) \
        + "||" + json.dumps(inner) + "|"


def _pcb(tmp_path, lines):
    doc = tmp_path / "b.epcb2"
    doc.write_text("\n".join(lines), encoding="utf-8")
    return eprj3_parser.parse_project(doc)


def _base():
    return [
        _rec("COMPONENT", "c1", {"x": 100, "y": 100}),
        _rec("ATTR", "a1", {"parentId": "c1", "key": "Designator",
                            "value": "U1"}),
        _rec("NET", '["NET","LUX"]', {}),
        _rec("NET", '["NET","5V"]', {}),
        _rec("NET", '["NET",""]', {}),
    ]


def test_native_keyed_pad_net_clean_join(tmp_path):
    ir = _pcb(tmp_path, _base() + [
        _rec("PAD_NET", '["PAD_NET","c1","1","p1"]',
             {"padNet": "LUX", "padLen": None}),
        _rec("PAD_NET", '["PAD_NET","c1","2"]',
             {"padNet": "5V", "padId": "p2"}),
        _rec("PAD_NET", '["PAD_NET","c1","3","p3"]',
             {"padNet": "", "padLen": None}),
    ])
    pins = {(p["designator"], p["pin"]): p["net"] for p in ir["pins"]}
    assert pins == {("U1", "1"): "LUX", ("U1", "2"): "5V",
                    ("U1", "3"): None}
    assert ir["pins_complete"] is False
    stats = ir["stats"]
    assert stats["extraction_by_type"]["PAD_NET"] == {
        "extracted": 3, "total": 3, "rate": 1.0}
    assert stats["extraction_by_type"]["NET"]["extracted"] == 3
    assert stats["pad_net_conflicts"] == 0
    assert {n["name"] for n in ir["nets"]} == {"LUX", "5V"}


def test_native_pad_net_conflict_orphan_undeclared_grey(tmp_path):
    ir = _pcb(tmp_path, _base() + [
        # 同物理键三段旧行 vs 四段新行不同网：迁移冲突，
        # 不按 ticket 认定权威
        _rec("PAD_NET", '["PAD_NET","c1","35"]',
             {"padNet": "$30N94", "padId": "p35"}, ticket=1319),
        _rec("PAD_NET", '["PAD_NET","c1","35","p35"]',
             {"padNet": "$AU4_35"}, ticket=4048403),
        _rec("PAD_NET", '["PAD_NET","ghost","1","p9"]',
             {"padNet": "LUX"}),
    ])
    conflict = [p for p in ir["pins"] if p.get("conflict")]
    assert len(conflict) == 1
    assert conflict[0]["net"] is None
    assert conflict[0]["conflict_nets"] == ["$30N94", "$AU4_35"]
    stats = ir["stats"]
    assert stats["pad_net_conflicts"] == 1
    assert stats["pad_net_orphan_rows"] == 1
    assert stats["pad_net_undeclared_net_rows"] == 2
    assert ir["pins_complete"] is False
    assert any(u["field"] == "native_pad_net" for u in ir["unknowns"])


def test_native_unkeyed_still_zero_denominator(tmp_path):
    ir = _pcb(tmp_path, [
        _rec("COMPONENT", "c1", {}),
        _rec("NET", "r1", {}),
        _rec("PAD_NET", "r2", {}),
    ])
    stats = ir["stats"]
    assert stats["extraction_by_type"]["NET"]["rate"] == 0.0
    assert stats["extraction_by_type"]["PAD_NET"]["rate"] == 0.0
    assert ir["pins"] == []


def test_native_layer_phys_material_not_criterion(tmp_path):
    lines = _base()
    for code, material, thick in (
            (1, "Outer layer thickness 1oz", 1.378),
            (15, "", 1.378), (16, "", 1.378),
            (2, "Outer layer thickness 1oz", 1.378)):
        lines.append(_rec(
            "LAYER_PHYS", f'["LAYER_PHYS",{code}]',
            {"material": material, "thickness": thick,
             "zIndex": 1000 + code}))
        lines.append(_rec(
            "LAYER", f'["LAYER",{code}]', {"use": True}))
    lines.append(_rec("LAYER", '["LAYER",17]', {"use": False}))
    ir = _pcb(tmp_path, lines)
    cand = ir["board"]["layers_candidate"]
    assert cand["native_physical_copper_codes"] == [1, 2, 15, 16]
    assert cand["native_logical_enabled_copper_layers"] == [1, 2, 15, 16]
    assert cand["layer_phys_copper_count"] == 4
    assert cand["physical_stack_confirmed"] is False
    assert ir["board"]["layers"] is None


def test_native_layer_phys_zero_thickness_placeholder(tmp_path):
    ir = _pcb(tmp_path, _base() + [
        _rec("LAYER_PHYS", '["LAYER_PHYS",15]',
             {"material": "", "thickness": 0}),
        _rec("LAYER_PHYS", '["LAYER_PHYS",1]',
             {"material": None, "thickness": 1.379}),
    ])
    cand = ir["board"]["layers_candidate"]
    assert cand["native_physical_copper_codes"] == [1]
    assert cand["native_layer_phys_placeholder_count"] == 1
