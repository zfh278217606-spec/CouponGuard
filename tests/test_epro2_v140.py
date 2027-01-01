"""v1.40：epro2 新格式（.epru 为 `{meta}||{data}|` 行）初步支持。

- parse_epro_archive 识别 .epru 首行是否 epru2 日志格式，走
  parse_epru2_bytes_multi：按 DOCHEAD 行头拆多文档段，复用旧 eprj3
  parse_record_line/resolve_records 与 native 防御提取，format 标
  epru2-log，parse_project 增 epru2_field_layout 待复验灰灯与
  stats.epru2_documents；旧 .epro JSON 数组路径不变。
- 新增第 16 块公开样本 easyeda/easyeda-viewer 官方 Apache-2.0
  RA6E2.epro2：坏行从 11756 降为 0，文档 97、元件 220、提取
  1650/3348=49.28%，findings 31 灰 + 3 绿（无红/黄），exit3；
  几何/字段/单位仍待 dot 独立复验，不冒称生产几何绿灯。
- 16 块来自 11 个上游仓库，findings 157（灰 150，绿 7），
  GRAY 150/157=0.955，解析 16/16，worst 16/16。
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402
from benchmark import real_samples  # noqa: E402

SID = "third-party-easyeda-ra6e2-epro2-f7d44877"
FILE = "benchmark/samples/easyeda-ra6e2-epro2-f7d44877/RA6E2.epro2"
SHA = "39a1686a90edd94721611e83df0093a6602e044b36200cbd5a6432c14d9734b5"
COMMIT = "f7d4487768be0a56b4746c58dae6e3b0e3e2089a"


def test_epru2_detection_and_synthetic_sections():
    epru2 = (b'{"type":"DOCHEAD","ticket":1}||'
             b'{"docType":"PCB","uuid":"u1"}|\n'
             b'{"type":"COMPONENT","ticket":2,"id":"e1"}||'
             b'{"x":1,"y":2,"rotation":0}|\n')
    assert eprj3_parser._looks_like_epru2(epru2) is True
    assert eprj3_parser._looks_like_epru2(
        b'["PAD","e1",0,"",1,"1",10,20,0]\n') is False
    docs = eprj3_parser.parse_epru2_bytes_multi(epru2, source="t.epru")
    assert len(docs) == 1
    d = docs[0]
    assert d["format"] == "epru2-log" and d["kind"] == "pcb"
    assert d["doc_type"] == "PCB" and d["bad_lines"] == 0
    assert d["truncated"] is False
    assert d["record_counts"].get("COMPONENT") == 1
    assert any(r["type"] == "COMPONENT" and r["inner"]["x"] == 1
               for r in d["_records"])
    # 两个 DOCHEAD 段拆两份文档，kind 按 docType 分开
    multi = (b'{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|\n'
             b'{"type":"PAD","ticket":2,"id":"p1"}||{"x":1}|\n'
             b'{"type":"DOCHEAD","ticket":3}||{"docType":"SCH"}|\n'
             b'{"type":"WIRE","ticket":4,"id":"w1"}||{"x":2}|\n')
    docs2 = eprj3_parser.parse_epru2_bytes_multi(multi, source="m.epru")
    assert [d["kind"] for d in docs2] == ["pcb", "sch"]
    assert all(d["bad_lines"] == 0 for d in docs2)


def test_epro2_sample_and_16_metrics():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    assert len(reg) >= 16
    by = {s["sample_id"]: s for s in reg}
    s = by[SID]
    data = (ROOT / FILE).read_bytes()
    assert hashlib.sha256(data).hexdigest() == s["sha256"] == SHA
    assert len(data) == s["size_bytes"] == 1370446
    assert s["source_url"].endswith("/tree/" + COMMIT)
    assert s["expected_worst_level"] == "unknown"
    assert s["annotated_issues"] == []
    assert (s["extraction"]["extracted_records"],
            s["extraction"]["total_records"]) == (1650, 3348)
    assert abs(s["extraction"]["rate"] - 1650 / 3348) < 1e-6
    from collections import Counter
    lv = Counter(f["level"] for f in s["findings"])
    assert lv == Counter({"unknown": 33, "green": 1})
    d = (ROOT / FILE).parent
    lic = (d / "LICENSE").read_text(encoding="utf-8")
    assert "Apache License" in lic and "Version 2.0" in lic
    md = (d / "LICENSE_AND_SOURCE.md").read_text(encoding="utf-8")
    assert SHA in md and COMMIT in md and "Apache-2.0" in md
    # 保留发布版登记。当前 CLI 不能将未确认的铜层计数判绿。
    proc = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(ROOT / FILE),
         "--json"], capture_output=True, text=True, encoding="utf-8",
        timeout=240)
    assert proc.returncode == 3, proc.stdout[-200:]
    i = proc.stdout.find('{\n  "findings"')
    payload = json.loads(proc.stdout[i:])
    assert payload["extraction"]["extracted_records"] == 1650
    assert payload["extraction"]["total_records"] == 3348
    lv2 = Counter(f["level"] for f in payload["findings"])
    assert lv2 == Counter({"unknown": 34})
    assert Counter(f["rule_id"] for f in payload["findings"]) == Counter(
        f["rule_id"] for f in s["findings"])
    ir = eprj3_parser.parse_project(ROOT / FILE)
    assert ir["stats"]["epru2_documents"] > 0
    assert any(u.get("field") == "epru2_field_layout"
               for u in ir.get("unknowns", []))
    m = real_samples.compute_real_metrics(reg)
    assert m["sample_count"] == m["scored_count"] == len(reg)
    assert m["gray_share"]["k"] >= 150 and m["gray_share"]["n"] >= 157
    assert abs(m["gray_share"]["value"]
               - m["gray_share"]["k"] / m["gray_share"]["n"]) < 1e-9
    assert m["parse_success_rate"]["value"] == 1.0
    assert m["parse_success_rate"]["n"] == len(reg)
    repos = {x["source"].split(" @")[0].replace("GitHub ", "") for x in reg}
    assert len(repos) >= 11, repos
    out_md = (ROOT / "benchmark" / "RESULTS_REAL.md").read_text(encoding="utf-8")
    assert out_md == real_samples.render_markdown(reg, m)
    assert f"登记合格样本：{len(reg)} 块" in out_md
    assert f"{m['gray_share']['k']}/{m['gray_share']['n']}" in out_md
