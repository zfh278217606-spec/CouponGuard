"""v1.22：Q34 真实工程声明层缺口——enig_area_ratio / impedance /
via_in_pad 补录（dot 16:03 残余）。

dot：v1.15/v1.21 新增沉金面积必需条件，但真实工程没有合法
--enig-area-ratio / TOML / MCP 入口（实 RP2350 ENIG 缺面积灰、CLI
该 flag exit 2）；阻抗/via 也无声明层。v1.22 把三项加入订单补录
CLAIM_FIELDS（CLI > --order-config > 输入；缺失不新增灰灯）：
  enig_area_ratio 0–100（CLI 另收 "15%"/"15%" 文本）；
  impedance / via_in_pad 布尔（CLI 文本 true/false，TOML/MCP 严格布尔）。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import mcp_server  # noqa: E402

ENIG = {"width_mm": 60, "height_mm": 40, "layers": 2,
        "solder_mask": "green", "surface_finish": "ENIG",
        "board_thickness_mm": 1.6, "quantity": 5, "is_panel": False,
        "eda_native": True, "components": [{"package": "0402"}]}
OSP = dict(ENIG, surface_finish="OSP")
PROJECT = ROOT / "tests" / "fixtures" / "synthetic-demo"


def _cli(path, *extra):
    return subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(path), *extra],
        capture_output=True, text=True, encoding="utf-8", timeout=90)


def _cue(stdout, rid):
    lines = [l for l in stdout.splitlines() if rid in l]
    return lines[0] if lines else ""


def test_cli_enig_area_ratio_flag(tmp_path):
    p = Path(tmp_path) / "b.json"
    p.write_text(json.dumps(ENIG, ensure_ascii=False), encoding="utf-8")
    miss = _cli(p, "--coupon", "enig")
    assert miss.returncode == 3 and "⚪ [COUPON-ENIG]" in miss.stdout
    ok = _cli(p, "--coupon", "enig", "--enig-area-ratio", "10")
    assert ok.returncode == 0, ok.stdout[-300:]
    assert "🟢 [COUPON-ENIG]" in ok.stdout
    pct = _cli(p, "--coupon", "enig", "--enig-area-ratio", "15%")
    assert pct.returncode == 0 and "🟢 [COUPON-ENIG]" in pct.stdout
    over = _cli(p, "--coupon", "enig", "--enig-area-ratio", "21")
    assert over.returncode == 1 and "🔴 [COUPON-ENIG]" in over.stdout
    bad = _cli(p, "--coupon", "enig", "--enig-area-ratio", "abc")
    assert bad.returncode == 2 and "0-100" in bad.stderr
    # 重复不同值同样拒绝
    dup = _cli(p, "--coupon", "enig", "--enig-area-ratio", "10",
               "--enig-area-ratio", "21")
    assert dup.returncode == 2


def test_cli_impedance_and_via_in_pad_flags(tmp_path):
    p = Path(tmp_path) / "b.json"
    p.write_text(json.dumps(OSP, ensure_ascii=False), encoding="utf-8")
    red = _cli(p, "--coupon", "osp", "--impedance", "true")
    assert red.returncode == 1 and "阻抗" in _cue(red.stdout, "COUPON-OSP")
    ok = _cli(p, "--coupon", "osp", "--impedance", "false")
    assert ok.returncode == 0
    via = _cli(p, "--coupon", "osp", "--via-in-pad", "true")
    assert via.returncode == 1
    assert "盘中孔" in _cue(via.stdout, "COUPON-OSP") or \
        "盘中孔" in _cue(via.stdout, "PCB-VIA-IN-PAD")
    ok2 = _cli(p, "--coupon", "osp", "--via-in-pad", "false")
    assert ok2.returncode == 0


def test_project_path_enig_declaration_layer():
    base = ["--mode", "pcb_only", "--surface-finish", "ENIG",
            "--solder-mask", "green", "--layers", "2",
            "--board-thickness", "1.6", "--eda-native", "true",
            "--quantity", "5", "--is-panel", "false",
            "--coupon", "enig"]
    miss = _cli(PROJECT, *base)
    assert "⚪ [COUPON-ENIG]" in miss.stdout
    assert "enig_area_ratio" in miss.stdout
    ok = _cli(PROJECT, *base, "--enig-area-ratio", "10")
    assert "🟢 [COUPON-ENIG]" in ok.stdout, ok.stdout[-400:]
    over = _cli(PROJECT, *base, "--enig-area-ratio", "21")
    assert over.returncode == 1 and "🔴 [COUPON-ENIG]" in over.stdout
    # 声明层溯源可见
    assert "CLI --enig-area-ratio" in ok.stdout


def test_toml_strict_types_for_new_fields(tmp_path):
    p = Path(tmp_path) / "b.json"
    p.write_text(json.dumps(ENIG, ensure_ascii=False), encoding="utf-8")
    head = ('solder_mask="green"\nsurface_finish="ENIG"\nlayers=2\n'
            'board_thickness_mm=1.6\nquantity=5\nis_panel=false\n'
            'eda_native=true\n')
    cfg = Path(tmp_path) / "c.toml"
    cfg.write_text(head + 'enig_area_ratio=10\n', encoding="utf-8")
    ok = _cli(p, "--order-config", str(cfg), "--coupon", "enig")
    assert ok.returncode == 0 and "🟢 [COUPON-ENIG]" in ok.stdout
    # 严格类型：字符串百分比/整数布尔/字符串布尔都不收
    for badline in ('enig_area_ratio="15%"\n', 'impedance=0\n',
                    'via_in_pad="false"\n',
                    'enig_area_ratio=120\n'):
        cfg.write_text(head + badline, encoding="utf-8")
        r = _cli(p, "--order-config", str(cfg), "--coupon", "enig")
        assert r.returncode == 2, (badline, r.returncode)


def test_mcp_new_declaration_fields_and_strict_types():
    def call(args):
        return mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "check_board", "arguments": args}}
        )["result"]

    base = {"board": dict(ENIG), "coupon": "enig", "eda_native": True,
            "quantity": 5, "is_panel": False}
    r = call(dict(base, enig_area_ratio=10))
    assert r["isError"] is False
    assert "🟢 [COUPON-ENIG]" in r["content"][0]["text"]
    r2 = call(dict(base, order_params={"enig_area_ratio": 10}))
    assert r2["isError"] is False
    assert "🟢 [COUPON-ENIG]" in r2["content"][0]["text"]
    r3 = call(dict(base, enig_area_ratio=21))
    assert r3["isError"] is False
    assert "🔴 [COUPON-ENIG]" in r3["content"][0]["text"]
    # 严格类型：字符串百分比、字符串布尔、null 均 isError
    for bad in ({"enig_area_ratio": "15%"}, {"impedance": "false"},
                {"via_in_pad": 0}, {"enig_area_ratio": None}):
        rb = call(dict(base, **bad))
        assert rb["isError"] is True, bad
    # OSP 券 + impedance true → 红
    ri = call({"board": dict(OSP), "coupon": "osp", "eda_native": True,
               "quantity": 5, "is_panel": False, "impedance": True})
    assert ri["isError"] is False
    assert "🔴 [COUPON-OSP]" in ri["content"][0]["text"]
