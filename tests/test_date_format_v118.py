"""v1.18：券到期日严格只认 YYYY-MM-DD（dot P2 日期格式统一）。

Python 3.11+ `date.fromisoformat` 还接受基本格式 "20271231" 与
ISO 周日期 "2027-W52-5"；旧版 apply_expiry 直接把它们当合法到期日
判绿，而文档/工单只允许 YYYY-MM-DD。v1.18 在 apply_expiry 里先
校验 10 位 YYYY-MM-DD 形态，其余（含带时间、斜杠、空串）格式非法
→ 灰灯并提示 YYYY-MM-DD；合法日期行为不变（过期红/7 天内黄）。
"""
import datetime
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import coupons  # noqa: E402
import mcp_server  # noqa: E402

BASE = {"width_mm": 60, "height_mm": 40, "layers": 2,
        "solder_mask": "green", "surface_finish": "OSP",
        "board_thickness_mm": 1.6, "quantity": 5, "is_panel": False,
        "eda_native": True, "components": [{"package": "0402"}]}
TODAY = datetime.date(2026, 12, 31)


def test_basic_and_iso_week_formats_now_grey():
    for raw in ("20271231", "2027-W52-5", "2027W525",
                "2027-12-31T00:00:00", "2027/12/31", " 20271231 "):
        f = coupons.match_coupon(dict(BASE, expiry_date=raw), "osp",
                                 today=TODAY)
        assert f["level"] == "unknown", (raw, f["level"], f["detail"])
        assert "YYYY-MM-DD" in f["detail"], raw


def test_valid_yyyy_mm_dd_unchanged():
    # 未来日期绿
    g = coupons.match_coupon(dict(BASE, expiry_date="2027-12-31"),
                             "osp", today=TODAY)
    assert g["level"] == "green"
    # 已过期红
    r = coupons.match_coupon(dict(BASE, expiry_date="2026-12-30"),
                             "osp", today=TODAY)
    assert r["level"] == "red" and "过期" in r["detail"]
    # 7 天内临期黄
    y = coupons.match_coupon(dict(BASE, expiry_date="2027-01-03"),
                             "osp", today=TODAY)
    assert y["level"] == "yellow" and "临期" in y["detail"]
    # 日历非法（13 月）仍灰
    bad = coupons.match_coupon(dict(BASE, expiry_date="2027-13-01"),
                               "osp", today=TODAY)
    assert bad["level"] == "unknown"
    # 与 _expiry_raw 字段冲突同样拦截格式非法（不覆盖已知红）
    conf = coupons.match_coupon(
        dict(BASE, expiry_date="2027-12-31", coupon_expiry_date="20271231"),
        "osp", today=TODAY)
    assert conf["level"] == "unknown"


def test_cli_and_mcp_expiry_format():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "b.json"
        p.write_text(json.dumps(BASE, ensure_ascii=False),
                     encoding="utf-8")
        bad = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(p),
             "--coupon", "osp", "--coupon-expiry", "20271231"],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert bad.returncode == 3, (bad.returncode, bad.stdout[-300:])
        assert "YYYY-MM-DD" in bad.stdout
        ok = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(p),
             "--coupon", "osp", "--coupon-expiry", "2027-12-31"],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert ok.returncode == 0, ok.stdout[-300:]
    resp = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {"board": dict(BASE), "coupon": "osp",
                                  "coupon_expiry": "2027-W52-5"}}})
    payload = json.loads(resp["result"]["content"][0]["text"])
    cue = [x for x in payload["findings"]
           if x["rule_id"] == "COUPON-OSP"][0]
    assert cue["level"] == "unknown" and "YYYY-MM-DD" in cue["detail"]
