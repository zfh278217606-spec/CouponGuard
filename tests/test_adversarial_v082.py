"""v0.82 对抗硬化第九轮（合成探针，只修真实复现）。

重点 v0.81 solder_mask：否定式层名冒充阻焊、通用色
冲突被藏、key 别名矛盾、矛盾语义键、伪造候选不可
哈希颜色崩溃、密集字段性能；组合检查组+券入口
形态畸形不静默忽略。
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import couponguard
import mcp_server
import solder_mask

BOARD = {"name": "t", "width_mm": 100, "height_mm": 62,
         "layers": 4, "solder_mask": "green",
         "surface_finish": "OSP", "board_thickness_mm": 1.6,
         "components": [{"name": "R1", "package": "0402"}]}


def _src(records, **kw):
    data = {"source_complete": True, "records": records}
    data.update(kw)
    return data


def test_negation_identity_not_mask():
    # NotSolderMask/非阻焊层等含阻焊子串曾给候选，
    # 与声明冲突误报黄灯、与声明一致时静默冒充
    for name in ("NotSolderMask", "NoSolderMask",
                 "SolderMaskRemoved", "非阻焊层",
                 "阻焊已删除", "TopSolderMask (deleted)",
                 "non-solder-mask"):
        cand = solder_mask.candidate_from_geometry(
            _src([{"name": name, "color": "black"}]))
        assert cand["status"] == "unknown", name
    # 名字否定阻焊却带阻焊颜色键：证据自相矛盾
    cand = solder_mask.candidate_from_geometry(
        _src([{"name": "NotSolderMask",
               "solder_mask": "black"}]))
    assert cand["status"] == "unknown"
    # 正常阻焊层名不误伤
    cand = solder_mask.candidate_from_geometry(
        _src([{"name": "TopSolderMask", "color": "black"}]))
    assert cand["status"] == "candidate"
    assert cand["color"] == "black"
    # check() 层：否定身份不再误报冲突黄灯
    board = dict(BOARD, solder_mask_geometry=_src(
        [{"name": "NotSolderMask", "color": "black"}]))
    levels = [f["level"] for f in couponguard.check(board)
              if f["rule_id"] == "BRD-MASK-CANDIDATE"]
    assert levels == ["unknown"]


def test_generic_color_conflict_not_hidden():
    # 明确阻焊色 + 通用 color 已知异色曾静默忽略
    cand = solder_mask.candidate_from_geometry(_src(
        [{"name": "TopSolderMask", "solder_mask": "black",
          "color": "green"}]))
    assert cand["status"] == "unknown"
    assert "conflicting_mask_color" in cand["unknown_reasons"]
    # 通用色同色/未知展示色（十六进制）不误报
    for generic in ("黑色", "#000000"):
        cand = solder_mask.candidate_from_geometry(_src(
            [{"solder_mask": "black", "color": generic}]))
        assert cand["status"] == "candidate", generic


def test_kv_key_alias_conflict():
    # key=solder_mask 而 attr_key=color 曾静默取阻焊侧
    for entry in (
            {"key": "solder_mask", "attr_key": "color",
             "value": "black"},
            {"key": "color", "attribute": "solder_mask",
             "value": "black"}):
        cand = solder_mask.candidate_from_geometry(
            _src([entry]))
        assert cand["status"] == "unknown", entry
    cand = solder_mask.candidate_from_geometry(_src(
        [{"key": "阻焊颜色", "value": "哑黑"}]))
    assert cand["status"] == "candidate"
    assert cand["color"] == "matte_black"


def test_contradictory_semantic_keys():
    for key in ("is_solder_mask", "is_mask", "mask_present",
                "solder_mask_present"):
        cand = solder_mask.candidate_from_geometry(
            _src([{"solder_mask": "black", key: False}]))
        assert cand["status"] == "unknown", key
    # 顶层 disabled/removed 曾照常给候选
    for key in ("disabled", "removed", "hidden", "deleted"):
        cand = solder_mask.candidate_from_geometry(
            _src([{"solder_mask": "black"}], **{key: True}))
        assert cand["status"] == "unknown", key
    # 非矛盾方向不误伤
    cand = solder_mask.candidate_from_geometry(
        _src([{"solder_mask": "black",
               "is_solder_mask": True}], disabled=False))
    assert cand["status"] == "candidate"


def test_silk_identity_conflict():
    # 身份同时自认丝印与阻焊、靠通用 color 给色：
    # 丝印颜色不能冒充阻焊颜色
    for entry in (
            {"name": "TopSilk", "type": "solder_mask",
             "color": "white"},
            {"name": "TopSolderMask", "type": "silkscreen",
             "color": "white"}):
        cand = solder_mask.candidate_from_geometry(
            _src([entry]))
        assert cand["status"] == "unknown", entry


def test_forged_candidate_unhashable_color_no_crash():
    # color 为 list/dict 曾在 frozenset 查找处 TypeError
    base = {"kind": "solder_mask_candidate",
            "status": "candidate", "candidate_only": True,
            "feeds_coupon": False, "layout_unverified": True,
            "unknown_reasons": [], "source_count": 1}
    for color in (["black"], {"c": "black"}, 123, None):
        finding = solder_mask.candidate_finding(
            dict(base, color=color), "black")
        assert finding["level"] == "unknown", color


def test_dense_fields_budget():
    # 2000 记录×1000 字段曾逐键扫描约 2.4s 给候选；
    # 超字段总预算灰灯不给残缺候选且快速返回
    big = [{"solder_mask": "black",
            **{f"k{i}": i for i in range(999)}}
           for _ in range(2000)]
    start = time.time()
    cand = solder_mask.candidate_from_geometry(_src(big))
    assert time.time() - start < 2
    assert cand["status"] == "unknown"
    assert "too_many_mask_fields" in cand["unknown_reasons"]
    # 正常规模多来源不受影响
    cand = solder_mask.candidate_from_geometry(
        _src([{"solder_mask": "black"}] * 100))
    assert cand["status"] == "candidate"
    assert cand["source_count"] == 100


def test_mcp_combo_coupon_checks_malformed():
    # 组合检查组+券：形态畸形明确 isError 不静默忽略；
    # 合法组合（券+全角检查组+重复去重）仍可用
    def call(args):
        return mcp_server._call_check_board(args, None)

    board = dict(BOARD, layers=2, solder_mask="black")
    ok = call({"board": dict(board), "coupon": "osp",
               "checks": ["erc", "erc", "ＥＲＣ"]})
    assert not ok.get("isError")
    for args in (
            {"board": dict(board), "coupon": "osp",
             "checks": "erc"},
            {"board": dict(board), "coupon": ["osp"],
             "checks": ["erc"]},
            {"board": dict(board), "coupon": "osp",
             "checks": [["erc"]]},
            {"board": dict(board), "coupon": "不存在的券",
             "checks": ["erc"]}):
        assert call(args).get("isError"), args
