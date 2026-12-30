"""v0.86：对抗硬化第十一轮（合成探针，只修真实复现）。

重点 v0.85 board_thickness：待定/未知类否定身份、矛盾
语义键变体、否定记录与有效记录并存被藏、层叠已删除/
模板层参与求和、嵌套层叠绕过字段预算；组合检查组+券
入口形态与性能设界加回归断言。
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import board_thickness
import couponguard

BOARD = {"name": "t", "width_mm": 100, "height_mm": 62,
         "layers": 2, "solder_mask": "black",
         "surface_finish": "OSP", "board_thickness_mm": 1.6,
         "components": [{"name": "R1", "package": "0402"}]}


def _src(records, **kw):
    data = {"source_complete": True, "records": records}
    data.update(kw)
    return data


def _cand(records, **kw):
    return board_thickness.candidate_from_geometry(
        _src(records, **kw))


def test_pending_unknown_identity_gray():
    # v0.85 曾给候选：待定/未知类身份含板厚子串冒充
    for name in ("板厚待定", "板厚未知", "板厚未确认",
                 "板厚缺失", "板厚为空", "板厚待确认",
                 "板厚未做", "板厚暂定", "层叠待定",
                 "BoardThicknessUnknown",
                 "BoardThicknessPending",
                 "BoardThicknessTBD",
                 "BoardThicknessMissing",
                 "BoardThicknessEmpty",
                 "BoardThicknessUnconfirmed",
                 "BoardThicknessNotSpecified",
                 "UnspecifiedBoardThickness",
                 "StackupUnknown"):
        cand = _cand([{"name": name, "thickness": 1.6,
                       "unit": "mm"}])
        assert cand["status"] == "unknown", name
        assert cand["thickness_mm"] is None
    # 正常身份不误伤
    cand = _cand([{"name": "板厚", "thickness": 1.6,
                   "unit": "mm"}])
    assert cand["status"] == "candidate"
    assert cand["thickness_mm"] == 1.6


def test_contradictory_semantic_keys_gray():
    # v0.85 曾给候选：矛盾语义键变体被静默忽略
    variants = [
        {"board_thickness_mm": 1.6,
         "has_board_thickness": False},
        {"board_thickness_mm": 1.6,
         "board_thickness_exists": False},
        {"board_thickness_mm": 1.6,
         "board_thickness_removed": True},
        {"board_thickness_mm": 1.6,
         "no_board_thickness": True},
        {"board_thickness_mm": 1.6,
         "without_board_thickness": True},
        {"board_thickness_mm": 1.6,
         "board_thickness_none": True},
        {"board_thickness_mm": 1.6,
         "thickness_unknown": True},
        {"board_thickness_mm": 1.6,
         "board_thickness_pending": True},
    ]
    for entry in variants:
        assert _cand([entry])["status"] == "unknown", entry
    # 顶层矛盾标记变体同样灰灯
    for key, val in (("has_board_thickness", False),
                     ("board_thickness_exists", False),
                     ("board_thickness_removed", True),
                     ("no_board_thickness", True),
                     ("board_thickness_unknown", True)):
        cand = _cand([{"board_thickness_mm": 1.6}],
                     **{key: val})
        assert cand["status"] == "unknown", key
    # 非矛盾方向不误伤
    cand = _cand([{"board_thickness_mm": 1.6,
                   "has_board_thickness": True,
                   "board_thickness_removed": False,
                   "board_thickness_unknown": False}])
    assert cand["status"] == "candidate"


def test_negated_record_not_hidden_by_valid():
    # 否定式板厚记录与有效记录并存曾被静默忽略，
    # 只报有效一侧候选藏冲突
    cand = _cand([{"board_thickness_mm": 1.6},
                  {"name": "NotBoardThickness",
                   "thickness": 2.0, "unit": "mm"}])
    assert cand["status"] == "unknown"
    cand = _cand([{"board_thickness_mm": 1.6},
                  ["ATTR", "id1", "p", "x", "y", "z", "w",
                   "not_board_thickness_mm", 2.0]])
    assert cand["status"] == "unknown"
    # 无关记录（单层铜厚）并存不误伤
    cand = _cand([{"board_thickness_mm": 1.6},
                  {"name": "TopLayer", "thickness": 0.035,
                   "unit": "mm"}])
    assert cand["status"] == "candidate"
    assert cand["thickness_mm"] == 1.6


def test_stackup_removed_template_layer_gray():
    # 已删除/模板层参与层叠求和曾冒充成品板厚
    for layer_name in ("RemovedCore", "TemplateCore",
                       "已删除芯层", "模板层"):
        cand = _cand([{"type": "stackup", "unit": "mm",
                       "layers": [
                           {"name": layer_name,
                            "thickness": 1.53},
                           {"name": "Top",
                            "thickness": 0.07}]}])
        assert cand["status"] == "unknown", layer_name
    # 介质芯层 is_copper=False 是正常层叠，不误伤
    cand = _cand([{"type": "stackup", "unit": "mm",
                   "layers": [
                       {"name": "Core", "thickness": 1.53,
                        "is_copper": False},
                       {"name": "Top", "thickness": 0.07}]}])
    assert cand["status"] == "candidate"
    assert cand["thickness_mm"] == 1.6


def test_check_candidate_conflict_still_yellow_only():
    # 组合：候选冲突只黄灯，券判定仍按声明板厚，
    # 候选不喂券、不洗白、不定罪
    board = dict(BOARD, board_thickness_geometry=_src(
        [{"board_thickness_mm": 2.0}]))
    findings = couponguard.check(board)
    cand = [f for f in findings
            if f["rule_id"] == "BRD-THICKNESS-CANDIDATE"]
    assert [f["level"] for f in cand] == ["yellow"]
    assert cand[0]["coupon_impact"] == "unknown"
    assert not any(f["level"] == "red" for f in cand)


def test_mcp_combo_checks_coupon_regression():
    # 组合检查组+券：合法组合可用，形态畸形明确
    # isError 不静默忽略（探针确认既有行为）
    board = dict(BOARD, board_thickness_geometry=_src(
        [{"board_thickness_mm": 2.0}]))
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "check_board", "arguments": {
             "board": board, "coupon": "osp",
             "checks": ["erc", "pour"]}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "check_board", "arguments": {
             "board": board, "coupon": "osp",
             "checks": [["erc"]]}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
         "params": {"name": "check_board", "arguments": {
             "board": board, "coupon": 123,
             "checks": ["erc"]}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call",
         "params": {"name": "check_board", "arguments": {
             "board": board, "coupon": "bogus",
             "checks": ["bogus"]}}},
    ]
    proc = subprocess.run(
        [sys.executable, str(ROOT / "mcp_server.py")],
        input="\n".join(json.dumps(r) for r in reqs),
        capture_output=True, text=True, timeout=60)
    results = {}
    for line in proc.stdout.splitlines():
        msg = json.loads(line)
        results[msg["id"]] = msg["result"]
    assert results[2].get("isError") is not True
    text = results[2]["content"][0]["text"]
    assert "BRD-THICKNESS-CANDIDATE" in text
    for rid in (3, 4, 5):
        assert results[rid].get("isError") is True, rid


def test_performance_bounds():
    # 嵌套层叠字段计入总预算：200 条×1600 层曾绕过
    # 预算逐层扫描约 3.5s 给候选，现超预算灰灯返回
    layers = [{"thickness": 0.001} for _ in range(1600)]
    records = [{"type": "stackup", "unit": "mm",
                "layers": layers} for _ in range(200)]
    start = time.time()
    cand = _cand(records)
    assert cand["status"] == "unknown"
    assert "too_many_thickness_fields" \
        in cand["unknown_reasons"]
    assert time.time() - start < 5
    # 万级正常记录仍快且候选不变
    start = time.time()
    cand = _cand([{"board_thickness_mm": 1.6}] * 10000)
    assert cand["status"] == "candidate"
    assert cand["source_count"] == 10000
    assert time.time() - start < 5


def test_forged_candidate_still_gray():
    good = _cand([{"board_thickness_mm": 1.6}])
    for variant in (dict(good, thickness_mm=[1.6]),
                    dict(good, source_count=1.0),
                    dict(good, unknown_reasons="x"),
                    dict(good, feeds_coupon=True)):
        finding = board_thickness.candidate_finding(
            variant, 1.6)
        assert finding["level"] == "unknown", variant
