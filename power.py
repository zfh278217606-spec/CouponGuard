"""CouponGuard 电源静态校核（v0.5 原型）。

输入 BoardIR 风格 dict 的 power 字段（或顶层同名字段）：
- traces / power_traces：[{name/net, current_a, width_mm, length_mm,
  layer: outer|inner, copper_oz, voltage_v, temp_rise_c}]
- decoupling：[{component, distance_mm}] 或 {"present": bool, ...}
- bq25640：{vbus/pmid/sw/bat/inductor/capacitors/ts: bool}（存在性）
components 用于检出 BQ25640 / 电感 / 电容 / TS 电阻。
字段缺失或非法（零/负/非数）时对应规则灰灯，绝不假绿。

公式：IPC-2221 线宽 I = k·ΔT^0.44·A^0.725（外层 k=0.048、
内层 k=0.024，A 为截面积 mil²）；压降 R = ρL/(W·t)，
铜电阻率 ρ = 1.68e-8 Ω·m（20℃，未计温升修正，估算性质）。
BQ25640 引脚/外围要求待数据手册核对，本版只查存在性。
"""
import math, re

RHO_COPPER = 1.68e-8          # Ω·m，20℃
OZ_TO_UM = 35.0               # 1oz 铜厚约 35µm
OZ_TO_MIL = 1.378             # 1oz 铜厚约 1.378mil
MIL_TO_MM = 0.0254
_K = {"outer": 0.048, "inner": 0.024}


def _finding(level, rule_id, item, detail, advice=""):
    return {"level": level, "rule_id": rule_id, "item": item,
            "detail": detail, "advice": advice,
            "coupon_impact": "unknown" if level == "unknown" else "none"}


def _pos(val):
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) and num > 0 else None


def required_width_mm(current_a, temp_rise_c=10.0, layer="outer",
                      copper_oz=1.0):
    """IPC-2221 反解所需线宽 mm；非法输入返回 None。"""
    current, rise, oz = _pos(current_a), _pos(temp_rise_c), _pos(copper_oz)
    k = _K.get(str(layer or "outer").lower())
    if current is None or rise is None or oz is None or k is None:
        return None
    area_mil2 = (current / (k * rise ** 0.44)) ** (1 / 0.725)
    return area_mil2 / (oz * OZ_TO_MIL) * MIL_TO_MM


def trace_drop_v(current_a, length_mm, width_mm, copper_oz=1.0):
    """走线压降 V：R = ρL/(W·t)；非法输入返回 None。"""
    current, length, width, oz = (_pos(current_a), _pos(length_mm),
                                  _pos(width_mm), _pos(copper_oz))
    if None in (current, length, width, oz):
        return None
    resistance = RHO_COPPER * (length / 1e3) / ((width / 1e3)
                                                 * oz * OZ_TO_UM * 1e-6)
    return current * resistance


def _power_section(ir):
    if not isinstance(ir, dict):
        return {}
    section = ir.get("power")
    return section if isinstance(section, dict) else ir


def _traces(ir):
    section = _power_section(ir)
    for key in ("traces", "power_traces"):
        val = section.get(key)
        if isinstance(val, list):
            return [t for t in val if isinstance(t, dict)], True
    return [], False


def _trace_label(t, idx):
    return str(t.get("name") or t.get("net") or f"走线{idx + 1}")


def check_trace_width(ir):
    rid, item = "PWR-WIDTH-001", "电源线宽（IPC-2221）"
    traces, present = _traces(ir)
    if not present or not traces:
        return [_finding("unknown", rid, item,
                         "无 power.traces 数据，无法校核线宽"
                         "（真实工程走线字段待提取）",
                         "补齐走线电流/线宽/层别后复检")]
    out = []
    for idx, t in enumerate(traces):
        label = _trace_label(t, idx)
        current, width = _pos(t.get("current_a")), _pos(t.get("width_mm"))
        # 字段在场但非法不得静默套默认值（v0.9：曾假绿）
        rise = _pos(t.get("temp_rise_c")) if "temp_rise_c" in t else 10.0
        layer = str(t.get("layer") or "outer").lower()
        oz = _pos(t.get("copper_oz")) if "copper_oz" in t else 1.0
        required = required_width_mm(current, rise, layer, oz) \
            if current is not None and rise is not None and oz is not None \
            else None
        if current is None or width is None or required is None:
            out.append(_finding("unknown", rid, f"{item} · {label}",
                                "电流/线宽缺失或非法（零/负/非数），无法校核",
                                "补齐 current_a 与 width_mm 后复检"))
        elif width < required:
            out.append(_finding(
                "red", rid, f"{item} · {label}",
                f"{current:g}A（{layer}层 {oz:g}oz 温升{rise:g}℃）需线宽 "
                f"≥{required:.2f}mm，实际 {width:g}mm，过流温升超标",
                "加宽走线/铺铜，或增加铜厚、并联过孔分流"))
        elif width < required * 1.2:
            out.append(_finding(
                "yellow", rid, f"{item} · {label}",
                f"线宽 {width:g}mm 仅略高于 IPC-2221 需求 {required:.2f}mm"
                f"（{current:g}A），裕量不足 20%",
                "建议加宽到需求的 1.2 倍以上或铺铜"))
        else:
            out.append(_finding(
                "green", rid, f"{item} · {label}",
                f"线宽 {width:g}mm ≥ IPC-2221 需求 {required:.2f}mm"
                f"（{current:g}A，{layer}层 {oz:g}oz 温升{rise:g}℃）"))
    return out


def check_voltage_drop(ir):
    rid, item = "PWR-DROP-001", "走线压降"
    traces, present = _traces(ir)
    if not present or not traces:
        return [_finding("unknown", rid, item,
                         "无 power.traces 数据，无法估算压降"
                         "（真实工程走线字段待提取）",
                         "补齐走线电流/长度/线宽/电压后复检")]
    out = []
    for idx, t in enumerate(traces):
        label = _trace_label(t, idx)
        voltage = _pos(t.get("voltage_v"))
        oz = _pos(t.get("copper_oz")) if "copper_oz" in t else 1.0
        drop = trace_drop_v(t.get("current_a"), t.get("length_mm"),
                            t.get("width_mm"), oz) \
            if oz is not None else None
        if voltage is None or drop is None:
            out.append(_finding("unknown", rid, f"{item} · {label}",
                                "电压/电流/长度/线宽缺失或非法，无法估算压降",
                                "补齐 voltage_v/current_a/length_mm/width_mm 后复检"))
            continue
        pct = drop / voltage * 100
        detail = (f"压降约 {drop * 1000:.0f}mV，占 {voltage:g}V 的 {pct:.1f}%"
                  "（ρ=1.68e-8 估算，未计过孔与温升）")
        if pct > 5:
            out.append(_finding("red", rid, f"{item} · {label}", detail,
                                "加宽/缩短走线或提高供电电压裕量"))
        elif pct > 3:
            out.append(_finding("yellow", rid, f"{item} · {label}", detail,
                                "压降偏大，建议加宽走线或就近放置负载"))
        else:
            out.append(_finding("green", rid, f"{item} · {label}", detail))
    return out


def check_decoupling(ir):
    rid, item = "PWR-DECOUPLE-001", "去耦电容距离"
    section = _power_section(ir)
    dec = section.get("decoupling")
    if dec is None:
        return [_finding("unknown", rid, item,
                         "无 power.decoupling 数据，去耦电容存在性与距离待确认"
                         "（真实工程坐标字段待提取）",
                         "补齐去耦电容及距电源脚距离后复检")]
    if isinstance(dec, dict):
        if dec.get("present") is False:
            return [_finding("red", rid, item, "明确无去耦电容",
                             "电源脚就近加 0.1µF 去耦（距离越近越好）")]
        entries = dec.get("entries") or []
        if not isinstance(entries, list) or not entries:
            return [_finding("unknown", rid, item,
                             "去耦电容距离数据缺失（缺坐标），待确认",
                             "补齐 distance_mm 后复检")]
    elif isinstance(dec, list):
        if not dec:
            return [_finding("red", rid, item, "去耦电容清单为空，视为缺失",
                             "电源脚就近加 0.1µF 去耦（距离越近越好）")]
        entries = dec
    else:
        return [_finding("unknown", rid, item,
                         "power.decoupling 格式无法识别，待确认",
                         "按 [{component, distance_mm}] 补齐后复检")]
    out = []
    for idx, e in enumerate(entries):
        if not isinstance(e, dict):
            out.append(_finding("unknown", rid, item,
                                f"第 {idx + 1} 条去耦记录格式无法识别，待确认"))
            continue
        label = str(e.get("component") or e.get("cap") or f"去耦{idx + 1}")
        if e.get("present") is False:
            out.append(_finding("red", rid, f"{item} · {label}",
                                "去耦电容缺失", "电源脚就近补 0.1µF 去耦"))
            continue
        dist_raw = e.get("distance_mm")
        dist = None
        if not isinstance(dist_raw, bool) and dist_raw is not None:
            try:
                _d = float(dist_raw)
                dist = _d if math.isfinite(_d) and _d >= 0 else None
            except (TypeError, ValueError):
                dist = None
        if dist is None:
            out.append(_finding("unknown", rid, f"{item} · {label}",
                                "距电源脚距离缺失（缺坐标），待确认",
                                "补齐 distance_mm 后复检"))
        elif dist > 5:
            out.append(_finding("yellow", rid, f"{item} · {label}",
                                f"距电源脚 {dist:g}mm > 5mm，去耦效果打折",
                                "挪近电源脚，回路面积最小化"))
        else:
            out.append(_finding("green", rid, f"{item} · {label}",
                                f"距电源脚 {dist:g}mm，在 5mm 内"))
    return out


def _components(ir):
    comps = ir.get("components") if isinstance(ir, dict) else None
    return [c for c in comps if isinstance(c, dict)] if isinstance(comps, list) else []


def _part_text(c):
    attrs = c.get("attributes") if isinstance(c.get("attributes"), dict) else {}
    return " ".join(str(x) for x in (
        c.get("designator"), c.get("name"), c.get("device_name"),
        c.get("part"), attrs.get("DeviceName"), attrs.get("Name")) if x).upper()


def check_bq25640(ir):
    rid, item = "PWR-BQ25640-001", "BQ25640 充电路径"
    section = _power_section(ir)
    info = section.get("bq25640")
    comps = _components(ir)
    has_chip = any("BQ25640" in _part_text(c) for c in comps) \
        or isinstance(info, dict)
    if not has_chip:
        if comps:
            return [_finding("green", rid, item,
                             "元件清单未检出 BQ25640，本项不适用")]
        return [_finding("unknown", rid, item,
                         "无 components 数据，无法确认是否有 BQ25640",
                         "补齐 BoardIR components 后复检")]
    info = info if isinstance(info, dict) else {}
    net_names = " ".join(str(n.get("name") or "")
                         for n in (ir.get("nets") or [])
                         if isinstance(n, dict)).upper() \
        if isinstance(ir, dict) else ""
    # (字段, 中文名, 明确缺失时级别, 从元件/网络推断的正则或 None)
    checks = [
        ("vbus", "VBUS 输入路径", "red", r"VBUS"),
        ("pmid", "PMID 节点电容", "yellow", r"PMID"),
        ("sw", "SW 开关节点", "yellow", r"\bSW\b|SW_"),
        ("bat", "BAT 电池路径", "red", r"VBAT|BAT"),
        ("inductor", "功率电感", "red", None),
        ("capacitors", "输入/输出电容", "yellow", None),
        ("ts", "TS 温度检测电阻", "yellow", r"\bTS\b|TS_"),
    ]
    has_inductor = any(re.match(r"L\d", str(c.get("designator")
                                            or c.get("name") or "").upper())
                       for c in comps)
    has_cap = any(re.match(r"C\d", str(c.get("designator")
                                       or c.get("name") or "").upper())
                  for c in comps)
    out, unknown_items = [], []
    for field, label, level, pattern in checks:
        val = info.get(field)
        if val is True:
            continue
        if val is False:
            out.append(_finding(level, rid, f"{item} · {label}",
                                f"{label}明确缺失（存在性检查，待数据手册核对）",
                                "按 BQ25640 数据手册补齐外围"))
            continue
        if val is not None and not isinstance(val, bool):
            unknown_items.append(label + "（标注非布尔值）")
            continue
        inferred = False
        if field == "inductor":
            inferred = has_inductor
        elif field == "capacitors":
            inferred = has_cap
        elif pattern and re.search(pattern, net_names):
            inferred = True
        if not inferred:
            unknown_items.append(label)
    if unknown_items:
        out.append(_finding(
            "unknown", rid, item,
            "以下存在性无法确认（缺 nets/外围标注，待真实工程字段与"
            f"数据手册核对）：{'、'.join(unknown_items)}",
            "补齐 power.bq25640 存在性标注或 nets 后复检"))
    if not out:
        out.append(_finding("green", rid, item,
                            "VBUS/PMID/SW/BAT 路径与电感/电容/TS 存在性齐全"
                            "（仅存在性，参数待数据手册核对）"))
    return out


def check_power(ir):
    """电源静态校核全套，返回与 couponguard.check() 兼容的 Finding 列表。"""
    if not isinstance(ir, dict):
        ir = {}
    return (check_trace_width(ir) + check_voltage_drop(ir)
            + check_decoupling(ir) + check_bq25640(ir))
