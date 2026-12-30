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

v0.59（小红书 P1-7/P1-9）：LDO 功耗 P=(Vin-Vout)×Iout 估算
（PWR-LDO-001~003，声明 power.ldo vin_v/vout_v/iout_a 或
power.loads 求和，网络名推断封顶黄，Iout 无来源灰，散热
POUR 未提取灰）；器件耐压（PWR-VOLT-001，voltage_rating
等属性 vs 网络电压，降额比例为配置提示）；反激环路
（PWR-VOLT-002，静态查不了灰灯说明）。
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
            + check_decoupling(ir) + check_bq25640(ir)
            + check_ldo_power(ir) + check_ldo_caps(ir)
            + check_ldo_thermal(ir) + check_voltage_rating(ir)
            + check_flyback_loop(ir))


# ---- v0.59 小红书队列 P1-7 LDO 功耗 + P1-9 器件耐压 ----
# 器件识别只用关键词/位号，功耗与耐压判定只用声明值或网络名推断；
# 数据手册数值（dropout/热阻/额定）未逐项核对前不写死：阈值未核对
# 只黄提示，推断值封顶黄，缺数据灰，绝不假绿不假红。

_LDO_WORDS = ("AMS1117", "LM1117", "1117", "LDO", "线性稳压",
              "XC6206", "ME6211", "RT9013", "AP2112", "MCP1700",
              "HT7333", "HT7350", "TPS7", "LT304", "7805", "7812",
              "78L05", "7905", "LM7805", "LM7812")
# 功耗黄提示阈值（W）：通用提示口径，非任何器件数据手册限值
_LDO_POWER_HINT_W = 1.0
# 压差黄提示阈值（V）：dropout 未核对时只提示核对，不作判定依据
_LDO_HEADROOM_HINT_V = 0.5
# 耐压降额提示比例默认值：配置提示，非器件事实，可由
# power.voltage_derating_factor 覆盖
_VOLT_DERATING_DEFAULT = 1.25


def _comp_text(c):
    attrs = c.get("attributes") if isinstance(c.get("attributes"), dict) else {}
    parts = [c.get("designator"), c.get("device_name"), c.get("part"),
             c.get("mpn"), c.get("name"), c.get("footprint"),
             c.get("package"), c.get("value"), c.get("type")]
    parts += list(attrs.values())
    return " ".join(str(x) for x in parts if x).upper()


def _designator(c):
    return str(c.get("designator") or c.get("name") or "未命名元件")


def _attr(c, keys):
    """元件顶层/attributes 按键名（不分大小写）取首个在场值。"""
    attrs = c.get("attributes") if isinstance(c.get("attributes"), dict) else {}
    lowered = {str(k).lower(): v for k, v in attrs.items()}
    for key in keys:
        if key in c:
            return c[key], True
        if key.lower() in lowered:
            return lowered[key.lower()], True
    return None, False


def _parse_volts(val):
    """解析电压值：数或 '16V'/'3.3' 字符串；非法/非正返回 None。"""
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        return _pos(val)
    m = re.fullmatch(r"\s*([0-9]+(?:\.[0-9]+)?)\s*[Vv]?\s*", str(val))
    return _pos(m.group(1)) if m else None


def _nets(ir):
    nets = ir.get("nets") if isinstance(ir, dict) else None
    if isinstance(nets, dict):
        return [{"name": k, **(v if isinstance(v, dict) else {})}
                for k, v in nets.items()]
    return [n for n in nets if isinstance(n, dict)] \
        if isinstance(nets, list) else []


def _all_pins(ir):
    """顶层 pins + nets.pins 归一为带 net 的引脚 dict 列表。"""
    out = []
    pins = ir.get("pins") if isinstance(ir, dict) else None
    if isinstance(pins, list):
        out += [p for p in pins if isinstance(p, dict)]
    for net in _nets(ir):
        # v0.72：nets[].pins 写成计数整数/字符串曾 TypeError
        # 崩溃；只认列表形态，其余不猜引脚
        net_pins = net.get("pins")
        for p in net_pins if isinstance(net_pins, list) else []:
            if isinstance(p, dict):
                q = dict(p)
                q.setdefault("net", net.get("name"))
                out.append(q)
    return out


def _pin_name(pin):
    return str(pin.get("pin_name") or pin.get("name")
               or pin.get("pin") or "").strip().upper()


def _pin_net(pin):
    net = pin.get("net")
    if net is None or str(net).strip() == "" \
            or str(net).strip().upper() in ("NC", "N/C", "无连接"):
        return None
    return str(net)


def _pins_by_comp(ir):
    out = {}
    for pin in _all_pins(ir):
        comp = str(pin.get("component") or pin.get("designator") or "")
        if comp:
            out.setdefault(comp, []).append(pin)
    return out


def _net_voltage(ir, net_name):
    """(电压V或None, 来源 declared|name|None)。

    声明值：nets 条目 voltage_v/voltage；网络名推断：3V3/5V/+12V/
    1V8 等形态，GND/AGND/PGND 为 0V。VBUS/VCC 等无数字名不猜。
    """
    if not net_name:
        return None, None
    for net in _nets(ir):
        if str(net.get("name")) == str(net_name):
            for key in ("voltage_v", "voltage"):
                if key in net:
                    val = _parse_volts(net[key])
                    return (val, "declared") if val is not None \
                        else (None, None)
    name = str(net_name).strip().upper()
    if re.fullmatch(r"[AP]?GND|GROUND|地", name):
        return 0.0, "name"
    m = re.search(r"(?<![0-9A-Z])([0-9]+)V([0-9]+)(?![0-9])", name)
    if m:
        return float(f"{m.group(1)}.{m.group(2)}"), "name"
    m = re.search(r"(?<![0-9A-Z.])([0-9]+(?:\.[0-9]+)?)V(?![0-9A-Z])",
                  name)
    if m:
        return float(m.group(1)), "name"
    return None, None


def _ldo_decls(ir):
    """power.ldo / power.regulators 声明列表（dict 或 list）。"""
    section = _power_section(ir)
    for key in ("ldo", "regulators", "ldos"):
        val = section.get(key)
        if isinstance(val, dict):
            return [val]
        if isinstance(val, list):
            return [d for d in val if isinstance(d, dict)]
    return []


def _ldo_comps(ir):
    """(强识别 LDO 元件列表, 弱候选位号列表)。

    强：器件名含 LDO/AMS1117 等关键词，或有 power.ldo 声明对应位号。
    弱：有 VIN+VOUT 功能脚但器件名不含关键词——无法确认是否 LDO。
    """
    comps = _components(ir)
    decl_names = {str(d.get("component") or d.get("designator") or "")
                  for d in _ldo_decls(ir)}
    pins_by_comp = _pins_by_comp(ir)
    strong, weak = [], []
    for c in comps:
        text = _comp_text(c)
        if any(w in text for w in _LDO_WORDS) \
                or _designator(c) in decl_names:
            strong.append(c)
            continue
        names = {_pin_name(p) for p in pins_by_comp.get(_designator(c), [])}
        if names & {"VIN", "VI"} and names & {"VOUT", "VO"}:
            weak.append(_designator(c))
    return strong, weak


def _no_ldo(ir, rid, item):
    comps = _components(ir)
    if not comps:
        return [_finding("unknown", rid, item,
                         "无 components 数据，无法确认是否有 LDO/线性稳压器",
                         "补齐 BoardIR components 后复检")]
    _strong, weak = _ldo_comps(ir)
    if weak:
        return [_finding(
            "unknown", rid, item,
            f"{'、'.join(weak)} 有 VIN/VOUT 脚但器件名未识别为 LDO"
            "（关键词未命中），无法确认是否线性稳压器，不假绿",
            "补器件名/型号或 power.ldo 声明后复检")]
    return [_finding("green", rid, item,
                     "元件清单未检出 LDO/线性稳压器，本项不适用")]


def _ldo_decl_for(ir, comp):
    name = _designator(comp)
    for d in _ldo_decls(ir):
        if str(d.get("component") or d.get("designator") or "") == name:
            return d
    decls = _ldo_decls(ir)
    return decls[0] if len(decls) == 1 and not (
        decls[0].get("component") or decls[0].get("designator")) else {}


def _ldo_io_nets(ir, comp):
    """(vin网络, vout网络) 按功能脚名；识别不到为 None。"""
    vin_net = vout_net = None
    for pin in _pins_by_comp(ir).get(_designator(comp), []):
        pname, net = _pin_name(pin), _pin_net(pin)
        if not net:
            continue
        if pname in ("VIN", "VI", "INPUT", "IN") and vin_net is None:
            vin_net = net
        elif pname in ("VOUT", "VO", "OUTPUT", "OUT") and vout_net is None:
            vout_net = net
    return vin_net, vout_net


def _declared_volts(decl, comp, keys):
    for src in (decl, comp):
        if isinstance(src, dict):
            for key in keys:
                if key in src:
                    return _parse_volts(src[key])
    val, present = _attr(comp, keys)
    return _parse_volts(val) if present else None


def _ldo_iout(ir, comp, decl, vout_net):
    """(Iout A或None, 来源说明)。无声明/负载求和来源必灰不猜。"""
    for src in (decl, comp):
        if isinstance(src, dict):
            for key in ("iout_a", "load_current_a", "output_current_a"):
                if key in src:
                    val = _pos(src[key])
                    return (val, "声明负载电流") if val is not None \
                        else (None, "声明负载电流非法（零/负/非数）")
    val, present = _attr(comp, ("iout_a", "load_current_a"))
    if present:
        parsed = _pos(val)
        return (parsed, "属性声明负载电流") if parsed is not None \
            else (None, "属性声明负载电流非法")
    section = _power_section(ir)
    loads = section.get("loads")
    if vout_net and isinstance(loads, list):
        matched = [l for l in loads if isinstance(l, dict)
                   and str(l.get("net") or "") == str(vout_net)]
        if matched:
            currents = [_pos(l.get("current_a")) for l in matched]
            if all(c is not None for c in currents):
                return sum(currents), f"power.loads 在 {vout_net} 求和"
            return None, "power.loads 有条目电流缺失/非法，求和不可信"
    if vout_net:
        pins_by_comp = _pins_by_comp(ir)
        by_name = {_designator(c): c for c in _components(ir)}
        members = {str(p.get("component") or p.get("designator") or "")
                   for p in _all_pins(ir) if _pin_net(p) == str(vout_net)}
        members.discard(_designator(comp))
        load_comps = [by_name[m] for m in members if m in by_name
                      and not _is_cap(by_name[m])]
        if load_comps:
            currents = []
            for c in load_comps:
                v, has = _attr(c, ("current_a", "load_current_a"))
                currents.append(_pos(v) if has else None)
            if all(c is not None for c in currents):
                return sum(currents), f"{vout_net} 上负载元件电流求和"
            return None, (f"{vout_net} 上负载元件电流未全声明，"
                          "求和会低估，不猜")
    return None, "无负载电流声明/求和来源"


def check_ldo_power(ir):
    rid, item = "PWR-LDO-001", "LDO 功耗/压差"
    strong, _weak = _ldo_comps(ir)
    if not strong:
        return _no_ldo(ir, rid, item)
    out = []
    for comp in strong:
        name = _designator(comp)
        decl = _ldo_decl_for(ir, comp)
        vin_net, vout_net = _ldo_io_nets(ir, comp)
        vin = _declared_volts(decl, comp, ("vin_v", "input_voltage_v"))
        vin_src = "declared" if vin is not None else None
        if vin is None and vin_net:
            vin, vin_src = _net_voltage(ir, vin_net)
        vout = _declared_volts(decl, comp, ("vout_v", "output_voltage_v"))
        vout_src = "declared" if vout is not None else None
        if vout is None and vout_net:
            vout, vout_src = _net_voltage(ir, vout_net)
        iout, iout_src = _ldo_iout(ir, comp, decl, vout_net)
        inferred = "name" in (vin_src, vout_src)
        src_note = "（电压由网络名推断，不确定，封顶黄）" if inferred else ""
        if vin is None or vout is None:
            missing = "、".join(
                x for x, v in (("Vin", vin), ("Vout", vout)) if v is None)
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                f"{missing} 无法确定（无声明值，VIN/VOUT 网络名亦推不出"
                "电压），功耗/压差无法估算，不猜",
                "补 power.ldo 的 vin_v/vout_v 或给网络声明 voltage_v"))
            continue
        headroom = vin - vout
        dropout = _declared_volts(decl, comp, ("dropout_v",))
        if headroom <= 0:
            level = "yellow" if inferred else "red"
            out.append(_finding(
                level, rid, f"{item} · {name}",
                f"Vin {vin:g}V ≤ Vout {vout:g}V，线性稳压器无法升压"
                f"{src_note}",
                "提高输入电压或改用升压/DC-DC，核对网络电压声明"))
            continue
        if dropout is not None and headroom < dropout:
            level = "yellow" if inferred else "red"
            out.append(_finding(
                level, rid, f"{item} · {name}",
                f"压差 {headroom:.2f}V < 声明 dropout {dropout:g}V，"
                f"输出稳不住{src_note}",
                "提高 Vin、降低 Vout 或换低 dropout 器件（按数据手册）"))
            continue
        if iout is None:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                f"Vin {vin:g}V→Vout {vout:g}V（压差 {headroom:.2f}V），"
                f"但{iout_src}，功耗 P=(Vin-Vout)×Iout 无法估算，不猜",
                "补 power.ldo iout_a 或 power.loads 负载电流后复检"))
            continue
        power_w = headroom * iout
        limit = _declared_volts(decl, comp,
                                 ("max_power_w", "power_limit_w"))
        detail = (f"P≈({vin:g}-{vout:g})V×{iout:g}A={power_w:.2f}W"
                  f"（{iout_src}，未计静态电流，估算口径）{src_note}")
        notes = []
        if dropout is None and headroom < _LDO_HEADROOM_HINT_V:
            notes.append(f"压差仅 {headroom:.2f}V，dropout 阈值未核对"
                         "数据手册，只黄提示核对")
        if limit is not None and power_w > limit:
            level = "yellow" if inferred else "red"
            out.append(_finding(
                level, rid, f"{item} · {name}",
                detail + f"，超声明功耗上限 {limit:g}W",
                "换 DC-DC、降低压差/负载，或加强散热并按数据手册核热阻"))
        elif power_w >= _LDO_POWER_HINT_W or notes or inferred:
            advice = "功耗偏大时优先换 DC-DC，或降低 Vin/Vout 压差、加强散热铜皮"
            if notes:
                advice = "按数据手册核对 dropout 与封装热阻；" + advice
            out.append(_finding(
                "yellow", rid, f"{item} · {name}",
                detail + ("；" + "；".join(notes) if notes else "")
                + (f"；≥{_LDO_POWER_HINT_W:g}W 提示阈值（通用提示，"
                   "非器件限值）" if power_w >= _LDO_POWER_HINT_W else ""),
                advice))
        else:
            out.append(_finding("green", rid, f"{item} · {name}", detail))
    return out


def _is_cap(c):
    if re.match(r"C\d", _designator(c).upper()):
        return True
    text = _comp_text(c)
    return any(w in text for w in ("CAPACITOR", "电容", "MLCC"))


def check_ldo_caps(ir):
    rid, item = "PWR-LDO-002", "LDO 输入/输出电容"
    strong, _weak = _ldo_comps(ir)
    if not strong:
        return _no_ldo(ir, rid, item)
    pins_by_comp = _pins_by_comp(ir)
    cap_nets = {}
    for c in _components(ir):
        if _is_cap(c):
            for pin in pins_by_comp.get(_designator(c), []):
                net = _pin_net(pin)
                if net:
                    cap_nets.setdefault(net, []).append(_designator(c))
    has_pins = bool(_all_pins(ir))
    out = []
    for comp in strong:
        name = _designator(comp)
        decl = _ldo_decl_for(ir, comp)
        vin_net, vout_net = _ldo_io_nets(ir, comp)
        problems, unknowns = [], []
        for label, net, key in (("输入", vin_net, "input_cap"),
                                ("输出", vout_net, "output_cap")):
            declared = decl.get(key) if isinstance(decl, dict) else None
            if declared is True:
                continue
            if declared is False:
                problems.append(f"{label}电容明确缺失（声明）")
            elif net and cap_nets.get(net):
                continue
            elif net and has_pins:
                problems.append(f"{label}网络 {net} 上未检出电容")
            else:
                unknowns.append(f"{label}电容（{label}网络/引脚数据缺失）")
        if problems:
            out.append(_finding(
                "yellow", rid, f"{item} · {name}",
                "；".join(problems) + "（只查存在性，容值/ESR 待数据手册核对）",
                "按数据手册在 VIN/VOUT 脚就近补输入/输出电容"))
        elif unknowns:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                "、".join(unknowns) + " 存在性无法确认，不假绿",
                "补 pins 网表或 power.ldo input_cap/output_cap 声明"))
        else:
            out.append(_finding(
                "green", rid, f"{item} · {name}",
                "输入/输出网络均检出电容（仅存在性，容值/ESR 待核对）"))
    return out


def check_ldo_thermal(ir):
    rid, item = "PWR-LDO-003", "LDO 散热铜皮"
    strong, _weak = _ldo_comps(ir)
    if not strong:
        return _no_ldo(ir, rid, item)
    section = _power_section(ir)
    out = []
    for comp in strong:
        name = _designator(comp)
        decl = _ldo_decl_for(ir, comp)
        area = None
        for src in (decl, comp, section.get("thermal")
                    if isinstance(section.get("thermal"), dict) else {}):
            if isinstance(src, dict):
                for key in ("copper_area_mm2", "thermal_copper_mm2",
                            "pour_area_mm2"):
                    if key in src:
                        area = _pos(src[key])
                        break
            if area is not None:
                break
        if area is None:
            val, present = _attr(comp, ("copper_area_mm2",))
            area = _pos(val) if present else None
        pours = ir.get("pours") or ir.get("copper_pours") \
            if isinstance(ir, dict) else None
        if area is not None:
            out.append(_finding(
                "green", rid, f"{item} · {name}",
                f"声明散热铜皮面积 {area:g}mm²（仅面积记录，结温未校核，"
                "封装热阻待数据手册核对）"))
        elif isinstance(pours, list) and pours:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                "有铺铜记录但未与该 LDO 关联/面积未定版，散热无法确认",
                "补 power.ldo copper_area_mm2 或待 POUR 字段定版"))
        else:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                "散热铜皮/POUR 未提取，散热能力无法确认，不假绿",
                "补散热铜皮面积声明，或待 dot 定版 POUR 字段后复检"))
    return out


_VOLT_RATING_KEYS = ("voltage_rating", "voltage_rating_v",
                     "rated_voltage", "rated_voltage_v", "v_rating",
                     "额定电压", "耐压")
_MOS_RATING_KEYS = ("vds_max", "vdss", "vds_rating")


def _volt_candidate_kind(c):
    text = _comp_text(c)
    name = _designator(c).upper()
    if "LED" in text:
        return None
    if _is_cap(c):
        return "电容"
    if any(w in text for w in ("TVS", "稳压管", "ZENER")):
        return "TVS/稳压管"
    if any(w in text for w in ("MOSFET", "MOS管")) \
            or re.match(r"Q\d", name):
        return "MOS管"
    if any(w in text for w in ("DIODE", "二极管")) \
            or re.match(r"D\d", name):
        return "二极管"
    return None


def check_voltage_rating(ir):
    rid, item = "PWR-VOLT-001", "器件耐压"
    comps = _components(ir)
    if not comps:
        return [_finding("unknown", rid, item,
                         "无 components 数据，无法确认器件耐压",
                         "补齐 BoardIR components 后复检")]
    candidates = [(c, _volt_candidate_kind(c)) for c in comps]
    candidates = [(c, k) for c, k in candidates if k]
    if not candidates:
        return [_finding("green", rid, item,
                         "未检出电容/二极管/TVS/MOS管，本项不适用")]
    section = _power_section(ir)
    derating = _VOLT_DERATING_DEFAULT
    derating_bad = False
    for src in (section, ir):
        if isinstance(src, dict) and "voltage_derating_factor" in src:
            val = _pos(src["voltage_derating_factor"])
            if val is None or val < 1:
                derating_bad = True
            else:
                derating = val
            break
    pins_by_comp = _pins_by_comp(ir)
    out = []
    for comp, kind in candidates:
        name = _designator(comp)
        keys = _VOLT_RATING_KEYS + (_MOS_RATING_KEYS if kind == "MOS管"
                                    else ())
        raw, present = _attr(comp, keys)
        rating = _parse_volts(raw) if present else None
        nets = []
        for pin in pins_by_comp.get(name, []):
            net = _pin_net(pin)
            if net and net not in nets:
                nets.append(net)
        net_volts = [(net, *_net_voltage(ir, net)) for net in nets]
        known = [(net, v, s) for net, v, s in net_volts if v is not None]
        if derating_bad:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}（{kind}）",
                "voltage_derating_factor 配置非法（须为 ≥1 的数），"
                "降额判定无法进行，不套默认值假绿",
                "修正降额配置后复检"))
        elif rating is None:
            why = "额定电压属性缺失" if not present \
                else "额定电压属性非法（零/负/非数）"
            out.append(_finding(
                "unknown", rid, f"{item} · {name}（{kind}）",
                f"{why}（voltage_rating 等字段未提取/未声明），耐压无法确认",
                "补 voltage_rating 属性（按数据手册/选型）后复检"))
        elif not known or (any(v is None for _n, v, _s in net_volts)
                           and not (known and rating < max(
                               v for _n, v, _s in known))):
            # 一端 GND 已知、另一端未知也不能判绿：跨器件电压未定
            out.append(_finding(
                "unknown", rid, f"{item} · {name}（{kind}）",
                f"额定 {rating:g}V，但所在网络电压无法确定"
                "（无声明值、网络名推不出），无法比较，不猜",
                "给网络声明 voltage_v 或补 pins 网表后复检"))
        else:
            net, volts, src = max(known, key=lambda x: x[1])
            inferred = src == "name"
            src_note = "（网络电压由网络名推断，封顶黄）" if inferred else ""
            if rating < volts:
                level = "yellow" if inferred else "red"
                out.append(_finding(
                    level, rid, f"{item} · {name}（{kind}）",
                    f"额定 {rating:g}V < 网络 {net} 电压 {volts:g}V，"
                    f"超耐压{src_note}",
                    "换更高耐压档位器件，并核对瞬态尖峰余量"))
            elif rating < volts * derating:
                out.append(_finding(
                    "yellow", rid, f"{item} · {name}（{kind}）",
                    f"额定 {rating:g}V 对网络 {net} {volts:g}V 余量不足"
                    f"（降额提示比例 {derating:g}×，配置提示非器件事实）"
                    f"{src_note}",
                    "建议升一档耐压，或确认瞬态/降额要求后接受"))
            elif inferred:
                out.append(_finding(
                    "yellow", rid, f"{item} · {name}（{kind}）",
                    f"额定 {rating:g}V ≥ 网络 {net} 推断电压 {volts:g}V"
                    f"×{derating:g}{src_note}",
                    "给网络声明 voltage_v 后可定版判定"))
            else:
                out.append(_finding(
                    "green", rid, f"{item} · {name}（{kind}）",
                    f"额定 {rating:g}V ≥ 网络 {net} {volts:g}V"
                    f"×{derating:g} 降额提示比例"))
    return out


def check_flyback_loop(ir):
    rid, item = "PWR-VOLT-002", "反激环路稳定性"
    comps = _components(ir)
    section = _power_section(ir)
    detected = section.get("flyback") is True or any(
        w in _comp_text(c) for c in comps for w in ("FLYBACK", "反激"))
    if detected:
        return [_finding(
            "unknown", rid, item,
            "检出反激拓扑：环路稳定性/补偿/尖峰幅值静态检查查不了，"
            "本项灰灯不假绿（耐压只查额定值，见 PWR-VOLT-001）",
            "按控制器数据手册做环路设计并实测波形后确认")]
    if not comps:
        return [_finding("unknown", rid, item,
                         "无 components 数据，无法确认是否有反激拓扑",
                         "补齐 BoardIR components 后复检")]
    return [_finding("green", rid, item,
                     "未检出反激拓扑，本项不适用")]
