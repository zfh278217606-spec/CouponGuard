"""v1.51（dot 00:43）：严格可靠尺寸/输入类型与库严格错误传播。

- 100.0000000004 / 9.9999999996 无 EPS 假绿：BRD-SIZE 与 COUPON-OSP
  一致判红，文案保精度不显示假 100/10；
- JSON 字符串宽 80/120 不再规则绿券灰：BRD-SIZE-ERR 与券一致灰；
- 引用 FOOTPRINT/DEVICE 文档的重复 JSON 键/重复 docType/PAD centerX
  严格解析失败传播到焊盘绑定（unresolved，不给出旧坐标）。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402

HEAD = '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|'


def _parse_json(stdout):
    return json.loads(stdout[stdout.find('{\n  "findings"'):])


def test_eps_boundary_and_precise_display():
    with tempfile.TemporaryDirectory() as td:
        for i, (w_mm, rule_id) in enumerate([
                (100.0000000004, "BRD-SIZE-100"),
                (9.9999999996, "BRD-SIZE-MIN")]):
            p = Path(td) / f"e{i}.epru"
            w_mil = w_mm / 0.0254
            line = ('{"type":"POLY","ticket":2,"id":"o1"}||'
                    + json.dumps({"layerId": 11,
                                  "path": ["R", 0, 0, w_mil, 2000,
                                           0, 0]}) + "|\n")
            p.write_text(HEAD + "\n" + line, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "couponguard.py"), str(p),
                 "--layers", "2", "--solder-mask", "green",
                 "--surface-finish", "OSP", "--board-thickness", "1.6",
                 "--quantity", "5", "--eda-native", "true",
                 "--coupon", "osp", "--json"], capture_output=True,
                text=True, encoding="utf-8", timeout=120)
            d = _parse_json(proc.stdout)
            brd = [f for f in d["findings"] if f["rule_id"] == rule_id]
            osp = [f for f in d["findings"]
                   if f["rule_id"] == "COUPON-OSP"]
            assert brd and brd[0]["level"] == "red", (w_mm, brd)
            assert osp and osp[0]["level"] == "red", (w_mm, osp)
            assert str(w_mm) in brd[0]["detail"], brd
            assert str(w_mm) in osp[0]["detail"], osp
            assert proc.returncode == 1, proc.returncode


def test_string_dimensions_gray_consistent():
    base = {"height_mm": 50, "layers": 2, "solder_mask": "green",
            "surface_finish": "OSP", "board_thickness_mm": 1.6,
            "quantity": 5, "is_panel": False, "eda_native": True}
    with tempfile.TemporaryDirectory() as td:
        for i, w in enumerate(("80", "120")):
            bp = Path(td) / f"s{i}.json"
            bp.write_text(json.dumps(dict(base, width_mm=w)),
                          encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "couponguard.py"), str(bp),
                 "--coupon", "osp", "--json"], capture_output=True,
                text=True, encoding="utf-8", timeout=120)
            d = _parse_json(proc.stdout)
            brd = [f for f in d["findings"]
                   if f["rule_id"] == "BRD-SIZE-ERR"]
            osp = [f for f in d["findings"]
                   if f["rule_id"] == "COUPON-OSP"]
            assert brd and brd[0]["level"] == "unknown", (w, brd)
            assert osp and osp[0]["level"] == "unknown", (w, osp)
            assert not any(f["level"] == "green"
                           for f in d["findings"]
                           if f["rule_id"].startswith("BRD-SIZE")
                           or f["rule_id"] == "COUPON-OSP"), w
            assert proc.returncode != 0, proc.returncode


def _rec(rtype, rid, inner, ticket=1):
    head = {"type": rtype, "ticket": ticket}
    if rid is not None:
        head["id"] = rid
    return json.dumps(head) + "||" + json.dumps(inner) + "|"


def _dh(uuid, doc_type):
    return _rec("DOCHEAD", None, {"uuid": uuid, "docType": doc_type})


def _pad(num, u):
    return {"num": num, "centerX": u, "centerY": 0, "padAngle": 0,
            "defaultPad": {"padType": "RECT", "width": 40,
                           "height": 20},
            "hole": {"holeType": "ROUND", "width": 12, "height": 12},
            "plated": True, "padOffsetX": 0, "padOffsetY": 0,
            "layerId": 12}


def test_library_strict_json_error_propagates_to_binding():
    base = [
        _dh("pcb1", "PCB"),
        _rec("COMPONENT", "c1", {"x": 1000, "y": 0, "angle": 0,
                                 "layerId": 1}),
        _rec("ATTR", "a1", {"parentId": "c1", "key": "Designator",
                            "value": "U1"}),
        _rec("ATTR", "a2", {"parentId": "c1", "key": "Footprint",
                            "value": "fp1"}),
        _rec("ATTR", "a3", {"parentId": "c1", "key": "Device",
                            "value": "dev1"}),
        _rec("PAD_NET", '["PAD_NET","c1","1","p1"]', {"padNet": "LUX"}),
        _dh("fp1", "FOOTPRINT"), _rec("PAD", "p1", _pad("1", 0)),
        _dh("dev1", "DEVICE"),
        _rec("META", "m1", {"attributes": {"Footprint": "fp1"}}),
    ]
    cases = [
        # 独立 DEVICE 文档 META 重复 attributes.Footprint 键
        (base[:-1] + ['{"type":"META","ticket":2,"id":"m2"}||'
                      '{"attributes":{"Footprint":"fp1",'
                      '"Footprint":"fp1"}}|'], "devdup"),
        # FOOTPRINT 文档重复 docType 键
        (base[:6] + ['{"type":"DOCHEAD","ticket":1}||'
                     '{"uuid":"fp1","docType":"FOOTPRINT",'
                     '"docType":"FOOTPRINT"}|'] + base[7:], "fpdup"),
        # 高 ticket PAD 自身 duplicate centerX 键
        (base[:7] + ['{"type":"PAD","ticket":2,"id":"p1"}||'
                     + json.dumps(_pad("1", 0)).replace(
                         '"centerX": 0', '"centerX": 0, "centerX": 0')
                     + '|'] + base[8:], "paddup"),
    ]
    with tempfile.TemporaryDirectory() as td:
        for lines, name in cases:
            p = Path(td) / f"{name}.epcb2"
            p.write_text("\n".join(lines), encoding="utf-8")
            ir = eprj3_parser.parse_project(p)
            pins = ir.get("pins") or []
            assert pins, (name, ir.get("warnings"))
            assert all(x["pad_geometry"] == "unresolved"
                       for x in pins), (name, pins)
            assert any("严格解析失败" in
                       (x.get("pad_geometry_reason") or "")
                       for x in pins), (name, pins)
            assert ir["stats"]["native_pads"] == 0, (name, ir["stats"])
