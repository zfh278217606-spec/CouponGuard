"""v1.02：盘中孔按层数分档（官网核对 2026-12-16 / 2026-12-22）。

嘉立创《PCB免费打样规则变更通知 | 相关限制取消》
（https://www.jlc.com/portal/factoryVisitDetails/65741，2026-12-16）：
「行业内仅有嘉立创提供免费沉金打样，同时也是唯一提供 6 层板沉金+
盘中孔免费打样服务的平台」「嘉立创在 6 层及以上的所有板子中全部
采用盘中孔制作」；2026-05-16 页（server_guide_40532）「6 层板免费
打样规则…含沉金+盘中孔工艺，高级配置」「盘中孔（树脂塞孔+电镀
盖帽）免费」。
《关于暂停“双面/四层板树脂塞孔+电镀盖帽盘中孔”接单服务的通知》
（https://www.jlc.com/portal/factoryVisitDetails/62081，2026-12-22）：
「因产能有限,自即日起,暂停开放收费服务项｛双面、四层板树脂塞孔+
电镀盖帽盘中孔｝的接单服务」——双面/四层盘中孔是收费服务项。
旧规则逢盘中孔一律红：6 层板免费券（沉金+盘中孔标配）真机必假红。
现按层数：≥6 层绿（标配免费）、双面/四层红（收费项）、单层与
3/5 层/缺失灰。样本均为合成。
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
import couponguard  # noqa: E402
import via_in_pad  # noqa: E402

PAD = {"name": "U1.1", "x_mm": 10.0, "y_mm": 10.0,
       "pad_diameter_mm": 0.6}
VIA_IN = {"name": "V1", "x_mm": 10.05, "y_mm": 10.0,
          "hole_diameter_mm": 0.2}
VIA_OUT = {"name": "V2", "x_mm": 30.0, "y_mm": 30.0,
           "hole_diameter_mm": 0.2}


def _board(**kw):
    base = {"name": "t", "width_mm": 100, "height_mm": 62,
            "layers": 6, "solder_mask": "green", "surface_finish": "ENIG",
            "eda_native": True, "quantity": 5, "is_panel": False,
            "board_thickness_mm": 1.6, "enig_area_ratio": 15,
            "components": [{"name": "U1", "package": "QFN",
                            "pin_pitch_mm": 0.5}],
            "via_in_pad": True}
    base.update(kw)
    return base


def _lvs(board, rid="PCB-VIA-IN-PAD"):
    return [(f["level"], f["coupon_impact"]) for f in couponguard.check(board)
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
    r = couponguard.load_rules()["rules"]["PCB-VIA-IN-PAD"]
    assert r["version"] == "2"
    assert r["effective_from"] == "2026-12-31"
    assert r["verified"] is True and r["verified_date"] == "2026-12-31"
    assert "factoryVisitDetails/65741" in r["source_url"]
    assert "6层及以上的所有板子中全部采用盘中孔" in r["source_quote"]
    assert "暂停开放收费服务项" in r["source_quote"]
    assert "62081" in r["source_quote"] or "62081" in r["source"]


def test_declared_via_by_layers():
    assert _lvs(_board(layers=6)) == [("green", "none")]
    assert _lvs(_board(layers=8)) == [("green", "none")]
    for n in (2, 4):
        got = _lvs(_board(layers=n))
        assert got == [("red", "voucher_void")], (n, got)
    for n in (1, 3, 5):
        assert _lvs(_board(layers=n)) == [("unknown", "unknown")], n
    assert _lvs(_board(layers=None)) == [("unknown", "unknown")]
    assert _lvs(_board(layers=6, via_in_pad=False)) == []
    assert _lvs({k: v for k, v in _board().items()
                 if k != "via_in_pad"}) == []


def test_declared_detail_wording():
    f6 = [f for f in couponguard.check(_board(layers=6))
          if f["rule_id"] == "PCB-VIA-IN-PAD"][0]
    assert "标配" in f6["detail"] and "2026-12-16" in f6["detail"]
    f4 = [f for f in couponguard.check(_board(layers=4))
          if f["rule_id"] == "PCB-VIA-IN-PAD"][0]
    assert "收费服务项" in f4["detail"] and "2026-12-22" in f4["detail"]


def test_geometry_via_by_layers():
    data = {"pads": [PAD], "vias": [VIA_IN], "geometry_complete": True}
    g6 = via_in_pad.check_via_in_pad(data, layers=6)
    main6 = [f for f in g6 if f["rule_id"] == "PCB-VIA-IN-PAD"]
    assert [f["level"] for f in main6] == ["green"]
    assert main6[0]["coupon_impact"] == "none"
    assert not any(f["rule_id"] == "PCB-VIA-IN-PAD-FILL" for f in g6)
    for n in (2, 4):
        g = via_in_pad.check_via_in_pad(data, layers=n)
        main = [f for f in g if f["rule_id"] == "PCB-VIA-IN-PAD"][0]
        assert main["level"] == "red"
        assert main["coupon_impact"] == "voucher_void"
        assert "收费服务项" in main["detail"]
        assert any(f["rule_id"] == "PCB-VIA-IN-PAD-FILL"
                   and f["level"] == "unknown" for f in g)
    for src in (None, 1, 3, 5, "x", True, 6.5):
        if src is None:
            g = via_in_pad.check_via_in_pad(data)
        else:
            g = via_in_pad.check_via_in_pad(data, layers=src)
        main = [f for f in g if f["rule_id"] == "PCB-VIA-IN-PAD"][0]
        assert main["level"] == "unknown", (src, main)
    # data 自带 layers 且未传参时生效；串数字 "6" 识别
    assert [f["level"] for f in via_in_pad.check_via_in_pad(
        dict(data, layers="6")) if f["rule_id"] == "PCB-VIA-IN-PAD"] \
        == ["green"]
    # 6 层无盘中孔仍绿（几何完成）
    g = via_in_pad.check_via_in_pad(
        {"pads": [PAD], "vias": [VIA_OUT], "geometry_complete": True},
        layers=6)
    assert [f["level"] for f in g] == ["green"]
    # 2 层无盘中孔仍绿
    g = via_in_pad.check_via_in_pad(
        {"pads": [PAD], "vias": [VIA_OUT], "geometry_complete": True},
        layers=2)
    assert [f["level"] for f in g] == ["green"]


def test_billing_and_coupon_impact():
    b6 = _board(layers=6)
    b4 = _board(layers=4)
    bill6 = billing.assess_smt(b6, couponguard.check(b6))
    bill4 = billing.assess_smt(b4, couponguard.check(b4))
    assert bill6["admission"] == "economic"
    assert bill4["admission"] == "economic"
    ids6 = {ln["rule_id"] for ln in bill6["lines"]}
    ids4 = {ln["rule_id"] for ln in bill4["lines"]}
    assert "PCB-VIA-IN-PAD" not in ids6
    assert "PCB-VIA-IN-PAD" in ids4
    via_line = [ln for ln in bill4["lines"]
                if ln["rule_id"] == "PCB-VIA-IN-PAD"][0]
    assert "收费服务项" in via_line["detail"]
    import coupons
    f6 = coupons.match_coupon(_board(layers=6), "enig", findings=None)
    f4 = coupons.match_coupon(_board(layers=4), "enig", findings=None)
    assert f6["level"] == "yellow", f6["detail"]
    assert f4["level"] == "red", f4["detail"]
    assert "收费服务项" in f4["detail"]
    f3 = coupons.match_coupon(_board(layers=3), "enig", findings=None)
    assert f3["level"] == "unknown", f3["detail"]
    fbad = coupons.match_coupon(
        _board(layers=6, via_in_pad="maybe?"), "enig", findings=None)
    assert fbad["level"] == "unknown", fbad["detail"]
    # 4 层 OSP 券同样因盘中孔收费不适用
    f4osp = coupons.match_coupon(
        _board(layers=4, surface_finish="OSP"), "osp", findings=None)
    assert f4osp["level"] == "red" and "收费服务项" in f4osp["detail"]


def test_cli_6layer_enig_via_exit0_and_4layer_exit1():
    proc, payload = _run_cli(_board(layers=6), "--coupon", "enig",
                             "--json")
    assert proc.returncode == 0, proc.stdout[-400:]
    f = [x for x in payload["findings"] if x["rule_id"] == "PCB-VIA-IN-PAD"]
    assert f and f[0]["level"] == "green", f
    proc, payload = _run_cli(_board(layers=4), "--coupon", "enig",
                             "--json")
    assert proc.returncode == 1, proc.stdout[-400:]
    f = [x for x in payload["findings"] if x["rule_id"] == "PCB-VIA-IN-PAD"]
    assert f and f[0]["level"] == "red", f


def test_cli_geometry_6layer_not_red():
    board = _board(layers=6, via_in_pad=None)
    board["pads"] = [PAD]
    board["vias"] = [VIA_IN]
    board["geometry_complete"] = True
    proc, payload = _run_cli(board, "--coupon", "enig", "--json")
    main = [x for x in payload["findings"]
            if x["rule_id"] == "PCB-VIA-IN-PAD"]
    assert main and main[0]["level"] == "green", main
    assert proc.returncode == 0, proc.stdout[-400:]
