"""v0.70 对抗硬化第三轮（pour/SYMBOL/cli_bridge/
real_samples 新模块畸形输入、组合券、HTML 注入、退出码）。

只修真实复现的问题：
1. pour 非铜层（丝印层 3/层 99）铺铜曾被锚定判绿，
   过孔 span 1.5/2.9 曾截断成 {1,2} 假锚定
2. pour 垃圾 pads/vias/traces 条目被静默丢弃照样全绿
   （空铜皮+畸形信号走线曾判「无地回流可判」绿）
3. 超大整数（10**400）坐标/板框/价格曾 OverflowError
   崩溃（pour/coupons/couponguard/html/order_params）
4. cli_bridge 畸形入参（candidates/environ/timeout
   形态非法）曾崩溃，违「永不抛异常」承诺
5. real_samples 重复 sample_id/重复标注 rule 曾刷大
   指标分母，垃圾 findings 条目静默忽略后照常计分，
   样本名竖线/换行/尖括号拆 Markdown 表注入 HTML
6. html bill snapshot_status 非 dict 曾崩溃，
   free_possible=1 曾因 1==True 洗成「可纯白嫖」
7. 组合券：OSP 板框写了但畸形（字符串/NaN）曾判绿；
   expiry_date=None 遮住 coupon_expiry_date 过期日；
   SMT components=[None]、3D 负数/NaN 尺寸、捷配禁用
   字段写 "true"、板材两处冲突曾判绿
8. SYMBOL 隐藏判定冲突/畸形曾先到先得判 extracted，
   同符号 PIN id 重复双双 extracted，join 引用多处
   冲突先到先得，畸形 components/pins 曾崩溃
"""
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cli_bridge
import couponguard
import coupons
import eprj3_parser
import html_report
import pour
from benchmark import real_samples as rs

HUGE = 10 ** 400
_BASE = {"layers": 2, "width_mm": 50, "height_mm": 50,
         "quantity": 5, "solder_mask": "green",
         "surface_finish": "OSP", "via_in_pad": False,
         "board_thickness_mm": 1.6,
         "eda_native": True, "is_panel": False}
_SQUARE = [[0, 0], [10, 0], [10, 10], [0, 10]]


def _pour_ir(**kw):
    board = {"pours_complete": True,
             "pours": [{"id": "p1", "net": "GND",
                        "layer_code": 1, "points_mm": _SQUARE}],
             "pads": [{"net": "GND", "x_mm": 5, "y_mm": 5,
                       "layer_code": 1}],
             "vias": [], "traces": []}
    board.update(kw)
    return board


def _levels(findings):
    return [(f["rule_id"], f["level"]) for f in findings]


def test_pour_non_copper_layer_and_float_span_not_green():
    for layer in (3, 99, 0, -1):
        out = pour.check_pour(_pour_ir(pours=[
            {"id": "p1", "net": "GND", "layer_code": layer,
             "points_mm": _SQUARE}]))
        assert all(lv == "unknown" for _, lv in _levels(out)), layer
    out = pour.check_pour(_pour_ir(
        pads=[], vias=[{"net": "GND", "x_mm": 5, "y_mm": 5,
                        "via_span": {"start_layer_code": 1.5,
                                     "end_layer_code": 2.9}}]))
    assert _levels(out)[0] == ("ERC-POUR-002", "unknown")
    # 正常铜层+正常 span 仍绿（不误杀）
    out = pour.check_pour(_pour_ir(
        pads=[], vias=[{"net": "GND", "x_mm": 5, "y_mm": 5,
                        "via_span": {"start_layer_code": 1,
                                     "end_layer_code": 2}}]))
    assert _levels(out) == [("ERC-POUR-002", "green"),
                            ("ERC-POUR-003", "green")]


def test_pour_garbage_anchors_traces_gray():
    out = pour.check_pour(_pour_ir(
        pads=[{"net": "GND", "x_mm": 5, "y_mm": 5,
               "layer_code": 1}, None, 42],
        vias=["x"], traces=[{"net": "SIG"}]))
    assert all(lv == "unknown" for _, lv in _levels(out))
    # 空铜皮 + 畸形信号走线：不再「无地回流可判」绿
    out = pour.check_pour({"pours_complete": True, "pours": [],
                           "traces": [{"net": "SIG",
                                       "points": "bad"}]})
    assert all(lv == "unknown" for _, lv in _levels(out))
    # 超大整数坐标灰灯不崩
    out = pour.check_pour(_pour_ir(pours=[
        {"id": "p1", "net": "GND", "layer_code": 1,
         "points_mm": [[0, 0], [HUGE, 0], [10, 10], [0, 10]]}]))
    assert all(lv == "unknown" for _, lv in _levels(out))
    # 锚点网络名带空白与地回流同口径，不误报孤岛
    out = pour.check_pour(_pour_ir(pads=[
        {"net": " GND ", "x_mm": 5, "y_mm": 5, "layer_code": 1}]))
    assert _levels(out)[0] == ("ERC-POUR-002", "green")


def test_cli_bridge_malformed_never_crashes():
    assert cli_bridge.find_lceda_pro(
        candidates=[None, 42], search_paths=[],
        environ={})["path"] is None
    assert cli_bridge.find_lceda_pro(
        candidates=["nope-xyz"], search_paths=[None, 42],
        environ=[])["path"] is None
    assert cli_bridge.find_lceda_pro(
        environ={"COUPONGUARD_LCEDA_PRO": 42})["path"] is None
    # 字符串候选按单个命令名，不拆字符
    found = cli_bridge.find_lceda_pro(
        candidates="python3", search_paths=[], environ={})
    assert found["path"] and "python3" in found["path"]
    for timeout in ("x", -1, 0, float("nan"), float("inf"), True):
        probe = cli_bridge.probe_official_cli(
            candidates=["python3"], search_paths=[], environ={},
            timeout=timeout)
        assert probe["available"] is False, timeout
    finding = cli_bridge.check_official_cli(
        candidates=[None], search_paths=[None], environ=[])
    assert finding[0]["level"] == "unknown"


def _sample(**kw):
    sample = {"sample_id": "s1", "name": "n", "source": "own",
              "source_category": "own",
              "desensitization_status": "desensitized",
              "annotated_issues": [
                  {"rule_id": "R1", "expected_level": "red",
                   "description": "d"}],
              "expected_worst_level": "red",
              "findings": [{"rule_id": "R1", "level": "red"}],
              "parse_ok": True}
    sample.update(kw)
    return sample


def test_real_samples_duplicates_and_garbage_rejected():
    metrics = rs.compute_real_metrics([_sample(), _sample()])
    assert metrics["sample_count"] == 1 and metrics["tp"] == 1
    assert metrics["rejected"]
    dup = _sample(annotated_issues=[
        {"rule_id": "R1", "expected_level": "red",
         "description": "d"}] * 3)
    assert rs.compute_real_metrics([dup])["sample_count"] == 0
    garbage = _sample(findings=[None, 42, {"level": "RED"}])
    metrics = rs.compute_real_metrics([garbage])
    assert metrics["sample_count"] == 0 and not metrics["established"]
    green_issue = _sample(annotated_issues=[
        {"rule_id": "R1", "expected_level": "green",
         "description": "d"}])
    assert rs.compute_real_metrics([green_issue])["sample_count"] == 0
    # 正常样本仍计分
    assert rs.compute_real_metrics([_sample()])["tp"] == 1


def test_real_samples_markdown_escape_and_out_md_error():
    md = rs.render_markdown(
        [_sample(name="a|b\n<script>alert(1)</script>")])
    assert "<script>" not in md and "a\\|b" in md
    with contextlib.redirect_stderr(io.StringIO()):
        assert rs.main(["--out-md", tempfile.gettempdir()]) == 2


def test_html_malformed_bill_and_free_possible():
    html = html_report.render_html(
        [], bill={"lines": [{"item": "x"}],
                  "snapshot_status": "boom"})
    assert "费用账单" in html
    html = html_report.render_html(
        [], bill={"lines": [{"item": "x", "price": {
            "kind": "money", "amount": HUGE}}]})
    assert "待确认" in html
    for free in (1, 0, "yes"):
        html = html_report.render_html(
            [], cost_breakdown={"free_possible": free})
        assert "已检费用项未见废券/加钱" not in html, free
    html = html_report.render_html(
        [], cost_breakdown={"free_possible": True})
    assert "已检费用项未见废券/加钱" in html


def test_coupon_malformed_width_and_expiry_combo():
    for width in ("abc", float("nan"), True, HUGE):
        finding = coupons.match_coupon(
            {**_BASE, "width_mm": width}, "osp")
        assert finding["level"] == "unknown", width
    assert coupons.match_coupon(_BASE, "osp")["level"] == "green"
    # expiry_date=None 不遮住备用字段的过期日
    finding = coupons.match_coupon(
        {**_BASE, "expiry_date": None,
         "coupon_expiry_date": "2020-01-01"}, "osp")
    assert finding["level"] == "red"
    # 两处到期日冲突灰灯
    finding = coupons.match_coupon(
        {**_BASE, "expiry_date": "2999-01-01",
         "coupon_expiry_date": "2020-01-01"}, "osp")
    assert finding["level"] == "unknown"
    # 基准日形态畸形灰灯不崩
    finding = coupons.match_coupon(
        {**_BASE, "expiry_date": "2999-01-01"}, "osp",
        today="2026-01-01")
    assert finding["level"] == "unknown"


def test_coupon_smt_3d_jiepei_garbage_not_green():
    assert coupons.match_coupon(
        {"components": [None]}, "smt")["level"] == "unknown"
    assert coupons.match_coupon(
        {"components": "U1"}, "smt")["level"] == "unknown"
    # v0.74 起只有位号无封装/间距证据灰灯（曾假绿）
    assert coupons.match_coupon(
        {"components": [{"name": "U1"}]}, "smt")["level"] == "unknown"
    for dims in ([-5, -5, -5], [float("nan")] * 3, [0, 1, 1]):
        assert coupons.match_coupon(
            {"print_model": True, "print_size_mm": dims},
            "3d_print")["level"] == "unknown", dims
    assert coupons.match_coupon(
        {"print_model": True, "print_size_mm": [50, 50, 20]},
        "3d_print")["level"] == "green"
    jiepei = {"layers": 2, "quantity": 5, "order_amount_cny": 100,
              "panelization": False, "material": "FR4",
              "coupons_used_this_month": 0, "enterprise": False,
              "board_category": "normal",
              "expiry_date": "2999-01-01"}
    assert coupons.match_coupon(jiepei, "jiepei240")["level"] == "green"
    assert coupons.match_coupon(
        {**jiepei, "is_keyboard": "true"},
        "jiepei240")["level"] == "unknown"
    assert coupons.match_coupon(
        {**jiepei, "board_material": "HDI"},
        "jiepei240")["level"] == "unknown"


def _pin(pid, name, number, hidden=None):
    return {"id": pid, "symbol_id": "S", "symbol_name": "Sym",
            "document": "d", "unknown_reasons": [],
            "pin_name": name, "pin_number": number,
            "pin_type": None, "unit": None, "hidden": hidden}


def test_symbol_hidden_conflict_and_duplicate_id():
    hidden = eprj3_parser._symbol_hidden(
        [{"Hidden": False, "visible": False}])
    pins = eprj3_parser._finalize_symbol_pins(
        [_pin(1, "VCC", "1", hidden=hidden)])
    assert pins[0]["status"] == "unknown"
    assert "hidden_state_unverified" in pins[0]["unknown_reasons"]
    hidden = eprj3_parser._symbol_hidden([{"Hidden": "true"}])
    assert hidden == "unknown"
    pins = eprj3_parser._finalize_symbol_pins(
        [_pin(1, "A", "1"), _pin(1, "B", "2")])
    assert all(p["status"] == "unknown" for p in pins)
    assert all("duplicate_pin_id" in p["unknown_reasons"]
               for p in pins)
    pins = eprj3_parser._finalize_symbol_pins(
        [_pin(1, "A", "1"), _pin(2, "B", "2")])
    assert all(p["status"] == "extracted" for p in pins)


def test_symbol_join_ref_conflict_and_malformed():
    symbol_pins = [{"symbol_id": "S", "symbol_name": "Sym",
                    "pin_number": "1", "pin_name": "VCC",
                    "pin_type": "power", "status": "extracted"}]
    comp = {"id": "c1", "attributes": {"Symbol": "S",
                                       "SymbolName": "Other"}}
    stats = eprj3_parser._join_symbol_pins(
        [comp], [{"component_id": "c1", "pin": "1"}], symbol_pins)
    assert stats["joined"] == 0
    assert comp["symbol_join_status"] == "unknown"
    stats = eprj3_parser._join_symbol_pins(
        [None, {"id": "c2", "attributes": "x"}],
        [None, 42], symbol_pins)
    assert stats["joined"] == 0 and stats["join_unknown"] >= 2
    # 一致引用仍 join（不误杀）
    comp = {"id": "c1", "attributes": {"Symbol": "S",
                                       "SymbolName": "S"}}
    stats = eprj3_parser._join_symbol_pins(
        [comp], [{"component_id": "c1", "pin": "1"}], symbol_pins)
    assert stats["joined"] == 1


def test_huge_int_json_exit_code_gray_not_crash():
    board = {**_BASE, "width_mm": HUGE,
             "board_thickness_mm": 1.6}
    with tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False) as fh:
        json.dump(board, fh)
        path = fh.name
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            code = couponguard.main([path])
    finally:
        Path(path).unlink()
    assert code == 3  # 板框畸形灰灯，不崩不假绿
    findings = couponguard.check(board)
    assert any(f["level"] == "unknown" for f in findings)
