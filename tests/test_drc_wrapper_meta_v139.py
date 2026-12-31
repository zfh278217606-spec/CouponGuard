"""v1.39（dot 18:05）：DRC wrapper value 兄弟元数据不再被吞。

七类元数据（passed:false、status:failed、status:weird、count:-1、
count:'bad'、count:false、failedItems:2）配合 result 空数组或
{passed:true,details:[]} 共 14 形态：不得绿，追加对应元数据灰；
换成明确红明细时保留红并追加元数据灰（CLI 有红 exit1）。另验证
同一坐标容器/记录级 5 种单位别名冲突均 conflict 不写 mm。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402

METAS = [
    {"passed": False}, {"status": "failed"}, {"status": "weird"},
    {"count": -1}, {"count": "bad"}, {"count": False},
    {"failedItems": 2},
]
RESULTS = [[], {"passed": True, "details": []}]
LEAF = {"errorType": "Clearance Error", "x": 1, "y": 2}


def test_wrapper_value_metadata_14_forms_never_green():
    for meta in METAS:
        for res in RESULTS:
            raw = {"ok": True, "value": {"board": "test", "result": res,
                                         **meta}}
            out = drc_bridge.normalize_official_findings(raw)
            assert out, (meta, res)
            assert not any(f["level"] == "green" for f in out), (meta, res, out)
            assert any(f["level"] == "unknown" for f in out), (meta, res, out)
            rule = out[0]["rule_id"]
            if "passed" in meta or meta.get("status") == "failed":
                assert rule == "OFFICIAL-DRC-STATUS-ERROR", (meta, rule)
            elif meta.get("status") == "weird":
                assert rule == "OFFICIAL-UNKNOWN", (meta, rule)
            else:
                assert rule == "OFFICIAL-DRC-COUNT-MISMATCH", (meta, rule)
    # 红明细 + 元数据：红保留且另列元数据灰，不因红吞灰也不因灰吞红
    for meta in METAS:
        raw = {"ok": True, "value": {"board": "test",
                                     "result": [LEAF], **meta}}
        out = drc_bridge.normalize_official_findings(raw)
        assert any(f["level"] == "red"
                   and f["rule_id"] == "OFFICIAL-CLEARANCE" for f in out), (meta, out)
        assert any(f["level"] == "unknown" for f in out), (meta, out)
        assert not any(f["level"] == "green" for f in out), (meta, out)


def test_wrapper_value_metadata_cli_and_unit_aliases():
    # CLI 代表形态：空 result + passed:false → exit3；红 + passed:false → exit1
    boards = [{"width_mm": 60, "height_mm": 40, "layers": 2,
               "solder_mask": "green", "surface_finish": "OSP",
               "board_thickness_mm": 1.6, "quantity": 5,
               "is_panel": False, "eda_native": True,
               "components": [{"package": "0402"}]}]
    with tempfile.TemporaryDirectory() as td:
        bp = Path(td) / "b.json"
        bp.write_text(json.dumps(boards[0], ensure_ascii=False),
                      encoding="utf-8")
        for res, expect in (([], 3), ([LEAF], 1)):
            dp = Path(td) / f"drc_{expect}.json"
            dp.write_text(json.dumps({"ok": True, "value": {
                "board": "test", "result": res, "passed": False}}),
                encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "couponguard.py"), str(bp),
                 "--official-drc-json", str(dp)],
                capture_output=True, text=True, encoding="utf-8",
                timeout=120)
            assert proc.returncode == expect, (expect, proc.returncode,
                                               proc.stdout[-300:])
            assert "OFFICIAL-DRC-STATUS-ERROR" in proc.stdout
            if expect == 1:
                assert "OFFICIAL-CLEARANCE" in proc.stdout
    # 5 种同容器/记录级单位别名冲突：均 conflict、无 x_mm/y_mm
    def first(leaf):
        return drc_bridge.normalize_official_findings(
            {"passed": False, "details": [
                {"name": "E", "count": 1, "list": [leaf]}]})[0]
    cases = [
        {"errorType": "Clearance",
         "pos": {"x": 2, "y": 3, "unit": "mm", "units": "mil"}},
        {"errorType": "Clearance",
         "pos": {"x": 2, "y": 3, "coord_unit": "mm",
                 "coordinate_unit": "mil"}},
        {"errorType": "Clearance", "pos": {"x": 2, "y": 3, "unit": "mm"},
         "coord_unit": "mil"},
        {"errorType": "Clearance", "pos": {"x": 2, "y": 3, "unit": "mm"},
         "units": "mil"},
        {"errorType": "Clearance",
         "position": {"x": 2, "y": 3, "unit": "mm", "units": "mil"}},
    ]
    for leaf in cases:
        f = first(leaf)
        assert "x_mm" not in f and "y_mm" not in f, (leaf, f)
        assert f["coordinate_raw"]["unit"] == "conflict", (leaf, f)
        assert "单位声明冲突" in f["detail"], f["detail"]
