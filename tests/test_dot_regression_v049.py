"""v0.49 dot 回归（2026-12-29 23:00/23:30 两批回报）。

dot 2efd46a（v0.47 复验）：真实 PCB ATTR 下标 3=parent、
7=key、8=value，独立关联 201/201 端点与官方网表零差异，
但产品位号全 null；layer12 PAD 一律标 mounting_hole，
普通 CUTOUT/槽型未知/带 net 矛盾行误归类；同 pin 不同
局部 pad id 3 条压成 2 条。
dot bf9d276（v0.48 复验）：分母修复实测通过（X86
3430/60484、72×92 native 111/886、合成 1/5），但 native
unextracted_records 仍 {} 与 0/n 不一致；ARC-only 时
traces_complete=true 且 trace 三绿「无走线」假绿。
样本为合成记录（ATTR/NPTH 原文形态取自 dot 脱敏报告），
不宣称真实工程数值。
"""
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import eprj3_parser  # noqa: E402
import trace  # noqa: E402


def _ir(tmp_path, lines, name="v049.epro"):
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("project2.json", json.dumps({"name": "V049"}))
        zf.writestr("documents/uuid-pcb",
                    "\n".join(json.dumps(x) for x in lines))
    return eprj3_parser.parse_project(path)


def test_real_attr_layout_designator(tmp_path):
    # dot 原文形态：["ATTR","e5",0,"e2",4,x,y,"Designator","C1",...]
    ir = _ir(tmp_path, [
        {"type": "DOCHEAD", "docType": "PCB"},
        ["COMPONENT", "e2", 1000, 1000, 0, 1],
        ["ATTR", "e5", 0, "e2", 4, 946.6518, 924.252,
         "Designator", "C1", 0, 1, "default", 45, 6, 0],
        ["PAD_NET", "e2", "1", "LUX", "e14", 0],
        ["PAD_NET", "e2", "2", "GND", "e15", 0],
    ])
    assert [(p["designator"], p["pin"], p["net"]) for p in ir["pins"]] \
        == [("C1", "1", "LUX"), ("C1", "2", "GND")]
    comp = next(c for c in ir["components"] if c["id"] == "e2")
    assert comp["designator"] == "C1"
    # 完整性仍未定版，不因位号补齐就假绿
    assert ir["pins_complete"] is False


def test_pad_net_same_pin_distinct_pad_ids_kept(tmp_path):
    ir = _ir(tmp_path, [
        {"type": "DOCHEAD", "docType": "PCB"},
        ["COMPONENT", "e2", 1000, 1000, 0, 1],
        ["ATTR", "a1", "e2", "Designator", "U1"],
        ["PAD_NET", "e2", "1", "GND", "p1", 0],
        ["PAD_NET", "e2", "1", "GND", "p2", 0],
        ["PAD_NET", "e2", "2", "VCC", "p3", 0],
    ])
    assert len(ir["pins"]) == 3
    assert {p["pad_id"] for p in ir["pins"]} == {"p1", "p2", "p3"}


def _pad(number, net, hole):
    return ["PAD", f"id-{number}", 0, net, 12, number,
            236.2205, 236.2205, 0, hole,
            ["ELLIPSE", 125.9843, 125.9843], [],
            0, 0, 0, 0, 0]


def test_npth_purpose_not_assumed():
    mh = eprj3_parser._parse_point_record(
        _pad("MH1", "", ["ROUND", 125.9843, 125.9843]), set())
    assert mh["npth"] is True and mh["mounting_hole"] is True
    assert mh["hole_purpose"] == "mounting"
    # 普通开口：是 NPTH，但用途未知，不标安装孔
    cut = eprj3_parser._parse_point_record(
        _pad("CUTOUT1", "", ["ROUND", 125.9843, 125.9843]), set())
    assert cut["npth"] is True and cut["mounting_hole"] is False
    assert cut["hole_purpose"] == "unknown"
    # 槽型：NPTH 用途未知，孔径不猜
    slot = eprj3_parser._parse_point_record(
        _pad("SLOT1", "", ["SLOT", 200, 100]), set())
    assert slot["npth"] is True and slot["mounting_hole"] is False
    assert "hole_diameter_mm" not in slot
    # 矛盾行：layer12 带 net 且无孔型，不认 NPTH/安装孔
    bad = eprj3_parser._parse_point_record(_pad("X1", "GND", None), set())
    assert bad["npth"] is False and bad["mounting_hole"] is False
    assert bad["plated"] is False  # v0.55: f15 定版
    assert bad["hole_present"] is False


def test_arc_only_traces_gray_not_green(tmp_path):
    ir = _ir(tmp_path, [
        {"type": "DOCHEAD", "docType": "PCB"},
        ["NET", "GND", None, None, 1, None, 0, None],
        ["ARC", "a1", 0, "GND", 1, 0, 0, 100, 0],
    ])
    assert ir["traces"] == [] and ir["traces_complete"] is False
    findings = trace.check_traces(ir)
    assert [f["level"] for f in findings] == ["unknown"]


def test_native_unextracted_summary_synced(tmp_path):
    doc = tmp_path / "b.epcb2"
    lines = [json.dumps({"type": t, "id": f"r{i}", "ticket": 1})
             + "||" + json.dumps({}) + "|"
             for i, t in enumerate(
                 ["COMPONENT", "NET", "LINE", "PAD", "VIA", "ARC"])]
    doc.write_text("\n".join(lines), encoding="utf-8")
    ir = eprj3_parser.parse_project(doc)
    assert ir["stats"]["unextracted_records"] == {
        "ARC": 1, "LINE": 1, "NET": 1, "PAD": 1, "VIA": 1}
