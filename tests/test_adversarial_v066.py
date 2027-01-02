"""v0.66 对抗硬化第二轮（组合/顺序/重复/注入/退出码/MCP/性能）。

只修真实复现的问题：
1. 表面处理写中文「沉金/化金」曾漏报沉金工艺费假绿
   （只认英文 ENIG；coupons._finish 同步补化金）
2. 元件型号只写在 type 字段时 LDO/I2C 识别不到，
   「未检出」绿灯（power/erc 身份文本补 type）
3. 嘉立创 OSP/沉金券负片数/0 片/非整数片数、负板框
   曾绿灯适用（捷配路径已有门禁，嘉立创路径漏了）
4. check(mode=写错) 曾静默跳过经济型 SMT 检查全绿
5. 同一 I2C 元件重复行曾与自己报同址冲突
另加回归断言：HTML 注入转义、退出码聚合、MCP 畸形
参数、大输入性能不超时（探针实测本就正确，防回退）。
"""
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import couponguard
import coupons
import erc
import html_report
import mcp_server
import power

_BASE = {"layers": 2, "width_mm": 50, "height_mm": 50, "quantity": 5,
         "solder_mask": "green", "surface_finish": "OSP",
         "board_thickness_mm": 1.6,
         "via_in_pad": False, "eda_native": True, "is_panel": False}


def _by(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


def test_enig_chinese_alias_fee_not_green():
    for fin in ("沉金", "化金", "ENIG", "enig"):
        out = couponguard.check({**_BASE, "surface_finish": fin})
        f = _by(out, "PCB-ENIG-FEE")
        assert f and f[0]["level"] == "yellow", fin
    # OSP 中文名仍绿，未知工艺仍灰
    out = couponguard.check({**_BASE, "surface_finish": "抗氧化"})
    assert _by(out, "PCB-ENIG-FEE")[0]["level"] == "green"
    out = couponguard.check({**_BASE, "surface_finish": "沉银"})
    assert _by(out, "PCB-ENIG-FEE")[0]["level"] == "unknown"
    # 喷锡不属免费打样、按付费订单处理（官方 2026-08-07/11-17 Q6）；
    # 已知费用/券待核，不得绿或假知金额；ENEPIG 非沉金，费用未知
    for fin in ("HASL", "喷锡", "有铅喷锡", "无铅喷锡"):
        out = couponguard.check({**_BASE, "surface_finish": fin})
        f = _by(out, "PCB-ENIG-FEE")
        assert f and f[0]["level"] == "yellow", (fin, f)
        assert f[0]["coupon_impact"] == "unknown", (fin, f)
        assert f[0].get("surface_finish_scope") == "hasl", (fin, f)
    for fin in ("ENEPIG", "镍钯金"):
        out = couponguard.check({**_BASE, "surface_finish": fin})
        f = _by(out, "PCB-ENIG-FEE")
        assert f and f[0]["level"] == "unknown", (fin, f)
        assert f[0]["coupon_impact"] == "unknown", (fin, f)
        if fin == "ENEPIG":
            assert f[0].get("surface_finish_scope") == "enepig", (fin, f)
    # 无选券时 HASL/ENEPIG 不得被 cost_breakdown 当作 free_possible=True；
    # 也不得把喷锡/ENEPIG 虚列为沉金工艺费或套用沉金 fix_detail。
    import cost_breakdown
    import billing
    for fin in ("HASL", "ENEPIG"):
        out = couponguard.check({**_BASE, "surface_finish": fin})
        cb = cost_breakdown.build_cost_breakdown(out)
        assert cb["free_possible"] is None, fin
        enig_items = [item for item in cb["unknown_items"]
                      if item["rule_id"] == "PCB-ENIG-FEE"]
        assert enig_items, fin
        for item in enig_items:
            assert "沉金工艺费" not in item["item"]
            assert "沉金改 OSP" not in str(item.get("fix_detail"))
        bill = billing.assess_smt({**_BASE, "surface_finish": fin},
                                  findings=out)
        assert not any("沉金工艺费" in ln.get("item", "")
                       for ln in bill["lines"]), (fin, bill["lines"])
        if fin == "HASL":
            assert any("喷锡" in ln.get("item", "")
                       and ln.get("surface_finish_scope") == "hasl"
                       for ln in bill["lines"]), bill["lines"]
    # 精确 OSP/ENIG 别名：抗氧化按 OSP，沉镍金按 ENIG（不误拒）
    for fin in ("抗氧化",):
        b = {**_BASE, "surface_finish": fin}
        f = coupons.match_coupon({**b, "enig_area_ratio": 10}, "osp")
        assert f["level"] == "green", (fin, f)
        assert _by(couponguard.check(b), "PCB-ENIG-FEE")[0]["level"] == "green"
    for fin in ("沉镍金",):
        b = {**_BASE, "surface_finish": fin}
        f = coupons.match_coupon({**b, "enig_area_ratio": 10}, "enig")
        assert f["level"] == "green", (fin, f)
        assert _by(couponguard.check(b), "PCB-ENIG-FEE")[0]["level"] == "yellow"
    # 未知/否定工艺不伪造成错券红；共享尺寸硬拒红仍先红
    for fin in ("没有表面处理", "装饰ENIG"):
        b = {**_BASE, "surface_finish": fin}
        f = coupons.match_coupon(b, "osp")
        assert f["level"] == "unknown" and f["coupon_impact"] == "unknown", (fin, f)
        big = {**b, "width_mm": 200}
        f2 = coupons.match_coupon(big, "osp")
        assert f2["level"] == "red" and f2["coupon_impact"] == "voucher_void", (fin, f2)
    # 券匹配：化金按沉金券判定（v1.12：政策允许抵 0 → 券绿，
    # 实际沉金费结算待核单列在 PCB-ENIG-FEE）
    f = coupons.match_coupon({**_BASE, "surface_finish": "化金",
                              "enig_area_ratio": 10}, "enig")
    assert f["level"] == "green" and f["coupon_impact"] == "none", f


def test_type_field_device_recognition():
    out = power.check_power(
        {"components": [{"name": "U1", "type": "AMS1117"}],
         "nets": [], "pins": []})
    assert _by(out, "PWR-LDO-001")[0]["level"] == "unknown"
    out = erc.check_erc(
        {"components": [{"name": "U1", "type": "SHT40",
                         "i2c_address": "0x44"}],
         "nets": [{"name": "SDA"}, {"name": "SCL"}], "pins": []})
    f = _by(out, "ERC-I2C-001")
    assert f and "SHT40" in f[0]["detail"], f


def test_jlc_coupon_invalid_quantity_not_green():
    for q in (-5, 0, 5.5, True):
        f = coupons.match_coupon({**_BASE, "quantity": q}, "osp")
        assert f["level"] == "unknown", (q, f)
    f = coupons.match_coupon({**_BASE, "width_mm": -50}, "osp")
    assert f["level"] == "unknown", f
    # 合法数量仍绿；非 5 片（v1.03 官网 Q5）判红废券级
    assert coupons.match_coupon(_BASE, "osp")["level"] == "green"
    f = coupons.match_coupon({**_BASE, "quantity": 10}, "osp")
    assert f["level"] == "red", f


def test_invalid_mode_gray_not_silent_skip():
    board = {**_BASE, "components": [
        {"name": "U1", "package": "BGA", "bga_pitch_mm": 0.4}]}
    for mode in ("bogus", None, "", "SMT_ECON"):
        out = couponguard.check(board, mode=mode)
        assert _by(out, "INPUT-ERR")[0]["level"] == "unknown", mode
        assert not _by(out, "SMT-BGA-04"), mode
    # 合法 mode 不受影响
    out = couponguard.check(board, mode="smt_econ")
    assert _by(out, "SMT-BGA-04")[0]["level"] == "red"
    assert not _by(out, "INPUT-ERR")
    out = couponguard.check(board, mode="pcb_only")
    assert not _by(out, "INPUT-ERR")


def test_i2c_duplicate_row_no_self_conflict():
    comp = {"name": "U1", "type": "SHT40", "i2c_address": "0x44"}
    out = erc.check_erc(
        {"components": [comp, dict(comp), dict(comp)],
         "nets": [{"name": "SDA"}, {"name": "SCL"}], "pins": []})
    f = _by(out, "ERC-I2C-001")
    assert f and f[0]["level"] == "green", f
    # 两个不同位号同址仍报（不被去重误杀）
    comp2 = {"name": "U2", "type": "SHT40", "i2c_address": "0x44"}
    out = erc.check_erc(
        {"components": [comp, comp2],
         "nets": [{"name": "SDA"}, {"name": "SCL"}], "pins": []})
    f = _by(out, "ERC-I2C-001")
    assert f and f[0]["level"] in ("red", "unknown"), f


def test_html_injection_escaped():
    evil = '<script>alert(1)</script><img src=x onerror=alert(2)>'
    h = html_report.render_html(
        [{"rule_id": '"><svg onload=alert(1)>', "level": "red",
          "item": evil, "detail": evil, "advice": evil}],
        meta={"board_name": evil})
    assert "<script>alert" not in h
    assert "<svg onload" not in h
    assert "onerror=alert" not in h.replace("&quot;", '"') \
        or "&lt;img" in h
    # 垃圾 findings 不渲染成全绿结论
    h = html_report.render_html([None, 42, "x", {}])
    assert "全部通过" not in h and "有待确认项" in h


def test_exit_code_aggregation():
    def run(board, *args):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".json", delete=False) as fh:
            json.dump(board, fh)
            path = fh.name
        try:
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                return couponguard.main([path, *args])
        finally:
            Path(path).unlink()

    assert run({**_BASE, "width_mm": 200}) == 1       # 红
    assert run({**_BASE, "width_mm": 200,
                "solder_mask": "粉色"}) == 1           # 红+灰仍 1
    assert run({**_BASE, "solder_mask": "粉色"}) == 3  # 仅灰
    assert run({**_BASE, "quantity": 10}, "--coupon", "osp") == 1


def test_mcp_malformed_params():
    def call(args):
        return mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "check_board", "arguments": args}})

    for args in ("x", {"board": [1, 2]}, {"board": _BASE, "checks": "erc"},
                 {"board": _BASE, "checks": [42, None]},
                 {"board": _BASE, "coupon": 42},
                 {"path": "/etc/passwd"}):
        r = call(args)
        assert "error" in r or r["result"]["isError"] is True, args
    r = mcp_server.handle_request(None)
    assert r["error"]["code"] == -32600
    r = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "rm_rf", "arguments": {}}})
    assert "error" in r


def test_large_input_performance():
    big = {**_BASE, "components": [
        {"name": f"U{i}", "package": "QFN", "pin_pitch_mm": 0.5}
        for i in range(20000)]}
    t0 = time.time()
    couponguard.check(big)
    assert time.time() - t0 < 5
    ir = {"components": [{"name": f"U{i}", "type": "ESP32"}
                         for i in range(2000)],
          "nets": [], "pins": [
              {"component": f"U{i}", "pin": "1", "net": f"N{i}"}
              for i in range(20000)]}
    t0 = time.time()
    erc.check_erc(ir)
    assert time.time() - t0 < 10
