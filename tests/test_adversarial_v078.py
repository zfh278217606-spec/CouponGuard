#!/usr/bin/env python3
"""v0.78 对抗硬化第七轮回归（合成探针实证后修复）。

1. 板框大偏移坐标鞋带公式灾难性抵消：1e14 偏移的
   100x50 矩形面积曾算成 2.2e12、1e12 偏移误判退化。
   平移到包围盒原点后面积/自交正确。
2. 全角键绕冲突：点 {"x":0,"ｘ":999}、顶层 ｕｎｉｔ/
   ｐｏｉｎｔｓ 曾被静默忽略照常给候选。键归一后冲突灰。
3. has_arc="true"/1 曾被吞照常给候选；假值字符串不误报。
4. 亚微米板面积四舍五入 0.0 曾报自洽不过的 candidate。
5. 伪造候选周长 0.001mm / 三角形面积=包围盒曾复核
   通过静默放行。周长下界 sqrt(2)*(宽+高)、三角形
   面积上界包围盒一半。
6. 细分直边万级点自交审查超预算降灰且慢（2 万点
   2.9s）；共线压缩后细分矩形正常候选。点数设界
   100 万，超限灰不逐点解析。
7. 组合参数静默忽略：CLI --coupon-expiry 无 --coupon、
   --coupons 与输入并传曾退出 0/吞参数；MCP 未知顶层
   键、coupon_expiry 无 coupon、board+path 同传曾静默
   忽略。现明确报错；MCP coupon_expiry 真正生效，
   与板内到期日冲突走双字段灰灯不覆盖。
"""
import json
import os
import tempfile
import time

import board_outline as bo
import couponguard
import mcp_server

RECT = [[0, 0], [100, 0], [100, 50], [0, 50]]


def _cand(points, **kw):
    data = {"points": points, "geometry_complete": True,
            "coordinate_unit": "mm"}
    data.update(kw)
    return bo.candidate_from_geometry(data)


def test_large_offset_area_not_cancelled():
    for off in (1e12, 1e14):
        cand = _cand([[x + off, y + off] for x, y in RECT])
        assert cand["status"] == "candidate", (off, cand)
        assert cand["width_mm"] == 100 and cand["height_mm"] == 50
        assert cand["area_mm2"] == 5000, (off, cand)
        assert bo.candidate_finding(cand, 100, 50) is None


def test_fullwidth_keys_conflict_not_ignored():
    pts = [{"x": 0, "ｘ": 999, "y": 0}, {"x": 100, "y": 0},
           {"x": 100, "y": 50}, {"x": 0, "y": 50}]
    assert _cand(pts)["status"] == "unknown"
    cand = bo.candidate_from_geometry(
        {"points": RECT, "geometry_complete": True,
         "coordinate_unit": "mm", "ｕｎｉｔ": "mil"})
    assert cand["status"] == "unknown"
    assert "coordinate_unit_conflict" in cand["unknown_reasons"]
    cand = bo.candidate_from_geometry(
        {"points": RECT,
         "ｐｏｉｎｔｓ": [[0, 0], [999, 0], [999, 50], [0, 50]],
         "geometry_complete": True, "coordinate_unit": "mm"})
    assert cand["status"] == "unknown"
    # 全角键单独使用同口径可用（归一不是拒绝）
    cand = bo.candidate_from_geometry(
        {"ｐｏｉｎｔｓ": RECT, "geometry_complete": True,
         "ｃｏｏｒｄｉｎａｔｅ＿ｕｎｉｔ": "mm"})
    assert cand["status"] == "candidate", cand


def test_has_arc_string_flag():
    for val in ("true", "yes", 1, "是"):
        cand = _cand(RECT, has_arc=val)
        assert cand["status"] == "unknown", val
    for val in ("false", "no", 0, False):
        cand = _cand(RECT, has_arc=val)
        assert cand["status"] == "candidate", val


def test_tiny_area_rounding_not_candidate():
    cand = _cand([[0, 0], [0.0004, 0], [0.0004, 0.0004],
                  [0, 0.0004]])
    assert cand["status"] == "unknown"
    assert cand["area_mm2"] is None


def test_forged_perimeter_and_triangle_area_rejected():
    fake = dict(_cand(RECT), perimeter_mm=0.001)
    finding = bo.candidate_finding(fake, 100, 50)
    assert finding is not None and finding["level"] == "unknown"
    fake = dict(_cand(RECT), point_count=3, area_mm2=5000)
    finding = bo.candidate_finding(fake, 100, 50)
    assert finding is not None and finding["level"] == "unknown"
    # 真三角形候选不误伤
    cand = _cand([[0, 0], [100, 0], [0, 50]])
    assert cand["status"] == "candidate"
    assert bo.candidate_finding(cand, 100, 50) is None


def test_subdivided_rectangle_fast_candidate():
    n = 20000
    pts = ([[i * 100 / (n // 4), 0] for i in range(n // 4)]
           + [[100, i * 50 / (n // 4)] for i in range(n // 4)]
           + [[100 - i * 100 / (n // 4), 50]
              for i in range(n // 4)]
           + [[0, 50 - i * 50 / (n // 4)]
              for i in range(n // 4)])
    start = time.time()
    cand = _cand(pts)
    assert time.time() - start < 2.0
    assert cand["status"] == "candidate", cand["unknown_reasons"]
    assert cand["width_mm"] == 100 and cand["height_mm"] == 50


def test_too_many_points_gray():
    cand = _cand([[0, 0]] * (bo._MAX_POINTS + 1))
    assert cand["status"] == "unknown"
    assert "too_many_points" in cand["unknown_reasons"]


def _board_file(board):
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(board, f)
    return path


def test_cli_combo_params_not_silently_ignored():
    path = _board_file({"width_mm": 100, "height_mm": 100})
    try:
        assert couponguard.main(
            [path, "--coupon-expiry", "2020-01-01"]) == 2
        assert couponguard.main(["--coupons", path]) == 2
        assert couponguard.main(
            ["--coupons", "--coupon", "osp"]) == 2
        assert couponguard.main(["--coupons"]) == 0
    finally:
        os.unlink(path)


def test_mcp_combo_params_not_silently_ignored():
    board = {"width_mm": 100, "height_mm": 100, "layers": 2,
             "solder_mask": "green", "surface_finish": "OSP",
             "quantity": 5, "eda_native": True}
    for args in ({"board": board, "check": ["erc"]},
                 {"board": board, "coupon_expiry": "2020-01-01"},
                 {"board": board, "path": "x.json"}):
        result = mcp_server._call_check_board(args, None)
        assert result.get("isError"), args
    # coupon_expiry 真正生效：过期红灯
    result = mcp_server._call_check_board(
        {"board": board, "coupon": "osp",
         "coupon_expiry": "2020-01-01"}, None)
    assert not result.get("isError")
    payload = json.loads(result["content"][0]["text"])
    coupon = [f for f in payload["findings"]
              if f["rule_id"] == "COUPON-OSP"]
    assert coupon and coupon[0]["level"] == "red", coupon
    # 与板内到期日冲突不覆盖：灰灯待确认
    conflict = dict(board, expiry_date="2099-01-01")
    result = mcp_server._call_check_board(
        {"board": conflict, "coupon": "osp",
         "coupon_expiry": "2020-01-01"}, None)
    payload = json.loads(result["content"][0]["text"])
    coupon = [f for f in payload["findings"]
              if f["rule_id"] == "COUPON-OSP"]
    assert coupon and coupon[0]["level"] == "unknown", coupon
