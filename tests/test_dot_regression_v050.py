"""v0.50 dot 回归（2026-12-30 00:00 回报 74dccfd）。

dot v0.49 复验：四项修复实测通过（201/201 位号与官方
网表零差、6 NPTH 与 CAM 一致、unextracted 与 by_type
一致、ARC 灰灯），新反例：MH 编号的 ROUND 缺尺寸/负
尺寸与 SLOT 零宽仍标 mounting_hole 且提取率 100%，
几何校验失败须显式标 unknown/invalid，SLOT 参数含义
须真实 CAM 验证不能猜。样本为 dot 证据
v049-npth-invalid-diameter.json 的合成记录形态。
"""
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import eprj3_parser  # noqa: E402
import panel  # noqa: E402


def _pad(rid, number, x, hole):
    return ["PAD", rid, 0, "", 12, number, x, 100, 0, hole,
            ["ELLIPSE", 125.9843, 125.9843], [],
            0, 0, 0, 0, 0]


ROWS = [
    _pad("h1", "MH1", 100, ["ROUND"]),
    _pad("h2", "MH2", 200, ["ROUND", -1, -1]),
    _pad("h3", "MH3", 300, ["ROUND", 125.9843, 125.9843]),
    _pad("h4", "MH4", 400, ["SLOT", 0, 160]),
]


def test_invalid_geometry_not_mounting():
    parsed = [eprj3_parser._parse_point_record(r, set()) for r in ROWS]
    assert [p["npth"] for p in parsed] == [True] * 4
    assert [p["geometry_valid"] for p in parsed] == \
        [False, False, True, False]
    assert [p["mounting_hole"] for p in parsed] == \
        [False, False, True, False]
    assert [p["hole_purpose"] for p in parsed] == \
        ["unknown", "unknown", "mounting", "unknown"]
    assert all("geometry_issue" in p for p in parsed
               if not p["geometry_valid"])
    assert abs(parsed[2]["hole_diameter_mm"] - 3.2) < 0.001


def test_round_unequal_or_zero_dims_invalid():
    for hole in (["ROUND", 100, 50], ["ROUND", 0, 0],
                 ["ROUND", "3.2", "3.2"], ["SLOT", 100, 200]):
        p = eprj3_parser._parse_point_record(
            _pad("hx", "MH9", 100, hole), set())
        assert p["geometry_valid"] is False
        assert p["mounting_hole"] is False


def test_bundle_counts_and_unknowns(tmp_path):
    path = tmp_path / "v050.epro"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("project2.json", json.dumps({"name": "V050"}))
        zf.writestr("documents/uuid-pcb", "\n".join(
            json.dumps(x) for x in
            [{"type": "DOCHEAD", "docType": "PCB"}] + ROWS))
    ir = eprj3_parser.parse_project(path)
    # v0.60 语义：声明 4、确认有效 1（无效不混确认计数）
    assert len(ir["npth_declared_holes"]) == 4
    assert len(ir["npth_holes"]) == 1
    assert ir["stats"]["npth_declared"] == 4
    assert ir["stats"]["npth_valid"] == 1
    assert [h["id"] for h in ir["mounting_holes"]] == ["h3"]
    assert ir["stats"]["npth_invalid_geometry"] == 3
    assert any(u["field"] == "npth_geometry" for u in ir["unknowns"])


def test_panel_invalid_geometry_gray_not_green():
    ir = {"board": {"width_mm": 100, "height_mm": 100},
          "mounting_holes": [
              {"x_mm": 5, "y_mm": 5, "diameter_mm": 3.2,
               "geometry_valid": False}]}
    findings = panel._check_mounting(ir, {})
    assert findings[0]["level"] == "unknown"
