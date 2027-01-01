"""v1.04：MCP 真客户端端到端证据文档校验（无网络/无 Node 依赖）。

证明链：docs/MCP_EVIDENCE.md 必须保留 Codex CLI 0.166 端到端调用
记录（approval 根因 + default_tools_approval_mode = approve + 成功
原文）与 Inspector 2.21.0 复验；README/CHANGELOG 版本节存在；
版本号三处一致。真实客户端执行本身不放进 CI（需 Node/账号），
本测试只防证据文档被误删或回退。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import couponguard  # noqa: E402
import mcp_server  # noqa: E402


def test_evidence_documented():
    doc = (ROOT / "docs" / "MCP_EVIDENCE.md").read_text(encoding="utf-8")
    for want in ("Codex CLI 0.166.0", "default_tools_approval_mode",
                 "mcp: couponguard/check_board (completed)",
                 "MCP tool call requires approval, but approval policy "
                 "is never",
                 "SMT-BGA-04 with level=red", "bill.admission=standard",
                 "Inspector 2.21.0", "codex mcp remove couponguard"):
        assert want in doc, want
    assert "- [x] 端到端（模型自动选工具）真客户端调用成功" in doc


def test_faq_no_longer_claims_unverified_mcp():
    faq = (ROOT / "docs" / "FAQ.md").read_text(encoding="utf-8")
    assert "尚未与真实 MCP 客户端完成联调" not in faq
    assert "default_tools_approval_mode" in faq


def test_version_consistency_and_readme_section():
    assert couponguard.__version__ == "1.99.33"
    assert mcp_server.SERVER_INFO["version"] == "1.99.33"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "## v1.04（MCP 真客户端端到端闭环" in readme
    assert "## v1.05（通用券官网口径修正" in readme
    assert "v0.2–v1.99.33" in readme
    assert "## v1.67（" in readme
    assert "## v1.66（" in readme
    assert "## v1.65（" in readme
    assert "## v1.64（" in readme
    assert "## v1.63（" in readme
    assert "## v1.62（" in readme
    assert "## v1.61（" in readme
    assert "## v1.60（" in readme
    assert "## v1.59（" in readme
    assert "## v1.58（" in readme
    assert "## v1.57（" in readme
    assert "## v1.56（" in readme
    assert "## v1.55（" in readme
    assert "## v1.54（" in readme
    assert "## v1.53（" in readme
    assert "## v1.52（" in readme
    assert "## v1.51（" in readme
    assert "## v1.50（" in readme
    assert "## v1.49（" in readme
    assert "## v1.48（" in readme
    assert "## v1.47（" in readme
    assert "## v1.46（" in readme
    assert "## v1.45.5（" in readme
    assert "## v1.45.4（" in readme
    assert "## v1.45.3（" in readme
    assert "## v1.45.2（" in readme
    assert "## v1.45.1（" in readme
    assert "## v1.45（" in readme
    assert "## v1.44（" in readme
    assert "## v1.43（" in readme
    assert "## v1.42（" in readme
    assert "## v1.41（" in readme
    assert "## v1.40（" in readme
    assert "## v1.39（" in readme
    assert "## v1.38（" in readme
    assert "## v1.37（" in readme
    assert "## v1.36（" in readme
    assert "## v1.35（" in readme
    assert "## v1.34（" in readme
    assert "## v1.33（" in readme
    assert "## v1.32（" in readme
    assert "## v1.31（" in readme
    assert "## v1.30（" in readme
    assert "## v1.29（" in readme
    assert "## v1.28（" in readme
    assert "## v1.27（" in readme
    assert "## v1.26（" in readme
    assert "## v1.25（" in readme
    assert "## v1.24（" in readme
    assert "## v1.23（" in readme
    assert "## v1.22（" in readme
    assert "## v1.21（" in readme
    assert "## v1.20（" in readme
    assert "## v1.19（" in readme
    assert "## v1.18（" in readme
    assert "## v1.17（" in readme
    assert "## v1.16（" in readme
    assert "## v1.15（" in readme
    assert "## v1.14（" in readme
    assert "## v1.13（" in readme
    assert "## v1.12（" in readme
    assert "## v1.11（" in readme
    assert "## v1.10（" in readme
    assert "## v1.09（" in readme
    assert "## v1.08（" in readme
    assert "## v1.07（" in readme
    assert "## v1.06（" in readme
    assert "Ran 1239 tests OK" in readme
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## v1.99.33（2027-01-02）" in changelog
    assert "## v1.66.0（2027-01-01）" in changelog
    assert "## v1.65.0（2027-01-01）" in changelog
    assert "## v1.64.0（2027-01-01）" in changelog
    assert "## v1.63.0（2027-01-01）" in changelog
    assert "## v1.62.0（2027-01-01）" in changelog
    assert "## v1.61.0（2027-01-01）" in changelog
    assert "## v1.60.0（2027-01-01）" in changelog
    assert "## v1.59.0（2027-01-01）" in changelog
    assert "## v1.58.0（2027-01-01）" in changelog
    assert "## v1.57.0（2027-01-01）" in changelog
    assert "## v1.56.0（2027-01-01）" in changelog
    assert "## v1.55.0（2027-01-01）" in changelog
    assert "## v1.54.0（2027-01-01）" in changelog
    assert "## v1.53.0（2027-01-01）" in changelog
    assert "## v1.52.0（2027-01-01）" in changelog
    assert "## v1.51.0（2027-01-01）" in changelog
    assert "## v1.50.0（2027-01-01）" in changelog
    assert "## v1.49.0（2027-01-01）" in changelog
    assert "## v1.48.0（2027-01-01）" in changelog
    assert "## v1.47.0（2027-01-01）" in changelog
    assert "## v1.46.0（2026-12-31）" in changelog
    assert "## v1.45.5（2026-12-31）" in changelog
    assert "## v1.45.4（2026-12-31）" in changelog
    assert "## v1.45.3（2026-12-31）" in changelog
    assert "## v1.45.2（2026-12-31）" in changelog
    assert "## v1.45.1（2026-12-31）" in changelog
    assert "## v1.45（2026-12-31）" in changelog
    assert "## v1.44（2026-12-31）" in changelog
    assert "## v1.43（2026-12-31）" in changelog
    assert "## v1.42（2026-12-31）" in changelog
    assert "## v1.41（2026-12-31）" in changelog
    assert "## v1.40（2026-12-31）" in changelog
    assert "## v1.39（2026-12-31）" in changelog
    assert "## v1.38（2026-12-31）" in changelog
    assert "## v1.37（2026-12-31）" in changelog
    assert "## v1.36（2026-12-31）" in changelog
    assert "## v1.35（2026-12-31）" in changelog
    assert "## v1.34（2026-12-31）" in changelog
    assert "## v1.33（2026-12-31）" in changelog
    assert "## v1.32（2026-12-31）" in changelog
    assert "## v1.31（2026-12-31）" in changelog
    assert "## v1.30（2026-12-31）" in changelog
    assert "## v1.29（2026-12-31）" in changelog
    assert "## v1.28（2026-12-31）" in changelog
    assert "## v1.27（2026-12-31）" in changelog
    assert "## v1.26（2026-12-31）" in changelog
    assert "## v1.25（2026-12-31）" in changelog
    assert "## v1.24（2026-12-31）" in changelog
    assert "## v1.23（2026-12-31）" in changelog
    assert "## v1.22（2026-12-31）" in changelog
    assert "## v1.21（2026-12-31）" in changelog
    assert "## v1.20（2026-12-31）" in changelog
    assert "## v1.19（2026-12-31）" in changelog
    assert "## v1.18（2026-12-31）" in changelog
    assert "## v1.17（2026-12-31）" in changelog
    assert "## v1.16（2026-12-31）" in changelog
    assert "## v1.15（2026-12-31）" in changelog
    assert "## v1.14（2026-12-31）" in changelog
    assert "## v1.13（2026-12-31）" in changelog
    assert "## v1.12（2026-12-31）" in changelog
    assert "## v1.11（2026-12-31）" in changelog
    assert "## v1.10（2026-12-31）" in changelog
    assert "## v1.09（2026-12-31）" in changelog
    assert "## v1.08（2026-12-31）" in changelog
    assert "## v1.04（2026-12-31）" in changelog
