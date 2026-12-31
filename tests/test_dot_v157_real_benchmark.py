"""v1.57（dot 01:04）：真实基准更新——历史登记不当作当前测量。

- IOX-77 / Micro-Profilometer 当前实测板框为 BRD-SIZE-ERR unknown，
  提取保持 3236/3551 与 2297/2507（提取率不是准确率）；
- 记录备注明确旧 2 绿为历史测量；总指标 219/223 灰、绿 4；
- RESULTS_REAL 与 render 一致，无预登记缺陷，不计算准确率。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from benchmark import real_samples  # noqa: E402


def test_changed_real_samples_reflect_current_measurement():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    by = {s["sample_id"]: s for s in reg}
    cases = {
        "third-party-iox-77-devboard-f441a880": ((3236, 3551), 8),
        "third-party-micro-profilometer-2c57b3bb": ((2297, 2507), 9),
    }
    for sid, (ext, n) in cases.items():
        s = by[sid]
        assert (s["extraction"]["extracted_records"],
                s["extraction"]["total_records"]) == ext
        brd = [f for f in s["findings"]
               if f["rule_id"].startswith("BRD-SIZE")]
        assert len(brd) == 1 and brd[0]["rule_id"] == "BRD-SIZE-ERR"
        assert brd[0]["level"] == "unknown", sid
        assert len(s["findings"]) == n and all(
            f["level"] == "unknown" for f in s["findings"]), sid
        assert "历史测量" in s["annotation_note"], sid
        assert "不是准确率" in s["extraction"]["note"]


def test_real_metrics_consistent_with_results_doc():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    m = real_samples.compute_real_metrics(reg)
    assert m["gray_share"]["k"] == 219 and m["gray_share"]["n"] == 223
    assert abs(m["gray_share"]["value"] - 219 / 223) < 1e-9
    assert m["tp"] == m["fn"] == m["fp"] == 0
    md = (ROOT / "benchmark" / "RESULTS_REAL.md").read_text(encoding="utf-8")
    assert md == real_samples.render_markdown(reg, m)
    assert "219/223" in md and "Precision：无样本" in md
    assert "Recall）：无样本" in md
