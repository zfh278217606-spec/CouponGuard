"""v0.18 demo/ 演示数据包回归：四样本 hash/灯色/退出码与
run_demo.py 一键复现（输出到临时目录，不污染仓库）。"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo"


def test_demo_manifest_hashes_and_synthetic_labels():
    manifest = json.loads(
        (DEMO / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["synthetic"] is True
    assert [s["expected_worst_level"] for s in manifest["samples"]] \
        == ["green", "yellow", "red", "unknown"]
    assert [s["expected_exit_code"] for s in manifest["samples"]] \
        == [0, 0, 1, 3]
    for sample in manifest["samples"]:
        data = (DEMO / sample["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == sample["sha256"]
        board = json.loads(data)
        assert board["synthetic"] is True
        assert "合成" in board["name"]


def test_run_demo_reproduces_all_four(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(DEMO / "run_demo.py"),
         "--output", str(tmp_path)],
        capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    summary = json.loads(
        (tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["all_ok"] is True
    assert [s["exit_code"] for s in summary["samples"]] == [0, 0, 1, 3]
    for sample in summary["samples"]:
        assert (tmp_path / sample["report_txt"]).is_file()
        assert (tmp_path / sample["report_html"]).is_file()
