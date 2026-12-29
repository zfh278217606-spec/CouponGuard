#!/usr/bin/env python3
"""CouponGuard — 免费打样工艺风险检查器

读取一块板子的工艺参数（JSON），按嘉立创免费打样券与经济型 SMT 的
已知限制逐项检查，输出红/黄/绿/灰分级的中文风险报告。

v0.2：规则带 rule_id 与券影响分级（废券/加钱/待确认），支持
--mode pcb_only（只查 PCB，不报 SMT 红线），脏数据降级为灰灯
待确认而不是假绿灯。后续版本接入嘉立创 EDA CLI 直接读 .eprj3 工程。

限制数值来自 2026-12 实际下单踩坑，规则以嘉立创官网当期下单页为准。
"""
import argparse, json, math, sys

RULE_VERSION = "2026-12"
FREE_MAX_MM = 100.0
FREE_BLACK_MAX_LAYERS = 2
ECON_SMT_MIN_BGA_PITCH = 0.4
ECON_SMT_MIN_PIN_PITCH = 0.4
MICRO_PACKAGES = {"0201", "01005"}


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


def check(board: dict, mode: str = "smt_econ") -> list[dict]:
    """返回检查项列表：level(red/yellow/green/unknown)、rule_id、item、
    detail、advice、coupon_impact(voucher_void/surcharge/none/unknown)。"""
    out = []

    def add(level, rule_id, item, detail, advice="", impact="none"):
        out.append({"level": level, "rule_id": rule_id, "item": item,
                    "detail": detail, "advice": advice, "coupon_impact": impact})

    w, h = _to_float(board.get("width_mm")), _to_float(board.get("height_mm"))
    if w is None or h is None or w <= 0 or h <= 0:
        add("unknown", "BRD-SIZE-ERR", "板框尺寸", "板框宽高缺失或非法，无法确认是否在免费范围内",
            "补齐板框尺寸后复检", "unknown")
    elif w > FREE_MAX_MM or h > FREE_MAX_MM:
        add("red", "BRD-SIZE-100", "板框尺寸",
            f"{w:g}x{h:g}mm 超过免费券 {FREE_MAX_MM:.0f}x{FREE_MAX_MM:.0f}mm 上限，券失效",
            "缩小板框，或改用不限尺寸的大板渠道", "voucher_void")
    else:
        add("green", "BRD-SIZE-100", "板框尺寸", f"{w:g}x{h:g}mm 在免费券范围内")

    layers_raw = board.get("layers")
    layers = int(layers_raw) if isinstance(layers_raw, (int, float)) \
        and not isinstance(layers_raw, bool) else None
    color = str(board.get("solder_mask") or "").strip().lower()
    if color == "black" and layers is not None and layers > FREE_BLACK_MAX_LAYERS:
        add("yellow", "PCB-BLK-2L", "阻焊颜色",
            f"黑色阻焊免费只限 {FREE_BLACK_MAX_LAYERS} 层，{layers} 层黑板要付费",
            "改绿色免费，或接受付费差价", "surcharge")
    elif color:
        add("green", "PCB-BLK-2L", "阻焊颜色", f"{color} / {layers} 层在免费范围内")

    finish = str(board.get("surface_finish") or "").strip().upper()
    if finish == "ENIG":
        add("yellow", "PCB-ENIG-FEE", "表面处理",
            "沉金券不覆盖沉金工艺费，需自付（随面积/层数浮动，以当期下单页为准）",
            "预算敏感可改 OSP（免费券下 ¥0）", "surcharge")
    elif finish:
        add("green", "PCB-ENIG-FEE", "表面处理", f"{finish} 无额外工艺费风险")

    via = _norm_bool(board.get("via_in_pad"))
    if via is True:
        add("red", "PCB-VIA-IN-PAD", "盘中孔",
            "需要盘中孔/特殊工艺，免费券失效【废券级】",
            "改布局避开，或接受特殊工艺付费", "voucher_void")
    elif via is None and "via_in_pad" in board:
        add("unknown", "PCB-VIA-IN-PAD", "盘中孔", "盘中孔状态无法确认",
            "导出工程后复核", "unknown")

    if mode == "smt_econ":
        for comp in board.get("components") or []:
            if not isinstance(comp, dict):
                continue
            name = comp.get("name", "未命名元件")
            pitch = _to_float(comp.get("bga_pitch_mm"))
            if pitch is not None and pitch <= ECON_SMT_MIN_BGA_PITCH:
                add("red", "SMT-BGA-04", f"BGA 球距 · {name}",
                    f"球距 {pitch:g}mm，经济型 SMT 不支持，普通板布不出内圈线、被迫盘中孔/HDI，免费券失效【废券级】",
                    "优先换 QFN 等大间距封装；非用不可则预算标准型 SMT + 特殊工艺费",
                    "voucher_void")
            pin = _to_float(comp.get("pin_pitch_mm"))
            if pin is not None and pin < ECON_SMT_MIN_PIN_PITCH:
                add("red", "SMT-PIN-04", f"引脚间距 · {name}",
                    f"引脚间距 {pin:g}mm < {ECON_SMT_MIN_PIN_PITCH}mm，经济型 SMT 不支持",
                    "换大间距封装，或升标准型 SMT", "voucher_void")
            pkg = _norm_pkg(comp.get("package"))
            if pkg in MICRO_PACKAGES:
                add("red", "SMT-PKG-MICRO", f"元件封装 · {name}",
                    f"{pkg} 小于 0402，经济型 SMT 不支持",
                    "换 0402 及以上封装", "voucher_void")
    return out


def report(board: dict, results: list[dict]) -> str:
    icon = {"red": "🔴", "yellow": "🟡", "green": "🟢", "unknown": "⚪"}
    if any(r["level"] == "red" for r in results):
        worst, verdict = "red", "免费券大概率失效 / 必须改版或付费"
    elif any(r["level"] == "unknown" for r in results):
        worst, verdict = "unknown", "有待确认项，补齐数据后复检"
    elif any(r["level"] == "yellow" for r in results):
        worst, verdict = "yellow", "券能用，但有额外自付项"
    else:
        worst, verdict = "green", "在免费范围内，可放心下单"
    lines = [f"CouponGuard 报告 — {board.get('name', '未命名板')}（规则 {RULE_VERSION}）",
             f"结论：{icon[worst]} {verdict}", ""]
    for r in results:
        lines.append(f"{icon[r['level']]} [{r['rule_id']}] {r['item']}：{r['detail']}")
        if r["advice"]:
            lines.append(f"   建议：{r['advice']}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="CouponGuard 免费打样工艺风险检查器")
    ap.add_argument("board_json", help="板子参数 JSON 文件")
    ap.add_argument("--mode", choices=["smt_econ", "pcb_only"], default="smt_econ",
                    help="pcb_only 只查 PCB 免费范围，不报经济型 SMT 红线")
    ap.add_argument("--json", action="store_true", help="同时输出机器可读 JSON")
    args = ap.parse_args(argv)
    with open(args.board_json, encoding="utf-8") as f:
        board = json.load(f)
    results = check(board, mode=args.mode)
    print(report(board, results))
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    return 1 if any(r["level"] == "red" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
