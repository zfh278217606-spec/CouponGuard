"""v1.33：真实公开样本再补 3 块（总数 7）。

- third-party-iox-77-devboard-f441a880：silkscreen-studio/IOX-77-Devboard
  @f441a880，MIT，2899742 B，提取 3236/3551=91.13%；首个可在工程内
  识别出板框尺寸的公开样本（69×42mm），BRD-SIZE-100/BRD-SIZE-MIN 绿，
  其余 7 灰，整体仍 exit 3。
- third-party-ros-car-stm32-main-fdb5646f：goatwzz/ROS-Car-STM32-RDKX5
  @fdb5646f，MIT，1010596 B，提取 9759/10168=95.98%，8 灰。
- third-party-ros-car-rgb-board-fdb5646f：同仓库不同板卡，403654 B，
  提取 1580/1626=97.17%，8 灰。

口径：均公开开源工程原件、固定提交与 SHA-256、附上游 LICENSE；
预登记 0 仅依据作者 README 未声明废券缺陷，不代表完整验证；
Recall/Precision 仍无样本，GRAY 55/57 是全部 findings 中的灰灯比例。
"""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from benchmark import real_samples  # noqa: E402

NEW = {
    "third-party-iox-77-devboard-f441a880": {
        "file": "benchmark/samples/iox-77-devboard-f441a880/IOX_77_easyEDA_proj_2026-04-07.epro",
        "sha": "6d9c8764b7743c4e633e85dab0e82e7ccc3d08d1aec9879e8df859afbc92a01d",
        "size": 2899742, "ext": (3236, 3551), "unknown": 8, "green": 0,
    },
    "third-party-ros-car-stm32-main-fdb5646f": {
        "file": "benchmark/samples/ros-car-stm32-main-fdb5646f/ros-car-main-control.epro",
        "sha": "77b27be7b7e4a0a1f36d8ac82c3959f452df8df0a702fae083b0263dfa9b6218",
        "size": 1010596, "ext": (9759, 10168), "unknown": 8, "green": 0,
    },
    "third-party-ros-car-rgb-board-fdb5646f": {
        "file": "benchmark/samples/ros-car-rgb-board-fdb5646f/ros-car-rgb-board.epro",
        "sha": "2487ecb376935c1a5e1325201699e27968fa24cfb5d5121088a0d9ac1fcea803",
        "size": 403654, "ext": (1580, 1626), "unknown": 8, "green": 0,
    },
}


def test_new_three_public_samples_hash_license_findings():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    by = {s["sample_id"]: s for s in reg}
    assert len(by) >= 7
    for sid, exp in NEW.items():
        s = by[sid]
        data = (ROOT / exp["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == s["sha256"] == exp["sha"]
        assert len(data) == s["size_bytes"] == exp["size"]
        assert (s["extraction"]["extracted_records"],
                s["extraction"]["total_records"]) == exp["ext"]
        assert s["expected_worst_level"] == "unknown"
        assert s["annotated_issues"] == [] and s["annotation_note"]
        lv = [f["level"] for f in s["findings"]]
        assert lv.count("unknown") == exp["unknown"], sid
        assert lv.count("green") == exp["green"], sid
        assert lv.count("red") == 0 and lv.count("yellow") == 0
        d = (ROOT / exp["file"]).parent
        assert "MIT License" in (d / "LICENSE").read_text(encoding="utf-8")
        md = (d / "LICENSE_AND_SOURCE.md").read_text(encoding="utf-8")
        assert exp["sha"] in md and "未改写" in md
        if sid.startswith("third-party-ros-car"):
            assert (d / "THIRD_PARTY_NOTICES.md").exists()
            assert "Apache-2.0" in (d / "THIRD_PARTY_NOTICES.md").read_text(
                encoding="utf-8")
    # v1.56 当前实测：IOX-77 多 PCB 段未明确选板，板框 BRD-SIZE-ERR 灰；
    # 旧 v1.32 的 69×42mm 双绿仅为历史测量，不再当作当前结果。
    iox = by["third-party-iox-77-devboard-f441a880"]
    brd = [f for f in iox["findings"]
           if f["rule_id"].startswith("BRD-SIZE")]
    assert len(brd) == 1 and brd[0]["rule_id"] == "BRD-SIZE-ERR"
    assert brd[0]["level"] == "unknown"
    assert not any(f["level"] == "green" for f in iox["findings"])
    assert any(f["rule_id"] == "ORDER-PARAMS"
               and "层数" in f["detail"] and "板厚" in f["detail"]
               for f in iox["findings"])


def test_seven_sample_metrics_results_md_consistency():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    ids = [s["sample_id"] for s in reg]
    assert len(ids) == len(set(ids)) >= 7
    m = real_samples.compute_real_metrics(reg)
    assert m["sample_count"] == m["scored_count"] == len(ids)
    assert m["recall"]["value"] is None and m["tp"] == 0
    assert m["fn"] == 0 and m["fp"] == 0
    # 基础 7 块为 55 灰/57 条；后续追加样本可能含 2 条板框绿
    assert m["gray_share"]["k"] >= 55 and m["gray_share"]["n"] >= 57
    assert m["gray_share"]["k"] <= m["gray_share"]["n"]
    assert abs(m["gray_share"]["value"]
               - m["gray_share"]["k"] / m["gray_share"]["n"]) < 1e-9
    assert m["parse_success_rate"]["value"] == 1.0
    assert m["parse_success_rate"]["n"] == len(ids)
    md = (ROOT / "benchmark" / "RESULTS_REAL.md").read_text(encoding="utf-8")
    assert md == real_samples.render_markdown(reg, m)
    assert f"登记合格样本：{len(ids)} 块" in md
    assert f"{m['gray_share']['k']}/{m['gray_share']['n']}" in md
    for sid in NEW:
        assert sid in md
    for s in reg:
        assert hashlib.sha256((ROOT / s["file"]).read_bytes()).hexdigest() == s["sha256"]
