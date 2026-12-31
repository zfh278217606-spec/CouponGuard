"""v1.37：真实公开样本再补 4 块到 15 块（N≥15）：Micro-Profilometer
（MIT）、Origin（GPL-3.0）、STM32 电赛开发板（GPL-3.0）、ESP32-S3
Brewpiless（GPL-3.0），均来自此前未登记的新独立上游仓库。

15 块来自 10 个上游仓库（Kraken-Kit 4、ROS-Car 3、其余 8 个仓库各 1），
findings 123 条（历史 v1.37；v1.56 当前实测 Micro-Profilometer
板框为 BRD-SIZE-ERR 灰，见 REAL_BENCHMARK），无预登记废券缺陷，Recall/Precision 仍无样本。GPL-3.0
样本目录内附上游 LICENSE 原文，仅约束该样本目录，CouponGuard 自身
仍 MIT；未做完整功能/制造/安全验证，不声明无缺陷。
"""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from benchmark import real_samples  # noqa: E402

NEW = {
    "third-party-micro-profilometer-2c57b3bb": {
        "dir": "micro-profilometer-2c57b3bb",
        "file": "benchmark/samples/micro-profilometer-2c57b3bb/ProPrj_Micro-Profilometer.epro",
        "sha": "9c03a1f96d7ed731b9e7b64bd35e7a5d502514eab9f6d95b161175667103575e",
        "size": 375118, "ext": (2297, 2507), "rate": 0.916235,
        "commit": "2c57b3bb5997a91e25be6bd6449e965900434c4d",
        "levels": {"unknown": 9}, "license": "MIT"},
    "third-party-origin-my-user04-dc35d5a8": {
        "dir": "origin-my-user04-dc35d5a8",
        "file": "benchmark/samples/origin-my-user04-dc35d5a8/ProPrj_Origin.epro",
        "sha": "74c10524541cc2a24728b5d4127629f433a344ac48e8ce2f5309788952d148dc",
        "size": 678953, "ext": (7357, 7820), "rate": 0.940793,
        "commit": "dc35d5a83fb1831bef87c394507e656f7cc6cfd9",
        "levels": {"unknown": 8}, "license": "GPL-3.0"},
    "third-party-stm32-course-board-87f2af34": {
        "dir": "stm32-course-board-87f2af34",
        "file": "benchmark/samples/stm32-course-board-87f2af34/ProPrj_stm32_board.epro",
        "sha": "97d5605edb12055476a354a4312c329a89f9bb1115aa0b1863e5a22f37ca4565",
        "size": 811448, "ext": (3469, 3589), "rate": 0.966565,
        "commit": "87f2af3462463ad44c9216ba6538cccf250b5ece",
        "levels": {"unknown": 8}, "license": "GPL-3.0"},
    "third-party-esp32-brewha-b57aeef0": {
        "dir": "esp32-brewha-b57aeef0",
        "file": "benchmark/samples/esp32-brewha-b57aeef0/ProProject_ESP32S3_Brewpiless.epro",
        "sha": "4b2af96259a174a4bb70e13a89fa8709106f9cae2cb6b998eaabb8f1e163314a",
        "size": 396967, "ext": (1671, 1935), "rate": 0.863566,
        "commit": "b57aeef0068bb3863c6cf49cfe0b624c07262739",
        "levels": {"unknown": 8}, "license": "GPL-3.0"},
}


def test_four_new_independent_samples_to_15():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    by = {s["sample_id"]: s for s in reg}
    assert len(by) >= 15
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
        counts = {}
        for f in s["findings"]:
            counts[f["level"]] = counts.get(f["level"], 0) + 1
        assert counts == exp["levels"], (sid, counts)
        d = (ROOT / exp["file"]).parent
        lic = (d / "LICENSE").read_text(encoding="utf-8", errors="replace")
        if exp["license"] == "MIT":
            assert "MIT License" in lic
        else:
            assert "GNU GENERAL PUBLIC LICENSE" in lic and "Version 3" in lic
        md = (d / "LICENSE_AND_SOURCE.md").read_text(encoding="utf-8")
        assert exp["sha"] in md and exp["commit"] in md
        assert f"/tree/{exp['commit']}" in md
        assert f"/blob/{exp['commit']}/" in md
        assert exp["license"] in md


def test_fifteen_samples_metrics_and_independent_repos():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    ids = [s["sample_id"] for s in reg]
    assert len(ids) == len(set(ids)) >= 15
    repos = {s["source"].split(" @")[0].replace("GitHub ", "") for s in reg}
    assert len(repos) >= 10, repos
    m = real_samples.compute_real_metrics(reg)
    assert m["sample_count"] == m["scored_count"] == len(reg)
    assert m["recall"]["value"] is None and m["tp"] == 0
    assert m["fn"] == 0 and m["fp"] == 0
    assert m["gray_share"]["k"] >= 119 and m["gray_share"]["n"] >= 123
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
