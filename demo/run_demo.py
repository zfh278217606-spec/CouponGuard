#!/usr/bin/env python3
"""CouponGuard 演示数据包一键复现（v0.18）。

跑 demo/manifest.json 登记的绿/黄/红/灰四样本（全部合成构造，
非真实工程），逐个断言退出码、最严重灯色与关键 rule_id，
并把每份报告写到 demo/output/<样本>.txt 与 .html，
汇总写 demo/output/summary.json。

用法：python3 demo/run_demo.py [--output DIR]
退出码：0 四样本全部符合预期；1 任一样本不符（hash 不符/
退出码或灯色不符）；2 manifest 缺失/损坏。
零第三方依赖，只用标准库；子进程跑仓库根目录 couponguard.py，
与用户手动运行同一条命令同口径。
"""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path

DEMO_DIR = Path(__file__).resolve().parent
REPO_DIR = DEMO_DIR.parent
_LEVEL_RANK = {"green": 0, "yellow": 1, "unknown": 2, "red": 3}


def _worst_level(findings):
    levels = [f.get("level") for f in findings if isinstance(f, dict)]
    known = [lv for lv in levels if lv in _LEVEL_RANK]
    if not known:
        return "unknown"
    return max(known, key=lambda lv: _LEVEL_RANK[lv])


def run(output_dir=None) -> int:
    manifest_path = DEMO_DIR / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        samples = manifest["samples"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"manifest 读取失败：{exc}", file=sys.stderr)
        return 2
    out_dir = Path(output_dir) if output_dir else DEMO_DIR / "output"
    out_dir.mkdir(parents=True, exist_ok=True)

    summary, failures = [], 0
    for sample in samples:
        sid = sample["id"]
        path = DEMO_DIR / sample["file"]
        problems = []
        digest = hashlib.sha256(path.read_bytes()).hexdigest() \
            if path.is_file() else None
        if digest != sample["sha256"]:
            problems.append(
                f"sha256 不符（manifest {sample['sha256'][:12]}…，"
                f"实际 {str(digest)[:12]}…），样本已被改动")
        proc = subprocess.run(
            [sys.executable, str(REPO_DIR / "couponguard.py"),
             str(path), "--json",
             "--html", str(out_dir / f"{sid}.html")],
            capture_output=True, text=True, timeout=60)
        # --json 输出在报告文本之后；v0.20 起为对象
        # {findings, cost_breakdown}，旧版为裸 findings 列表，
        # 两种都认。从最后一个顶层 '{'/'[' 起解析。
        findings, breakdown = [], None
        marker = max(proc.stdout.rfind("\n{"),
                     proc.stdout.rfind("\n["))
        if marker >= 0:
            try:
                payload = json.loads(proc.stdout[marker + 1:])
                if isinstance(payload, dict):
                    findings = payload.get("findings") or []
                    breakdown = payload.get("cost_breakdown")
                else:
                    findings = payload
            except ValueError:
                problems.append("--json 输出无法解析")
        else:
            problems.append("未找到 --json 输出")
        worst = _worst_level(findings)
        rule_ids = sorted({f.get("rule_id") for f in findings
                           if isinstance(f, dict) and f.get("rule_id")})
        if proc.returncode != sample["expected_exit_code"]:
            problems.append(
                f"退出码 {proc.returncode} != 预期 "
                f"{sample['expected_exit_code']}")
        if worst != sample["expected_worst_level"]:
            problems.append(
                f"最严重灯色 {worst} != 预期 "
                f"{sample['expected_worst_level']}")
        for rid in sample.get("expected_rule_ids", []):
            if rid not in rule_ids:
                problems.append(f"缺预期 rule_id {rid}")
        (out_dir / f"{sid}.txt").write_text(
            proc.stdout, encoding="utf-8")
        ok = not problems
        failures += 0 if ok else 1
        icon = {"green": "🟢", "yellow": "🟡", "red": "🔴",
                "unknown": "⚪"}[worst]
        print(f"{'✅' if ok else '❌'} {sid}：{icon} {worst}，"
              f"退出码 {proc.returncode}"
              + (f"；问题：{'；'.join(problems)}" if problems else ""))
        summary.append({
            "id": sid, "file": sample["file"], "synthetic": True,
            "sha256_ok": digest == sample["sha256"],
            "exit_code": proc.returncode,
            "expected_exit_code": sample["expected_exit_code"],
            "worst_level": worst,
            "expected_worst_level": sample["expected_worst_level"],
            "rule_ids": rule_ids,
            "free_possible": breakdown.get("free_possible")
                             if isinstance(breakdown, dict) else None,
            "problems": problems, "ok": ok,
            "report_txt": f"{sid}.txt", "report_html": f"{sid}.html",
        })
    (out_dir / "summary.json").write_text(
        json.dumps({"samples": summary,
                    "all_ok": failures == 0},
                   ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    print(f"报告已写入 {out_dir}（每样本 .txt/.html + summary.json）")
    if failures:
        print(f"{failures} 个样本不符合预期", file=sys.stderr)
        return 1
    print("四样本全部符合预期（绿 0 / 黄 0 / 红 1 / 灰 3）")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="CouponGuard 演示一键复现")
    ap.add_argument("--output", default=None,
                    help="报告输出目录（默认 demo/output）")
    sys.exit(run(ap.parse_args().output))
