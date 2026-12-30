"""v0.64 官方 CLI 只读桥接骨架：探测失败/超时/非零/垃圾
输出全灰灯，正常版本只记录不给绿（DRC 未运行、命令
模板 UNVERIFIED）。mock subprocess，不依赖真机 lceda-pro。
"""
import subprocess
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cli_bridge


def _proc(returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(
        args=["lceda-pro", "--version"], returncode=returncode,
        stdout=stdout, stderr=stderr)


def _gray(findings):
    assert len(findings) == 1
    f = findings[0]
    assert f["level"] == "unknown", f
    assert f["rule_id"] == "OFFICIAL-CLI-001"
    assert f["coupon_impact"] == "unknown"
    return f


def test_not_found_gray():
    with mock.patch.object(cli_bridge.shutil, "which",
                           return_value=None):
        f = _gray(cli_bridge.check_official_cli(
            search_paths=(), environ={}))
    assert f["cli_available"] is False
    assert f["cli_path"] is None
    assert "未找到" in f["detail"]


def test_env_override_missing_gray_no_fallback():
    f = _gray(cli_bridge.check_official_cli(
        search_paths=(),
        environ={cli_bridge.ENV_OVERRIDE: "/nonexistent/lceda-pro"}))
    assert f["cli_available"] is False
    assert "文件不存在" in f["detail"]


def test_timeout_gray():
    with mock.patch.object(cli_bridge.shutil, "which",
                           return_value="/fake/lceda-pro"), \
            mock.patch.object(
                cli_bridge.subprocess, "run",
                side_effect=subprocess.TimeoutExpired(
                    cmd="lceda-pro", timeout=5)):
        f = _gray(cli_bridge.check_official_cli(
            search_paths=(), environ={}))
    assert f["cli_available"] is False
    assert "超时" in f["detail"]


def test_nonzero_exit_gray():
    with mock.patch.object(cli_bridge.shutil, "which",
                           return_value="/fake/lceda-pro"), \
            mock.patch.object(cli_bridge.subprocess, "run",
                              return_value=_proc(1, "", "boom")):
        f = _gray(cli_bridge.check_official_cli(
            search_paths=(), environ={}))
    assert f["cli_available"] is False
    assert "非零退出" in f["detail"]


def test_garbage_output_gray():
    with mock.patch.object(cli_bridge.shutil, "which",
                           return_value="/fake/lceda-pro"), \
            mock.patch.object(
                cli_bridge.subprocess, "run",
                return_value=_proc(0, "hello no version here")):
        f = _gray(cli_bridge.check_official_cli(
            search_paths=(), environ={}))
    assert f["cli_available"] is False
    assert f["cli_version"] is None
    assert "解析不出版本号" in f["detail"]


def test_oserror_gray():
    with mock.patch.object(cli_bridge.shutil, "which",
                           return_value="/fake/lceda-pro"), \
            mock.patch.object(cli_bridge.subprocess, "run",
                              side_effect=OSError("exec format")):
        f = _gray(cli_bridge.check_official_cli(
            search_paths=(), environ={}))
    assert f["cli_available"] is False
    assert "无法执行" in f["detail"]


def test_version_recorded_but_still_gray():
    # 探测成功只记录版本：DRC 未运行、模板 UNVERIFIED，
    # 恒灰灯，绝不假绿
    with mock.patch.object(cli_bridge.shutil, "which",
                           return_value="/fake/lceda-pro"), \
            mock.patch.object(
                cli_bridge.subprocess, "run",
                return_value=_proc(0, "lceda-pro 4.1.140\n")) as run:
        f = _gray(cli_bridge.check_official_cli(
            search_paths=(), environ={}))
    assert f["cli_available"] is True
    assert f["cli_version"] == "4.1.140"
    assert f["cli_source"] == "path"
    assert "UNVERIFIED" in f["detail"]
    # 纯标准库 subprocess、不用 shell、带超时
    args, kwargs = run.call_args
    assert args[0] == ["/fake/lceda-pro", "--version"]
    assert kwargs.get("shell") in (None, False)
    assert kwargs.get("timeout")


def test_candidate_path_hit_marked_unverified(tmp_path=None):
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / "lceda-pro"
        exe.write_text("#!/bin/sh\n", encoding="utf-8")
        with mock.patch.object(cli_bridge.shutil, "which",
                               return_value=None), \
                mock.patch.object(
                    cli_bridge.subprocess, "run",
                    return_value=_proc(0, "version 4.1.70")):
            f = _gray(cli_bridge.check_official_cli(
                search_paths=(str(exe),), environ={}))
    assert f["cli_source"] == "candidate"
    assert f["cli_version"] == "4.1.70"
    assert "UNVERIFIED" in f["detail"]


def test_templates_unverified_not_executable():
    for name in ("drc", "project_info"):
        tpl = cli_bridge.COMMAND_TEMPLATES[name]
        assert tpl["status"] == "UNVERIFIED"
        assert tpl["argv"] is None
    assert cli_bridge.COMMAND_TEMPLATES["version"]["argv"] == \
        ("{exe}", "--version")
