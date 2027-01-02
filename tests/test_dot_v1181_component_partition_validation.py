"""v1.99.81：DOCTYPE PCB 1.8 COMPONENT partition 仅许 int 0 或数字
字符串（真实 "1".."7"）；bool/非数字串/其他整数保守 unknown。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def _ir(partition):
    lines = [
        json.dumps(["DOCTYPE", "PCB", "1.8"]),
        json.dumps(["COMPONENT", "e1", partition, 1, 10, 20, 0,
                    {"Group ID": "", "Reuse Block": ""}, 0]),
        json.dumps(["ATTR", "a1", 0, "e1", 4, 0, 0, "Designator", "C1"]),
        json.dumps(["ATTR", "a2", 0, "e1", 4, 0, 0, "Footprint",
                    "b" * 16]),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "bad_partition.epro"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("PCB/" + "a" * 32 + ".epcb", "\n".join(lines))
        return parser.parse_project(p)


def test_component_partition_only_zero_or_digit_string():
    for good in (0, "1", "2", "7"):
        ir = _ir(good)
        c = next(x for x in ir["components"]
                 if x.get("doc_kind") == "pcb")
        assert c["component_fields_status"] == "extracted", good
        assert "malformed_component_partition" not in \
            c["component_unknown_reasons"]
    for bad in (True, "x", "1x", 2, -1):
        ir = _ir(bad)
        c = next(x for x in ir["components"]
                 if x.get("doc_kind") == "pcb")
        assert c["component_fields_status"] == "unknown", bad
        assert "malformed_component_partition" in \
            c["component_unknown_reasons"], bad
        assert c["position_units"] == [10.0, 20.0]
        assert c["layer_code"] == 1
        assert ir.get("geometry_complete") is False
