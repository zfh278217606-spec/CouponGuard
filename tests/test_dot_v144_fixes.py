"""v1.44（dot 18:31/18:32 P1/P0 修复）：

1. MOTOR-EN-DEFAULT：结构化证据 method 仅接受 oscilloscope/示波器；
   unknown/未测/simulation/not measured/multimeter 不再判绿，全部灰灯。
2. 官方 DRC JSON（CLI/MCP 文件/内联）统一严格解析：重复键、NaN/
   Infinity、null/标量顶层全拒绝；MCP 显式 null 不再因 args.get 跳过。
3. epru2 板框：开放单线/不闭合/含 ARC 未完整展开 → BRD-SIZE-ERR 灰灯；
   epro2 layer 7 是 TOP_PASTE_MASK 不再当板框；仅闭合 R/闭合链可用。
4. 单个新版 .epru 日志直接解析（不再 documents=0 却宣称支持）。
"""
import hashlib
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402
import mcp_server  # noqa: E402
import motor  # noqa: E402

BOARD = {"width_mm": 60, "height_mm": 40, "layers": 2,
         "solder_mask": "green", "surface_finish": "OSP",
         "board_thickness_mm": 1.6, "quantity": 5,
         "is_panel": False, "eda_native": True}


def _en(ev):
    drv = {"model": "IR2104", "assembly_verified": True, "enable": {
        "pin": "SD", "polarity": "active_low",
        "mcu_reset_pin_state": "high_z", "external_pull": "pull_down",
        "proven_disable_during_reset": True, "disable_evidence": ev}}
    return [x for x in motor.check_motor({"motor_driver": drv})
            if x["rule_id"] == "MOTOR-EN-DEFAULT"][0]


def test_motor_method_must_be_oscilloscope():
    good = {"probe": "SD", "window_start_ms": 0, "window_end_ms": 3,
            "max_voltage_v": 0.05, "low_threshold_v": 0.8,
            "high_pulse": False, "reset_or_power_up_ms": 3.0}
    for m in ("oscilloscope", "示波器"):
        f = _en(dict(good, method=m))
        assert f["level"] == "green", (m, f["detail"])
        assert "结构化证据" in f["detail"]
        assert "用户声明" in f["detail"] and "非独立实测" in f["detail"]
        assert "窗口覆盖声明时长" in f["detail"]
        assert "非完整硬件安全认证" in f["detail"]
    for m in ("unknown", "未测", "simulation", "not measured",
              "multi-meter", "multimeter", "万用表", "declared", "scope",
              "", None, True, 10):
        f = _en(dict(good, method=m))
        assert f["level"] == "unknown", (m, f["level"])
        assert "示波器" in f["detail"] or "method" in f["detail"]


def _mcp_call(args, roots=None):
    r = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board", "arguments": args}},
        allowed_roots=roots)
    return r["result"]


def test_official_drc_strict_json_cli_and_mcp():
    cases = {
        "dup_passed": '{"passed": false, "passed": true, "details": []}',
        "dup_result": '{"result": [{"category": "unconnected"}], '
                      '"result": []}',
        "dup_status": '{"status": "failed", "status": "passed"}',
        "null": "null",
        "scalar_true": "true",
        "scalar_num": "42",
        "scalar_str": '"anonymous"',
        "nan": '{"ok": true, "value": NaN}',
        "inf": '{"ok": true, "value": Infinity}',
    }
    with tempfile.TemporaryDirectory() as td:
        bp = Path(td) / "b.json"
        bp.write_text(json.dumps(BOARD), encoding="utf-8")
        for name, text in cases.items():
            dp = Path(td) / (name + ".json")
            dp.write_text(text, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "couponguard.py"), str(bp),
                 "--official-drc-json", str(dp), "--json"],
                capture_output=True, text=True, encoding="utf-8",
                timeout=120)
            assert proc.returncode == 2, (name, proc.returncode,
                                          proc.stdout[-150:])
            assert "官方 DRC 结果 JSON 读取失败" in proc.stderr, name
            assert "free_possible\": true" not in proc.stdout, name
            res = _mcp_call({"board": BOARD, "official_drc_json": str(dp)},
                            roots=[td])
            assert res["isError"] is True, (name, res)
            assert "官方 DRC 结果 JSON 读取失败" in \
                res["content"][0]["text"], name
        # MCP 内联存在参数：null/bool/数字/NaN 全部 isError，不跳过
        for val in (None, True, 42, "", "   ", float("nan"),
                    float("inf")):
            res = _mcp_call({"board": BOARD, "official_drc_json": val})
            assert res["isError"] is True, (val, res)
        # 合法对象仍工作（空数组/空对象）
        for val in ({}, []):
            res = _mcp_call({"board": BOARD, "official_drc_json": val})
            assert not res.get("isError"), (val, res)
        # RPC 原始 JSON：NaN/Infinity 与重复键应 -32700
        for line in ('{"jsonrpc":"2.0","id":1,"method":"tools/call",'
                     '"params":{"name":"check_board","arguments":'
                     '{"board":{"width_mm":60,"height_mm":40,"layers":2},'
                     '"official_drc_json":{"aux":NaN}}}}',
                     '{"jsonrpc":"2.0","id":1,"method":"tools/call",'
                     '"params":{"name":"check_board","arguments":'
                     '{"board":{"width_mm":60,"height_mm":40,"layers":2},'
                     '"official_drc_json":{"aux":Infinity}}}}'):
            out = io.StringIO()
            mcp_server.serve(stdin=io.StringIO(line + "\n"), stdout=out)
            resp = json.loads(out.getvalue().splitlines()[0])
            assert resp["error"]["code"] == -32700, resp


def test_outline_open_arc_layer7_and_standalone_epru2():
    def doc(paths, fmt="epru2-log", layer=11):
        return {"kind": "pcb", "path": "p", "format": fmt,
                "_records": [{"type": "POLY", "line_no": 1,
                              "inner": {"layerId": layer, "path": p}}
                             for p in paths]}
    # 开放单线：拒，不把包围盒当板框
    w = []
    assert eprj3_parser._extract_outline(
        [doc([[0, 0, "L", 3000, 2000]])], w) is None
    assert any("开放" in x["message"] for x in w)
    # 含 ARC 的板框：拒（弧极值未展开）
    w = []
    assert eprj3_parser._extract_outline(
        [doc([[-500, -500, "L", 1500, -500, 1500, 1500, -500, 1500,
               -500, -500],
              [0, 0, "ARC", 10, 100, 0]])], w) is None
    assert any("ARC" in x["message"] for x in w)
    # epro2 layer 7 是 TOP_PASTE_MASK，不再当板框
    assert eprj3_parser._extract_outline(
        [doc([["R", 0, 0, 1000, 1000, 0, 0]], layer=7)], []) is None
    # 旧 legacy layer 7 兼容仍在
    out7 = eprj3_parser._extract_outline(
        [doc([["R", 0, 0, 1000, 1000, 0, 0]], fmt=None, layer=7)], [])
    assert out7 and abs(out7["width_mm"] - 25.4) < 1e-9
    # 闭合 L 链可用
    out = eprj3_parser._extract_outline(
        [doc([[0, 0, "L", 1000, 0, 1000, 1000, 0, 1000, 0, 0]])], [])
    assert out and abs(out["width_mm"] - 25.4) < 1e-9
    # 单独新版 .epru 直接解析（不再 documents=0）
    with tempfile.TemporaryDirectory() as td:
        ep = Path(td) / "standalone.epru"
        head = '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|\n'
        rect = ('{"type":"POLY","ticket":2,"id":"o1"}||'
                '{"layerId":11,"path":["R",0,0,1000,1000,0,0]}|\n')
        ep.write_text(head + rect, encoding="utf-8")
        ir = eprj3_parser.parse_project(ep)
        assert ir["stats"]["epru2_documents"] == 1
        assert len(ir["documents"]) == 1
        assert abs(ir["board"]["width_mm"] - 25.4) < 1e-9
        # 单独 .epru 开放单线：CLI 板框灰灯，不绿
        op = Path(td) / "openline.epru"
        openline = ('{"type":"POLY","ticket":2,"id":"o1"}||'
                    '{"layerId":11,"path":[0,0,"L",3000,2000]}|\n')
        op.write_text(head + openline, encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(op),
             "--json"], capture_output=True, text=True, encoding="utf-8",
            timeout=120)
        assert proc.returncode == 3, proc.returncode
        i = proc.stdout.find('{\n  "findings"')
        pl = json.loads(proc.stdout[i:])
        brd = [x for x in pl["findings"]
               if x["rule_id"].startswith("BRD-SIZE")]
        assert len(brd) == 1 and brd[0]["rule_id"] == "BRD-SIZE-ERR"
        assert brd[0]["level"] == "unknown"
        assert not any(x["level"] == "green" and
                       x["rule_id"].startswith("BRD-SIZE")
                       for x in pl["findings"])
