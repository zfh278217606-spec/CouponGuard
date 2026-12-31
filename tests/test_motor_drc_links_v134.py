"""v1.34（dot 17:31/17:32/17:34 残余 P1/安全假绿）。

1) Motor：enable.pin 必须精确 SD（缺 pin / IN 等其它引脚灰）；reset/
   external_pull 枚举严格（gibberish 等灰）；proven_disable_during_reset
   的证据须为含测量手段与读数的实测描述（declared/unknown/未测/
   gibberish/纯数字全部灰）；low+pull_up 仍灰，low+none 绿。
2) DRC：wrapper {ok:true,value:{board,result:[],errors:[真叶]}} 保留
   红明细 + 冲突灰（不再吞成绿）；未知状态 / 畸形计数 + 明确红明细
   先保留红再列元数据灰；坐标单位不跨容器借用（pos 裸 xy 不借
   position.x_mm/position.unit；pos 自身 unit 仍有效）。
3) 样本来源链接：v1.32 三样本 source_url/LICENSE_AND_SOURCE 的
   commit 改为真实 40 位 Git commit，不是 64 位文件 SHA-256。
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402
import mcp_server  # noqa: E402
import motor  # noqa: E402

LEAF = {"category": "unconnected", "message": "net A", "component": "U1"}


def _drv(**en):
    e = {"pin": "SD", "polarity": "active_low",
         "mcu_reset_pin_state": "high_z", "external_pull": "none"}
    e.update(en)
    return {"model": "IR2104", "assembly_verified": True, "enable": e}


def _en(**kw):
    return [f for f in motor.check_motor({"motor_driver": _drv(**kw)})
            if f["rule_id"] == "MOTOR-EN-DEFAULT"][0]


def test_motor_pin_enum_and_evidence_strict():
    # pin 缺失或 IN（其它引脚）→ 灰，不得拿 IN 低电平冒充 SD 禁能
    for bad_pin in (None, "IN", "HO", "COM"):
        d = _drv(mcu_reset_pin_state="low", external_pull="pull_down")
        if bad_pin is None:
            d["enable"].pop("pin", None)
        else:
            d["enable"]["pin"] = bad_pin
        f = [x for x in motor.check_motor({"motor_driver": d})
             if x["rule_id"] == "MOTOR-EN-DEFAULT"][0]
        assert f["level"] == "unknown" and "enable.pin" in f["detail"]
    # reset/pull 非法枚举（即使 proven=true 也不行）
    for kw in ({"mcu_reset_pin_state": "gibberish",
                "proven_disable_during_reset": True,
                "disable_evidence": "示波器 0-3ms SD<0.1V"},
               {"external_pull": "gibberish",
                "proven_disable_during_reset": True,
                "disable_evidence": "示波器 0-3ms SD<0.1V"},
               {"mcu_reset_pin_state": "low", "external_pull": "gibberish"}):
        f = _en(**kw)
        assert f["level"] == "unknown" and "枚举非法" in f["detail"], kw
    # 无效证据不能充当实测（declared/unknown/未测/gibberish/纯数字）
    base = {"proven_disable_during_reset": True,
            "external_pull": "pull_down"}
    for bad in ("declared", "unknown", "未测", "gibberish", "abc",
                "已声明", 10, True, []):
        f = _en(**dict(base, disable_evidence=bad))
        assert f["level"] == "unknown", (bad, f["level"], f["detail"])
        assert "实测" in f["detail"] or "disable_evidence" in f["detail"]
    # 正控：合法结构化实测证据通过（v1.38 起文本不再作为实测）；
    # low+none 绿；low+pull_up / 开漏灰
    good_ev = {"method": "oscilloscope", "probe": "SD",
               "window_start_ms": 0, "window_end_ms": 3,
               "max_voltage_v": 0.05, "low_threshold_v": 0.8,
               "high_pulse": False, "reset_or_power_up_ms": 3.0}
    f = _en(**dict(base, disable_evidence=good_ev))
    assert f["level"] == "green", f["detail"]
    # 旧文本形态（包括旧版示例）不再判绿
    for text_ev in ("示波器 0-3ms SD<0.1V",
                    "R30 10k to GND；示波器 0–3ms SD<0.1V",
                    "实测 SD=0.05V"):
        f = _en(**dict(base, disable_evidence=text_ev))
        assert f["level"] == "unknown", (text_ev, f["detail"])
    assert _en(mcu_reset_pin_state="low", external_pull="none")["level"] == "green"
    assert _en(mcu_reset_pin_state="low", external_pull="pull_up")["level"] == "unknown"
    assert _en(mcu_reset_pin_state="low",
               external_pull="open_drain")["level"] == "unknown"


def test_motor_invalid_pin_or_evidence_cli_mcp_grey():
    bad = {"motor_driver": _drv(
        pin="IN", proven_disable_during_reset=True,
        disable_evidence="declared", external_pull="pull_down")}
    res = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {"board": bad, "checks": ["motor"]}}}
    )["result"]
    assert res["isError"] is False
    txt = res["content"][0]["text"]
    assert "MOTOR-EN-DEFAULT" in txt
    import json
    payload = json.loads(txt[txt.find("{"):])
    f = [x for x in payload["findings"] if x["rule_id"] == "MOTOR-EN-DEFAULT"][0]
    assert f["level"] == "unknown" and "enable.pin" in f["detail"]
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "m.json"
        p.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(p),
             "--checks", "motor", "--json"],
            capture_output=True, text=True, encoding="utf-8", timeout=120)
        assert proc.returncode == 3, proc.stdout[-300:]
        assert "enable.pin" in proc.stdout


def test_drc_nested_wrapper_unknown_status_malformed_count_preserve_red():
    # value 内 result=[] 与 errors[真叶]：保留红 + 冲突灰，不判绿
    for raw in (
        {"ok": True, "value": {"board": "x", "result": [],
                               "errors": [LEAF]}},
        {"value": {"board": "x", "result": [], "errors": [LEAF]}},
    ):
        out = drc_bridge.normalize_official_findings(raw)
        assert sum(f["level"] == "red" for f in out) == 1, out
        assert any(f["rule_id"] == "OFFICIAL-UNCONNECTED"
                   and f["level"] == "red" for f in out)
        assert any(f["rule_id"] == "OFFICIAL-DRC-CONFLICT" for f in out)
        assert not any(f["level"] == "green" for f in out)
    # 未知状态 + 真叶：保留红再列状态灰
    out = drc_bridge.normalize_official_findings(
        {"status": "weird", "details": [LEAF]})
    assert out[0]["level"] == "red" and out[0]["rule_id"] == "OFFICIAL-UNCONNECTED"
    assert any(f["rule_id"] == "OFFICIAL-UNKNOWN" for f in out)
    # 畸形计数 + 真叶：保留红再列计数灰
    for raw in ({"count": -1, "passed": False, "details": [LEAF]},
                {"count": "x", "details": [LEAF]},
                {"state": "failed", "totalCount": 2.5,
                 "details": [LEAF]}):
        out = drc_bridge.normalize_official_findings(raw)
        assert any(f["level"] == "red"
                   and f["rule_id"] == "OFFICIAL-UNCONNECTED" for f in out)
        assert any(f["rule_id"] == "OFFICIAL-DRC-COUNT-MISMATCH"
                   for f in out)
    # CLI 聚合嵌套 wrapper：红存在 → exit 1，不是 0/3
    with tempfile.TemporaryDirectory() as td:
        drp = Path(td) / "drc.json"
        drp.write_text(__import__("json").dumps(
            {"ok": True, "value": {"board": "x", "result": [],
                                   "errors": [LEAF]}}), encoding="utf-8")
        b = {"width_mm": 60, "height_mm": 40, "layers": 2,
             "solder_mask": "green", "surface_finish": "OSP",
             "board_thickness_mm": 1.6, "quantity": 5,
             "is_panel": False, "eda_native": True,
             "components": [{"package": "0402"}]}
        bp = Path(td) / "b.json"
        bp.write_text(__import__("json").dumps(b), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(bp),
             "--official-drc-json", str(drp)],
            capture_output=True, text=True, encoding="utf-8", timeout=120)
        assert proc.returncode == 1, (proc.returncode, proc.stdout[-300:])
        assert "OFFICIAL-UNCONNECTED" in proc.stdout
        assert "OFFICIAL-DRC-CONFLICT" in proc.stdout


def test_drc_coords_no_cross_container_unit_borrow():
    def first(leaf):
        return drc_bridge.normalize_official_findings(
            {"passed": False, "details": [
                {"name": "E", "count": 1, "list": [leaf]}]})[0]
    # pos 裸 xy 不借 position.x_mm/y_mm（不同容器）
    f = first({"errorType": "Clearance", "pos": {"x": 10, "y": 20},
               "position": {"x_mm": 1.5, "y_mm": 2.5}})
    assert "x_mm" not in f and f["coordinate_raw"] == {
        "x": 10.0, "y": 20.0, "unit": "unknown"}
    # pos mil 不借 position.mm
    f = first({"errorType": "Clearance",
               "pos": {"x": 10, "y": 20, "unit": "mil"},
               "position": {"unit": "mm"}})
    assert "x_mm" not in f and f["coordinate_raw"]["unit"] == "mil"
    # pos 自身单位仍有效
    f = first({"errorType": "Clearance",
               "pos": {"x": 10, "y": 20, "unit": "mm"},
               "position": {"unit": "mil"}})
    assert (f["x_mm"], f["y_mm"]) == (10, 20)


def test_v132_sample_source_links_use_40char_commit_not_file_sha():
    import json
    import re
    reg = json.loads((ROOT / "benchmark" / "real_samples.json")
                     .read_text(encoding="utf-8"))
    commits = {
        "third-party-n20-motorhall-16da13a2":
            "16da13a2a1c991f4cd790b2522502f9303166421",
        "third-party-kraken-kit-bitpirate-main-38f81bbf":
            "38f81bbf1635eae3265a3812ff715007079bd05c",
        "third-party-ant-board-rev1-23bd5b40":
            "23bd5b4023797c49122f9223041700dcbf4c5da0",
    }
    for s in reg["samples"]:
        assert re.search(r"/tree/[0-9a-f]{40}$", s["source_url"]), s["sample_id"]
        assert re.search(r"@[0-9a-f]{40}(，|\b)", s["source"]), s["sample_id"]
        assert s["sha256"] not in s["source_url"]
        m = re.search(r"@([0-9a-f]{40})", s["source"])
        assert s["source_url"].endswith(m.group(1))
    by = {s["sample_id"]: s for s in reg["samples"]}
    for sid, commit in commits.items():
        s = by[sid]
        assert commit in s["source_url"] and s["sha256"] not in s["source_url"]
        md_path = ROOT / s["file"].replace("/" + Path(s["file"]).name, "") \
            / "LICENSE_AND_SOURCE.md"
        md = md_path.read_text(encoding="utf-8")
        assert f"提交 `{commit}`" in md, sid
        assert f"/tree/{commit}" in md
        assert f"/blob/{commit}/" in md
        # 原件 SHA 行仍保留 64 位文件 sha
        assert f"SHA-256：`{s['sha256']}`" in md
