"""v0.68 POUR 提取+孤岛灰灯骨架（合成样本）。

POUR/FILL/REGION 字段布局未逐字段定版（待 dot 真机
样本）：解析器防御性提取、冲突/畸形 unknown、几何恒
candidate 且 pours_complete=false；pour 检查几何不
完整恒灰灯 ERC-POUR-001，显式完整几何（合成 JSON）
才做连通图孤岛判定 ERC-POUR-002。以下均为合成构造，
非真实工程证据。
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import eprj3_parser
import pour

ROOT = Path(__file__).resolve().parent.parent
SQUARE_MIL = [[0, 0], [1000, 0], [1000, 1000], [0, 1000]]


def _epru_project(tmp_path, records, doc_type="PCB"):
    lines = [json.dumps({"type": "DOCHEAD", "docType": doc_type})]
    lines += [json.dumps(r) for r in records]
    path = tmp_path / "v068.epru"
    path.write_text("\n".join(lines), encoding="utf-8")
    return eprj3_parser.parse_project(path)


def test_epru_pour_positional_extracted_but_unverified(tmp_path):
    ir = _epru_project(tmp_path, [
        ["POUR", "p1", 0, "GND", 1, 10, SQUARE_MIL],
        ["REGION", "r1", 0, "", 1, 0,
         [[2000, 0], [3000, 0], [3000, 1000], [2000, 1000]]],
    ])
    by_id = {p["id"]: p for p in ir["pours"]}
    assert by_id["p1"]["status"] == "extracted"
    assert by_id["p1"]["net"] == "GND"
    assert by_id["p1"]["layer_code"] == 1
    assert by_id["p1"]["points_mm"][2] == [25.4, 25.4]
    # REGION 网络可缺，层+点列齐全即已提取
    assert by_id["r1"]["status"] == "extracted"
    # 布局未定版：几何恒 candidate，完整性恒 false
    assert ir["pours_complete"] is False
    assert all(p["geometry_complete"] is False
               and p["layout_unverified"] for p in ir["pours"])
    assert ir["stats"]["pours"] == 2
    assert ir["stats"]["pours_extracted"] == 2
    assert any(u["field"] == "pour_geometry" for u in ir["unknowns"])
    # 真实工程几何不完整：孤岛检查恒灰灯不假绿
    findings = pour.check_pour(ir)
    # v0.69 起几何不完整时 001 与 003（地回流）同灰
    assert [f["level"] for f in findings] == ["unknown", "unknown"]
    assert findings[0]["rule_id"] == "ERC-POUR-001"
    assert findings[1]["rule_id"] == "ERC-POUR-003"


def test_epru_pour_dict_tail_and_malformed_unknown(tmp_path):
    ir = _epru_project(tmp_path, [
        ["FILL", "f1", {"netName": "VCC", "layerId": 2,
                        "path": [0, 0, "L", 500, 0, 500, 500,
                                 0, 500]}],
        ["POUR", "p-bad", 0, "GND", 1, 10,
         [0, 0, "A", 100, 100]],          # 弧线命令未定版
        ["POUR", "p-nonnet", {"layerId": 1, "path": SQUARE_MIL}],
        ["POUR", "p-conflict", 0, "GND", 1, 10, SQUARE_MIL,
         {"net": "VCC"}],                  # 位置与显式键冲突
    ])
    by_id = {p["id"]: p for p in ir["pours"]}
    assert by_id["f1"]["status"] == "extracted"
    assert by_id["f1"]["net"] == "VCC"
    assert by_id["p-bad"]["status"] == "unknown"
    assert "malformed_points" in by_id["p-bad"]["unknown_reasons"] \
        or "missing_points" in by_id["p-bad"]["unknown_reasons"]
    assert by_id["p-nonnet"]["status"] == "unknown"
    assert "missing_net" in by_id["p-nonnet"]["unknown_reasons"]
    assert by_id["p-conflict"]["status"] == "unknown"
    assert "conflicting_net" in \
        by_id["p-conflict"]["unknown_reasons"]
    assert ir["stats"]["pours_unknown"] == 3
    # 提取率分母含 POUR/FILL，未提取按 0/n 计
    by_type = ir["stats"]["extraction_by_type"]
    assert by_type["POUR"] == {"extracted": 0, "total": 3,
                               "rate": 0.0}
    assert by_type["FILL"]["extracted"] == 1
    assert "POUR" in ir["stats"]["extraction_denominator"]


def test_legacy_native_pour_extracted(tmp_path):
    def line(rtype, rid, body):
        return json.dumps({"type": rtype, "id": rid,
                           "ticket": 1}) + "||" \
            + json.dumps(body) + "|"
    lines = [line("DOCHEAD", "head", {"docType": "PCB"}),
             line("POUR", "p1", {"net": "GND", "layerId": 1,
                                 "path": SQUARE_MIL,
                                 "holes": [[[100, 100], [200, 100],
                                             [200, 200],
                                             [100, 200]]]})]
    path = tmp_path / "v068.epcb2"
    path.write_text("\n".join(lines), encoding="utf-8")
    ir = eprj3_parser.parse_project(path)
    assert ir["pours"][0]["status"] == "extracted"
    assert ir["pours"][0]["holes_mm"][0][2] == [5.08, 5.08]
    assert ir["pours_complete"] is False


def test_no_pour_records_no_key(tmp_path):
    ir = _epru_project(tmp_path, [["NET", "n1", "GND"]])
    assert "pours" not in ir
    assert ir["stats"]["pours"] == 0
    findings = pour.check_pour(ir)
    assert findings[0]["level"] == "unknown"
    assert findings[0]["rule_id"] == "ERC-POUR-001"


def _board(pours, pads=(), vias=(), traces=()):
    return {"pours_complete": True, "pours": pours,
            "pads": list(pads), "vias": list(vias),
            "traces": list(traces)}


def _square(pid, net="GND", layer=1, x0=0, y0=0, size=10):
    return {"id": pid, "record_type": "POUR", "net": net,
            "layer_code": layer,
            "points_mm": [[x0, y0], [x0 + size, y0],
                          [x0 + size, y0 + size], [x0, y0 + size]]}


def test_island_yellow_and_anchored_green():
    board = _board(
        [_square("p1"), _square("p2", x0=20)],
        pads=[{"net": "GND", "x_mm": 5, "y_mm": 5,
               "layer_code": 1}])
    findings = [f for f in pour.check_pour(board)
                if f["rule_id"] == "ERC-POUR-002"]
    assert [f["level"] for f in findings] == ["yellow"]
    assert findings[0]["pour_id"] == "p2"
    board["vias"] = [{"net": "GND", "x_mm": 25, "y_mm": 5}]
    findings = [f for f in pour.check_pour(board)
                if f["rule_id"] == "ERC-POUR-002"]
    assert [f["level"] for f in findings] == ["green"]


def test_touching_pours_and_trace_bridge_anchor():
    # 同网同层搭接：p2 与有锚点的 p1 相接，不算孤岛
    board = _board(
        [_square("p1"), _square("p2", x0=10)],
        pads=[{"net": "GND", "x_mm": 5, "y_mm": 5,
               "layer_code": 1}])
    assert pour.check_pour(board)[0]["level"] == "green"
    # 走线桥接两块分离铜皮
    board = _board(
        [_square("p1"), _square("p2", x0=20)],
        pads=[{"net": "GND", "x_mm": 5, "y_mm": 5,
               "layer_code": 1}],
        traces=[{"net": "GND", "layer_code": 1,
                 "points": [[5, 5], [25, 5]]}])
    assert pour.check_pour(board)[0]["level"] == "green"
    # 异网焊盘/异层焊盘不算锚点
    board = _board(
        [_square("p1")],
        pads=[{"net": "VCC", "x_mm": 5, "y_mm": 5,
               "layer_code": 1},
              {"net": "GND", "x_mm": 5, "y_mm": 5,
               "layer_code": 2}])
    assert pour.check_pour(board)[0]["level"] == "yellow"


def test_hole_and_unknown_span_anchor_gray():
    pour_hole = _square("p1")
    pour_hole["holes_mm"] = [[[4, 4], [6, 4], [6, 6], [4, 6]]]
    board = _board([pour_hole],
                   pads=[{"net": "GND", "x_mm": 5, "y_mm": 5,
                          "layer_code": 1}])
    # 焊盘落在挖空内，不算锚点 -> 孤岛黄灯
    assert pour.check_pour(board)[0]["level"] == "yellow"
    # 盲埋孔 span 未知：锚点层待确认 -> 灰灯不猜
    board = _board(
        [_square("p1")],
        vias=[{"net": "GND", "x_mm": 5, "y_mm": 5,
               "via_span": {"span_unknown": True}}])
    findings = pour.check_pour(board)
    assert findings[0]["level"] == "unknown"
    assert findings[0]["rule_id"] == "ERC-POUR-002"


def test_incomplete_geometry_always_gray():
    # 未声明完整：几何再齐全也灰灯（真实工程口径）
    board = _board([_square("p1")],
                   pads=[{"net": "GND", "x_mm": 5, "y_mm": 5,
                          "layer_code": 1}])
    del board["pours_complete"]
    findings = pour.check_pour(board)
    assert findings[0]["level"] == "unknown"
    assert findings[0]["rule_id"] == "ERC-POUR-001"
    # 畸形条目/缺锚点字段：灰灯
    assert pour.check_pour({"pours": [42]})[0]["level"] == "unknown"
    board = _board([_square("p1")])
    del board["pads"]
    assert pour.check_pour(board)[0]["level"] == "unknown"
    assert pour.check_pour({})[0]["level"] == "unknown"
    assert pour.check_pour(None)[0]["level"] == "unknown"
    # 显式完整且无铜皮：绿
    board = _board([], pads=[])
    assert pour.check_pour(board)[0]["level"] == "green"


def test_cli_and_mcp_pour_group(tmp_path):
    board = {"width_mm": 50, "height_mm": 50, "layers": 2,
             "solder_mask": "green", "surface_finish": "OSP",
             "components": [], **_board(
                 [_square("p1")],
                 pads=[{"net": "GND", "x_mm": 5, "y_mm": 5,
                        "layer_code": 1}])}
    path = tmp_path / "board.json"
    path.write_text(json.dumps(board), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(path),
         "--checks", "pour", "--json"],
        capture_output=True, text=True, timeout=60)
    findings = json.loads(proc.stdout[proc.stdout.rfind("\n{") + 1:])[
        "findings"]
    assert any(f["rule_id"] == "ERC-POUR-002"
               and f["level"] == "green" for f in findings)
    import mcp_server
    resp = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {"board": board,
                                  "checks": ["pour"]}}})
    result = resp["result"]
    assert not result["isError"]
    payload = json.loads(result["content"][0]["text"])
    assert any(f["rule_id"] == "ERC-POUR-002"
               for f in payload["findings"])
