"""v0.51 dot 回归（2026-12-30 01:00 回报 8ad8d42，realboard）。

dot 独立试件（嘉立创 EDA 4.1.140，非生产板）定版三项：
ARC 数组下标 3=net/4=层/5-8 起终坐标/9=有符号角/10=线宽
mil/11=锁定，样本 +90/-90/空网内层 45/锁定 120，此前
0/3 未提取；VIA 下标 4=ruleName（普通通孔空串），跨度靠
同文档 RULE blindVia 按 name 关联 sta/endLayerId，下标 9
普通/盲/埋均为 0 不能判通孔，此前 ruleName 与起止层丢失
且 geometry_complete=true 假完整；LAYER 旧数组下标
1=层 ID/4=启用状态（3=启用、0=禁用），逻辑启用
[1,2,15,16] 此前候选仅 [1]，LAYER_PHYS 零厚度占位不能
定版物理层。样本为 dot 证据脱敏形态的合成记录。
"""
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import eprj3_parser  # noqa: E402
import trace  # noqa: E402

LAYERS = [
    ["LAYER", 1, "TOP", "Top Layer", 3],
    ["LAYER", 2, "BOTTOM", "Bottom Layer", 3],
    ["LAYER", 15, "INNER1", "Inner1", 3],
    ["LAYER", 16, "INNER2", "Inner2", 3],
]
RULE = ["RULE", "4", "blindVia", 1, {"blinds": {"content": [
    {"name": "CG_TOP_INNER1", "staLayerId": 1, "endLayerId": 15},
    {"name": "CG_INNER1_INNER2", "staLayerId": 15,
     "endLayerId": 16}]}}]
ARCS = [
    ["ARC", "a1", 0, "CG_ARC_POS", 1, 100, 100, 300, 220, 90.0, 10, 0],
    ["ARC", "a2", 0, "CG_ARC_NEG", 1, 100, 100, 300, 220, -90.0, 10, 0],
    ["ARC", "a3", 0, "", 15, 100, 100, 300, 220, 45.0, 10, 0],
    ["ARC", "a4", 0, "CG_ARC_LOCK", 2, 100, 100, 300, 220, 120.0, 10, 1],
]


def _via(rid, net, rule, x=800):
    return ["VIA", rid, 0, net, rule, x, 400, 12, 24, 0,
            None, None, 0, []]


def _ir(tmp_path, rows, name="v051"):
    path = tmp_path / f"{name}.epro"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("project2.json", json.dumps({"name": "V051"}))
        zf.writestr("documents/uuid-pcb", "\n".join(
            json.dumps(x) for x in
            [{"type": "DOCHEAD", "docType": "PCB"}] + rows))
    return eprj3_parser.parse_project(path)


def test_arc_four_samples_extracted(tmp_path):
    ir = _ir(tmp_path, LAYERS + ARCS)
    arcs = [t for t in ir["traces"] if t.get("kind") == "arc"]
    assert [t["id"] for t in arcs] == ["a1", "a2", "a3", "a4"]
    assert [t["angle_deg"] for t in arcs] == [90.0, -90.0, 45.0, 120.0]
    assert [t["net"] for t in arcs] == \
        ["CG_ARC_POS", "CG_ARC_NEG", None, "CG_ARC_LOCK"]
    assert [t["layer_code"] for t in arcs] == [1, 1, 15, 2]
    assert [t["locked"] for t in arcs] == [False, False, False, True]
    # 坐标/线宽 1 mil=0.0254mm；空 net 保留几何
    assert arcs[0]["points"] == [[2.54, 2.54], [7.62, 5.588]]
    assert arcs[0]["width_mm"] == 0.254
    assert ir["traces_complete"] is True
    assert ir["stats"]["arc_traces"] == 4
    assert ir["stats"]["extraction_by_type"]["ARC"] == \
        {"extracted": 4, "total": 4, "rate": 1.0}
    assert "ARC" not in ir["stats"]["unextracted_records"]


def test_arc_degenerate_stays_gray(tmp_path):
    bad = [
        ["ARC", "b1", 0, "GND", 1, 0, 0, 100, 0],          # 短记录
        ["ARC", "b2", 0, "GND", 1, 0, 0, 100, 0, 0.0, 10, 0],  # 角 0
        ["ARC", "b3", 0, "GND", 3, 0, 0, 100, 0, 90.0, 10, 0],  # 非铜层
    ]
    ir = _ir(tmp_path, LAYERS + ARCS[:1] + bad)
    assert [t["id"] for t in ir["traces"]] == ["a1"]
    assert ir["traces_complete"] is False
    assert ir["stats"]["extraction_by_type"]["ARC"]["extracted"] == 1
    assert ir["stats"]["unextracted_records"]["ARC"] == 3
    findings = trace.check_traces(ir)
    assert any(f["level"] == "unknown" for f in findings)


def test_arc_trace_check_gray_not_green(tmp_path):
    ir = _ir(tmp_path, LAYERS + ARCS)
    findings = trace.check_traces(ir)
    # 弧段几何质量未覆盖检查：必须有灰灯，不得三绿假绿
    assert any(f["level"] == "unknown"
               and f["rule_id"] == "DFM-TRC-000" for f in findings)
    assert not all(f["level"] == "green" for f in findings)


def test_via_span_blind_buried_through(tmp_path):
    rows = LAYERS + [RULE,
                     _via("v1", "CG_BLIND", "CG_TOP_INNER1", 800),
                     _via("v2", "CG_BURIED", "CG_INNER1_INNER2", 900),
                     _via("v3", "GND", "", 1000)]
    ir = _ir(tmp_path, rows)
    spans = {v["id"]: v["via_span"] for v in ir["vias"]}
    assert spans["v1"]["via_kind"] == "blind"
    assert (spans["v1"]["start_layer_code"],
            spans["v1"]["end_layer_code"]) == (1, 15)
    assert spans["v2"]["via_kind"] == "buried"
    assert (spans["v2"]["start_layer_code"],
            spans["v2"]["end_layer_code"]) == (15, 16)
    assert spans["v3"]["via_kind"] == "through"
    assert spans["v3"]["rule_name"] is None
    assert all(not s["span_unknown"] for s in spans.values())
    assert ir["geometry_complete"] is True
    assert ir["stats"]["via_span_unknown"] == 0


def test_via_missing_or_conflicting_rule_gray(tmp_path):
    conflict = ["RULE", "4", "blindVia", 1, {"blinds": {"content": [
        {"name": "CG_DUP", "staLayerId": 1, "endLayerId": 15},
        {"name": "CG_DUP", "staLayerId": 1, "endLayerId": 16}]}}]
    rows = LAYERS + [conflict,
                     _via("v1", "A", "CG_MISSING", 800),
                     _via("v2", "B", "CG_DUP", 900)]
    ir = _ir(tmp_path, rows)
    assert [v["via_span"]["span_unknown"] for v in ir["vias"]] == \
        [True, True]
    assert all(v["via_span"]["via_kind"] == "unknown"
               for v in ir["vias"])
    assert ir["geometry_complete"] is False
    assert ir["stats"]["via_span_unknown"] == 2
    assert any(u["field"] == "via_span" for u in ir["unknowns"])


def test_via_span_disabled_layer_gray(tmp_path):
    layers = [row[:] for row in LAYERS]
    layers[2][4] = 0  # 内层 15 禁用
    ir = _ir(tmp_path, layers + [RULE,
                                 _via("v1", "A", "CG_TOP_INNER1")])
    span = ir["vias"][0]["via_span"]
    assert span["span_unknown"] is True
    assert "禁用" in span["span_issue"]
    assert ir["geometry_complete"] is False


def test_layer_logical_enabled_vs_physical_placeholder(tmp_path):
    rows = LAYERS + [
        ["LAYER", 17, "INNER3", "Inner3", 0],   # 禁用不计
        ["LAYER", 18, "INNER4", "Inner4", 1],   # 非 3/0 未确认不计
        ["LAYER_PHYS", 15, "", 0, 0, 0, 0],     # 零厚度占位
        ["LAYER_PHYS", 16, "", 0, 0, 0, 0],
    ]
    ir = _ir(tmp_path, rows)
    cand = ir["board"]["layers_candidate"]
    assert cand["epru_logical_enabled_copper_layers"] == [1, 2, 15, 16]
    assert cand["epru_copper_layer_codes_used"] == [1, 2, 15, 16]
    assert cand["copper_layer_count_lower_bound"] == 4
    # 逻辑 4 层不等于物理 4 层：占位不定版，layers 仍 null/灰
    assert cand["epru_layer_phys_placeholder_count"] == 2
    assert cand["physical_stack_confirmed"] is False
    assert cand["layer_phys_copper_count"] is None
    assert ir["board"]["layers"] is None
    assert any(u["field"] == "layer_stack" for u in ir["unknowns"])
    assert ir["stats"]["extraction_by_type"]["LAYER"]["extracted"] == 6
