"""v1.27：板框宽高人工声明层（dot 16:34 残余 Q41/Q42）。

真实工程提取缺宽高时旧版 flags/TOML/MCP 六探针全拒，人工明知实际
尺寸也无法声明，券永远灰。本版加独立声明入口（--width-mm /
--height-mm、order-config TOML width_mm/height_mm、MCP 顶层或
order_params 对象），严格数值 0<值<=10000mm，来源写入
ORDER-CLAIMS，不伪造工程解析、不改原件；与板框几何候选冲突由
BRD-OUTLINE-CANDIDATE 报黄（不取较小者冒充）；覆盖输入文件旧值
时溯源显式标出。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import board_outline  # noqa: E402
import couponguard  # noqa: E402
import mcp_server  # noqa: E402
import order_params  # noqa: E402

BASE = {"layers": 2, "solder_mask": "green", "surface_finish": "OSP",
        "board_thickness_mm": 1.6, "quantity": 5, "is_panel": False,
        "eda_native": True, "components": [{"package": "0402"}]}
REAL = ROOT / "benchmark" / "samples" / "rp2350-test-4df05174" / "RP2350.epro"


def _run(path, *extra):
    return subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(path), *extra],
        capture_output=True, text=True, encoding="utf-8", timeout=120)


def _json_findings(stdout):
    i = stdout.find('{\n  "findings"')
    if i < 0:
        i = stdout.find('{"findings"')
    return json.loads(stdout[i:])["findings"]


def test_cli_width_height_unlock_coupon_with_provenance(tmp_path):
    p = tmp_path / "b.json"
    p.write_text(json.dumps(BASE), encoding="utf-8")
    r = _run(p, "--width-mm", "60", "--height-mm", "40",
             "--coupon", "osp", "--json")
    assert r.returncode == 0, r.stdout[-400:]
    fs = _json_findings(r.stdout)
    by = {f["rule_id"]: f for f in fs}
    assert by["ORDER-CLAIMS"]["level"] == "green"
    assert "板宽（mm）=60mm（CLI --width-mm）" in by["ORDER-CLAIMS"]["detail"]
    assert "板高（mm）=40mm（CLI --height-mm）" in by["ORDER-CLAIMS"]["detail"]
    assert by["BRD-SIZE-100"]["level"] == "green"
    assert by["COUPON-OSP"]["level"] == "green"
    assert "COUPON-OSP" in {f["rule_id"] for f in fs}
    # 报告文字可见人工声明来源，不冒充工程提取
    assert "人工声明" in by["ORDER-CLAIMS"]["detail"]


def test_cli_width_height_invalid_and_duplicates_rejected(tmp_path):
    p = tmp_path / "b.json"
    p.write_text(json.dumps(BASE), encoding="utf-8")
    for args in (("--width-mm", "0"), ("--width-mm", "-5"),
                 ("--height-mm", "nan"), ("--width-mm", "abc"),
                 ("--width-mm", "60", "--width-mm", "80"),
                 ("--height-mm", "40", "--height-mm", "50")):
        r = _run(p, *args)
        assert r.returncode == 2, (args, r.returncode, r.stderr[-200:])
    assert "重复传入且取值不同" in _run(
        p, "--width-mm", "60", "--width-mm", "80").stderr


def test_toml_and_mcp_width_height_entry_strict(tmp_path):
    p = tmp_path / "b.json"
    p.write_text(json.dumps(BASE), encoding="utf-8")
    cfg = tmp_path / "order.toml"
    cfg.write_text("width_mm = 60\nheight_mm = 40\n", encoding="utf-8")
    r = _run(p, "--order-config", str(cfg), "--coupon", "osp", "--json")
    assert r.returncode == 0, r.stdout[-400:]
    fs = _json_findings(r.stdout)
    assert {f["rule_id"]: f for f in fs}["COUPON-OSP"]["level"] == "green"
    # TOML 字符串/布尔被拒
    for bad in ('width_mm = "60"\n', "height_mm = true\n",
                "width_mm = 0\n"):
        cfg.write_text(bad, encoding="utf-8")
        r = _run(p, "--order-config", str(cfg))
        assert r.returncode == 2, (bad, r.returncode)

    def call(args):
        return mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "check_board", "arguments": args}}
        )["result"]

    ok = call({"board": dict(BASE), "width_mm": 60, "height_mm": 40})
    assert ok["isError"] is False, ok
    assert "板宽（mm）=60mm" in ok["content"][0]["text"]
    # 嵌套 order_params 等价
    ok2 = call({"board": dict(BASE),
                "order_params": {"width_mm": 60.0, "height_mm": 40.0}})
    assert ok2["isError"] is False
    # 严格类型/冲突
    for extra in ({"width_mm": True}, {"height_mm": "40"},
                  {"width_mm": None}, {"width_mm": 0},
                  {"width_mm": 60, "order_params": {"width_mm": 80}}):
        rr = call(dict({"board": dict(BASE)}, **extra))
        assert rr["isError"] is True, extra


def test_outline_candidate_conflict_yellow_and_override_note():
    cand = {"kind": "board_outline_candidate", "status": "candidate",
            "geometry_complete": True, "coordinate_unit": "mm",
            "candidate_only": True, "feeds_coupon": False,
            "layout_unverified": True, "unknown_reasons": [],
            "width_mm": 80.0, "height_mm": 50.0, "area_mm2": 4000.0,
            "perimeter_mm": 260.0, "point_count": 4,
            "bbox": {"min_x_mm": 0.0, "min_y_mm": 0.0,
                     "max_x_mm": 80.0, "max_y_mm": 50.0}}
    assert (board_outline.candidate_finding(cand, 60, 40) or {})[
        "level"] == "yellow"
    # 一致/转 90° 不另报
    assert board_outline.candidate_finding(cand, 80, 50) is None
    assert board_outline.candidate_finding(cand, 50, 80) is None
    # 经 check() 端到端：声明与候选冲突报黄，不取候选冒充声明值
    board = dict(BASE, width_mm=60, height_mm=40,
                 board_outline_candidate=cand)
    fs = couponguard.check(board)
    co = [f for f in fs if f["rule_id"] == "BRD-OUTLINE-CANDIDATE"]
    assert co and co[0]["level"] == "yellow"
    assert "不一致" in co[0]["detail"]
    # 覆盖输入旧值溯源显式标出，不静默
    _out, prov = order_params.resolve_claim_fields(
        dict(BASE, width_mm=100, height_mm=40),
        cli={"width_mm": 60.0, "height_mm": 40.0})
    assert "覆盖输入文件旧值 100" in prov["width_mm"]["source"]


def test_real_rp2350_declaration_unlocks_coupon_without_fake_parse():
    assert REAL.exists()
    r = _run(REAL, "--width-mm", "60", "--height-mm", "40",
             "--layers", "2", "--solder-mask", "green",
             "--surface-finish", "OSP", "--board-thickness", "1.6",
             "--quantity", "5", "--is-panel", "false",
             "--eda-native", "true", "--coupon", "osp", "--json")
    assert r.returncode == 3  # 仍有 IR/VIA/解析警告灰灯，不冒充全绿
    fs = _json_findings(r.stdout)
    by = {f["rule_id"]: f for f in fs}
    assert by["ORDER-CLAIMS"]["level"] == "green"
    assert "板宽（mm）=60mm（CLI --width-mm）" in by["ORDER-CLAIMS"]["detail"]
    assert by["BRD-SIZE-100"]["level"] == "green"
    assert by["COUPON-OSP"]["level"] == "green"
    # 不改变提取：原工程缺宽高的 BRD-SIZE-ERR 灰灯消失只因人工声明，
    # 其他灰灯（IR-COMP-UNKNOWN/VIA/解析警告）仍在
    assert "BRD-SIZE-ERR" not in by or by["BRD-SIZE-ERR"]["level"] == "unknown"
    assert by["IR-COMP-UNKNOWN"]["level"] == "unknown"
