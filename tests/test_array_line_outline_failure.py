"""An unreadable PCB outline LINE must invalidate the remaining polygon."""
import json
from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import eprj3_parser
import mcp_server


HEAD = ["DOCTYPE", "PCB", "1.8"]
RECT = ["POLY", "r", 0, "", 11, 10,
        [0, 0, "L", 2000, 0, 2000, 1000, 0, 1000, 0, 0], 0]


def _project(tmp_path, *rows):
    path = tmp_path / "board.epro"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("PCB/board.epcb", "".join(json.dumps(r) + "\n" for r in rows))
    return path


def _line(layer, end_x):
    return ["LINE", "l", 0, "", layer, 2000, 0, end_x, 0, 10, 0]


def test_bad_outline_endpoints_block_partial_dimensions_in_either_order(tmp_path):
    for layer in (7, 11):
        for index in range(5, 9):
            for invalid in ("bad", None, False, [], {}):
                line = _line(layer, 2100)
                line[index] = invalid
                for rows, line_no in (((RECT, line), 3), ((line, RECT), 2)):
                    ir = eprj3_parser.parse_project(_project(tmp_path, HEAD, *rows))
                    board = ir["board"]
                    assert board["width_mm"] is board["height_mm"] is None
                    assert board.get("outline") is None
                    assert ir["stats"]["extraction_by_type"]["LINE"] == {
                        "extracted": 0, "total": 1, "rate": 0.0}
                    assert any(w["line"] == line_no and "板框" in w["message"]
                               and "LINE" in w["message"] for w in ir["warnings"])


def test_bad_line_uses_layer_slot_not_width_or_coordinates(tmp_path):
    for layer in (1, 7, 11):
        for row in (
            ["LINE", "l", 0, "", layer, 7, 11, "bad", 11, 7, 0],
            ["LINE", "l", "N", layer, 11, 0, 0, "bad", 7],
            ["LINE", "l", layer, "N", 11, 0, 0, "bad", 7],
            ["LINE", "l", "bad", 0, 2100, 0, 11, layer],
            ["LINE", "l", 2000, "bad", 2100, 0, 11, layer, "N"],
            ["LINE", "l", 2000, 0, "bad", 0, 11, layer],
            ["LINE", "l", "N", 2000, 0, "bad", 0, 11, layer],
            ["LINE", "l", {"layerId": layer, "start": [7, 11], "end": ["bad", 7]}],
        ):
            ir = eprj3_parser.parse_project(_project(tmp_path, HEAD, RECT, row))
            assert ir["board"]["width_mm"] == (50.8 if layer == 1 else None), row


def test_outline_header_survives_truncation_and_nested_coordinate_object(tmp_path):
    nested = {"layer": 1, "start": [0, 0], "end": [10, 10]}
    for row in (_line(11, 2100)[:5], _line(11, 2100)[:9], _line(11, nested)):
        ir = eprj3_parser.parse_project(_project(tmp_path, HEAD, RECT, row))
        assert ir["board"]["width_mm"] is None
        assert ir["stats"]["extraction_by_type"]["LINE"]["extracted"] == 0
        assert not ir["traces"]


def test_broken_footprint_line_does_not_invalidate_pcb(tmp_path):
    path = _project(tmp_path, HEAD, RECT, {"type": "DOCHEAD", "docType": "FOOTPRINT"},
                    _line(11, "bad"))
    ir = eprj3_parser.parse_project(path)
    assert ir["board"]["width_mm"] == 50.8
    assert "LINE" not in ir["stats"]["extraction_by_type"]


def test_mcp_open_and_malformed_outline_give_same_unknown_size_and_osp(tmp_path):
    for layer, x in ((11, 2100), (11, "bad"), (1, "bad")):
        path = _project(tmp_path, HEAD, RECT, _line(layer, x))
        args = dict(path=str(path), coupon="osp", layers=2, solder_mask="green",
                    surface_finish="OSP", board_thickness_mm=1.6, quantity=5,
                    is_panel=False, eda_native=True)
        result = mcp_server.handle_request({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "check_board", "arguments": args}},
            allowed_roots=[tmp_path])["result"]
        assert result["isError"] is False
        payload = json.loads(result["content"][0]["text"])
        levels = {f["rule_id"]: f["level"] for f in payload["findings"]
                  if f["rule_id"].startswith(("BRD-SIZE-", "COUPON-"))}
        if layer == 11:
            assert levels == {"BRD-SIZE-ERR": "unknown", "COUPON-OSP": "unknown"}
        else:
            assert levels == {"BRD-SIZE-100": "green", "BRD-SIZE-MIN": "green",
                              "COUPON-OSP": "green"}
