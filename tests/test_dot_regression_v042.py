"""v0.42 dot 复跑剩余 5 项回归测试。

证据：dot 分支 dot/realboard-panel-evidence-20261229
20:46 回报（HANDOFF 真机格式复跑和 v0.39 回归），水位见
~/workspace/goals/couponguard/hidden_files/dot-check-watermark.md。
样本均为按证据结构构造的合成数据，非真实导出。
"""
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cost_breakdown  # noqa: E402
import couponguard  # noqa: E402
import eprj3_parser  # noqa: E402
import html_report  # noqa: E402
import mech  # noqa: E402
import silkscreen  # noqa: E402


def _by_id(findings):
    return {f["rule_id"]: f for f in findings}


def test_silk_marker_false_red_not_swallowed_by_missing_tolerance():
    board = {
        "silkscreen": [], "solder_mask_openings": [],
        "polarity": [{"refdes": "D1", "marker_present": False,
                      "rotation_deg": 90,
                      "expected_rotation_deg": 90}],
        # require_marker 已核对，但故意不给 angle_tolerance_deg
        "silkscreen_thresholds": {
            "SILK-003": {"verified": True, "require_marker": True}},
    }
    got = _by_id(silkscreen.check_silkscreen(board))
    assert got["SILK-003"]["level"] == "red"
    # 反向：角度红灯也不被缺 require_marker 吞掉
    board["polarity"] = [{"refdes": "D1", "marker_present": True,
                          "rotation_deg": 180,
                          "expected_rotation_deg": 90}]
    board["silkscreen_thresholds"] = {
        "SILK-003": {"verified": True, "angle_tolerance_deg": 5}}
    got = _by_id(silkscreen.check_silkscreen(board))
    assert got["SILK-003"]["level"] == "red"


def test_mech_missing_inner_height_gray_despite_good_cutouts():
    board = {
        "width_mm": 100, "height_mm": 62,
        "enclosure": {
            "inner_width_mm": 102, "inner_depth_mm": 64,
            # 故意缺 inner_height_mm / height_margin_mm
            "max_component_height_mm": 8.5,
            "cutouts": [{"name": "USB-C",
                         "alignment_offset_mm": 0.1}]},
        "programming": [],
        "mech_thresholds": {
            "MECH-002": {"verified": True,
                         "height_margin_min_mm": 1.0,
                         "cutout_offset_max_mm": 0.5}},
    }
    got = _by_id(mech.check_mech(board))
    assert got["MECH-002"]["level"] == "unknown"
    assert "内壳高度" in got["MECH-002"]["detail"]
    # 已知开孔红灯不被缺高度吞掉
    board["enclosure"]["cutouts"][0]["alignment_offset_mm"] = 2.0
    got = _by_id(mech.check_mech(board))
    assert got["MECH-002"]["level"] == "red"


def test_layer_template_use_false_not_counted_hidden_inner_counted(
        tmp_path):
    doc = tmp_path / "b.epcb2"
    lines = []
    # 禁用 LAYER 模板（v0.39 只过滤了 LAYER_PHYS）
    for lid in range(17, 47):
        lines.append(json.dumps(
            {"type": "LAYER", "id": f"t{lid}", "ticket": 1})
            + "||" + json.dumps(
                {"layerId": lid, "use": False}) + "|")
    # 隐藏但启用的四层内层仍算
    for lid in (15, 16):
        lines.append(json.dumps(
            {"type": "LAYER", "id": f"i{lid}", "ticket": 1})
            + "||" + json.dumps(
                {"layerId": lid, "use": True,
                 "visible": False}) + "|")
    for lid in (1, 2):
        lines.append(json.dumps(
            {"type": "LINE", "id": f"l{lid}", "ticket": 1})
            + "||" + json.dumps({"layerId": lid}) + "|")
    doc.write_text("\n".join(lines), encoding="utf-8")
    ir = eprj3_parser.parse_project(doc)
    cand = ir["board"]["layers_candidate"]
    assert cand["copper_layer_codes_used"] == [1, 2, 15, 16]


def _epro_with_blob_and_pcb(path):
    """同一成员内 BLOB 段 + PCB 段（合成，按 dot 证据结构）。

    PCB 板 40x30mm：POLY layer=11 原始 1575x1181 mil；
    VIA 4119/2455.8/12（坐标+12 mil 孔径，dot 实测口径）。
    """
    lines = [
        {"type": "DOCHEAD", "docType": "BLOB"},
        {"type": "CANVAS"},
        ["PAD", "blob-pad", "GND", 10, 10, 1],
        ["LINE", "blob-line", "GND", 1, 10, 0, 0, 100, 0],
        {"type": "DOCHEAD", "docType": "PCB"},
        {"type": "CANVAS"},
        ["NET", "n1", "GND"], ["NET", "n2", "VCC"],
        ["LAYER", "lay15", {"layerId": 15, "use": True,
                            "visible": False}],
        ["LAYER", "lay17", {"layerId": 17, "use": False}],
        ["POLY", "outline", 11, 0, 0, 1575, 0, 1575, 1181,
         0, 1181, 0, 0],
        ["PAD", "p1", "comp1", "GND", 500, 500, 1],
        ["LINE", "l1", "comp1", 100, 100, 900, 100, 10, 1],
        ["VIA", "v1", 4119, 2455.8, 12, "GND"],
        ["LINE", "bad", "???"],
    ]
    text = "\n".join(json.dumps(x) for x in lines)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("project2.json", json.dumps({"name": "Demo"}))
        zf.writestr("documents/9f2c-uuid-no-suffix", text)
    return path


def test_epro_poly_layer11_outline_and_doctype_attribution(tmp_path):
    ir = eprj3_parser.parse_project(
        _epro_with_blob_and_pcb(tmp_path / "proj.epro"))
    # 按 DOCHEAD 拆成 BLOB + PCB 两份文档
    kinds = [d["kind"] for d in ir["documents"]]
    assert kinds == ["blob", "pcb"], kinds
    # 板框 POLY layer=11 提取，1 mil 定版换算 1575x1181
    assert abs(ir["board"]["width_mm"] - 40.005) < 0.01
    assert abs(ir["board"]["height_mm"] - 29.997) < 0.01
    # PAD/LINE/VIA 只归 PCB 文档，BLOB 同名对象不冒充
    assert len(ir["pads"]) == 1
    assert ir["pads"][0]["document"].endswith("#doc2")
    assert len(ir["traces"]) == 1
    assert len(ir["vias"]) == 1
    assert abs(ir["vias"][0]["x_mm"] - 104.6226) < 0.001
    assert abs(ir["vias"][0]["hole_diameter_mm"] - 0.3048) < 0.001
    # 隐藏启用内层 15 计入，禁用模板 17 不计
    cand = ir["board"]["layers_candidate"]
    assert 15 in cand["epru_copper_layer_codes_used"]
    assert 17 not in cand["epru_copper_layer_codes_used"]
    # 未提取警告归属 PCB 文档，不误指 BLOB
    line_warns = [w for w in ir["warnings"]
                  if "LINE" in w["message"]]
    assert line_warns and all(
        w["source"].endswith("#doc2") for w in line_warns)
    # 单位定版：不再报 epru_unit 待确认
    fields = {u["field"] for u in ir["unknowns"]}
    assert "epru_unit" not in fields


def test_epro_doctype_pcb_member_without_pad_still_pcb(tmp_path):
    lines = [
        {"type": "DOCHEAD", "doctype": "PCB"},
        ["POLY", "o", 11, [[0, 0], [3937, 0], [3937, 3937],
                           [0, 3937]]],
    ]
    path = tmp_path / "proj.epro"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("documents/uuid-1",
                    "\n".join(json.dumps(x) for x in lines))
    ir = eprj3_parser.parse_project(path)
    assert ir["documents"][0]["kind"] == "pcb"
    assert abs(ir["board"]["width_mm"] - 100.0) < 0.01


def test_jiepei_drc_red_not_voucher_void_platform_named():
    findings = [
        {"level": "green", "rule_id": "COUPON-JIEPEI240",
         "item": "捷配240档样板券", "detail": "适用",
         "advice": "", "coupon_impact": "none"},
        {"level": "red", "rule_id": "OFFICIAL-CLEARANCE",
         "item": "官方 DRC·间距不足", "detail": "间距不足",
         "advice": "拉开间距", "coupon_impact": "none"},
    ]
    out = cost_breakdown.build_cost_breakdown(
        findings, coupon_type="jiepei240")
    assert out["free_possible"] is True  # 费用上不废券
    assert out["platform"] == "捷配"
    assert "捷配下单页" in out["summary_for_ai"]
    assert "嘉立创" not in out["summary_for_ai"]
    assert "不等于废券或必须付费" in out["summary_for_ai"]
    assert "不等于废券或必须付费" in out["next_step_for_ai"]
    # CLI / HTML 总结论同样不把 DRC 红说成废券
    text = couponguard.report({"name": "烟花板"}, findings,
                              cost_breakdown=out)
    assert "不等于废券或必须付费" in text
    assert "免费券大概率失效" not in text
    html = html_report.render_html(findings, cost_breakdown=out)
    assert "不等于废券或必须付费" in html
    assert "免费券大概率失效" not in html


def test_jiepei_non_free_summary_uses_jiepei_calculator():
    findings = [
        {"level": "red", "rule_id": "COUPON-JIEPEI240",
         "item": "捷配240档样板券", "detail": "键盘板禁用",
         "advice": "换券", "coupon_impact": "voucher_void"},
    ]
    out = cost_breakdown.build_cost_breakdown(
        findings, coupon_type="jiepei240")
    assert out["free_possible"] is False
    assert "捷配官网计价器" in out["summary_for_ai"]
    assert "嘉立创" not in out["summary_for_ai"]
    assert "捷配官网计价器" in out["next_step_for_ai"]
    item = out["non_free_items"][0]
    assert "捷配" in item["price_source"]
    assert "嘉立创" not in item["price_source"]
    assert "捷配" in item["ai_decision_hint"]


def test_unit_finalized_one_mil():
    assert eprj3_parser.EPRU_UNIT_MM == 0.0254
    assert abs(eprj3_parser._epru_mm(1575) - 40.005) < 1e-9
    assert abs(eprj3_parser._epru_mm(12) - 0.3048) < 1e-9
