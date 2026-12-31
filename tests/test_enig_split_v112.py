"""v1.12：沉金费用拆分——政策允许抵 0、实际结算待核，不得双计 surcharge。

dot 14:46/15:03 反例：沉金券 2/4/6 层样例同一费用出现两项 surcharge、
free_possible=false；fix_detail 推荐喷锡/OSP 当券内工艺，但实际
HASL/OSP 只 OSP 有效（Q6 喷锡付费）。v1.12：
  - 券种匹配 COUPON-ENIG/通用券(沉金) 按官网 65083 政策给绿
    （符合限定沉金券范围应抵扣至 0 元），impact none；
  - 沉金费只在 PCB-ENIG-FEE 单列：level 仍 yellow，但
    voucher_impact/impact 改 unknown（实收待结算页核实）→
    cost_breakdown 归 unknown_items、surcharge_count=0、
    free_possible=None（不判已确定收费，也不冒充 0 元）；
  - fix_detail 不再推荐喷锡，只建议 OSP（免费券支持，Q6 喷锡不免费）。
"""
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import couponguard  # noqa: E402
import cost_breakdown  # noqa: E402
import coupons  # noqa: E402

ENIG4 = {"name": "ENIG 四层", "width_mm": 60, "height_mm": 40,
         "layers": 4, "solder_mask": "green", "surface_finish": "ENIG",
         "board_thickness_mm": 1.6, "quantity": 5, "is_panel": False,
         "eda_native": True, "enig_area_ratio": 10,
         "components": [{"package": "0402"}]}


def test_single_fee_finding_no_double_surcharge():
    fin = coupons.match_coupon(dict(ENIG4), "enig")
    assert fin["level"] == "green" and fin["coupon_impact"] == "none"
    findings = couponguard.check(dict(ENIG4))
    fee = [f for f in findings if f["rule_id"] == "PCB-ENIG-FEE"]
    assert len(fee) == 1 and fee[0]["level"] == "yellow"
    assert fee[0]["coupon_impact"] == "unknown"
    coupon_fee = [f for f in findings
                  if f["rule_id"] == "PCB-ENIG-FEE"]
    assert len(coupon_fee) == 1  # 券 finding 不再重复计沉金费
    # 券 finding 并入后仍只有一条沉金费
    allf = findings + [fin]
    assert len([f for f in allf if f.get("coupon_impact") == "surcharge"
                and "沉金" in str(f.get("detail", ""))]) == 0
    cb = cost_breakdown.build_cost_breakdown(allf, coupon_type="enig")
    assert cb["surcharge_count"] == 0
    assert [i["rule_id"] for i in cb["non_free_items"]] == []
    assert [i["rule_id"] for i in cb["unknown_items"]] == ["PCB-ENIG-FEE"]
    assert cb["free_possible"] is None  # 不判已确定收费，也不冒充 0 元


def test_fix_detail_no_hasl_recommendation():
    cb = cost_breakdown.build_cost_breakdown(couponguard.check(dict(ENIG4)))
    item = [i for i in cb["unknown_items"]
            if i["rule_id"] == "PCB-ENIG-FEE"][0]
    sug = item["fix_detail"]["suggested"]
    assert "OSP" in sug and "Q6" in sug
    assert "改喷锡" not in sug and "喷锡/OSP" not in sug
    assert "--surface-finish OSP" in item["fix_detail"]["recheck_command"]
    # 同板改 HASL 拿 OSP 券仍红（Q6 喷锡不在免费券内）
    hasl = dict(ENIG4, surface_finish="HASL")
    assert coupons.match_coupon(hasl, "osp")["level"] == "red"
    osp = dict(ENIG4, surface_finish="OSP")
    assert coupons.match_coupon(osp, "osp")["level"] == "green"


def test_rule_toml_impact_unknown_and_policy_wording():
    data = tomllib.loads((ROOT / "rules.toml").read_text(encoding="utf-8"))
    r = [x for x in data["rules"] if x["rule_id"] == "PCB-ENIG-FEE"][0]
    assert r["severity"] == "yellow" and r["voucher_impact"] == "unknown"
    assert "抵扣至 0 元" in r["message_zh"]
    assert "不判已确定收费或 0 元" in r["message_zh"]
    assert "喷锡" in r["fix_hint"] and "不要选" in r["fix_hint"]
    assert "65083" in r["source"]
