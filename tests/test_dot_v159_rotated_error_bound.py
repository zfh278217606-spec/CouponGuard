"""v1.59（dot 01:04）：非正交旋转 R 临界尺寸误差界保守灰。

- 非 0/90/180/270° 单 R 用 w|cos|+h|sin| 解析尺寸并携带误差界
  （1e-6 × max(1, dim) mm）；BRD-SIZE-100/MIN 与券在 100/10mm 误差
  界内转 unknown，不误绿/误红；
- 远离阈值（80×80 旋转 42.15°）仍绿；大偏置 1e12 保守灰。
"""
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEAD = '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|'
ANG = 42.15043397030407


def _run_r(td, side_mm, x_mil=0.0):
    p = Path(td) / f"r{len(list(Path(td).iterdir()))}.epru"
    line = ('{"type":"POLY","ticket":2,"id":"o1"}||'
            + json.dumps({"layerId": 11,
                          "path": ["R", x_mil, 0,
                                   side_mm / 0.0254, side_mm / 0.0254,
                                   ANG, 0]})
            + "|\n")
    p.write_text(HEAD + "\n" + line, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(p),
         "--layers", "2", "--solder-mask", "green",
         "--surface-finish", "OSP", "--board-thickness", "1.6",
         "--quantity", "5", "--eda-native", "true",
         "--is-panel", "false", "--coupon", "osp", "--json"],
        capture_output=True, text=True, encoding="utf-8", timeout=120)
    d = json.loads(proc.stdout[proc.stdout.find('{\n  "findings"'):])
    return {f["rule_id"]: f["level"] for f in d["findings"]}


def test_non_orthogonal_rotated_r_near_threshold_unknown():
    c = abs(math.cos(math.radians(ANG)))
    s = abs(math.sin(math.radians(ANG)))
    with tempfile.TemporaryDirectory() as td:
        near100 = _run_r(td, 100.0 / (c + s))
        assert near100["BRD-SIZE-100"] == "unknown", near100
        assert near100["COUPON-OSP"] == "unknown", near100
        near10 = _run_r(td, 10.0 / (c + s))
        assert near10["BRD-SIZE-MIN"] == "unknown", near10
        assert near10["COUPON-OSP"] == "unknown", near10


def test_non_orthogonal_far_threshold_green_offset_grey():
    c = abs(math.cos(math.radians(ANG)))
    s = abs(math.sin(math.radians(ANG)))
    with tempfile.TemporaryDirectory() as td:
        far = _run_r(td, 80.0 / (c + s))
        assert far["BRD-SIZE-100"] == "green", far
        assert far["BRD-SIZE-MIN"] == "green", far
        assert far["COUPON-OSP"] == "green", far
        off = _run_r(td, 100.0 / (c + s), x_mil=1e12)
        assert any(k.startswith("BRD-SIZE") and v == "unknown"
                   for k, v in off.items()), off
        assert off["COUPON-OSP"] == "unknown", off
