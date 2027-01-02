"""v1.65：EVIDENCE.md 的 MCP/真实 Benchmark 当前口径。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def test_evidence_mcp_and_benchmark_current():
    txt = (ROOT / "EVIDENCE.md").read_text(encoding="utf-8")
    assert "## 4. MCP 接入（部分验证，v1.65 当前口径）" in txt
    assert "Claude Code 2.1.358" in txt and "Connected" in txt
    assert "尚未在登录的真实客户端内" in txt and "不宣称" in txt
    assert "## 5. Benchmark（合成口径与真实口径分开，v1.100.1 当前）" in txt
    assert "已登记 **20 块**" in txt
    assert "219/223=0.982" in txt and "Recall/Precision 无样本" in txt
    assert "3249/3551" in txt and "2297/2507" in txt
    assert "历史\n  测量" in txt or "历史" in txt and "测量" in txt
    assert "尚未与 Cursor / Claude Code 等真实 MCP 客户端" not in txt
    assert "已登记 1 块第三方公开工程" not in txt
