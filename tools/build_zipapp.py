#!/usr/bin/env python3
"""CouponGuard zipapp 离线打包（v0.21）。

生成 dist/couponguard.pyz 单文件：内嵌全部顶层模块、rules.toml
与 demo 四色灯样本（+ manifest），零第三方依赖，Python 3.11+。
评审现场断网/没克隆仓库时，一条命令即可跑：

    python3 tools/build_zipapp.py          # 构建 dist/couponguard.pyz
    python3 dist/couponguard.pyz --demo    # 四色灯冒烟（合成样本）
    python3 dist/couponguard.pyz <工程.epro> --checks erc,power

构建后自动冒烟：--demo 四样本退出码/灯色断言 + 绿样本单跑，
任一不符构建失败退出 1，不产出假绿包。文件时间戳固定，
同源码重复构建字节一致。
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import zipapp
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = REPO_DIR / "dist"
TARGET = DIST_DIR / "couponguard.pyz"
# 固定时间戳（2026-12-29）保证可复现构建
_FIXED_MTIME = 1798761600

_MAIN_PY = '''\
"""CouponGuard zipapp 入口（v0.21，tools/build_zipapp.py 生成）。

--demo：跑内嵌绿/黄/红/灰四合成样本，断言退出码与最严重灯色；
其余参数原样透传 couponguard.main()。样本全部合成构造、
非真实工程；规则读内嵌 rules.toml（--rules 可覆盖）。
"""
import hashlib
import io
import json
import sys
import tempfile
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

_RANK = {"green": 0, "yellow": 1, "unknown": 2, "red": 3}
_ICON = {"green": "🟢", "yellow": "🟡", "red": "🔴", "unknown": "⚪"}


def _archive():
    return Path(__file__).resolve().parent


def _run_demo():
    import couponguard
    archive = _archive()
    try:
        with zipfile.ZipFile(archive) as zf:
            manifest = json.loads(
                zf.read("demo/manifest.json").decode("utf-8"))
            samples = manifest["samples"]
            blobs = {s["file"]: zf.read("demo/" + s["file"])
                     for s in samples}
    except Exception as exc:
        print(f"内嵌 demo 读取失败：{exc}", file=sys.stderr)
        return 2
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        for sample in samples:
            blob = blobs[sample["file"]]
            problems = []
            if hashlib.sha256(blob).hexdigest() != sample["sha256"]:
                problems.append("sha256 与 manifest 不符，样本已被改动")
            path = Path(tmp) / sample["file"]
            path.write_bytes(blob)
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = couponguard.main([str(path), "--json"])
            findings = []
            marker = buf.getvalue().rfind("\\n{")
            if marker >= 0:
                try:
                    findings = json.loads(
                        buf.getvalue()[marker + 1:]).get("findings") or []
                except ValueError:
                    problems.append("--json 输出无法解析")
            levels = [f.get("level") for f in findings
                      if isinstance(f, dict) and f.get("level") in _RANK]
            worst = max(levels, key=lambda lv: _RANK[lv]) if levels \\
                else "unknown"
            rule_ids = {f.get("rule_id") for f in findings
                        if isinstance(f, dict)}
            if code != sample["expected_exit_code"]:
                problems.append(
                    f"退出码 {code} != 预期 {sample['expected_exit_code']}")
            if worst != sample["expected_worst_level"]:
                problems.append(
                    f"最严重灯色 {worst} != 预期 "
                    f"{sample['expected_worst_level']}")
            for rid in sample.get("expected_rule_ids", []):
                if rid not in rule_ids:
                    problems.append(f"缺预期 rule_id {rid}")
            ok = not problems
            failures += 0 if ok else 1
            print(f"{'✅' if ok else '❌'} {sample['id']}："
                  f"{_ICON[worst]} {worst}，退出码 {code}"
                  + (f"；问题：{'；'.join(problems)}" if problems else ""))
    print("demo 样本全部合成构造、非真实工程；"
          "灰灯=待确认不等于通过（退出码 3）")
    return 0 if failures == 0 else 1


def main():
    argv = sys.argv[1:]
    if argv and argv[0] == "--demo":
        return _run_demo()
    if not argv:
        print("用法：python3 couponguard.pyz --demo | "
              "<输入> [couponguard 参数…]（--help 看全部参数）")
        return 2
    import couponguard
    return couponguard.main(argv)


if __name__ == "__main__":
    sys.exit(main())
'''


def _stage(stage: Path) -> list[str]:
    """把模块/规则/demo 样本拷进 staging，返回内嵌文件清单。"""
    names = []
    for src in sorted(REPO_DIR.glob("*.py")):
        shutil.copyfile(src, stage / src.name)
        names.append(src.name)
    shutil.copyfile(REPO_DIR / "rules.toml", stage / "rules.toml")
    names.append("rules.toml")
    demo_dir = stage / "demo"
    demo_dir.mkdir()
    for src in sorted((REPO_DIR / "demo").glob("*.json")):
        shutil.copyfile(src, demo_dir / src.name)
        names.append(f"demo/{src.name}")
    (stage / "__main__.py").write_text(_MAIN_PY, encoding="utf-8")
    names.append("__main__.py")
    for path in [stage, *stage.rglob("*")]:
        os.utime(path, (_FIXED_MTIME, _FIXED_MTIME))
    return names


def build(target: Path = TARGET) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "app"
        stage.mkdir()
        names = _stage(stage)
        if target.exists():
            target.unlink()
        zipapp.create_archive(
            stage, target,
            interpreter="/usr/bin/env python3", compressed=True)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    # v0.63：一键安装脚本靠同名 .sha256 校验下载完整性
    Path(str(target) + ".sha256").write_text(
        f"{digest}  {target.name}\n", encoding="utf-8")
    print(f"已生成 {target}（{target.stat().st_size} 字节，"
          f"内嵌 {len(names)} 文件，sha256 {digest[:16]}…）")
    return target


def smoke(target: Path = TARGET) -> int:
    """构建后冒烟：--demo 四色灯 + 异目录单跑绿样本（验内嵌规则）。"""
    proc = subprocess.run(
        [sys.executable, str(target), "--demo"],
        capture_output=True, text=True, timeout=120)
    print(proc.stdout, end="")
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        print("冒烟失败：--demo 四色灯未全部符合预期", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        green = REPO_DIR / "demo" / "green-normal.json"
        proc = subprocess.run(
            [sys.executable, str(target), str(green)],
            capture_output=True, text=True, timeout=60, cwd=tmp)
        if proc.returncode != 0:
            print(proc.stdout, proc.stderr, file=sys.stderr)
            print("冒烟失败：异目录绿样本未全绿（内嵌 rules.toml "
                  "未生效？）", file=sys.stderr)
            return 1
    print("冒烟通过：四色灯符合预期，内嵌 rules.toml 生效")
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    target = Path(argv[0]) if argv else TARGET
    build(target)
    return smoke(target)


if __name__ == "__main__":
    sys.exit(main())
