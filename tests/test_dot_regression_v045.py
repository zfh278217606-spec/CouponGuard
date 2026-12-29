"""v0.45 dot 回归（2026-12-29 21:16 HANDOFF v0.42 复跑）。

1. 真实 .epro 数组布局定版：PAD/LINE/VIA/POLY 原文记录
   （dot handoff-v039-results.json raw_real_arrays）必须提取，
   不再返回 None / 只剩首点；坐标 1 mil=0.0254mm。
2. 捷配拼版语义：{enabled: false} 是单板；拼版声明缺失/非法/
   冲突、板材/已用张数/会员状态缺失、已用张数非整数，
   一律灰灯不假绿（jiepei-panel-proof.json 对照）。
"""
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import coupons  # noqa: E402
import eprj3_parser  # noqa: E402

REAL_PAD = ["PAD", "e2", 0, "CG_TEST_A", 1, "A", 500, 500, 0,
            ["ROUND", 0.03937, 0.03937], ["ELLIPSE", 60, 60], [],
            0, 0, 0, 0, 0, None, None, None, None, 0]
REAL_LINE = ["LINE", "e5", 0, "CG_TEST_A", 1, 500, 500, 600, 500,
             1, 0]
REAL_VIA = ["VIA", "e245", 0, "LUX", "", 4119, 2455.8, 12, 24, 0,
            None, None, 0, []]
REAL_POLY = ["POLY", "e1", 0, "", 11, 10,
             [0, 0, "L", 0, 1181, 1575, 1181, 1575, 0, 0, 0], 0]


def test_real_pad_line_via_records_parse():
    pad = eprj3_parser._parse_point_record(REAL_PAD, {"CG_TEST_A"})
    assert pad["net"] == "CG_TEST_A" and pad["layer_code"] == 1
    assert pad["x_mm"] == 12.7 and pad["y_mm"] == 12.7
    assert pad["pad_diameter_mm"] == 1.524  # ELLIPSE 60 mil
    line = eprj3_parser._parse_line_record(REAL_LINE, {"CG_TEST_A"})
    assert line["net"] == "CG_TEST_A" and line["layer_code"] == 1
    assert line["points_units"] == [[500, 500], [600, 500]]
    via = eprj3_parser._parse_point_record(REAL_VIA, {"LUX"})
    assert via["net"] == "LUX"
    assert abs(via["x_mm"] - 104.6226) < 1e-6
    assert abs(via["y_mm"] - 62.37732) < 1e-6
    assert via["hole_diameter_mm"] == 0.3048
    assert via["pad_diameter_mm"] == 0.6096
    # VIA 层跨度未定版，不冒充 MultiLayer
    assert via["layer_code"] is None


def test_real_poly_path_all_points():
    pts = eprj3_parser._poly_points_units(REAL_POLY)
    assert pts == [(0.0, 0.0), (0.0, 1181.0), (1575.0, 1181.0),
                   (1575.0, 0.0), (0.0, 0.0)]


def test_real_epro_bundle_outline_and_geometry(tmp_path):
    lines = [
        {"type": "DOCHEAD", "docType": "PCB"},
        {"type": "CANVAS"},
        ["NET", "CG_TEST_A", None, None, 1, None, 0, None],
        REAL_POLY, REAL_PAD, REAL_LINE, REAL_VIA,
    ]
    path = tmp_path / "real.epro"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("project2.json", json.dumps({"name": "Real"}))
        zf.writestr("documents/uuid-pcb",
                    "\n".join(json.dumps(x) for x in lines))
    ir = eprj3_parser.parse_project(path)
    assert abs(ir["board"]["width_mm"] - 40.005) < 0.01
    assert abs(ir["board"]["height_mm"] - 29.997) < 0.01
    assert len(ir["pads"]) == 1 and len(ir["traces"]) == 1
    assert len(ir["vias"]) == 1
    assert ir["stats"]["unextracted_records"] == {}


def test_poly_arc_command_not_guessed(tmp_path):
    arc = ["POLY", "e9", 0, "", 11, 10,
           [0, 0, "A", 100, 100, 0, 0, 1, 200, 0], 0]
    assert eprj3_parser._poly_points_units(arc) == []


BASE = {"layers": 2, "order_amount_cny": 200, "quantity": 5,
        "board_category": "normal", "expiry_date": "2027-12-31",
        "panelization": False, "material": "FR4",
        "coupons_used_this_month": 0, "enterprise": False}


def test_jiepei_panel_semantics():
    assert coupons.match_coupon(BASE, "jiepei240")["level"] \
        == "green"
    # {enabled: false} 是显式单板，不得判拼版红
    f = coupons.match_coupon(
        dict(BASE, panelization={"enabled": False}), "jiepei240")
    assert f["level"] == "green"
    f = coupons.match_coupon(
        dict(BASE, panelization={"enabled": True}), "jiepei240")
    assert f["level"] == "red"
    # 缺失/非法/冲突一律灰
    for board in ({k: v for k, v in BASE.items()
                   if k != "panelization"},
                  dict(BASE, panelization="invalid"),
                  dict(BASE, panelization={}),
                  dict(BASE, is_panel=True),
                  dict(BASE, panelization={"enabled": False,
                                           "rows": 2})):
        f = coupons.match_coupon(board, "jiepei240")
        assert f["level"] == "unknown", board


def test_jiepei_missing_declarations_gray():
    for drop in ("material", "coupons_used_this_month",
                 "enterprise"):
        board = {k: v for k, v in BASE.items() if k != drop}
        f = coupons.match_coupon(board, "jiepei240")
        assert f["level"] == "unknown", drop
    # 未知板材不假设可用；已用张数须非负整数
    assert coupons.match_coupon(
        dict(BASE, material="ceramic"), "jiepei240")["level"] \
        == "unknown"
    assert coupons.match_coupon(
        dict(BASE, coupons_used_this_month=0.5),
        "jiepei240")["level"] == "unknown"
    # 已用 2 张：会员状态未知也已达上限
    board = dict(BASE, coupons_used_this_month=2)
    del board["enterprise"]
    assert coupons.match_coupon(board, "jiepei240")["level"] \
        == "red"
