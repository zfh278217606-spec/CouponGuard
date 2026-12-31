"""v0.95：板厚统一校验（CG023 残留）+ 免费打样板厚范围（官网核对）。

dot v0.85 CG023 报告遗留：原始 JSON/MCP board 的
board_thickness_mm = −1、0、False、banana、[]、20.1 全部
ORDER-PARAMS 绿、免费判定 true、CLI 退出码 0；0.0001 三入口
绿而候选模块自身拒。v0.95 起输入文件字段与 CLI/TOML/MCP
同口径校验（合理界 0.05–10.0mm，与 board_thickness 候选
同一口径），非法值 ORDER-PARAMS 灰灯、不采用不猜默认。

另按嘉立创《PCB免费打样规则及领券使用教程》（页面更新
2026-11-17，2026-12-31 在线核对）：免费打样板厚 0.8–1.6mm
（4 层和 6 层只能是 1.6mm 板厚）。新增规则 PCB-THICK-FREE：
2/1/3/5 层 0.8–1.6mm 绿、界外红；4/6 层仅 1.6mm 绿、其余红；
层数不在 1–6 或未知灰；未声明时由入口层 ORDER-PARAMS 灰灯，
check() 不重复报。样本均为合成构造。
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import board_thickness  # noqa: E402
import couponguard  # noqa: E402
import mcp_server  # noqa: E402
import order_params  # noqa: E402

BASE = {"name": "t", "width_mm": 100, "height_mm": 62, "layers": 2,
        "solder_mask": "green", "surface_finish": "OSP",
        "eda_native": True, "quantity": 5, "is_panel": False,
        "components": [{"name": "R1", "package": "0402"}]}
BAD_RAW = (-1, 0, False, "banana", [], {"x": 1}, 20.1, 0.0001, "1.6",
           0.049, 10.1)


def _thick_findings(board):
    return [f for f in couponguard.check(board)
            if f["rule_id"] == "PCB-THICK-FREE"]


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


def _mcp_call(args):
    resp = mcp_server.handle_request({
        "jsonrpc": "2.0", "id": 7, "method": "tools/call",
        "params": {"name": "check_board", "arguments": args}})
    res = resp["result"]
    return res["isError"], res["content"][0]["text"]


def test_thickness_bounds_single_source():
    assert couponguard.THICK_VALID_MIN_MM == \
        order_params._THICK_MIN_MM == board_thickness._MIN_MM == 0.05
    assert couponguard.THICK_VALID_MAX_MM == \
        order_params._THICK_MAX_MM == board_thickness._MAX_MM == 10.0


def test_free_range_matrix():
    # 2 层 0.8-1.6 绿；界外红
    for t in (0.8, 1.0, 1.2, 1.6):
        tf = _thick_findings(dict(BASE, board_thickness_mm=t))
        assert len(tf) == 1 and tf[0]["level"] == "green", t
        assert tf[0]["coupon_impact"] == "none"
        assert "此项合规" in tf[0]["detail"]
    for t in (0.79, 1.61, 2.0):
        tf = _thick_findings(dict(BASE, board_thickness_mm=t))
        assert len(tf) == 1 and tf[0]["level"] == "red", t
        assert tf[0]["coupon_impact"] == "voucher_void"
    # 4/6 层仅 1.6 绿，1.2 等红
    for layers in (4, 6):
        tf = _thick_findings(dict(BASE, layers=layers,
                                  board_thickness_mm=1.6))
        assert tf[0]["level"] == "green", layers
        for t in (0.8, 1.2, 1.59, 1.61):
            tf = _thick_findings(dict(BASE, layers=layers,
                                      board_thickness_mm=t))
            assert tf[0]["level"] == "red", (layers, t)
            assert "4 层和 6 层只能 1.6mm" in tf[0]["detail"]
    # 1/3/5 层按 0.8-1.6 区间
    for layers in (1, 3, 5):
        assert _thick_findings(dict(BASE, layers=layers,
                                    board_thickness_mm=1.2))[0]["level"] \
            == "green", layers
    # 层数 8 或未知/非法：灰灯不冒充
    for layers in (8, 0, "x", None):
        tf = _thick_findings(dict(BASE, layers=layers,
                                  board_thickness_mm=1.6))
        assert tf[0]["level"] == "unknown", layers


def test_missing_and_invalid_thickness_in_check():
    # 未声明：check() 不重复报（入口层 ORDER-PARAMS 负责灰灯）
    assert _thick_findings(dict(BASE)) == []
    # 显式空值：灰灯
    tf = _thick_findings(dict(BASE, board_thickness_mm=None))
    assert tf[0]["level"] == "unknown"
    # 非法/超合理界：灰灯（不是绿也不是红）
    for bad in BAD_RAW:
        tf = _thick_findings(dict(BASE, board_thickness_mm=bad))
        assert len(tf) == 1 and tf[0]["level"] == "unknown", bad
        assert tf[0]["coupon_impact"] == "unknown"


def test_raw_invalid_order_params_grey_not_green():
    for bad in BAD_RAW:
        eff, prov, findings = order_params.resolve_order_params(
            dict(BASE, board_thickness_mm=bad))
        op = [f for f in findings if f["rule_id"] == "ORDER-PARAMS"][0]
        assert op["level"] == "unknown", bad
        assert "非法" in op["detail"]
        assert prov["board_thickness_mm"]["source"].startswith(
            "输入文件（值非法"), bad
    # 合法 1.6/0.8 仍绿、溯源为输入文件
    for good in (1.6, 0.8, 1.0):
        eff, prov, findings = order_params.resolve_order_params(
            dict(BASE, board_thickness_mm=good))
        assert findings[0]["level"] == "green", good
        assert prov["board_thickness_mm"]["source"] == "输入文件"
        assert eff["board_thickness_mm"] == good


def test_cli_raw_invalid_thickness_exit3_not_free():
    for bad in (-1, 0.0001, False, "banana", 20.1):
        proc, payload = _run_cli(
            dict(BASE, board_thickness_mm=bad), "--coupon", "osp", "--json")
        assert proc.returncode == 3, (bad, proc.stdout[-300:])
        assert payload["cost_breakdown"]["free_possible"] is None, bad
        levels = {f["rule_id"]: f["level"] for f in payload["findings"]}
        assert levels["ORDER-PARAMS"] == "unknown", bad
        assert levels["PCB-THICK-FREE"] == "unknown", bad


def test_cli_thickness_free_range_exit_codes():
    # 4 层 1.2：板厚项红灯 → 退出码 1、free_possible False
    proc, payload = _run_cli(
        dict(BASE, layers=4, board_thickness_mm=1.2), "--coupon", "osp",
        "--json")
    assert proc.returncode == 1
    assert payload["cost_breakdown"]["free_possible"] is False
    tf = [f for f in payload["findings"]
          if f["rule_id"] == "PCB-THICK-FREE"]
    assert [f["level"] for f in tf] == ["red"]
    # 4 层 1.6 与 2 层 1.2：绿、退出码 0
    for board in (dict(BASE, layers=4, board_thickness_mm=1.6),
                  dict(BASE, board_thickness_mm=1.2)):
        proc, payload = _run_cli(board, "--coupon", "osp", "--json")
        assert proc.returncode == 0, board["layers"]
        assert payload["cost_breakdown"]["free_possible"] is True


def test_cli_explicit_flag_bounds_exit2():
    with tempfile.NamedTemporaryFile("w", suffix=".json",
                                     encoding="utf-8",
                                     delete=False) as f:
        json.dump(BASE, f)
        path = f.name
    try:
        for val, rc in (("0.0001", 2), ("20.1", 2), ("0.049", 2),
                        ("10.1", 2), ("1.6", 0), ("0.05", 1)):
            proc = subprocess.run(
                [sys.executable, str(ROOT / "couponguard.py"), path,
                 "--board-thickness", val],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace")
            assert proc.returncode == rc, (val, proc.returncode,
                                           proc.stderr[-200:])
    finally:
        os.unlink(path)


def test_mcp_board_invalid_thickness_grey_top_level_error():
    err, text = _mcp_call({"board": dict(BASE, board_thickness_mm=-1)})
    assert not err
    payload = json.loads(text)
    assert payload["has_unknown"] is True
    assert payload["verdict"] == "unknown"
    for bad in (0.0001, 20.1, 0.049):
        err, text = _mcp_call({"board": dict(BASE),
                               "board_thickness_mm": bad})
        assert err and "下单参数错误" in text, bad
    schema = [t for t in mcp_server._TOOLS
              if t["name"] == "check_board"][0]["inputSchema"]
    prop = schema["properties"]["board_thickness_mm"]
    assert prop["minimum"] == 0.05 and prop["maximum"] == 10


def test_rule_metadata_and_jiepei_filter():
    rs = couponguard.load_rules()
    rule = rs["rules"]["PCB-THICK-FREE"]
    assert rule["condition"]["threshold"] == [0.8, 1.6]
    assert rule["verified"] is True
    assert "server_guide_65083" in rule["source_url"]
    assert rule["effective_from"] == "2026-12-31"
    fs = [{"rule_id": "PCB-THICK-FREE", "level": "red"},
          {"rule_id": "ORDER-PARAMS", "level": "unknown"}]
    assert [f["rule_id"] for f in
            couponguard.filter_for_coupon(fs, "jiepei600")] == \
        ["ORDER-PARAMS"]
    assert len(couponguard.filter_for_coupon(fs, "osp")) == 2


def test_bad_threshold_greys_whole_ruleset(tmp_path):
    text = (ROOT / "rules.toml").read_text(encoding="utf-8")
    assert "threshold = [0.8, 1.6]" in text
    for bad in ("[1.6, 0.8]", "[0.8]", '[0.8, "x"]', "[0, 1.6]", "0.8"):
        p = tmp_path / "r.toml"
        p.write_text(text.replace("threshold = [0.8, 1.6]",
                                  f"threshold = {bad}"), encoding="utf-8")
        rs = couponguard.load_rules(p)
        assert rs["error"], bad
        results = couponguard.check(dict(BASE, board_thickness_mm=1.6),
                                    rules=p)
        assert [r["rule_id"] for r in results] == ["RULES-LOAD-ERR"]
