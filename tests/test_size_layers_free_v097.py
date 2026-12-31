"""v0.97：免费打样适用范围补齐——板框尺寸下限与层数上限（官网核对）。

嘉立创《PCB免费打样规则及领券使用教程》（页面更新
2026-11-17，2026-12-31 在线核对）：
- 尺寸：长宽均 ≤10cm（长或宽小于 1cm 的板不在免费范围）→
  BRD-SIZE-MIN（10mm 下限）；BRD-SIZE-100 同步回填 verified。
- 层数：1–6 层（FR-4）→ PCB-LAYERS-6（>6 层券不可用）。
旧版只查板框上限，长或宽 <10mm 的小板判绿；7 层以上无规则
（仅 --coupon osp 券匹配时判红）。样本均为合成构造。
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import billing  # noqa: E402
import couponguard  # noqa: E402

BASE = {"name": "t", "width_mm": 100, "height_mm": 62, "layers": 2,
        "solder_mask": "green", "surface_finish": "OSP",
        "eda_native": True, "quantity": 5, "is_panel": False,
        "board_thickness_mm": 1.6,
        "components": [{"name": "R1", "package": "0402"}]}


def _f(board, rule_id):
    return [f for f in couponguard.check(board) if f["rule_id"] == rule_id]


def _run_cli(board, *args):
    with tempfile.NamedTemporaryFile("w", suffix=".json",
                                     encoding="utf-8",
                                     delete=False) as f:
        json.dump(board, f)
        path = f.name
    try:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), path, *args],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace")
    finally:
        os.unlink(path)
    payload = None
    if "{" in proc.stdout:
        try:
            payload = json.loads(proc.stdout[proc.stdout.index("{"):])
        except ValueError:
            payload = None
    return proc, payload


def test_size_min_boundaries():
    # 恰好 10mm 绿；9.99 红；两侧边界
    for w, h in ((10, 10), (10, 62), (100, 10), (100, 62)):
        f = _f(dict(BASE, width_mm=w, height_mm=h), "BRD-SIZE-MIN")
        assert len(f) == 1 and f[0]["level"] == "green", (w, h)
    for w, h in ((9.99, 62), (100, 9.99), (5, 5), (0.5, 200)):
        f = _f(dict(BASE, width_mm=w, height_mm=h), "BRD-SIZE-MIN")
        assert len(f) == 1 and f[0]["level"] == "red", (w, h)
        assert f[0]["coupon_impact"] == "voucher_void"
        assert "1cm" in f[0]["detail"]


def test_size_min_and_upper_combine():
    # 超上限板同时红：BRD-SIZE-100 + BRD-SIZE-MIN 绿（不小于 10）
    f = _f(dict(BASE, width_mm=165, height_mm=100), "BRD-SIZE-MIN")
    assert f[0]["level"] == "green"
    assert _f(dict(BASE, width_mm=165, height_mm=100),
              "BRD-SIZE-100")[0]["level"] == "red"
    # 宽高缺失/非法：BRD-SIZE-ERR 灰灯负责，下限项不重复报
    for patch in ({"width_mm": None}, {"width_mm": "x"},
                  {"height_mm": -1}, {"width_mm": True}):
        f = _f(dict(BASE, **patch), "BRD-SIZE-MIN")
        assert f == [], patch


def test_layers_max_matrix():
    for layers in (1, 2, 4, 6):
        f = _f(dict(BASE, layers=layers), "PCB-LAYERS-6")
        assert len(f) == 1 and f[0]["level"] == "green", layers
    for layers in (7, 8, 10, 32):
        f = _f(dict(BASE, layers=layers), "PCB-LAYERS-6")
        assert len(f) == 1 and f[0]["level"] == "red", layers
        assert f[0]["coupon_impact"] == "voucher_void"
    # 层数缺失/非法：PCB-BLK-2L 与入口 ORDER-PARAMS 灰灯，此处不重复
    for layers in (None, 0, -1, 2.9, "x", 99.5):
        assert _f(dict(BASE, layers=layers), "PCB-LAYERS-6") == [], layers


def test_old_false_green_now_red_via_cli():
    # 旧版 5x5mm 小板与 8 层板：修复前分别全绿/仅 --coupon 才红
    proc, payload = _run_cli(dict(BASE, width_mm=5, height_mm=5),
                             "--json")
    assert proc.returncode == 1, proc.stdout[-300:]
    levels = {f["rule_id"]: f["level"] for f in payload["findings"]}
    assert levels["BRD-SIZE-MIN"] == "red"
    assert payload["cost_breakdown"]["free_possible"] is False
    proc, payload = _run_cli(dict(BASE, layers=8), "--json")
    assert proc.returncode == 1, proc.stdout[-300:]
    levels = {f["rule_id"]: f["level"] for f in payload["findings"]}
    assert levels["PCB-LAYERS-6"] == "red"
    assert payload["cost_breakdown"]["free_possible"] is False
    # 正常 100x62 / 2 层仍 0
    proc, payload = _run_cli(dict(BASE), "--coupon", "osp", "--json")
    assert proc.returncode == 0
    assert payload["cost_breakdown"]["free_possible"] is True


def test_rule_metadata_verified():
    rules = couponguard.load_rules()["rules"]
    for rid, thr in (("BRD-SIZE-100", 100.0), ("BRD-SIZE-MIN", 10.0),
                     ("PCB-LAYERS-6", 6)):
        rule = rules[rid]
        assert rule["verified"] is True, rid
        assert rule["verified_date"] == "2026-12-31"
        assert "server_guide_65083" in rule["source_url"]
        assert rule["condition"]["threshold"] == thr, rid
        assert rule["severity"] == "red"
        assert rule["voucher_impact"] == "voucher_void"


def test_conflict_duplicate_new_rules_degrades_grey():
    txt = (ROOT / "rules.toml").read_text(encoding="utf-8")
    d = tempfile.mkdtemp()
    for rid, old, new, board in (
            ("BRD-SIZE-MIN", "threshold = 10.0", "threshold = 5.0",
             {"width_mm": 8}),
            ("PCB-LAYERS-6", "threshold = 6,", "threshold = 4,",
             {"layers": 5})):
        blk = [b for b in txt.split("[[rules]]")
               if f'rule_id = "{rid}"' in b][0]
        rp = Path(d) / f"{rid}.toml"
        rp.write_text(txt + "\n[[rules]]" + blk.replace(old, new),
                      encoding="utf-8")
        proc, payload = _run_cli(dict(BASE, **board), "--rules", str(rp),
                                 "--json")
        assert proc.returncode == 3, (rid, proc.returncode)
        hit = [f for f in payload["findings"] if f["rule_id"] == rid]
        assert hit and hit[0]["level"] == "unknown", rid


def test_non_integral_or_container_layers_never_green():
    for layers in (6.5, [8], True, "8.0x"):
        fs = couponguard.check(dict(BASE, layers=layers))
        assert not any(f["rule_id"] == "PCB-LAYERS-6"
                       and f["level"] == "green" for f in fs), layers
        assert any(f["rule_id"] == "PCB-BLK-2L"
                   and f["level"] == "unknown" for f in fs), layers


def test_jiepei_filter_and_billing():
    fs = couponguard.check(dict(BASE, width_mm=5, height_mm=62))
    kept = couponguard.filter_for_coupon(fs, "jiepei240")
    assert all(f["rule_id"] not in ("BRD-SIZE-MIN", "BRD-SIZE-100",
                                    "PCB-LAYERS-6") for f in kept)
    assert any(f["rule_id"] == "BRD-SIZE-MIN" for f in
               couponguard.filter_for_coupon(fs, "osp"))
    board = dict(BASE, layers=8)
    bill = billing.assess_smt(board, couponguard.check(board))
    assert any(line["rule_id"] == "PCB-LAYERS-6"
               and line["item"] == "PCB 打样（免费券失效）"
               for line in bill["lines"])
