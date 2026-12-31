"""v1.62（dot 23:03 Q68 父层7）：已知禁能反证错放 motor_driver 父层。

- disable_evidence / measured:false / reset_or_power_up_ms / high_pulse /
  mcu_reset_pin_state / reset_state 等错放 driver 父层时，不得被静态
  绿灯忽略，统一 unknown 并提示移入 enable.disable_evidence；
- 未错放的静态禁能绿对照保留。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import motor  # noqa: E402


def _drv():
    return {"model": "IR2104", "assembly_verified": True,
            "enable": {"pin": "SD", "polarity": "active_low",
                       "mcu_reset_pin_state": "high_z",
                       "external_pull": "none"}}


def _finding(drv):
    fs = [f for f in motor.check_motor({"motor_driver": drv})
          if f["rule_id"] == "MOTOR-EN-DEFAULT"]
    assert fs
    return fs[0]


def test_misplaced_parent_measurement_fields_unknown():
    cases = {
        "disable_evidence": {"method": "oscilloscope", "probe": "SD"},
        "measured": False,
        "reset_or_power_up_ms": 100,
        "high_pulse": True,
        "mcu_reset_pin_state": "low",
        "reset_state": "high",
        "proven_disable_during_reset": True,
    }
    for key, val in cases.items():
        d = _drv()
        d[key] = val
        f = _finding(d)
        assert f["level"] == "unknown", (key, f)
        assert "父层" in f["detail"] and "撤销" in f["detail"], (key, f)
        assert "enable.disable_evidence" in f["detail"], (key, f)


def test_static_green_control_preserved():
    f = _finding(_drv())
    assert f["level"] == "green", f
    assert "硬件禁能成立" in f["detail"]
