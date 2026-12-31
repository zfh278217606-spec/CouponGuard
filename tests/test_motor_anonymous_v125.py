"""v1.25：CG026 匿名合成电机驱动诊断切片（--checks motor）。

全部为独立构造的匿名合成数据：不读第三方截图/私信/私有工程，
不作真实 benchmark 评分。覆盖 dot 15:02/15:13 匿名需求：
  A 图片/非工程 ZIP 拒绝已在 v1.20（本文件不重复）；
  B 型号/有效使能极性/实际装配/复位默认禁能缺证灰，复位高阻+
    无额外禁能仅指出 SD 默认允许驱动、未证明硬件禁能、不能据此
    断定电机运动；整个窗口独立证实 SD 被拉低 → 通过，退化开漏
    释放/未知 → 撤销；
  C 自举按每条桥臂最长连续高边导通与开关节点实际低电平刷新窗口，
    未知 PWM/衰减灰，独立高侧电源阴性对照绿灯，不按 90% 占空比强判；
  D 堵转/峰值/机械功率与实际负荷、最窄铜段/铜厚/过孔、母线瞬态
    吸收与去耦、真实叠层/回流缺证灰；功率口径不明不得把 200W/24V
    =8.33A 当输入电流；
  E 静态 DRC 不冒充实际功能、热或电气安全；外层颜色不作网名/断铜；
    券判定与电气判定分开（coupon_impact 不为 voucher_void）。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import mcp_server  # noqa: E402
import motor  # noqa: E402


def _drv(**en):
    e = {"pin": "SD", "polarity": "active_high",
         "mcu_reset_pin_state": "high_z", "external_pull": "none"}
    e.update(en)
    return {"model": "IR2104", "assembly_verified": True, "enable": e}


def _by(findings, rid):
    return [f for f in findings if f["rule_id"] == rid]


def test_enable_reset_default_scenarios():
    # ① MCU 复位高阻 + 无额外禁能：黄灯，仅指出 SD 默认允许驱动、
    # 该窗口未证明硬件禁能，不能由此断定电机运动
    f = _by(motor.check_motor({"motor_driver": _drv()}), "MOTOR-EN-DEFAULT")[0]
    assert f["level"] == "yellow", f["detail"]
    assert "默认允许驱动" in f["detail"]
    assert "未证明硬件禁能" in f["detail"]
    assert "不能据此断定电机运动" in f["detail"]
    # 外部上拉拉高 SD → 关断有效绿
    f = _by(motor.check_motor({"motor_driver": _drv(external_pull="pull_up")}),
            "MOTOR-EN-DEFAULT")[0]
    assert f["level"] == "green" and "硬件禁能成立" in f["detail"]
    # ② 独立证实整个上电/复位窗口 SD 被拉低 → 通过
    proven = _drv(external_pull="pull_down",
                  proven_disable_during_reset=True,
                  disable_evidence="R30 10k to GND；示波器 0–3ms SD<0.1V")
    f = _by(motor.check_motor({"motor_driver": proven}),
            "MOTOR-EN-DEFAULT")[0]
    assert f["level"] == "green" and "禁能通过" in f["detail"]
    # 改成开漏释放/未知 → 撤销通过结论（灰）
    for bad in ({"external_pull": "open_drain"},
                {"external_pull": "unknown"},
                {"mcu_reset_pin_state": "unknown"}):
        d = dict(proven, **bad)
        d["enable"] = dict(proven["enable"], **bad)
        f = _by(motor.check_motor({"motor_driver": d}),
                "MOTOR-EN-DEFAULT")[0]
        assert f["level"] == "unknown", (bad, f["detail"])
        assert "撤销" in f["detail"]
    # 声称已证实但缺独立证据字段 → 灰
    d = _drv(external_pull="pull_down",
             proven_disable_during_reset=True)
    f = _by(motor.check_motor({"motor_driver": d}), "MOTOR-EN-DEFAULT")[0]
    assert f["level"] == "unknown" and "disable_evidence" in f["detail"]
    # 复位窗口 MCU 输出高 → 关断绿；输出低且无禁能 → 黄
    f = _by(motor.check_motor({"motor_driver": _drv(
        mcu_reset_pin_state="high")}), "MOTOR-EN-DEFAULT")[0]
    assert f["level"] == "green"
    f = _by(motor.check_motor({"motor_driver": _drv(
        mcu_reset_pin_state="low")}), "MOTOR-EN-DEFAULT")[0]
    assert f["level"] == "yellow" and "未证明硬件禁能" in f["detail"]


def test_missing_identity_polarity_assembly_grey_no_guessing():
    cases = (
        {"assembly_verified": True},                       # 缺型号
        {"model": "DRV8220", "assembly_verified": True},   # 未核型号
        {"model": "IR2104"},                               # 缺装配证据
        _drv(polarity="unknown"),                          # 极性未知
        _drv(polarity="active_low"),                       # 与已核不一致
        {"model": "IR2104", "assembly_verified": True},    # 缺 enable
    )
    for drv in cases:
        f = _by(motor.check_motor({"motor_driver": drv}),
                "MOTOR-EN-DEFAULT")[0]
        assert f["level"] == "unknown", (drv, f["detail"])
        assert ("猜" in f["detail"] or "待确认" in f["detail"])
    # 极性未知不得从引脚名 SD 推断出绿/黄
    f = _by(motor.check_motor({"motor_driver": _drv(polarity="未知")}),
            "MOTOR-EN-DEFAULT")[0]
    assert f["level"] == "unknown"


def test_bootstrap_refresh_and_negative_control():
    def boot(**kw):
        b = {"name": "A", "high_side_supply": "bootstrap",
             "pwm_freq_hz": 20000, "duty": 0.9, "decay_mode": "fast",
             "high_side_continuous_on_us": 90.0,
             "switch_node_low_refresh_us": 10.0}
        b.update(kw)
        return _by(motor.check_motor({"motor_driver": {"bridges": [b]}}),
                   "MOTOR-BOOTSTRAP")[0]

    # 独立高侧电源：阴性对照，即使 90% 占空比且无刷新窗口也绿
    f = boot(independent_high_side_supply=True,
             high_side_continuous_on_us=None,
             switch_node_low_refresh_us=None)
    assert f["level"] == "green" and "独立高侧电源" in f["detail"]
    # 仅 90% 占空比 / 未知衰减方式 → 灰（不强判红/绿）
    f = boot(high_side_continuous_on_us=None,
             switch_node_low_refresh_us=None)
    assert f["level"] == "unknown" and "90% 占空比" in f["detail"]
    f = boot(decay_mode="unknown")
    assert f["level"] == "unknown" and "decay_mode" in f["detail"]
    # 已证实风险优先：低电平刷新窗口 0 或小于要求 → 红，不被未知
    # 衰减/缺 PWM 灰灯掩盖
    f = boot(switch_node_low_refresh_us=0, decay_mode="unknown",
             pwm_freq_hz=None)
    assert f["level"] == "red" and "刷新窗口为 0" in f["detail"]
    f = boot(switch_node_low_refresh_us=5, refresh_low_min_us=15)
    assert f["level"] == "red" and "小于要求" in f["detail"]
    # 完整窗口 → 绿，且说明按实际连续导通/刷新窗口而非仅占空比
    f = boot()
    assert f["level"] == "green"
    assert "最长连续高边导通 90us" in f["detail"]
    assert "低电平刷新 10us" in f["detail"]
    assert "不按占空比单独强判" in f["detail"]


def test_evidence_groups_missing_grey_and_power_scope():
    # 空 motor_driver：四组证据全灰，不判绿
    out = motor.check_motor({})
    for rid in ("MOTOR-LOAD", "MOTOR-COPPER", "MOTOR-BUS",
                "MOTOR-STACKUP"):
        fs = _by(out, rid)
        assert len(fs) == 1 and fs[0]["level"] == "unknown", rid
    # 功率口径为输出：不得把 200W/24V=8.33A 当输入电流
    d = _drv()
    d["load"] = {"supply_v": 24, "rated_power_w": 200,
                 "power_scope": "output"}
    f = _by(motor.check_motor({"motor_driver": d}), "MOTOR-LOAD")[0]
    assert f["level"] == "unknown"
    assert "不能把 200W/24V=8.33A 当输入电流" in f["detail"]
    assert "缺/非法 stall_current_a" in f["detail"]
    # 输入功率口径明确：给 8.33A 条件估算，但缺堵转/峰值/实际负荷
    # 仍灰（条件估算不代表启动/堵转峰值）
    d["load"] = {"supply_v": 24, "rated_power_w": 200,
                 "power_scope": "input"}
    f = _by(motor.check_motor({"motor_driver": d}), "MOTOR-LOAD")[0]
    assert f["level"] == "unknown"
    assert "200W / 24V = 8.33A" in f["detail"]
    assert "不代表启动/堵转峰值" in f["detail"]
    # 证据齐全 → 四组绿
    d["load"] = {"supply_v": 24, "rated_power_w": 200,
                 "power_scope": "input", "stall_current_a": 8.0,
                 "peak_current_a": 12.0, "actual_load": "belt drive"}
    d["copper"] = {"min_width_mm": 0.5, "copper_thickness_oz": 1,
                   "via_current_a": 1.2}
    d["bus"] = {"bulk_cap_uf": 220, "decoupling": "100nF x2",
                "braking_energy_evidence": "no braking test yet"}
    d["stackup"] = {"layers": 2, "return_path_evidence": "GND pour"}
    out = motor.check_motor({"motor_driver": d})
    for rid in ("MOTOR-LOAD", "MOTOR-COPPER", "MOTOR-BUS",
                "MOTOR-STACKUP"):
        assert _by(out, rid)[0]["level"] == "green", rid


def test_scope_static_drc_and_coupon_separation():
    out = motor.check_motor({})
    f = _by(out, "MOTOR-SCOPE")[0]
    assert f["level"] == "yellow"
    for want in ("静态 DRC", "实际功能", "热", "电气安全",
                 "外层铜色", "网名", "断铜", "券判定与电气判定分开"):
        assert want in f["detail"], want
    # 电气判定不冒充废券：任何电机 finding 都不是 voucher_void
    assert all(x["coupon_impact"] != "voucher_void" for x in out)


def test_cli_and_mcp_checks_motor():
    board = {"width_mm": 60, "height_mm": 40, "layers": 2,
             "solder_mask": "green", "surface_finish": "OSP",
             "board_thickness_mm": 1.6, "quantity": 5,
             "is_panel": False, "eda_native": True,
             "components": [{"package": "0402"}],
             "motor_driver": _drv()}
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "motor_anon.json"
        p.write_text(json.dumps(board, ensure_ascii=False),
                     encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(p),
             "--checks", "motor", "--coupon", "osp"],
            capture_output=True, text=True, encoding="utf-8",
            timeout=90)
        assert proc.returncode == 3, (proc.returncode,
                                       proc.stdout[-300:])
        for want in ("MOTOR-EN-DEFAULT", "MOTOR-BOOTSTRAP",
                     "MOTOR-LOAD", "MOTOR-COPPER", "MOTOR-BUS",
                     "MOTOR-STACKUP", "MOTOR-SCOPE",
                     "🟢 [COUPON-OSP]"):
            assert want in proc.stdout, want

    def call(args):
        return mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "check_board", "arguments": args}}
        )["result"]

    r = call({"board": dict(board), "checks": ["motor"]})
    assert r["isError"] is False
    txt = r["content"][0]["text"]
    assert "MOTOR-EN-DEFAULT" in txt and "MOTOR-SCOPE" in txt
    # schema enum 收录 motor；未知 check 仍 isError
    tools = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]
    schema = [t for t in tools["tools"]
              if t["name"] == "check_board"][0]["inputSchema"]
    assert "motor" in schema["properties"]["checks"]["items"]["enum"]
    bad = call({"board": dict(board), "checks": ["bogus"]})
    assert bad["isError"] is True
