"""CouponGuard 真实样本 Benchmark 骨架（v0.65，纯标准库）。

与合成变异 benchmark（benchmark/runner.py）严格隔离：真实指标
单独计分、单独呈现，禁止与合成指标合并成一个「总检出率」
（口径见 docs/REAL_BENCHMARK.md）。

登记表结构（每块真实样本一条 dict，JSON 可序列化）：
- sample_id：脱敏标识（不用真实工程名/账号/UUID 对外）
- name：样本名（脱敏后的展示名）
- source：来源（自有工程 / dot 真机 / 第三方开源+许可出处…）
- source_category：own / dot / third_party 之一
- desensitization_status：desensitized（已脱敏）/
  not_required（无需脱敏）/ pending（未脱敏，拒绝计入指标）
- annotated_issues：预登记标注问题清单，运行 CouponGuard
  之前登记，逐条 {rule_id, expected_level, description}；
  没有已知问题写空列表并在 annotation_note 注明「无」。
  缺标注（字段缺失/非列表/条目缺 rule_id 或预期灯色）
  一律拒绝计入指标，不静默当干净样本。
- expected_worst_level：预期最严重灯色
  red / yellow / green / unknown
- sha256 / frozen_date / run_version：脱敏版 hash 冻结与
  运行版本（可选，登记后补）
- findings / parse_ok：运行结果（可选；未运行不计分，
  解析失败 parse_ok=False 计入解析成功率分母）

计分严格口径（与合成一致）：预登记缺陷的 rule_id 出现且
灯色与预期一致（red/yellow）才算检出 TP；只报灰灯
（unknown）、绿灯或未出现一律 FN，GRAY 不算 TP。
无预登记依据的红/黄 Finding 计 FP（人工复核改判须追加
更正行留痕，不在本骨架内静默改分）。

当前真实样本尚未接入：登记表为空，指标输出如实报
「真实样本 0，指标未建立」，不编造任何数字。

用法：
    python3 -m benchmark.real_samples            # 空登记表报告
    python3 -m benchmark.real_samples --registry samples.json
    python3 -m benchmark.real_samples --registry samples.json \\
        --out-md /tmp/real.md --json
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmark.metrics import wilson_ci  # noqa: E402

EMPTY_MESSAGE = "真实样本 0，指标未建立"
SOURCE_CATEGORIES = ("own", "dot", "third_party")
DESENSITIZATION_STATUSES = ("desensitized", "not_required", "pending")
COUNTABLE_DESENSITIZATION = ("desensitized", "not_required")
LEVELS = ("red", "yellow", "green", "unknown")
_LEVEL_RANK = {"green": 0, "yellow": 1, "unknown": 2, "red": 3}

# 真实样本登记表：当前为空——真实工程待接入（dot 复跑与
# 副屏底板工程），接入时按 docs/REAL_BENCHMARK.md 预登记
# 后逐条追加，不预填、不编造。
REAL_SAMPLES = []


def _nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def validate_sample(sample):
    """校验一条登记记录，返回错误列表（空列表=合格）。

    缺标注、来源不明、脱敏状态非法都算不合格，拒绝计入
    指标；不静默修正、不把缺标注当干净样本。
    """
    if not isinstance(sample, dict):
        return ["样本记录必须是 dict"]
    errors = []
    if not _nonempty_str(sample.get("sample_id")):
        errors.append("缺 sample_id（脱敏标识）")
    if not _nonempty_str(sample.get("name")):
        errors.append("缺样本名 name")
    if not _nonempty_str(sample.get("source")):
        errors.append("缺来源 source（来源与许可须可追溯）")
    if sample.get("source_category") not in SOURCE_CATEGORIES:
        errors.append(
            f"source_category 须为 {SOURCE_CATEGORIES} 之一")
    status = sample.get("desensitization_status")
    if status not in DESENSITIZATION_STATUSES:
        errors.append(
            f"desensitization_status 须为 "
            f"{DESENSITIZATION_STATUSES} 之一")
    elif status not in COUNTABLE_DESENSITIZATION:
        errors.append("样本未脱敏（pending），拒绝计入指标")
    if sample.get("expected_worst_level") not in LEVELS:
        errors.append(f"expected_worst_level 须为 {LEVELS} 之一")
    issues = sample.get("annotated_issues")
    if not isinstance(issues, list):
        errors.append(
            "缺标注 annotated_issues（预登记问题清单，"
            "无已知问题写空列表并注明）")
    else:
        if not issues and not _nonempty_str(
                sample.get("annotation_note")):
            errors.append(
                "annotated_issues 为空时须在 annotation_note "
                "注明无已知问题（防漏登记冒充干净样本）")
        seen_rules = set()
        for i, issue in enumerate(issues):
            if not isinstance(issue, dict):
                errors.append(f"annotated_issues[{i}] 必须是 dict")
                continue
            if not _nonempty_str(issue.get("rule_id")):
                errors.append(f"annotated_issues[{i}] 缺 rule_id")
            elif issue["rule_id"] in seen_rules:
                # v0.70：同一 rule 重复登记曾把 TP 分母刷大
                errors.append(
                    f"annotated_issues[{i}] rule_id 重复登记："
                    f"{issue['rule_id']}")
            else:
                seen_rules.add(issue["rule_id"])
            if issue.get("expected_level") not in ("red", "yellow"):
                # 预登记的是缺陷：预期绿/灰不算缺陷，计分时
                # 恒 FN 会污染 Recall，登记阶段拒绝
                errors.append(
                    f"annotated_issues[{i}] expected_level "
                    "须为 red/yellow（预登记缺陷口径）")
            if not _nonempty_str(issue.get("description")):
                errors.append(
                    f"annotated_issues[{i}] 缺 description")
    findings = sample.get("findings")
    if findings is not None:
        if not isinstance(findings, list):
            errors.append("findings 必须是列表")
        else:
            for i, finding in enumerate(findings):
                if not isinstance(finding, dict) \
                        or not _nonempty_str(finding.get("rule_id")) \
                        or finding.get("level") not in LEVELS:
                    # v0.70：垃圾 findings 条目曾被静默忽略
                    # 后照常计分（灰占比/最严重灯色失真）
                    errors.append(
                        f"findings[{i}] 须为含 rule_id 与合法 "
                        "level 的 dict")
                    break
    if "parse_ok" in sample \
            and not isinstance(sample.get("parse_ok"), bool):
        errors.append("parse_ok 须为布尔值")
    return errors


def register_sample(registry, sample):
    """把样本登记进登记表（list），不合格抛 ValueError。

    sample_id 重复也拒绝（冻结后变更应新 ID 或版本递增，
    不覆盖旧记录）。
    """
    errors = validate_sample(sample)
    if errors:
        raise ValueError(
            f"样本登记不合格，拒绝计入：{'；'.join(errors)}")
    if any(isinstance(s, dict)
           and s.get("sample_id") == sample["sample_id"]
           for s in registry):
        raise ValueError(
            f"sample_id 重复：{sample['sample_id']}")
    registry.append(sample)
    return registry


def eligible_samples(samples):
    """拆分合格/不合格样本：(eligible, rejected)。

    rejected 为 [{sample_id, errors}]，不合格样本不进指标
    分母，但如实列出原因，不静默丢弃。
    """
    eligible, rejected = [], []
    if samples is not None \
            and not isinstance(samples, (list, tuple)):
        return [], [{"sample_id": None,
                     "errors": ["样本登记表须为列表"]}]
    seen_ids = set()
    for sample in samples or []:
        errors = validate_sample(sample)
        if not errors:
            sid = sample["sample_id"]
            if sid in seen_ids:
                # v0.70：登记表 JSON 里重复 sample_id 曾被
                # 重复计入指标（register_sample 有门禁，
                # load_registry 直读路径漏了）
                errors = [f"sample_id 重复：{sid}，拒绝重复计入"]
            else:
                seen_ids.add(sid)
        if errors:
            rejected.append({
                "sample_id": (sample.get("sample_id")
                              if isinstance(sample, dict)
                              else None),
                "errors": errors,
            })
        else:
            eligible.append(sample)
    return eligible, rejected


def score_sample(sample):
    """对一块已运行样本计分（严格口径，GRAY 不算检出）。

    返回 dict：tp/fn/fp/gray/total_findings、worst_level、
    worst_match（与预期最严重灯色是否一致）。未运行
    （findings 缺失）返回 None，不计分不冒充。
    """
    findings = sample.get("findings")
    if not isinstance(findings, list):
        return None
    by_rule = {}
    for f in findings:
        if isinstance(f, dict) and f.get("rule_id"):
            by_rule.setdefault(f["rule_id"], []).append(
                f.get("level"))
    tp = fn = 0
    annotated_rules = set()
    for issue in sample.get("annotated_issues") or []:
        annotated_rules.add(issue["rule_id"])
        levels = by_rule.get(issue["rule_id"], [])
        if (issue["expected_level"] in ("red", "yellow")
                and issue["expected_level"] in levels):
            tp += 1
        else:
            fn += 1
    fp = sum(1 for f in findings
             if isinstance(f, dict)
             and f.get("level") in ("red", "yellow")
             and f.get("rule_id") not in annotated_rules)
    gray = sum(1 for f in findings
               if isinstance(f, dict)
               and f.get("level") == "unknown")
    levels = [f.get("level") for f in findings
              if isinstance(f, dict) and f.get("level") in _LEVEL_RANK]
    worst = max(levels, key=lambda lv: _LEVEL_RANK[lv]) \
        if levels else "unknown"
    return {
        "sample_id": sample.get("sample_id"),
        "tp": tp, "fn": fn, "fp": fp,
        "gray_findings": gray,
        "total_findings": len(findings),
        "worst_level": worst,
        "worst_match": worst == sample.get("expected_worst_level"),
    }


def _ratio_ci(k, n):
    """比例 + Wilson 95%CI；分母 0 时 value/ci 为 None 不编造。"""
    return {
        "value": (k / n) if n else None,
        "k": k, "n": n,
        "wilson95": list(wilson_ci(k, n)) if n else None,
    }


def compute_real_metrics(samples):
    """真实样本指标（与合成隔离，单独呈现）。

    只统计登记合格样本；不合格样本列入 rejected 不进分母。
    合格样本为 0 时 established=False 并报 EMPTY_MESSAGE，
    所有比例为 None，不报 0 或 1。
    """
    eligible, rejected = eligible_samples(samples)
    scores = [s for s in (score_sample(x) for x in eligible)
              if s is not None]
    tp = sum(s["tp"] for s in scores)
    fn = sum(s["fn"] for s in scores)
    fp = sum(s["fp"] for s in scores)
    gray = sum(s["gray_findings"] for s in scores)
    total_findings = sum(s["total_findings"] for s in scores)
    parse_known = [x for x in eligible
                   if isinstance(x.get("parse_ok"), bool)]
    parse_ok = sum(1 for x in parse_known if x["parse_ok"])
    worst_match = sum(1 for s in scores if s["worst_match"])
    established = bool(eligible)
    return {
        "kind": "real",
        "established": established,
        "message": None if established else EMPTY_MESSAGE,
        "sample_count": len(eligible),
        "scored_count": len(scores),
        "rejected": rejected,
        "annotated_defects": tp + fn,
        "detected": tp,
        "tp": tp, "fn": fn, "fp": fp,
        "recall": _ratio_ci(tp, tp + fn),
        "precision": _ratio_ci(tp, tp + fp),
        "gray_share": _ratio_ci(gray, total_findings),
        "parse_success_rate": _ratio_ci(parse_ok, len(parse_known)),
        "worst_level_match": _ratio_ci(worst_match, len(scores)),
        "scores": scores,
    }


def _fmt_ratio(ratio):
    if ratio["value"] is None:
        return "无样本"
    lo, hi = ratio["wilson95"]
    return (f"{ratio['value']:.3f}（{ratio['k']}/{ratio['n']}，"
            f"Wilson95% [{lo:.3f}, {hi:.3f}]）")


def _md_cell(value):
    """Markdown 表格单元格转义（v0.70）：样本名/ID 里的
    竖线/换行/尖括号曾能拆表甚至注入 HTML。"""
    text = " ".join(str(value).split())
    return text.replace("|", "\\|").replace("<", "&lt;") \
        .replace(">", "&gt;")


def render_markdown(samples, metrics=None):
    """生成真实样本登记表 + 指标 Markdown（与合成分开呈现）。"""
    if metrics is None:
        metrics = compute_real_metrics(samples)
    eligible, _ = eligible_samples(samples)
    lines = [
        "# CouponGuard 真实样本 Benchmark",
        "",
        "真实口径，与合成变异指标分开计分、分开呈现，"
        "禁止合并（见 docs/REAL_BENCHMARK.md）。严格口径："
        "预登记缺陷只报灰灯不算检出。",
        "",
        "> 当前 v1.99.95 实测说明：20 块公开样本 CLI findings 共 696 条、全部 unknown（696/696）；"
        "下表与指标保留 v1.56 历史登记口径（223 条、灰 219/223、绿 4），不把历史登记当当前测量。",
        "",
    ]
    if not metrics["established"]:
        lines += [f"**{EMPTY_MESSAGE}**——真实工程待接入"
                  "（dot 复跑与副屏底板工程），不预填数字。", ""]
    lines += [
        "| 样本 ID | 样本名 | 来源类别 | 脱敏状态 | "
        "预登记缺陷数 | 预期最严重灯色 | 结果 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    scores = {s["sample_id"]: s for s in metrics["scores"]}
    if eligible:
        for sample in eligible:
            score = scores.get(sample["sample_id"])
            result = (
                f"检出 {score['tp']}/"
                f"{score['tp'] + score['fn']}，FP {score['fp']}"
                if score else "未运行")
            lines.append(
                f"| {_md_cell(sample['sample_id'])} | "
                f"{_md_cell(sample['name'])} | "
                f"{sample['source_category']} | "
                f"{sample['desensitization_status']} | "
                f"{len(sample['annotated_issues'])} | "
                f"{sample['expected_worst_level']} | {result} |")
    else:
        lines.append("| （待接入） |  |  |  |  |  |  |")
    lines += [
        "",
        "## 真实指标",
        "",
        f"- 登记合格样本：{metrics['sample_count']} 块"
        f"（已运行计分 {metrics['scored_count']} 块，"
        f"登记不合格拒绝计入 {len(metrics['rejected'])} 块）",
        f"- 预登记缺陷检出（Recall）："
        f"{_fmt_ratio(metrics['recall'])}",
        f"- Precision：{_fmt_ratio(metrics['precision'])}",
        f"- GRAY 占比：{_fmt_ratio(metrics['gray_share'])}",
        f"- 解析成功率："
        f"{_fmt_ratio(metrics['parse_success_rate'])}",
        f"- 最严重灯色与预期一致率："
        f"{_fmt_ratio(metrics['worst_level_match'])}",
        "",
    ]
    return "\n".join(lines)


def load_registry(path):
    """读登记表 JSON：{"samples": [...]} 或裸列表。"""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("samples")
    if not isinstance(data, list):
        raise ValueError("登记表 JSON 须为列表或 {samples: [...]}")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="CouponGuard 真实样本 Benchmark 登记/指标"
                    "（与合成隔离，样本为 0 时如实报未建立）")
    parser.add_argument("--registry", metavar="JSON",
                        help="样本登记表 JSON（缺省用内置空登记表）")
    parser.add_argument("--out-md", metavar="MD",
                        help="Markdown 报告输出路径（缺省打印）")
    parser.add_argument("--json", action="store_true",
                        help="同时输出指标 JSON")
    args = parser.parse_args(argv)
    try:
        samples = (load_registry(args.registry)
                   if args.registry else list(REAL_SAMPLES))
    except (OSError, ValueError) as exc:
        print(f"登记表读取失败：{exc}", file=sys.stderr)
        return 2
    metrics = compute_real_metrics(samples)
    markdown = render_markdown(samples, metrics)
    if args.out_md:
        try:
            Path(args.out_md).write_text(markdown, encoding="utf-8")
        except OSError as exc:
            print(f"报告写入失败：{exc}", file=sys.stderr)
            return 2
        print(f"已写 {args.out_md}")
    else:
        print(markdown)
    if args.json:
        print(json.dumps(metrics, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
