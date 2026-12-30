"""v0.55 dot 回归（2026-12-30 03:00/03:30 回报 9f15e80/539476f）。

P0 真机反例：layer12=MULTI 多层不等于 NPTH，空网镀孔
曾被误判 NPTH（6 独立 PAD：4 镀孔、1 非镀槽、1 SMD
无孔，v0.49 报 NPTH=5、真值 1）。定版：PAD 下标 15
plated（1/0）、9 孔数组（旧 SLOT=[总长,槽宽]）、12/13
孔偏移、14 相对角；SMD 无孔旧数组 ROUND 0.03937mil
哨兵。plated 缺失/非法、非镀带网、未知孔型保灰，
geometry_complete 不得仅凭记录提取率假完整。
"""
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import eprj3_parser  # noqa: E402


def _pad(rid, number, layer, hole, plated, x=1000, y=500,
         angle=0, net="", offset=(0, 0), rel=0):
    return ["PAD", rid, 0, net, layer, number, x, y, angle,
            hole, ["ELLIPSE", 160, 180], [],
            offset[0], offset[1], rel, plated, 0,
            None, None, None, None, 0]


# dot 03:00 六 PAD 形态（S123 为脱敏原文，其余按报告参数）
ROWS = [
    _pad("r0", "R0", 12, ["ROUND", 40, 40], 1),
    _pad("r37", "R37", 12, ["ROUND", 40, 40], 1, angle=37),
    _pad("s37", "S37", 12, ["SLOT", 80, 25], 1, angle=37),
    ["PAD", "s123", 0, "", 12, "S123", 1450, 250, 123,
     ["SLOT", 90, 30], ["ELLIPSE", 160, 180], [],
     -9, 14, 25, 1, 0, None, None, None, None, 0],
    _pad("np", "NP", 12, ["SLOT", 100, 35], 0),
    _pad("smd", "SMD", 1, ["ROUND", 0.03937, 0.03937], 0),
]


def test_layer12_plated_not_npth():
    parsed = [eprj3_parser._parse_point_record(r, set())
              for r in ROWS]
    assert [p["pth"] for p in parsed] == \
        [True, True, True, True, False, False]
    assert [p["npth"] for p in parsed] == \
        [False, False, False, False, True, False]
    assert sum(p["npth"] for p in parsed) == 1
    assert parsed[0]["layer"] == "MULTI(多层,dot实测)"
    # SMD 哨兵：无孔，不计钻孔
    assert parsed[5]["hole_present"] is False
    assert parsed[5]["no_hole_sentinel"] is True
    assert "hole_diameter_mm" not in parsed[5]
    # SLOT 旧数组 [总长,槽宽]：90mil 长、30mil 宽（刀径）
    assert abs(parsed[3]["slot_length_mm"] - 90 * 0.0254) < 1e-9
    assert abs(parsed[3]["slot_width_mm"] - 30 * 0.0254) < 1e-9
    assert all(p["geometry_valid"] for p in parsed)
    assert not any(p["hole_classification_unknown"]
                   for p in parsed)


def test_slot_offset_endpoints_match_cam():
    # dot 官方 CAM S123 G85 端点 (mm)，容差 0.002mm
    p = eprj3_parser._parse_point_record(ROWS[3], set())
    cam = [(36.01006, 6.36840), (37.30249, 5.56081)]
    got = [tuple(e) for e in p["slot_endpoints_mm"]]
    for g in got:
        assert min(abs(g[0] - c[0]) + abs(g[1] - c[1])
                   for c in cam) < 0.002
    # 孔中心不等于铜中心（偏移 -9,14 mil 旋转 123°）
    assert abs(p["hole_x_mm"] - p["x_mm"]) > 0.1


def test_plated_missing_illegal_conflict_gray():
    missing = _pad("m", "M1", 12, ["ROUND", 40, 40], 1)[:12]
    illegal = _pad("i", "I1", 12, ["ROUND", 40, 40], 2)
    conflict = _pad("c", "C1", 12, ["ROUND", 40, 40], 0,
                    net="GND")
    square = _pad("q", "Q1", 12, ["SQUARE", 40, 40], 0)
    for row in (missing, illegal, conflict, square):
        p = eprj3_parser._parse_point_record(row, set())
        assert p["npth"] is False and p["pth"] is False
        assert p["hole_classification_unknown"] is True
        assert p["mounting_hole"] is False
    assert eprj3_parser._parse_point_record(
        conflict, set())["hole_issue"].startswith("plated=0")


def test_bundle_counts_and_geometry_complete(tmp_path):
    def ir_of(rows, name):
        path = tmp_path / name
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("project2.json",
                        json.dumps({"name": "V055"}))
            zf.writestr("documents/uuid-pcb", "\n".join(
                json.dumps(x) for x in
                [{"type": "DOCHEAD", "docType": "PCB"}] + rows))
        return eprj3_parser.parse_project(path)

    ir = ir_of(ROWS, "ok.epro")
    assert len(ir["npth_holes"]) == 1
    assert ir["stats"]["pad_hole_unknown"] == 0
    assert ir["geometry_complete"] is True
    bad = _pad("m", "M1", 12, ["ROUND", 40, 40], 1)[:12]
    ir2 = ir_of(ROWS + [bad], "bad.epro")
    assert ir2["stats"]["pad_hole_unknown"] == 1
    assert ir2["geometry_complete"] is False
    assert any(u["field"] == "pad_hole" for u in ir2["unknowns"])
