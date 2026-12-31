"""v1.32：真实公开样本补量到 4 块（N20-MotorHall / Kraken-Kit /
Ant Board Rev1），全部固定提交、固定 SHA-256、含上游 LICENSE 原文。

口径：这些是公开开源工程原件（MIT / MIT / CERN-OHL-S-2.0），不是
自采集私有工程；预登记缺陷 0 仅依据作者仓库未声明应判废券缺陷，
不代表完整验证；4 块均无宽高/层/下单选项，findings 全为灰灯，
Recall/Precision 仍无样本，不宣称识别准确率。
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from benchmark import real_samples  # noqa: E402
import mcp_server  # noqa: E402

EXPECTED = {
    "third-party-rp2350-test-4df05174": {
        "file": "benchmark/samples/rp2350-test-4df05174/RP2350.epro",
        "sha": "7222b33f153a68373f02c2cd9cedd0afefb49770cc607fb050c527b924ec71b7",
        "ext": (995, 1089), "license": None},
    "third-party-n20-motorhall-16da13a2": {
        "file": "benchmark/samples/n20-motorhall-16da13a2/ProPrj_MotorHall.epro",
        "sha": "47b77ed12d312841583590168b3c64ad7390d939eb70af4098e2b6ce23ed918a",
        "ext": (440, 460), "license": "MIT"},
    "third-party-kraken-kit-bitpirate-main-38f81bbf": {
        "file": "benchmark/samples/kraken-kit-bitpirate-main-38f81bbf/BitPirate_Main_PCB.epro",
        "sha": "038cdb46013f9c916b1246bb1850a058ad2c270fe1a811dbdacfb5fafddbfcfa",
        "ext": (630, 676), "license": "MIT"},
    "third-party-ant-board-rev1-23bd5b40": {
        "file": "benchmark/samples/ant-board-rev1-23bd5b40/ant-board-rev1.epro",
        "sha": "a420048da6793c435e83fa81fdecca42b2719ef0b94f70d239a38991a4ae8d4d",
        "ext": (857, 895), "license": "CERN Open Hardware Licence"},
}


def test_four_public_samples_registry_hash_license():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    eligible, rejected = real_samples.eligible_samples(reg)
    assert rejected == [] and len(eligible) >= 4
    ids = {s["sample_id"] for s in eligible}
    assert set(EXPECTED) <= ids
    for s in eligible:
        if s["sample_id"] not in EXPECTED:
            continue  # v1.33 新增 3 块由 test_real_samples_v133 覆盖
        exp = EXPECTED[s["sample_id"]]
        p = ROOT / s["file"]
        data = p.read_bytes()
        assert hashlib.sha256(data).hexdigest() == s["sha256"] == exp["sha"]
        assert len(data) == s["size_bytes"]
        assert s["source_category"] == "third_party"
        assert s["desensitization_status"] == "not_required"
        assert s["annotated_issues"] == [] and s["annotation_note"]
        assert s["expected_worst_level"] == "unknown"
        assert s["parse_ok"] is True
        assert (s["extraction"]["extracted_records"],
                s["extraction"]["total_records"]) == exp["ext"]
        assert "不是准确率" in s["extraction"]["note"]
        assert len(s["findings"]) == 8
        assert all(f["level"] == "unknown" for f in s["findings"])
        src_dir = p.parent
        assert (src_dir / "LICENSE_AND_SOURCE.md").exists()
        if exp["license"]:
            lic = (src_dir / "LICENSE").read_text(encoding="utf-8")
            assert exp["license"] in lic
            md = (src_dir / "LICENSE_AND_SOURCE.md").read_text(
                encoding="utf-8")
            assert s["sha256"] in md and s["source_url"].split("/tree/")[1] in md
    # RP2350 原样本未改动
    rp = EXPECTED["third-party-rp2350-test-4df05174"]
    assert hashlib.sha256((ROOT / rp["file"]).read_bytes()).hexdigest() == rp["sha"]


def test_results_real_md_and_metrics_consistent():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    metrics = real_samples.compute_real_metrics(reg)
    assert metrics["sample_count"] >= 4
    assert metrics["recall"]["value"] is None
    md = (ROOT / "benchmark" / "RESULTS_REAL.md").read_text(encoding="utf-8")
    assert md == real_samples.render_markdown(reg, metrics)
    assert f"登记合格样本：{metrics['sample_count']} 块" in md
    assert "N20-MotorHall" in md and "Kraken-Kit" in md and "Ant Board" in md
    assert "Recall）：无样本" in md


def test_mcp_extraction_new_sample_matches_registry():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    s = [x for x in reg if x["sample_id"]
         == "third-party-ant-board-rev1-23bd5b40"][0]
    res = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {"path": str(ROOT / s["file"])}}})["result"]
    assert res["isError"] is False
    text = res["content"][0]["text"]
    payload = json.loads(text[text.find("{"):])
    assert payload["extraction"]["extracted_records"] == 857
    assert payload["extraction"]["total_records"] == 895
    assert abs(payload["extraction"]["rate"] - s["extraction"]["rate"]) < 1e-9
    assert payload["verdict"] == "unknown"
    assert len(payload["findings"]) == 8
