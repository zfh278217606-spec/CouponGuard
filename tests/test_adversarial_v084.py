"""v0.84：对抗硬化第十轮（合成探针，只修真实复现）。

重点 v0.83 surface_finish：否定式身份变体、矛盾语义键
变体、丝印身份带明确键冒充、explicit+value 冲突被藏；
组合检查组+券入口形态与性能设界加回归断言。
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import couponguard
import surface_finish

BOARD = {"name": "t", "width_mm": 100, "height_mm": 62,
         "layers": 2, "solder_mask": "black",
         "surface_finish": "OSP", "board_thickness_mm": 1.6,
         "components": [{"name": "R1", "package": "0402"}]}


def _src(records, **kw):
    data = {"source_complete": True, "records": records}
    data.update(kw)
    return data


def _cand(records, **kw):
    return surface_finish.candidate_from_geometry(
        _src(records, **kw))


def test_negated_identity_variants_gray():
    # v0.83 曾给候选：否定式身份含表面处理子串冒充
    for name in ("没有表面处理", "表面处理不存在",
                 "表面处理已取消", "取消表面处理",
                 "未做表面处理", "表面处理未定",
                 "SurfaceFinishNone", "SurfaceFinishAbsent",
                 "SurfaceFinishDisabled",
                 "SurfaceFinishCancelled",
                 "SurfaceFinishInvalid", "SurfaceFinishFree",
                 "SurfaceFinishOff", "SurfaceFinishNA",
                 "AntiSurfaceFinish",
                 "DeprecatedSurfaceFinish"):
        cand = _cand([{"name": name, "finish": "ENIG"}])
        assert cand["status"] == "unknown", name
        assert cand["finish"] is None
    # 无铅是处理选项不是否定，不误伤
    cand = _cand([{"name": "无铅喷锡表面处理",
                   "finish": "无铅喷锡"}])
    assert cand["status"] == "candidate"
    assert cand["finish"] == "hasl_leadfree"
    cand = _cand([{"name": "SurfaceFinish", "finish": "化金"}])
    assert cand["finish"] == "enig"


def test_contradictory_semantic_keys_gray():
    # v0.83 曾给候选：矛盾语义键变体被静默忽略
    variants = [
        {"surface_finish": "ENIG", "has_surface_finish": False},
        {"surface_finish": "ENIG", "finish_exists": False},
        {"surface_finish": "ENIG",
         "surface_finish_exists": False},
        {"surface_finish": "ENIG", "finish_disabled": True},
        {"surface_finish": "ENIG",
         "surface_finish_disabled": True},
        {"surface_finish": "ENIG", "finish_removed": True},
        {"surface_finish": "ENIG", "no_surface_finish": True},
        {"surface_finish": "ENIG", "without_finish": True},
        {"surface_finish": "ENIG", "finish_none": True},
        {"surface_finish": "ENIG", "deprecated": True},
        {"surface_finish": "ENIG", "obsolete": True},
        {"surface_finish": "ENIG", "archived": True},
        {"surface_finish": "ENIG", "inactive": True},
    ]
    for entry in variants:
        assert _cand([entry])["status"] == "unknown", entry
    # 顶层矛盾标记变体同样灰灯
    for key in ("deprecated", "obsolete", "archived",
                "inactive", "cancelled", "void", "invalid"):
        cand = _cand([{"surface_finish": "ENIG"}], **{key: True})
        assert cand["status"] == "unknown", key
    # 非矛盾方向不误伤
    cand = _cand([{"surface_finish": "ENIG",
                   "deprecated": False,
                   "has_surface_finish": True,
                   "inactive": False}])
    assert cand["status"] == "candidate"
    assert cand["finish"] == "enig"


def test_silk_identity_with_explicit_key_gray():
    # 身份同时自认丝印/阻焊与表面处理，带明确
    # surface_finish 键曾绕过矛盾检查给候选
    variants = [
        {"name": "TopSilk", "type": "surface_finish",
         "surface_finish": "ENIG"},
        {"name": "SurfaceFinishSilk",
         "surface_finish": "ENIG"},
        {"name": "TopSolderMask", "type": "表面处理",
         "key": "surface_finish", "value": "ENIG"},
    ]
    for entry in variants:
        assert _cand([entry])["status"] == "unknown", entry
    # 仅丝印名挂表面处理属性（无表面处理身份自认）
    # 是属性证据，不误伤
    cand = _cand([{"name": "TopSilk",
                   "surface_finish": "ENIG"}])
    assert cand["status"] == "candidate"


def test_explicit_plus_value_conflict_not_hidden():
    # explicit 处理旁无 key 归属的 value 已知异值
    # 曾被静默忽略藏冲突
    cand = _cand([{"surface_finish": "ENIG", "value": "OSP"}])
    assert cand["status"] == "unknown"
    assert "conflicting_surface_finish" \
        in cand["unknown_reasons"]
    # 同值不误报；value 带 key 归属（color）不算证据
    cand = _cand([{"surface_finish": "ENIG", "value": "沉金"}])
    assert cand["status"] == "candidate"
    cand = _cand([{"surface_finish": "ENIG", "key": "color",
                   "value": "OSP"}])
    assert cand["status"] == "candidate"
    assert cand["finish"] == "enig"


def test_check_candidate_conflict_still_yellow_only():
    # 组合：候选冲突只黄灯，沉金费仍按声明 OSP 判绿，
    # 候选不喂券、不洗白、不定罪
    board = dict(BOARD, surface_finish_geometry=_src(
        [{"surface_finish": "沉金"}]))
    findings = couponguard.check(board)
    cand = [f for f in findings
            if f["rule_id"] == "BRD-FINISH-CANDIDATE"]
    assert [f["level"] for f in cand] == ["yellow"]
    assert cand[0]["coupon_impact"] == "unknown"
    enig = [f for f in findings
            if f["rule_id"] == "PCB-ENIG-FEE"]
    assert enig and all(f["level"] == "green" for f in enig)


def test_mcp_combo_checks_coupon_regression():
    # 组合检查组+券：合法组合可用，形态畸形明确
    # isError 不静默忽略（探针确认既有行为）
    board = dict(BOARD, surface_finish_geometry=_src(
        [{"surface_finish": "沉金"}]))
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
             "checks": "erc"}}},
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
    assert "BRD-FINISH-CANDIDATE" in text
    for rid in (3, 4, 5):
        assert results[rid].get("isError") is True, rid


def test_performance_bounds():
    # 字段总预算超限灰灯快速返回，不给残缺候选
    big = {"surface_finish": "ENIG",
           **{f"k{i}": i for i in range(999)}}
    start = time.time()
    cand = _cand([big] * 2000)
    assert cand["status"] == "unknown"
    assert "too_many_finish_fields" in cand["unknown_reasons"]
    assert time.time() - start < 5
    # 万级正常记录仍快且候选不变
    start = time.time()
    cand = _cand([{"surface_finish": "ENIG"}] * 10000)
    assert cand["status"] == "candidate"
    assert cand["source_count"] == 10000
    assert time.time() - start < 5


def test_forged_candidate_still_gray():
    good = _cand([{"surface_finish": "ENIG"}])
    for variant in (dict(good, finish=["enig"]),
                    dict(good, source_count=10001),
                    dict(good, feeds_coupon=True)):
        finding = surface_finish.candidate_finding(
            variant, "OSP")
        assert finding["level"] == "unknown", variant
