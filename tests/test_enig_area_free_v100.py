"""v1.00：沉金面积 ≤20% 与单面板沉金不支持（PCB-ENIG-AREA + 券匹配）。

嘉立创《PCB免费打样规则及领券使用教程》（页面更新
2026-11-17，2026-12-31 在线核对）：
- 表面处理：沉金（沉金券，沉金面积 ≤ 整板 20%）；
- Q7：沉金面积不得超过整板面积的 20%，超出则不享受免费；
  单面板不支持沉金免费；每月限免 1 次；交期比喷锡多约 1 天。
面积占比与单/双面是下单选项，不在工程文件里：只认 JSON/MCP
显式声明 ``enig_area_ratio``（0–100 百分比）；未声明不新增
灰灯（沉金工艺费 PCB-ENIG-FEE 仍黄灯提示自付）。样本均为合成。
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
        "solder_mask": "green", "surface_finish": "ENIG",
        "eda_native": True, "quantity": 5, "is_panel": False,
        "board_thickness_mm": 1.6,
        "components": [{"name": "R1", "package": "0402"}]}


def _area(board):
    return [f for f in couponguard.check(board)
            if f["rule_id"] == "PCB-ENIG-AREA"]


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
    rule = couponguard.load_rules()["rules"]["PCB-ENIG-AREA"]
    assert rule["severity"] == "red"
    assert rule["voucher_impact"] == "voucher_void"
    assert rule["condition"]["threshold"] == 20.0
    assert rule["verified"] is True
    assert rule["verified_date"] == "2026-12-31"
    assert "server_guide_65083" in rule["source_url"]
    assert rule["effective_from"] == "2026-12-31"


def test_area_matrix_green_red():
    for val in (0, 5, 15.5, 19.99, 20, "15", "15%", "20％", " 18 % "):
        f = _area(dict(BASE, enig_area_ratio=val))
        assert len(f) == 1 and f[0]["level"] == "green", val
    for val in (20.01, 25, 50, 100, "20.5%", "99%"):
        f = _area(dict(BASE, enig_area_ratio=val))
        assert len(f) == 1 and f[0]["level"] == "red", val
        assert f[0]["coupon_impact"] == "voucher_void"
        assert "超整板 20%" in f[0]["detail"]


def test_area_invalid_or_absent():
    for val in ("abc", "150", -5, 101, "", True, {}, [20], "nan", "inf"):
        f = _area(dict(BASE, enig_area_ratio=val))
        assert len(f) == 1 and f[0]["level"] == "unknown", val
        assert "无法识别" in f[0]["detail"]
    # 未声明/None 不新增发现（既有无比例基座不受影响）
    assert _area(dict(BASE)) == []
    assert _area(dict(BASE, enig_area_ratio=None)) == []
    # 非沉金板不判（OSP 绿照旧）
    assert _area(dict(BASE, surface_finish="OSP", enig_area_ratio=50)) == []
    assert _area(dict(BASE, surface_finish="OSP")) == []


def test_single_layer_enig_red():
    for fin in ("ENIG", "沉金", "化金"):
        f = _area(dict(BASE, layers=1, surface_finish=fin))
        assert len(f) == 1 and f[0]["level"] == "red", fin
        assert "单面板" in f[0]["detail"]
    # 单面板 + 面积也声明：仍按单面板红
    f = _area(dict(BASE, layers=1, enig_area_ratio=10))
    assert f and f[0]["level"] == "red" and "单面板" in f[0]["detail"]
    # 双面 ENIG 未声明面积：仍只有沉金费黄灯
    fs = couponguard.check(dict(BASE))
    assert all(x["rule_id"] != "PCB-ENIG-AREA" for x in fs)
    assert any(x["rule_id"] == "PCB-ENIG-FEE" and x["level"] == "yellow"
               for x in fs)


def test_coupon_match_enig_area():
    f = coupons.match_coupon(dict(BASE, enig_area_ratio=25), "enig")
    assert f["level"] == "red" and f["coupon_impact"] == "voucher_void"
    assert "20%" in f["detail"]
    f = coupons.match_coupon(dict(BASE, enig_area_ratio="15%"), "enig")
    assert f["level"] == "green" and "¥30" in f["detail"]
    f = coupons.match_coupon(dict(BASE, enig_area_ratio="abc"), "enig")
    assert f["level"] == "unknown"
    # v1.15（dot 15:30）：未声明面积无法证明 ≤20% 必需条件 → 券灰，
    # 且 detail 点名字段 enig_area_ratio
    miss = coupons.match_coupon(dict(BASE), "enig")
    assert miss["level"] == "unknown" and "enig_area_ratio" in miss["detail"]
    assert "20%" in miss["detail"]
    # 空串面积同样灰（声明无法识别）
    empty = coupons.match_coupon(dict(BASE, enig_area_ratio=""), "enig")
    assert empty["level"] == "unknown" and "enig_area_ratio" in empty["detail"]
    # OSP 券不看沉金面积
    osp_board = dict(BASE, surface_finish="OSP", enig_area_ratio=80)
    assert coupons.match_coupon(osp_board, "osp")["level"] == "green"
    joined = "；".join(coupons.get_coupon("enig")["known_conditions"])
    assert "整板 20%" in joined and "单面板" in joined


def test_cli_exit_and_free_possible():
    proc, payload = _run_cli(dict(BASE, enig_area_ratio=25),
                             "--coupon", "enig", "--json")
    assert proc.returncode == 1, proc.stdout[-300:]
    assert payload["cost_breakdown"]["free_possible"] is False
    proc, payload = _run_cli(dict(BASE, layers=1, surface_finish="ENIG"),
                             "--json")
    assert proc.returncode == 1
    assert payload["cost_breakdown"]["free_possible"] is False
    # 2 层沉金 15%：券绿 + PCB-ENIG-FEE 黄（impact unknown），退出码 0
    proc, payload = _run_cli(dict(BASE, enig_area_ratio=15),
                             "--coupon", "enig", "--json")
    assert proc.returncode == 0, proc.stdout[-300:]
    lv = {f["rule_id"]: f["level"] for f in payload["findings"]}
    assert lv["PCB-ENIG-AREA"] == "green"


def test_jiepei_billing_and_fix_detail():
    fs = couponguard.check(dict(BASE, enig_area_ratio=30))
    kept = couponguard.filter_for_coupon(fs, "jiepei240")
    assert all(f["rule_id"] != "PCB-ENIG-AREA" for f in kept)
    assert any(f["rule_id"] == "PCB-ENIG-AREA" for f in
               couponguard.filter_for_coupon(fs, "enig"))
    bill = billing.assess_smt(dict(BASE, enig_area_ratio=30), fs)
    assert any(line["rule_id"] == "PCB-ENIG-AREA"
               and line["item"] == "PCB 打样（免费券失效）"
               for line in bill["lines"])
    hit = [f for f in fs if f["rule_id"] == "PCB-ENIG-AREA"][0]
    bd = cost_breakdown.build_cost_breakdown([hit])
    fd = bd["non_free_items"][0]["fix_detail"]
    assert "enig_area_ratio" in fd["target_param"]
    assert "20%" in fd["suggested"]
