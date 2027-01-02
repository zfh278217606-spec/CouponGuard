"""v1.01：经济型 SMT 三条规则官网核对（BGA 阈值 0.4→0.5）。

嘉立创《SMT贴片：可贴工艺/数量/交期/收费介绍》
（https://www.jlc.com/portal/t6i4025.html，2026-12-31 全文核对）：
「局限:不支持潮敏、中低温、沉板与夹板式结构，片式元件＜0402、
IC pin间距＜0.4mm、BGA球径间距＜0.5mm等精密器件。」
旧 SMT-BGA-04 用 ≤0.4（0.4 判红、0.41 放行），与官网「＜0.5mm」
不符：0.45mm 球距曾假绿、0.4 边界方向说明有误。现改为
「< 0.5（恰 0.5 支持）」；SMT-PIN-04（<0.4）与 SMT-PKG-MICRO
（<0402）阈值与官网一致，三条均回填 verified。样本均为合成。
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
import coupons  # noqa: E402
import couponguard  # noqa: E402

BASE = {"name": "t", "width_mm": 100, "height_mm": 62, "layers": 2,
        "solder_mask": "green", "surface_finish": "OSP",
        "eda_native": True, "quantity": 5, "board_thickness_mm": 1.6,
        "components": [{"name": "R1", "package": "0402"}]}


def _lv(board, rid):
    return [f["level"] for f in couponguard.check(board)
            if f["rule_id"] == rid]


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
    rules = couponguard.load_rules()["rules"]
    bga = rules["SMT-BGA-04"]
    assert bga["condition"]["operator"] == "<"
    assert bga["condition"]["threshold"] == 0.5
    assert bga["version"] == "2"
    assert bga["effective_from"] == "2026-12-31"
    for rid, thr in (("SMT-BGA-04", 0.5), ("SMT-PIN-04", 0.4),
                     ("SMT-PKG-MICRO", ["0201", "01005"])):
        rule = rules[rid]
        assert rule["verified"] is True, rid
        assert rule["verified_date"] == "2026-12-31"
        assert "server_guide_4025" in rule["source_url"]
        assert "BGA球径间距＜0.5mm" in rule["source_quote"]
        assert rule["condition"]["threshold"] == thr


def test_bga_boundary_matrix():
    bga = lambda p: dict(BASE, components=[
        {"name": "U1", "package": "BGA", "bga_pitch_mm": p}])
    for p in (0.35, 0.4, 0.45, 0.49, 0.5 - 1e-3):
        f = [x for x in couponguard.check(bga(p))
             if x["rule_id"] == "SMT-BGA-04"]
        assert f and f[0]["level"] == "red", p
        assert f[0]["coupon_impact"] == "unknown"  # 服务不支持不等于实际券无效
        assert "< 0.5mm" in f[0]["detail"], (p, f[0]["detail"])
    for p in (0.5, 0.5 + 5e-10, 0.51, 0.65, "0.5"):
        assert _lv(bga(p), "SMT-BGA-04") == [], p


def test_pin_and_package_boundaries_unchanged():
    pin = lambda p: dict(BASE, components=[
        {"name": "U1", "package": "QFN", "pin_pitch_mm": p}])
    for p in (0.35, 0.399):
        assert _lv(pin(p), "SMT-PIN-04") == ["red"], p
    for p in (0.4, 0.5):
        assert _lv(pin(p), "SMT-PIN-04") == [], p
    for pkg in ("0201", "01005"):
        assert _lv(dict(BASE, components=[
            {"name": "R1", "package": pkg}]), "SMT-PKG-MICRO") == ["red"], pkg
    assert _lv(dict(BASE, components=[
        {"name": "R1", "package": "0402"}]), "SMT-PKG-MICRO") == []
    assert _lv(dict(BASE, components=[
        {"name": "R1", "package": "0603"}]), "SMT-PKG-MICRO") == []


def test_billing_admission_flips_at_0_5():
    b45 = dict(BASE, components=[
        {"name": "U1", "package": "BGA", "bga_pitch_mm": 0.45}])
    b50 = dict(BASE, components=[
        {"name": "U1", "package": "BGA", "bga_pitch_mm": 0.5}])
    bill45 = billing.assess_smt(b45, couponguard.check(b45))
    bill50 = billing.assess_smt(b50, couponguard.check(b50))
    assert bill45["admission"] == "standard"
    assert bill50["admission"] == "economic"


def test_coupon_smt_scan_uses_new_threshold():
    b45 = dict(BASE, components=[
        {"name": "U1", "package": "BGA", "bga_pitch_mm": 0.45}])
    b50 = dict(BASE, components=[
        {"name": "U1", "package": "BGA", "bga_pitch_mm": 0.5}])
    f45 = coupons.match_coupon(b45, "smt", findings=None)
    assert f45["level"] == f45["coupon_impact"] == "unknown"
    assert "SMT-BGA-04" in f45["detail"]  # 服务红线仍明确报告
    f50 = coupons.match_coupon(b50, "smt", findings=[])
    assert f50["level"] == f50["coupon_impact"] == "unknown"
    assert "未检出" in f50["detail"] and "券面" in f50["detail"]


def test_cli_exit_and_fix_detail():
    b45 = dict(BASE, components=[
        {"name": "U1", "package": "BGA", "bga_pitch_mm": 0.45}])
    proc, payload = _run_cli(b45, "--json")
    assert proc.returncode == 1, proc.stdout[-300:]
    hit = [f for f in payload["findings"]
           if f["rule_id"] == "SMT-BGA-04"]
    assert hit and hit[0]["level"] == "red"
    proc, payload = _run_cli(dict(BASE, components=[
        {"name": "U1", "package": "BGA", "bga_pitch_mm": 0.5}]), "--json")
    assert proc.returncode == 0, proc.stdout[-300:]
    import cost_breakdown
    bd = cost_breakdown.build_cost_breakdown([{
        "rule_id": "SMT-BGA-04", "level": "red", "item": "BGA 球距",
        "detail": "d", "advice": "a", "coupon_impact": "voucher_void"}])
    fd = bd["non_free_items"][0]["fix_detail"]
    assert "0.5mm" in fd["suggested"] and "官网核对" in fd["suggested"]
