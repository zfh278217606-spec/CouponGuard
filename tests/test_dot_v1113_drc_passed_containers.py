"""v1.99.14（dot 02:04 整板虚绿）：passed:true+globalIndex 下 list/result/value 容器 child31 不再只 COUNT-MISMATCH 吞红。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402

LEAF = {"severity": "error", "type": "clearance", "globalIndex": 31,
        "description": "real"}


def test_passed_indexed_list_result_value_keep_child31_red():
    for key in ("list", "result", "value"):
        raw = {"passed": True, "globalIndex": 7, key: [LEAF]}
        rows = drc_bridge.normalize_official_findings(raw)
        assert any(f["level"] == "red" and f.get("global_index") == 31
                   for f in rows), key
        assert any(f["level"] == "unknown" for f in rows), key
        assert not any(f["level"] == "green" for f in rows), key
