"""合成大工程性能回归（v0.17）。

目的：防止解析器/盘中孔几何在大工程上退化成 O(n²) 或数量级
变慢。样本为程序生成的**合成数据**（非真实导出）；阈值刻意
宽松（本机实测的数十倍），只抓数量级回归，不做基准宣称，
CI 慢机器也不应误红。
"""
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import eprj3_parser
import via_in_pad

N_COMPONENTS = 2000
# 宽松上限：正常实现均为亚秒级；超限说明出现数量级退化
PARSE_BUDGET_S = 30.0
GEOMETRY_BUDGET_S = 15.0


def _big_epru_text(n=N_COMPONENTS):
    """2000 元件合成 .epru：COMPONENT + 3 条 ATTR/元件 + 板框。"""
    lines = [json.dumps({"type": "DOCHEAD"}),
             json.dumps({"type": "CANVAS"}),
             json.dumps(["NET", "net1", "GND"])]
    for i in range(n):
        x = 100 + (i % 50) * 70
        y = 100 + (i // 50) * 70
        lines.append(json.dumps(
            ["COMPONENT", f"e{i}", x, y, 0, 1, 0, None, 0, 0, 0]))
        lines.append(json.dumps(
            ["ATTR", f"a{i}d", f"e{i}", "Designator", f"R{i + 1}"]))
        lines.append(json.dumps(
            ["ATTR", f"a{i}v", f"e{i}", "Value", "10k"]))
        lines.append(json.dumps(
            ["ATTR", f"a{i}f", f"e{i}", "Footprint", "R0805"]))
    for j, (x1, y1, x2, y2) in enumerate([
            (0, 0, 3937.01, 0), (3937.01, 0, 3937.01, 3937.01),
            (3937.01, 3937.01, 0, 3937.01), (0, 3937.01, 0, 0)]):
        lines.append(json.dumps(
            ["LINE", f"o{j}", None, 7, 10, x1, y1, x2, y2]))
    return "\n".join(lines)


def test_parse_2000_components_perf(tmp_path):
    p = tmp_path / "big.epru"
    p.write_text(_big_epru_text(), encoding="utf-8")
    start = time.perf_counter()
    ir = eprj3_parser.parse_project(p)
    elapsed = time.perf_counter() - start
    assert len(ir["components"]) == N_COMPONENTS
    assert ir["components"][0]["designator"] == "R1"
    assert ir["components"][-1]["designator"] == f"R{N_COMPONENTS}"
    assert abs(ir["board"]["width_mm"] - 100.0) < 0.01
    assert elapsed < PARSE_BUDGET_S, (
        f"2000 元件解析耗时 {elapsed:.2f}s，超过宽松上限 "
        f"{PARSE_BUDGET_S}s，疑似数量级退化")


def test_via_in_pad_geometry_perf():
    """2000 焊盘 × 2000 过孔：空间网格配对应亚秒级完成。

    每 100 个过孔放 1 个完全落入对应焊盘（共 20 处盘中孔），
    其余过孔远离焊盘，验证大输入下判定结果仍正确。
    """
    pads, vias = [], []
    for i in range(N_COMPONENTS):
        x = (i % 50) * 2.0
        y = (i // 50) * 2.0
        pads.append({"x": x, "y": y, "radius_mm": 0.5,
                     "label": f"P{i}"})
        if i % 100 == 0:
            vias.append({"x": x, "y": y, "radius_mm": 0.15,
                         "label": f"V{i}", "filled": True})
        else:
            vias.append({"x": x + 1.0, "y": y + 1.0,
                         "radius_mm": 0.15, "label": f"V{i}"})
    data = {"pads": pads, "vias": vias, "layers": 2,
            "geometry_complete": True}
    start = time.perf_counter()
    findings = via_in_pad.check_via_in_pad(data)
    elapsed = time.perf_counter() - start
    red = [f for f in findings if f["rule_id"] == "PCB-VIA-IN-PAD"
           and f["level"] == "red"]
    assert len(red) == 1 and red[0]["via_in_pad_count"] == 20
    assert elapsed < GEOMETRY_BUDGET_S, (
        f"2000×2000 盘中孔几何耗时 {elapsed:.2f}s，超过宽松上限 "
        f"{GEOMETRY_BUDGET_S}s，空间网格配对疑似退化")
