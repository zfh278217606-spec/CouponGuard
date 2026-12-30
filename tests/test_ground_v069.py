"""v0.69 地回流骨架 ERC-POUR-003（合成样本）。

仅显式完整几何判定：同名地网分割、挖空/REGION 切断、
参考平面缺失/地铺铜悬浮黄灯；AGND/DGND 分地不误报；
缝合过孔密度与窄颈宽度只报实测 measured，阈值未核对
不判定；几何不完整恒灰灯。以下均为合成构造，非真实
工程证据，POUR 字段布局待 dot 真机定版。
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pour

ROOT = Path(__file__).resolve().parent.parent


def _square(pid, net="GND", layer=1, x0=0, y0=0, w=10, h=10):
    return {"id": pid, "record_type": "POUR", "net": net,
            "layer_code": layer,
            "points_mm": [[x0, y0], [x0 + w, y0],
                          [x0 + w, y0 + h], [x0, y0 + h]]}


def _board(pours, pads=(), vias=(), traces=()):
    return {"pours_complete": True, "pours": pours,
            "pads": list(pads), "vias": list(vias),
            "traces": list(traces)}


def _ground(board):
    found = [f for f in pour.check_pour(board)
             if f["rule_id"] == "ERC-POUR-003"]
    assert len(found) == 1
    return found[0]


def _pad(net, x, y, layer=1):
    return {"net": net, "x_mm": x, "y_mm": y, "layer_code": layer}


def test_split_ground_same_layer_yellow():
    board = _board([_square("p1"), _square("p2", x0=20)],
                   pads=[_pad("GND", 5, 5), _pad("GND", 25, 5)])
    finding = _ground(board)
    assert finding["level"] == "yellow"
    assert finding["reason"] == "GROUND_RETURN_BOTTLENECK"
    assert "分割" in finding["detail"]
    # 搭接成一整块后不判分割
    board = _board([_square("p1"), _square("p2", x0=10)],
                   pads=[_pad("GND", 5, 5), _pad("GND", 15, 5)])
    assert _ground(board)["level"] == "green"


def test_region_cut_ground_yellow():
    region = {"id": "r1", "record_type": "REGION", "net": "",
              "layer_code": 1,
              "points_mm": [[9, -1], [11, -1], [11, 11], [9, 11]]}
    board = _board([_square("p1", w=20), region],
                   pads=[_pad("GND", 5, 5), _pad("GND", 15, 5)])
    finding = _ground(board)
    assert finding["level"] == "yellow"
    assert "切断" in finding["detail"]
    assert finding["measured"]["overlapping_region_count"] == 1
    assert finding["measured"]["raster_cell_mm"] > 0
    # REGION 在异层不切本层地铜
    region["layer_code"] = 2
    assert _ground(board)["level"] == "green"


def test_hole_neck_measured_only_green():
    # 挖空留 2mm 窄颈：连通不判黄，颈宽只报实测
    pour_hole = _square("p1", w=20)
    pour_hole["holes_mm"] = [[[9, 2], [11, 2], [11, 10], [9, 10]]]
    board = _board([pour_hole],
                   pads=[_pad("GND", 5, 5), _pad("GND", 15, 5)])
    finding = _ground(board)
    assert finding["level"] == "green"
    neck = finding["measured"]["neck_width_mm_approx"]
    assert 1.0 < neck < 3.0
    assert finding["measured"]["thresholds_verified"] is False
    assert "阈值未核对" in finding["detail"]


def test_reference_plane_missing_yellow():
    board = _board(
        [_square("p1", net="VCC")], pads=[_pad("VCC", 5, 5)],
        traces=[{"net": "SDA", "layer_code": 1,
                 "points": [[0, 0], [20, 0]]}])
    finding = _ground(board)
    assert finding["level"] == "yellow"
    assert finding["reason"] == "GROUND_REFERENCE_MISSING"
    # 无铜皮但有信号走线同样判参考平面缺失
    board = _board([], traces=[{"net": "SDA", "layer_code": 1,
                                 "points": [[0, 0], [20, 0]]}])
    assert _ground(board)["level"] == "yellow"
    # 无地铺铜且无走线数据：灰灯不假绿不误报
    board = _board([_square("p1", net="VCC")],
                   pads=[_pad("VCC", 5, 5)])
    assert _ground(board)["level"] == "unknown"


def test_agnd_dgnd_split_not_yellow():
    board = _board([_square("p1", net="AGND"),
                    _square("p2", net="DGND", x0=20)],
                   pads=[_pad("AGND", 5, 5), _pad("DGND", 25, 5)])
    finding = _ground(board)
    assert finding["level"] == "green"
    assert finding["measured"]["ground_nets"] == ["AGND", "DGND"]


def test_cross_layer_stitching_measured():
    board = _board([_square("p1", layer=1),
                    _square("p2", layer=2)],
                   pads=[_pad("GND", 2, 2, 1), _pad("GND", 8, 8, 2)])
    # 跨层地铜无缝合过孔：分割黄灯
    assert _ground(board)["level"] == "yellow"
    board["vias"] = [{"net": "GND", "x_mm": 5, "y_mm": 5}]
    finding = _ground(board)
    assert finding["level"] == "green"
    measured = finding["measured"]
    assert measured["stitching_via_count"] == 1
    # 面积和 200mm²=2cm²，密度 0.5 个/cm²，只报实测
    assert measured["stitching_density_per_cm2"] == 0.5
    assert measured["stitching_mean_spacing_mm_approx"] > 0
    assert "仅报实测" in finding["detail"]
    # span 未知的过孔不计缝合、分割仍黄
    board["vias"] = [{"net": "GND", "x_mm": 5, "y_mm": 5,
                      "via_span": {"span_unknown": True}}]
    finding = _ground(board)
    assert finding["level"] == "yellow"
    assert finding["measured"]["stitching_via_count"] == 0
    assert finding["measured"]["stitching_via_uncertain_count"] == 1


def test_floating_ground_and_ground_net_variants():
    board = _board([_square("p1", net="PGND")],
                   traces=[{"net": "SDA", "layer_code": 1,
                            "points": [[0, 0], [20, 0]]}])
    finding = _ground(board)
    assert finding["level"] == "yellow"
    assert "悬浮" in finding["detail"]
    # 0V 认地网，有锚点绿
    board = _board([_square("p1", net="0V")],
                   pads=[_pad("0V", 5, 5)])
    assert _ground(board)["level"] == "green"


def test_incomplete_geometry_always_gray():
    board = _board([_square("p1")], pads=[_pad("GND", 5, 5)])
    del board["pours_complete"]
    finding = _ground(board)
    assert finding["level"] == "unknown"
    assert finding["reason"] == "GROUND_GEOMETRY_UNVERIFIED"
    assert "measured" not in finding
    assert _ground({})["level"] == "unknown"
    assert _ground(None)["level"] == "unknown"
    assert _ground({"pours": [42]})["level"] == "unknown"
    # 锚点字段缺失灰灯
    board = _board([_square("p1")])
    del board["pads"]
    assert _ground(board)["level"] == "unknown"
    # 显式完整且无铜皮无走线：绿（无可判）
    assert _ground(_board([], pads=[]))["level"] == "green"


def test_uncertain_anchor_layer_gray():
    board = _board(
        [_square("p1")],
        vias=[{"net": "GND", "x_mm": 5, "y_mm": 5,
               "via_span": {"span_unknown": True}}],
        traces=[{"net": "SDA", "layer_code": 1,
                 "points": [[0, 0], [20, 0]]}])
    finding = _ground(board)
    assert finding["level"] == "unknown"
    assert finding["reason"] == "GROUND_RETURN_UNKNOWN"


def test_cli_and_mcp_ground_group(tmp_path):
    board = {"width_mm": 50, "height_mm": 50, "layers": 2,
             "solder_mask": "green", "surface_finish": "OSP",
             "components": [], **_board(
                 [_square("p1"), _square("p2", x0=20)],
                 pads=[_pad("GND", 5, 5), _pad("GND", 25, 5)])}
    path = tmp_path / "board.json"
    path.write_text(json.dumps(board), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(path),
         "--checks", "pour", "--json"],
        capture_output=True, text=True, timeout=60)
    findings = json.loads(proc.stdout[proc.stdout.rfind("\n{") + 1:])[
        "findings"]
    assert any(f["rule_id"] == "ERC-POUR-003"
               and f["level"] == "yellow" for f in findings)
    import mcp_server
    resp = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {"board": board,
                                  "checks": ["pour"]}}})
    result = resp["result"]
    assert not result["isError"]
    payload = json.loads(result["content"][0]["text"])
    assert any(f["rule_id"] == "ERC-POUR-003"
               for f in payload["findings"])
