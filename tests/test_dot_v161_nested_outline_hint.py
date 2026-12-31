"""v1.61（dot 01:04）：嵌套元数据 type POLY/layerId11 不误灰板框。

- 坏 TEXT/SECTION 行内嵌套 meta.type=POLY 或 meta.layerId=11 不触发
  outline_parse_error，合法 POLY 板框仍提取；
- 顶层 POLY 坏行（log head 或纯 JSON 顶层 type）仍阻断板框灰灯。
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402

HEAD = '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|'
SQ = ('{"type":"POLY","ticket":2,"id":"o1"}||'
      + json.dumps({"layerId": 11,
                    "path": ["R", 0, 0, 1000, 1000, 0, 0]}) + "|")


def _parse(td, name, lines):
    p = Path(td) / name
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return eprj3_parser.parse_project(p)


def test_nested_metadata_poly_not_outline_error():
    with tempfile.TemporaryDirectory() as td:
        bad = ('{"type":"TEXT","ticket":2,"id":"t1"}||'
               '{"meta":{"type":"POLY","layerId":11},'
               '"text":"POLY","x":|')
        ir = _parse(td, "nested.epru", [HEAD, SQ, bad])
        assert abs(ir["board"]["width_mm"] - 25.4) < 1e-6, ir["board"]
        assert not any("板框相关 POLY" in w["message"]
                       for w in ir["warnings"]), ir["warnings"]
        bad2 = ('{"type":"TEXT","meta":{"type":"POLY",'
                '"layerId":11},"x":|')
        ir2 = _parse(td, "nested_pure.epru", [HEAD, SQ, bad2])
        assert abs(ir2["board"]["width_mm"] - 25.4) < 1e-6, ir2["board"]


def test_top_level_poly_bad_lines_still_block_outline():
    with tempfile.TemporaryDirectory() as td:
        bad_log = ('{"type":"POLY","ticket":2,"id":"bad"}||'
                   '{"layerId":11,"path":[[0,0],[1000,0|')
        ir = _parse(td, "badlog.epru", [HEAD, SQ, bad_log])
        assert ir["board"]["width_mm"] is None, ir["board"]
        bad_json = '{"type":"POLY","layerId":11,"path":[[0,0],[1000,0|'
        ir2 = _parse(td, "badjson.epru", [HEAD, SQ, bad_json])
        assert ir2["board"]["width_mm"] is None, ir2["board"]
