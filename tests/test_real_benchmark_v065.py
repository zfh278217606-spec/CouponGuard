"""v0.65 真实样本 Benchmark 骨架测试。

口径：与合成隔离；缺标注/未脱敏拒绝计入；样本为 0 如实报
「真实样本 0，指标未建立」不编造；严格计分 GRAY 不算检出。
样本均为测试构造的登记记录，非真实工程，不宣称真实检出率。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from benchmark import real_samples  # noqa: E402


def _sample(**overrides):
    sample = {
        "sample_id": "real-test-001",
        "name": "测试登记样本（构造）",
        "source": "测试构造，非真实工程",
        "source_category": "own",
        "desensitization_status": "desensitized",
        "annotated_issues": [
            {"rule_id": "SMT-BGA-01", "expected_level": "red",
             "description": "0.4mm BGA 球距（构造标注）"},
        ],
        "expected_worst_level": "red",
    }
    sample.update(overrides)
    return sample


def test_empty_registry_reports_not_established():
    metrics = real_samples.compute_real_metrics(
        list(real_samples.REAL_SAMPLES))
    assert metrics["established"] is False
    assert metrics["message"] == "真实样本 0，指标未建立"
    assert metrics["sample_count"] == 0
    for key in ("recall", "precision", "gray_share",
                "parse_success_rate", "worst_level_match"):
        assert metrics[key]["value"] is None, key
        assert metrics[key]["wilson95"] is None, key
    markdown = real_samples.render_markdown([])
    assert "真实样本 0，指标未建立" in markdown
    assert "（待接入）" in markdown
    # 已登记公开真实样本（v1.25 后）：登记表 JSON 可加载、合格、
    # 冻结 hash 与仓库原件一致，指标如实建立且不编造 Recall
    import hashlib
    root = Path(__file__).resolve().parent.parent
    registry = real_samples.load_registry(
        root / "benchmark" / "real_samples.json")
    eligible, rejected = real_samples.eligible_samples(registry)
    # v1.32 起 4 块，v1.33 共 7 块，v1.35 共 11 块公开真实样本，
    # 仍无预登记缺陷（精确数量由 v1.33/v1.35 专项测试断言）
    assert len(eligible) >= 7 and rejected == []
    for sample in eligible:
        data = (root / sample["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == sample["sha256"]
        assert len(data) == sample["size_bytes"]
    real = real_samples.compute_real_metrics(registry)
    assert real["established"] is True and real["sample_count"] == len(eligible)
    assert real["recall"]["value"] is None and real["tp"] == 0
    assert real["fn"] == 0 and real["fp"] == 0
    assert real["gray_share"]["n"] > 0
    assert real["gray_share"]["k"] <= real["gray_share"]["n"]
    assert real["parse_success_rate"]["value"] == 1.0
    assert real["parse_success_rate"]["n"] == len(eligible)
    rendered = real_samples.render_markdown(registry)
    for sid in ("third-party-rp2350-test-4df05174",
                "third-party-n20-motorhall-16da13a2",
                "third-party-kraken-kit-bitpirate-main-38f81bbf",
                "third-party-ant-board-rev1-23bd5b40",
                "third-party-iox-77-devboard-f441a880",
                "third-party-ros-car-stm32-main-fdb5646f",
                "third-party-ros-car-rgb-board-fdb5646f"):
        assert sid in rendered


def test_missing_annotation_rejected():
    sample = _sample()
    del sample["annotated_issues"]
    errors = real_samples.validate_sample(sample)
    assert any("缺标注" in e for e in errors)
    metrics = real_samples.compute_real_metrics([sample])
    assert metrics["sample_count"] == 0
    assert len(metrics["rejected"]) == 1
    try:
        real_samples.register_sample([], sample)
    except ValueError:
        pass
    else:
        raise AssertionError("缺标注登记应抛 ValueError")


def test_empty_annotation_needs_note():
    sample = _sample(annotated_issues=[],
                     expected_worst_level="green")
    assert real_samples.validate_sample(sample)
    sample["annotation_note"] = "无已知问题（预登记）"
    assert real_samples.validate_sample(sample) == []


def test_issue_entry_missing_fields_rejected():
    sample = _sample(annotated_issues=[{"expected_level": "red"}])
    errors = real_samples.validate_sample(sample)
    assert any("rule_id" in e for e in errors)
    assert any("description" in e for e in errors)


def test_pending_desensitization_rejected():
    sample = _sample(desensitization_status="pending")
    errors = real_samples.validate_sample(sample)
    assert any("未脱敏" in e for e in errors)
    metrics = real_samples.compute_real_metrics([sample])
    assert metrics["established"] is False


def test_register_and_duplicate_id_rejected():
    registry = []
    real_samples.register_sample(registry, _sample())
    assert len(registry) == 1
    try:
        real_samples.register_sample(registry, _sample())
    except ValueError:
        pass
    else:
        raise AssertionError("重复 sample_id 应抛 ValueError")


def test_strict_scoring_gray_not_detected():
    sample = _sample(findings=[
        {"rule_id": "SMT-BGA-01", "level": "unknown"},
        {"rule_id": "OTHER-001", "level": "red"},
        {"rule_id": "OK-001", "level": "green"},
    ], parse_ok=True)
    score = real_samples.score_sample(sample)
    assert score["tp"] == 0 and score["fn"] == 1
    assert score["fp"] == 1
    assert score["gray_findings"] == 1
    assert score["worst_level"] == "red"
    assert score["worst_match"] is True


def test_detected_and_metrics_with_denominators():
    hit = _sample(findings=[
        {"rule_id": "SMT-BGA-01", "level": "red"},
    ], parse_ok=True)
    clean = _sample(
        sample_id="real-test-002", annotated_issues=[],
        annotation_note="无已知问题（预登记）",
        expected_worst_level="green",
        findings=[{"rule_id": "OK-001", "level": "green"}],
        parse_ok=False)
    metrics = real_samples.compute_real_metrics([hit, clean])
    assert metrics["established"] is True
    assert metrics["sample_count"] == 2
    assert metrics["scored_count"] == 2
    assert metrics["recall"]["value"] == 1.0
    assert metrics["recall"]["n"] == 1
    assert metrics["recall"]["wilson95"] is not None
    assert metrics["parse_success_rate"]["value"] == 0.5
    assert metrics["kind"] == "real"


def test_unrun_sample_not_scored():
    metrics = real_samples.compute_real_metrics([_sample()])
    assert metrics["sample_count"] == 1
    assert metrics["scored_count"] == 0
    assert metrics["recall"]["value"] is None
    markdown = real_samples.render_markdown([_sample()])
    assert "未运行" in markdown
    assert "真实样本 0" not in markdown


def test_cli_empty_registry():
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = real_samples.main(["--json"])
    assert code == 0
    out = buf.getvalue()
    assert "真实样本 0，指标未建立" in out
    metrics = json.loads(out[out.index("{"):])
    assert metrics["established"] is False
