"""v0.63 一键上手：--version、install.sh/install.ps1 存在性与
关键内容、zipapp --demo 退出码、改名无后缀归档内嵌规则。

install.sh 全流程已在本地以 file:// URL 实测（下载→sha256
校验→--demo 自检→生成启动脚本）；自动化测试不联网，只断言
脚本关键防线在场（无管理员、校验、自检后才替换、中文失败
提示），防止后续改动把防线改没。install.ps1 同理只做内容
断言（CI 无 Windows），真实 Windows 实测状态见 README。
"""
import importlib.util
import subprocess
import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_DIR))


def _load_builder():
    spec = importlib.util.spec_from_file_location(
        "build_zipapp", REPO_DIR / "tools" / "build_zipapp.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_version_flag():
    import couponguard
    assert couponguard.__version__ == "1.99.56"
    proc = subprocess.run(
        [sys.executable, str(REPO_DIR / "couponguard.py"), "--version"],
        capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert "CouponGuard 1.99.56" in proc.stdout
    assert couponguard.RULE_VERSION in proc.stdout


def test_install_scripts_exist_and_keep_safety_rails():
    sh = (REPO_DIR / "install.sh").read_text(encoding="utf-8")
    ps1 = (REPO_DIR / "install.ps1").read_text(encoding="utf-8")
    raw = ("https://raw.githubusercontent.com/"
           "zfh278217606-spec/CouponGuard/main/dist/couponguard.pyz")
    for script in (sh, ps1):
        assert raw in script
        assert "sha256" in script.lower()          # 完整性校验
        assert "--demo" in script                  # 自检后才替换
        assert "3, 11" in script or "3,11" in script  # Python 版本门槛
        assert "下载失败" in script                # 中文失败提示
        assert "未被动过" in script                # 失败不毁旧版
        assert "未校验" in script                  # 拿不到校验明说
    # 无管理员权限：不许出现 sudo / 提权 / 改系统 PATH
    assert "sudo" not in sh
    assert "RunAs" not in ps1
    assert "'Machine'" not in ps1 and '"Machine"' not in ps1
    assert "'User'" in ps1  # 只动当前用户 PATH
    # 临时文件须带 .pyz 后缀（旧版归档内嵌规则靠后缀识别）
    assert ".tmp.$$.pyz" in sh
    assert "+ '.pyz'" in ps1


def test_install_ps1_has_utf8_bom():
    """v1.07.1：install.ps1 必须带 UTF-8 BOM，否则 Windows PowerShell
    5.1 按 ANSI 解析中文会报 Missing closing '}'（本机实测失败）。"""
    raw = (REPO_DIR / "install.ps1").read_bytes()
    assert raw[:3] == b"\xef\xbb\xbf", "install.ps1 缺 UTF-8 BOM"
    text = raw[3:].decode("utf-8")
    assert "COUPONGUARD_HOME" in text and "--demo" in text
    assert "Missing closing" not in text


def test_zipapp_demo_and_version_exit_codes(tmp_path):
    builder = _load_builder()
    target = tmp_path / "couponguard.pyz"
    builder.build(target)
    # 构建须产出同名 sha256 校验文件供安装脚本校验
    sidecar = Path(str(target) + ".sha256")
    assert sidecar.is_file()
    import hashlib
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    assert sidecar.read_text(encoding="utf-8").split()[0] == digest

    proc = subprocess.run([sys.executable, str(target), "--demo"],
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    proc = subprocess.run([sys.executable, str(target), "--version"],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert "CouponGuard 1.99.56" in proc.stdout


def test_renamed_archive_without_suffix_still_reads_embedded_rules(tmp_path):
    """v0.63 回归：一键安装临时文件名不带 .pyz 时，内嵌
    rules.toml 曾认不出导致 --demo 全灰退出码 2。归档识别
    改为认内容（zipfile.is_zipfile）不认后缀。"""
    builder = _load_builder()
    target = tmp_path / "couponguard.pyz"
    builder.build(target)
    renamed = tmp_path / ".couponguard.tmp.12345"
    renamed.write_bytes(target.read_bytes())
    proc = subprocess.run(
        [sys.executable, str(renamed),
         str(REPO_DIR / "demo" / "green-normal.json")],
        capture_output=True, text=True, timeout=60, cwd=tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
