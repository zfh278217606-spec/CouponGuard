"""v1.07：沉金工艺费金额出处诚实化（不改灯色/金额，只改来源表述）。

复核发现：官网 2026-11-17 免费打样规则、2026-11-28 领券页、2024-03-05
《沉金列入免费打样范围》与 2026-12-16 通知均称「免费沉金打样」，
未找到 2 层 ¥30/4 层 ¥40/6 层 ¥50 工艺费的官方页面出处（旧版文案
写成「官网核对」）。v1.07 保留黄灯提示与记录金额，但文案与
rules.toml source 改为「记录口径、未找到官网页面出处、待结算页核实」，
并写出与官方「免费沉金」表述的冲突。
"""
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import coupons  # noqa: E402


def _rule():
    data = tomllib.loads((ROOT / "rules.toml").read_text(encoding="utf-8"))
    for r in data["rules"]:
        if r["rule_id"] == "PCB-ENIG-FEE":
            return r
    raise AssertionError("PCB-ENIG-FEE missing")


def test_rules_toml_source_and_message_honest():
    r = _rule()
    assert r["severity"] == "yellow"
    # v1.12：政策允许抵 0 + 实际结算待核 → impact unknown，不计加钱项
    assert r["voucher_impact"] == "unknown"
    assert not r.get("verified")  # 仍未核对
    src = r["source"]
    for want in ("65083", "抵扣至 0 元", "未找到官方页面出处",
                 "待 dot 真机结算页核实", "6 层板沉金+盘中孔免费打样"):
        assert want in src, want
    msg = r["message_zh"]
    assert "待结算页核实" in msg and "不判已确定收费或 0 元" in msg
    assert "¥30" in msg and "¥50" in msg


def test_enig_coupon_detail_no_longer_claims_official_fee():
    f = coupons.match_coupon(
        {"layers": 4, "surface_finish": "ENIG", "eda_native": True,
         "quantity": 5, "is_panel": False, "enig_area_ratio": 10,
         "width_mm": 60, "height_mm": 40, "solder_mask": "green",
         "board_thickness_mm": 1.6}, "enig")
    assert f["level"] == "green" and f["coupon_impact"] == "none"
    d = f["detail"]
    for want in ("应抵扣至 0 元", "¥40", "未找到官网页面出处",
                 "PCB-ENIG-FEE", "结算页"):
        assert want in d, want
    assert "官网核对：2 层" not in d
    # 6 层记录金额仍在，来源同样标记录
    f6 = coupons.match_coupon(
        {"layers": 6, "surface_finish": "ENIG", "eda_native": True,
         "quantity": 5, "is_panel": False, "enig_area_ratio": 10,
         "width_mm": 60, "height_mm": 40, "solder_mask": "green",
         "board_thickness_mm": 1.6}, "enig")
    assert "¥50" in f6["detail"] and "记录" in f6["detail"]
    # 未知层数分支也不写「官网核对」
    cat = "；".join(coupons.get_coupon("enig")["known_conditions"])
    assert "未找到该金额的官方页面出处" in cat
    assert "官网核对）" not in [k for k in coupons.get_coupon("enig")
                                ["known_conditions"] if "¥30" in k][0]


def test_docs_carry_conflict_note():
    faq = (ROOT / "docs" / "FAQ.md").read_text(encoding="utf-8")
    # v1.12：沉金费用拆分（政策允许抵 0 → 券绿；实收待核单列）
    assert "沉金券按政策适用" in faq
    assert "单列 `PCB-ENIG-FEE`" in faq
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "金额出处待结算页实测" in readme
    th = (ROOT / "docs" / "THRESHOLD_TRACEABILITY.md").read_text(
        encoding="utf-8")
    assert "未\n  找到 ¥30/40/50 的官方页面出处" in th or \
        "找到 ¥30/40/50 的官方页面出处" in th
    hb = (ROOT / "docs" / "RULE_VERIFICATION_HANDBOOK.md").read_text(
        encoding="utf-8")
    assert "未找到 ¥30/40/50 的官方页面出处" in hb


def test_billing_and_guides_consistent_v1071():
    """v1.07.1：账单行与指南不再写「券不覆盖」断言式表述。"""
    import billing
    bill = billing.assess_smt(
        board={"width_mm": 60, "height_mm": 40, "layers": 2,
               "solder_mask": "green", "surface_finish": "ENIG",
               "quantity": 5, "components": [
                   {"name": "R1", "package": "0402"}]},
        findings=[{"rule_id": "PCB-ENIG-FEE", "level": "yellow",
                   "detail": "x"}])
    items = [ln.get("item", "") for ln in bill.get("lines", [])]
    enig = [i for i in items if "沉金" in i]
    assert enig and "待结算页核实" in enig[0], items
    pg = (ROOT / "docs" / "PROJECT_PAGE.md").read_text(encoding="utf-8")
    assert "官网「免费沉金」冲突" in pg
    guide = (ROOT / "docs" / "AGENT_GUIDE.md").read_text(encoding="utf-8")
    assert "官网称免费沉金" in guide
    tut = (ROOT / "docs" / "TUTORIAL.md").read_text(encoding="utf-8")
    assert "以结算页是否 0 元为准" in tut
