"""v1.99.89（dot 01:53 原生 KiCad 交叉诊断边界）：真实 drc.v1 报告的
unconnected_items error + track_dangling warning 组合与空报告均只返回
OFFICIAL-DRC-UNSUPPORTED unknown，不冒充官方通过、不产假绿/假红。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402


def _base():
    return {
        "$schema": "https://schemas.kicad.org/drc.v1.json",
        "coordinate_units": "mm",
        "kicad_version": "10.0.8",
        "included_severities": ["error", "warning", "exclusion"],
        "ignored_checks": [{"description": "Footprint has no courtyard defined",
                            "key": "missing_courtyard"}],
        "schematic_parity": [],
        "unconnected_items": [],
        "violations": [],
    }


def test_native_kicad_actual_schema_stays_unsupported_gray():
    empty = drc_bridge.normalize_official_findings(_base(), strict_json=True)
    assert [(f["rule_id"], f["level"]) for f in empty] == [
        ("OFFICIAL-DRC-UNSUPPORTED", "unknown")]
    moved = _base()
    moved["unconnected_items"] = [
        {"description": "Missing connection between items",
         "severity": "error", "type": "unconnected_items",
         "items": [{"description": "Track [SYNTHETIC_NET] on F.Cu",
                    "pos": {"x": 11.85, "y": 10.0},
                    "uuid": "2dad414e-177d-4ee2-a3b0-10b91eb29c64"},
                   {"description": "Pad 1 [SYNTHETIC_NET] of P2 on F.Cu",
                    "pos": {"x": 11.0, "y": 14.0},
                    "uuid": "7b80bb4b-0150-436a-b4c7-633cbe750804"}]},
        {"description": "Missing connection between items",
         "severity": "error", "type": "unconnected_items",
         "items": [{"description": "Track [SYNTHETIC_NET] on F.Cu",
                    "pos": {"x": 11.85, "y": 10.0},
                    "uuid": "2dad414e-177d-4ee2-a3b0-10b91eb29c64"},
                   {"description": "Track [SYNTHETIC_NET] on F.Cu",
                    "pos": {"x": 4.0, "y": 10.0},
                    "uuid": "18ae461d-cbb0-4d89-acf3-bc681d1b73b5"}]},
    ]
    moved["violations"] = [
        {"description": "Track has unconnected end", "severity": "warning",
         "type": "track_dangling",
         "items": [{"description": "Track", "pos": {"x": 4.0, "y": 10.0},
                    "uuid": "18ae461d-cbb0-4d89-acf3-bc681d1b73b5"}]},
        {"description": "Track has unconnected end", "severity": "warning",
         "type": "track_dangling",
         "items": [{"description": "Track", "pos": {"x": 11.85, "y": 10.0},
                    "uuid": "2dad414e-177d-4ee2-a3b0-10b91eb29c64"}]},
    ]
    findings = drc_bridge.normalize_official_findings(moved, strict_json=True)
    assert [(f["rule_id"], f["level"]) for f in findings] == [
        ("OFFICIAL-DRC-UNSUPPORTED", "unknown")]
    assert all(f["level"] not in ("red", "yellow", "green")
               for f in findings)
