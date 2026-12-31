"""v1.15：沉金券缺/空沉金面积声明必须灰（dot 15:30 残余）。

官网 65083（2026-11-17）：沉金券条件「沉金（沉金券，沉金面积 ≤ 整板
20%）」。dot 15:30：完全缺 enig_area_ratio 时旧版仍与 10% 同样判
「券适用」绿（CLI exit 0），不能证明 ≤20% 必需条件，不能只靠
PCB-ENIG-FEE 黄灯降格。v1.15 起：
  - 缺/None/空串 enig_area_ratio → COUPON-ENIG（及通用券沉金）
    灰灯，detail 点名 enig_area_ratio 与 20%；
  - 0–20 → 券绿；>20 → 红；非法/越界 → 灰（点名 enig_area_ratio）；
  - 板级硬拒（尺寸/数量/层数/未发货设计门等）仍优先于面积灰。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import coupons  # noqa: E402

BASE = {"width_mm": 60, "height_mm": 40, "layers": 2,
        "solder_mask": "green", "surface_finish": "ENIG",
        "board_thickness_mm": 1.6, "quantity": 5, "is_panel": False,
        "eda_native": True, "components": [{"package": "0402"}]}


def test_enig_missing_or_empty_area_is_grey():
    for board in (dict(BASE), dict(BASE, enig_area_ratio=None),
                  dict(BASE, enig_area_ratio=""),
                  dict(BASE, enig_area_ratio="   ")):
        f = coupons.match_coupon(board, "enig")
        assert f["level"] == f["coupon_impact"] == "unknown", f
        assert "enig_area_ratio" in f["detail"] and "20%" in f["detail"]
    # 0–20 绿、>20 红、非法/越界灰且点名 enig_area_ratio
    for okv in (0, 10, "15%", 20, 20.0):
        f = coupons.match_coupon(dict(BASE, enig_area_ratio=okv), "enig")
        assert f["level"] == "green", (okv, f["level"], f["detail"])
    for bad in (20.1, 21, 100):
        f = coupons.match_coupon(dict(BASE, enig_area_ratio=bad), "enig")
        assert f["level"] == "red" and f["coupon_impact"] == "voucher_void"
    for inv in ("abc", -1, 101, True):
        f = coupons.match_coupon(dict(BASE, enig_area_ratio=inv), "enig")
        assert f["level"] == "unknown", (inv, f["level"])
        assert "enig_area_ratio" in f["detail"]


def test_general_enig_also_requires_area():
    b = dict(BASE, eda_native=False, prior_month_paid_cny=25,
             prior_month_shipped=True)
    f = coupons.match_coupon(b, "general")
    assert f["level"] == "unknown" and "enig_area_ratio" in f["detail"]
    ok = coupons.match_coupon(dict(b, enig_area_ratio=10), "general")
    assert ok["level"] == "green" and "不限设计软件" in ok["detail"]


def test_cli_exit_codes_for_area_declaration():
    with tempfile.TemporaryDirectory() as td:
        for name, extra, want in (("miss", {}, 3), ("ok", {"enig_area_ratio": 10}, 0),
                                  ("over", {"enig_area_ratio": 21}, 1)):
            p = Path(td) / (name + ".json")
            p.write_text(json.dumps(dict(BASE, **extra),
                                    ensure_ascii=False),
                         encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "couponguard.py"), str(p),
                 "--coupon", "enig"],
                capture_output=True, text=True, encoding="utf-8",
                timeout=60)
            assert proc.returncode == want, (name, proc.returncode,
                                              proc.stdout[-300:])
            if name == "miss":
                assert "enig_area_ratio" in proc.stdout
