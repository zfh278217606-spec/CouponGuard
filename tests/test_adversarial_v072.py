"""v0.72 对抗硬化第四轮（COMPONENT/FOOTPRINT/性能/组合组）。

只修真实复现的问题（合成探针实证，非真实工程证据）：
1. 焊盘号 "1" 与 " 1 " 不判重复、封装名大小写重名双双
   extracted、组件 id 1.0 与 1 漏查重、封装 id 带空白
   join 不上
2. 超大整数（10**5000）焊盘号/位号 str() 触发 4300 位
   转换上限崩溃；5000 位数字字符串层值 int() 崩溃
3. 坐标/角度 1e308 判 extracted（浮点无上限）
4. power nets[].pins 为整数计数时 TypeError 崩溃
5. trace 全垃圾条目三子规则假绿
6. CLI/MCP 重复检查组整组 findings 重复；MCP 大小写
   与 CLI 口径不一致
7. 性能：ERC 差分命名 20000 网络二次方（3.5s）；铺铜
   千块同形×万锚点逐块判定超时（>300s）；大多边形
   栅格逐格扫边、万锚点逐点扫边
"""
import json
import math
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import eprj3_parser
import erc
import mcp_server
import pour
import power
import trace

_ROOT = Path(__file__).resolve().parent.parent
_BASE = {"layers": 2, "width_mm": 50, "height_mm": 50,
         "quantity": 5, "solder_mask": "green",
         "surface_finish": "OSP", "via_in_pad": False,
         "eda_native": True}


def _line(rtype, rid, body):
    return json.dumps({"type": rtype, "id": rid, "ticket": 1}) \
        + "||" + json.dumps(body) + "|"


def _attr(rid, parent, key, value):
    return _line("ATTR", rid, {"parentId": parent, "key": key,
                               "value": value})


def _write(tmp_path, lines, name="v072.epcb2"):
    path = tmp_path / name
    path.write_text("\n".join(lines), encoding="utf-8")
    return eprj3_parser.parse_project(path)


def _pcb_head():
    return _line("DOCHEAD", "head-pcb",
                 {"docType": "PCB", "uuid": "pcb-1"})


def _comp(cid="c1", des="U1", fp="fp1", **body):
    base = {"x": 1000, "y": 2000, "angle": 90, "layerId": 1}
    base.update(body)
    return [_line("COMPONENT", cid, base),
            _attr(f"{cid}-des", cid, "Designator", des),
            _attr(f"{cid}-fp", cid, "Footprint", fp)]


def _fp_segment(uuid="fp1", name="QFN-32", pads=("1", "2")):
    lines = [_line("DOCHEAD", f"head-{uuid}",
                   {"docType": "FOOTPRINT", "uuid": uuid}),
             _line("META", f"meta-{uuid}",
                   {"title": name,
                    "attributes": {"Name": name}})]
    for i, num in enumerate(pads):
        lines.append(_line("PAD", f"{uuid}-pad{i}",
                           {"num": num}))
    return lines


def test_pad_number_whitespace_duplicate_unknown(tmp_path):
    ir = _write(tmp_path, [_pcb_head()] + _comp()
                + _fp_segment(pads=("1", " 1 ")))
    fp = ir["footprints"][0]
    assert fp["status"] == "unknown"
    assert "duplicate_pad_number" in fp["unknown_reasons"]
    assert ir["components"][0]["footprint_join_status"] == \
        "unknown"


def test_huge_int_fields_no_crash_unknown(tmp_path):
    huge = "9" * 5000
    lines = [_pcb_head(),
             _line("COMPONENT", "c1",
                   {"x": 0, "y": 0, "angle": 0, "layerId": 1}),
             '{"type":"ATTR","id":"a1","ticket":1}||'
             '{"parentId":"c1","key":"Designator","value":'
             + huge + "}|",
             _attr("a2", "c1", "Footprint", "fp1"),
             _line("DOCHEAD", "head-fp",
                   {"docType": "FOOTPRINT", "uuid": "fp1"}),
             _line("META", "m1", {"title": "QFN",
                                  "attributes": {"Name": "QFN"}}),
             '{"type":"PAD","id":"p1","ticket":1}||'
             '{"num":' + huge + "}|"]
    ir = _write(tmp_path, lines)  # 不崩
    comp = ir["components"][0]
    assert comp["component_fields_status"] == "unknown"
    assert ir["footprints"][0]["status"] == "unknown"
    assert ir["warnings"]  # 坏行灰灯留痕
    # 直接入口同样不崩
    assert eprj3_parser._pad_number_str(10 ** 5000) is None
    value, state = eprj3_parser._cf_field(
        [{"designator": 10 ** 5000}], ("designator",), "text")
    assert value is None and state == "malformed"


def test_huge_digit_string_layer_malformed(tmp_path):
    ir = _write(tmp_path, [_pcb_head()] + _comp(
        layerId="9" * 5000))
    comp = ir["components"][0]
    assert comp["component_fields_status"] == "unknown"
    assert "malformed_layer" in comp["component_unknown_reasons"]


def test_absurd_float_geometry_unknown(tmp_path):
    ir = _write(tmp_path, [_pcb_head()] + _comp(x=1e308, y=1e308))
    comp = ir["components"][0]
    assert comp["component_fields_status"] == "unknown"
    assert "malformed_x" in comp["component_unknown_reasons"]
    ir = _write(tmp_path, [_pcb_head()] + _comp(angle=1e308),
                name="v072b.epcb2")
    comp = ir["components"][0]
    assert comp["component_fields_status"] == "unknown"
    assert "malformed_angle" in comp["component_unknown_reasons"]


def test_component_float_id_duplicate_unknown(tmp_path):
    lines = [_pcb_head()] + _comp(cid=1, des="U1") \
        + _comp(cid=1.0, des="U2")
    ir = _write(tmp_path, lines)
    assert len(ir["components"]) == 2
    for comp in ir["components"]:
        assert comp["component_fields_status"] == "unknown"
        assert "duplicate_component_id" in \
            comp["component_unknown_reasons"]


def test_footprint_id_whitespace_joins(tmp_path):
    ir = _write(tmp_path, [_pcb_head()] + _comp()
                + _fp_segment(uuid=" fp1 "))
    assert ir["footprints"][0]["id"] == "fp1"
    assert ir["footprints"][0]["status"] == "extracted"
    assert ir["components"][0]["footprint_join_status"] == \
        "candidate_unverified"


def test_footprint_name_case_duplicate_unknown(tmp_path):
    lines = [_pcb_head()] \
        + _fp_segment(uuid="a", name="SOT-23", pads=()) \
        + _fp_segment(uuid="b", name="sot-23", pads=())
    ir = _write(tmp_path, lines)
    assert len(ir["footprints"]) == 2
    for fp in ir["footprints"]:
        assert fp["status"] == "unknown"
        assert "duplicate_footprint_name" in fp["unknown_reasons"]


def test_power_nets_pins_int_count_no_crash():
    out = power.check_power(
        {"components": [], "pins": [],
         "nets": [{"name": "3V3", "pins": 10},
                  {"name": "GND", "pins": "x"}]})
    assert out and all(f["level"] != "green" for f in out)


def test_trace_all_garbage_no_green():
    out = trace.check_traces({"traces": [None, 42, "x", {}]})
    assert out and all(f["level"] != "green" for f in out)
    # 合法走线 + 垃圾条目：子规则绿灯降灰并说明
    out = trace.check_traces({"traces": [
        {"net": "SIG", "layer": 1, "width_mm": 0.2,
         "points": [[0, 0], [10, 0]]}, None]})
    greens = [f for f in out if f["level"] == "green"]
    assert greens == []
    assert any("未判定，不假绿" in f["detail"]
               for f in out)


def test_cli_duplicate_checks_deduped(tmp_path):
    board = tmp_path / "board.json"
    board.write_text(json.dumps(_BASE), encoding="utf-8")

    def run(checks):
        proc = subprocess.run(
            [sys.executable, str(_ROOT / "couponguard.py"),
             str(board), "--checks", checks, "--json"],
            capture_output=True, text=True, timeout=60)
        # --json 为文本报告后附 JSON 对象
        return proc.returncode, json.loads(
            proc.stdout[proc.stdout.index("\n{\n") + 1:])

    code1, single = run("erc")
    code2, dup = run("erc,erc")
    code3, upper = run("ERC, Power")
    assert code1 == code2 == 3
    assert len(dup["findings"]) == len(single["findings"])
    assert code3 == 3  # 大小写/空白归一不报错


def test_mcp_duplicate_and_case_checks_deduped():
    def call(checks):
        resp = mcp_server.handle_request({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "check_board",
                       "arguments": {"board": dict(_BASE),
                                     "checks": checks}}})
        return resp["result"]

    single = call(["erc"])
    dup = call(["ERC", "erc", " erc "])
    assert not single.get("isError") and not dup.get("isError")
    text1 = single["content"][0]["text"]
    text2 = dup["content"][0]["text"]
    assert text1.count("ERC-PWR-001") == \
        text2.count("ERC-PWR-001") > 0
    bad = call(["bogus"])
    assert bad.get("isError")


def test_erc_differential_20k_nets_fast():
    nets, traces, vias = [], [], []
    for i in range(10000):
        nets.append({"name": f"D{i}_P", "length_mm": 10})
        nets.append({"name": f"D{i}_N", "length_mm": 10.1})
        traces.append({"net": f"D{i}_P",
                       "points": [[0, 0], [10, 0]]})
        vias.append({"net": f"D{i}_N"})
    board = {"components": [], "nets": nets, "pins": [],
             "pins_complete": True, "traces": traces,
             "vias": vias}
    start = time.perf_counter()
    out = erc.check_erc(board)
    elapsed = time.perf_counter() - start
    assert out and elapsed < 5.0, elapsed


def _circle_pours(count, vertices, shift=0.0):
    pours = []
    for k in range(count):
        pts = [[50 + k * shift
                + 40 * math.cos(2 * math.pi * j / vertices),
                50 + 40 * math.sin(2 * math.pi * j / vertices)]
               for j in range(vertices)]
        pours.append({"net": "GND", "layer_code": 1,
                      "points_mm": pts,
                      "geometry_complete": True})
    return pours


def test_pour_many_identical_fast():
    board = {"pours": _circle_pours(1000, 20),
             "pours_complete": True,
             "pads": [{"net": "GND", "x_mm": 50, "y_mm": 50,
                       "layer_code": 1}] * 10000,
             "vias": [], "traces": []}
    start = time.perf_counter()
    out = pour.check_pour(board)
    elapsed = time.perf_counter() - start
    assert [f["level"] for f in out] == ["green", "green"]
    assert elapsed < 5.0, elapsed


def test_pour_distinct_pads_grid_fast_and_correct():
    board = {"pours": _circle_pours(20, 100, shift=0.01),
             "pours_complete": True,
             "pads": [{"net": "GND", "x_mm": 20 + i % 60,
                       "y_mm": 20 + (i // 60) % 60,
                       "layer_code": 1} for i in range(10000)],
             "vias": [], "traces": []}
    start = time.perf_counter()
    out = pour.check_pour(board)
    elapsed = time.perf_counter() - start
    assert [f["level"] for f in out] == ["green", "green"]
    assert elapsed < 5.0, elapsed
    # 网格点定位与精确判定逐点一致（含挖空边界）
    entry, problems = pour._normalize_pour({
        "net": "GND", "layer_code": 1,
        "points_mm": _circle_pours(1, 100)[0]["points_mm"],
        "holes_mm": [[[45, 45], [55, 45], [55, 55], [45, 55]]],
        "geometry_complete": True})
    assert entry is not None and not problems
    for _ in range(40):  # 触发网格构建
        pour._point_in_pour(50, 20, entry)
    assert entry.get("_point_grid") is not None
    for ix in range(41):
        for iy in range(41):
            x, y = 5 + ix * 2.25, 5 + iy * 2.25
            exact = pour._point_in_polygon(
                x, y, entry["points"], entry["edges"],
                entry["bbox"]) and not any(
                    pour._point_in_polygon(
                        x, y, hole, hole_edges, hole_bbox)
                    and not any(
                        pour._on_segment(x, y, x1, y1, x2, y2)
                        for (x1, y1), (x2, y2) in hole_edges)
                    for hole, hole_edges, hole_bbox in zip(
                        entry["holes"], entry["hole_edges"],
                        entry["hole_bboxes"]))
            assert pour._point_in_pour(x, y, entry) == exact, \
                (x, y)


def test_parser_10k_components_fast(tmp_path):
    lines = [_pcb_head()]
    for i in range(10000):
        lines += _comp(cid=f"c{i}", des=f"U{i}")
    lines += _fp_segment()
    start = time.perf_counter()
    ir = _write(tmp_path, lines, name="big.epcb2")
    elapsed = time.perf_counter() - start
    assert len(ir["components"]) == 10000
    assert ir["stats"]["components_fields_extracted"] == 10000
    assert elapsed < 20.0, elapsed
