"""v0.98：券种匹配补「单片出货（不拼板）」与「长宽 ≥1cm」官网核对。

嘉立创《PCB免费打样规则及领券使用教程》（页面更新
2026-11-17，2026-12-31 在线核对）：
- 数量 / 出货：5 片，单片出货（不拼板）；Q5 排查顺序含
  「是否选择拼板」，任一项超出券即不可用。
- 尺寸：长宽均 ≤10cm（长或宽小于 1cm 的板不在免费范围）。
旧版 OSP/沉金券匹配只查尺寸上限，声明 panelization=True
（已拼板）与 5x5mm 小板都能判绿。现：声明拼板 → 红
voucher_void；声明非法/多处冲突 → 灰；v1.09 起未声明也判灰；长或宽 <10mm → 红。
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import coupons  # noqa: E402
import couponguard  # noqa: E402

BASE = {"name": "t", "width_mm": 100, "height_mm": 62, "layers": 2,
        "solder_mask": "green", "surface_finish": "OSP",
        "eda_native": True, "quantity": 5, "board_thickness_mm": 1.6,
        "components": [{"name": "R1", "package": "0402"}]}


def _match(board, cid="osp"):
    return coupons.match_coupon(board, cid)


def test_panel_declared_true_red_voucher_void():
    for cid, fin in (("osp", "OSP"), ("enig", "ENIG")):
        for panel in (True, "2x3",
                      {"enabled": True, "rows": 1, "cols": 2},
                      {"rows": 2, "cols": 3, "separation": "vcut"}):
            f = _match(dict(BASE, surface_finish=fin,
                            panelization=panel), cid)
            assert f["level"] == "red", (cid, panel, f["detail"])
            assert f["coupon_impact"] == "voucher_void"
            assert "不拼板" in f["detail"]
    f = _match(dict(BASE, layers=6, surface_finish="OSP",
                    panelization=True), "osp")
    assert f["level"] == "red" and "不拼板" in f["detail"]


def test_panel_declared_false_green_but_missing_unknown():
    for panel in (False, "none", "single", "no",
                  {"enabled": False}, {"enabled": False, "rows": 1}):
        f = _match(dict(BASE, panelization=panel))
        assert f["level"] == "green", (panel, f["detail"])
    assert _match(dict(BASE))["level"] == "unknown"
    # is_panel=False 单一声明也放行
    assert _match(dict(BASE, is_panel=False))["level"] == "green"


def test_panel_invalid_or_conflict_grey():
    for patch in ({"panelization": "invalid"}, {"panelization": {}},
                  {"panelization": True, "is_panel": False},
                  {"panelization": {"enabled": False, "rows": 2}},
                  {"panelization": True, "panel": False}):
        f = _match(dict(BASE, **patch))
        assert f["level"] == "unknown", (patch, f["detail"])
        assert "单片出货" in f["detail"]


def test_min_size_in_coupon_match():
    for cid, fin in (("osp", "OSP"), ("enig", "ENIG")):
        for patch in ({"width_mm": 5}, {"height_mm": 9.99},
                      {"width_mm": 0.5, "height_mm": 100}):
            f = _match(dict(BASE, surface_finish=fin,
                            enig_area_ratio=10, **patch), cid)
            assert f["level"] == "red", (cid, patch)
            assert f["coupon_impact"] == "voucher_void"
            assert "1cm" in f["detail"]
        f = _match(dict(BASE, surface_finish=fin, width_mm=10,
                        height_mm=10, is_panel=False,
                        enig_area_ratio=10), cid)
        assert f["level"] in ("green", "yellow"), (cid, f["detail"])


def test_cli_panel_and_small_board_exit_and_free():
    def run(board, *args):
        with tempfile.NamedTemporaryFile("w", suffix=".json",
                                         encoding="utf-8",
                                         delete=False) as fh:
            json.dump(board, fh)
            path = fh.name
        try:
            proc = subprocess.run(
                [sys.executable, str(ROOT / "couponguard.py"), path,
                 "--json", *args],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace")
        finally:
            os.unlink(path)
        payload = json.loads(proc.stdout[proc.stdout.index("{"):])
        return proc, payload
    proc, payload = run(dict(BASE, panelization=True), "--coupon", "osp")
    assert proc.returncode == 1, proc.stdout[-300:]
    assert payload["cost_breakdown"]["free_possible"] is False
    proc, payload = run(dict(BASE, width_mm=5, height_mm=5),
                        "--coupon", "osp")
    assert proc.returncode == 1
    assert payload["cost_breakdown"]["free_possible"] is False
    proc, payload = run(dict(BASE, is_panel=False), "--coupon", "osp")
    assert proc.returncode == 0
    assert payload["cost_breakdown"]["free_possible"] is True


def test_catalog_known_conditions_updated():
    for cid in ("osp", "enig"):
        joined = "；".join(coupons.get_coupon(cid)["known_conditions"])
        assert "单片出货（不拼板）" in joined, cid
        assert "1cm" in joined, cid
