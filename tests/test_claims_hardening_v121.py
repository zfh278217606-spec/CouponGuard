"""v1.21：dot 16:03 验收新 P1（补录声明/拼板 fallback/硬拒次序）。

1. 拼板 parser 失败 fallback 删除（Q33 40/46）：enabled:false 搭配
   rows:0 / designs:2 / is_panel:true / separation:v-cut 等矛盾 dict
   不再本地猜单片，一律未知灰灯（嘉立创与捷配同用 parse_panelization）。
2. 通用券 shipped=false + 负金额：未发货硬拒红先于实付非法灰。
3. CLI 同参数重复传不同值（--quantity 6 --quantity 5、
   --prior-shipped false --prior-shipped true、--is-panel true
   --is-panel false）exit 2，不最后值覆盖；同值重复可接受。
4. MCP/TOML 逐来源类型验证后再比较：MCP 顶层合法 bool + 嵌套
   0/1/null/"false" 不再被 Python 相等性吞，isError；TOML 别名
   0 与 false 两种顺序都 exit 2（旧版 0 后 false 假绿、反序才报错）。
5. 订单补录声明溯源对外可见：CLI/MCP 报告含 ORDER-CLAIMS finding
   与 provenance，不再只藏内部 _claim_provenance。
"""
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
NOKW = {k: v for k, v in BASE.items()
        if k not in ("quantity", "is_panel", "eda_native")}


def _cli(path, *extra):
    return subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(path), *extra],
        capture_output=True, text=True, encoding="utf-8", timeout=60)


def test_panel_parser_failure_no_local_fallback():
    for panel in ({"enabled": False, "rows": 0},
                  {"enabled": False, "designs": 2},
                  {"enabled": False, "is_panel": True},
                  {"enabled": False, "separation": "v-cut"},
                  {"enabled": False, "rows": "2"},
                  {"enabled": False, "rows": "abc"}):
        f = coupons.match_coupon(dict(BASE, panel=panel), "osp")
        assert f["level"] == "unknown", (panel, f["level"])
    # 可解析单片仍绿
    for panel in ({"enabled": False}, {"enabled": False, "rows": "1"},
                  {"enabled": False, "rows": 1, "cols": 1}):
        f = coupons.match_coupon(dict(BASE, panel=panel), "osp")
        assert f["level"] == "green", (panel, f["level"], f["detail"])
    # 捷配同口径：矛盾 dict 不猜单片
    jb = dict(BASE, material="FR4", coupons_used_this_month=0,
              enterprise=False, order_amount_cny=200,
              board_category="normal", expiry_date="2027-12-31",
              panel={"enabled": False, "rows": 0})
    assert coupons.match_coupon(jb, "jiepei240")["level"] == "unknown"


def test_general_not_shipped_red_beats_invalid_paid():
    for kw in ({"prior_month_shipped": False, "prior_month_paid_cny": -1},
               {"prior_month_shipped": False, "prior_month_paid_cny": -1,
                "eda_native": False}):
        f = coupons.match_coupon(dict(BASE, **kw), "general")
        assert f["level"] == "red" and "未发货" in f["detail"], kw
    # 缺实付 + 未发货同样红
    f2 = coupons.match_coupon(dict(BASE, prior_month_shipped=False),
                              "general")
    assert f2["level"] == "red" and "未发货" in f2["detail"]
    # 未发货 + 正常实付 25 仍红
    f3 = coupons.match_coupon(
        dict(BASE, prior_month_shipped=False, prior_month_paid_cny=25),
        "general")
    assert f3["level"] == "red"


def test_cli_duplicate_claim_flags_rejected(tmp_path):
    p = Path(tmp_path) / "b.json"
    p.write_text(json.dumps(BASE, ensure_ascii=False), encoding="utf-8")
    bad = (
        ["--quantity", "6", "--quantity", "5", "--eda-native", "true",
         "--is-panel", "false"],
        ["--prior-shipped", "false", "--prior-shipped", "true",
         "--eda-native", "true", "--quantity", "5", "--is-panel", "false"],
        ["--is-panel", "true", "--is-panel", "false", "--eda-native",
         "true", "--quantity", "5"],
        ["--prior-paid", "10", "--prior-paid", "25", "--eda-native",
         "true", "--quantity", "5", "--is-panel", "false"],
        ["--eda-native", "false", "--eda-native", "true", "--quantity",
         "5", "--is-panel", "false"],
    )
    for flags in bad:
        proc = _cli(p, "--coupon", "osp", *flags)
        assert proc.returncode == 2, (flags, proc.returncode)
        assert "重复传入且取值不同" in proc.stderr and "exit" not in \
            proc.stderr.lower()
    # 同值重复可接受
    ok = _cli(p, "--coupon", "osp", "--quantity", "5", "--quantity", "5",
              "--is-panel", "false", "--is-panel", "false",
              "--eda-native", "true")
    assert ok.returncode == 0, ok.stdout[-300:]


def test_mcp_and_toml_strict_source_typing(tmp_path):
    def call(args):
        return mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "check_board", "arguments": args}}
        )["result"]

    # 顶层合法 bool + 嵌套非法 0/1/null/"false"：逐来源严格校验 → isError
    for inner in (0, 1, None, "false", "true", 5.0):
        r = call({"board": dict(NOKW), "coupon": "osp",
                  "eda_native": True, "quantity": 5,
                  "order_params": {"is_panel": inner}})
        assert r["isError"] is True, (inner, r["content"][0]["text"][:120])
    # 顶层/嵌套同合法值 OK；不同合法值冲突 isError（不比 0/False）
    ok = call({"board": dict(NOKW), "coupon": "osp", "eda_native": True,
               "quantity": 5, "is_panel": False,
               "order_params": {"is_panel": False}})
    assert ok["isError"] is False
    conf = call({"board": dict(NOKW), "coupon": "osp", "eda_native": True,
                 "quantity": 5, "is_panel": False,
                 "order_params": {"is_panel": True}})
    assert conf["isError"] is True and "冲突" in conf["content"][0]["text"]
    # quantity 浮点/布尔不收（schema integer，严格类型）
    for badq in (5.0, True, "5"):
        r = call({"board": dict(NOKW), "quantity": badq})
        assert r["isError"] is True, badq
    # TOML 别名 0 与 false 两种顺序都 exit 2（旧版 0 后 false 假绿）
    p = Path(tmp_path) / "b.json"
    p.write_text(json.dumps(NOKW, ensure_ascii=False), encoding="utf-8")
    head = ('solder_mask="green"\nsurface_finish="OSP"\nlayers=2\n'
            'board_thickness_mm=1.6\nquantity=5\neda_native=true\n'
            'is_panel=false\n')
    for order in ("shipped = 0\nprior_month_shipped = false\n",
                  "prior_month_shipped = false\nshipped = 0\n"):
        cfg = Path(tmp_path) / "c.toml"
        cfg.write_text(head + order, encoding="utf-8")
        proc = _cli(p, "--order-config", str(cfg), "--coupon", "osp")
        assert proc.returncode == 2, (order, proc.returncode,
                                      proc.stdout[-200:])


def test_claim_provenance_visible_in_cli_and_mcp(tmp_path):
    p = Path(tmp_path) / "b.json"
    p.write_text(json.dumps(NOKW, ensure_ascii=False), encoding="utf-8")
    proc = _cli(p, "--json", "--coupon", "osp", "--quantity", "5",
                "--is-panel", "false", "--eda-native", "true")
    assert proc.returncode == 0, proc.stdout[-300:]
    data = json.loads(proc.stdout[proc.stdout.index("{"):])
    cl = [x for x in data["findings"] if x["rule_id"] == "ORDER-CLAIMS"]
    assert cl and cl[0]["level"] == "green"
    assert set(cl[0]["provenance"]) == {"quantity", "is_panel", "eda_native"}
    assert "订单补录声明" in cl[0]["detail"]
    assert "CLI --quantity" in cl[0]["detail"]
    assert "CLI --quantity" in proc.stdout  # 文本报告也可见
    # MCP
    r = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {"board": dict(NOKW), "coupon": "osp",
                                  "quantity": 5, "is_panel": False,
                                  "eda_native": True}}})
    payload = json.loads(r["result"]["content"][0]["text"])
    cl2 = [x for x in payload["findings"] if x["rule_id"] == "ORDER-CLAIMS"]
    assert cl2 and cl2[0]["provenance"]["eda_native"]["value"] is True
    assert cl2[0]["provenance"]["eda_native"]["source"] == \
        "MCP check_board 参数"
