"""v1.66：MCP 证据分级修正（Codex/Inspector 端到端已实测，不误写未做）。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def test_mcp_evidence_tiers_are_accurate():
    txt = (ROOT / "EVIDENCE.md").read_text(encoding="utf-8")
    assert "v1.66 修正端到端证据分级" in txt
    assert "官方 MCP Inspector CLI 2.21.0" in txt
    assert "tools/list`（3 工具）与 `tools/call check_board`" in txt
    assert "Codex CLI 0.166.0" in txt and "model gpt-6.3-astra" in txt
    assert "couponguard/check_board started → completed" in txt
    assert "SMT-BGA-04 level=red" in txt and "bill.admission=standard" in txt
    assert "Antigravity CLI" in txt and "Unicode" not in txt
    assert "Cursor / Claude Code 尚未在登录的真实客户端内完成" in txt
    assert "真实 `.epro` 经 MCP 调用未测" in txt
    assert "不计端到端模型调用成功" in txt  # Claude Code 仅握手
    reg = (ROOT / "docs" / "REGRESSION_STATUS.md").read_text(encoding="utf-8")
    assert "Codex CLI 0.166.0 模型自动 tools/call 成功证据" in reg
    assert "尚未在登录客户端完成端到端工具调用" in reg
