#!/usr/bin/env python3
"""CouponGuard MCP Server（v0.6 原型）。

纯 Python 标准库实现的 JSON-RPC over stdio（逐行 JSON），
供 AI Agent 调用 CouponGuard 检查。工具：
- check_board：入参 board（板子参数 dict）或 path（JSON 文件 /
  .eprj3 工程路径），可选 mode / checks / bill
- explain_rule：按 rule_id 返回 rules.toml 中的规则条目
- list_rules：列出全部规则摘要

错误分工：协议级错误走 JSON-RPC error（未知方法 -32601、
非法参数 -32602、解析失败 -32700）；工具执行错误走结果内容
isError=true。日志一律走 stderr，不污染 stdout 协议流。

协议版本：SUPPORTED_PROTOCOL_VERSIONS 为当前已知版本列表，
待与 MCP 官方规范核对后定版；initialize 时客户端版本在
支持列表内则用其版本，否则回退到本端最新支持版本（握手
兼容降级），不因版本不一致直接拒绝。
"""
import argparse, json, sys
from pathlib import Path

# 待与 MCP 官方规范核对：当前按已知版本列出，新版发布后在此追加。
SUPPORTED_PROTOCOL_VERSIONS = ["2025-06-18", "2025-03-26", "2024-11-05"]
SERVER_INFO = {"name": "couponguard", "version": "0.6.0"}

_TOOLS = [
    {
        "name": "check_board",
        "description": "检查一块板子的免费打样工艺风险（红黄绿灰中文报告）。"
                       "传 board（板子参数 dict）或 path（JSON 文件或 "
                       ".eprj3 工程路径）二选一；可选 mode=pcb_only、"
                       "checks=[erc,power]、bill=true 附 SMT 账单。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "board": {"type": "object",
                          "description": "板子参数：width_mm/height_mm/layers/"
                                         "solder_mask/surface_finish/components 等"},
                "path": {"type": "string",
                         "description": "板子参数 JSON 文件或 .eprj3 工程路径"},
                "mode": {"type": "string", "enum": ["smt_econ", "pcb_only"]},
                "checks": {"type": "array", "items": {"type": "string",
                           "enum": ["erc", "power"]}},
                "bill": {"type": "boolean",
                         "description": "是否附 SMT 准入与费用账单"},
            },
        },
    },
    {
        "name": "explain_rule",
        "description": "按 rule_id 返回 rules.toml 中的完整规则条目"
                       "（阈值/文案/券影响/来源）。",
        "inputSchema": {
            "type": "object",
            "properties": {"rule_id": {"type": "string"}},
            "required": ["rule_id"],
        },
    },
    {
        "name": "list_rules",
        "description": "列出 rules.toml 全部规则摘要（rule_id/标题/券影响）。",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _log(msg):
    print(f"[couponguard-mcp] {msg}", file=sys.stderr)


def _result(req_id, result):
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id,
            "error": {"code": code, "message": message}}


def _tool_text(payload, is_error=False):
    text = payload if isinstance(payload, str) else json.dumps(
        payload, ensure_ascii=False, indent=2)
    return {"content": [{"type": "text", "text": text}],
            "isError": is_error}


def _load_board_from_path(path_str):
    """返回 (board, ir 或 None)；失败抛 ValueError。"""
    path = Path(path_str)
    if not path.exists():
        raise ValueError(f"路径不存在：{path_str}")
    if path.is_dir() or path.suffix.lower() in (
            ".eprj3", ".epcb2", ".esch2", ".epan2"):
        import eprj3_parser
        ir = eprj3_parser.parse_project(path)
        return eprj3_parser.board_to_check_input(ir), ir
    with open(path, encoding="utf-8") as f:
        board = json.load(f)
    if not isinstance(board, dict):
        raise ValueError("板子参数 JSON 顶层必须是对象")
    return board, None


def _call_check_board(args, rules_path):
    import couponguard
    if not isinstance(args, dict):
        return _tool_text("check_board 参数必须是对象", is_error=True)
    board, ir = None, None
    if isinstance(args.get("board"), dict):
        board = args["board"]
    elif isinstance(args.get("path"), str) and args["path"]:
        try:
            board, ir = _load_board_from_path(args["path"])
        except Exception as exc:
            return _tool_text(f"读取输入失败：{exc}", is_error=True)
    else:
        return _tool_text("check_board 需要 board（dict）或 path（字符串）",
                          is_error=True)
    mode = args.get("mode") or "smt_econ"
    if mode not in ("smt_econ", "pcb_only"):
        return _tool_text(f"mode 非法：{mode}（可选 smt_econ/pcb_only）",
                          is_error=True)
    ruleset = couponguard.load_rules(rules_path)
    findings = couponguard.check(board, mode=mode, rules=ruleset)
    checks = args.get("checks") or []
    if isinstance(checks, list) and not ruleset["error"]:
        for name in checks:
            if name not in ("erc", "power"):
                return _tool_text(f"checks 不认识的检查：{name}（可选 erc,power）",
                                  is_error=True)
            module = __import__(name)
            findings.extend(getattr(module, f"check_{name}")(
                ir if ir is not None else board))
    payload = {
        "report": couponguard.report(board, findings,
                                     rules_version=ruleset["version"]),
        "findings": findings,
        "rules_version": ruleset["version"],
        "has_red": any(f["level"] == "red" for f in findings),
    }
    if args.get("bill"):
        import billing
        payload["bill"] = billing.assess_smt(board, findings)
    return _tool_text(payload)


def _call_explain_rule(args, rules_path):
    import couponguard
    rule_id = args.get("rule_id") if isinstance(args, dict) else None
    if not isinstance(rule_id, str) or not rule_id:
        return _tool_text("explain_rule 需要 rule_id 字符串", is_error=True)
    ruleset = couponguard.load_rules(rules_path)
    if ruleset["error"]:
        return _tool_text(f"规则文件错误：{ruleset['error']}", is_error=True)
    rule = ruleset["rules"].get(rule_id)
    if rule is None:
        known = ", ".join(sorted(ruleset["rules"]))
        return _tool_text(f"未知 rule_id：{rule_id}（现有：{known}）",
                          is_error=True)
    return _tool_text(rule)


def _call_list_rules(args, rules_path):
    import couponguard
    ruleset = couponguard.load_rules(rules_path)
    if ruleset["error"]:
        return _tool_text(f"规则文件错误：{ruleset['error']}", is_error=True)
    summary = [{"rule_id": r["rule_id"], "title": r["title"],
                "severity": r["severity"],
                "voucher_impact": r["voucher_impact"],
                "effective_from": r["effective_from"]}
               for r in ruleset["rules"].values()]
    return _tool_text({"rules_version": ruleset["version"],
                       "rules": summary,
                       "conflicts": ruleset.get("conflicts") or {}})


_TOOL_HANDLERS = {"check_board": _call_check_board,
                  "explain_rule": _call_explain_rule,
                  "list_rules": _call_list_rules}


def handle_request(req, rules_path=None):
    """处理一条 JSON-RPC 请求 dict，返回响应 dict；
    通知（无 id）返回 None。协议级错误走 error 对象。"""
    if not isinstance(req, dict) or req.get("jsonrpc") != "2.0" \
            or not isinstance(req.get("method"), str):
        req_id = req.get("id") if isinstance(req, dict) else None
        return _error(req_id, -32600, "Invalid Request")
    method, req_id = req["method"], req.get("id")
    params = req.get("params") if isinstance(req.get("params"), dict) else {}

    if method.startswith("notifications/"):
        return None
    if method == "initialize":
        client_version = params.get("protocolVersion")
        version = client_version if client_version in \
            SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]
        return _result(req_id, {
            "protocolVersion": version,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
            "instructions": "CouponGuard 免费打样工艺风险检查："
                            "check_board 查板子，explain_rule/list_rules 查规则。"
                            "提取不到的数据报待确认，绝不给假绿灯。",
        })
    if method == "ping":
        return _result(req_id, {})
    if method == "tools/list":
        return _result(req_id, {"tools": _TOOLS})
    if method == "tools/call":
        name = params.get("name")
        if name not in _TOOL_HANDLERS:
            return _error(req_id, -32602, f"未知工具：{name}")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return _error(req_id, -32602, "tools/call 的 arguments 必须是对象")
        try:
            return _result(req_id, _TOOL_HANDLERS[name](arguments, rules_path))
        except Exception as exc:  # 工具执行错误走 isError，不崩协议
            _log(f"工具 {name} 执行异常：{exc}")
            return _result(req_id, _tool_text(f"工具执行失败：{exc}",
                                              is_error=True))
    return _error(req_id, -32601, f"未知方法：{method}")


def serve(stdin=None, stdout=None, rules_path=None):
    """stdio 逐行 JSON-RPC 循环；空行跳过，坏 JSON 回 -32700。"""
    stdin = stdin if stdin is not None else sys.stdin
    stdout = stdout if stdout is not None else sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = _error(None, -32700, f"Parse error: {exc}")
            stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            stdout.flush()
            continue
        resp = handle_request(req, rules_path=rules_path)
        if resp is not None:
            stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="CouponGuard MCP Server（stdio）")
    ap.add_argument("--rules", default=None,
                    help="规则文件路径（默认同目录 rules.toml）")
    args = ap.parse_args(argv)
    _log("CouponGuard MCP Server 启动（stdio）")
    return serve(rules_path=args.rules)


if __name__ == "__main__":
    sys.exit(main())
