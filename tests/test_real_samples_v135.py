"""v1.35：真实公开样本再补 4 块到 11 块（Kraken-Kit 三个模块板 +
ROS-Car 无线调试串口板，均 MIT、固定提交与 SHA-256、附上游 LICENSE）。

分组说明：Kraken-Kit 仓库共 4 块（主控板 + Ethernet/NFC/SubGHz），
ROS-Car 仓库共 3 块（控制板 + RGB 灯板 + 无线调试串口板），其余
RP2350-test / N20-MotorHall / Ant Board / IOX-77 各 1 块；来自 6 个
上游仓库 11 块不同板卡。预登记 0 仅依据 README 未声明废券缺陷；
NFC 模块提取率 241/423=56.97% 偏低仅反映记录识别口径，不冒称
准确率；Recall/Precision 仍无样本，当前 GRAY 87/89。
"""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from benchmark import real_samples  # noqa: E402

NEW = {
    "third-party-kraken-kit-ethernet-38f81bbf": {
        "file": "benchmark/samples/kraken-kit-ethernet-38f81bbf/BitPirate_Ethernet.epro",
        "sha": "9cb7281264665099b7fac84a0441409b5ebe3c23de895e55fd7fae5e24d9fb2f",
        "size": 131214, "ext": (293, 306), "rate": 0.957516,
        "commit": "38f81bbf1635eae3265a3812ff715007079bd05c"},
    "third-party-kraken-kit-nfc-38f81bbf": {
        "file": "benchmark/samples/kraken-kit-nfc-38f81bbf/BitPirate_NFC.epro",
        "sha": "84db42a35fc1c0e2f150efca7e28d612a33fc6761fb18e4c887eda5639cf1735",
        "size": 189523, "ext": (241, 423), "rate": 0.56974,
        "commit": "38f81bbf1635eae3265a3812ff715007079bd05c"},
    "third-party-kraken-kit-subghz-38f81bbf": {
        "file": "benchmark/samples/kraken-kit-subghz-38f81bbf/BitPirate_SubGHz.epro",
        "sha": "cdf24a898903e4f0e9a94aa505bb58884b02fb188cab1438b72bad0896ee11b5",
        "size": 194129, "ext": (288, 296), "rate": 0.972973,
        "commit": "38f81bbf1635eae3265a3812ff715007079bd05c"},
    "third-party-ros-car-wireless-serial-fdb5646f": {
        "file": "benchmark/samples/ros-car-wireless-serial-fdb5646f/ros-car-wireless-serial.epro",
        "sha": "4152120ae025de3a5dada25e32167495f12c207c1e456ea472c28acd9f3485b6",
        "size": 359215, "ext": (824, 915), "rate": 0.900546,
        "commit": "fdb5646f9699780a505a9f98d0db7609c70beb4a"},
}


def test_four_more_samples_hash_license_findings():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    by = {s["sample_id"]: s for s in reg}
    assert len(by) >= 11
    for sid, exp in NEW.items():
        s = by[sid]
        data = (ROOT / exp["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == s["sha256"] == exp["sha"]
        assert len(data) == s["size_bytes"] == exp["size"]
        assert (s["extraction"]["extracted_records"],
                s["extraction"]["total_records"]) == exp["ext"]
        assert abs(s["extraction"]["rate"] - exp["rate"]) < 1e-6
        assert "不是准确率" in s["extraction"]["note"]
        assert s["source_url"].endswith("/tree/" + exp["commit"])
        assert s["source"].count("@" + exp["commit"]) == 1
        assert s["expected_worst_level"] == "unknown"
        assert s["annotated_issues"] == [] and s["annotation_note"]
        levels = [f["level"] for f in s["findings"]]
        assert levels.count("unknown") == 8 and len(levels) == 8
        d = (ROOT / exp["file"]).parent
        lic = (d / "LICENSE").read_text(encoding="utf-8")
        assert "MIT License" in lic
        md = (d / "LICENSE_AND_SOURCE.md").read_text(encoding="utf-8")
        assert exp["sha"] in md and exp["commit"] in md
        assert f"/tree/{exp['commit']}" in md
        assert f"/blob/{exp['commit']}/" in md
        if sid.startswith("third-party-ros-car"):
            assert (d / "THIRD_PARTY_NOTICES.md").exists()


def test_eleven_samples_metrics_and_results_md():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    ids = [s["sample_id"] for s in reg]
    assert len(ids) == len(set(ids)) >= 11
    m = real_samples.compute_real_metrics(reg)
    assert m["sample_count"] == m["scored_count"] == len(reg)
    assert m["recall"]["value"] is None and m["tp"] == 0
    assert m["fn"] == 0 and m["fp"] == 0
    assert m["gray_share"]["k"] >= 87 and m["gray_share"]["n"] >= 89
    assert abs(m["gray_share"]["value"]
               - m["gray_share"]["k"] / m["gray_share"]["n"]) < 1e-9
    assert m["parse_success_rate"]["value"] == 1.0
    assert m["parse_success_rate"]["n"] == len(reg)
    md = (ROOT / "benchmark" / "RESULTS_REAL.md").read_text(encoding="utf-8")
    assert md == real_samples.render_markdown(reg, m)
    assert f"登记合格样本：{len(reg)} 块" in md
    assert f"{m['gray_share']['k']}/{m['gray_share']['n']}" in md
    for sid in NEW:
        assert sid in md
    for s in reg:
        p = ROOT / s["file"]
        assert p.exists()
        assert hashlib.sha256(p.read_bytes()).hexdigest() == s["sha256"]
