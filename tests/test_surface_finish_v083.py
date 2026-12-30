"""v0.83：表面处理候选防御（合成样本）。

候选只作旁证：显式完整来源+明确表面处理证据+多来源
一致才给处理，有铅/无铅/泛称喷锡归一不合并，冲突/
不明恒 unknown 灰灯；候选永不喂券判定，与声明
surface_finish 冲突黄灯、一致不另报、无声明灰灯。
表面处理属性键未逐字段定版，待 dot 真机样本。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import couponguard
import surface_finish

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
            if f["rule_id"] == "BRD-FINISH-CANDIDATE"]


def test_candidate_alias_normalization():
    cand = surface_finish.candidate_from_geometry(
        _src([{"surface_finish": "沉金"}]))
    assert cand["status"] == "candidate"
    assert cand["finish"] == "enig"
    assert cand["source_count"] == 1
    assert cand["candidate_only"] is True
    assert cand["feeds_coupon"] is False
    assert cand["layout_unverified"] is True
    # 多来源别名一致（沉金/ENIG/化金）归一同一规范处理
    cand2 = surface_finish.candidate_from_geometry(_src([
        {"surface_finish": "沉金"},
        {"key": "表面处理", "value": "ENIG"},
        {"name": "SurfaceFinish", "finish": "化金"},
    ]))
    assert cand2["status"] == "candidate"
    assert cand2["finish"] == "enig"
    assert cand2["source_count"] == 3
    # OSP/抗氧化同归一；全角别名归一
    cand3 = surface_finish.candidate_from_geometry(_src([
        {"surface_finish": "抗氧化"},
        {"surface_finish": "ＯＳＰ"},
    ]))
    assert cand3["finish"] == "osp"
    assert cand3["source_count"] == 2


def test_hasl_variants_not_merged():
    # 有铅/无铅/泛称喷锡是不同下单选项，不合并
    for a, b in (("有铅喷锡", "无铅喷锡"),
                 ("有铅喷锡", "喷锡"),
                 ("无铅喷锡", "HASL")):
        cand = surface_finish.candidate_from_geometry(_src([
            {"surface_finish": a},
            {"surface_finish": b},
        ]))
        assert cand["status"] == "unknown", (a, b)
        assert cand["finish"] is None
        assert "conflicting_surface_finish" \
            in cand["unknown_reasons"]
    # 镀金（电金）与沉金不合并
    cand = surface_finish.candidate_from_geometry(_src([
        {"surface_finish": "镀金"},
        {"surface_finish": "沉金"},
    ]))
    assert cand["status"] == "unknown"


def test_completeness_unconfirmed_always_unknown():
    base = _src([{"surface_finish": "ENIG"}])
    variants = [
        {k: v for k, v in base.items()
         if k != "source_complete"},
        dict(base, source_complete=False),
        dict(base, source_complete="maybe"),
        dict(base, finish_complete=False),
        dict(base, records=[]),
        dict(base, template=True),
        dict(base, incomplete=True),
        dict(base, disabled=True),
        "garbage",
        None,
    ]
    for variant in variants:
        cand = surface_finish.candidate_from_geometry(variant)
        assert cand["status"] == "unknown", variant
        assert cand["finish"] is None


def test_no_explicit_finish_source_not_impersonated():
    # 通用 finish 挂在非表面处理记录上不算证据
    cand = surface_finish.candidate_from_geometry(_src([
        {"name": "TopCopper", "finish": "ENIG"},
        {"name": "TopSilk", "finish": "OSP"},
        {"color": "black"},
    ]))
    assert cand["status"] == "unknown"
    assert "surface_finish_source_missing" \
        in cand["unknown_reasons"]
    # 身份自认表面处理但无处理值：灰灯不猜
    cand2 = surface_finish.candidate_from_geometry(
        _src([{"name": "SurfaceFinish"}]))
    assert cand2["status"] == "unknown"
    assert "surface_finish_missing" in cand2["unknown_reasons"]


def test_unknown_negated_compound_finish_gray():
    for val in ("not ENIG", "非沉金", "无沉金", "沉金或OSP",
                "ENIG/OSP", "未知工艺", "", 42, None,
                ["ENIG"], {"finish": "ENIG"}):
        cand = surface_finish.candidate_from_geometry(
            _src([{"surface_finish": val}]))
        assert cand["status"] == "unknown", val
        assert cand["finish"] is None
    # 无铅喷锡是精确别名，不被「无」字误伤
    cand = surface_finish.candidate_from_geometry(
        _src([{"surface_finish": "无铅喷锡"}]))
    assert cand["finish"] == "hasl_leadfree"


def test_contradictory_markers_gray():
    variants = [
        {"surface_finish": "ENIG", "disabled": True},
        {"surface_finish": "ENIG", "hidden": True},
        {"surface_finish": "ENIG", "visible": False},
        {"surface_finish": "ENIG",
         "is_surface_finish": False},
        {"surface_finish": "ENIG", "template": True},
        {"name": "NotSurfaceFinish", "finish": "ENIG"},
        {"name": "非表面处理", "surface_finish": "ENIG"},
        {"name": "SurfaceFinishRemoved",
         "surface_finish": "ENIG"},
        {"name": "TopSilk", "type": "surface_finish",
         "finish": "ENIG"},
        {"key": "surface_finish", "attr_key": "finish",
         "value": "ENIG"},
        {"surface_finish": "ENIG", "finish": "OSP"},
    ]
    for entry in variants:
        cand = surface_finish.candidate_from_geometry(
            _src([entry]))
        assert cand["status"] == "unknown", entry
    # 非矛盾方向不误伤；通用 finish 同值不误报
    cand = surface_finish.candidate_from_geometry(_src([
        {"surface_finish": "ENIG", "disabled": False,
         "visible": True, "finish": "沉金"}]))
    assert cand["status"] == "candidate"
    assert cand["finish"] == "enig"


def test_attr_array_record():
    # ATTR 数组下标 7=key、8=value（dot 定版布局）
    attr = ["ATTR", "id1", "p", None, None, None, None,
            "表面处理", "沉金"]
    cand = surface_finish.candidate_from_geometry(_src([attr]))
    assert cand["status"] == "candidate"
    assert cand["finish"] == "enig"
    # 非表面处理 ATTR 不冒充
    attr2 = ["ATTR", "id2", "p", None, None, None, None,
             "阻焊颜色", "黑色"]
    cand2 = surface_finish.candidate_from_geometry(_src([attr2]))
    assert cand2["status"] == "unknown"


def test_candidate_finding_levels():
    cand = surface_finish.candidate_from_geometry(
        _src([{"surface_finish": "沉金"}]))
    # 与声明冲突黄灯；一致不另报；无声明/声明畸形灰灯
    f = surface_finish.candidate_finding(cand, "OSP")
    assert f["level"] == "yellow"
    assert f["rule_id"] == "BRD-FINISH-CANDIDATE"
    assert f["coupon_impact"] == "unknown"
    assert surface_finish.candidate_finding(cand, "ENIG") is None
    assert surface_finish.candidate_finding(cand, "化金") is None
    assert surface_finish.candidate_finding(
        cand, None)["level"] == "unknown"
    assert surface_finish.candidate_finding(
        cand, "  ")["level"] == "unknown"
    assert surface_finish.candidate_finding(
        cand, "未知")["level"] == "unknown"
    # unknown 候选恒灰灯
    unk = surface_finish.candidate_from_geometry({})
    assert surface_finish.candidate_finding(
        unk, "OSP")["level"] == "unknown"


def test_forged_candidate_gray():
    good = surface_finish.candidate_from_geometry(
        _src([{"surface_finish": "ENIG"}]))
    variants = [
        dict(good, feeds_coupon=True),
        dict(good, candidate_only=False),
        dict(good, layout_unverified=False),
        dict(good, finish="沉金"),
        dict(good, finish=["enig"]),
        dict(good, finish={"x": 1}),
        dict(good, source_count=0),
        dict(good, source_count=True),
        dict(good, unknown_reasons=["x"]),
        dict(good, kind="solder_mask_candidate"),
        "garbage",
        None,
    ]
    for variant in variants:
        f = surface_finish.candidate_finding(variant, "OSP")
        assert f["level"] == "unknown", variant


def test_check_candidate_never_feeds_coupon():
    # 候选沉金 + 声明 OSP：沉金费规则仍按声明判，
    # 候选只报冲突黄灯，不产生沉金费结论
    board = dict(BOARD, surface_finish_geometry=_src(
        [{"surface_finish": "沉金"}]))
    findings = couponguard.check(board)
    assert _cand_levels(board) == ["yellow"]
    enig = [f for f in findings
            if f["rule_id"] == "PCB-ENIG-FEE"]
    assert enig and all(f["level"] == "green" for f in enig)
    # 候选 OSP + 声明沉金：声明付费结论不被候选洗白
    board2 = dict(BOARD, surface_finish="ENIG",
                  surface_finish_geometry=_src(
                      [{"surface_finish": "抗氧化"}]))
    findings2 = couponguard.check(board2)
    assert _cand_levels(board2) == ["yellow"]
    enig2 = [f for f in findings2
             if f["rule_id"] == "PCB-ENIG-FEE"]
    assert enig2 and any(f["level"] == "yellow"
                         for f in enig2)
    # 一致不另报；无声明灰灯
    board3 = dict(BOARD, surface_finish_geometry=_src(
        [{"surface_finish": "OSP"}]))
    assert _cand_levels(board3) == []
    board4 = dict(BOARD, surface_finish=None,
                  surface_finish_geometry=_src(
                      [{"surface_finish": "OSP"}]))
    assert _cand_levels(board4) == ["unknown"]


def test_check_dual_source_and_garbage_gray():
    cand = surface_finish.candidate_from_geometry(
        _src([{"surface_finish": "ENIG"}]))
    # 双来源一致：正常比对声明
    board = dict(BOARD, surface_finish_candidate=cand,
                 surface_finish_geometry=_src(
                     [{"surface_finish": "沉金"}]))
    assert _cand_levels(board) == ["yellow"]
    # 双来源不一致：灰灯不藏冲突
    board2 = dict(BOARD, surface_finish_candidate=cand,
                  surface_finish_geometry=_src(
                      [{"surface_finish": "OSP"}]))
    assert _cand_levels(board2) == ["unknown"]
    # 垃圾输入灰灯不崩
    for junk in ("garbage", 42, None, {"records": "x"}):
        board3 = dict(BOARD, surface_finish_geometry=junk)
        assert _cand_levels(board3) == ["unknown"], junk
        board4 = dict(BOARD, surface_finish_candidate=junk)
        assert _cand_levels(board4) == ["unknown"], junk


def test_parser_ir_candidate_not_in_check_input(tmp_path):
    import json
    import zipfile

    import eprj3_parser
    path = tmp_path / "v083.epro"
    rows = [{"type": "DOCHEAD", "docType": "PCB"},
            ["LAYER", 1, "TOP", "Top Layer", 3],
            ["LAYER", 2, "BOTTOM", "Bottom Layer", 3]]
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("project2.json",
                    json.dumps({"name": "V083"}))
        zf.writestr("documents/uuid-pcb", "\n".join(
            json.dumps(x) for x in rows))
    ir = eprj3_parser.parse_project(path)
    cand = ir["surface_finish_candidate"]
    assert cand["status"] == "unknown"
    assert cand["finish"] is None
    assert cand["candidate_only"] is True
    assert cand["feeds_coupon"] is False
    assert ir["stats"]["surface_finish_candidate_status"] \
        == "unknown"
    check_input = eprj3_parser.board_to_check_input(ir)
    assert "surface_finish_candidate" not in check_input
    assert "surface_finish_geometry" not in check_input
