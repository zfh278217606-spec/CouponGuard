"""v0.99：阻抗不支持（PCB-IMPEDANCE + 券匹配），官网核对。

嘉立创《PCB免费打样规则及领券使用教程》（页面更新
2026-11-17，2026-12-31 在线核对）：
- 免费打样适用范围表「阻抗：不支持」；
- Q5 排查顺序「6 层是否勾了阻抗」——任一项超出，券即不可用；
- 6 层工艺条件「不需要阻抗」。
下单选项不在工程文件里：JSON/MCP 只认显式声明 ``impedance``；
未声明不新增灰灯（沿用 via_in_pad 声明式口径，不破坏既有
基座与 exit code）。样本均为合成构造。
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import billing  # noqa: E402
import cost_breakdown  # noqa: E402
import coupons  # noqa: E402
import couponguard  # noqa: E402

BASE = {"name": "t", "width_mm": 100, "height_mm": 62, "layers": 2,
        "solder_mask": "green", "surface_finish": "OSP",
        "eda_native": True, "quantity": 5, "is_panel": False,
        "board_thickness_mm": 1.6,
        "components": [{"name": "R1", "package": "0402"}]}


def _imp(board):
    return [f for f in couponguard.check(board)
            if f["rule_id"] == "PCB-IMPEDANCE"]


def _run_cli(board, *args):
    with tempfile.NamedTemporaryFile("w", suffix=".json",
                                     encoding="utf-8",
                                     delete=False) as f:
        json.dump(board, f)
        path = f.name
    try:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), path, *args],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace")
    finally:
        os.unlink(path)
    payload = None
    if "{" in proc.stdout:
        payload = json.loads(proc.stdout[proc.stdout.index("{"):])
    return proc, payload


def test_rule_metadata_verified():
    rule = couponguard.load_rules()["rules"]["PCB-IMPEDANCE"]
    assert rule["severity"] == "red"
    assert rule["voucher_impact"] == "voucher_void"
    assert rule["condition"]["threshold"] is True
    assert rule["verified"] is True
    assert rule["verified_date"] == "2026-12-31"
    assert "server_guide_65083" in rule["source_url"]
    assert rule["effective_from"] == "2026-12-31"


def test_declared_true_red_voucher_void():
    for val in (True, "true", "yes", "1", "需要", "是", "阻抗", 1):
        f = _imp(dict(BASE, impedance=val))
        assert len(f) == 1 and f[0]["level"] == "red", val
        assert f[0]["coupon_impact"] == "voucher_void"
        assert "不支持阻抗" in f[0]["detail"]
    # 6 层同样红（Q5「6 层是否勾了阻抗」）
    f = _imp(dict(BASE, layers=6, impedance=True))
    assert f and f[0]["level"] == "red"


def test_declared_false_green():
    for val in (False, "false", "no", "0", "不需要", "否", "none", 0):
        f = _imp(dict(BASE, impedance=val))
        assert len(f) == 1 and f[0]["level"] == "green", val


def test_absent_or_none_no_finding_and_invalid_grey():
    assert _imp(dict(BASE)) == []
    assert _imp(dict(BASE, impedance=None)) == []
    for val in ("maybe", "2", {}, [True], 3, 1.5):
        f = _imp(dict(BASE, impedance=val))
        assert len(f) == 1 and f[0]["level"] == "unknown", val
        assert "无法识别" in f[0]["detail"]


def test_coupon_match_impedance():
    for cid, fin in (("osp", "OSP"), ("enig", "ENIG")):
        f = coupons.match_coupon(
            dict(BASE, surface_finish=fin, impedance=True), cid)
        assert f["level"] == "red", (cid, f["detail"])
        assert f["coupon_impact"] == "voucher_void"
        assert "不支持阻抗" in f["detail"]
        f = coupons.match_coupon(
            dict(BASE, surface_finish=fin, impedance="maybe"), cid)
        assert f["level"] == "unknown", (cid, f["detail"])
        f = coupons.match_coupon(
            dict(BASE, surface_finish=fin, impedance=False), cid)
        assert f["level"] == ("green" if cid == "osp" else "yellow"), \
            (cid, f["detail"])
    # 未声明阻抗：osp 绿不变
    assert coupons.match_coupon(dict(BASE), "osp")["level"] == "green"


def test_cli_exit_and_free_possible():
    proc, payload = _run_cli(dict(BASE, impedance=True),
                             "--coupon", "osp", "--json")
    assert proc.returncode == 1, proc.stdout[-300:]
    assert payload["cost_breakdown"]["free_possible"] is False
    proc, payload = _run_cli(dict(BASE, impedance=False),
                             "--coupon", "osp", "--json")
    assert proc.returncode == 0
    assert payload["cost_breakdown"]["free_possible"] is True
    proc, payload = _run_cli(dict(BASE), "--coupon", "osp", "--json")
    assert proc.returncode == 0
    assert all(f["rule_id"] != "PCB-IMPEDANCE"
               for f in payload["findings"])


def test_jiepei_billing_and_fix_detail():
    fs = couponguard.check(dict(BASE, impedance=True))
    assert all(f["rule_id"] != "PCB-IMPEDANCE" for f in
               couponguard.filter_for_coupon(fs, "jiepei240"))
    assert any(f["rule_id"] == "PCB-IMPEDANCE" for f in
               couponguard.filter_for_coupon(fs, "osp"))
    bill = billing.assess_smt(dict(BASE, impedance=True), fs)
    assert any(line["rule_id"] == "PCB-IMPEDANCE"
               and line["item"] == "PCB 打样（免费券失效）"
               for line in bill["lines"])
    hit = [f for f in fs if f["rule_id"] == "PCB-IMPEDANCE"][0]
    bd = cost_breakdown.build_cost_breakdown([hit])
    fd = bd["non_free_items"][0]["fix_detail"]
    assert "impedance" in fd["target_param"] and "不支持阻抗" in fd["suggested"]
    joined = "；".join(coupons.get_coupon("osp")["known_conditions"])
    assert "阻抗不支持" in joined
