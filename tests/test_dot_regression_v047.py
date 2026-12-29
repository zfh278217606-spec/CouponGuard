"""v0.47 dot 回归（2026-12-29 22:00 HANDOFF v0.45 实板复跑）。

1. 数字开头电源网络名 5V/3V3/5V_CORE 不再被拒（纯数字仍拒）。
2. NPTH 机械孔 PAD（layer12/空 net/ROUND 孔型，MH1 原文）提取为
   mounting_hole，孔径 125.9843mil=3.2mm、坐标 6mm，不算未提取。
3. PAD_NET 定版提取 pins（C1 pin1=LUX 对照），同元件多引脚不被
   type+id 去重压掉；pins 完整性未确认时悬空检查灰灯不假绿。
"""
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import eprj3_parser  # noqa: E402
import erc  # noqa: E402

NPTH_PAD = ["PAD", "e219", 0, "", 12, "MH1", 236.2205, 236.2205, 0,
            ["ROUND", 125.9843, 125.9843],
            ["ELLIPSE", 125.9843, 125.9843], [],
            0, 0, 0, 0, 0, None, None, None, None, 0]


def test_digit_start_net_names():
    for name in ("5V", "3V3", "5V_CORE"):
        rec = ["NET", name, None, None, 1, None, 0, None]
        assert eprj3_parser._net_record_name(rec) == name
    # 纯数字是引脚号之类，不是网络名
    assert eprj3_parser._net_candidate("123") is None
    assert eprj3_parser._net_candidate("e219") == "e219"  # 既有行为


def test_npth_pad_record():
    pad = eprj3_parser._parse_point_record(NPTH_PAD, set())
    assert pad is not None
    assert pad["net"] is None and pad["layer_code"] == 12
    assert pad["npth"] is True and pad["mounting_hole"] is True
    assert abs(pad["x_mm"] - 6.0) < 0.001
    assert abs(pad["hole_diameter_mm"] - 3.2) < 0.001


def _bundle_ir(tmp_path):
    lines = [
        {"type": "DOCHEAD", "docType": "PCB"},
        {"type": "CANVAS"},
        ["COMPONENT", "e2", 1000, 1000, 0, 1],
        ["ATTR", "a1", "e2", "Designator", "C1"],
        ["NET", "5V", None, None, 1, None, 0, None],
        ["NET", "LUX", None, None, 1, None, 0, None],
        ["NET", "GND", None, None, 1, None, 0, None],
        ["PAD_NET", "e2", "1", "LUX", "e14", 0],
        ["PAD_NET", "e2", "2", "GND", "e15", 0],
        NPTH_PAD,
    ]
    path = tmp_path / "v047.epro"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("project2.json", json.dumps({"name": "V047"}))
        zf.writestr("documents/uuid-pcb",
                    "\n".join(json.dumps(x) for x in lines))
    return eprj3_parser.parse_project(path)


def test_pad_net_pins_and_npth_bundle(tmp_path):
    ir = _bundle_ir(tmp_path)
    names = {n["name"] for n in ir["nets"]}
    assert {"5V", "LUX", "GND"} <= names
    # 同元件两引脚都保留（去重键含引脚号），位号映射 C1
    assert [(p["designator"], p["pin"], p["net"]) for p in ir["pins"]] \
        == [("C1", "1", "LUX"), ("C1", "2", "GND")]
    assert len(ir["mounting_holes"]) == 1
    assert ir["stats"]["unextracted_records"] == {}
    lux = next(n for n in ir["nets"] if n["name"] == "LUX")
    assert lux["pin_count"] == 1


def test_floating_pins_gray_when_incomplete(tmp_path):
    ir = _bundle_ir(tmp_path)
    assert ir["pins_complete"] is False
    findings = erc.check_floating_pins(ir)
    assert [f["level"] for f in findings] == ["unknown"]
