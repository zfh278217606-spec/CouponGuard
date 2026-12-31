"""v0.79：铜层计数几何候选防御（合成样本）。

候选只作旁证：显式完整层叠+启用状态明确才计数，
模板/禁用/零厚度占位/冲突恒 unknown 灰灯；候选
永不喂券判定，与声明 layers 冲突黄灯、一致不另报、
无声明灰灯。LAYER_PHYS 字段布局未逐字段定版，
待 dot 真机样本。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import couponguard
import layer_count

BOARD = {"name": "t", "width_mm": 100, "height_mm": 62,
         "layers": 2, "solder_mask": "black",
         "surface_finish": "OSP", "board_thickness_mm": 1.6,
         "components": [{"name": "R1", "package": "0402"}]}


def _stack(codes, **kw):
    records = []
    for code in codes:
        records.append({"type": "LAYER", "code": code,
                        "enabled": True})
        records.append({"type": "LAYER_PHYS", "code": code,
                        "thickness": 0.035,
                        "material": "COPPER"})
    data = {"stack_complete": True, "layers": records}
    data.update(kw)
    return data


def _cand_levels(board):
    return [f["level"] for f in couponguard.check(board)
            if f["rule_id"] == "BRD-LAYER-CANDIDATE"]


def test_candidate_two_and_four_layer():
    cand = layer_count.candidate_from_geometry(_stack([1, 2]))
    assert cand["status"] == "candidate"
    assert cand["copper_layer_count"] == 2
    assert cand["copper_layer_codes"] == [1, 2]
    assert cand["candidate_only"] is True
    assert cand["feeds_coupon"] is False
    assert cand["layout_unverified"] is True
    cand4 = layer_count.candidate_from_geometry(
        _stack([1, 15, 16, 2]))
    assert cand4["copper_layer_count"] == 4
    assert cand4["copper_layer_codes"] == [1, 2, 15, 16]


def test_candidate_layer_names_and_fullwidth():
    data = {"stack_complete": True, "layers": [
        {"type": "LAYER", "code": "TopLayer", "enabled": True},
        {"type": "LAYER_PHYS", "code": "ＴｏｐＬａｙｅｒ",
         "thickness": 1, "material": "铜"},
        {"type": "LAYER", "code": "BottomLayer",
         "status": 3},
        {"type": "LAYER_PHYS", "code": 2,
         "thickness": 1, "material": "Outer layer 1oz"},
        {"type": "LAYER", "code": 3, "enabled": True},
    ]}
    cand = layer_count.candidate_from_geometry(data)
    assert cand["status"] == "candidate"
    assert cand["copper_layer_count"] == 2


def test_completeness_unconfirmed_always_unknown():
    base = _stack([1, 2])
    variants = [
        {k: v for k, v in base.items()
         if k != "stack_complete"},
        dict(base, stack_complete=False),
        dict(base, stack_complete="maybe"),
        dict(base, geometry_complete=False),
        dict(base, layers=[]),
        dict(base, layers=None),
        None, [], "x",
    ]
    for data in variants:
        cand = layer_count.candidate_from_geometry(data)
        assert cand["status"] == "unknown", data
        assert cand["copper_layer_count"] is None


def test_template_disabled_placeholder_unknown():
    for mutate in (
            lambda r: r[0].update(template=True),
            lambda r: r[0].update(enabled=False),
            lambda r: r[0].update(status=0),
            lambda r: r[1].update(thickness=0),
            lambda r: r[1].update(placeholder=True),
            lambda r: r[0].pop("enabled"),
            lambda r: r[0].update(status=1),
    ):
        data = _stack([1, 2])
        mutate(data["layers"])
        cand = layer_count.candidate_from_geometry(data)
        assert cand["status"] == "unknown", data
        assert cand["copper_layer_count"] is None


def test_array_records_placeholder_unknown():
    # v0.51 dot 定版形态：LAYER 状态 3 启用确认，
    # LAYER_PHYS 零厚度占位不定版物理层
    data = {"stack_complete": True, "layers": [
        ["LAYER", 1, "TOP", "Top Layer", 3],
        ["LAYER", 2, "BOTTOM", "Bottom Layer", 3],
        ["LAYER_PHYS", 1, "", 0, 0, 0, 0],
        ["LAYER_PHYS", 2, "", 0, 0, 0, 0],
    ]}
    cand = layer_count.candidate_from_geometry(data)
    assert cand["status"] == "unknown"
    assert "layer_thickness_unconfirmed" in \
        cand["unknown_reasons"]


def test_conflicts_and_gaps_unknown():
    variants = []
    data = _stack([1, 2])
    data["layers"].append({"type": "LAYER", "code": 1,
                           "enabled": False})
    variants.append(data)
    data = _stack([1, 2])
    data["layers"][1]["thickness"] = "thick"
    variants.append(data)
    data = _stack([1, 2])
    data["layers"][1]["material"] = "FR4"
    variants.append(data)
    variants.append(_stack([1, 17, 2]))       # 内层代码缺口
    variants.append(_stack([1, 15]))          # 缺底铜
    variants.append(_stack([1, 2, 99]))       # 未知代码
    data = _stack([1, 2])
    del data["layers"][3]                     # 物理层缺一条
    variants.append(data)
    data = _stack([1, 2])
    data["layers"][0]["ｃｏｄｅ"] = 15        # 全角键冲突
    variants.append(data)
    for data in variants:
        cand = layer_count.candidate_from_geometry(data)
        assert cand["status"] == "unknown", data
        assert cand["copper_layer_count"] is None


def test_finding_conflict_yellow_consistent_silent():
    cand = layer_count.candidate_from_geometry(
        _stack([1, 15, 16, 2]))
    finding = layer_count.candidate_finding(cand, 2)
    assert finding["level"] == "yellow"
    assert finding["coupon_impact"] == "unknown"
    assert layer_count.candidate_finding(cand, 4) is None
    assert layer_count.candidate_finding(cand, "４") is None
    assert layer_count.candidate_finding(
        cand, None)["level"] == "unknown"
    assert layer_count.candidate_finding(
        cand, "x")["level"] == "unknown"
    assert layer_count.candidate_finding(
        cand, 2.5)["level"] == "unknown"


def test_forged_candidate_rejected():
    cand = layer_count.candidate_from_geometry(_stack([1, 2]))
    for patch in ({"feeds_coupon": True},
                  {"candidate_only": False},
                  {"layout_unverified": False},
                  {"copper_layer_count": 4},
                  {"copper_layer_codes": [1, 2, 15, 16]},
                  {"copper_layer_codes": [1, 15]},
                  {"unknown_reasons": ["x"]},
                  {"status": "unknown"}):
        forged = dict(cand, **patch)
        finding = layer_count.candidate_finding(forged, 2)
        assert finding["level"] == "unknown", patch


def test_check_candidate_never_feeds_coupon():
    # 候选 4 层、声明 2 层黑板：只黄灯旁证，
    # 黑板免费判定仍按声明 2 层绿灯
    board = dict(BOARD,
                 layer_count_geometry=_stack([1, 15, 16, 2]))
    findings = couponguard.check(board)
    assert _cand_levels(board) == ["yellow"]
    black = [f for f in findings
             if f["rule_id"] == "PCB-BLK-2L"]
    assert black and black[0]["level"] == "green"
    # 声明 4 层黑板仍废券级红（v0.96 官网：四/六层仅绿油），
    # 不被候选 2 层洗白
    board2 = dict(BOARD, layers=4,
                  layer_count_geometry=_stack([1, 2]))
    findings2 = couponguard.check(board2)
    assert _cand_levels(board2) == ["yellow"]
    black2 = [f for f in findings2
              if f["rule_id"] == "PCB-BLK-2L"]
    assert black2 and black2[0]["level"] == "red"


def test_check_dual_source_and_garbage_grey():
    cand = layer_count.candidate_from_geometry(_stack([1, 2]))
    board = dict(BOARD, layer_count_candidate=cand,
                 layer_count_geometry=_stack([1, 15, 16, 2]))
    assert _cand_levels(board) == ["unknown"]
    board = dict(BOARD, layer_count_candidate=cand,
                 layer_count_geometry=_stack([1, 2]))
    assert _cand_levels(board) == []
    board = dict(BOARD, layer_count_candidate="garbage")
    assert _cand_levels(board) == ["unknown"]
    board = dict(BOARD, layer_count_geometry={"layers": []})
    assert _cand_levels(board) == ["unknown"]


def test_parser_ir_candidate_not_in_check_input(tmp_path):
    import json
    import zipfile

    import eprj3_parser
    path = tmp_path / "v079.epro"
    rows = [{"type": "DOCHEAD", "docType": "PCB"},
            ["LAYER", 1, "TOP", "Top Layer", 3],
            ["LAYER", 2, "BOTTOM", "Bottom Layer", 3],
            ["LAYER_PHYS", 1, "", 0, 0, 0, 0],
            ["LAYER_PHYS", 2, "", 0, 0, 0, 0]]
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("project2.json",
                    json.dumps({"name": "V079"}))
        zf.writestr("documents/uuid-pcb", "\n".join(
            json.dumps(x) for x in rows))
    ir = eprj3_parser.parse_project(path)
    cand = ir.get("layer_count_candidate")
    assert cand is not None
    assert cand["status"] == "unknown"
    assert cand["feeds_coupon"] is False
    assert ir["stats"]["layer_count_candidate_status"] == \
        "unknown"
    board = eprj3_parser.board_to_check_input(ir)
    assert "layer_count_candidate" not in board
    assert "layer_count_geometry" not in board
    assert board["layers"] is None
