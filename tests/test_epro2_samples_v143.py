"""v1.43：新增 easyeda-viewer viewer_fulltest/ReuseBlock epro2 样本（19/20）。

- 两块均来自 easyeda/easyeda-viewer @f7d44877（Apache-2.0），无板框
  但元件/封装/网络等可提取；覆盖「板框缺失如实 BRD-SIZE-ERR 灰灯、
  不编造尺寸」分支，无红/黄，exit3。
- 20 块来自 12 个上游仓库，findings 223 条（灰 219/223=0.982，绿 4；v1.56 当前实测），
  解析 20/20，worst 20/20，预登记缺陷 0，Recall/Precision 仍无样本。
"""
import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from benchmark import real_samples  # noqa: E402

S_VF = "third-party-easyeda-viewer-fulltest-epro2-f7d44877"
S_RB = "third-party-easyeda-reuseblock-a3967-epro2-f7d44877"
SHA_VF = "3dca9157a9cefefe30f4177a07c9e85ab83104eaf7dfb5d6626c64d8bcd6b68e"
SHA_RB = "c17291c2339b76c68653508a104dee4cc3390d3f54e9e43d57467e22272110c0"


def test_viewerfull_reuseblock_samples_and_grey_board():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    assert len(reg) == 20
    by = {s["sample_id"]: s for s in reg}
    vf, rb = by[S_VF], by[S_RB]
    assert vf["sha256"] == SHA_VF and vf["size_bytes"] == 882158
    assert (vf["extraction"]["extracted_records"],
            vf["extraction"]["total_records"]) == (606, 668)
    assert Counter(x["level"] for x in vf["findings"]) == Counter(
        {"unknown": 12, "green": 1})
    assert rb["sha256"] == SHA_RB and rb["size_bytes"] == 315582
    assert (rb["extraction"]["extracted_records"],
            rb["extraction"]["total_records"]) == (108, 128)
    assert Counter(x["level"] for x in rb["findings"]) == Counter(
        {"unknown": 8})
    for sid in (S_VF, S_RB):
        d = (ROOT / by[sid]["file"]).parent
        lic = (d / "LICENSE").read_text(encoding="utf-8")
        assert "Apache License" in lic and "Version 2.0" in lic
        md = (d / "LICENSE_AND_SOURCE.md").read_text(encoding="utf-8")
        assert by[sid]["sha256"] in md
        assert "f7d4487768be0a56b4746c58dae6e3b0e3e2089a" in md
        assert hashlib.sha256((ROOT / by[sid]["file"]).read_bytes()
                              ).hexdigest() == by[sid]["sha256"]
    # CLI 重跑：无板框如实灰灯，无红/黄、exit3
    for s in (vf, rb):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"),
             str(ROOT / s["file"]), "--json"], capture_output=True, text=True,
            encoding="utf-8", timeout=240)
        assert proc.returncode == 3, proc.stdout[-200:]
        i = proc.stdout.find('{\n  "findings"')
        pl = json.loads(proc.stdout[i:])
        # 逐条对照发布版登记。仅未确认的工程层数由绿改灰。
        assert Counter((x["rule_id"], x["level"]) for x in pl["findings"]) == Counter(
            (x["rule_id"], "unknown" if x["rule_id"] == "PCB-LAYERS-6" else x["level"])
            for x in s["findings"])
        brd = [x for x in pl["findings"]
               if x["rule_id"].startswith("BRD-SIZE")]
        assert len(brd) == 1 and brd[0]["rule_id"] == "BRD-SIZE-ERR"
        assert brd[0]["level"] == "unknown"
        assert "缺失或非法" in brd[0]["detail"]
        assert not any(x["level"] in ("red", "yellow")
                       for x in pl["findings"])


def test_20_sample_metrics_and_docs():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    m = real_samples.compute_real_metrics(reg)
    assert m["sample_count"] == m["scored_count"] == 20
    assert m["gray_share"]["k"] == 219 and m["gray_share"]["n"] == 223
    assert abs(m["gray_share"]["value"] - 219 / 223) < 1e-9
    assert m["parse_success_rate"]["value"] == 1.0
    assert m["parse_success_rate"]["n"] == 20
    assert m["worst_level_match"]["value"] == 1.0
    assert m["worst_level_match"]["n"] == 20
    repos = {x["source"].split(" @")[0].replace("GitHub ", "") for x in reg}
    assert len(repos) == 12, repos
    md = (ROOT / "benchmark" / "RESULTS_REAL.md").read_text(encoding="utf-8")
    assert md == real_samples.render_markdown(reg, m)
    assert "登记合格样本：20 块" in md and "219/223" in md
