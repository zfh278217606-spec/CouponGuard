"""v0.48 dot v0.46 提取率复验修复：分母漏计。

dot 2026-12-29 22:30 回报（613f12d）：native 旧日志格式
NET/LINE/PAD/VIA 未进提取率分母，官方 X86 显示 99.5%
但几何未进 IR；合成对照 DOCHEAD+COMPONENT 再加各一条
NET/LINE/PAD/VIA 仍报 1/1=100%，应为 1/5=20%。
修复：未提取目标类型按 0/n 计入分母（native 几何/
PAD_NET/ARC 同口径），分母说明标注记录计数口径。
样本为合成记录，不宣称真实工程提取率。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402


def _legacy_pcb(tmp_path, types):
    doc = tmp_path / "b.epcb2"
    lines = []
    for i, rtype in enumerate(types):
        lines.append(json.dumps(
            {"type": rtype, "id": f"r{i}", "ticket": 1})
            + "||" + json.dumps({}) + "|")
    doc.write_text("\n".join(lines), encoding="utf-8")
    return doc


def test_native_unextracted_types_enter_denominator(tmp_path):
    # dot 合成对照：只有 COMPONENT 时 1/1；追加四类未提取
    # 目标记录后应为 1/5，而不是仍报 100%。
    ir = eprj3_parser.parse_project(_legacy_pcb(
        tmp_path, ["DOCHEAD", "COMPONENT"]))
    assert ir["stats"]["extraction_rate"] == 1.0
    ir = eprj3_parser.parse_project(_legacy_pcb(
        tmp_path, ["DOCHEAD", "COMPONENT", "NET", "LINE",
                   "PAD", "VIA"]))
    stats = ir["stats"]
    assert stats["extraction_extracted_records"] == 1
    assert stats["extraction_total_records"] == 5
    assert stats["extraction_rate"] == 0.2
    for rtype in ("NET", "LINE", "PAD", "VIA"):
        assert stats["extraction_by_type"][rtype] == {
            "extracted": 0, "total": 1, "rate": 0.0}


def test_native_arc_and_pad_net_counted_zero(tmp_path):
    ir = eprj3_parser.parse_project(_legacy_pcb(
        tmp_path, ["COMPONENT", "ARC", "PAD_NET", "TEXT"]))
    stats = ir["stats"]
    assert stats["extraction_total_records"] == 3
    assert stats["extraction_by_type"]["ARC"]["rate"] == 0.0
    assert stats["extraction_by_type"]["PAD_NET"]["rate"] == 0.0
    assert "TEXT" not in stats["extraction_by_type"]
    assert "PAD_NET" in stats["extraction_denominator"]
    assert "不等于字段完整性" in stats["extraction_denominator"]


def test_epru_arc_counted_unextracted(tmp_path):
    path = tmp_path / "a.epru"
    path.write_text("\n".join(json.dumps(x) for x in [
        {"type": "DOCHEAD", "docType": "PCB"},
        ["NET", "GND", None, None, 1, None, 0, None],
        ["ARC", "a1", 0, "GND", 1, 0, 0, 100, 0],
    ]), encoding="utf-8")
    ir = eprj3_parser.parse_project(path)
    stats = ir["stats"]
    assert stats["extraction_by_type"]["ARC"] == {
        "extracted": 0, "total": 1, "rate": 0.0}
    assert stats["unextracted_records"].get("ARC") == 1
