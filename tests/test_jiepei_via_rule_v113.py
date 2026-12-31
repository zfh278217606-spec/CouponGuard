"""v1.13：捷配券不再借用嘉立创盘中孔规则判红（dot 14:46 反例）。

PCB-VIA-IN-PAD（含 CANDIDATE/FILL 提示）来自嘉立创 2026-12-16 /
2026-12-22 公告，只适用于嘉立创板；捷配券没有对应规则。旧版
filter_for_coupon 只滤 JLC_ONLY_RULE_IDS 里的其他规则，2 层
via_in_pad=true 的捷配 240 板被嘉立创盘中孔规则判红（假红）。
v1.13 把三个盘中孔规则 id 加入 JLC_ONLY_RULE_IDS：捷配判定丢弃；
不带券的嘉立创检查仍照旧保留该红灯。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import couponguard  # noqa: E402
import mcp_server  # noqa: E402

BOARD = {"width_mm": 60, "height_mm": 40, "layers": 2,
         "solder_mask": "green", "surface_finish": "OSP",
         "board_thickness_mm": 1.6, "quantity": 5, "panelization": False,
         "via_in_pad": True, "material": "FR4",
         "coupons_used_this_month": 0, "enterprise": False,
         "order_amount_cny": 200, "board_category": "normal",
         "expiry_date": "2027-12-31",
         "components": [{"package": "0402"}]}


def test_filter_drops_via_rules_only_for_jiepei():
    findings = [
        {"rule_id": "PCB-VIA-IN-PAD", "level": "red"},
        {"rule_id": "PCB-VIA-IN-PAD-CANDIDATE", "level": "unknown"},
        {"rule_id": "PCB-VIA-IN-PAD-FILL", "level": "yellow"},
        {"rule_id": "ERC-PIN-001", "level": "unknown"},
        {"rule_id": "BRD-SIZE-100", "level": "red"},
    ]
    for cid in ("jiepei240", "jiepei400", "jiepei600", "JIEPEI400"):
        kept = couponguard.filter_for_coupon(findings, cid)
        assert [f["rule_id"] for f in kept] == ["ERC-PIN-001"], cid
    # 嘉立创券不滤盘中孔规则
    for cid in ("osp", "enig", "general"):
        kept = couponguard.filter_for_coupon(findings, cid)
        assert "PCB-VIA-IN-PAD" in [f["rule_id"] for f in kept], cid


def test_jiepei240_cli_no_jlc_via_red():
    # 不带券：嘉立创检查仍报盘中孔红（2 层收费服务项）
    fs = couponguard.check(dict(BOARD))
    via = [f for f in fs if f["rule_id"] == "PCB-VIA-IN-PAD"]
    assert via and via[0]["level"] == "red"
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "board.json"
        p.write_text(json.dumps(BOARD, ensure_ascii=False),
                     encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(p),
             "--coupon", "jiepei240"],
            capture_output=True, text=True, encoding="utf-8",
            timeout=60)
        assert proc.returncode == 0, proc.stdout[-400:]
        assert "COUPON-JIEPEI240" in proc.stdout
        assert "VIA-IN-PAD" not in proc.stdout


def test_mcp_jiepei240_drops_via_rule_and_not_false_red():
    resp = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {"board": dict(BOARD),
                                  "coupon": "jiepei240"}}})
    payload = json.loads(resp["result"]["content"][0]["text"])
    ids = [f["rule_id"] for f in payload["findings"]]
    assert "PCB-VIA-IN-PAD" not in ids
    assert "COUPON-JIEPEI240" in ids
    cue = [f for f in payload["findings"]
           if f["rule_id"] == "COUPON-JIEPEI240"][0]
    assert cue["level"] == "green"
    assert payload["cost_breakdown"]["free_possible"] is True
    assert payload["cost_breakdown"]["voucher_void_count"] == 0
    # 同一板不带券：嘉立创检查仍见盘中孔红
    resp2 = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {"board": dict(BOARD)}}})
    payload2 = json.loads(resp2["result"]["content"][0]["text"])
    via = [f for f in payload2["findings"]
           if f["rule_id"] == "PCB-VIA-IN-PAD"]
    assert via and via[0]["level"] == "red"
