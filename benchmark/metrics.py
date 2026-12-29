"""CouponGuard benchmark 指标（v0.10，纯标准库）。

严格口径：
- 变异样本期望 rule_id 出现且灯色与期望一致（red/yellow）
  才算 TP；期望规则只报灰灯（unknown）或绿灯、或未出现，
  一律算 FN（漏检），GRAY 不算 TP。
- 正样本上出现的 red/yellow Finding 算 FP，green Finding
  算 TN（逐 Finding 计数）；正样本灰灯不计 FP/TN，单独计入
  GRAY 占比。
- GRAY 占比 = 全部运行（正样本 + 变异样本）中 unknown
  Finding 数 / Finding 总数。

比例指标附 Wilson score 95% 置信区间（小样本比正态近似
可靠）；分母为 0 时指标为 None、区间 (0.0, 1.0) 表示无信息，
不编造 0 或 1。
"""
import math

Z_95 = 1.96


def wilson_ci(successes, total, z=Z_95):
    """Wilson score 区间 (lo, hi)，结果钳制在 [0, 1]。

    边界：0/n 时 lo=0；n/n 时 hi=1；n=0 返回 (0.0, 1.0)。
    非法输入（负数、successes>total、非整数计数）抛 ValueError，
    不静默修正。
    """
    if isinstance(successes, bool) or isinstance(total, bool):
        raise ValueError("计数必须是整数")
    try:
        k, n = int(successes), int(total)
    except (TypeError, ValueError):
        raise ValueError("计数必须是整数") from None
    if k != successes or n != total:
        raise ValueError("计数必须是整数")
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"非法计数：{k}/{n}")
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - margin), min(1.0, centre + margin))


def _ratio(num, den):
    return num / den if den else None


def compute_metrics(cases, positive_findings):
    """汇总指标。

    cases: [{detected: bool, findings: [...]}] 变异样本判定结果
    （detected 已按严格口径判定，灰灯不算检出）。
    positive_findings: 正样本运行的 Finding 列表（多正样本合并）。
    返回 dict：tp/fp/fn/tn 计数、precision/recall/f1/漏检率/
    fpr/gray 占比及各自 Wilson 95%CI（分母 0 时为 None）。
    """
    tp = sum(1 for c in cases if c.get("detected"))
    fn = len(cases) - tp
    fp = sum(1 for f in positive_findings
             if f.get("level") in ("red", "yellow"))
    tn = sum(1 for f in positive_findings if f.get("level") == "green")

    all_findings = list(positive_findings)
    for c in cases:
        all_findings.extend(c.get("findings") or [])
    gray = sum(1 for f in all_findings if f.get("level") == "unknown")

    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    if precision is None or recall is None or precision + recall == 0:
        f1 = None if (precision is None or recall is None) else 0.0
    else:
        f1 = 2 * precision * recall / (precision + recall)

    def with_ci(value, k, n):
        return {"value": value, "k": k, "n": n,
                "wilson95": list(wilson_ci(k, n)) if n else None}

    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "mutant_cases": len(cases),
        "gray_findings": gray,
        "total_findings": len(all_findings),
        "precision": with_ci(precision, tp, tp + fp),
        "recall": with_ci(recall, tp, tp + fn),
        "f1": f1,
        "miss_rate": with_ci(_ratio(fn, tp + fn), fn, tp + fn),
        "fpr": with_ci(_ratio(fp, fp + tn), fp, fp + tn),
        "gray_share": with_ci(_ratio(gray, len(all_findings)),
                              gray, len(all_findings)),
    }
