"""v1.64：docs/REGRESSION_STATUS.md 当前状态与实测/历史分离。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def test_regression_status_current_section_matches_evidence():
    txt = (ROOT / "docs" / "REGRESSION_STATUS.md").read_text(encoding="utf-8")
    assert "当前状态（截至 2027-01-02，v1.99.24）" in txt
    assert "1228/1228" in txt and "CI #364" in txt
    assert "219/223=0.982" in txt and "Recall/Precision 无样本" in txt
    assert "3236/3551" in txt and "2297/2507" in txt
    assert "旧 v1.32/v1.37 的板框双绿" in txt and "历史测量" in txt
    assert "历史基线（v0.58" in txt and "不代表当前测量" in txt
    assert "原厂 EDA 官方 DRC 端到端调用未做" in txt
    assert "OFFICIAL-DRC-UNSUPPORTED" in txt
    assert "v1.68–v1.70" in txt
