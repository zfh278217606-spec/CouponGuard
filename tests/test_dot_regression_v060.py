"""v0.60 dot 回归（2026-12-30 09:30 回报 c6f4653，v0.55 复验）。

新增 P0：SMD 哨兵 plated=None/2 与 plated=true+null 孔
曾令 geometry_complete=true、pad_hole_unknown=0（字段
未知假完整）；3 无效 NPTH 混在确认候选计数；CAM
span=null 后两种冲突已知 span 错误合并 complete=true；
漏脚/同网错位仍 complete。P1：哑黑/哑黑色别名变灰。
"""
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cam_semantics  # noqa: E402
import couponguard  # noqa: E402
import eprj3_parser  # noqa: E402
import mcp_server  # noqa: E402


def _pad(rid, number, layer, hole, plated, net=""):
    return ["PAD", rid, 0, net, layer, number, 1000, 500, 0,
            hole, ["ELLIPSE", 160, 180], [], 0, 0, 0, plated, 0,
            None, None, None, None, 0]


SENTINEL = ["ROUND", 0.03937, 0.03937]


def test_sentinel_requires_plated_false():
    ok = eprj3_parser._parse_point_record(
        _pad("s", "SMD", 1, SENTINEL, 0), set())
    assert ok["no_hole_sentinel"] is True
    assert ok["geometry_valid"] is True
    assert ok["hole_classification_unknown"] is False
    for plated in (None, 2, 1):
        p = eprj3_parser._parse_point_record(
            _pad("s", "SMD", 1, SENTINEL, plated), set())
        assert p["geometry_valid"] is False, plated
        assert p["hole_classification_unknown"] is True
        assert p.get("no_hole_sentinel") is not True


def test_null_hole_plated_true_gray():
    for plated in (1, 0, None):
        p = eprj3_parser._parse_point_record(
            _pad("n", "N1", 1, None, plated), set())
        assert p["geometry_valid"] is False, plated
        assert p["hole_classification_unknown"] is True
        assert p["pth"] is False and p["npth"] is False


def test_bundle_geometry_not_false_complete(tmp_path):
    rows = [_pad("s", "SMD", 1, SENTINEL, None)]
    path = tmp_path / "v060.epro"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("project2.json", json.dumps({"name": "V060"}))
        zf.writestr("documents/uuid-pcb", "\n".join(
            json.dumps(x) for x in
            [{"type": "DOCHEAD", "docType": "PCB"}] + rows))
    ir = eprj3_parser.parse_project(path)
    assert ir["stats"]["pad_hole_unknown"] == 1
    assert ir["geometry_complete"] is False


def _drill(spans):
    return [{"name": f"f{i}", "kind": "pth", "holes": [
        {"x_mm": 10.0, "y_mm": 10.0, "diameter_mm": 0.3,
         "span": span}]} for i, span in enumerate(spans)]


def test_cam_span_null_does_not_swallow_conflict():
    for spans in ((None, [1, 2], [1, 15]),
                  ([1, 2], [1, 15], None),
                  ([1, 2], None, [1, 15])):
        r = cam_semantics.summarize_drill_files(_drill(spans))
        assert r["conflicts"] >= 1, spans
        assert r["complete"] is False
        assert r["geometry_complete"] is False
    # 同 span + null 正常合并；无预期孔数 coverage 不假绿
    r = cam_semantics.summarize_drill_files(
        _drill((None, [1, 2], [1, 2])))
    assert r["unique_holes"] == 1 and r["complete"] is True
    assert r["coverage_complete"] is False
    r2 = cam_semantics.summarize_drill_files(
        _drill((None, [1, 2])), expected_unique_holes=1)
    assert r2["coverage_complete"] is True
    assert r2["geometry_complete"] is True
    # 多一 VIA（预期 1 实际 2）coverage 不通过
    files = _drill(([1, 2],)) + [{"name": "via", "kind": "pth_via",
             "holes": [{"x_mm": 20.0, "y_mm": 10.0,
                        "diameter_mm": 0.3, "span": [1, 2]}]}]
    r3 = cam_semantics.summarize_drill_files(
        files, expected_unique_holes=1)
    assert r3["unique_holes"] == 2
    assert r3["coverage_complete"] is False


def test_flying_probe_missing_and_same_net_coords():
    native = {"U1.1": {"net": "GND", "x_mil": 100, "y_mil": 200},
              "U1.2": {"net": "VCC", "x_mil": 300, "y_mil": 200}}
    rows = [{"pin_name": "U1.1", "pin_no": 1, "net": "GND",
             "x_mil": 100, "y_mil": 200}]
    r = cam_semantics.classify_flying_probe(rows, {"GND"}, native)
    assert r["missing_pins"] == ["U1.2"]
    assert r["complete"] is False
    assert r["coverage_complete"] is False
    # 同网错位 1mil / 缺坐标不得 complete
    for bad in ({"x_mil": 101, "y_mil": 200},
                {"y_mil": 200}):
        rows2 = [{"pin_name": "U1.1", "pin_no": 1, "net": "GND",
                  **bad},
                 {"pin_name": "U1.2", "pin_no": 2, "net": "VCC",
                  "x_mil": 300, "y_mil": 200}]
        r2 = cam_semantics.classify_flying_probe(
            rows2, {"GND", "VCC"}, native)
        assert r2["coord_mismatches"] == ["U1.1"], bad
        assert r2["complete"] is False
        assert r2["geometry_complete"] is False
    # 全对：coverage + geometry 才 True
    rows3 = [{"pin_name": "U1.1", "pin_no": 1, "net": "GND",
              "x_mil": 100, "y_mil": 200},
             {"pin_name": "U1.2", "pin_no": 2, "net": "VCC",
              "x_mil": 300, "y_mil": 200}]
    r3 = cam_semantics.classify_flying_probe(
        rows3, {"GND", "VCC"}, native)
    assert r3["complete"] is True
    assert r3["coverage_complete"] is True
    assert r3["geometry_complete"] is True


def test_matte_black_aliases():
    for alias in ("哑黑", "哑黑色", "哑光黑", "matte black"):
        assert alias in couponguard._KNOWN_MASK_COLORS
        assert alias in mcp_server._MASK_ENUM
    assert mcp_server.SERVER_INFO["version"] == "1.99.77"
