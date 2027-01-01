"""DFM 几何检查测试：四条规则正/反/临界/缺字段灰灯/strict 未核对灰灯。

阈值均为测试构造的 verified 阈值，仅验证判定逻辑，
不代表嘉立创官方工艺阈值（待官方核对）。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dfm


def _by_rule(findings, rule_id):
    return [f for f in findings if f["rule_id"] == rule_id]


def _verified(value):
    return {"threshold_mm": value, "verified": True, "source": "测试构造"}


def _vip_ir(x=5.0, y=5.0, dia=0.3, w=100, h=62):
    return {"board": {"width_mm": w, "height_mm": h},
            "holes": [{"name": "V1", "x_mm": x, "y_mm": y,
                       "hole_diameter_mm": dia, "in_pad": True}]}


# ------------------------------------------------------------- DFM-VIP-01
def test_vip_green_red_boundary():
    t = {"DFM-VIP-01": _verified(0.3)}
    # d_edge = 5 - 0.15 = 4.85 > 0.3 绿
    f = _by_rule(dfm.check_dfm(_vip_ir(), t), "DFM-VIP-01")[0]
    assert f["level"] == "green" and abs(f["measured_mm"] - 4.85) < 1e-9
    # d_edge = 0.4 - 0.15 = 0.25 < 0.3 红
    f = _by_rule(dfm.check_dfm(_vip_ir(x=0.4), t), "DFM-VIP-01")[0]
    assert f["level"] == "red"
    # d_edge = 0.45 - 0.15 = 0.3 = T 临界黄
    f = _by_rule(dfm.check_dfm(_vip_ir(x=0.45), t), "DFM-VIP-01")[0]
    assert f["level"] == "yellow"


def test_vip_only_in_pad_holes_checked():
    ir = _vip_ir()
    ir["holes"].append({"name": "MH1", "x_mm": 0.2, "y_mm": 0.2,
                        "hole_diameter_mm": 3.2, "in_pad": False})
    f = _by_rule(dfm.check_dfm(ir, {"DFM-VIP-01": _verified(0.3)}),
                 "DFM-VIP-01")[0]
    assert f["level"] == "green"  # 安装孔不参与盘中孔判定


def test_vip_missing_and_empty():
    f = _by_rule(dfm.check_dfm({}), "DFM-VIP-01")[0]
    assert f["level"] == "unknown"
    assert f["reason"] == "MISSING_HOLE_GEOMETRY"
    ir = {"board": {"width_mm": 100, "height_mm": 62}, "holes": []}
    f = _by_rule(dfm.check_dfm(ir), "DFM-VIP-01")[0]
    assert f["level"] == "green"  # 显式无盘中孔，不适用
    ir = _vip_ir()
    del ir["holes"][0]["hole_diameter_mm"]
    f = _by_rule(dfm.check_dfm(ir), "DFM-VIP-01")[0]
    assert f["level"] == "unknown"
    assert f["reason"] == "MISSING_HOLE_GEOMETRY"


def test_vip_strict_unverified_gray():
    # 无阈值 / 阈值未 verified / 裸数字阈值：一律灰灯只报实测
    for t in (None, {"DFM-VIP-01": {"threshold_mm": 0.3}},
              {"DFM-VIP-01": 0.3},
              {"DFM-VIP-01": {"threshold_mm": 0.3, "verified": False}}):
        f = _by_rule(dfm.check_dfm(_vip_ir(), t), "DFM-VIP-01")[0]
        assert f["level"] == "unknown", t
        assert f["reason"] == "UNVERIFIED_RULE"
        assert abs(f["measured_mm"] - 4.85) < 1e-9


# -------------------------------------------------------------- DFM-AR-01
def _ar_ir(pad=0.6, hole=0.3, ecc=0.0):
    return {"pads": [{"name": "P1", "pad_diameter_mm": pad,
                      "hole_diameter_mm": hole, "eccentricity_mm": ecc}]}


def test_annular_green_red_boundary_eccentricity():
    t = {"DFM-AR-01": _verified(0.1)}
    # (0.6-0.3)/2 = 0.15 > 0.1 绿
    f = _by_rule(dfm.check_dfm(_ar_ir(), t), "DFM-AR-01")[0]
    assert f["level"] == "green" and abs(f["measured_mm"] - 0.15) < 1e-9
    # 同心偏移 0.06：0.15-0.06 = 0.09 < 0.1 红
    f = _by_rule(dfm.check_dfm(_ar_ir(ecc=0.06), t), "DFM-AR-01")[0]
    assert f["level"] == "red"
    # 偏移 0.05：恰 0.1 临界黄
    f = _by_rule(dfm.check_dfm(_ar_ir(ecc=-0.05), t), "DFM-AR-01")[0]
    assert f["level"] == "yellow"


def test_annular_missing_and_strict():
    f = _by_rule(dfm.check_dfm({}), "DFM-AR-01")[0]
    assert f["level"] == "unknown" and f["reason"] == "MISSING_PAD_DIAMETER"
    ir = {"pads": [{"name": "P1", "hole_diameter_mm": 0.3}]}
    f = _by_rule(dfm.check_dfm(ir), "DFM-AR-01")[0]
    assert f["level"] == "unknown" and f["reason"] == "MISSING_PAD_DIAMETER"
    f = _by_rule(dfm.check_dfm(_ar_ir()), "DFM-AR-01")[0]
    assert f["level"] == "unknown" and f["reason"] == "UNVERIFIED_RULE"


# ------------------------------------------------------------- DFM-SMB-01
def _smb_ir(dist=1.0, r=0.3, o=0.05):
    return {"mask_openings": [
        {"id": "A", "side": "top", "x_mm": 0, "y_mm": 0,
         "radius_mm": r, "expansion_mm": o},
        {"id": "B", "side": "top", "x_mm": dist, "y_mm": 0,
         "radius_mm": r, "expansion_mm": o}]}


def test_mask_bridge_green_red_boundary():
    t = {"DFM-SMB-01": _verified(0.1)}
    # bridge = 1.0 - 0.35 - 0.35 = 0.3 > 0.1 绿
    f = _by_rule(dfm.check_dfm(_smb_ir(), t), "DFM-SMB-01")[0]
    assert f["level"] == "green" and abs(f["measured_mm"] - 0.3) < 1e-9
    # bridge = 0.75 - 0.7 = 0.05 < 0.1 红
    f = _by_rule(dfm.check_dfm(_smb_ir(dist=0.75), t), "DFM-SMB-01")[0]
    assert f["level"] == "red"
    # bridge = 0.8 - 0.7 = 0.1 = T 临界黄
    f = _by_rule(dfm.check_dfm(_smb_ir(dist=0.8), t), "DFM-SMB-01")[0]
    assert f["level"] == "yellow"


def test_mask_bridge_missing_and_strict():
    f = _by_rule(dfm.check_dfm({}), "DFM-SMB-01")[0]
    assert f["level"] == "unknown"
    assert f["reason"] == "MISSING_SOLDER_MASK_OPENING"
    ir = _smb_ir()
    del ir["mask_openings"][0]["expansion_mm"]
    f = _by_rule(dfm.check_dfm(ir), "DFM-SMB-01")[0]
    assert f["level"] == "unknown"
    assert f["reason"] == "MISSING_SOLDER_MASK_OPENING"
    f = _by_rule(dfm.check_dfm(_smb_ir()), "DFM-SMB-01")[0]
    assert f["level"] == "unknown" and f["reason"] == "UNVERIFIED_RULE"


# ------------------------------------------------------------- DFM-FID-01
def _fid_ir():
    return {"board": {"width_mm": 100, "height_mm": 62},
            "fiducials": [
                {"name": "F1", "x_mm": 5, "y_mm": 5, "diameter_mm": 1.0,
                 "opening_diameter_mm": 2.0},
                {"name": "F2", "x_mm": 95, "y_mm": 57, "diameter_mm": 1.0,
                 "opening_diameter_mm": 2.0},
                {"name": "F3", "x_mm": 95, "y_mm": 5, "diameter_mm": 1.0,
                 "opening_diameter_mm": 2.0}]}


_FID_T = {"DFM-FID-01": {"verified": True, "source": "测试构造",
                         "diameter_mm": 0.8, "edge_mm": 3.0,
                         "min_count": 2, "opening_diameter_mm": 1.6}}


def test_fiducial_all_green_with_verified():
    findings = _by_rule(dfm.check_dfm(_fid_ir(), _FID_T), "DFM-FID-01")
    assert findings and all(f["level"] == "green" for f in findings), findings


def test_fiducial_count_red_and_diameter_boundary():
    ir = _fid_ir()
    ir["fiducials"] = ir["fiducials"][:1]
    findings = _by_rule(dfm.check_dfm(ir, _FID_T), "DFM-FID-01")
    count = [f for f in findings if "数量" in f["item"]][0]
    assert count["level"] == "red"
    ir = _fid_ir()
    for fid in ir["fiducials"]:
        fid["diameter_mm"] = 0.8  # = T 临界
    findings = _by_rule(dfm.check_dfm(ir, _FID_T), "DFM-FID-01")
    dia = [f for f in findings if "直径" in f["item"]][0]
    assert dia["level"] == "yellow"


def test_fiducial_not_diagonal_yellow():
    ir = _fid_ir()
    for fid in ir["fiducials"]:
        fid["y_mm"] = 5  # 同一行，未形成对角
    findings = _by_rule(dfm.check_dfm(ir, _FID_T), "DFM-FID-01")
    diag = [f for f in findings if "对角" in f["item"]][0]
    assert diag["level"] == "yellow"


def test_fiducial_missing_and_strict():
    f = _by_rule(dfm.check_dfm({}), "DFM-FID-01")[0]
    assert f["level"] == "unknown"
    assert f["reason"] == "MISSING_FIDUCIAL_DATA"
    ir = _fid_ir()
    del ir["fiducials"][0]["opening_diameter_mm"]
    findings = _by_rule(dfm.check_dfm(ir, _FID_T), "DFM-FID-01")
    opening = [f for f in findings if "开窗" in f["item"]][0]
    assert opening["level"] == "unknown"
    assert opening["reason"] == "MISSING_FIDUCIAL_DATA"
    # strict：无 verified 阈值时数量/直径/边距/开窗全灰灯
    findings = _by_rule(dfm.check_dfm(_fid_ir()), "DFM-FID-01")
    grays = [f for f in findings if f["level"] == "unknown"]
    assert len(grays) >= 4
    assert all(f["reason"] == "UNVERIFIED_RULE" for f in grays)


def test_empty_ir_all_gray_no_green():
    findings = dfm.check_dfm({})
    assert findings
    assert all(f["level"] == "unknown" for f in findings)
    assert {f["rule_id"] for f in findings} == {
        "DFM-VIP-01", "DFM-AR-01", "DFM-SMB-01", "DFM-FID-01"}
    # Finding 结构与现有兼容
    for f in findings:
        assert {"level", "rule_id", "item", "detail", "advice",
                "coupon_impact"} <= set(f)
