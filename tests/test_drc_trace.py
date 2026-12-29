"""官方 DRC 聚合桥 + 走线质量检查测试（v0.8）。

官方结果样本为构造的演示形态（真实格式待 dot 实机验证）；
stub 阈值为测试构造的 verified 阈值，不代表官方工艺阈值。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import drc_bridge
import trace


def _by_rule(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


# ------------------------------------------------------------- probe / 入口
def test_probe_unavailable_structured():
    probe = drc_bridge.probe_lceda(candidates=("couponguard-no-such-cmd",))
    assert probe["available"] is False
    assert probe["path"] is None and "未找到" in probe["reason"]


def test_check_official_unavailable_grey():
    probe = {"available": False, "path": None, "name": None,
             "reason": "PATH 中未找到 lceda-pro", "help_summary": "",
             "returncode": None}
    f = drc_bridge.check_official_drc(probe_result=probe)[0]
    assert f["level"] == "unknown"  # 灰灯阻断绿灯，不假装跑过
    assert "未运行官方 DRC" in f["detail"]
    assert f["source"] == "official"


def test_check_official_available_but_unverified_grey():
    probe = {"available": True, "path": "/usr/bin/lceda-pro",
             "name": "lceda-pro", "reason": "已找到",
             "help_summary": "usage...", "returncode": 0}
    f = drc_bridge.check_official_drc(probe_result=probe)[0]
    assert f["level"] == "unknown"
    assert f["reason"] == "OFFICIAL_DRC_INTERFACE_UNVERIFIED"
    assert "dot" in f["advice"]


# ----------------------------------------------------------------- 归一化
def test_normalize_list_form():
    raw = [{"type": "clearance", "message": "too close", "net": "GND",
            "layer": "Top", "x": 1.0, "y": 2.0},
           {"type": "short", "severity": "error", "net": "VBUS"}]
    out = drc_bridge.normalize_official_findings(raw)
    assert [f["rule_id"] for f in out] == \
        ["OFFICIAL-CLEARANCE", "OFFICIAL-SHORT"]
    assert all(f["level"] == "red" and f["source"] == "official"
               for f in out)
    assert "间距不足" in out[0]["item"] and "GND" in out[0]["detail"]
    assert out[0]["x_mm"] == 1.0 and out[0]["layer"] == "Top"
    assert "x_mm" not in out[1]  # 无坐标不编造


def test_normalize_dict_forms():
    for key in ("findings", "errors", "results"):
        out = drc_bridge.normalize_official_findings(
            {key: [{"category": "unconnected", "component": "U1"}]})
        assert out[0]["rule_id"] == "OFFICIAL-UNCONNECTED"
        assert "未连接" in out[0]["item"] and "U1" in out[0]["detail"]
    single = drc_bridge.normalize_official_findings(
        {"type": "acute angle", "severity": "warning",
         "position": [3, 4]})
    assert single[0]["rule_id"] == "OFFICIAL-ACUTE-ANGLE"
    assert single[0]["level"] == "yellow"
    assert single[0]["x_mm"] == 3.0


def test_normalize_unknown_category_keeps_original():
    out = drc_bridge.normalize_official_findings(
        [{"type": "weird-rule", "message": "something"}])
    assert out[0]["rule_id"] == "OFFICIAL-WEIRD-RULE"
    assert "weird-rule" in out[0]["item"]


def test_normalize_empty_green_unrecognized_grey():
    assert drc_bridge.normalize_official_findings([])[0]["level"] == "green"
    assert drc_bridge.normalize_official_findings(
        {"errors": []})[0]["level"] == "green"
    f = drc_bridge.normalize_official_findings({"nope": 1})[0]
    assert f["level"] == "unknown"  # 没看懂不当没问题


def test_check_official_with_raw():
    out = drc_bridge.check_official_drc(
        raw=[{"type": "clearance", "message": "x"}])
    assert out[0]["rule_id"] == "OFFICIAL-CLEARANCE"


# ------------------------------------------------------------------- 去重
def test_dedupe_official_wins():
    own = {"level": "yellow", "rule_id": "DFM-TRC-001",
           "item": "锐角拐弯 · A", "detail": "夹角 30°", "advice": "",
           "coupon_impact": "none", "category": "acute-angle",
           "layer": "Top", "x_mm": 5.001, "y_mm": 5.0}
    official = drc_bridge.normalize_official_findings(
        [{"type": "acute", "layer": "Top", "x": 5.0, "y": 5.0}])[0]
    out = drc_bridge.dedupe_findings([own, official])
    assert len(out) == 1 and out[0]["source"] == "official"
    # 官方在前同样只留官方
    out = drc_bridge.dedupe_findings([official, own])
    assert len(out) == 1 and out[0]["source"] == "official"


def test_dedupe_keeps_distinct_and_green():
    a = {"level": "red", "rule_id": "OFFICIAL-CLEARANCE", "item": "x",
         "detail": "", "advice": "", "coupon_impact": "none",
         "source": "official", "category": "clearance",
         "layer": "Top", "x_mm": 1, "y_mm": 1}
    b = dict(a, x_mm=9)  # 不同坐标不合并
    g = dict(a, level="green")
    out = drc_bridge.dedupe_findings([a, b, g, dict(g)])
    assert len(out) == 4


# ------------------------------------------------------------------- 锐角
def _trace_ir(points, **extra):
    ir = {"traces": [{"net": "A", "layer": "Top", "points": points}],
          "pads": [{"x_mm": points[0][0], "y_mm": points[0][1]},
                   {"x_mm": points[-1][0], "y_mm": points[-1][1]}]}
    ir.update(extra)
    return ir


def test_acute_135_ok_90_ok():
    f = _by_rule(trace.check_traces(
        _trace_ir([[0, 0], [10, 0], [11, 1]])), "DFM-TRC-001")[0]
    assert f["level"] == "green"  # 135° 正常
    f = _by_rule(trace.check_traces(
        _trace_ir([[0, 0], [10, 0], [10, 5]])), "DFM-TRC-001")[0]
    assert f["level"] == "green"  # 90° 不报


def test_acute_yellow_and_red():
    # 内夹角约 63° -> 黄
    f = _by_rule(trace.check_traces(
        _trace_ir([[0, 0], [10, 0], [9, 2]])), "DFM-TRC-001")[0]
    assert f["level"] == "yellow" and f["x_mm"] == 10
    # 内夹角约 11° -> 红
    f = _by_rule(trace.check_traces(
        _trace_ir([[0, 0], [10, 0], [5, 1]])), "DFM-TRC-001")[0]
    assert f["level"] == "red"


# ------------------------------------------------------------------- stub
def test_stub_missing_anchors_grey():
    ir = {"traces": [{"net": "A", "points": [[0, 0], [10, 0]]}]}
    f = _by_rule(trace.check_traces(ir), "DFM-TRC-002")[0]
    assert f["level"] == "unknown"
    assert f["reason"] == "MISSING_PAD_VIA_GEOMETRY"


def test_stub_unverified_grey_reports_length():
    ir = _trace_ir([[0, 0], [10, 0], [13, 0]])
    ir["pads"] = [{"x_mm": 0, "y_mm": 0}]  # 另一端悬空，端段 3mm
    f = _by_rule(trace.check_traces(ir), "DFM-TRC-002")[0]
    assert f["level"] == "unknown"
    assert f["reason"] == "UNVERIFIED_RULE"
    assert abs(f["measured_mm"] - 3.0) < 1e-9


def test_stub_verified_threshold():
    ir = _trace_ir([[0, 0], [10, 0], [13, 0]])
    ir["pads"] = [{"x_mm": 0, "y_mm": 0}]
    t = {"DFM-TRC-002": {"threshold_mm": 1.0, "verified": True,
                         "source": "测试构造"}}
    f = _by_rule(trace.check_traces(ir, t), "DFM-TRC-002")[0]
    assert f["level"] == "yellow"
    t["DFM-TRC-002"]["threshold_mm"] = 5.0
    f = _by_rule(trace.check_traces(ir, t), "DFM-TRC-002")[0]
    assert f["level"] == "green"


def test_stub_connected_endpoints_green():
    # 两端都在焊盘上 -> 无残桩
    f = _by_rule(trace.check_traces(
        _trace_ir([[0, 0], [10, 0]])), "DFM-TRC-002")[0]
    assert f["level"] == "green"
    # 端点与另一条走线端点重合（snap 内）-> 非悬空
    ir = {"traces": [{"net": "A", "points": [[0, 0], [10, 0]]},
                     {"net": "A", "points": [[10.0005, 0], [20, 0]]}],
          "pads": [{"x_mm": 0, "y_mm": 0}, {"x_mm": 20, "y_mm": 0}]}
    f = _by_rule(trace.check_traces(ir), "DFM-TRC-002")[0]
    assert f["level"] == "green"


# ------------------------------------------------------------------- 缩颈
def test_neck_yellow_and_ok():
    ir = _trace_ir([[0, 0], [10, 0], [20, 0]])
    ir["traces"][0]["segments"] = [{"width_mm": 1.0}, {"width_mm": 0.3}]
    f = _by_rule(trace.check_traces(ir), "DFM-TRC-003")[0]
    assert f["level"] == "yellow"  # 比值 0.3 < 0.5
    ir["traces"][0]["segments"] = [{"width_mm": 1.0}, {"width_mm": 0.6}]
    f = _by_rule(trace.check_traces(ir), "DFM-TRC-003")[0]
    assert f["level"] == "green"


def test_neck_whole_width_only_grey():
    ir = _trace_ir([[0, 0], [10, 0]])
    ir["traces"][0]["width_mm"] = 0.5
    f = _by_rule(trace.check_traces(ir), "DFM-TRC-003")[0]
    assert f["level"] == "unknown"
    assert f["reason"] == "MISSING_SEGMENT_WIDTHS"


# ----------------------------------------------------------------- 缺字段
def test_missing_traces_grey_empty_green():
    out = trace.check_traces({})
    assert len(out) == 1 and out[0]["level"] == "unknown"
    out = trace.check_traces({"traces": []})
    assert len(out) == 3 and all(f["level"] == "green" for f in out)
