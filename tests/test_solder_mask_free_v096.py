"""v0.96：阻焊颜色规则按官网核对重写（PCB-BLK-2L）。

嘉立创《PCB免费打样规则及领券使用教程》（页面更新
2026-11-17，2026-12-31 在线核对）：阻焊颜色 双面板支持杂色；
单、四、六层板仅支持绿油（Q5：阻焊不是绿油券即不可用）。
旧版只挡「黑色阻焊 >2 层」黄灯，4/6 层红/蓝/白/紫等与单层
非绿曾判绿假绿；现单/四/六层非绿为废券级红，2 层任意已知
颜色绿，绿油 1-6 层绿，层数 3/5 或 >6 灰。样本均为合成构造。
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
import couponguard  # noqa: E402

BASE = {"name": "t", "width_mm": 100, "height_mm": 62, "layers": 2,
        "solder_mask": "green", "surface_finish": "OSP",
        "eda_native": True, "quantity": 5, "is_panel": False,
        "board_thickness_mm": 1.6,
        "components": [{"name": "R1", "package": "0402"}]}


def _mask(board):
    return [f for f in couponguard.check(board)
            if f["rule_id"] == "PCB-BLK-2L"]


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
        try:
            payload = json.loads(proc.stdout[proc.stdout.index("{"):])
        except ValueError:
            payload = None
    return proc, payload


def test_two_layer_any_known_color_green():
    for color in ("black", "matte black", "red", "blue", "yellow",
                  "white", "purple", "matte green", "绿", "绿色",
                  "黑", "黑色", "红", "红色", "蓝", "白", "紫",
                  "ｂｌａｃｋ"):
        f = _mask(dict(BASE, layers=2, solder_mask=color))
        assert len(f) == 1 and f[0]["level"] == "green", color
        assert "双面板支持杂色" in f[0]["detail"]


def test_single_4_6_non_green_red_voucher_void():
    for layers in (1, 4, 6):
        for color in ("black", "matte black", "red", "blue", "white",
                      "purple", "yellow", "黑", "红", "ｂｌａｃｋ"):
            f = _mask(dict(BASE, layers=layers, solder_mask=color))
            assert len(f) == 1 and f[0]["level"] == "red", (layers, color)
            assert f[0]["coupon_impact"] == "voucher_void"
            assert "仅支持绿油" in f[0]["detail"]


def test_green_and_nonstandard_layers():
    for layers in (1, 2, 3, 4, 5, 6):
        for color in ("green", "matte green", "绿", "绿色"):
            f = _mask(dict(BASE, layers=layers, solder_mask=color))
            assert f[0]["level"] == "green", (layers, color)
    # 3/5 层非标准档非绿：灰灯不冒充
    for layers in (3, 5):
        assert _mask(dict(BASE, layers=layers,
                          solder_mask="black"))[0]["level"] == "unknown"
    # 超过 6 层：灰灯（层数上限本身另议）
    for color in ("black", "green"):
        assert _mask(dict(BASE, layers=8,
                          solder_mask=color))[0]["level"] == "unknown"


def test_grey_cases_missing_invalid_unknown():
    for patch in ({"solder_mask": ""}, {"solder_mask": None},
                  {"solder_mask": "pink"}, {"solder_mask": 123},
                  {"solder_mask": "black", "layers": None},
                  {"solder_mask": "black", "layers": "x"},
                  {"solder_mask": "black", "layers": 0},
                  {"solder_mask": "black", "layers": 99},
                  {"solder_mask": "black", "layers": 2.9}):
        f = _mask(dict(BASE, **patch))
        assert len(f) == 1 and f[0]["level"] == "unknown", patch


def test_rule_metadata_verified():
    rule = couponguard.load_rules()["rules"]["PCB-BLK-2L"]
    assert rule["severity"] == "red"
    assert rule["voucher_impact"] == "voucher_void"
    assert rule["condition"]["threshold"] == 2
    assert rule["verified"] is True
    assert rule["verified_date"] == "2026-12-31"
    assert "server_guide_65083" in rule["source_url"]
    assert rule["effective_from"] == "2026-12-31"
    assert rule["version"] == "2"


def test_example_oversize_black_and_billing_line():
    board = json.loads(
        (ROOT / "examples" / "oversize-black.json").read_text(
            encoding="utf-8"))
    findings = couponguard.check(board)
    levels = [f["level"] for f in findings]
    assert "red" in levels and "yellow" not in levels
    mask = [f for f in findings if f["rule_id"] == "PCB-BLK-2L"]
    assert mask and mask[0]["level"] == "red"
    bill = billing.assess_smt(board, findings)
    lines = [line for line in bill["lines"]
             if line["rule_id"] == "PCB-BLK-2L"]
    assert lines and lines[0]["item"] == "PCB 打样（免费券失效）"


def test_cli_exit_and_free_possible():
    for patch, rc, free in (
            ({"layers": 4, "solder_mask": "red"}, 1, False),
            ({"layers": 4, "solder_mask": "green"}, 0, True),
            ({"layers": 2, "solder_mask": "black"}, 0, True),
            ({"layers": 1, "solder_mask": "red"}, 1, False),
            ({"layers": 6, "solder_mask": "purple"}, 1, False)):
        proc, payload = _run_cli(dict(BASE, **patch), "--coupon", "osp",
                                 "--json")
        assert proc.returncode == rc, (patch, proc.stdout[-300:])
        assert payload["cost_breakdown"]["free_possible"] is free, patch


def test_jiepei_filter_and_fix_detail():
    fs = couponguard.check(dict(BASE, layers=4, solder_mask="red"))
    kept = couponguard.filter_for_coupon(fs, "jiepei600")
    assert all(f["rule_id"] != "PCB-BLK-2L" for f in kept)
    assert any(f["rule_id"] == "PCB-BLK-2L"
               for f in couponguard.filter_for_coupon(fs, "osp"))
    mask = [f for f in fs if f["rule_id"] == "PCB-BLK-2L"][0]
    bd = cost_breakdown.build_cost_breakdown([mask])
    fd = bd["non_free_items"][0]["fix_detail"]
    assert "solder_mask" in fd["target_param"]
    assert "绿油" in fd["suggested"]
    thick = {"rule_id": "PCB-THICK-FREE", "level": "red", "item": "板厚",
             "detail": "d", "advice": "a", "coupon_impact": "voucher_void"}
    bd2 = cost_breakdown.build_cost_breakdown([thick])
    assert "board_thickness_mm" in \
        bd2["non_free_items"][0]["fix_detail"]["target_param"]
