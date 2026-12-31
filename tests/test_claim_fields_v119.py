"""v1.19：真实工程/JSON 输入的订单补录声明（dot 15:33 Q28 未关闭项）。

真实 .epro/.eprj3 路径输入不含数量/拼板/上月实付/发货/原生等订单字段，
旧版 CLI 只有 4 个下单参数（阻焊/工艺/层数/板厚）、--order-config 与
MCP 也拒这些键，导致真实工程永远停在「缺数量/拼板/发货」灰灯或券不
可判。v1.19 新增订单补录字段（CLI > --order-config > 输入文件）：
  quantity / is_panel / prior_month_paid_cny / prior_month_shipped /
  eda_native
对应 CLI：--quantity --is-panel --prior-paid --prior-shipped --eda-native；
MCP：顶层或 order_params 对象同名键；取值非法/冲突 exit 2 / isError；
未提供不新增灰灯（保持原语义）。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import mcp_server  # noqa: E402

BASE = {"width_mm": 60, "height_mm": 40, "layers": 2,
        "solder_mask": "green", "surface_finish": "OSP",
        "board_thickness_mm": 1.6, "components": [{"package": "0402"}]}
PROJECT = ROOT / "tests" / "fixtures" / "synthetic-demo"


def _cli(input_path, *extra):
    return subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(input_path),
         *extra], capture_output=True, text=True, encoding="utf-8",
        timeout=90)


def _json_file(tmp_path, board):
    p = Path(tmp_path) / "b.json"
    p.write_text(json.dumps(board, ensure_ascii=False), encoding="utf-8")
    return p


def test_cli_claims_make_coupon_decidable(tmp_path):
    p = _json_file(tmp_path, BASE)
    # 缺数量/拼板/原生：券灰 exit 3
    miss = _cli(p, "--coupon", "osp")
    assert miss.returncode == 3, miss.stdout[-300:]
    # 补录后券绿 exit 0
    ok = _cli(p, "--coupon", "osp", "--quantity", "5",
              "--is-panel", "false", "--eda-native", "true")
    assert ok.returncode == 0, ok.stdout[-300:]
    line = [l for l in ok.stdout.splitlines() if "COUPON-OSP" in l][0]
    assert "🟢" in line and "5 片" in line
    # is_panel=true → 券红
    red = _cli(p, "--coupon", "osp", "--quantity", "5",
               "--is-panel", "true", "--eda-native", "true")
    assert red.returncode == 1
    assert any("拼板" in l and "COUPON-OSP" in l and "🔴" in l
               for l in red.stdout.splitlines())


def test_cli_real_project_path_claims(tmp_path):
    # 真实工程目录（fixture synthetic-demo，pcb_only 跳过 SMT BGA 红）
    base = ["--mode", "pcb_only", "--surface-finish", "OSP",
            "--solder-mask", "green", "--layers", "2",
            "--board-thickness", "1.6"]
    miss = _cli(PROJECT, *base, "--coupon", "osp")
    assert miss.returncode == 3, miss.stdout[-400:]
    assert "⚪ [COUPON-OSP]" in miss.stdout
    ok = _cli(PROJECT, *base, "--coupon", "osp", "--quantity", "5",
              "--is-panel", "false", "--eda-native", "true")
    # fixture 无 pads/vias 几何 → PCB-VIA-IN-PAD 仍灰 exit 3；
    # 关键：券种自身由灰转绿，不再因缺数量/拼板/原生被卡
    assert ok.returncode == 3, ok.stdout[-500:]
    assert "🟢 [COUPON-OSP]" in ok.stdout
    assert "⚪ [COUPON-OSP]" not in ok.stdout
    # 非原生 + 上月已发货实付 25 → 通用券绿；未发货 → 红
    g = _cli(PROJECT, *base, "--coupon", "general", "--quantity", "5",
             "--is-panel", "false", "--eda-native", "false",
             "--prior-paid", "25", "--prior-shipped", "true")
    assert "🟢 [COUPON-GENERAL]" in g.stdout, g.stdout[-400:]
    g2 = _cli(PROJECT, *base, "--coupon", "general", "--quantity", "5",
              "--is-panel", "false", "--eda-native", "false",
              "--prior-paid", "25", "--prior-shipped", "false")
    assert g2.returncode == 1
    assert "🔴 [COUPON-GENERAL]" in g2.stdout


def test_order_config_carries_claims_and_cli_overrides(tmp_path):
    p = _json_file(tmp_path, BASE)
    cfg = Path(tmp_path) / "order.toml"
    cfg.write_text('solder_mask = "green"\nsurface_finish = "OSP"\n'
                   'layers = 2\nboard_thickness_mm = 1.6\n'
                   'quantity = 5\nis_panel = true\n'
                   'eda_native = true\n', encoding="utf-8")
    red = _cli(p, "--order-config", str(cfg), "--coupon", "osp")
    assert red.returncode == 1 and "🔴 [COUPON-OSP]" in red.stdout
    ok = _cli(p, "--order-config", str(cfg), "--coupon", "osp",
              "--is-panel", "false")
    assert ok.returncode == 0 and "🟢 [COUPON-OSP]" in ok.stdout
    # 配置含未知键仍 exit 2；非法取值 exit 2
    bad = Path(tmp_path) / "bad.toml"
    bad.write_text('qty_typo = 5\n', encoding="utf-8")
    assert _cli(p, "--order-config", str(bad)).returncode == 2
    for flag in (("--quantity", "0"), ("--is-panel", "maybe"),
                 ("--prior-paid", "-1"), ("--prior-shipped", "2"),
                 ("--eda-native", "yesno")):
        r = _cli(p, *flag)
        assert r.returncode == 2, (flag, r.returncode, r.stderr[-200:])


def test_mcp_claims_top_level_nested_and_conflicts(tmp_path):
    def call(args):
        resp = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "check_board", "arguments": args}})
        return resp["result"]

    r = call({"board": dict(BASE), "coupon": "osp",
              "quantity": 5, "is_panel": False, "eda_native": True,
              "mode": "pcb_only"})
    assert r["isError"] is False
    payload = json.loads(r["content"][0]["text"])
    cue = [x for x in payload["findings"]
           if x["rule_id"] == "COUPON-OSP"][0]
    assert cue["level"] == "green", cue["detail"]
    assert payload["cost_breakdown"]["free_possible"] is True
    # 嵌套 order_params 写法等价
    r2 = call({"board": dict(BASE), "coupon": "osp",
               "order_params": {"quantity": 5, "is_panel": False,
                                "eda_native": True}})
    assert r2["isError"] is False
    assert "🟢 [COUPON-OSP]" in r2["content"][0]["text"]
    # 顶层与嵌套冲突 → isError
    r3 = call({"board": dict(BASE), "coupon": "osp", "quantity": 5,
               "order_params": {"quantity": 6},
               "is_panel": False, "eda_native": True})
    assert r3["isError"] is True and "冲突" in r3["content"][0]["text"]
    # 非法值/未知嵌套键 → isError
    r4 = call({"board": dict(BASE), "quantity": 0})
    assert r4["isError"] is True
    r5 = call({"board": dict(BASE), "order_params": {"qty": 5}})
    assert r5["isError"] is True and "未知键" in r5["content"][0]["text"]
    # MCP path（真实工程目录）补录
    r6 = call({"path": str(PROJECT), "mode": "pcb_only",
               "solder_mask": "green", "surface_finish": "OSP",
               "layers": 2, "board_thickness_mm": 1.6,
               "quantity": 5, "is_panel": False, "eda_native": True,
               "coupon": "osp"})
    assert r6["isError"] is False, r6["content"][0]["text"][-300:]
    assert "🟢 [COUPON-OSP]" in r6["content"][0]["text"]
