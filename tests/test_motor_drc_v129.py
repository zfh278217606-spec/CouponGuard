"""v1.29：dot 17:01 P0 电机极性更正 + dot 17:02 官方 DRC 真实回归。

P0：IR2104 SD 实际为 LOW shutdown / HIGH enable（Infineon 数据手册
第 4 页 SD 内部下拉、第 5 页 Figure 1/3 SD 带反相线，下降沿后 HO/LO
关闭），开路经内部下拉默认关断（disabled）。v1.25 把极性写反，已
修正代码/示例/旧测试，并新增正反控、默认、无证、矛盾、类型分支。
同时修 bootstrap 缺/负 refresh_low_min_us、任意衰减/未知供电、独立
电源声明矛盾、证据字段 false/[]/否定文本与 layers=2.5 假绿。

P1：官方 DRC 真实历史结果 state=failed,totalCount=2,violations=2
的 2 条明确违规在 v1.27 被状态灰丢弃；现保留红明细并另列状态灰。
另修 passed=true 无 details、passed 非布尔、wrapper.value.result=[]
与同层 errors 冲突、外层 failed/failedItems 与内层 passed 空矛盾、
状态别名冲突、畸形计数、坐标单位冲突/未绑定坐标对象的 unit 污染。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402
import motor  # noqa: E402


def _drv(**en):
    e = {"pin": "SD", "polarity": "active_low",
         "mcu_reset_pin_state": "high_z", "external_pull": "none"}
    e.update(en)
    return {"model": "IR2104", "assembly_verified": True, "enable": e}


def _by(fs, rid):
    return [f for f in fs if f["rule_id"] == rid]


def test_ir2104_polarity_low_shutdown_high_enable():
    # 正控：复位高阻 + 无上拉 → 内部下拉低 = 关断，默认禁能绿
    f = _by(motor.check_motor({"motor_driver": _drv()}), "MOTOR-EN-DEFAULT")[0]
    assert f["level"] == "green"
    assert "低电平关断" in f["detail"] and "默认关断" in f["detail"]
    assert "高电平" not in f["detail"].split("低电平关断")[0][-5:]
    # 负控：上拉/复位高 = 高电平使能 → 黄（未证明硬件禁能）
    f = _by(motor.check_motor({"motor_driver": _drv(external_pull="pull_up")}),
            "MOTOR-EN-DEFAULT")[0]
    assert f["level"] == "yellow" and "高电平使能" in f["detail"]
    f = _by(motor.check_motor({"motor_driver": _drv(
        mcu_reset_pin_state="high")}), "MOTOR-EN-DEFAULT")[0]
    assert f["level"] == "yellow"
    # 旧版错误极性 active_high 被拒（灰）且说明真实极性
    f = _by(motor.check_motor({"motor_driver": _drv(
        polarity="active_high")}), "MOTOR-EN-DEFAULT")[0]
    assert f["level"] == "unknown"
    assert "低电平关断/高电平使能" in f["detail"]
    # 矛盾/无证：独立证据说 SD 低但复位高/上拉 → 灰；缺证据 → 灰
    for kw in ({"mcu_reset_pin_state": "high",
                "proven_disable_during_reset": True,
                "disable_evidence": "示波器 SD<0.1V"},
               {"external_pull": "pull_up",
                "proven_disable_during_reset": True,
                "disable_evidence": "示波器 SD<0.1V"},
               {"proven_disable_during_reset": True}):
        f = _by(motor.check_motor({"motor_driver": _drv(**kw)}),
                "MOTOR-EN-DEFAULT")[0]
        assert f["level"] == "unknown", (kw, f["detail"])
    # 类型：proven 1/0/"true" 拒
    for bad in (1, 0, "true"):
        f = _by(motor.check_motor({"motor_driver": _drv(
            proven_disable_during_reset=bad)}), "MOTOR-EN-DEFAULT")[0]
        assert f["level"] == "unknown" and "布尔" in f["detail"], bad
    # 公开示例已同步为 active_low
    ex = json.loads((ROOT / "examples" /
                     "motor_driver_anonymous.json").read_text(encoding="utf-8"))
    assert ex["motor_driver"]["enable"]["polarity"] == "active_low"


def test_bootstrap_hardening():
    def boot(**kw):
        b = {"name": "A", "high_side_supply": "bootstrap",
             "pwm_freq_hz": 20000, "duty": 0.9, "decay_mode": "fast",
             "high_side_continuous_on_us": 90.0,
             "switch_node_low_refresh_us": 10.0,
             "refresh_low_min_us": 10.0}
        b.update(kw)
        return _by(motor.check_motor({"motor_driver": {"bridges": [b]}}),
                   "MOTOR-BOOTSTRAP")[0]

    assert boot()["level"] == "green"
    # 独立电源与 bootstrap 声明矛盾（且零刷新窗口）不判绿
    for kw in ({"independent_high_side_supply": True,
                "high_side_supply": "bootstrap",
                "switch_node_low_refresh_us": 0},
               {"independent_high_side_supply": False,
                "high_side_supply": "independent"},
               {"independent_high_side_supply": "yes",
                "high_side_supply": "independent"}):
        f = boot(**kw)
        assert f["level"] != "green", (kw, f["detail"])
    # 未知供电方式不判绿
    f = boot(high_side_supply="magic")
    assert f["level"] == "unknown"
    f = boot(high_side_supply=None)
    assert f["level"] == "unknown"
    # 任意衰减字符串不判绿
    f = boot(decay_mode="turbo")
    assert f["level"] == "unknown" and "decay_mode" in f["detail"]
    # 缺 / 负 refresh_low_min_us 不判绿（旧版二者均直接绿）
    f = boot(refresh_low_min_us=None)
    assert f["level"] == "unknown" and "refresh_low_min_us" in f["detail"]
    f = boot(refresh_low_min_us=-5)
    assert f["level"] == "unknown"


def test_evidence_strict_types_and_semantics():
    d = _drv()
    d["load"] = {"supply_v": 24, "rated_power_w": 200,
                 "power_scope": "input", "stall_current_a": 8.0,
                 "peak_current_a": 12.0, "actual_load": "台架实测堵转 8A"}
    d["copper"] = {"min_width_mm": 0.5, "copper_thickness_oz": 1,
                   "via_current_a": 1.2}
    d["bus"] = {"bulk_cap_uf": 220, "decoupling": "100nF x2",
                "braking_energy_evidence": "示波器测得制动尖峰 48V 钳位"}
    d["stackup"] = {"layers": 2, "return_path_evidence": "完整 GND 平面"}
    out = motor.check_motor({"motor_driver": d})
    for rid in ("MOTOR-LOAD", "MOTOR-COPPER", "MOTOR-BUS",
                "MOTOR-STACKUP"):
        assert _by(out, rid)[0]["level"] == "green", rid
    # 逐字段 false / [] / 否定文本 / 小数层数 → 灰，不得判证据齐全
    cases = (
        ("load", "actual_load", False),
        ("load", "actual_load", []),
        ("bus", "decoupling", False),
        ("bus", "braking_energy_evidence", False),
        ("bus", "braking_energy_evidence", "no braking test yet"),
        ("stackup", "return_path_evidence", False),
        ("stackup", "return_path_evidence", []),
        ("stackup", "layers", 2.5),
        ("stackup", "layers", True),
    )
    for grp, key, bad in cases:
        dd = json.loads(json.dumps(d))
        dd[grp][key] = bad
        rid = {"load": "MOTOR-LOAD", "bus": "MOTOR-BUS",
               "stackup": "MOTOR-STACKUP"}[grp]
        f = _by(motor.check_motor({"motor_driver": dd}), rid)[0]
        assert f["level"] == "unknown", (grp, key, bad, f["detail"])


def test_drc_failed_status_preserves_real_violations():
    leaf = {"category": "unconnected", "message": "net A", "component": "U1"}
    leaf2 = {"category": "unconnected", "message": "net B", "component": "U2"}
    res = {"state": "failed", "totalCount": 2, "violations": 2,
           "passed": False, "details": [leaf, leaf2]}
    forms = [
        res,
        {"ok": True, "value": {"board": {"width": 72}, "result": res}},
        {"value": {"board": {"width": 72}, "result": res}},
    ]
    for raw in forms:
        out = drc_bridge.normalize_official_findings(raw)
        reds = [f for f in out if f["level"] == "red"]
        assert len(reds) == 2, (raw, out)
        assert all(f["rule_id"] == "OFFICIAL-UNCONNECTED" for f in reds)
        assert any(f["level"] == "unknown"
                   and f["rule_id"] == "OFFICIAL-DRC-STATUS-ERROR"
                   for f in out)
        assert not any(f["level"] == "green" for f in out)
    # 经 CLI 真实聚合：2 红 + 状态灰 → 退出码 1（红优先），不是 3
    with tempfile.TemporaryDirectory() as td:
        rawp = Path(td) / "drc.json"
        rawp.write_text(json.dumps(forms[1]), encoding="utf-8")
        b = {"width_mm": 60, "height_mm": 40, "layers": 2,
             "solder_mask": "green", "surface_finish": "OSP",
             "board_thickness_mm": 1.6, "quantity": 5,
             "is_panel": False, "eda_native": True,
             "components": [{"package": "0402"}]}
        bp = Path(td) / "b.json"
        bp.write_text(json.dumps(b), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(bp),
             "--official-drc-json", str(rawp)],
            capture_output=True, text=True, encoding="utf-8", timeout=90)
        assert proc.returncode == 1, (proc.returncode, proc.stdout[-300:])
        assert proc.stdout.count("[OFFICIAL-UNCONNECTED]") >= 2
        assert "OFFICIAL-DRC-STATUS-ERROR" in proc.stdout


def test_drc_passed_wrapper_conflict_count_edges_not_green():
    leaf = {"category": "unconnected", "message": "net A", "component": "U1"}
    cases = [
        {"passed": True},  # 缺 details 数组
        {"passed": "false", "details": []},  # passed 非布尔
        {"ok": True, "value": {"board": {}, "result": []},
         "errors": [leaf]},  # result=[] 与同层 errors[leaf] 不一致
        {"failed": True, "failedItems": 2,
         "value": {"board": {}, "result": {"passed": True,
                                           "details": []}}},
        {"failedItems": 2,
         "value": {"board": {}, "result": {"passed": True,
                                           "details": []}}},
        {"status": "passed", "state": "failed",
         "details": [{"name": "E", "count": 0, "list": []}]},
        {"count": -1, "passed": True, "details": []},
        {"count": 2.5, "passed": True, "details": []},
        {"count": "2", "passed": True, "details": []},
        {"violations": -2, "details": [leaf]},
    ]
    for raw in cases:
        out = drc_bridge.normalize_official_findings(raw)
        assert not any(f["level"] == "green" for f in out), (raw, out)
        assert any(f["level"] == "unknown" for f in out), (raw, out)
    # result=[] 同层 errors[leaf]：保留红明细 + 冲突灰
    out = drc_bridge.normalize_official_findings(cases[2])
    assert sum(f["level"] == "red" for f in out) == 1
    assert any(f["rule_id"] == "OFFICIAL-DRC-CONFLICT" for f in out)
    # 状态别名冲突
    out = drc_bridge.normalize_official_findings(cases[5])
    assert any(f["rule_id"] == "OFFICIAL-DRC-CONFLICT" for f in out)
    # 畸形计数
    out = drc_bridge.normalize_official_findings(cases[6])
    assert out[0]["rule_id"] == "OFFICIAL-DRC-COUNT-MISMATCH"


def test_drc_unit_conflict_and_unbound_unit_do_not_pollute_bare_xy():
    leaf_ok = {"errorType": "Clearance", "x": 1.5, "y": 2.5,
               "unit": "mm"}
    raw = {"passed": False, "details": [
        {"name": "E", "count": 1, "list": [leaf_ok]}]}
    f = drc_bridge.normalize_official_findings(raw)[0]
    assert "x_mm" not in f and f["coordinate_raw"]["unit"] == "unknown"
    conflict = {"errorType": "Clearance",
                "pos": {"x": 10, "y": 20, "unit": "mil"},
                "unit": "mm"}
    f2 = drc_bridge.normalize_official_findings(
        [{"passed": False, "details": [{"name": "E", "count": 1,
                                        "list": [conflict]}]}])[0]
    assert "x_mm" not in f2 and f2["coordinate_raw"]["unit"] == "conflict"
    # 坐标对象自身单位仍有效
    ok = {"errorType": "Clearance", "pos": {"x": 1.5, "y": 2.5,
                                            "unit": "mm"}}
    f3 = drc_bridge.normalize_official_findings(
        [{"passed": False, "details": [{"name": "E", "count": 1,
                                        "list": [ok]}]}])[0]
    assert (f3["x_mm"], f3["y_mm"]) == (1.5, 2.5)
