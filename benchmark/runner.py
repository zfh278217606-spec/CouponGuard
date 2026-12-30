"""CouponGuard benchmark runner（v0.10，纯标准库）。

正样本：examples/normal.json 富集为带 components/nets/pins/
power/traces 的合成干净板（富集字段为合成构造，见
enrich_positive），另派生一个 4 层绿板变体。对每个正样本
应用全部变异算子（SEED=20270212 确定性），调用现有检查
（couponguard.check + erc + power + trace）判定检出，
输出 JSON + Markdown。

口径与局限（如实标注，不宣称真实检出率）：
- 这是合成样本实测：缺陷是按已知规则形态注入的，检出率只
  说明检查逻辑对已知缺陷形态自洽，不代表真实工程表现。
- 真实工程未测：真实 .eprj3 字段提取（nets/pins/走线几何）
  待 dot 实机验证，届时用同一套算子/指标跑真实正样本，
  结果填入报告末尾空表。
- DFM 几何检查（--checks dfm）未纳入：阈值未经官方核对，
  strict 模式全灰灯，纳入只会稀释指标；核对后再纳入。
- 严格口径：期望规则报灰灯不算检出（stub 算子即此类）。

用法：
    python3 -m benchmark.runner            # 写默认结果文件
    python3 benchmark/runner.py --out-md /tmp/r.md --out-json /tmp/r.json
"""
import argparse
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import couponguard  # noqa: E402
import erc  # noqa: E402
import power  # noqa: E402
import trace  # noqa: E402
from benchmark.metrics import compute_metrics  # noqa: E402
from benchmark.mutators import SEED, apply_mutators  # noqa: E402

DISCLAIMER = (
    "合成样本实测：正样本为 examples/normal.json 合成富集，"
    "缺陷按已知规则形态注入（SEED=20270212 确定性）。"
    "本结果只验证检查逻辑对已知缺陷形态的自洽性，"
    "不宣称真实工程检出率；真实工程未测，待 dot 实机验证后补。")


def enrich_positive(board):
    """把板子参数 JSON 富集为带 ERC/电源/走线字段的干净正样本。

    富集内容全部合成：SHT40+MAX17048 同总线不同址、4.7k 上拉、
    引脚全连接、2A 电源线 1.5mm、去耦 2mm、135° 走线端点
    落焊盘。目标是基线全绿，变异后单点缺陷可归因。
    """
    board = copy.deepcopy(board)
    board.setdefault("via_in_pad", False)
    comps = board.setdefault("components", [])
    comps.extend([
        {"designator": "U2", "name": "SHT40", "device_name": "SHT40",
         "package": "DFN", "pin_pitch_mm": 0.5, "i2c_bus": "I2C0",
         "i2c_address": "0x44"},
        {"designator": "U3", "name": "MAX17048",
         "device_name": "MAX17048", "package": "TDFN",
         "pin_pitch_mm": 0.5, "i2c_bus": "I2C0",
         "i2c_address": "0x36"},
        {"designator": "R1", "name": "R1", "package": "0402",
         "value": "4.7k"},
        {"designator": "R2", "name": "R2", "package": "0402",
         "value": "4.7k"},
    ])
    board["nets"] = [
        {"name": "I2C0_SDA", "pins": [{"component": "U2", "pin": "SDA"},
                                      {"component": "R1", "pin": "1"}]},
        {"name": "I2C0_SCL", "pins": [{"component": "U3", "pin": "SCL"},
                                      {"component": "R2", "pin": "1"}]},
        {"name": "3V3", "pins": [{"component": "R1", "pin": "2"},
                                 {"component": "R2", "pin": "2"},
                                 {"component": "U2", "pin": "VDD"},
                                 {"component": "U3", "pin": "VDD"}]},
        {"name": "GND", "pins": [{"component": "U2", "pin": "GND"},
                                 {"component": "U3", "pin": "GND"}]},
    ]
    board["pins"] = [
        {"component": "U2", "pin": "VDD", "pin_type": "power_in",
         "net": "3V3"},
        {"component": "U2", "pin": "GND", "pin_type": "power_in",
         "net": "GND"},
        {"component": "U3", "pin": "VDD", "pin_type": "power_in",
         "net": "3V3"},
        {"component": "U3", "pin": "GND", "pin_type": "power_in",
         "net": "GND"},
    ]
    board["power"] = {
        "traces": [{"name": "VBUS", "current_a": 2.0, "width_mm": 1.5,
                    "length_mm": 20.0, "voltage_v": 5.0,
                    "layer": "outer", "copper_oz": 1.0}],
        "decoupling": [{"component": "C1", "distance_mm": 2.0}],
    }
    board["traces"] = [{"net": "SIG1", "layer": "top", "width_mm": 0.3,
                        "points": [[0, 0], [10, 0], [15, 5]],
                        "segments": [{"width_mm": 0.3},
                                     {"width_mm": 0.3}]}]
    board["pads"] = [{"x_mm": 0, "y_mm": 0}, {"x_mm": 15, "y_mm": 5}]
    board["net_classes"] = []  # v0.57：已提取无网络类，基线全绿
    return board


def load_positives(root=ROOT):
    """正样本列表 [(名称, board)]：normal.json 富集 + 4 层绿板变体。"""
    with open(Path(root) / "examples" / "normal.json",
              encoding="utf-8") as f:
        normal = json.load(f)
    positives = [("normal-2layer-black（合成富集）",
                  enrich_positive(normal))]
    variant = enrich_positive(normal)
    variant.update({"name": "4 层绿板变体（合成）", "width_mm": 90,
                    "layers": 4, "solder_mask": "green"})
    positives.append(("variant-4layer-green（合成）", variant))
    return positives


def run_checks(board, ruleset=None):
    """现有检查全套（基础规则 + ERC + 电源 + 走线），同 CLI 口径。"""
    if ruleset is None:
        ruleset = couponguard.load_rules()
    return (couponguard.check(board, rules=ruleset)
            + erc.check_erc(board)
            + power.check_power(board)
            + trace.check_traces(board))


def evaluate(root=ROOT, seed=SEED):
    """跑完整 benchmark，返回可 JSON 序列化的结果 dict。"""
    ruleset = couponguard.load_rules()
    if ruleset["error"]:
        raise RuntimeError(f"规则文件错误，benchmark 中止：{ruleset['error']}")
    positives, cases, positive_findings = [], [], []
    for name, board in load_positives(root):
        findings = run_checks(board, ruleset)
        positive_findings.extend(findings)
        positives.append({
            "name": name,
            "findings": len(findings),
            "levels": {lv: sum(1 for f in findings
                               if f["level"] == lv)
                       for lv in ("red", "yellow", "green", "unknown")},
        })
        for mutant in apply_mutators(board, seed=seed):
            m_findings = run_checks(mutant["board"], ruleset)
            actual = sorted({f["level"] for f in m_findings
                             if f["rule_id"]
                             == mutant["expected_rule_id"]})
            detected = (mutant["expected_level"] in ("red", "yellow")
                        and mutant["expected_level"] in actual)
            cases.append({
                "positive": name,
                "operator": mutant["operator"],
                "description": mutant["description"],
                "expected_rule_id": mutant["expected_rule_id"],
                "expected_level": mutant["expected_level"],
                "actual_levels": actual,
                "detected": detected,
                "findings": m_findings,
            })
    metrics = compute_metrics(cases, positive_findings)
    return {
        "meta": {
            "seed": seed,
            "sample_kind": "synthetic",
            "disclaimer": DISCLAIMER,
            "checks": ["couponguard.check", "erc", "power", "trace"],
            "excluded": "dfm（阈值未官方核对，strict 全灰灯，核对后纳入）",
            "strict_gray_counts_as_tp": False,
            "real_project_tested": False,
        },
        "positives": positives,
        "cases": [{k: v for k, v in c.items() if k != "findings"}
                  for c in cases],
        "metrics": metrics,
    }


def _fmt_ratio(entry):
    if entry["value"] is None:
        return "—（分母 0）"
    ci = entry["wilson95"]
    ci_text = f" [{ci[0]:.3f}, {ci[1]:.3f}]" if ci else ""
    return (f"{entry['value']:.3f}（{entry['k']}/{entry['n']}）"
            f"{ci_text}")


def render_markdown(result):
    m = result["metrics"]
    lines = [
        "# CouponGuard Benchmark 结果（合成样本）",
        "",
        f"> {DISCLAIMER}",
        "",
        f"- SEED：{result['meta']['seed']}（确定性，可复现："
        "`python3 -m benchmark.runner`）",
        "- 检查套件：基础规则 + ERC + 电源 + 走线；"
        "DFM 几何未纳入（阈值未官方核对，strict 全灰灯）",
        "- 严格口径：期望规则只报灰灯不算检出（GRAY 不算 TP）",
        "",
        "## 正样本基线",
        "",
        "| 正样本 | Finding 数 | 🔴 | 🟡 | 🟢 | ⚪ |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for p in result["positives"]:
        lv = p["levels"]
        lines.append(f"| {p['name']} | {p['findings']} | {lv['red']} "
                     f"| {lv['yellow']} | {lv['green']} "
                     f"| {lv['unknown']} |")
    lines += [
        "",
        "## 指标（合成变异实测）",
        "",
        f"- 变异样本 {m['mutant_cases']} 个：TP={m['tp']} "
        f"FN={m['fn']}；正样本 FP={m['fp']} TN={m['tn']}"
        "（逐 Finding 计数）",
        f"- Precision：{_fmt_ratio(m['precision'])}",
        f"- Recall：{_fmt_ratio(m['recall'])}",
        f"- F1：{m['f1']:.3f}" if m["f1"] is not None else "- F1：—",
        f"- 漏检率：{_fmt_ratio(m['miss_rate'])}",
        f"- FPR：{_fmt_ratio(m['fpr'])}",
        f"- GRAY 占比：{_fmt_ratio(m['gray_share'])}"
        f"（{m['gray_findings']}/{m['total_findings']} 条 Finding）",
        "",
        "区间为 Wilson score 95% CI。样本量小、缺陷为已知形态注入，"
        "指标只说明逻辑自洽，不外推真实工程。",
        "",
        "## 变异样本明细",
        "",
        "| 正样本 | 算子 | 缺陷 | 期望 | 实际灯色 | 检出 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for c in result["cases"]:
        lines.append(
            f"| {c['positive']} | {c['operator']} | {c['description']} "
            f"| {c['expected_rule_id']} / {c['expected_level']} "
            f"| {', '.join(c['actual_levels']) or '无'} "
            f"| {'✅' if c['detected'] else '❌'} |")
    lines += [
        "",
        "## 局限",
        "",
        "- 正样本与缺陷均为合成构造，未经真实 .eprj3 工程验证；"
        "真实字段形态（nets/pins/走线几何）待 dot 实机确认后，"
        "须用真实正样本重跑本 benchmark。",
        "- stub 算子期望灰灯：长度阈值未经官方核对，strict 模式"
        "只报实测值，严格口径计漏检——这是如实暴露的未检出项，"
        "不是调参能消除的。",
        "- 未覆盖：DFM 几何（阈值待核对）、官方 DRC 聚合"
        "（命令接口待实机确认）、跨分割/清距等未实现检查。",
        "",
        "## 真实工程结果（空表模板，未测）",
        "",
        "| 工程 | 来源 | 正样本基线 | 变异数 | TP | FN | FP | "
        "Recall [Wilson95] | GRAY 占比 | 日期 |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- | --- |",
        "| （待 dot 真实工程验证后填写） | | | | | | | | | |",
        "",
    ]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="CouponGuard 合成变异 benchmark（真实工程未测）")
    ap.add_argument("--out-md", default=str(
        ROOT / "benchmark" / "RESULTS_SYNTHETIC.md"))
    ap.add_argument("--out-json", default=str(
        ROOT / "benchmark" / "results_synthetic.json"))
    args = ap.parse_args(argv)
    result = evaluate()
    Path(args.out_md).write_text(render_markdown(result),
                                 encoding="utf-8")
    Path(args.out_json).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    m = result["metrics"]
    print(f"合成 benchmark 完成：{m['mutant_cases']} 个变异样本，"
          f"TP={m['tp']} FN={m['fn']} FP={m['fp']}，"
          f"Recall={m['recall']['value']:.3f}（合成口径，"
          "真实工程未测）")
    print(f"Markdown：{args.out_md}")
    print(f"JSON：{args.out_json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
