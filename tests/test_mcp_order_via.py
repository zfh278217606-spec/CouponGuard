"""v0.15：MCP check_board 接下单参数与盘中孔几何。

口径与 CLI v0.13 一致：MCP 参数 > 输入文件字段/工程推断，
缺失灰灯不猜默认值，溯源进结果 order_params 与 ORDER-PARAMS
finding；显式参数枚举/取值非法 isError（board 内未知值仍灰灯，
向后兼容）；pads/vias 几何自动判定盘中孔。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import mcp_server  # noqa: E402

BOARD = {"width_mm": 50, "height_mm": 50,
         "components": [{"designator": "R1", "package": "R0805"}]}
FULL = {"solder_mask": "green", "surface_finish": "OSP",
        "layers": 2, "board_thickness_mm": 1.6}


def _call(args):
    resp = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board", "arguments": args}})
    result = resp["result"]
    if result["isError"]:
        return True, result["content"][0]["text"]
    return False, json.loads(result["content"][0]["text"])


def _by_rule(payload, rule_id):
    return [f for f in payload["findings"] if f["rule_id"] == rule_id]


def test_mcp_missing_order_params_grey_not_default():
    err, payload = _call({"board": dict(BOARD)})
    assert not err
    order = _by_rule(payload, "ORDER-PARAMS")
    assert order and order[0]["level"] == "unknown"
    assert payload["has_unknown"] is True
    for field in FULL:
        assert payload["order_params"][field]["value"] is None
        assert "缺失" in payload["order_params"][field]["source"]


def test_mcp_top_level_order_params_and_provenance():
    err, payload = _call({"board": dict(BOARD), **FULL})
    assert not err
    assert _by_rule(payload, "ORDER-PARAMS")[0]["level"] == "green"
    for field, value in FULL.items():
        entry = payload["order_params"][field]
        assert entry["value"] == value
        assert entry["source"] == "MCP check_board 参数"
    # 溯源也进 finding 与报告文本
    assert _by_rule(payload, "ORDER-PARAMS")[0]["provenance"] == \
        payload["order_params"]
    assert "下单参数溯源" in payload["report"]


def test_mcp_nested_order_params_normalized():
    err, payload = _call({"board": dict(BOARD), "order_params": {
        "solder_mask": "Black", "surface_finish": "osp",
        "layers": 2, "board_thickness_mm": 1.6}})
    assert not err
    assert payload["order_params"]["solder_mask"]["value"] == "black"
    assert payload["order_params"]["surface_finish"]["value"] == "OSP"
    assert _by_rule(payload, "PCB-BLK-2L")[0]["level"] == "green"


def test_mcp_order_params_override_board_fields():
    board = dict(BOARD, solder_mask="black", layers=4,
                 surface_finish="ENIG", board_thickness_mm=1.6)
    err, payload = _call({"board": board, "solder_mask": "green",
                          "layers": 2})
    assert not err
    assert _by_rule(payload, "PCB-BLK-2L")[0]["level"] == "green"
    # 未被 MCP 覆盖的字段溯源为输入文件
    assert payload["order_params"]["surface_finish"]["source"] == "输入文件"
    assert payload["order_params"]["layers"]["source"] == \
        "MCP check_board 参数"


def test_mcp_illegal_enums_are_tool_errors():
    for args in ({"solder_mask": "pink"}, {"surface_finish": "镀金"},
                 {"order_params": {"solder_mask": 123}},
                 {"order_params": {"surface_finish": ""}}):
        err, text = _call({"board": dict(BOARD), **args})
        assert err and "枚举非法" in text, args


def test_mcp_illegal_layers_thickness_are_tool_errors():
    for args in ({"layers": 2.9}, {"layers": 0}, {"layers": True},
                 {"board_thickness_mm": -1},
                 {"board_thickness_mm": "1.6"}):
        err, text = _call({"board": dict(BOARD), **args})
        assert err and "下单参数错误" in text, args


def test_mcp_conflicting_and_unknown_keys_are_tool_errors():
    err, text = _call({"board": dict(BOARD), "layers": 2,
                       "order_params": {"layers": 4}})
    assert err and "冲突" in text
    err, text = _call({"board": dict(BOARD),
                       "order_params": {"soldermask": "green"}})
    assert err and "未知键" in text
    err, text = _call({"board": dict(BOARD), "order_params": "green"})
    assert err and "必须是对象" in text
    # 两处同值不冲突
    err, _ = _call({"board": dict(BOARD, **FULL), "layers": 2,
                    "order_params": {"layers": 2}})
    assert not err


def test_mcp_board_unknown_color_still_grey_backward_compat():
    # board dict 内的未知值不升级为 isError，保持 v0.9 灰灯语义
    board = dict(BOARD, solder_mask="pink", surface_finish="OSP",
                 layers=2, board_thickness_mm=1.6)
    err, payload = _call({"board": board})
    assert not err
    assert _by_rule(payload, "PCB-BLK-2L")[0]["level"] == "unknown"


def test_mcp_via_in_pad_geometry_red():
    board = dict(BOARD,
                 pads=[{"x_mm": 10, "y_mm": 10, "radius_mm": 0.5,
                        "name": "P1"}],
                 vias=[{"x_mm": 10, "y_mm": 10,
                        "hole_radius_mm": 0.15, "name": "V1"}])
    err, payload = _call({"board": board, **FULL})
    assert not err and payload["has_red"] is True
    via = _by_rule(payload, "PCB-VIA-IN-PAD")
    assert via and via[0]["level"] == "red"
    assert via[0]["via_in_pad_count"] == 1
    # 填孔状态未知附加灰灯
    assert _by_rule(payload, "PCB-VIA-IN-PAD-FILL")[0]["level"] == \
        "unknown"


def test_mcp_via_geometry_green_and_partial_yellow():
    board = dict(BOARD,
                 pads=[{"x_mm": 10, "y_mm": 10, "radius_mm": 0.5}],
                 vias=[{"x_mm": 20, "y_mm": 20,
                        "hole_radius_mm": 0.15}])
    err, payload = _call({"board": board, **FULL})
    assert not err
    assert _by_rule(payload, "PCB-VIA-IN-PAD")[0]["level"] == "green"
    board["vias"] = [{"x_mm": 10.6, "y_mm": 10,
                      "hole_radius_mm": 0.15}]
    err, payload = _call({"board": board, **FULL})
    assert not err
    assert _by_rule(payload, "PCB-VIA-PAD-OVERLAP")[0]["level"] == \
        "yellow"


def test_mcp_no_geometry_keeps_placeholder_semantics():
    err, payload = _call({"board": dict(BOARD), **FULL})
    assert not err
    # 无 pads/vias 且省略 via_in_pad 键：保持原约定（省略=无盘中孔，
    # 不产生条目）；显式 null 仍是「无法确认」灰灯，不假绿
    assert _by_rule(payload, "PCB-VIA-IN-PAD") == []
    err, payload = _call({"board": dict(BOARD, via_in_pad=None), **FULL})
    assert not err
    via = _by_rule(payload, "PCB-VIA-IN-PAD")
    assert via and via[0]["level"] == "unknown"


def test_mcp_tools_list_schema_has_order_params():
    resp = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list",
         "params": {}})
    tool = resp["result"]["tools"][0]
    props = tool["inputSchema"]["properties"]
    for field in FULL:
        assert field in props
    assert "black" in props["solder_mask"]["enum"]
    assert "ENIG" in props["surface_finish"]["enum"]
    nested = props["order_params"]
    assert nested["additionalProperties"] is False
    assert set(FULL) <= set(nested["properties"])
    assert {"quantity", "is_panel", "prior_month_paid_cny",
            "prior_month_shipped", "eda_native"} <= \
        set(nested["properties"])
