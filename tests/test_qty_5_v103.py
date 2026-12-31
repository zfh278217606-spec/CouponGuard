"""v1.03：免费券数量须恰为 5 片（官网 Q5，2026-12-31 核对）。

嘉立创《PCB免费打样规则及领券使用教程》（页面更新 2026-11-17，
https://www.jlc.com/portal/server_guide_65083.html）：
免费范围表「数量 / 出货：5 片，单片出货（不拼板）」；
Q5「按照以下顺序排查：尺寸是否超 10×10cm；数量是否为 5；是否
选择拼板；…任一项超出，券即不可用」；6 层板免费规则「板厚
1.6mm、数量 5 片、单片出货（不拼板）」。《6层板优惠券使用规则》
（server_guide_37576）「…1.6 板厚、数量 5 片、绿油、单片出货
（不拼板）…」。旧版 6–10 片判黄灯「超出部分大概率自付」，与 Q5
「券即不可用」不符；现改红废券级（样板限量 2 层 ≤20 片 / 4-6 层
≤10 片仍单独先判红）。样本均为合成。
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import coupons  # noqa: E402

BASE = {"layers": 2, "width_mm": 80, "height_mm": 60,
        "surface_finish": "OSP", "eda_native": True, "is_panel": False,
        "solder_mask": "green", "board_thickness_mm": 1.6}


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
    return proc


def test_five_is_green():
    assert coupons.match_coupon(dict(BASE, quantity=5), "osp")["level"] \
        == "green"
    b6 = dict(BASE, layers=6, board_thickness_mm=1.6,
              surface_finish="ENIG", quantity=5, enig_area_ratio=10)
    assert coupons.match_coupon(b6, "enig")["level"] == "green"  # v1.12 政策适用


def test_any_non_five_is_red_voucher_void():
    for qty in (1, 3, 4, 6, 10):
        f = coupons.match_coupon(dict(BASE, quantity=qty), "osp")
        assert f["level"] == "red", (qty, f["detail"])
        assert f["coupon_impact"] == "voucher_void", qty
        assert "≠ 官网免费数量 5 片" in f["detail"], (qty, f["detail"])
        assert "Q5" in f["detail"], (qty, f["detail"])
    for qty in (6, 10):
        f = coupons.match_coupon(
            dict(BASE, quantity=qty, surface_finish="ENIG"), "enig")
        assert f["level"] == "red", (qty, f["detail"])
        assert "Q5" in f["detail"]


def test_sample_cap_still_first():
    f = coupons.match_coupon(dict(BASE, quantity=21), "osp")
    assert f["level"] == "red" and "超样板限量" in f["detail"]
    f = coupons.match_coupon(
        dict(BASE, layers=4, quantity=11), "osp")
    assert f["level"] == "red" and "超样板限量" in f["detail"]
    # 样板限量内但非 5 片：按 Q5 红
    f = coupons.match_coupon(
        dict(BASE, layers=4, quantity=10), "osp")
    assert f["level"] == "red" and "Q5" in f["detail"]


def test_alias_pieces_and_invalid_still_unknown():
    f = coupons.match_coupon(dict(BASE, pieces=10), "osp")
    assert f["level"] == "red"
    f = coupons.match_coupon(dict(BASE, quantity=5, pieces=6), "osp")
    assert f["level"] == "unknown"


def test_known_conditions_and_cli_exit():
    c = coupons.get_coupon("osp")
    assert any("数量须恰为 5 片" in k for k in c["known_conditions"])
    b10 = dict(BASE, quantity=10, solder_mask="green",
               board_thickness_mm=1.2, name="t",
               components=[{"name": "R1", "package": "0402"}])
    proc = _run_cli(b10, "--coupon", "osp", "--json")
    assert proc.returncode == 1, proc.stdout[-300:]
    b5 = dict(b10, quantity=5)
    proc = _run_cli(b5, "--coupon", "osp", "--json")
    assert proc.returncode == 0, proc.stdout[-300:]
