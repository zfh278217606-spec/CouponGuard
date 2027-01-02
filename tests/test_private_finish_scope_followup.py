"""v1.99.97 fee scope isolation without changing established ID/levels."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import couponguard as cg
import billing
import cost_breakdown as cb
import coupons

BASE={"width_mm":80,"height_mm":60,"layers":2,"board_thickness_mm":1.6,
      "solder_mask":"green","quantity":5,"is_panel":False,"eda_native":True,
      "impedance":False,"via_in_pad":False,"components":[{"package":"0402"}]}
PRICES={"enig_fee":[80,120],"_snapshot":{"source":"SYNTHETIC ONLY",
        "verified":True,"verified_date":"2026-12-29","effective_from":"2026-12-01",
        "effective_to":"2027-12-31","snapshot_id":"synthetic-not-factory-price"}}

def b(fin,**kw): return dict(BASE,surface_finish=fin,**kw)
def fee(fs): return next(x for x in fs if x["rule_id"]=="PCB-ENIG-FEE")
def fee_line(bill): return next(x for x in bill["lines"] if x["rule_id"]=="PCB-ENIG-FEE")
def cost_item(report):return next(x for x in report["unknown_items"] if x["rule_id"]=="PCB-ENIG-FEE")


def test_hasl_retains_yellow_impact_but_never_enig_snapshot_price():
    for v in ("HASL"," hasl ","喷锡","有铅喷锡","无铅喷锡","lead-free HASL",
              "leaded HASL","HASL-Pb","hot air solder leveling","LFHASL","ＨＡＳＬ"):
        board=b(v);fs=cg.check(board);f=fee(fs)
        assert f["level"]=="yellow" and f["coupon_impact"]=="unknown"
        assert f["surface_finish_scope"]=="hasl"
        for bill in (billing.assess_smt(board,fs,PRICES),billing.assess_smt(None,fs,PRICES)):
            line=fee_line(bill)
            assert "喷锡订单" in line["item"] and "沉金工艺费（" not in line["item"]
            assert line["price"]["kind"]=="unknown"
            c=cb.build_cost_breakdown(fs,bill)
            assert c["free_possible"] is None and c["surcharge_count"]==0
            assert cost_item(c)["price"]["kind"]=="unknown"
            assert "沉金改 OSP" not in cost_item(c)["fix_detail"]["suggested"]
        for typ in ("osp","enig","general"): assert coupons.match_coupon(board,typ)["level"]=="red"


def test_genuine_enig_keeps_verified_only_price_and_original_conditions():
    for v in ("ENIG","沉金","化金","沉镍金","Electroless nickel immersion gold"):
        for ratio,level in ((15,"green"),(20,"green"),(21,"red")):
            board=b(v,enig_area_ratio=ratio);fs=cg.check(board)
            f=fee(fs); assert f["level"]=="yellow" and f["surface_finish_scope"]=="enig"
            assert f["coupon_impact"]=="unknown"
            bill=billing.assess_smt(board,fs,PRICES)
            assert fee_line(bill)["price"]=={"kind":"range","low":80.0,"high":120.0,"currency":"CNY"}
            c=cb.build_cost_breakdown(fs,bill)
            assert cost_item(c)["price"]["kind"]=="range" and "沉金改 OSP" in cost_item(c)["fix_detail"]["suggested"]
            assert coupons.match_coupon(board,"enig")["level"]==level
            assert coupons.match_coupon(board,"osp")["level"]=="red"


def test_legacy_untyped_yellow_or_conflicts_cannot_leak_enig_money():
    oldf={"rule_id":"PCB-ENIG-FEE","level":"yellow","item":"表面处理",
          "detail":"old scope not typed","coupon_impact":"unknown"}
    known_enig=b("ENIG")
    for board in (b("HASL"),None,b("not ENIG"),b("ENEPIG"),b("OSP")):
        bill=billing.assess_smt(board,[oldf],PRICES)
        assert fee_line(bill)["price"]["kind"]=="unknown"
    # Old findings with actual explicit ENIG can still derive correct bill row.
    assert fee_line(billing.assess_smt(known_enig,[oldf],PRICES))["price"]["kind"]=="range"
    new_hasl=cg.check(b("HASL"));new_enig=cg.check(known_enig)
    assert fee_line(billing.assess_smt(b("HASL"),new_enig,PRICES))["price"]["kind"]=="unknown"
    assert fee_line(billing.assess_smt(known_enig,new_hasl,PRICES))["price"]["kind"]=="unknown"
    # Even a mismatched caller-supplied old bill snapshot cannot flow to HASL.
    wrong=billing.assess_smt(known_enig,new_enig,PRICES)
    assert cost_item(cb.build_cost_breakdown(new_hasl,wrong))["price"]["kind"]=="unknown"
    assert cost_item(cb.build_cost_breakdown([oldf],wrong))["price"]["kind"]=="unknown"


def test_enepig_and_unknown_never_treat_as_enig_or_wrong_coupon_proof():
    for v in ("ENEPIG","沉镍钯金","化镍钯金"):
        board=b(v,enig_area_ratio=95);fs=cg.check(board)
        f=fee(fs);assert f["level"]=="unknown" and f["surface_finish_scope"]=="enepig"
        assert not any(x["rule_id"]=="PCB-ENIG-AREA" for x in fs)
        assert not any(x["rule_id"]=="PCB-ENIG-FEE" for x in billing.assess_smt(board,fs,PRICES)["lines"])
        assert coupons.match_coupon(board,"osp")["level"]=="red"
    for v in ("镍钯金","UNFAMILIAR_FINISH","not ENIG","沉金+OSP",
              "immersion gold","化镍金","-OSP_","O-S-P","O_S_P","\u200b-ＥＮＩＧ_","E N I G",
              None,"",True,{},[]):
        board=b(v);fs=cg.check(board)
        assert fee(fs)["level"]=="unknown" and "surface_finish_scope" not in fee(fs)
        assert "沉金改 OSP" not in cost_item(cb.build_cost_breakdown(fs))["fix_detail"]["suggested"]
        for typ in ("osp","enig","general"): assert coupons.match_coupon(board,typ)["level"]=="unknown"
        # Field's unknown state cannot suppress an independent confirmed fact.
        hist=dict(board,prior_month_paid_cny=25,prior_month_shipped=True)
        assert coupons.match_coupon(dict(hist,width_mm=101),"general")["level"]=="red"
        assert coupons.match_coupon(dict(hist,is_panel=True),"general")["level"]=="red"
        assert coupons.match_coupon(dict(hist,layers=1),"general")["level"]=="unknown"
        assert coupons.match_coupon(dict(hist,quantity=6),"general")["level"]=="red"
        assert coupons.match_coupon(dict(board,enig_area_ratio=21),"enig")["level"]=="red"


def test_osp_alias_actual_condition_and_jiepei_filter():
    for v in ("OSP","抗氧化","抗氧化处理","ＯＳＰ"):
        board=b(v);assert fee(cg.check(board))["level"]=="green"
        assert coupons.match_coupon(board,"osp")["level"]=="green"
        assert coupons.match_coupon(board,"enig")["level"]=="red"
    for v in ("HASL","ENEPIG","ENIG","OSP","not ENIG"):
        assert not any(x["rule_id"]=="PCB-ENIG-FEE" for x in cg.filter_for_coupon(cg.check(b(v)),"jiepei240"))


def test_multiple_scope_and_bills_order_independent_no_cross_price():
    import copy
    en=fee(cg.check(b("ENIG")));ha=fee(cg.check(b("HASL")))
    legacy=copy.deepcopy(en);legacy.pop("surface_finish_scope")
    good=billing.assess_smt(b("ENIG"),[en],PRICES)
    assert fee_line(good)["surface_finish_scope"]=="enig"
    for rows in ([en,ha],[ha,en],[en,legacy],[legacy,en]):
        for board in (None,b("ENIG"),b("HASL"),b("not ENIG")):
            bill=billing.assess_smt(board,rows,PRICES)
            assert fee_line(bill)["price"]["kind"]=="unknown"
            for injected in (bill,good):
                assert all(i["price"]["kind"]=="unknown" for i in cb.build_cost_breakdown(rows,injected)["unknown_items"])
    # Duplicate equal affirmative scope/price is not a contradiction.
    bill=billing.assess_smt(b("ENIG"),[en,copy.deepcopy(en)],PRICES)
    assert fee_line(bill)["price"]["kind"]=="range"
    duplicate=copy.deepcopy(good);duplicate["lines"].append(copy.deepcopy(fee_line(good)))
    assert cost_item(cb.build_cost_breakdown([en],duplicate))["price"]["kind"]=="range"
    # Legacy and conflicting externally passed numeric bill lines do not prove price.
    for corrupt in ("unscoped","non_enig","duplicate_scope","duplicate_price","duplicate_unscoped"):
        wrong=copy.deepcopy(good);line=fee_line(wrong)
        if corrupt=="unscoped":line.pop("surface_finish_scope")
        elif corrupt=="non_enig":line["surface_finish_scope"]="hasl"
        else:
            alt=copy.deepcopy(line)
            if corrupt=="duplicate_scope":alt["surface_finish_scope"]="hasl"
            elif corrupt=="duplicate_price":alt["price"]["low"]=83
            else:alt.pop("surface_finish_scope")
            wrong["lines"].append(alt)
        for rows in (wrong["lines"],list(reversed(wrong["lines"]))):
            assert cost_item(cb.build_cost_breakdown([en],dict(wrong,lines=rows)))["price"]["kind"]=="unknown"
    # Independent ordinary board rejection is not suppressed by a scope conflict.
    red=next(x for x in cg.check(dict(b("ENIG"),width_mm=101)) if x["rule_id"]=="BRD-SIZE-100")
    cost=cb.build_cost_breakdown([en,ha,red],good)
    assert cost["free_possible"] is False and cost["voucher_void_count"]==1
