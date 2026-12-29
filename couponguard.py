#!/usr/bin/env python3
"""CouponGuard — 免费打样工艺风险检查器

读取一块板子的工艺参数（JSON），按嘉立创免费打样券与经济型 SMT 的
已知限制逐项检查，输出红/黄/绿/灰分级的中文风险报告。

v0.2：规则带 rule_id 与券影响分级（废券/加钱/待确认），支持
--mode pcb_only（只查 PCB，不报 SMT 红线），脏数据降级为灰灯
待确认而不是假绿灯。
v0.3：离线解析 .eprj3 工程目录 / .epcb2 / .esch2（见 eprj3_parser.py），
提取 BoardIR 后跑同一套规则；提取不到的字段报灰灯。解析器目前只有
合成 fixture 验证，真实工程验证待完成。
v0.4：规则引擎 TOML 化。阈值/文案/券影响外置到 rules.toml（标准库
tomllib 解析，零第三方依赖），--rules 可指定规则文件。规则文件
缺失/损坏/字段不全时整体降级灰灯并明确报错，不崩溃、不假绿。
同 rule_id 多条规则冲突时按 priority 高优先、effective_from 新优先、
voucher_void > surcharge > unknown > none 消解；未决冲突该规则
降灰灯待确认。
v0.5：可选 ERC（erc.py）与电源静态校核（power.py），--checks erc,power
启用，默认不启用以保持 v0.4 行为；BoardIR 暂无 nets/pins 时 ERC
报灰灯说明待真实工程字段，不假绿。
v0.6：--html 输出单文件离线 HTML 报告（html_report.py），--bill 附
SMT 三态准入与费用账单（billing.py，价格未知待确认不编造）；
另有 mcp_server.py 供 AI Agent 经 MCP 调用。默认行为不变。
v0.7：可选 DFM 几何检查（dfm.py，--checks dfm）：盘中孔孔边距/
环宽/阻焊桥/MARK 点。阈值未经官方核对时 strict 灰灯只报实测值，
JSON 输入可带 dfm_thresholds（verified 阈值）才判定红黄绿。
v0.8：可选走线质量检查（trace.py，--checks trace：锐角/stub/
缩颈）与官方 DRC 聚合桥骨架（drc_bridge.py，--official-drc）：
探测 lceda-pro、归一化官方结果并中文归因、与自有结果去重
（官方优先）；DRC 命令接口未实机确认前如实灰灯，--official-
drc-json 可喂官方结果 JSON 做归一化演示。默认行为不变。

限制数值来自 2026-12 实际下单踩坑，规则以嘉立创官网当期下单页为准。
"""
import argparse, json, math, sys
from pathlib import Path

RULE_VERSION = "2026-12-29"
DEFAULT_RULES_PATH = Path(__file__).resolve().parent / "rules.toml"

# 浮点边界容差：0.4mm 这类阈值在二进制浮点下并不精确（如工程文件
# mil→mm 换算、JSON 解析都可能带来 1e-16 量级误差）。比较时用
# 1e-9mm 容差吸收表示误差——它远小于任何真实工艺尺寸差（0.001mm），
# 不会把真实超限误判为合格：
#   BGA 球距 <= 0.4 红灯：pitch <= threshold + EPS，0.4 本身判红；
#   引脚间距 < 0.4 红灯：pin < threshold - EPS，0.4 本身不判红；
#   板框 > 100 红灯：dim > threshold + EPS，100 本身判绿。
EPS = 1e-9

_REQUIRED_RULE_IDS = {
    "BRD-SIZE-100", "PCB-BLK-2L", "PCB-ENIG-FEE", "PCB-VIA-IN-PAD",
    "SMT-BGA-04", "SMT-PIN-04", "SMT-PKG-MICRO",
}
_REQUIRED_FIELDS = {
    "rule_id", "title", "version", "effective_from", "effective_to",
    "source", "severity", "voucher_impact", "condition", "message_zh",
    "fix_hint", "priority", "applies_to",
}
_IMPACT_RANK = {"voucher_void": 3, "surcharge": 2, "unknown": 1, "none": 0}
_SEVERITIES = {"red", "yellow", "green", "unknown"}


def load_rules(path=None) -> dict:
    """加载并校验 rules.toml，返回规则集 dict：
    {"rules": {rule_id: rule}, "conflicts": {rule_id: 说明},
     "version": str, "error": None 或错误说明, "path": str}

    文件缺失/损坏/字段不全/缺必需规则时 error 非空，调用方必须降级
    灰灯，不得用默认阈值冒充检查通过。同 rule_id 冲突按 priority、
    effective_from、voucher_impact 依次消解，未决的进 conflicts。
    """
    rules_path = Path(path) if path is not None else DEFAULT_RULES_PATH
    result = {"rules": {}, "conflicts": {}, "version": RULE_VERSION,
              "error": None, "path": str(rules_path)}
    try:
        import tomllib
    except ImportError:  # Python < 3.11
        result["error"] = "当前 Python 无 tomllib（需 3.11+），无法加载规则文件"
        return result
    try:
        with open(rules_path, "rb") as f:
            data = tomllib.load(f)
    except FileNotFoundError:
        result["error"] = f"规则文件不存在：{rules_path}"
        return result
    except Exception as exc:  # TOMLDecodeError / OSError 等一律降级不崩
        result["error"] = f"规则文件损坏或无法读取：{rules_path}（{exc}）"
        return result

    meta = data.get("meta") or {}
    if isinstance(meta.get("version"), str) and meta["version"]:
        result["version"] = meta["version"]
    raw_rules = data.get("rules")
    if not isinstance(raw_rules, list) or not raw_rules:
        result["error"] = f"规则文件 {rules_path} 没有 [[rules]] 规则条目"
        return result

    by_id: dict[str, list[dict]] = {}
    for idx, rule in enumerate(raw_rules):
        if not isinstance(rule, dict):
            result["error"] = f"规则文件第 {idx + 1} 条规则不是表结构"
            return result
        missing = _REQUIRED_FIELDS - set(rule)
        if missing:
            result["error"] = (f"规则 {rule.get('rule_id', f'第{idx + 1}条')} "
                               f"缺字段：{', '.join(sorted(missing))}")
            return result
        cond = rule["condition"]
        if not isinstance(cond, dict) or not {"field", "operator", "threshold"} <= set(cond):
            result["error"] = f"规则 {rule['rule_id']} 的 condition 缺 field/operator/threshold"
            return result
        if rule["severity"] not in _SEVERITIES:
            result["error"] = f"规则 {rule['rule_id']} 的 severity 非法：{rule['severity']}"
            return result
        if rule["voucher_impact"] not in _IMPACT_RANK:
            result["error"] = (f"规则 {rule['rule_id']} 的 voucher_impact 非法："
                               f"{rule['voucher_impact']}")
            return result
        by_id.setdefault(str(rule["rule_id"]), []).append(rule)

    missing_ids = _REQUIRED_RULE_IDS - set(by_id)
    if missing_ids:
        result["error"] = (f"规则文件缺必需规则：{', '.join(sorted(missing_ids))}，"
                           "拒绝用残缺规则给出结论")
        return result

    for rule_id, candidates in by_id.items():
        def sort_key(r):
            return (r["priority"] if isinstance(r["priority"], (int, float)) else 0,
                    str(r["effective_from"]),
                    _IMPACT_RANK[r["voucher_impact"]])
        candidates.sort(key=sort_key, reverse=True)
        top = candidates[0]
        if len(candidates) > 1 and sort_key(candidates[1]) == sort_key(top) \
                and candidates[1] != top:
            # priority / 生效日期 / 券影响都分不出高下且内容不同：未决冲突
            result["conflicts"][rule_id] = (
                f"规则 {rule_id} 有 {len(candidates)} 条同优先级冲突条目，"
                "无法消解，降灰灯待确认")
        result["rules"][rule_id] = top
    return result


def _to_float(val):
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError):
        return None


def _norm_pkg(pkg):
    if not isinstance(pkg, str):
        return ""
    s = pkg.strip().upper()
    if len(s) > 1 and s[0] in "CRL" and s[1:].isdigit():
        s = s[1:]
    return s


def _norm_bool(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        low = val.strip().lower()
        if low in {"true", "1", "yes"}:
            return True
        if low in {"false", "0", "no"}:
            return False
    return None


def _fmt(template, fallback, **kwargs):
    """规则文案模板填充；模板写错时退回内置文案，不崩溃。"""
    if isinstance(template, str) and template:
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            pass
    return fallback


def check(board: dict, mode: str = "smt_econ", rules=None) -> list[dict]:
    """返回检查项列表：level(red/yellow/green/unknown)、rule_id、item、
    detail、advice、coupon_impact(voucher_void/surcharge/none/unknown)。

    rules：None 用同目录 rules.toml；可传规则文件路径，或 load_rules()
    返回的规则集 dict。规则加载失败时只返回一条灰灯，绝不假绿。
    """
    ruleset = rules if isinstance(rules, dict) and "rules" in rules \
        else load_rules(rules)
    if ruleset.get("error"):
        return [{"level": "unknown", "rule_id": "RULES-LOAD-ERR",
                 "item": "规则文件",
                 "detail": f"{ruleset['error']}；未执行工艺检查，结论待确认",
                 "advice": "修复 rules.toml 后复检（可用 --rules 指定规则文件）",
                 "coupon_impact": "unknown"}]
    rule_map = ruleset["rules"]
    conflicts = ruleset.get("conflicts") or {}
    out = []

    def add(level, rule_id, item, detail, advice="", impact="none"):
        out.append({"level": level, "rule_id": rule_id, "item": item,
                    "detail": detail, "advice": advice, "coupon_impact": impact})

    def rule(rule_id):
        return rule_map[rule_id]

    def threshold(rule_id):
        return rule_map[rule_id]["condition"]["threshold"]

    def conflicted(rule_id, item):
        """未决冲突规则降灰灯；返回 True 表示已处理、跳过正常判定。"""
        if rule_id in conflicts:
            add("unknown", rule_id, item, conflicts[rule_id],
                "人工确认应生效的规则条目后复检", "unknown")
            return True
        return False

    # 板框尺寸
    r = rule("BRD-SIZE-100")
    if not conflicted("BRD-SIZE-100", r["title"]):
        max_mm = _to_float(threshold("BRD-SIZE-100"))
        w, h = _to_float(board.get("width_mm")), _to_float(board.get("height_mm"))
        if w is None or h is None or w <= 0 or h <= 0 or max_mm is None:
            add("unknown", "BRD-SIZE-ERR", r["title"],
                "板框宽高缺失或非法，无法确认是否在免费范围内",
                "补齐板框尺寸后复检", "unknown")
        elif w > max_mm + EPS or h > max_mm + EPS:
            add(r["severity"], "BRD-SIZE-100", r["title"],
                _fmt(r["message_zh"],
                     f"{w:g}x{h:g}mm 超过免费券 {max_mm:.0f}x{max_mm:.0f}mm 上限，券失效",
                     w=w, h=h, threshold=max_mm),
                r["fix_hint"], r["voucher_impact"])
        else:
            add("green", "BRD-SIZE-100", r["title"],
                _fmt(r.get("message_zh_ok"), f"{w:g}x{h:g}mm 在免费券范围内",
                     w=w, h=h, threshold=max_mm))

    # 阻焊颜色 / 黑板层数
    r = rule("PCB-BLK-2L")
    if not conflicted("PCB-BLK-2L", r["title"]):
        black_max = threshold("PCB-BLK-2L")
        layers_raw = board.get("layers")
        layers = int(layers_raw) if isinstance(layers_raw, (int, float)) \
            and not isinstance(layers_raw, bool) else None
        color = str(board.get("solder_mask") or "").strip().lower()
        if color == "black" and layers is not None \
                and isinstance(black_max, (int, float)) and layers > black_max:
            add(r["severity"], "PCB-BLK-2L", r["title"],
                _fmt(r["message_zh"],
                     f"黑色阻焊免费只限 {black_max} 层，{layers} 层黑板要付费",
                     layers=layers, threshold=black_max, color=color),
                r["fix_hint"], r["voucher_impact"])
        elif color == "black" and layers is None:
            add("unknown", "PCB-BLK-2L", r["title"],
                "黑色阻焊但层数未知，无法确认是否超过免费层数上限",
                "补齐层数后复检", "unknown")
        elif color:
            add("green", "PCB-BLK-2L", r["title"],
                _fmt(r.get("message_zh_ok"), f"{color} / {layers} 层在免费范围内",
                     layers=layers, threshold=black_max, color=color))
        else:
            add("unknown", "PCB-BLK-2L", r["title"],
                "阻焊颜色未知（下单选项，不在工程文件里），无法确认免费范围",
                "下单时确认颜色与层数组合", "unknown")

    # 表面处理 / 沉金费
    r = rule("PCB-ENIG-FEE")
    if not conflicted("PCB-ENIG-FEE", r["title"]):
        enig = str(threshold("PCB-ENIG-FEE")).strip().upper()
        finish = str(board.get("surface_finish") or "").strip().upper()
        if finish and finish == enig:
            add(r["severity"], "PCB-ENIG-FEE", r["title"],
                _fmt(r["message_zh"],
                     "沉金券不覆盖沉金工艺费，需自付（随面积/层数浮动，以当期下单页为准）",
                     finish=finish, threshold=enig),
                r["fix_hint"], r["voucher_impact"])
        elif finish:
            add("green", "PCB-ENIG-FEE", r["title"],
                _fmt(r.get("message_zh_ok"), f"{finish} 无额外工艺费风险",
                     finish=finish, threshold=enig))
        else:
            add("unknown", "PCB-ENIG-FEE", r["title"],
                "表面处理未知（下单选项，不在工程文件里），沉金工艺费风险待确认",
                "下单时确认表面处理，沉金需自付工艺费", "unknown")

    # 盘中孔
    r = rule("PCB-VIA-IN-PAD")
    if not conflicted("PCB-VIA-IN-PAD", r["title"]):
        via = _norm_bool(board.get("via_in_pad"))
        if via is True:
            add(r["severity"], "PCB-VIA-IN-PAD", r["title"],
                _fmt(r["message_zh"], "需要盘中孔/特殊工艺，免费券失效【废券级】"),
                r["fix_hint"], r["voucher_impact"])
        elif via is None and "via_in_pad" in board:
            add("unknown", "PCB-VIA-IN-PAD", r["title"], "盘中孔状态无法确认",
                "导出工程后复核", "unknown")

    if mode == "smt_econ":
        bga_rule, pin_rule, pkg_rule = (rule("SMT-BGA-04"), rule("SMT-PIN-04"),
                                        rule("SMT-PKG-MICRO"))
        bga_min = _to_float(threshold("SMT-BGA-04"))
        pin_min = _to_float(threshold("SMT-PIN-04"))
        micro = {_norm_pkg(p) for p in threshold("SMT-PKG-MICRO")} \
            if isinstance(threshold("SMT-PKG-MICRO"), list) else set()
        conflict_reported = set()
        for comp in board.get("components") or []:
            if not isinstance(comp, dict):
                continue
            name = comp.get("name", "未命名元件")
            pitch = _to_float(comp.get("bga_pitch_mm"))
            if pitch is not None:
                if "SMT-BGA-04" in conflicts:
                    if "SMT-BGA-04" not in conflict_reported:
                        conflicted("SMT-BGA-04", bga_rule["title"])
                        conflict_reported.add("SMT-BGA-04")
                elif bga_min is not None and pitch <= bga_min + EPS:
                    add(bga_rule["severity"], "SMT-BGA-04",
                        f"{bga_rule['title']} · {name}",
                        _fmt(bga_rule["message_zh"],
                             f"球距 {pitch:g}mm，经济型 SMT 不支持，普通板布不出内圈线、"
                             "被迫盘中孔/HDI，免费券失效【废券级】",
                             pitch=pitch, threshold=bga_min),
                        bga_rule["fix_hint"], bga_rule["voucher_impact"])
            pin = _to_float(comp.get("pin_pitch_mm"))
            if pin is not None:
                if "SMT-PIN-04" in conflicts:
                    if "SMT-PIN-04" not in conflict_reported:
                        conflicted("SMT-PIN-04", pin_rule["title"])
                        conflict_reported.add("SMT-PIN-04")
                elif pin_min is not None and pin < pin_min - EPS:
                    add(pin_rule["severity"], "SMT-PIN-04",
                        f"{pin_rule['title']} · {name}",
                        _fmt(pin_rule["message_zh"],
                             f"引脚间距 {pin:g}mm < {pin_min}mm，经济型 SMT 不支持",
                             pin=pin, threshold=pin_min),
                        pin_rule["fix_hint"], pin_rule["voucher_impact"])
            pkg = _norm_pkg(comp.get("package"))
            if pkg in micro:
                if "SMT-PKG-MICRO" in conflicts:
                    if "SMT-PKG-MICRO" not in conflict_reported:
                        conflicted("SMT-PKG-MICRO", pkg_rule["title"])
                        conflict_reported.add("SMT-PKG-MICRO")
                else:
                    add(pkg_rule["severity"], "SMT-PKG-MICRO",
                        f"{pkg_rule['title']} · {name}",
                        _fmt(pkg_rule["message_zh"],
                             f"{pkg} 小于 0402，经济型 SMT 不支持", pkg=pkg),
                        pkg_rule["fix_hint"], pkg_rule["voucher_impact"])
    return out


def report(board: dict, results: list[dict], rules_version: str = RULE_VERSION) -> str:
    icon = {"red": "🔴", "yellow": "🟡", "green": "🟢", "unknown": "⚪"}
    if any(r["level"] == "red" for r in results):
        worst, verdict = "red", "免费券大概率失效 / 必须改版或付费"
    elif any(r["level"] == "unknown" for r in results):
        worst, verdict = "unknown", "有待确认项，补齐数据后复检"
    elif any(r["level"] == "yellow" for r in results):
        worst, verdict = "yellow", "券能用，但有额外自付项"
    else:
        worst, verdict = "green", "在免费范围内，可放心下单"
    lines = [f"CouponGuard 报告 — {board.get('name', '未命名板')}（规则 {rules_version}）",
             f"结论：{icon[worst]} {verdict}", ""]
    for r in results:
        lines.append(f"{icon[r['level']]} [{r['rule_id']}] {r['item']}：{r['detail']}")
        if r["advice"]:
            lines.append(f"   建议：{r['advice']}")
    return "\n".join(lines)


def ir_summary(ir: dict) -> str:
    """BoardIR 人读摘要：文档、元件、能提取的板级参数与待确认项。"""
    stats, board = ir["stats"], ir["board"]
    lines = [f"BoardIR — 工程 {ir['project']['name']}（{ir['schema']}）",
             f"文档 {stats['documents']} 个，元件记录 {stats['components']} 条，"
             f"归约后记录 {stats['records_resolved']} 条，坏行 {stats['bad_lines']} 行"]
    for d in ir["documents"]:
        lines.append(f"  - [{d['kind']}] {d['path']}"
                     + (f"（{d['doc_type']}）" if d["doc_type"] else ""))
    if board["width_mm"] is not None:
        lines.append(f"板框（估算）：{board['width_mm']:g}x{board['height_mm']:g}mm"
                     f"（{board['outline']['method']}）")
    else:
        lines.append("板框：⚪ 未提取到，待确认")
    cand = board["layers_candidate"]
    lines.append(f"层数：⚪ 待确认（候选：LAYER_PHYS 铜层 {cand['layer_phys_copper_count']}，"
                 f"实际用到的铜层代码 {cand['copper_layer_codes_used']}）")
    for u in ir["unknowns"]:
        lines.append(f"  ⚪ 待确认 {u['field']}：{u['reason']}")
    for w in ir["warnings"]:
        lines.append(f"  ⚠️ {w['source']}:{w['line']} {w['message']}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="CouponGuard 免费打样工艺风险检查器")
    ap.add_argument("input", help="板子参数 JSON，或 .eprj3 工程目录 / .eprj3 索引文件 / .epcb2 / .esch2")
    ap.add_argument("--mode", choices=["smt_econ", "pcb_only"], default="smt_econ",
                    help="pcb_only 只查 PCB 免费范围，不报经济型 SMT 红线")
    ap.add_argument("--json", action="store_true", help="同时输出机器可读 JSON")
    ap.add_argument("--dump-ir", action="store_true",
                    help=".eprj3 输入时输出 BoardIR JSON")
    ap.add_argument("--rules", default=None,
                    help="规则文件路径（默认 couponguard.py 同目录 rules.toml）")
    ap.add_argument("--checks", default="",
                    help="额外检查，逗号分隔：erc（I2C/上拉/电源短路/悬空）、"
                         "power（线宽/压降/去耦/BQ25640）、"
                         "dfm（盘中孔/环宽/阻焊桥/MARK，阈值未核对灰灯）、"
                         "trace（锐角/stub/缩颈）；默认不启用")
    ap.add_argument("--official-drc", action="store_true",
                    help="聚合官方 DRC：探测 lceda-pro 并归一化结果；"
                         "命令接口未实机确认前报灰灯，不假绿")
    ap.add_argument("--official-drc-json", default=None, metavar="PATH",
                    help="官方 DRC 结果 JSON 文件，归一化后并入报告"
                         "（演示/离线结果；implies --official-drc）")
    ap.add_argument("--html", default=None, metavar="PATH",
                    help="把报告另存为单文件离线 HTML（内嵌 CSS、无外链）")
    ap.add_argument("--bill", action="store_true",
                    help="报告后附 SMT 三态准入与费用账单（价格待确认不编造）")
    args = ap.parse_args(argv)
    extra_checks = [c.strip().lower() for c in args.checks.split(",") if c.strip()]
    invalid = [c for c in extra_checks
               if c not in ("erc", "power", "dfm", "trace")]
    if invalid:
        print(f"--checks 不认识的检查：{', '.join(invalid)}"
              "（可选 erc,power,dfm,trace）", file=sys.stderr)
        return 2

    path = Path(args.input)
    is_project = path.is_dir() or path.suffix.lower() in (
        ".eprj3", ".epcb2", ".esch2", ".epan2")
    ir = None
    if is_project:
        try:
            import eprj3_parser
        except ImportError:
            print("找不到 eprj3_parser.py：解析 .eprj3 需要它与 couponguard.py 同目录",
                  file=sys.stderr)
            return 2
        ir = eprj3_parser.parse_project(path)
        board = eprj3_parser.board_to_check_input(ir)
        print(ir_summary(ir))
        print()
    else:
        with open(path, encoding="utf-8") as f:
            board = json.load(f)
    ruleset = load_rules(args.rules)
    if ruleset["error"]:
        print(f"规则文件错误：{ruleset['error']}", file=sys.stderr)
    results = check(board, mode=args.mode, rules=ruleset)
    if ir is not None and args.mode == "smt_econ" and not ruleset["error"]:
        comps = board.get("components") or []
        unchecked = [c["name"] for c in comps
                     if not any(k in c for k in
                                ("package", "bga_pitch_mm", "pin_pitch_mm"))]
        if unchecked:
            results.append({
                "level": "unknown", "rule_id": "IR-COMP-UNKNOWN",
                "item": "元件封装/间距",
                "detail": f"{len(unchecked)} 个元件在工程里没有可识别的封装/间距属性"
                          f"（{', '.join(unchecked[:5])}），经济型 SMT 适配待确认",
                "advice": "核对封装库属性，或用 JSON 输入补齐后复检",
                "coupon_impact": "unknown"})
    if extra_checks and not ruleset["error"]:
        # ERC/电源输入：工程输入用 BoardIR，JSON 输入用板子 dict 本身
        # （可含 components/nets/pins/power 字段）；缺字段时各规则灰灯。
        check_input = ir if ir is not None else board
        for name in extra_checks:
            try:
                module = __import__(name)
                results.extend(getattr(module, f"check_{name}")(check_input))
            except ImportError:
                print(f"找不到 {name}.py：--checks {name} 需要它与 "
                      "couponguard.py 同目录", file=sys.stderr)
                return 2
    if args.official_drc or args.official_drc_json:
        try:
            import drc_bridge
        except ImportError:
            print("找不到 drc_bridge.py：--official-drc 需要它与 "
                  "couponguard.py 同目录", file=sys.stderr)
            return 2
        raw_official = None
        if args.official_drc_json:
            try:
                with open(args.official_drc_json, encoding="utf-8") as f:
                    raw_official = json.load(f)
            except (OSError, ValueError) as exc:
                print(f"官方 DRC 结果 JSON 读取失败：{exc}", file=sys.stderr)
                return 2
        official = drc_bridge.check_official_drc(
            ir if ir is not None else args.input, raw=raw_official)
        results = drc_bridge.dedupe_findings(results + official)
    print(report(board, results, rules_version=ruleset["version"]))
    bill = None
    if args.bill or args.html:
        try:
            import billing
        except ImportError:
            print("找不到 billing.py：--bill/--html 需要它与 couponguard.py 同目录",
                  file=sys.stderr)
            return 2
        bill = billing.assess_smt(board, results)
        if args.bill:
            print(billing.format_bill(bill))
    if args.html:
        try:
            import html_report
        except ImportError:
            print("找不到 html_report.py：--html 需要它与 couponguard.py 同目录",
                  file=sys.stderr)
            return 2
        html_text = html_report.render_html(
            results, bill=bill,
            meta={"name": board.get("name"),
                  "rules_version": ruleset["version"]})
        try:
            Path(args.html).write_text(html_text, encoding="utf-8")
        except OSError as exc:
            print(f"HTML 报告写入失败：{exc}", file=sys.stderr)
            return 2
        print(f"HTML 报告已写入：{args.html}")
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    if args.dump_ir:
        if ir is None:
            print("--dump-ir 只对 .eprj3 工程输入有效", file=sys.stderr)
            return 2
        print("--- BoardIR JSON ---")
        print(json.dumps(ir, ensure_ascii=False, indent=2))
    if ruleset["error"]:
        return 2
    return 1 if any(r["level"] == "red" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
