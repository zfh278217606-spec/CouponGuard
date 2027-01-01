"""v1.99.22（dot 02:04 DRC 203 残余）：ok=true 但 value 为空 dict/list 不再绿。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402


def test_ok_true_empty_value_containers_unknown():
    for val in ({}, [], {"result": {}}, {"result": []}, {"details": []},
                {"list": []}, {"errors": []}, {"findings": []}):
        rows = drc_bridge.normalize_official_findings({"ok": True, "value": val})
        assert rows
        assert all(r["level"] == "unknown" for r in rows)
        assert not any(r["level"] == "green" for r in rows)
