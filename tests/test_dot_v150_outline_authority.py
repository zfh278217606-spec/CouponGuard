"""v1.50（dot 00:04）：板框坏行按解码后类型归属、严格 META 防误杀、
旧数组板框坏行/ARC 阻断；券评估与 BRD-SIZE 同权威尺寸。

- 合法 JSON 转义外层 type P\\u004fLY 的坏行、layerId 字符串 11 的坏行
  均识别为板框失败灰灯；
- 坏 META 标题含 POLY 不再误阻板框；
- legacy .epcb2 / 旧 array .epru 坏板框行、板框层 ARC 阻断肯定尺寸；
- 精确 100.0004/9.9996 下 BRD-SIZE 与 COUPON-OSP 一致判红。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402

SQUARE = [0, 0, "L", 1000, 0, "L", 1000, 1000, "L", 0, 1000, "L", 0, 0]
HEAD = '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|\n'
GOOD = ('{"type":"POLY","ticket":2,"id":"o1"}||'
        + json.dumps({"layerId": 11, "path": SQUARE}) + '|\n')


def _write(td, name, lines):
    p = Path(td) / name
    p.write_text("\n".join(lines), encoding="utf-8")
    return p


def test_escaped_bad_poly_outline_error_and_meta_not_false_positive():
    with tempfile.TemporaryDirectory() as td:
        bad = '{"type":"P\\u004fLY","ticket":3}||{"layerId":11,"path":[0,0|'
        p = _write(td, "escaped.epru", [HEAD.rstrip(), GOOD.rstrip(), bad])
        ir = eprj3_parser.parse_project(p)
        assert ir["board"]["width_mm"] is None, ir["board"]
        assert any("板框相关 POLY" in w["message"]
                   for w in ir["warnings"]), ir["warnings"]
        # 坏 META 标题含 POLY 不能误阻合法板框
        meta = ('{"type":"META","ticket":3,"id":"m"}||'
                '{"title":"POLY notes","note":"not board"}|')
        p2 = _write(td, "meta.epru", [HEAD.rstrip(), GOOD.rstrip(), meta])
        ir2 = eprj3_parser.parse_project(p2)
        assert abs(ir2["board"]["width_mm"] - 25.4) < 1e-9, ir2["board"]
        assert not any("板框相关 POLY" in w["message"]
                       for w in ir2["warnings"]), ir2["warnings"]


def test_legacy_epcb2_and_array_bad_outline_blocked():
    with tempfile.TemporaryDirectory() as td:
        bad = ('{"type":"POLY","ticket":3,"id":"o2"}||'
               '{"layerId":"11","path":[0,0|')
        p = _write(td, "legacy.epcb2", [HEAD.rstrip(), GOOD.rstrip(), bad])
        doc = eprj3_parser.parse_document(p)
        assert doc.get("outline_parse_error"), doc
        ir = eprj3_parser.parse_project(p)
        assert ir["board"]["width_mm"] is None, ir["board"]
        assert any("板框相关 POLY" in w["message"]
                   for w in ir["warnings"]), ir["warnings"]
        # 旧 array .epru 坏 INTEGER/转义坏 JSON：板框相关坏行阻断
        arr_bad = '{"type":"POLY","layerId":11,"path":[0,0'
        pa = _write(td, "arr.epru", [json.dumps({"type": "DOCHEAD",
                                                 "docType": "PCB"}),
                                     json.dumps(["POLY", "o", 11,
                                                 [[0, 0], [1000, 0],
                                                  [1000, 1000], [0, 1000]]]),
                                     arr_bad])
        ira = eprj3_parser.parse_project(pa)
        assert ira["board"]["width_mm"] is None, ira["board"]
        assert any("板框" in w["message"] and
                   ("解析失败" in w["message"] or "待确认" in w["message"])
                   for w in ira["warnings"]), ira["warnings"]


def test_brd_size_and_osp_coupon_share_authoritative_size():
    with tempfile.TemporaryDirectory() as td:
        for i, (w_mm, rule_id) in enumerate([
                (100.0004, "BRD-SIZE-100"), (9.9996, "BRD-SIZE-MIN")]):
            p = Path(td) / f"b{i}.epru"
            w_mil = w_mm / 0.0254
            line = ('{"type":"POLY","ticket":2,"id":"o1"}||'
                    + json.dumps({"layerId": 11,
                                  "path": ["R", 0, 0, w_mil, 2000,
                                           0, 0]}) + '|\n')
            p.write_text(HEAD + line, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "couponguard.py"), str(p),
                 "--layers", "2", "--solder-mask", "green",
                 "--surface-finish", "OSP", "--board-thickness", "1.6",
                 "--quantity", "5", "--eda-native", "true",
                 "--coupon", "osp", "--json"],
                capture_output=True, text=True, encoding="utf-8",
                timeout=120)
            out = proc.stdout
            d = json.loads(out[out.find('{\n  "findings"'):])
            sizes = {f["rule_id"]: f for f in d["findings"]
                     if f["rule_id"].startswith("BRD-SIZE")}
            coupon = [f for f in d["findings"]
                      if f["rule_id"] == "COUPON-OSP"]
            assert sizes[rule_id]["level"] == "red", (w_mm, sizes)
            assert coupon and coupon[0]["level"] == "red", (w_mm, coupon)
            assert str(w_mm) in sizes[rule_id]["detail"], sizes[rule_id]
