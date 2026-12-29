"""v0.46 提取率统计：IR stats.extraction_rate + CLI/JSON 呈现。

口径：已提取/目标记录总数（COMPONENT/NET/LINE/PAD/VIA/
板框 POLY/LAYER），辅助记录不进分母；分母 0 时 rate=None，
不报 0% 也不报 100%。样本为合成记录（真实数组形态同
v0.45 dot 定版），不宣称真实工程提取率。
"""
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import couponguard as cg  # noqa: E402
import eprj3_parser  # noqa: E402

REAL_PAD = ["PAD", "e2", 0, "CG_TEST_A", 1, "A", 500, 500, 0,
            ["ROUND", 0.03937, 0.03937], ["ELLIPSE", 60, 60], [],
            0, 0, 0, 0, 0, None, None, None, None, 0]
REAL_LINE = ["LINE", "e5", 0, "CG_TEST_A", 1, 500, 500, 600, 500,
             1, 0]
REAL_VIA = ["VIA", "e245", 0, "LUX", "", 4119, 2455.8, 12, 24, 0,
            None, None, 0, []]
REAL_POLY = ["POLY", "e1", 0, "", 11, 10,
             [0, 0, "L", 0, 1181, 1575, 1181, 1575, 0, 0, 0], 0]
NET = ["NET", "CG_TEST_A", None, None, 1, None, 0, None]


def _epro(tmp_path, records, name="real.epro"):
    lines = [{"type": "DOCHEAD", "docType": "PCB"},
             {"type": "CANVAS"}] + records
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("project2.json", json.dumps({"name": "Real"}))
        zf.writestr("documents/uuid-pcb",
                    "\n".join(json.dumps(x) for x in lines))
    return path


def test_extraction_rate_all_extracted(tmp_path):
    ir = eprj3_parser.parse_project(
        _epro(tmp_path, [NET, REAL_POLY, REAL_PAD, REAL_LINE,
                         REAL_VIA]))
    stats = ir["stats"]
    assert stats["extraction_total_records"] == 5
    assert stats["extraction_extracted_records"] == 5
    assert stats["extraction_rate"] == 1.0
    assert stats["extraction_by_type"]["PAD"] == {
        "extracted": 1, "total": 1, "rate": 1.0}
    assert "目标记录" in stats["extraction_denominator"]


def test_extraction_rate_partial(tmp_path):
    records = [
        NET,
        ["NET", "0123456789abcdef", None],   # 无可识别网络名
        REAL_POLY, REAL_PAD, ["PAD", "bad-pad"],
        REAL_LINE, ["LINE", "bad-line"],
        REAL_VIA,
        ["COMPONENT", "c1", 0, 0, 0, 1],
        ["TEXT", "t1", 0, "silk"],           # 辅助记录不进分母
    ]
    ir = eprj3_parser.parse_project(_epro(tmp_path, records))
    stats = ir["stats"]
    assert stats["extraction_total_records"] == 9
    assert stats["extraction_extracted_records"] == 6
    assert stats["extraction_rate"] == round(6 / 9, 6)
    assert stats["extraction_by_type"]["PAD"]["rate"] == 0.5
    assert stats["extraction_by_type"]["NET"] == {
        "extracted": 1, "total": 2, "rate": 0.5}
    assert "TEXT" not in stats["extraction_by_type"]


def test_extraction_rate_zero_denominator_none(tmp_path):
    path = tmp_path / "empty.epru"
    path.write_text("\n".join(json.dumps(x) for x in [
        {"type": "DOCHEAD", "docType": "PCB"},
        {"type": "CANVAS"},
        ["TEXT", "t1", 0, "hello"],
    ]), encoding="utf-8")
    ir = eprj3_parser.parse_project(path)
    assert ir["stats"]["extraction_total_records"] == 0
    assert ir["stats"]["extraction_rate"] is None
    assert ir["stats"]["extraction_by_type"] == {}
    summary = cg.ir_summary(ir)
    assert "提取率：⚪ 无目标记录" in summary
    assert "100%" not in summary.split("提取率")[1].split("\n")[0] \
        or "不报 100%" in summary


def test_cli_and_json_present_extraction(tmp_path):
    path = _epro(tmp_path, [NET, REAL_POLY, REAL_PAD,
                            ["PAD", "bad-pad"]])
    proc = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"),
         str(path), "--json"],
        capture_output=True, text=True)
    assert "提取率：75.0%（已提取 3/目标记录 4" in proc.stdout
    payload = json.loads(proc.stdout[proc.stdout.rfind("\n{") + 1:])
    assert payload["extraction"]["rate"] == 0.75
    assert payload["extraction"]["extracted_records"] == 3
    assert payload["extraction"]["total_records"] == 4
    assert payload["extraction"]["by_type"]["PAD"]["rate"] == 0.5


def test_cli_json_input_extraction_none():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"),
         str(ROOT / "examples" / "normal.json"), "--json"],
        capture_output=True, text=True)
    payload = json.loads(proc.stdout[proc.stdout.rfind("\n{") + 1:])
    # JSON 板参输入没有工程提取过程，不冒充提取率
    assert payload["extraction"] is None
