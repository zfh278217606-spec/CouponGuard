"""v1.79（dot 22:02/22:03）：DRC 假红、装配审查吞项、span 层序边界。

全部为匿名合成记录，不含任何真实设计/坐标/网名。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import assembly_review  # noqa: E402
import drc_bridge  # noqa: E402
import via_in_pad  # noqa: E402

SHA = "cd" * 32


def _base_assembly(**changes):
    data = {
        "text_dnp": [], "schematic_dnp": [], "pcb_dnp": [],
        "bom": ["R1", "C1"], "cpl": ["R1", "C1"],
        "approved_install": ["R1", "C1"],
        "bom_items": [
            {"ref": "R1", "mpn": "SYNTH-R-10K", "value": "10k"},
            {"ref": "C1", "mpn": "SYNTH-C-100N", "value": "100nF"}],
        "source_sha256": SHA,
        "conditions": {"side": "top", "variant": "A", "excluded": []},
        "orientation_complete": True,
        "placement_range_mm": {"x_min": 0, "x_max": 10,
                               "y_min": 0, "y_max": 10},
    }
    data.update(changes)
    return data


def _rules(result):
    return {f["rule_id"] for f in result["findings"]}


def test_drc_provider_status_and_warning_affected_items_no_false_red():
    raw = {"provider": "KiCad", "status": "error",
           "value": {"result": {"violations": [
               {"severity": "error", "type": "clearance",
                "description": "synthetic nested clearance"}]}}}
    rows = drc_bridge.normalize_official_findings(raw)
    reds = [(r["rule_id"], r["level"]) for r in rows
            if r["level"] == "red"]
    assert reds == [("OFFICIAL-CLEARANCE", "red")]
    assert ("OFFICIAL-DRC-UNSUPPORTED", "unknown") in \
        [(r["rule_id"], r["level"]) for r in rows]

    # warning 违例叶的 affected items 不是子违规，不得变红。
    raw = {"kicad_version": "10.0.8", "violations": [
        {"severity": "warning", "type": "track_dangling",
         "items": [{"severity": "error", "type": "clearance",
                    "description": "affected object"}]}],
           "unconnected_items": [], "schematic_parity": []}
    rows = drc_bridge.normalize_official_findings(raw)
    assert [(r["rule_id"], r["level"]) for r in rows] == [
        ("OFFICIAL-DRC-UNSUPPORTED", "unknown")]


def test_assembly_missing_approved_does_not_swallow_local_findings():
    data = _base_assembly(text_dnp=["C1"])
    data.pop("approved_install")
    data["bom_items"][0].update(mpn="", value="SYNTH-9988")
    result = assembly_review.review_assembly(data)
    rules = _rules(result)
    assert {"ASSY-APPROVED-MISSING", "ASSY-DNP-INTENT",
            "ASSY-MPN-VALUE-MODEL"} <= rules
    assert result["release_allowed"] is False

    # 明确 approved 与 BOM 漏装红不因 text_dnp 缺失而变灰。
    red = assembly_review.review_assembly(_base_assembly(
        approved_install=["R1", "C1", "U1"]))
    assert red["status"] == "red"
    assert any(f["rule_id"] == "ASSY-APPROVED-MISMATCH"
               and f["level"] == "red" for f in red["findings"])

    # 双 native DNP 无文本但 BOM/CPL 仍含 -> 具体冲突，不泛灰。
    native = assembly_review.review_assembly(_base_assembly(
        schematic_dnp=["C1"], pcb_dnp=["C1"]))
    assert "ASSY-DNP-CONFLICT" in _rules(native)
    assert "ASSY-INCOMPLETE" not in _rules(native)

    # 仅 text 省去双 flag 拟装 -> 具体冲突，不泛灰。
    only_text = assembly_review.review_assembly(_base_assembly(
        text_dnp=["C1"], bom=["R1"], cpl=["R1"],
        approved_install=["R1"], bom_items=_base_assembly()["bom_items"][:1]))
    assert "ASSY-DNP-CONFLICT" in _rules(only_text)
    assert "ASSY-INCOMPLETE" not in _rules(only_text)


def test_assembly_input_hygiene_huge_int_and_passive_values():
    # 重复 bom_items 不静默覆盖；数字 MPN 不当有效料号。
    items = [{"ref": "R1", "mpn": "SYNTH-R-10K", "value": "10k"},
             {"ref": "R1", "mpn": "OTHER", "value": "SYNTH-OTHER"},
             {"ref": "C1", "mpn": 123456, "value": "100nF"}]
    result = assembly_review.review_assembly(_base_assembly(bom_items=items))
    rules = _rules(result)
    assert "ASSY-BOM-ITEMS" in rules and "ASSY-MPN-INVALID" in rules

    # 空白 ref、非法 side/excluded 均不静默接受。
    bad_refs = assembly_review.review_assembly(_base_assembly(
        bom=["R1", " C1"]))
    assert bad_refs["status"] == "insufficient"
    assert "ASSY-SOURCE-REF" in _rules(bad_refs)
    bad_cond = assembly_review.review_assembly(_base_assembly(
        conditions={"side": "sideways", "variant": "A",
                    "excluded": [None]}))
    assert "ASSY-CONDITIONS" in _rules(bad_cond)

    # 10uF25V X7R / 470k0.1% 不是精确型号；通用值不误报。
    for value in ("10uF25V X7R", "470k0.1%", "10uF25V"):
        items = [{"ref": "R1", "mpn": "SYNTH-R-10K", "value": "10k"},
                 {"ref": "C1", "mpn": "", "value": value}]
        r = assembly_review.review_assembly(_base_assembly(bom_items=items))
        assert "ASSY-MPN-VALUE-MODEL" not in _rules(r), value

    # 超大 int placement 安全拒绝且保留独立已知红。
    huge = assembly_review.review_assembly(_base_assembly(
        approved_install=["R1", "C1", "U1"],
        placement_range_mm={"x_min": 0, "x_max": 10 ** 400,
                            "y_min": 0, "y_max": 10}))
    assert huge["status"] == "red"
    assert "ASSY-PLACEMENT" in _rules(huge)
    assert "ASSY-APPROVED-MISMATCH" in _rules(huge)


def _via(span):
    return {"x_mm": 0, "y_mm": 0, "hole_diameter_mm": 0.2,
            "layer_code": 1, "via_span": span}


def _pad(layer=15):
    return {"x_mm": 0, "y_mm": 0, "radius_mm": 1.0,
            "layer_code": layer}


def _run_span(pad_layer, span):
    return via_in_pad.check_via_in_pad(dict(
        pads=[_pad(pad_layer)], vias=[_via(span)],
        geometry_complete=True, layers=4))


def test_span_physical_order_and_contradictions_no_false_green_or_red():
    # 4 层物理层序 1/15/16/2：bottom blind 2→15 必覆盖 Inner16。
    bottom_blind = {"declared": "blind", "via_kind": "blind",
                    "span_unknown": False,
                    "start_layer_code": 2, "end_layer_code": 15}
    rows = _run_span(16, bottom_blind)
    red = [f for f in rows if f["rule_id"] == "PCB-VIA-IN-PAD"
           and f["level"] == "red"]
    assert red and red[0]["via_in_pad_count"] == 1

    # 异常 span 组合一律灰灯，不假红/假绿。
    bad_spans = (
        {"declared": "through", "via_kind": "through",
         "span_unknown": False, "start_layer_code": 15,
         "end_layer_code": 16},
        {"declared": "blind", "via_kind": "blind",
         "span_unknown": False, "start_layer_code": 1,
         "end_layer_code": 1},
        {"declared": "blind", "via_kind": "blind",
         "span_unknown": False, "start_layer_code": 1,
         "end_layer_code": 3},
        {"declared": "through", "via_kind": "blind",
         "span_unknown": False, "start_layer_code": 1,
         "end_layer_code": 15},
    )
    for span in bad_spans:
        rows = _run_span(1, span)
        assert rows and all(f["level"] == "unknown" for f in rows), span
    # 非铜 pad 层（丝印 3）不得与 via 配对，保持灰灯。
    rows = _run_span(3, {"declared": "through", "via_kind": "through",
                         "span_unknown": False})
    assert rows and all(f["level"] == "unknown" for f in rows)


def test_span_bottom_blind_2_to_16_excludes_untouched_inner15():
    # 4 层物理层序 1/15/16/2：bottom blind 2↔16 仅覆盖 2 与 16，
    # 不在 span 的 Inner15 不得假红；Inner16 与 Bottom2 仍在 span 内。
    span = {"declared": "blind", "via_kind": "blind",
            "span_unknown": False, "start_layer_code": 2,
            "end_layer_code": 16}
    for pad_layer, expect_red in ((15, False), (16, True), (2, True)):
        rows = _run_span(pad_layer, span)
        reds = [f for f in rows if f["rule_id"] == "PCB-VIA-IN-PAD"
                and f["level"] == "red"]
        assert bool(reds) is expect_red, (pad_layer, rows)


def test_span_malformed_bool_and_layer_count_out_of_range_stay_unknown():
    malformed = (
        {"declared": "blind", "via_kind": "blind",
         "span_unknown": False, "start_layer_code": True,
         "end_layer_code": 15},
        {"declared": "blind", "via_kind": "blind",
         "span_unknown": False, "start_layer_code": 1,
         "end_layer_code": False},
        {"declared": "through", "via_kind": "through",
         "span_unknown": False, "start_layer_code": 0,
         "end_layer_code": 2},
    )
    for span in malformed:
        rows = _run_span(1, span)
        assert rows and all(f["level"] == "unknown" for f in rows), span
    # 层数越界（1 或 33）不得猜层序；保持灰灯。
    span = {"declared": "blind", "via_kind": "blind",
            "span_unknown": False, "start_layer_code": 1,
            "end_layer_code": 15}
    for layers in (1, 33):
        rows = via_in_pad.check_via_in_pad(dict(
            pads=[_pad(15)], vias=[_via(span)],
            geometry_complete=True, layers=layers))
        assert rows and all(f["level"] == "unknown" for f in rows), layers
