"""zipapp 离线打包测试（v0.21）：构建、内嵌清单、四色灯冒烟、
异目录内嵌规则、显式坏 --rules 不偷换内嵌版、可复现构建。"""
import hashlib
import importlib.util
import subprocess
import sys
import zipfile
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent


def _load_builder():
    spec = importlib.util.spec_from_file_location(
        "build_zipapp", REPO_DIR / "tools" / "build_zipapp.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_zipapp_build_contents_and_demo(tmp_path):
    builder = _load_builder()
    target = tmp_path / "couponguard.pyz"
    builder.build(target)
    names = zipfile.ZipFile(target).namelist()
    for required in ("__main__.py", "couponguard.py", "rules.toml",
                     "demo/manifest.json", "demo/green-normal.json",
                     "demo/yellow-enig.json", "demo/red-bga.json",
                     "demo/gray-unknown.json"):
        assert required in names, required
    proc = subprocess.run(
        [sys.executable, str(target), "--demo"],
        capture_output=True, text=True, timeout=120, cwd=tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    for sid in ("green-normal", "yellow-enig", "red-bga",
                "gray-unknown"):
        assert sid in proc.stdout


def test_zipapp_embedded_rules_and_explicit_rules_not_swapped(tmp_path):
    builder = _load_builder()
    target = tmp_path / "couponguard.pyz"
    builder.build(target)
    green = REPO_DIR / "demo" / "green-normal.json"
    # 异目录运行：同目录无 rules.toml，靠内嵌规则全绿
    proc = subprocess.run(
        [sys.executable, str(target), str(green)],
        capture_output=True, text=True, timeout=60, cwd=tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    # 显式 --rules 指向不存在文件：如实退出 2，不偷换内嵌版假绿
    proc = subprocess.run(
        [sys.executable, str(target), "--rules",
         str(tmp_path / "nope.toml"), str(green)],
        capture_output=True, text=True, timeout=60, cwd=tmp_path)
    assert proc.returncode == 2, proc.stdout + proc.stderr


def test_zipapp_reproducible_build(tmp_path):
    builder = _load_builder()
    a, b = tmp_path / "a.pyz", tmp_path / "b.pyz"
    builder.build(a)
    builder.build(b)
    assert hashlib.sha256(a.read_bytes()).hexdigest() == \
        hashlib.sha256(b.read_bytes()).hexdigest()
