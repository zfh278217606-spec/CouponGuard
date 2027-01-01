"""v1.36：Claude Code 2.1.358 隔离临时配置真客户端 MCP 连接/握手证据。

只声明已实测范围：mcp get/list √ Connected；捕获 server/discover
（-32601 未知方法）→ initialize（claude-code 2.1.358，请求协议
2025-11-25，服务端回 2025-06-18，serverInfo couponguard）→
notifications/initialized → tools/list（check_board/explain_rule/
list_rules）。隔离配置未登录（no_credential），未完成模型自动
tools/call，文档必须保留该边界，不冒充端到端模型调用。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import mcp_server  # noqa: E402


def test_mcp_initialize_and_tools_list_match_documented_handshake():
    resp = mcp_server.handle_request({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                   "clientInfo": {"name": "claude-code",
                                  "version": "2.1.358"}}})
    r = resp["result"]
    assert r["serverInfo"]["name"] == "couponguard"
    import re
    assert re.match(r"^1\.\d+\.\d+$", r["serverInfo"]["version"])
    assert r["protocolVersion"] == "2025-06-18"
    assert "tools" in r["capabilities"]
    tools = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = [t["name"] for t in tools["result"]["tools"]]
    assert names == ["check_board", "review_assembly", "review_mpn", "explain_rule", "list_rules"]
    # client 的 2026-07-28 discover 探测未实现时返回 JSON-RPC 错误而非崩溃
    disc = mcp_server.handle_request({
        "jsonrpc": "2.0", "id": "server-discover-probe-1",
        "method": "server/discover", "params": {}})
    assert disc.get("error", {}).get("code") == -32601


def test_claude_code_evidence_doc_scope_and_no_overclaim():
    md = (ROOT / "docs" / "MCP_EVIDENCE.md").read_text(encoding="utf-8")
    for token in ("Claude Code 2.1.358", "CLAUDE_CONFIG_DIR",
                  "√ Connected", "server/discover", "-32601",
                  "initialize", "tools/list", "check_board",
                  "explain_rule", "list_rules", "2025-11-25",
                  "2025-06-18", "no_credential", "Not logged in",
                  "未完成"):
        assert token in md, token
    # 负面边界：不能把未登录的 Claude Code 写成已完成模型 tools/call
    assert "未完成** Claude Code 模型" in md or "未完成模型" in md
    assert "Claude Code 模型自动选工具并执行" in md
    assert "未改动用户真实 Claude 配置" in md
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    # 主 MCP 客户端说明已更新；v1.28 历史章节保留当时未安装的记录
    assert "Claude Code 本机未安装未测；不宣称开箱即用" not in readme
    assert "Claude Code 2.1.358 已在隔离临时配置下实测" in readme
    assert "未完成模型自动 tools/call" in readme
