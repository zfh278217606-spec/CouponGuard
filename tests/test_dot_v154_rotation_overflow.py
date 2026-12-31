"""v1.54（dot 01:04）：正交旋转精确边长、可往返临界文案、极端值不丢红。

- 100×50 R 在 0/90/180/270° 均按精确边长判绿（BRD 与 OSP 一致）；
- nextafter(100,+inf) / nextafter(10,-inf) 红且文案显示可往返原值；
- 各数值助手对 10**400 不抛 OverflowError；巨大有限坐标 dedupe
  不前乘溢出、不同坐标不误合并。
"""
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402
import advanced, dfm, mech, panel, silkscreen, trace  # noqa: E402

HEAD = '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|'


def _run_r(td, w_mm, h_mm, rot):
    p = Path(td) / f"r{rot}_{w_mm!r}.epru"
    w_mil, h_mil = w_mm / 0.0254, h_mm / 0.0254
    line = ('{"type":"POLY","ticket":2,"id":"o1"}||'
            + json.dumps({"layerId": 11,
                          "path": ["R", 0, 0, w_mil, h_mil, rot, 0]})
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
    return proc.returncode, d


def test_right_angle_r_exact_dims_green():
    with tempfile.TemporaryDirectory() as td:
        for rot in (0, 90, 180, 270):
            rc, d = _run_r(td, 100.0, 50.0, rot)
            brd = [f for f in d["findings"]
                   if f["rule_id"].startswith("BRD-SIZE")]
            osp = [f for f in d["findings"]
                   if f["rule_id"] == "COUPON-OSP"]
            assert brd and all(f["level"] == "green" for f in brd), (
                rot, rc, brd)
            assert osp and osp[0]["level"] == "green", (rot, rc, osp)


def test_nextafter_boundary_red_and_roundtrip_text():
    with tempfile.TemporaryDirectory() as td:
        hi = math.nextafter(100.0, math.inf)
        rc_hi, d_hi = _run_r(td, hi, 50.0, 0)
        f_hi = [f for f in d_hi["findings"]
                if f["rule_id"] == "BRD-SIZE-100"]
        assert f_hi and f_hi[0]["level"] == "red", (rc_hi, f_hi)
        assert "100.00000000000001" in f_hi[0]["detail"], f_hi
        lo = math.nextafter(10.0, -math.inf)
        rc_lo, d_lo = _run_r(td, lo, 50.0, 0)
        f_lo = [f for f in d_lo["findings"]
                if f["rule_id"] == "BRD-SIZE-MIN"]
        assert f_lo and f_lo[0]["level"] == "red", (rc_lo, f_lo)
        assert "9.999999999999998" in f_lo[0]["detail"], f_lo


def test_huge_ints_and_coords_do_not_overflow_or_drop():
    for mod in (drc_bridge, advanced, dfm, mech, panel, silkscreen, trace):
        assert mod._num(10 ** 400) is None, mod.__name__
        assert mod._num(1e308) == 1e308, mod.__name__
    fs = [
        {"level": "red", "rule_id": "R1", "category": "clearance",
         "x_mm": 1e308, "y_mm": 1e308},
        {"level": "red", "rule_id": "R2", "category": "clearance",
         "x_mm": -1e308, "y_mm": 0},
        {"level": "red", "rule_id": "R3", "category": "clearance",
         "x_mm": 1e308, "y_mm": 1e308, "detail": "same coord"},
    ]
    out = drc_bridge.dedupe_findings(fs)
    assert len(out) == 2, out
    assert {f["rule_id"] for f in out} == {"R1", "R2"}, out
