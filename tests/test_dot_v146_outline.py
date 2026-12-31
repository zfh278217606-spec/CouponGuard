"""v1.46（dot 23:34 板框 authority/精度/有限性/选板失败门）：

- 明确 layer11/BOARD_OUTLINE 的 ARC 或非 POLY 记录不再被忽略；
- R 大偏置相消（x=1e17,w=3937.1mil）精度不足转灰；
- 100.0004 / 9.9996 用未圆整精确尺寸判券阈值，不被 round(3) 误绿；
- 空尾随 L / 重复空 L 拒绝；
- 板框相关坏行（POLY/BOARD_OUTLINE/layerId 11）传播失败，无关 META
  坏行不阻断合法板框；
- 极端 ±1e308 跨度 inf 不写入 BoardIR，严格 JSON 可导出。
"""
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402

HEAD = '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|\n'


def _doc(paths, extra_records=()):
    recs = [{"type": "POLY", "line_no": 1,
             "inner": {"layerId": 11, "path": p}} for p in paths]
    recs.extend(extra_records)
    return {"kind": "pcb", "path": "p", "format": "epru2-log",
            "_records": recs}


def _rect(w_mil, h_mil=2000, x=0, y=0):
    return ["R", x, y, w_mil, h_mil, 0, 0]


def test_explicit_arc_nonpoly_and_empty_l():
    good = _rect(2000, 1000)
    arc = {"type": "ARC", "line_no": 3,
           "inner": {"layerId": 11, "path": [0, 0, "ARC", 10, 100, 0]}}
    for recs in ([{"type": "POLY", "line_no": 1,
                   "inner": {"layerId": 11, "path": good}}, arc],
                 [arc, {"type": "POLY", "line_no": 1,
                        "inner": {"layerId": 11, "path": good}}]):
        w = []
        d = {"kind": "pcb", "path": "p", "format": "epru2-log",
             "_records": recs}
        assert eprj3_parser._extract_outline([d], w) is None
        assert any("ARC" in x["message"] for x in w), w
    # 非 POLY（LINE）在明确板框层也不能静默忽略
    line = {"type": "LINE", "line_no": 4,
            "inner": {"layerId": 11, "path": [0, 0, 1000, 0]}}
    assert eprj3_parser._extract_outline([_doc([good], [line])], []) is None
    # 空尾随 L / 重复空 L：拒绝
    for p in ([0, 0, "L", 1000, 0, 1000, 1000, 0, 1000, 0, 0, "L"],
              [0, 0, "L", 1000, 0, "L", "L", 1000, 1000, 0, 0]):
        assert eprj3_parser._path_points(p) is None, p
    ok = _doc([[0, 0, "L", 1000, 0, 1000, 1000, 0, 1000, 0, 0]])
    assert eprj3_parser._extract_outline([ok], [])["width_mm"] == 25.4


def test_rect_offset_precision_and_finite():
    # x=1e17,w=3937.1mil：x+w 丢有效位，不能算出 99.974mm 假绿
    assert eprj3_parser._extract_outline(
        [_doc([_rect(3937.1, 2000, x=1e17)])], []) is None
    # 正常大偏置但能保持精度（小整数）仍可用
    o = eprj3_parser._extract_outline([_doc([_rect(2000, 1000, x=1000)])], [])
    assert o and abs(o["width_mm"] - 50.8) < 1e-9
    # ±1e308 跨度 inf：灰且 BoardIR 可严格 JSON 序列化（无 Infinity）
    pts = [[1e308, 1e308], [-1e308, 1e308], [-1e308, -1e308],
           [1e308, -1e308]]
    assert eprj3_parser._extract_outline([_doc([pts])], []) is None
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "extreme.epru"
        line = ('{"type":"POLY","ticket":2,"id":"o1"}||'
                '{"layerId":11,"path":[[1e308,1e308],[-1e308,1e308],'
                '[-1e308,-1e308],[1e308,-1e308]]}|\n')
        p.write_text(HEAD + line, encoding="utf-8")
        ir = eprj3_parser.parse_project(p)
        assert ir["board"]["width_mm"] is None
        assert ir["board"]["outline"] is None
        json.dumps(ir, allow_nan=False)  # 不出现非标准 Infinity


def test_exact_dimensions_threshold_and_parse_error_propagation():
    # 100.0004mm 不能被 round(3) 成 100.0 判绿；9.9996 不能被圆成 10.0
    cases = [(100.0004, "BRD-SIZE-100"), (9.9996, "BRD-SIZE-MIN")]
    with tempfile.TemporaryDirectory() as td:
        for mm, rule_id in cases:
            p = Path(td) / f"b{mm}.epru"
            w_mil = mm / 0.0254
            line = ('{"type":"POLY","ticket":2,"id":"o1"}||'
                    + json.dumps({"layerId": 11, "path": _rect(w_mil, 2000)})
                    + "|\n")
            p.write_text(HEAD + line, encoding="utf-8")
            ir = eprj3_parser.parse_project(p)
            assert abs(ir["board"]["width_mm_exact"] - mm) < 1e-9, ir["board"]
            proc = subprocess.run(
                [sys.executable, str(ROOT / "couponguard.py"), str(p),
                 "--json"], capture_output=True, text=True,
                encoding="utf-8", timeout=120)
            j = proc.stdout.find('{\n  "findings"')
            pl = json.loads(proc.stdout[j:])
            hit = [x for x in pl["findings"] if x["rule_id"] == rule_id]
            assert hit and hit[0]["level"] == "red", (mm, hit)
            other = "BRD-SIZE-MIN" if rule_id == "BRD-SIZE-100" \
                else "BRD-SIZE-100"
            assert not any(x["level"] == "red" and
                           x["rule_id"] == other for x in pl["findings"]), mm

        # 板框相关坏行（POLY 内 JSON 语法坏）必须传播失败，正反序一致
        good_line = ('{"type":"POLY","ticket":2,"id":"o1"}||'
                     '{"layerId":11,"path":["R",0,0,2000,1000,0,0]}|\n')
        bad_poly = ('{"type":"POLY","ticket":3,"id":"bad"}||'
                    '{"layerId":11,"path":[[0,0],[1000,0],[1000,1000],[0,1000]]|'
                    '\n')
        bad_meta = '{"type":"META","ticket":4,"id":"m"}||{"title": bad}|\n'
        for name, lines in (("order1_good_first", [good_line, bad_poly]),
                            ("order2_bad_first", [bad_poly, good_line]),
                            ("bad_meta_only", [good_line, bad_meta])):
            ep = Path(td) / (name + ".epru")
            ep.write_text(HEAD + "".join(lines), encoding="utf-8")
            ir = eprj3_parser.parse_project(ep)
            if name.startswith("order"):
                assert ir["board"]["width_mm"] is None, (name, ir["board"])
            else:
                # 无关 META 坏行不一刀切阻断板框
                assert abs(ir["board"]["width_mm"] - 50.8) < 1e-9, ir["board"]
