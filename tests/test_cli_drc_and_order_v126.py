"""v1.26：dot 16:34/16:35 紧急 P1 与边角修复。

1) CLI --help 曾 exit 1：argparse help 里 --enig-area-ratio 的裸
   `≤20%` 被 % 格式化当格式符（unsupported format character 0xff1b）；
   现转义 %% 并测试真实 --help 输出。
2) 官方 DRC 结构边角：内层 ok:false/errors 空、status failed/
   running/count0、failed=true、passed+failedItems=2、外层 ok=false/
   value:null+findings[]、ok=true/value:null、重复错误容器内容不一致
   ——旧版空数组当完整成功假绿；现显式状态/计数一致校验，错误优先。
3) 坐标与尺寸单位：legacy 扁平显式 mil 不再误标 mm；pos 内 x_mm/
   y_mm 或 pos.unit=mm 真正按来源记 mm；裸 measured/required 标
   原始单位未声明，显式 measured_mm/unit=mm 才写 mm。
4) 旧四制造参数重复传不同值（--solder-mask red --solder-mask green、
   --board-thickness .8 --board-thickness 1.6、--layers、
   --surface-finish）exit 2；同值重复可接受。
5) MCP 顶层 layers=1 + 嵌套 order_params layers=true、板厚 1.0+
   true 旧版被 Python 相等性吞成相等假绿；现逐来源严格校验后再比较。
6) 同板 thickness 别名（board_thickness_mm=1.6 与 thickness_mm=0.8）
   冲突旧版静默取首个判绿；现灰灯 ORDER-PARAMS 不采用。
7) ENIG 沉金面积 21% + 缺 width 时旧版被缺尺寸灰遮成券灰；现已知
   超面积硬拒红优先。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import coupons  # noqa: E402
import drc_bridge  # noqa: E402
import mcp_server  # noqa: E402
import order_params  # noqa: E402

BOARD = {"width_mm": 60, "height_mm": 40, "layers": 2,
         "solder_mask": "green", "surface_finish": "OSP",
         "board_thickness_mm": 1.6, "quantity": 5,
         "is_panel": False, "eda_native": True,
         "components": [{"package": "0402"}]}


def _cli(path, *extra):
    return subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(path), *extra],
        capture_output=True, text=True, encoding="utf-8", timeout=90)


def _write(tmp, board):
    p = Path(tmp) / "b.json"
    p.write_text(json.dumps(board, ensure_ascii=False), encoding="utf-8")
    return p


def test_cli_help_works_and_shows_area_percent():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), "--help"],
        capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert proc.returncode == 0, proc.stderr[-300:]
    assert "--enig-area-ratio" in proc.stdout
    assert "≤20%" in proc.stdout
    assert "--solder-mask" in proc.stdout


def test_official_drc_state_count_conflict_not_green():
    leaf = {"type": "clearance", "message": "x"}
    cases = [
        {"passed": False, "details": [
            {"name": "E", "count": 0,
             "list": [{"ok": False, "errors": []}]}]},
        {"status": "failed", "count": 0, "errors": []},
        {"status": "running", "count": 0},
        {"failed": True, "count": 0, "findings": []},
        {"passed": True, "failedItems": 2, "details": []},
        {"ok": False, "value": None, "findings": []},
        {"ok": True, "value": None, "findings": []},
        {"errors": [{"type": "short"}],
         "findings": [{"type": "clearance"}]},
        {"errors": [leaf], "count": 0},
        {"passed": False, "failedItems": 2, "details": [
            {"name": "E", "count": 1, "list": [leaf]}]},
    ]
    for raw in cases:
        out = drc_bridge.normalize_official_findings(raw)
        assert not any(f["level"] == "green" for f in out), (raw, out)
        assert any(f["level"] == "unknown" for f in out), (raw, out)
    # 症状定位：各对应灰灯 rule_id
    f = drc_bridge.normalize_official_findings(
        {"status": "running", "count": 0})
    assert f[0]["rule_id"] == "OFFICIAL-DRC-STATUS-ERROR"
    f = drc_bridge.normalize_official_findings(
        {"passed": True, "failedItems": 2, "details": []})
    assert f[0]["rule_id"] == "OFFICIAL-DRC-COUNT-MISMATCH"
    f = drc_bridge.normalize_official_findings(
        {"errors": [{"type": "short"}],
         "findings": [{"type": "clearance"}]})
    assert f[0]["rule_id"] == "OFFICIAL-DRC-CONFLICT"
    # 明确的 passed=true + 空 details 仍绿；内容相同的多容器不冲突
    out = drc_bridge.normalize_official_findings(
        {"passed": True, "details": []})
    assert len(out) == 1 and out[0]["level"] == "green"
    out = drc_bridge.normalize_official_findings(
        {"errors": [{"type": "short"}], "findings": [{"type": "short"}]})
    assert len(out) == 1 and out[0]["rule_id"] == "OFFICIAL-SHORT"


def test_official_drc_coordinate_and_dimension_units():
    # legacy 扁平显式 mil 不再误标 mm
    out = drc_bridge.normalize_official_findings(
        [{"type": "clearance", "x": 100, "y": 200, "unit": "mil"}])
    f = out[0]
    assert "x_mm" not in f and "y_mm" not in f
    assert f["coordinate_raw"] == {"x": 100.0, "y": 200.0, "unit": "mil"}
    assert "原厂单位 mil" in f["detail"]
    # pos 内 x_mm/y_mm 与 pos.unit=mm 真正读成 mm
    for pos in ({"x_mm": 1.5, "y_mm": 2.5},
                {"x": 1.5, "y": 2.5, "unit": "mm"}):
        raw = {"passed": False, "details": [
            {"name": "E", "count": 1,
             "list": [{"errorType": "Clearance", "pos": pos}]}]}
        f = drc_bridge.normalize_official_findings(raw)[0]
        assert (f["x_mm"], f["y_mm"]) == (1.5, 2.5), pos
    # pos 裸 x/y 无单位仍标原始单位未声明、不写 mm
    raw = {"passed": False, "details": [
        {"name": "E", "count": 1, "list": [
            {"errorType": "Clearance",
             "pos": {"x": 8338.58, "y": 2557.09}}]}]}
    f = drc_bridge.normalize_official_findings(raw)[0]
    assert "x_mm" not in f
    assert f["coordinate_raw"]["unit"] == "unknown"
    # measured/required：显式 mm 或 unit=mm 才写 mm；裸值标原始单位
    f = drc_bridge.normalize_official_findings(
        [{"type": "clearance", "measured": 0.1, "required": 0.15}])[0]
    assert "实测 0.1（原始单位未声明，未换算）" in f["detail"]
    assert "要求 0.15（原始单位未声明，未换算）" in f["detail"]
    assert "实测 0.1mm" not in f["detail"]
    f = drc_bridge.normalize_official_findings(
        [{"type": "clearance", "measured_mm": 0.1,
          "required_mm": 0.15}])[0]
    assert "实测 0.1mm" in f["detail"] and "要求 0.15mm" in f["detail"]
    f = drc_bridge.normalize_official_findings(
        [{"type": "clearance", "unit": "mm", "measured": 0.1}])[0]
    assert "实测 0.1mm（单位 mm）" in f["detail"]


def test_cli_duplicate_mfg_flags_rejected_same_ok():
    with tempfile.TemporaryDirectory() as td:
        p = _write(td, BOARD)
        for args in (("--solder-mask", "red", "--solder-mask", "green"),
                     ("--surface-finish", "ENIG",
                      "--surface-finish", "OSP"),
                     ("--layers", "4", "--layers", "2"),
                     ("--board-thickness", ".8",
                      "--board-thickness", "1.6")):
            r = _cli(p, *args)
            assert r.returncode == 2, (args, r.returncode)
            assert "重复传入且取值不同" in r.stderr, r.stderr[-200:]
        # 同值重复可接受
        ok = _cli(p, "--solder-mask", "green", "--solder-mask", "green")
        assert ok.returncode == 0, ok.stdout[-300:]


def test_mcp_strict_source_types_and_null_rejected():
    def call(args):
        return mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "check_board", "arguments": args}}
        )["result"]

    base = {"board": dict(BOARD)}
    # 顶层 layers=1 + 嵌套 layers=true（1==True 旧版假绿）
    for extra in ({"layers": 1, "order_params": {"layers": True}},
                  {"board_thickness_mm": 1.0,
                   "order_params": {"board_thickness_mm": True}},
                  {"layers": None}):
        r = call(dict(base, **extra))
        assert r["isError"] is True, extra
    # 合法同值（含 2 与 2.0 归一后一致）通过且不误报冲突
    ok = call(dict(base, layers=2,
                   order_params={"layers": 2.0}))
    assert ok["isError"] is False


def test_thickness_alias_conflict_grey_and_enig_area_red_priority(tmp_path):
    # 同板别名冲突：不采用、ORDER-PARAMS 灰、券不绿
    eff, prov, findings = order_params.resolve_order_params(
        dict(BOARD, board_thickness_mm=1.6, thickness_mm=0.8))
    op = findings[0]
    assert op["rule_id"] == "ORDER-PARAMS" and op["level"] == "unknown"
    assert "板厚别名冲突" in op["detail"]
    assert eff["board_thickness_mm"] is None
    assert prov["board_thickness_mm"]["value"] is None
    assert coupons.match_coupon(eff, "osp")["level"] == "unknown"
    # 别名同值可接受
    eff2, prov2, findings2 = order_params.resolve_order_params(
        dict(BOARD, board_thickness_mm=1.6, thickness_mm=1.6))
    assert findings2[0]["level"] == "green"
    assert prov2["board_thickness_mm"]["value"] == 1.6
    # CLI 实测：别名冲突 exit 3 不假绿
    p = _write(tmp_path, dict(BOARD, board_thickness_mm=1.6,
                              thickness_mm=0.8))
    r = _cli(p, "--coupon", "osp")
    assert r.returncode == 3, r.stdout[-300:]
    assert "板厚别名冲突" in r.stdout
    assert "🟢 [COUPON-OSP]" not in r.stdout
    # ENIG 21% + 缺 width/height：已知超面积红优先于缺尺寸灰
    enig = {"layers": 2, "solder_mask": "green",
            "surface_finish": "ENIG", "board_thickness_mm": 1.6,
            "quantity": 5, "is_panel": False, "eda_native": True,
            "enig_area_ratio": 21}
    f = coupons.match_coupon(enig, "enig")
    assert f["level"] == "red" and "沉金面积 21%" in f["detail"]
    # 缺宽 + 面积 10（合规）仍按缺尺寸灰
    f2 = coupons.match_coupon(dict(enig, enig_area_ratio=10), "enig")
    assert f2["level"] == "unknown" and "width_mm" in f2["detail"]
