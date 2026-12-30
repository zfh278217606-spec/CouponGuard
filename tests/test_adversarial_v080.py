"""v0.80 对抗硬化第八轮回归（合成探针实证后修复）。

1. 铜层候选荒谬厚度：1e14 / 亚微米下溢 1e-320 曾
   照常给候选；超大整数厚度/状态曾在 isfinite 处
   OverflowError 只剩 candidate_module_error。现设宽界
   灰灯、超大整数具体原因灰灯不崩。
2. 否定式材料：not copper / copper-free / 无铜 曾因
   含 copper/铜 子串被放行给候选。现恒 unknown。
3. 矛盾语义键静默忽略：条目 disabled=True /
   visible=False / is_copper=False、顶层 template/
   incomplete=True 曾照常给候选。现恒 unknown；
   Inner0 曾映射 14 当非铜层忽略，现畸形灰灯；
   逻辑层自带 thickness=0 曾不查，现灰灯。
4. 券到期日覆盖洗绿：CLI/MCP --coupon-expiry 曾覆盖
   板内已过期 coupon_expiry_date 报绿。现合并保留
   双字段冲突灰灯；超大整数到期日直调曾崩溃、
   超长字符串撑爆 detail，现安全灰灯。
5. MCP 组合参数假值静默忽略：mode=""/0/False 曾默认
   smt_econ、checks=""/0/False 曾当没传检查组、
   path=123/board="garbage" 并传曾被吞、
   bill="garbage" 曾当 True。现明确 isError。
6. 性能设界：单条层记录塞 20 万键曾逐键扫描给
   候选，现超 1000 键灰灯不扫描。
"""
import json
import time

import coupons
import layer_count as lc
import mcp_server

BOARD = {"width_mm": 100, "height_mm": 100, "layers": 2,
         "solder_mask": "green", "surface_finish": "OSP",
         "quantity": 5, "eda_native": True}


def _stack(codes=(1, 2)):
    records = []
    for code in codes:
        records.append({"type": "LAYER", "code": code,
                        "enabled": True})
        records.append({"type": "LAYER_PHYS", "code": code,
                        "thickness": 0.035,
                        "material": "COPPER"})
    return {"stack_complete": True, "layers": records}


def test_absurd_thickness_and_huge_ints_grey():
    for thick in (1e14, 1e308, 1e-320, 5e-324, 10 ** 5000):
        data = _stack()
        data["layers"][1]["thickness"] = thick
        data["layers"][3]["thickness"] = thick
        cand = lc.candidate_from_geometry(data)
        assert cand["status"] == "unknown", thick
        assert "malformed_thickness" in \
            cand["unknown_reasons"], thick
    # 合理量级不误伤（单位未定版，mm/mil/um/oz 都在界内）
    for thick in (0.035, 1, 1.37, 35):
        data = _stack()
        data["layers"][1]["thickness"] = thick
        data["layers"][3]["thickness"] = thick
        assert lc.candidate_from_geometry(
            data)["status"] == "candidate", thick
    # 超大整数状态不崩、具体原因灰灯
    data = _stack()
    data["layers"][0]["status"] = 10 ** 5000
    cand = lc.candidate_from_geometry(data)
    assert cand["status"] == "unknown"
    assert "candidate_module_error" not in \
        cand["unknown_reasons"]
    cand = lc.candidate_from_geometry(
        {"stack_complete": True, "layers": [
            ["LAYER", 1, "TOP", "Top Layer", 10 ** 5000],
            ["LAYER", 2, "BOTTOM", "Bottom Layer", 3],
            ["LAYER_PHYS", 1, "", 0, 0, 0, 0],
            ["LAYER_PHYS", 2, "", 0, 0, 0, 0]]})
    assert cand["status"] == "unknown"
    assert "candidate_module_error" not in \
        cand["unknown_reasons"]


def test_negated_material_not_candidate():
    for material in ("not copper", "copper-free", "no copper",
                     "non-copper", "copperless", "无铜",
                     "非铜", "COPPER (removed)", "copper?"):
        data = _stack()
        data["layers"][1]["material"] = material
        data["layers"][3]["material"] = material
        cand = lc.candidate_from_geometry(data)
        assert cand["status"] == "unknown", material
    for material in ("COPPER", "铜箔", "Outer layer 1oz"):
        data = _stack()
        data["layers"][1]["material"] = material
        data["layers"][3]["material"] = material
        assert lc.candidate_from_geometry(
            data)["status"] == "candidate", material


def test_contradictory_keys_not_ignored():
    for key, val in (("disabled", True), ("hidden", True),
                     ("visible", False), ("present", False),
                     ("exists", False), ("is_copper", False),
                     ("copper", False), ("removed", True),
                     ("deleted", True), ("active", False),
                     ("disabled", "maybe")):
        data = _stack()
        data["layers"][0][key] = val
        cand = lc.candidate_from_geometry(data)
        assert cand["status"] == "unknown", (key, val)
    # 非矛盾方向不误伤
    data = _stack()
    data["layers"][0].update(disabled=False, visible=True,
                             is_copper=True)
    assert lc.candidate_from_geometry(
        data)["status"] == "candidate"
    for key in ("template", "incomplete", "partial"):
        data = _stack()
        data[key] = True
        assert lc.candidate_from_geometry(
            data)["status"] == "unknown", key
    # Inner0 不是内层，不静默当非铜层
    data = _stack()
    data["layers"].append({"type": "LAYER", "code": "Inner0",
                           "enabled": True})
    assert lc.candidate_from_geometry(
        data)["status"] == "unknown"
    # 逻辑层自带零厚度与物理层矛盾
    data = _stack()
    data["layers"][0]["thickness"] = 0
    assert lc.candidate_from_geometry(
        data)["status"] == "unknown"


def test_expiry_merge_not_overwrite_expired():
    # 板内已过期 + 外部未来日期：冲突灰灯，不洗绿
    board = dict(BOARD, coupon_expiry_date="2020-01-01")
    result = mcp_server._call_check_board(
        {"board": board, "coupon": "osp",
         "coupon_expiry": "2099-01-01"}, None)
    assert not result.get("isError")
    payload = json.loads(result["content"][0]["text"])
    coupon = [f for f in payload["findings"]
              if f["rule_id"] == "COUPON-OSP"]
    assert coupon and coupon[0]["level"] == "unknown", coupon
    # 一致/无板内值正常生效（过期仍红）
    merged = coupons.merge_expiry(board, "2020-01-01")
    assert merged["coupon_expiry_date"] == "2020-01-01"
    assert "expiry_date" not in merged
    merged = coupons.merge_expiry({}, "2099-01-01")
    assert merged == {"coupon_expiry_date": "2099-01-01"}
    finding = coupons.match_coupon(
        coupons.merge_expiry(board, "2099-01-01"),
        "osp", findings=[])
    assert finding["level"] == "unknown"


def test_expiry_huge_values_safe_grey():
    for patch in ({"expiry_date": 10 ** 5000,
                   "coupon_expiry_date": "2099-01-01"},
                  {"expiry_date": "9" * 100000},
                  {"coupon_expiry_date": 10 ** 5000}):
        finding = coupons.match_coupon(
            dict(BOARD, **patch), "osp", findings=[])
        assert finding["level"] == "unknown", patch.keys()
        assert len(finding["detail"]) < 300


def test_mcp_falsy_garbage_params_not_ignored():
    for args in ({"board": BOARD, "mode": ""},
                 {"board": BOARD, "mode": 0},
                 {"board": BOARD, "mode": False},
                 {"board": BOARD, "checks": ""},
                 {"board": BOARD, "checks": 0},
                 {"board": BOARD, "checks": False},
                 {"board": BOARD, "path": 123},
                 {"board": "garbage",
                  "path": "/nonexistent/x.json"},
                 {"board": BOARD, "bill": "garbage"}):
        result = mcp_server._call_check_board(args, None)
        assert result.get("isError"), args
    # 合法组合不误伤：全角 mode/checks + bill 布尔
    result = mcp_server._call_check_board(
        {"board": BOARD, "mode": "ｐｃｂ＿ｏｎｌｙ",
         "checks": ["ｅｒｃ"], "bill": True}, None)
    assert not result.get("isError")


def test_huge_entry_keys_capped():
    data = _stack()
    data["layers"][0].update(
        {f"k{i}": i for i in range(200000)})
    start = time.time()
    cand = lc.candidate_from_geometry(data)
    assert time.time() - start < 1.0
    assert cand["status"] == "unknown"
    assert "too_many_layer_fields" in cand["unknown_reasons"]
    # 万级重复记录仍快且候选不变
    data = _stack()
    data["layers"] = data["layers"] * 2500
    start = time.time()
    cand = lc.candidate_from_geometry(data)
    assert time.time() - start < 2.0
    assert cand["status"] == "candidate"
    assert cand["copper_layer_count"] == 2
