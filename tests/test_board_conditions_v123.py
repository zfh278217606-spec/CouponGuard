"""v1.23：板级适用性与实际资格区分（dot 16:03 残余）。

dot：缺 width/mask/thickness 单项时旧版券 finding 绿而总体灰；
4 层 0.8mm 券绿而总体红（PCB-THICK-FREE）。v1.23 在
_match_pcb_finish（嘉立创 OSP/沉金/通用券共用）中：
  - 板厚并入券判定（阈值读 rules.toml PCB-THICK-FREE，0.8–1.6mm；
    4/6 层仅 1.6mm）：不在范围 → 券红 voucher_void；缺/畸形/越界
    → 券灰点名 board_thickness_mm；
  - 缺或未知 solder_mask → 券灰点名 solder_mask（硬拒红仍在前）；
  - 缺 width_mm/height_mm → 券灰点名字段；
  - 硬拒红（4 层 0.8mm）优先于缺声明灰（缺 quantity 等不遮）。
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

BASE = {"width_mm": 60, "height_mm": 40, "layers": 2,
        "solder_mask": "green", "surface_finish": "OSP",
        "board_thickness_mm": 1.6, "quantity": 5, "is_panel": False,
        "eda_native": True, "components": [{"package": "0402"}]}


def test_missing_width_height_mask_thickness_coupon_grey():
    cases = (("width_mm", "width_mm"), ("height_mm", "height_mm"),
             ("solder_mask", "solder_mask"),
             ("board_thickness_mm", "board_thickness_mm"))
    for key, field in cases:
        b = dict(BASE)
        b.pop(key)
        f = coupons.match_coupon(b, "osp")
        assert f["level"] == "unknown", (key, f["level"], f["detail"])
        assert field in f["detail"], (key, f["detail"])
        # 缺失字段单独作用：其余字段齐全的板补回即绿
        assert coupons.match_coupon(dict(BASE), "osp")["level"] == "green"
    # 2 层缺阻焊同样灰；未知颜色灰
    b = dict(BASE, layers=2)
    b.pop("solder_mask")
    assert coupons.match_coupon(b, "osp")["level"] == "unknown"
    f = coupons.match_coupon(
        dict(BASE, solder_mask="rainbow"), "osp")
    assert f["level"] == "unknown" and "solder_mask" in f["detail"]
    # 畸形板厚（字符串/超界）灰
    for bad in ("abc", 0.01, 20):
        f = coupons.match_coupon(
            dict(BASE, board_thickness_mm=bad), "osp")
        assert f["level"] == "unknown", bad


def test_thickness_scope_red_and_matches_rule():
    # 4 层 0.8 / 4 层 1.2 / 6 层 1.2 / 2 层 2.0 → 券红且规则同红
    for layers, thk in ((4, 0.8), (4, 1.2), (6, 1.2), (2, 2.0)):
        b = dict(BASE, layers=layers, board_thickness_mm=thk)
        f = coupons.match_coupon(b, "osp")
        assert f["level"] == "red", (layers, thk, f["detail"])
        assert f["coupon_impact"] == "voucher_void"
        assert "板厚" in f["detail"] and "1.6" in f["detail"]
        rule = [x for x in couponguard.check(b)
                if x["rule_id"] == "PCB-THICK-FREE"][0]
        assert rule["level"] == "red", (layers, thk)
    # 合法组合券绿：2 层 0.8/1.6、4 层 1.6、6 层 1.6、1 层 1.0
    for layers, thk in ((2, 0.8), (2, 1.6), (4, 1.6), (6, 1.6),
                        (1, 1.0)):
        b = dict(BASE, layers=layers, board_thickness_mm=thk)
        assert coupons.match_coupon(b, "osp")["level"] == "green", \
            (layers, thk)
    # 沉金券同判：4 层 0.8 area10 → 红板厚
    fe = coupons.match_coupon(
        dict(BASE, layers=4, surface_finish="ENIG",
             board_thickness_mm=0.8, enig_area_ratio=10), "enig")
    assert fe["level"] == "red" and "板厚" in fe["detail"]


def test_hard_red_not_hidden_by_missing_declarations():
    b = dict(BASE, layers=4, board_thickness_mm=0.8)
    b.pop("quantity")
    b.pop("solder_mask")
    f = coupons.match_coupon(b, "osp")
    assert f["level"] == "red" and "板厚" in f["detail"]
    # 通用券同样：4 层 0.8 → 红先于缺实付灰
    g = coupons.match_coupon(
        dict(BASE, layers=4, board_thickness_mm=0.8), "general")
    assert g["level"] == "red" and "板厚" in g["detail"]


def test_cli_exit_codes_missing_fields_and_four_layer_thin():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "b.json"
        # 缺 width → 券灰 exit 3
        b = dict(BASE)
        b.pop("width_mm")
        p.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(p),
             "--coupon", "osp"],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert r.returncode == 3, r.stdout[-300:]
        assert "⚪ [COUPON-OSP]" in r.stdout and "width_mm" in r.stdout
        # 4 层 0.8mm 沉金 OSP 券 → 券红 exit 1
        p.write_text(json.dumps(
            dict(BASE, layers=4, board_thickness_mm=0.8),
            ensure_ascii=False), encoding="utf-8")
        r2 = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(p),
             "--coupon", "osp"],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert r2.returncode == 1
        assert "🔴 [COUPON-OSP]" in r2.stdout
        # 完整合法板 → exit 0 绿
        p.write_text(json.dumps(BASE, ensure_ascii=False),
                     encoding="utf-8")
        r3 = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(p),
             "--coupon", "osp"],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert r3.returncode == 0, r3.stdout[-300:]
