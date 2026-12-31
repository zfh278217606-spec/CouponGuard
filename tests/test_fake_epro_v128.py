"""v1.28（dot 16:34 残余）：普通 ZIP 改名为 .epro 的类型提示一致性。

旧版把普通 ZIP 伪 .epro 当工程包解析：产出 BoardIR 后只报一条
笼统灰灯「解析有 0 行坏行、0 个截断文档、1 条警告，提取可能不完整」
并附带 7 条无关灰灯，类型提示与实际（包内没有任何嘉立创 EDA 工程
文档）不符；对比 v1.20 普通 .zip 已被 exit 2 友好拒绝。

现 eprj3_parser.ProjectInputError：.epro 包内无任何可解析工程文档
且无索引时按输入类型错误明确拒绝（CLI exit 2 / MCP isError，文案
说明 ZIP 成员扩展名、需要哪些工程文档、不把普通 ZIP 当工程解析），
不再输出误导性报告；真实工程包（含 UUID 无扩展名成员）路径不变。
"""
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import eprj3_parser  # noqa: E402
import mcp_server  # noqa: E402

REAL = ROOT / "benchmark" / "samples" / "rp2350-test-4df05174" / "RP2350.epro"


def _fake_epro(tmp_path, name="fake.epro", members=None):
    p = tmp_path / name
    if members is None:
        members = {"readme.txt": "not a project"}
    with zipfile.ZipFile(p, "w") as z:
        for k, v in members.items():
            z.writestr(k, v)
    return p


def _cli(path):
    return subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(path)],
        capture_output=True, text=True, encoding="utf-8", timeout=90)


def test_cli_fake_zip_epro_rejected_as_input_type_error(tmp_path):
    p = _fake_epro(tmp_path)
    proc = _cli(p)
    assert proc.returncode == 2, (proc.returncode, proc.stdout[-300:])
    err = proc.stderr
    assert "输入类型错误" in err
    assert "普通 ZIP 压缩包" in err and ".txt×1" in err
    assert "不是有效 .epro 工程包" in err
    assert ".epru" in err and "板子参数 JSON" in err
    assert "codec can't decode" not in err and "Traceback" not in err
    # 不再输出误导性报告/笼统解析完整性灰灯
    assert "不能白嫖" not in proc.stdout
    assert "IR-PARSE-WARNINGS" not in proc.stdout
    # 空 ZIP 同样拒绝并说明空压缩包
    empty = _fake_epro(tmp_path, "empty.epro", {})
    pe = _cli(empty)
    assert pe.returncode == 2
    assert "空压缩包" in pe.stderr and "不是有效 .epro 工程包" in pe.stderr


def test_mcp_fake_zip_epro_is_error_with_consistent_hint(tmp_path):
    p = _fake_epro(tmp_path)
    r = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board", "arguments": {"path": str(p)}}},
        allowed_roots=[str(tmp_path)])
    assert r["result"]["isError"] is True
    txt = r["result"]["content"][0]["text"]
    assert "普通 ZIP 压缩包" in txt and "不是有效 .epro 工程包" in txt
    assert "IR-PARSE-WARNINGS" not in txt


def test_parser_error_class_and_real_sample_unaffected(tmp_path):
    p = _fake_epro(tmp_path)
    try:
        eprj3_parser.parse_project(p)
    except eprj3_parser.ProjectInputError as exc:
        assert "普通 ZIP 压缩包" in str(exc)
    else:
        raise AssertionError("普通 ZIP 伪 .epro 应拒绝")
    # 真实 .epro（UUID 无扩展名成员嗅探路径）不受影响
    assert REAL.exists()
    ir = eprj3_parser.parse_project(REAL)
    assert ir["project"]["source_kind"] == "epro-archive"
    assert len(ir["documents"]) > 0
    assert ir["stats"]["extraction_total_records"] > 0
