"""v0.81：阻焊颜色候选防御（合成样本）。

候选只作旁证：显式完整来源+明确阻焊证据+多来源
一致才给颜色，哑黑/黑归一不合并，冲突/不明恒
unknown 灰灯；候选永不喂券判定，与声明 solder_mask
冲突黄灯、一致不另报、无声明灰灯。阻焊层代码/颜色
属性键未逐字段定版，待 dot 真机样本。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import couponguard
import solder_mask

BOARD = {"name": "t", "width_mm": 100, "height_mm": 62,
         "layers": 2, "solder_mask": "black",
         "surface_finish": "OSP", "board_thickness_mm": 1.6,
         "components": [{"name": "R1", "package": "0402"}]}


def _src(records, **kw):
    data = {"source_complete": True, "records": records}
    data.update(kw)
    return data


def _cand_levels(board):
    return [f["level"] for f in couponguard.check(board)
            if f["rule_id"] == "BRD-MASK-CANDIDATE"]


def test_candidate_alias_normalization():
    cand = solder_mask.candidate_from_geometry(
        _src([{"solder_mask": "哑黑色"}]))
    assert cand["status"] == "candidate"
    assert cand["color"] == "matte_black"
    assert cand["source_count"] == 1
    assert cand["candidate_only"] is True
    assert cand["feeds_coupon"] is False
    assert cand["layout_unverified"] is True
    # 多来源别名一致（黑/black/黑色）归一同一规范色
    cand2 = solder_mask.candidate_from_geometry(_src([
        {"solder_mask": "黑"},
        {"key": "阻焊颜色", "value": "BLACK"},
        {"name": "TopSolderMask", "color": "黑色"},
    ]))
    assert cand2["status"] == "candidate"
    assert cand2["color"] == "black"
    assert cand2["source_count"] == 3
    # 全角别名归一
    cand3 = solder_mask.candidate_from_geometry(
        _src([{"solder_mask": "Ｍａｔｔｅ　Ｂｌａｃｋ"}]))
    assert cand3["color"] == "matte_black"


def test_matte_and_plain_not_merged():
    # 哑黑与黑是不同下单选项，来源不一致即冲突灰灯
    cand = solder_mask.candidate_from_geometry(_src([
        {"solder_mask": "哑黑"},
        {"solder_mask": "black"},
    ]))
    assert cand["status"] == "unknown"
    assert cand["color"] is None
    assert "conflicting_mask_color" in cand["unknown_reasons"]


def test_completeness_unconfirmed_always_unknown():
    base = _src([{"solder_mask": "green"}])
    variants = [
        {k: v for k, v in base.items()
         if k != "source_complete"},
        dict(base, source_complete=False),
        dict(base, source_complete="maybe"),
        dict(base, geometry_complete=False),
        dict(base, records=[]),
        dict(base, template=True),
        dict(base, incomplete=True),
        "garbage",
        None,
    ]
    for data in variants:
        cand = solder_mask.candidate_from_geometry(data)
        assert cand["status"] == "unknown", data
        assert cand["color"] is None


def test_no_explicit_mask_source_unknown():
    # 通用 color 挂在非阻焊记录上不冒充阻焊证据
    cand = solder_mask.candidate_from_geometry(_src([
        {"name": "TopLayer", "color": "black"},
        {"name": "TopSilk", "color": "white"},
        {"key": "silkscreen_color", "value": "white"},
    ]))
    assert cand["status"] == "unknown"
    assert "mask_color_source_missing" \
        in cand["unknown_reasons"]


def test_unknown_negation_composite_color_unknown():
    for raw in ("transparent", "not black", "non-black",
                "无阻焊", "黑/绿", "黑色?", "", None, 42,
                "蓝绿色"):
        cand = solder_mask.candidate_from_geometry(
            _src([{"solder_mask": raw}]))
        assert cand["status"] == "unknown", raw
        assert cand["color"] is None


def test_contradictory_flags_unknown():
    variants = [
        {"solder_mask": "green", "disabled": True},
        {"solder_mask": "green", "hidden": True},
        {"solder_mask": "green", "visible": False},
        {"solder_mask": "green", "enabled": False},
        {"solder_mask": "green", "template": True},
        {"name": "TopSolderMask"},
        {"name": "阻焊层", "color": "green",
         "placeholder": True},
        {"key": "solder_mask"},
        {"solder_mask": "green", "ｓｏｌｄｅｒ＿ｍａｓｋ": "red"},
    ]
    for rec in variants:
        cand = solder_mask.candidate_from_geometry(_src([rec]))
        assert cand["status"] == "unknown", rec


def test_attr_array_record():
    # ATTR 数组下标 7=key、8=value（dot 定版布局）
    cand = solder_mask.candidate_from_geometry(_src([
        ["ATTR", "a1", "p1", None, None, None, None,
         "solder_mask", "哑黑"],
        ["ATTR", "a2", "p1", None, None, None, None,
         "Name", "U1"],
    ]))
    assert cand["status"] == "candidate"
    assert cand["color"] == "matte_black"
    bad = solder_mask.candidate_from_geometry(
        _src([["LAYER", 5, "TopSolderMask"]]))
    assert bad["status"] == "unknown"


def test_finding_conflict_yellow_consistent_silent():
    cand = solder_mask.candidate_from_geometry(
        _src([{"solder_mask": "哑黑"}]))
    assert solder_mask.candidate_finding(cand, "哑黑色") is None
    assert solder_mask.candidate_finding(
        cand, "matte black") is None
    f = solder_mask.candidate_finding(cand, "black")
    assert f["level"] == "yellow"
    assert f["coupon_impact"] == "unknown"
    f = solder_mask.candidate_finding(cand, None)
    assert f["level"] == "unknown"
    f = solder_mask.candidate_finding(cand, "transparent")
    assert f["level"] == "unknown"


def test_forged_candidate_gray():
    base = solder_mask.candidate_from_geometry(
        _src([{"solder_mask": "green"}]))
    variants = [
        dict(base, feeds_coupon=True),
        dict(base, candidate_only=False),
        dict(base, layout_unverified=False),
        dict(base, color="哑黑"),
        dict(base, color="transparent"),
        dict(base, source_count=0),
        dict(base, source_count="1"),
        dict(base, unknown_reasons=["x"]),
        dict(base, status="unknown"),
        "garbage",
        None,
    ]
    for cand in variants:
        f = solder_mask.candidate_finding(cand, "green")
        assert f is not None and f["level"] == "unknown", cand


def test_check_candidate_never_feeds_coupon():
    # 候选黑 + 声明绿 4 层：黑板规则仍按声明绿判绿，
    # 候选只报冲突黄灯，不产生废券/红灯
    board = dict(BOARD, layers=4, solder_mask="green",
                 solder_mask_geometry=_src(
                     [{"solder_mask": "black"}]))
    findings = couponguard.check(board)
    blk = [f for f in findings
           if f["rule_id"] == "PCB-BLK-2L"]
    assert blk and blk[0]["level"] == "green"
    assert _cand_levels(board) == ["yellow"]
    assert not any(f["level"] == "red" for f in findings)
    # 候选绿 + 声明黑 4 层：声明付费结论不被候选洗白
    board2 = dict(BOARD, layers=4, solder_mask="black",
                  solder_mask_geometry=_src(
                      [{"solder_mask": "green"}]))
    blk2 = [f for f in couponguard.check(board2)
            if f["rule_id"] == "PCB-BLK-2L"]
    assert blk2 and blk2[0]["level"] != "green"
    assert _cand_levels(board2) == ["yellow"]
    # 一致不另报
    board3 = dict(BOARD,
                  solder_mask_geometry=_src(
                      [{"solder_mask": "黑色"}]))
    assert _cand_levels(board3) == []


def test_check_dual_source_conflict_and_garbage():
    geo = _src([{"solder_mask": "green"}])
    cand = solder_mask.candidate_from_geometry(
        _src([{"solder_mask": "black"}]))
    board = dict(BOARD, solder_mask_geometry=geo,
                 solder_mask_candidate=cand)
    assert _cand_levels(board) == ["unknown"]
    board2 = dict(BOARD, solder_mask_candidate="garbage")
    assert _cand_levels(board2) == ["unknown"]
    board3 = dict(BOARD, solder_mask_geometry="garbage")
    assert _cand_levels(board3) == ["unknown"]


def test_parser_ir_candidate_not_in_check_input(tmp_path):
    import json
    import zipfile

    import eprj3_parser
    path = tmp_path / "v081.epro"
    rows = [{"type": "DOCHEAD", "docType": "PCB"},
            ["LAYER", 1, "TOP", "Top Layer", 3],
            ["LAYER", 2, "BOTTOM", "Bottom Layer", 3]]
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("project2.json",
                    json.dumps({"name": "V081"}))
        zf.writestr("documents/uuid-pcb", "\n".join(
            json.dumps(x) for x in rows))
    ir = eprj3_parser.parse_project(path)
    cand = ir["solder_mask_candidate"]
    assert cand["status"] == "unknown"
    assert cand["feeds_coupon"] is False
    assert ir["stats"]["solder_mask_candidate_status"] \
        == "unknown"
    check_input = eprj3_parser.board_to_check_input(ir)
    assert "solder_mask_candidate" not in check_input
    assert "solder_mask_geometry" not in check_input
