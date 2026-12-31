"""v0.88：对抗硬化第十二轮（合成样本，只修真实复现）。

重点 v0.87 quantity、组合检查组+券、性能大输入：
身份状态/领域矛盾冒充、quantity/pieces 与金额/已用
别名冲突藏假绿、ATTR 超长数组绕预算。
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import coupons
import couponguard
import mcp_server
import quantity

BOARD = {"name": "t", "width_mm": 100, "height_mm": 62,
         "layers": 2, "solder_mask": "green",
         "surface_finish": "OSP", "board_thickness_mm": 1.6,
         "eda_native": True,
         "quantity": 5, "is_panel": False,
         "components": [{"name": "R1", "package": "0402"}]}
JIEPEI = {"layers": 2, "order_amount_cny": 200,
          "quantity": 5, "board_category": "normal",
          "expiry_date": "2027-12-31",
          "panelization": False, "material": "FR4",
          "coupons_used_this_month": 0,
          "enterprise": False}


def _src(records, **kw):
    data = {"source_complete": True, "records": records}
    data.update(kw)
    return data


def _cand_levels(board):
    return [f["level"] for f in couponguard.check(board)
            if f["rule_id"] == "BRD-QUANTITY-CANDIDATE"]


def test_identity_status_contradiction_unknown():
    # explicit 键旁身份自带 removed/cancelled/template
    # 等状态矛盾曾照常给候选
    for rec in ({"order_quantity": 5, "type": "removed"},
                {"order_quantity": 5, "name": "deleted"},
                {"order_quantity": 5,
                 "name": "cancelled order"},
                {"order_quantity": 5, "type": "template"},
                {"order_quantity": 5, "name": "已取消"},
                {"type": "order", "name": "cancelled",
                 "quantity": 5}):
        cand = quantity.candidate_from_geometry(
            _src([rec]))
        assert cand["status"] == "unknown", rec
    # 正常身份不误伤
    cand = quantity.candidate_from_geometry(_src([
        {"order_quantity": 5, "name": "order quantity"}]))
    assert cand["status"] == "candidate"


def test_identity_domain_contradiction_unknown():
    # 身份自认元件/BOM/库存曾靠 explicit 键冒充下单数量
    for rec in ({"order_quantity": 5, "name": "库存"},
                {"order_quantity": 5, "name": "BOM"},
                {"order_quantity": 5, "type": "component"},
                {"order_quantity": 5, "name": "元件数量"}):
        cand = quantity.candidate_from_geometry(
            _src([rec]))
        assert cand["status"] == "unknown", rec


def test_top_level_identity_contradiction_unknown():
    for kw in ({"name": "NotOrderQuantity"},
               {"type": "cancelled"},
               {"name": "库存"}):
        cand = quantity.candidate_from_geometry(
            _src([{"order_quantity": 5}], **kw))
        assert cand["status"] == "unknown", kw


def test_declared_alias_conflict_grey():
    geo = _src([{"order_quantity": 5}])
    # quantity/pieces 双声明冲突曾静默取 quantity
    board = dict(BOARD, pieces=100, quantity_geometry=geo)
    assert _cand_levels(board) == ["unknown"]
    board = dict(BOARD, pieces="abc",
                 quantity_geometry=geo)
    assert _cand_levels(board) == ["unknown"]
    board = dict(BOARD, quantity=None, pieces=5,
                 quantity_geometry=geo)
    assert _cand_levels(board) == ["unknown"]
    # 双声明一致不误报
    board = dict(BOARD, pieces=5.0, quantity_geometry=geo)
    assert _cand_levels(board) == []


def test_coupon_quantity_alias_conflict_not_green():
    assert coupons.match_coupon(
        BOARD, "osp")["level"] == "green"
    # pieces=100 本超样板限量，曾被 quantity=5 藏住判绿
    for patch in ({"pieces": 100}, {"pieces": "abc"},
                  {"quantity": "abc", "pieces": 5},
                  {"quantity": None, "pieces": 5},
                  {"quantity": True, "pieces": 5}):
        board = dict(BOARD)
        board.update(patch)
        finding = coupons.match_coupon(board, "osp")
        assert finding["level"] == "unknown", patch
    board = dict(BOARD, pieces=5)
    assert coupons.match_coupon(
        board, "osp")["level"] == "green"


def test_coupon_amount_used_alias_conflict():
    assert coupons.match_coupon(
        JIEPEI, "jiepei240")["level"] == "green"
    for patch in ({"pieces": 100},
                  {"board_amount_cny": 999},
                  {"order_amount_cny": "abc",
                   "board_amount_cny": 200},
                  {"jiepei_used_this_month": 2}):
        board = dict(JIEPEI)
        board.update(patch)
        finding = coupons.match_coupon(board, "jiepei240")
        assert finding["level"] == "unknown", patch
    # 元器件券金额别名冲突曾静默取先到大额判绿
    board = {"order_amount_cny": 100,
             "components_amount_cny": 1}
    assert coupons.match_coupon(
        board, "lcsc")["level"] == "unknown"
    board = {"order_amount_cny": 100,
             "components_amount_cny": 100}
    assert coupons.match_coupon(
        board, "lcsc")["level"] == "green"


def test_combo_checks_coupon_alias_and_malformed():
    def call(args):
        return mcp_server.handle_request({
            "jsonrpc": "2.0", "id": 1,
            "method": "tools/call",
            "params": {"name": "check_board",
                       "arguments": args}})

    # 组合检查组+券合法可用，别名冲突券不判绿
    resp = call({"board": dict(BOARD, pieces=100),
                 "coupon": "osp",
                 "checks": ["erc", "pour"]})
    assert not resp["result"].get("isError")
    text = resp["result"]["content"][0]["text"]
    assert "OSP 免费打样券适用（" not in text
    # 形态畸形明确 isError 不静默忽略
    for args in ({"board": BOARD, "coupon": "osp",
                  "checks": "erc"},
                 {"board": BOARD, "coupon": "osp",
                  "checks": [123]},
                 {"board": BOARD, "coupon": 123,
                  "checks": ["erc"]}):
        resp = call(args)
        assert resp["result"].get("isError"), args


def test_attr_oversize_budget_and_perf():
    # 超长 ATTR 数组曾整表拷贝且不计字段预算
    big = ["ATTR"] + [0] * 100_000
    big[7] = "quantity"
    big[8] = 10
    cand = quantity.candidate_from_geometry(
        _src([{"order_quantity": 5}, big]))
    assert cand["status"] == "unknown"
    # 万级正常记录候选不变且快
    start = time.time()
    cand = quantity.candidate_from_geometry(
        _src([{"order_quantity": 5}] * 10_000))
    assert cand["status"] == "candidate"
    assert cand["source_count"] == 10_000
    assert time.time() - start < 5
