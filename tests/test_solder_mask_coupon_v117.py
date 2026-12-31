"""v1.17：阻焊颜色不在免费范围时券种判定自身红（dot 15:33 分栏）。

dot 15:33 Q31 残余：4 层红油 + 沉金券旧版 COUPON-ENIG 判绿而
PCB-BLK-2L 红，总体红但券栏绿「分栏待解决」。官网 65083（页面更新
2026-11-17）：免费打样适用范围「阻焊颜色：双面板支持杂色；单、四、
六层板仅支持绿油」。v1.17 起 `_match_pcb_finish` 在层数判定后检查
已声明且可识别的 solder_mask：单/四/六层非绿油 → 券红
voucher_void；2 层杂色仍绿；绿油各层仍绿；缺省/未知颜色不新增
灰灯（由 PCB-BLK-2L 规则提示）。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import couponguard  # noqa: E402
import coupons  # noqa: E402

BASE = {"width_mm": 60, "height_mm": 40, "layers": 4,
        "solder_mask": "red", "surface_finish": "ENIG",
        "board_thickness_mm": 1.6, "quantity": 5, "is_panel": False,
        "eda_native": True, "enig_area_ratio": 10,
        "components": [{"package": "0402"}]}


def test_four_layer_red_mask_enig_coupon_red():
    f = coupons.match_coupon(dict(BASE), "enig")
    assert f["level"] == "red" and f["coupon_impact"] == "voucher_void"
    assert "绿油" in f["detail"] and "4 层" in f["detail"]
    # 规则与券栏一致：PCB-BLK-2L 也红
    fs = couponguard.check(dict(BASE))
    blk = [x for x in fs if x["rule_id"] == "PCB-BLK-2L"][0]
    assert blk["level"] == "red"
    # 4 层红油 + 通用券（沉金）同样红
    g = coupons.match_coupon(
        dict(BASE, eda_native=False, prior_month_paid_cny=25,
             prior_month_shipped=True), "general")
    assert g["level"] == "red" and "绿油" in g["detail"]


def test_other_layers_and_green_mask():
    # 2 层红油：双面板支持杂色 → 绿
    f = coupons.match_coupon(
        dict(BASE, layers=2, surface_finish="OSP", eda_native=True),
        "osp")
    assert f["level"] == "green", f["detail"]
    # 6 层红油 OSP / 1 层红油 OSP → 红
    for layers in (1, 6):
        f = coupons.match_coupon(
            dict(BASE, layers=layers, surface_finish="OSP"), "osp")
        assert f["level"] == "red" and "绿油" in f["detail"], layers
    # 中文「红油」归一为红；4 层仍红
    f = coupons.match_coupon(
        dict(BASE, layers=4, surface_finish="OSP", solder_mask="红油"),
        "osp")
    assert f["level"] == "red", f["detail"]
    # 绿油各层绿；4 层蓝/黑/紫也红
    for mask in ("green", "绿", "绿油", "GREEN"):
        f = coupons.match_coupon(
            dict(BASE, layers=4, surface_finish="OSP", solder_mask=mask),
            "osp")
        assert f["level"] == "green", (mask, f["detail"])
    for mask in ("black", "blue", "purple", "白"):
        f = coupons.match_coupon(
            dict(BASE, layers=4, surface_finish="OSP", solder_mask=mask),
            "osp")
        assert f["level"] == "red", (mask, f["detail"])


def test_missing_or_unknown_mask_now_grey():
    # v1.23（dot 16:03）：缺/未知阻焊颜色无法确认免费资格 → 券灰
    # 并点名 solder_mask（旧版仍判券绿而 PCB-BLK-2L 灰，分栏）
    b = dict(BASE, layers=4, surface_finish="OSP")
    b.pop("solder_mask")
    f = coupons.match_coupon(b, "osp")
    assert f["level"] == "unknown", f["detail"]
    assert "solder_mask" in f["detail"]
    fs = couponguard.check(b)
    blk = [x for x in fs if x["rule_id"] == "PCB-BLK-2L"][0]
    assert blk["level"] == "unknown"
    # 未知颜色（非已知表）：券灰（与 PCB-BLK-2L 同色提示）
    f2 = coupons.match_coupon(
        dict(BASE, layers=4, surface_finish="OSP", solder_mask="rainbow"),
        "osp")
    assert f2["level"] == "unknown", f2["detail"]
    assert "solder_mask" in f2["detail"]
    # 2 层缺阻焊同样灰（规则侧 PCB-BLK-2L 亦灰）
    b2 = dict(BASE, layers=2, surface_finish="OSP")
    b2.pop("solder_mask")
    assert coupons.match_coupon(b2, "osp")["level"] == "unknown"


def test_cli_four_layer_red_mask_exit1_and_coupon_red():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "b.json"
        p.write_text(json.dumps(BASE, ensure_ascii=False),
                     encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(p),
             "--coupon", "enig"],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert proc.returncode == 1, proc.stdout[-300:]
        line = [l for l in proc.stdout.splitlines()
                if "COUPON-ENIG" in l][0]
        assert "🔴" in line and "绿油" in line
