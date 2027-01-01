"""Unconfirmed physical-layer records must not supply order parameters."""
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import couponguard
import coupons
import mcp_server
import order_params


BOARD = dict(width_mm=50, height_mm=50, solder_mask="green", surface_finish="OSP",
             quantity=5, is_panel=False, eda_native=True, board_thickness_mm=1.6,
             via_in_pad=False, components=[{"name": "R1", "package": "0402"}])


def _ir(count):
    return {"board": {"layers": None, "layers_candidate": {
        "layer_phys_copper_count": count, "physical_stack_confirmed": False}}}


def _only(rows, rule):
    row, = [r for r in rows if r["rule_id"] == rule]
    return row


def test_candidate_never_decides_layer_dependent_rules_or_coupon():
    for count in (1, 2, 4, 6, 8, 32):
        board, prov, order = order_params.resolve_order_params(BOARD, ir=_ir(count))
        assert board["layers"] is prov["layers"]["value"] is None
        assert _only(order, "ORDER-PARAMS")["level"] == "unknown"
        rows = couponguard.check(board)
        for rule in ("PCB-LAYERS-6", "PCB-BLK-2L", "PCB-THICK-FREE"):
            row = _only(rows, rule)
            assert row["level"] == row["coupon_impact"] == "unknown"
        assert coupons.match_coupon(board, "osp")["level"] == "unknown"
        assert coupons.match_coupon(dict(board, quantity=6), "osp")["level"] == "red"


def test_declared_layers_and_conflicts_survive_project_hint(tmp_path):
    path = tmp_path / "order.toml"
    path.write_text("[order]\nlayers = 8\n", encoding="utf-8")
    cfg = order_params.load_order_config(path)
    for overrides, expected, source in (
            ({}, 4, "输入文件"), ({"config": cfg}, 8, "下单配置"),
            ({"config": cfg, "cli": {"layers": 2}}, 2, "CLI")):
        board, prov, order = order_params.resolve_order_params(
            dict(BOARD, layers=4), ir=_ir(2), **overrides)
        assert board["layers"] == prov["layers"]["value"] == expected
        assert prov["layers"]["source"].startswith(source)
        assert any(r["rule_id"] == "ORDER-LAYERS-CONFLICT" for r in order) == (expected != 2)
        level = "red" if expected == 8 else "green"
        assert _only(couponguard.check(board), "PCB-LAYERS-6")["level"] == level
        assert coupons.match_coupon(board, "osp")["level"] == level


def test_mcp_does_not_merge_two_pcb_stacks_into_an_order(tmp_path):
    def line(kind, key, fields):
        return json.dumps(dict(type=kind, id=key, ticket=1)) + "||" + json.dumps(fields) + "|\n"

    def pcb(name, codes):
        return line("DOCHEAD", name, dict(docType="PCB", uuid=name)) + "".join(
            line("LAYER_PHYS", json.dumps(["LAYER_PHYS", code]),
                 dict(thickness=1, zIndex=i)) for i, code in enumerate(codes))

    path = tmp_path / "mixed.epro2"
    a, b = pcb("a", [1, 2]), pcb("b", [1, 15, 16, 2])
    for content in (a + b, b + a):
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("mixed.epru", content)
        for args, expected, level in (({}, None, "unknown"), ({"layers": 4}, 4, "green"),
                                      ({"order_params": {"layers": 8}}, 8, "red")):
            response = mcp_server.handle_request({
                "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "check_board", "arguments": dict(args, path=str(path))}},
                allowed_roots=[tmp_path])["result"]
            assert response["isError"] is False
            payload = json.loads(response["content"][0]["text"])
            entry = payload["order_params"]["layers"]
            assert entry["value"] == expected
            assert _only(payload["findings"], "PCB-LAYERS-6")["level"] == level
            if expected is None:
                assert "LAYER_PHYS" in entry["source"] and "未采用" in entry["source"]
                assert payload["cost_breakdown"]["free_possible"] is None
