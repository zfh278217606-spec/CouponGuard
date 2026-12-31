"""v1.49（dot 00:01 P1）：精确几何值与外部声明权威拆开。

- 规则只读权威 width_mm/height_mm；外部 JSON 的 width_mm_exact/
  height_mm_exact 不得覆盖/洗绿。
- 解析器内部精确尺寸由 board_to_check_input 以权威 width_mm/height_mm
  透传，不暴露 exact 同名键。
- CLI --width-mm 覆盖输入旧值：ORDER-GEOMETRY-CONFLICT 黄灯，并按外部
  声明真实判红（不再被旧精确尺寸压过判绿）。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402

HEAD = '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|\n'


def _epru(tmp_path, w_mil=3000, h_mil=2000):
    p = tmp_path / "b.epru"
    line = ('{"type":"POLY","ticket":2,"id":"o1"}||'
            + json.dumps({"layerId": 11,
                          "path": ["R", 0, 0, w_mil, h_mil, 0, 0]})
            + "|\n")
    p.write_text(HEAD + line, encoding="utf-8")
    return p


def _findings(stdout):
    i = stdout.find('{\n  "findings"')
    return json.loads(stdout[i:])


def test_parser_exact_internal_and_cli_override():
    with tempfile.TemporaryDirectory() as td:
        p = _epru(Path(td))
        ir = eprj3_parser.parse_project(p)
        bi = eprj3_parser.board_to_check_input(ir)
        assert abs(bi["width_mm"] - 76.2) < 1e-9, bi
        assert abs(bi["height_mm"] - 50.8) < 1e-9, bi
        assert "width_mm_exact" not in bi
        assert "height_mm_exact" not in bi
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(p),
             "--width-mm", "150", "--json"], capture_output=True, text=True,
            encoding="utf-8", timeout=120)
        d = _findings(proc.stdout)
        assert proc.returncode == 1, proc.returncode
        conflict = [f for f in d["findings"]
                    if f["rule_id"] == "ORDER-GEOMETRY-CONFLICT"]
        assert conflict and conflict[0]["level"] == "yellow", conflict
        brd = [f for f in d["findings"]
               if f["rule_id"] == "BRD-SIZE-100"]
        assert brd and brd[0]["level"] == "red", brd
        assert "150" in brd[0]["detail"], brd
        assert not any(f["level"] == "green" and
                       f["rule_id"] == "BRD-SIZE-100"
                       for f in d["findings"])


def test_external_exact_keys_cannot_wash_green():
    base = {"height_mm": 50, "layers": 2, "solder_mask": "green",
            "surface_finish": "OSP", "board_thickness_mm": 1.6,
            "quantity": 5, "is_panel": False, "eda_native": True}
    cases = [
        ({"width_mm": 150, "width_mm_exact": 30}, "BRD-SIZE-100", "150"),
        ({"width_mm": 100.0004, "width_mm_exact": 100},
         "BRD-SIZE-100", "100.0004"),
        ({"width_mm": 9.9996, "width_mm_exact": 10},
         "BRD-SIZE-MIN", "9.9996"),
    ]
    with tempfile.TemporaryDirectory() as td:
        for i, (extra, rule_id, needle) in enumerate(cases):
            bp = Path(td) / f"b{i}.json"
            bp.write_text(json.dumps(dict(base, **extra)),
                          encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "couponguard.py"), str(bp),
                 "--json"], capture_output=True, text=True,
                encoding="utf-8", timeout=120)
            d = _findings(proc.stdout)
            hit = [f for f in d["findings"]
                   if f["rule_id"] == rule_id]
            assert hit and hit[0]["level"] == "red", (extra, hit)
            assert needle in hit[0]["detail"], (extra, hit)
            assert not any(f["level"] == "green" and
                           f["rule_id"] == rule_id
                           for f in d["findings"]), extra


def test_parser_exact_boundary_still_red_via_authoritative_width():
    from test_dot_v146_outline import _rect  # reuse helper
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "b.epru"
        w_mil = 100.0004 / 0.0254
        line = ('{"type":"POLY","ticket":2,"id":"o1"}||'
                + json.dumps({"layerId": 11,
                              "path": _rect(w_mil, 2000)})
                + "|\n")
        p.write_text(HEAD + line, encoding="utf-8")
        ir = eprj3_parser.parse_project(p)
        assert abs(ir["board"]["width_mm"] - 100.0) < 1e-9
        bi = eprj3_parser.board_to_check_input(ir)
        assert abs(bi["width_mm"] - 100.0004) < 1e-9, bi
        assert "width_mm_exact" not in bi
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(p),
             "--json"], capture_output=True, text=True,
            encoding="utf-8", timeout=120)
        d = _findings(proc.stdout)
        brd = [f for f in d["findings"]
               if f["rule_id"] == "BRD-SIZE-100"]
        assert brd and brd[0]["level"] == "red", brd
        assert "100.0004" in brd[0]["detail"], brd
