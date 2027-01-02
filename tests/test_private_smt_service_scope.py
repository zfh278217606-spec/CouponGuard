import copy
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import couponguard as cg
import billing
import coupons
import cost_breakdown as cb
import html_report
import package_pitch

BASE = dict(name="anonymous", width_mm=80, height_mm=80, layers=2,
            solder_mask="green", surface_finish="OSP", board_thickness_mm=1.6,
            eda_native=True, quantity=5, is_panel=False, impedance=False,
            via_in_pad=False)

def bga(p):
    return dict(BASE, components=[dict(name="U1", package="BGA",
                                      bga_pitch_mm=p)])

def pkg(p):
    return dict(BASE, components=[dict(name="R1", package=p)])

def pin(p):
    return dict(BASE, components=[dict(name="U1", package="QFN",
                                      pin_pitch_mm=p)])

def service(board):
    return [f for f in cg.check(board) if f["rule_id"] in cg.SMT_SERVICE_RULE_IDS]

def test_service_bill_and_coupon_share_actual_boundaries():
    cases = [
        (bga(.35), "SMT-BGA-04"), (bga(.4), "SMT-BGA-04"),
        (bga(.41), "SMT-BGA-04"), (bga(.45), "SMT-BGA-04"),
        (bga(.49), "SMT-BGA-04"), (bga(.499), "SMT-BGA-04"),
        (bga(.5), None), (bga(.51), None),
        (pin(.35), "SMT-PIN-04"), (pin(.399), "SMT-PIN-04"),
        (pin(.4), None), (pin(.5), None),
        (pkg("0201"), "SMT-PKG-MICRO"), (pkg("01005"), "SMT-PKG-MICRO"),
        (pkg("0402"), None), (pkg("0603"), None),
        (bga("０.４５"), "SMT-BGA-04"), (pkg("Ｃ０２０１"), "SMT-PKG-MICRO"),
    ]
    for board, red in cases:
        sf = service(board)
        assert [f["rule_id"] for f in sf if f["level"] == "red"] == ([red] if red else [])
        for f in sf:
            assert f["coupon_impact"] == "unknown"
            assert "被迫" not in f["detail"] and "废券级" not in f["detail"]
        normal = cg.check(board)
        pcb_only = cg.check(board, mode="pcb_only")
        for findings in (None, [], normal, pcb_only):
            bill = billing.assess_smt(board, findings)
            assert bill["admission"] == ("standard" if red else "economic")
            assert bill["admission_scope"] == "component_rule_screen_only"
            assert bill["standard_service_admission"] == "unknown"
            assert bill["total"]["kind"] == "unknown"
        pcb = coupons.match_coupon(board, "osp", findings=normal)
        assert pcb["level"] == "green" and pcb["coupon_impact"] == "none"
        smt = coupons.match_coupon(board, "smt")
        assert smt["level"] == smt["coupon_impact"] == "unknown"
        if red:
            assert red in smt["detail"]
            bd = cb.build_cost_breakdown(normal + [pcb], coupon_type="osp")
            assert bd["free_possible"] is None and bd["non_free_items"] == []
            assert any(i["rule_id"] == red for i in bd["unknown_items"])
            assert "经济型 SMT 不支持" in cg.report(board, normal)
            assert "免费券大概率失效" not in cg.report(board, normal)
            assert "免费券大概率失效" not in html_report.render_html(normal)
        else:
            assert "未检出" in smt["detail"]

def test_board_hard_red_and_service_red_coexist():
    for board, rid in ((dict(bga(.45), width_mm=101), "BRD-SIZE-100"),
                       (dict(bga(.45), via_in_pad=True), "PCB-VIA-IN-PAD")):
        fs = cg.check(board)
        p = coupons.match_coupon(board, "osp")
        assert p["level"] == "red" and p["coupon_impact"] == "voucher_void"
        assert any(f["rule_id"] == rid and f["level"] == "red" for f in fs)
        assert any(f["rule_id"] == "SMT-BGA-04" and f["level"] == "red"
                   and f["coupon_impact"] == "unknown" for f in fs)
        assert cb.build_cost_breakdown(fs + [p])["free_possible"] is False
        assert "免费券大概率失效" in cg.report(board, fs + [p])

def test_smt_coupon_expiry_still_known_red():
    f = coupons.match_coupon(dict(bga(.5), coupon_expiry_date="2026-12-31"),
                             "smt", today=date(2027, 1, 2))
    assert (f["level"], f["coupon_impact"]) == ("red", "voucher_void")
    assert "过期" in f["detail"]

def test_unknown_service_and_coupon_remain_gray():
    cases = [
        dict(BASE, components=[dict(name="U1", package="BGA")]),
        dict(BASE, components=[dict(name="U1", bga_pitch_mm=True)]),
        dict(BASE, components=[dict(name="U1", pin_pitch_mm=-.4)]),
        dict(BASE, components=[dict(name="U1", package=["0402"])]),
        dict(BASE, components=[None]), dict(BASE, components=[]),
        dict(BASE, components=[{"name": "U1", "package_pitch_candidate":
            {"kind": "ball_pitch_candidate", "status": "candidate"}}]),
    ]
    for board in cases:
        assert billing.assess_smt(board)["admission"] == "unknown"
        assert coupons.match_coupon(board, "smt")["level"] == "unknown"

def test_shared_custom_rule_passed_explicitly_and_conflict_stays_unknown():
    rules = copy.deepcopy(cg.load_rules())
    # Test mechanism only, NOT new official factory threshold.
    rules["rules"]["SMT-BGA-04"]["condition"]["threshold"] = .55
    board = bga(.5)
    sf = cg.check(board, rules=rules)
    assert any(f["rule_id"] == "SMT-BGA-04" and f["level"] == "red" for f in sf)
    assert billing.assess_smt(board, rules=rules)["admission"] == "standard"
    assert "SMT-BGA-04" in coupons.match_coupon(board, "smt", rules=rules)["detail"]
    rules["conflicts"]["SMT-BGA-04"] = "synthetic policy conflict"
    assert billing.assess_smt(board, rules=rules)["admission"] == "unknown"
    assert "synthetic policy conflict" in coupons.match_coupon(board, "smt", rules=rules)["detail"]

def test_enig_unchanged_conditions_and_fee_provenance():
    for ratio, level in [(15, "green"), (20, "green"), (21, "red")]:
        board = dict(bga(.5), surface_finish="ENIG", enig_area_ratio=ratio)
        fs = cg.check(board)
        f = coupons.match_coupon(board, "enig")
        assert f["level"] == level
        fee = [x for x in fs if x["rule_id"] == "PCB-ENIG-FEE"]
        assert len(fee) == 1 and fee[0]["level"] == "yellow" and fee[0]["coupon_impact"] == "unknown"
        out = cb.build_cost_breakdown(fs + [f])
        assert out["free_possible"] is (None if level == "green" else False)
        assert out["surcharge_count"] == 0

def test_genuine_geometry_candidate_does_not_grant_or_override_service():
    cases = [
        ("QFN", None, "unknown"), ("BGA", None, "unknown"),
        ("0402", None, "economic"), ("0603", None, "economic"),
        ("0201", None, "standard"),
        ("QFN", {"pin_pitch_mm": .4}, "economic"),
        ("QFN", {"pin_pitch_mm": .399}, "standard"),
        ("BGA", {"bga_pitch_mm": .5}, "economic"),
        ("BGA", {"bga_pitch_mm": .45}, "standard"),
    ]
    for package, declared, expected in cases:
        cand = package_pitch.estimate_package_pitch(
            [{"num": "1", "x": 0, "y": 0}, {"num": "2", "x": .35, "y": 0}],
            coordinate_unit="mm", geometry_complete=True, package=package)
        board = dict(BASE, components=[dict(name="U1", package=package,
                           package_pitch_candidate=cand, **(declared or {}))])
        for findings in (None, cg.check(board), cg.check(board, mode="pcb_only")):
            bill = billing.assess_smt(board, findings=findings)
            assert bill["admission"] == expected
            assert bill["standard_service_admission"] == "unknown"
        assert coupons.match_coupon(board, "smt")["level"] == "unknown"

def test_independent_service_red_survives_other_component_candidate_unknown():
    cand = package_pitch.estimate_package_pitch(
        [{"num": "1", "x": 0, "y": 0}, {"num": "2", "x": .35, "y": 0}],
        coordinate_unit="mm", geometry_complete=True, package="QFN")
    board = bga(.45)
    board["components"].append(dict(name="U2", package="QFN",
                                    package_pitch_candidate=cand))
    assert billing.assess_smt(board)["admission"] == "standard"
    assert "SMT-BGA-04" in coupons.match_coupon(board, "smt")["detail"]

def test_unrelated_generic_pitch_declaration_does_not_resolve_candidate():
    for kind, other_pitch in [
        ("pin_pitch_candidate", {"bga_pitch_mm": .5}),
        ("ball_pitch_candidate", {"pin_pitch_mm": .4}),
    ]:
        board = dict(BASE, components=[dict(name="U1", package="unknown_generic",
            package_pitch_candidate=dict(kind=kind, status="candidate"), **other_pitch)])
        assert billing.assess_smt(board)["admission"] == "unknown"
        assert coupons.match_coupon(board, "smt")["level"] == "unknown"
