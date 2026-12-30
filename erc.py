"""CouponGuard ERC 检查（v0.5 原型）。

输入 BoardIR 风格 dict：components（位号/器件名/属性）、nets
（网络名/引脚/电压）、pins（引脚类型/所属网络）。当前 .eprj3 解析器
尚未提取 nets/pins，真实工程字段形态待验证——字段缺失时对应规则
报灰灯待确认并说明缺什么，绝不假绿。

I2C 地址表来自 Gemini 设计整理，待逐器件数据手册核对后定版：
SHT40 0x44（可选 0x45/0x46 依型号后缀）、BMP280 0x76/0x77（SDO）、
BH1750 0x23/0x5C（ADDR）、MAX17048 0x36 固定、DS3231 0x68 固定
（常见模块另带 EEPROM 0x57）。
"""
import math, re

# 器件名子串 -> (可选地址集合, 是否固定, 备注)
I2C_DEVICES = {
    "SHT40": ({0x44, 0x45, 0x46}, False, "地址依型号后缀，待数据手册核对"),
    "BMP280": ({0x76, 0x77}, False, "SDO 脚电平决定，待数据手册核对"),
    "BH1750": ({0x23, 0x5C}, False, "ADDR 脚电平决定，待数据手册核对"),
    "MAX17048": ({0x36}, True, "固定地址，待数据手册核对"),
    "DS3231": ({0x68, 0x57}, True, "0x68 固定，常见模块另带 EEPROM 0x57，待核对"),
}
_PULLUP_MIN, _PULLUP_MAX = 1000.0, 10000.0


def _finding(level, rule_id, item, detail, advice=""):
    return {"level": level, "rule_id": rule_id, "item": item,
            "detail": detail, "advice": advice,
            "coupon_impact": "unknown" if level == "unknown" else "none"}


def _components(ir):
    comps = ir.get("components") if isinstance(ir, dict) else None
    return [c for c in comps if isinstance(c, dict)] if isinstance(comps, list) else []


def _nets(ir):
    nets = ir.get("nets") if isinstance(ir, dict) else None
    if isinstance(nets, dict):
        return [{"name": k, **(v if isinstance(v, dict) else {})}
                for k, v in nets.items()]
    return [n for n in nets if isinstance(n, dict)] if isinstance(nets, list) else []


def _pins_of(net):
    pins = net.get("pins") if isinstance(net, dict) else None
    return [p for p in pins if isinstance(p, dict)] \
        if isinstance(pins, list) else []


def _comp_name(c):
    return str(c.get("designator") or c.get("name") or "未命名元件")


def _comp_part(c):
    attrs = c.get("attributes") if isinstance(c.get("attributes"), dict) else {}
    parts = [c.get("device_name"), c.get("part"), c.get("mpn"), c.get("name"),
             attrs.get("DeviceName"), attrs.get("Name"), attrs.get("MPN"),
             attrs.get("Value")]
    return " ".join(str(p) for p in parts if p).upper()


def _parse_addr(val):
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, int):
        return val if 0 <= val <= 0x7F else None
    if isinstance(val, float):
        return int(val) if math.isfinite(val) and val == int(val) \
            and 0 <= val <= 0x7F else None
    # 严格全串匹配：0x144 不得截成 0x14（v0.9 修）
    m = re.fullmatch(r"0[xX]([0-9a-fA-F]{1,2})", str(val).strip())
    if m:
        addr = int(m.group(1), 16)
        return addr if addr <= 0x7F else None
    return None


def _explicit_addr(c):
    attrs = c.get("attributes") if isinstance(c.get("attributes"), dict) else {}
    for key in ("i2c_address", "address"):
        if key in c:
            return _parse_addr(c[key])
    for k, v in attrs.items():
        if "address" in k.lower() or "地址" in k:
            return _parse_addr(v)
    return None


def _bus_of(c, nets):
    attrs = c.get("attributes") if isinstance(c.get("attributes"), dict) else {}
    for src in (c, attrs):
        for key in ("i2c_bus", "bus", "I2C Bus", "总线"):
            if src.get(key) not in (None, ""):
                return str(src[key])
    # 从网络推：该元件 SDA/SCL 引脚所在网络名拼成总线标识
    name = _comp_name(c)
    found = {}
    for net in nets:
        for pin in _pins_of(net):
            if not isinstance(pin, dict):
                continue
            if str(pin.get("component") or pin.get("designator")) != name:
                continue
            pname = str(pin.get("pin") or pin.get("name") or "").upper()
            if "SDA" in pname:
                found["sda"] = str(net.get("name"))
            if "SCL" in pname:
                found["scl"] = str(net.get("name"))
    if found:
        return f"{found.get('sda', '?')}/{found.get('scl', '?')}"
    return None


def _has_explicit_addr(c):
    attrs = c.get("attributes") if isinstance(c.get("attributes"), dict) else {}
    if any(k in c for k in ("i2c_address", "address")):
        return True
    return any("address" in k.lower() or "地址" in k for k in attrs)


def _i2c_entries(ir):
    """[(位号, 器件, 地址集合, 是否已确认, 总线或 None)]"""
    nets = _nets(ir)
    entries = []
    for c in _components(ir):
        part = _comp_part(c)
        explicit = _explicit_addr(c)
        matched = False
        for dev, (addrs, fixed, _note) in I2C_DEVICES.items():
            if dev in part:
                matched = True
                if explicit is not None:
                    entries.append((_comp_name(c), dev, {explicit}, True,
                                    _bus_of(c, nets)))
                else:
                    entries.append((_comp_name(c), dev, set(addrs), fixed,
                                    _bus_of(c, nets)))
                break
        if not matched and explicit is not None:
            # 地址表外器件但标了地址：照样参与冲突检查，不假绿
            entries.append((_comp_name(c), "未知I2C器件", {explicit}, True,
                            _bus_of(c, nets)))
    return entries


def check_i2c_address(ir):
    rid, item = "ERC-I2C-001", "I2C 地址冲突"
    if not _components(ir):
        return [_finding("unknown", rid, item,
                         "无 components 数据，无法确认 I2C 器件与地址",
                         "补齐 BoardIR components（真实工程字段待提取）后复检")]
    bad_addr = [c for c in _components(ir)
                if _has_explicit_addr(c) and _explicit_addr(c) is None]
    if bad_addr:
        return [_finding("unknown", rid, item,
                         f"{len(bad_addr)} 个元件标了 I2C 地址但无法解析"
                         "（须 0x00-0x7F），地址冲突待确认",
                         "核对地址写法后复检")]
    entries = _i2c_entries(ir)
    if len(entries) > 2000:
        return [_finding("unknown", rid, item,
                         f"I2C 器件 {len(entries)} 个超过检查上限，待确认",
                         "分总线拆分后复检")]
    if not entries:
        return [_finding("green", rid, item,
                         "元件清单中未检出已知 I2C 器件（地址表待数据手册核对）")]
    out, problems = [], False
    for i in range(len(entries)):
        for j in range(i + 1, len(entries)):
            a, b = entries[i], entries[j]
            overlap = a[2] & b[2]
            if not overlap:
                continue
            addrs = "/".join(f"0x{x:02X}" for x in sorted(overlap))
            if a[4] is not None and b[4] is not None and a[4] != b[4]:
                continue  # 跨总线不冲突
            problems = True
            if a[4] is None or b[4] is None:
                out.append(_finding(
                    "unknown", rid, item,
                    f"{a[0]}({a[1]}) 与 {b[0]}({b[1]}) 可能同址 {addrs}，"
                    "但总线归属未知（缺 nets/总线字段），无法确认是否同总线",
                    "补齐 nets 或总线标注后复检"))
            elif a[3] and b[3]:
                out.append(_finding(
                    "red", rid, item,
                    f"同总线 {a[4]} 上 {a[0]}({a[1]}) 与 {b[0]}({b[1]}) "
                    f"地址冲突 {addrs}",
                    "改可选地址脚电平、换总线或加 I2C 多路复用器"))
            else:
                out.append(_finding(
                    "unknown", rid, item,
                    f"同总线 {a[4]} 上 {a[0]}({a[1]}) 与 {b[0]}({b[1]}) "
                    f"可能同址 {addrs}，可选地址未确认（地址脚电平/型号后缀未知）",
                    "确认地址脚接法或型号后缀，必要时改址"))
    if not problems:
        desc = "、".join(f"{e[0]}({e[1]}"
                          + (f"@{e[4]}" if e[4] else "") + ")"
                          for e in entries)
        out.append(_finding("green", rid, item,
                            f"已知 I2C 器件无同总线地址冲突：{desc}"
                            "（地址表待数据手册核对）"))
    return out


def _parse_ohms(val):
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val) if math.isfinite(val) and val > 0 else None
    s = str(val).strip().lower().replace("ω", "").replace("ohm", "")
    # 4k7 写法必须先匹配，否则会被通用式截成 4k=4000（v0.9 修）
    m2 = re.fullmatch(r"(\d+)([km])(\d+)", s)
    if m2:
        mult = 1e3 if m2.group(2) == "k" else 1e6
        return (int(m2.group(1))
                + int(m2.group(3)) / 10 ** len(m2.group(3))) * mult
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([km]?)", s)
    if not m:
        return None
    mult = {"": 1, "k": 1e3, "m": 1e6}[m.group(2)]
    val_ohms = float(m.group(1)) * mult
    return val_ohms if val_ohms > 0 else None


def _is_power_net(net):
    name = str(net.get("name") or "").upper()
    if str(net.get("kind") or "").lower() in ("power", "电源"):
        return True
    if isinstance(net.get("voltage_v"), (int, float)) and net["voltage_v"] > 0:
        return True
    return bool(re.search(r"(VCC|VDD|VBUS|VBAT|VSYS|\+?\d+V\d*|3V3|5V|1V8)",
                          name)) and "GND" not in name


def _resistor_value(c):
    attrs = c.get("attributes") if isinstance(c.get("attributes"), dict) else {}
    for src in (c, attrs):
        for key in ("resistance_ohms", "value", "Value", "阻值"):
            if key in src:
                v = _parse_ohms(src[key])
                if v is not None:
                    return v
    return None


def check_i2c_pullup(ir):
    rid, item = "ERC-I2C-002", "I2C 上拉电阻"
    nets = _nets(ir)
    if not nets:
        return [_finding("unknown", rid, item,
                         "无 nets 数据，无法确认 SDA/SCL 上拉（真实工程网络字段待提取）",
                         "补齐 BoardIR nets 后复检")]
    signal_nets = [n for n in nets
                    if re.search(r"SDA|SCL", str(n.get("name") or "").upper())]
    if not signal_nets:
        if _i2c_entries(ir):
            return [_finding("unknown", rid, item,
                             "有 I2C 器件但 nets 中未找到 SDA/SCL 网络，上拉待确认",
                             "核对网络命名或补齐 nets 后复检")]
        return [_finding("green", rid, item, "无 I2C 总线网络，上拉检查不适用")]
    # 元件 -> 所连网络名集合
    comp_nets = {}
    for net in nets:
        for pin in _pins_of(net):
            if isinstance(pin, dict):
                comp_nets.setdefault(
                    str(pin.get("component") or pin.get("designator")),
                    set()).add(str(net.get("name")))
    for pin in _all_pins(ir):  # v0.58：顶层 pins 同样算连接事实
        net = _pin_net(pin)
        if net:
            comp_nets.setdefault(
                str(pin.get("component") or pin.get("designator")),
                set()).add(net)
    power_names = {str(n.get("name")) for n in nets if _is_power_net(n)}
    resistors = [c for c in _components(ir)
                 if re.match(r"R\d", _comp_name(c).upper())
                 or "RES" in _comp_part(c)]
    # I2C 器件供电轨（拉错轨判定用；无引脚数据则为空，不判定）
    i2c_names = {e[0] for e in _i2c_entries(ir)}
    device_rails = set()
    for comp in i2c_names:
        device_rails |= comp_nets.get(comp, set()) & power_names
    out = []
    for net in signal_nets:
        name = str(net.get("name"))
        direct = _parse_ohms(net.get("pullup_ohms"))
        values = [direct] if direct is not None else []
        pullup_rails = set()
        unknown_val = False
        for r in resistors:
            linked = comp_nets.get(_comp_name(r), set())
            if name in linked and linked & power_names:
                pullup_rails |= linked & power_names
                v = _resistor_value(r)
                if v is None:
                    unknown_val = True
                else:
                    values.append(v)
        if values:
            # v0.58：多颗上拉并联按等效阻值判定并提示
            v = 1.0 / sum(1.0 / x for x in values)
            parallel = (f"（{len(values)} 颗并联 "
                        + "/".join(f"{x:g}" for x in values)
                        + f"Ω，等效 {v:.0f}Ω）") if len(values) > 1 else ""
            if _PULLUP_MIN <= v <= _PULLUP_MAX:
                out.append(_finding("green", rid, f"{item} · {name}",
                                    f"上拉等效 {v:.0f}Ω{parallel} 在 "
                                    "1k-10k 常用范围内"))
            else:
                out.append(_finding("yellow", rid, f"{item} · {name}",
                                    f"上拉等效 {v:.0f}Ω{parallel} 不在 "
                                    "1k-10k 常用范围内，"
                                    "上升时间/灌电流需复核",
                                    "按总线电容与速率选 1k-10k（常用 4.7k）；"
                                    "多模块各带上拉时注意并联等效变小"))
            if device_rails and pullup_rails \
                    and not (pullup_rails & device_rails):
                out.append(_finding(
                    "yellow", rid, f"{item} · {name}",
                    f"{name} 上拉到 {'/'.join(sorted(pullup_rails))}，"
                    f"与 I2C 器件供电轨 {'/'.join(sorted(device_rails))} "
                    "不同，可能拉错电源轨/电平不兼容",
                    "确认上拉轨与器件供电/逻辑电平一致，跨轨需电平转换"))
        elif unknown_val:
            out.append(_finding("unknown", rid, f"{item} · {name}",
                                "检出上拉电阻但阻值未知，无法确认是否合适",
                                "补齐电阻阻值后复检"))
        elif isinstance(ir, dict) and ir.get("pins_complete") is False:
            # nets 已提取但 pins 未提取：分不清真没上拉还是没提取到
            out.append(_finding("unknown", rid, f"{item} · {name}",
                                f"{name} 未检出上拉，但引脚连接未提取完整，"
                                "上拉待确认",
                                "补齐 pins 提取后复检"))
        else:
            out.append(_finding("red", rid, f"{item} · {name}",
                                f"{name} 未检出接电源网的上拉电阻，"
                                "开漏总线无法拉高",
                                "SDA/SCL 各加 4.7k 上拉到逻辑电源（1k-10k 按速率选）"))
    return out


_GND_RE = re.compile(r"(^|_)(A|D|P)?GND($|_)|^0V$|GROUND", re.I)
_VOLT_RE = re.compile(r"(\d+)V(\d*)")


def _net_voltage(net):
    v = net.get("voltage_v")
    if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
        return float(v)
    m = _VOLT_RE.search(str(net.get("name") or "").upper())
    if m:
        return int(m.group(1)) + (int(m.group(2)) / 10 if m.group(2) else 0)
    return None


def check_power_short(ir):
    rid, item = "ERC-PWR-001", "电源短路"
    nets = _nets(ir)
    if not nets:
        return [_finding("unknown", rid, item,
                         "无 nets 数据，无法确认电源网与 GND 是否短路"
                         "（真实工程网络字段待提取）",
                         "补齐 BoardIR nets 后复检")]
    out = []
    for net in nets:
        name = str(net.get("name") or "")
        aliases = [str(a) for a in net["aliases"]] \
            if isinstance(net.get("aliases"), list) else []
        merged = [str(a) for a in net["connected_nets"]] \
            if isinstance(net.get("connected_nets"), list) else []
        names = [name] + aliases + merged
        has_gnd = any(_GND_RE.search(n) for n in names) \
            or str(net.get("kind") or "").lower() in ("ground", "gnd", "地")
        volts = {v for v in [_net_voltage(net)] if v is not None and v > 0}
        for n in names[1:]:
            m = _VOLT_RE.search(n.upper())
            if m:
                volts.add(int(m.group(1))
                          + (int(m.group(2)) / 10 if m.group(2) else 0))
        pin_volts = set()
        for pin in _pins_of(net):
            if isinstance(pin, dict) \
                    and str(pin.get("pin_type") or pin.get("type") or "").lower() \
                    in ("power_out", "power-output"):
                pv = pin.get("voltage_v")
                if isinstance(pv, (int, float)) and not isinstance(pv, bool) \
                        and math.isfinite(pv):
                    pin_volts.add(float(pv))
        if has_gnd and (volts or _is_power_net(net)):
            out.append(_finding("red", rid, item,
                                f"网络 {name} 同时含 GND 与电源"
                                f"（{', '.join(names)}），电源对地短路",
                                "断开电源网与 GND 的错误连接"))
        elif len(volts) > 1:
            out.append(_finding("red", rid, item,
                                f"网络 {name} 直连多个电压域 "
                                f"{sorted(volts)}V，不同电源轨短路",
                                "不同电压域之间加稳压/隔离，禁止直连"))
        elif len(pin_volts) > 1:
            out.append(_finding("red", rid, item,
                                f"网络 {name} 上多个电源输出引脚电压不一致 "
                                f"{sorted(pin_volts)}V，输出互顶",
                                "只保留一个电源输出，或加均流/隔离"))
    if not out and isinstance(ir, dict) \
            and ir.get("nets_complete") is False:
        out.append(_finding("unknown", rid, item,
                            f"已提取 {len(nets)} 个网络未检出短路，"
                            "但网络提取不完整，结论待确认",
                            "补齐 nets/pins 提取后复检"))
    elif not out:
        out.append(_finding("green", rid, item,
                            f"{len(nets)} 个网络未检出电源-GND 或跨电压域直连"))
    return out


def _all_pins(ir):
    pins = ir.get("pins") if isinstance(ir, dict) else None
    out = [p for p in pins if isinstance(p, dict)] if isinstance(pins, list) else []
    if out:
        return out
    for net in _nets(ir):
        for pin in _pins_of(net):
            if isinstance(pin, dict):
                out.append({**pin, "net": pin.get("net") or net.get("name")})
    return out


def check_floating_pins(ir):
    rid, item = "ERC-PIN-001", "悬空引脚"
    pins = _all_pins(ir)
    if not pins:
        return [_finding("unknown", rid, item,
                         "无 pins 数据，无法确认引脚悬空"
                         "（真实工程引脚字段待提取）",
                         "补齐 BoardIR pins 后复检")]
    out, checked = [], 0
    for pin in pins:
        ptype = str(pin.get("pin_type") or pin.get("type") or "").lower()
        net = pin.get("net")
        connected = bool(net) and str(net).upper() not in ("NC", "N/C", "无连接")
        label = (f"{pin.get('component') or pin.get('designator') or '?'}."
                 f"{pin.get('pin') or pin.get('name') or '?'}")
        if connected:
            checked += 1
            continue
        if pin.get("nc") is True or str(net or "").upper() in ("NC", "N/C"):
            continue  # 明确标注 NC 的不算悬空问题
        if ptype in ("power_in", "power-input", "input", "in", "power"):
            out.append(_finding("red", rid, item,
                                f"{label}（{ptype}）悬空未连接",
                                "电源/输入引脚必须接确定电平"))
        elif ptype in ("nc", "passive", "output", "bidirectional", "io", ""):
            out.append(_finding("yellow", rid, item,
                                f"{label}（{ptype or '类型未知'}）悬空，"
                                "确认是否应标 NC",
                                "不用引脚显式标 NC，功能脚补连接"))
        else:
            out.append(_finding("yellow", rid, item,
                                f"{label}（{ptype}）悬空，确认是否应标 NC",
                                "不用引脚显式标 NC，功能脚补连接"))
    if not out and isinstance(ir, dict) \
            and ir.get("pins_complete") is False:
        # 已提取引脚全连接，但 pins 完整性未确认（dot v0.45
        # PAD_NET 提取后仍灰）：不得假绿。
        out.append(_finding("unknown", rid, item,
                            f"已提取 {len(pins)} 个引脚均已连接或"
                            "明确标 NC，但引脚提取完整性未确认",
                            "待 dot 复跑确认 PAD_NET 覆盖后复检"))
    elif not out:
        out.append(_finding("green", rid, item,
                            f"{len(pins)} 个引脚均已连接或明确标 NC"))
    return out


# ---- v0.56 小红书真实求助第一梯队：继电器续流 + 控制脚悬空 ----
# 器件 profile（引脚功能/内部二极管接法）未经数据手册逐项核对：
# 判定只用网表连接事实，profile 依赖项一律黄/灰，不假红不假绿。

_RELAY_STRONG = ("RELAY", "继电器", "COIL", "线圈")
_DIODE_WORDS = ("DIODE", "二极管", "TVS", "1N4148", "1N400", "SS14",
                "SS34", "BAV99", "BAT54")
_ULN_WORDS = ("ULN2003", "ULN2803")
_CTRL_4017_PINS = ("INH", "INHIBIT", "RESET", "RST")
_CTRL_COUNTER_PART = re.compile(
    r"74[A-Z]*(161|163|191|193|393|138|139|154|595|164|90|92|93)"
    r"|COUNTER|DECODER|计数|译码")
_CTRL_COUNTER_PINS = ("EN", "ENABLE", "CE", "CLR", "CLEAR", "MR",
                      "LOAD", "PL", "PE", "RESET", "RST", "INH")


def _comp_text(c):
    attrs = c.get("attributes") if isinstance(c.get("attributes"), dict) else {}
    parts = [c.get("designator"), c.get("device_name"), c.get("part"),
             c.get("mpn"), c.get("name"), c.get("footprint"),
             c.get("package")]
    parts += list(attrs.values())
    return " ".join(str(x) for x in parts if x).upper()


def _pins_by_comp(ir):
    out = {}
    for pin in _all_pins(ir):
        comp = str(pin.get("component") or pin.get("designator") or "")
        if comp:
            out.setdefault(comp, []).append(pin)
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


def _parts_known(comps):
    return any(_comp_part(c) for c in comps)


def _is_diode(c):
    if any(w in _comp_text(c) for w in _DIODE_WORDS):
        return True
    return bool(re.match(r"D\d", _comp_name(c).upper()))


def _diode_nets(c, pins_by_comp):
    nets = {}
    for pin in pins_by_comp.get(_comp_name(c), []):
        net = _pin_net(pin)
        if net:
            nets[_pin_name(pin)] = net
    return nets


def _uln_com_status(ir, pins_by_comp):
    """[(位号, COM网络或None, 是否找到COM脚)]，无 ULN 返回 []。"""
    out = []
    for c in _components(ir):
        if any(w in _comp_text(c) for w in _ULN_WORDS):
            com_net, found = None, False
            for pin in pins_by_comp.get(_comp_name(c), []):
                if _pin_name(pin) in ("COM", "COMMON", "VCC_COM"):
                    found, com_net = True, _pin_net(pin)
            out.append((_comp_name(c), com_net, found))
    return out


def check_relay_flyback(ir):
    rid, item = "ERC-RELAY-001", "继电器/线圈续流"
    comps = _components(ir)
    if not comps:
        return [_finding("unknown", rid, item,
                         "无 components 数据，无法确认是否有继电器/线圈器件",
                         "补齐 BoardIR components 后复检")]
    strong = [c for c in comps
              if any(w in _comp_text(c) for w in _RELAY_STRONG)]
    weak = [c for c in comps if c not in strong
            and re.match(r"(K|RL)\d", _comp_name(c).upper())]
    if not strong and not weak:
        if _parts_known(comps):
            return [_finding("green", rid, item,
                             "元件清单未检出继电器/线圈器件"
                             "（关键词识别，封装/属性缺失时可能漏检）")]
        return [_finding("unknown", rid, item,
                         "元件缺器件名/属性，无法识别是否有继电器/线圈",
                         "补齐器件名/封装属性后复检")]
    pins_by_comp = _pins_by_comp(ir)
    diodes = [c for c in comps if _is_diode(c)]
    uln_ok_nets = {net for _n, net, found in _uln_com_status(ir, pins_by_comp)
                   if found and net and _is_power_net({"name": net})}
    out = []
    for c in weak:
        out.append(_finding(
            "unknown", rid, f"{item} · {_comp_name(c)}",
            f"{_comp_name(c)} 位号像继电器（K/RL）但器件名/属性未确认，"
            "续流待确认", "确认器件类型；是继电器则线圈两端并续流二极管"))
    for c in strong:
        name = _comp_name(c)
        pins = pins_by_comp.get(name, [])
        coil_nets = []
        for pin in pins:
            pname = _pin_name(pin)
            if "COIL" in pname or "线圈" in pname:
                net = _pin_net(pin)
                if net and net not in coil_nets:
                    coil_nets.append(net)
        if len(coil_nets) != 2:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                f"{name} 已识别为继电器/线圈，但线圈两端网络无法确认"
                f"（检出 {len(coil_nets)} 个线圈网，引脚命名/提取不完整）",
                "补齐引脚名（COIL）与网表后复检"))
            continue
        coil_set = set(coil_nets)
        power_side = [n for n in coil_nets if _is_power_net({"name": n})]
        found = None
        for d in diodes:
            dn = _diode_nets(d, pins_by_comp)
            if set(dn.values()) == coil_set and len(dn) >= 2:
                found = (d, dn)
                break
        if found:
            d, dn = found
            cathode = next((net for pn, net in dn.items()
                            if pn in ("K", "CATHODE", "阴极")), None)
            anode = next((net for pn, net in dn.items()
                          if pn in ("A", "ANODE", "阳极")), None)
            if cathode and anode and power_side:
                if cathode in power_side:
                    out.append(_finding(
                        "green", rid, f"{item} · {name}",
                        f"{name} 线圈两端并有续流器件 {_comp_name(d)}，"
                        "阴极接电源侧、方向正确"))
                else:
                    out.append(_finding(
                        "red", rid, f"{item} · {name}",
                        f"{name} 续流器件 {_comp_name(d)} 方向接反："
                        "阴极未接线圈电源侧，线圈会被二极管短路/无法续流",
                        "交换二极管方向，阴极接线圈电源端"))
            else:
                out.append(_finding(
                    "yellow", rid, f"{item} · {name}",
                    f"{name} 线圈两端并有二极管/TVS {_comp_name(d)}，"
                    "但极性方向无法从引脚名确认",
                    "人工确认阴极接线圈电源端、阳极接开关端"))
            continue
        if power_side and power_side[0] in uln_ok_nets:
            out.append(_finding(
                "green", rid, f"{item} · {name}",
                f"{name} 线圈电源网 {power_side[0]} 与 ULN COM 同网，"
                "内部续流二极管路径成立（profile 待数据手册核对）"))
            continue
        if isinstance(ir, dict) and ir.get("pins_complete") is False:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                f"{name} 线圈两端未检出续流二极管，但引脚提取不完整，"
                "待确认", "补齐 pins 提取后复检；确认无续流须加二极管"))
        else:
            out.append(_finding(
                "red", rid, f"{item} · {name}",
                f"{name} 线圈两端（{'/'.join(coil_nets)}）无续流二极管并联，"
                "关断反电动势会打穿驱动管/触点拉弧",
                "线圈两端并二极管（阴极接电源端），或用 ULN 且 COM 接线圈电源"))
    return out


def check_uln_com(ir):
    rid, item = "ERC-RELAY-002", "ULN2003/2803 COM 脚"
    comps = _components(ir)
    if not comps:
        return [_finding("unknown", rid, item,
                         "无 components 数据，无法确认是否有 ULN 驱动",
                         "补齐 BoardIR components 后复检")]
    pins_by_comp = _pins_by_comp(ir)
    status = _uln_com_status(ir, pins_by_comp)
    if not status:
        if _parts_known(comps):
            return [_finding("green", rid, item,
                             "元件清单未检出 ULN2003/ULN2803，COM 检查不适用")]
        return [_finding("unknown", rid, item,
                         "元件缺器件名/属性，无法识别是否有 ULN 驱动",
                         "补齐器件名后复检")]
    incomplete = isinstance(ir, dict) and ir.get("pins_complete") is False
    out = []
    for name, net, found in status:
        if not found:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                f"{name} 为 ULN 驱动但引脚数据中未找到 COM 脚，"
                "接法无法确认", "补齐引脚名/网表后复检"))
        elif net is None:
            out.append(_finding(
                "yellow" if incomplete else "red", rid, f"{item} · {name}",
                f"{name} COM 脚悬空未接，内部续流二极管无效，"
                "线圈反电动势无泄放路径"
                + ("（引脚提取不完整，待确认）" if incomplete else ""),
                "COM 接线圈电源网（与线圈供电同网）"))
        elif _GND_RE.search(net):
            out.append(_finding(
                "yellow" if incomplete else "red", rid, f"{item} · {name}",
                f"{name} COM 脚接了 {net}（地），内部续流二极管无效/反偏错误",
                "COM 改接线圈电源网，不要接地"))
        elif _is_power_net({"name": net}):
            out.append(_finding(
                "green", rid, f"{item} · {name}",
                f"{name} COM 接电源网 {net}，内部续流路径成立"
                "（须与线圈电源同网，profile 待数据手册核对）"))
        else:
            out.append(_finding(
                "yellow", rid, f"{item} · {name}",
                f"{name} COM 接网络 {net}，无法确认是否为线圈电源网",
                "确认 COM 与线圈供电同网"))
    return out


def check_control_pins(ir):
    rid, item = "ERC-CTRL-001", "控制脚悬空"
    comps = _components(ir)
    if not comps:
        return [_finding("unknown", rid, item,
                         "无 components 数据，无法确认控制脚连接",
                         "补齐 BoardIR components/pins 后复检")]
    pins_by_comp = _pins_by_comp(ir)
    out, candidates = [], 0
    for c in comps:
        name, text = _comp_name(c), _comp_text(c)
        pins = pins_by_comp.get(name, [])
        pin_names = {_pin_name(p) for p in pins}
        watch = None
        if "4017" in text:
            watch = _CTRL_4017_PINS
        elif _CTRL_COUNTER_PART.search(text):
            watch = _CTRL_COUNTER_PINS
        elif "SWD" in text or {"SWDIO", "SWCLK"} & pin_names:
            watch = ("NRST", "VDDA")
        elif {"NRST", "VDDA"} & pin_names:
            watch = ("NRST", "VDDA")
        if watch is None:
            continue
        candidates += 1
        if not pins:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                f"{name} 属控制脚关注器件，但无引脚数据，"
                f"{'/'.join(watch)} 连接待确认",
                "补齐 pins 后复检"))
            continue
        seen = set()
        for pin in pins:
            pname = _pin_name(pin)
            if pname not in watch or pname in seen:
                continue
            seen.add(pname)
            if _pin_net(pin) is None:
                out.append(_finding(
                    "yellow", rid, f"{item} · {name}.{pname}",
                    f"{name} {pname} 脚悬空/标 NC 未连接，"
                    "使能/清零/复位电平不确定可能误动作"
                    "（器件 profile 待数据手册核对，不假红）",
                    "按数据手册接确定电平（上拉/下拉/RC），不用也别悬空"))
        if watch == ("NRST", "VDDA") and not ({"NRST", "VDDA"} & seen):
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                f"{name} 为 SWD 接口但引脚数据无 NRST/VDDA，"
                "无法确认是否引出/连接", "补齐引脚名后复检"))
        elif not seen:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                f"{name} 引脚数据未检出 {'/'.join(watch)} 脚名，"
                "控制脚连接待确认", "补齐引脚名（功能名）后复检"))
    if not candidates:
        if _parts_known(comps):
            return [_finding("green", rid, item,
                             "未检出 4017/计数译码/SWD 等控制脚关注器件"
                             "（关键词识别）")]
        return [_finding("unknown", rid, item,
                         "元件缺器件名/属性，无法识别控制脚关注器件",
                         "补齐器件名/pins 后复检")]
    if not out:
        if isinstance(ir, dict) and ir.get("pins_complete") is False:
            out.append(_finding(
                "unknown", rid, item,
                f"{candidates} 个关注器件已提取控制脚均已连接，"
                "但引脚提取不完整，结论待确认",
                "补齐 pins 提取后复检"))
        else:
            out.append(_finding(
                "green", rid, item,
                f"{candidates} 个关注器件的控制脚均已连接"
                "（profile 待数据手册核对）"))
    return out



# ---- v0.57 小红书队列 P0-1 ESP32 绑带 + P0-4 电源网误入等长类 ----
# ESP32 各变体绑带脚启动电平 profile 未经数据手册逐项核对：
# 绑带脚只黄/灰提示需核对启动电平，不假红；EN/CC/去耦只判
# 网表连接形态，时序/容值/距离未核对处如实标注。

_ESP32_WORDS = ("ESP32",)
_STRAPPING_GPIOS = (0, 2, 8, 9, 12, 15)
_TYPEC_WORDS = ("TYPE-C", "TYPEC", "USB-C", "USBC")
_GPIO_RE = re.compile(r"^(?:GPIO|IO)(\d+)$")


def _esp32_comps(ir):
    return [c for c in _components(ir)
            if any(w in _comp_text(c) for w in _ESP32_WORDS)]


def _no_esp32(ir, rid, item, what):
    comps = _components(ir)
    if not comps:
        return [_finding("unknown", rid, item,
                         f"无 components 数据，无法确认是否有 {what}",
                         "补齐 BoardIR components 后复检")]
    if _parts_known(comps):
        return [_finding("green", rid, item,
                         f"元件清单未检出 {what}，本检查不适用"
                         "（关键词识别，属性缺失时可能漏检）")]
    return [_finding("unknown", rid, item,
                     f"元件缺器件名/属性，无法识别是否有 {what}",
                     "补齐器件名/封装属性后复检")]


def _net_members(ir):
    """网络名 -> [(位号, 脚名)]，来自 pins 与 nets.pins。"""
    out = {}
    for pin in _all_pins(ir):
        net = _pin_net(pin)
        if net:
            out.setdefault(net, []).append(
                (str(pin.get("component") or pin.get("designator") or "?"),
                 _pin_name(pin)))
    return out


def _resistors_on_net(ir, net, members):
    """连到该网络的电阻元件列表。"""
    by_name = {_comp_name(c): c for c in _components(ir)}
    out = []
    for comp, _pn in members.get(net, []):
        c = by_name.get(comp)
        if c is not None and (re.match(r"R\d", comp.upper())
                              or "RES" in _comp_part(c)):
            out.append(c)
    return out


def check_esp32_strapping(ir):
    rid, item = "ERC-ESP32-001", "ESP32 绑带脚"
    esps = _esp32_comps(ir)
    if not esps:
        return _no_esp32(ir, rid, item, "ESP32 系列器件")
    pins_by_comp = _pins_by_comp(ir)
    members = _net_members(ir)
    out = []
    for c in esps:
        name = _comp_name(c)
        pins = pins_by_comp.get(name, [])
        if not pins:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                f"{name} 已识别为 ESP32 系列，但无引脚数据，"
                "绑带脚连接待确认", "补齐 pins（GPIO 功能名）后复检"))
            continue
        strap = []
        for pin in pins:
            m = _GPIO_RE.match(_pin_name(pin))
            if m and int(m.group(1)) in _STRAPPING_GPIOS:
                strap.append((int(m.group(1)), _pin_net(pin)))
        if not strap:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                f"{name} 引脚数据未检出 GPIO0/2/8/9 等绑带脚名"
                "（引脚名可能是纯数字），绑带连接待确认",
                "补齐引脚功能名后复检"))
            continue
        for gpio, net in sorted(set(strap)):
            label = f"{item} · {name}.GPIO{gpio}"
            if net is None:
                out.append(_finding(
                    "yellow", rid, label,
                    f"{name} GPIO{gpio} 为绑带脚候选（profile 待数据手册"
                    "核对）且悬空/标 NC，启动电平靠内部上下拉，"
                    "需核对该变体启动模式要求",
                    "按数据手册确认悬空电平是否满足启动模式，"
                    "必要时加上下拉电阻"))
                continue
            others = [(comp, pn) for comp, pn in members.get(net, [])
                      if comp != name]
            if _GND_RE.search(net) or _is_power_net({"name": net}):
                out.append(_finding(
                    "yellow", rid, label,
                    f"{name} GPIO{gpio} 绑带脚候选直连 {net} 强拉电平，"
                    "需核对启动电平（profile 待数据手册核对，不假红）",
                    "确认该电平与期望启动模式一致"))
            elif others:
                desc = "、".join(f"{comp}.{pn}" for comp, pn in others[:4])
                out.append(_finding(
                    "yellow", rid, label,
                    f"{name} GPIO{gpio} 绑带脚候选被外设驱动/上下拉"
                    f"（网络 {net} 连 {desc}），上电瞬间外设电平"
                    "可能改启动模式，需核对启动电平",
                    "确认上电时序下该脚电平，或改用非绑带脚接外设"))
            else:
                out.append(_finding(
                    "yellow", rid, label,
                    f"{name} GPIO{gpio} 绑带脚候选连网络 {net}，"
                    "未检出外设驱动，但启动电平 profile 未核对，"
                    "只提示不假绿",
                    "按数据手册核对该变体绑带电平后确认"))
    return out


def check_esp32_en_boot(ir):
    rid, item = "ERC-ESP32-002", "ESP32 EN/BOOT"
    esps = _esp32_comps(ir)
    if not esps:
        return _no_esp32(ir, rid, item, "ESP32 系列器件")
    pins_by_comp = _pins_by_comp(ir)
    members = _net_members(ir)
    incomplete = isinstance(ir, dict) and ir.get("pins_complete") is False
    out = []
    for c in esps:
        name = _comp_name(c)
        pins = pins_by_comp.get(name, [])
        if not pins:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                f"{name} 无引脚数据，EN/BOOT 连接待确认",
                "补齐 pins 后复检"))
            continue
        by_name = {}
        for pin in pins:
            by_name.setdefault(_pin_name(pin), _pin_net(pin))
        en = next((by_name[k] for k in ("EN", "CHIP_EN", "CHIP_PU", "RST_EN")
                   if k in by_name), "missing")
        if en == "missing":
            out.append(_finding(
                "unknown", rid, f"{item} · {name}.EN",
                f"{name} 引脚数据未检出 EN 脚名，复位/使能连接待确认",
                "补齐引脚功能名后复检"))
        elif en is None:
            out.append(_finding(
                "yellow", rid, f"{item} · {name}.EN",
                f"{name} EN 脚悬空/标 NC 无上拉，芯片可能不启动或"
                "随机复位（profile 待数据手册核对，不假红）",
                "EN 加上拉到 3V3（常配 RC 延时），按数据手册确认"))
        elif _GND_RE.search(en):
            out.append(_finding(
                "yellow" if incomplete else "red", rid,
                f"{item} · {name}.EN",
                f"{name} EN 脚直连 {en}（地），芯片被持续复位无法运行",
                "EN 改上拉到 3V3"))
        else:
            pullup = _is_power_net({"name": en}) or any(
                _is_power_net({"name": n})
                for r in _resistors_on_net(ir, en, members)
                for n in [_pin_net(p) for p in
                          pins_by_comp.get(_comp_name(r), [])] if n)
            if pullup:
                out.append(_finding(
                    "green", rid, f"{item} · {name}.EN",
                    f"{name} EN 经网络 {en} 有上拉路径"
                    "（RC 时序/profile 待数据手册核对）"))
            else:
                out.append(_finding(
                    "yellow", rid, f"{item} · {name}.EN",
                    f"{name} EN 连网络 {en}，未检出到电源网的上拉路径，"
                    "需核对", "确认 EN 上拉与复位时序"))
        boot = next((by_name[k] for k in ("BOOT", "GPIO0", "IO0")
                     if k in by_name), "missing")
        if boot == "missing":
            out.append(_finding(
                "unknown", rid, f"{item} · {name}.BOOT",
                f"{name} 引脚数据未检出 BOOT/GPIO0，下载模式脚待确认",
                "补齐引脚功能名后复检"))
        elif boot is None:
            out.append(_finding(
                "yellow", rid, f"{item} · {name}.BOOT",
                f"{name} BOOT/GPIO0 悬空，下载/运行模式靠内部电平，"
                "需核对（profile 待数据手册核对）",
                "确认悬空启动模式，必要时加上拉并引出按键"))
    return out


def check_typec_cc(ir):
    rid, item = "ERC-ESP32-003", "Type-C CC 下拉"
    comps = _components(ir)
    typecs = [c for c in comps
              if any(w in _comp_text(c) for w in _TYPEC_WORDS)]
    if not typecs:
        return _no_esp32(ir, rid, item, "Type-C 连接器")
    pins_by_comp = _pins_by_comp(ir)
    members = _net_members(ir)
    incomplete = isinstance(ir, dict) and ir.get("pins_complete") is False
    out = []
    for c in typecs:
        name = _comp_name(c)
        pins = pins_by_comp.get(name, [])
        cc = {}
        for pin in pins:
            if _pin_name(pin) in ("CC1", "CC2"):
                cc[_pin_name(pin)] = _pin_net(pin)
        if not cc:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                f"{name} 已识别为 Type-C，但引脚数据未检出 CC1/CC2，"
                "下拉待确认", "补齐引脚功能名后复检"))
            continue
        for cc_name in sorted(cc):
            net = cc[cc_name]
            label = f"{item} · {name}.{cc_name}"
            if net is None:
                out.append(_finding(
                    "yellow" if incomplete else "red", rid, label,
                    f"{name} {cc_name} 悬空无下拉，Type-C 供电端"
                    "无法识别设备、可能不给电",
                    f"{cc_name} 各加 5.1k 下拉到 GND（CC1/CC2 独立）"))
                continue
            found, unknown_val = [], False
            for r in _resistors_on_net(ir, net, members):
                rnets = [_pin_net(p) for p in
                         pins_by_comp.get(_comp_name(r), [])]
                if any(n and _GND_RE.search(n) for n in rnets):
                    v = _resistor_value(r)
                    if v is None:
                        unknown_val = True
                    else:
                        found.append(v)
            if found:
                v = found[0]
                if 4000 <= v <= 6500:
                    out.append(_finding(
                        "green", rid, label,
                        f"{name} {cc_name} 有 {v:g}Ω 下拉到 GND，"
                        "接近 5.1k 标称（容差待核对）"))
                else:
                    out.append(_finding(
                        "yellow", rid, label,
                        f"{name} {cc_name} 下拉 {v:g}Ω 偏离 5.1k 标称，"
                        "供电识别可能异常", "改 5.1k 下拉到 GND"))
            elif unknown_val:
                out.append(_finding(
                    "unknown", rid, label,
                    f"{name} {cc_name} 检出下拉电阻但阻值未知，"
                    "无法确认是否为 5.1k", "补齐电阻阻值后复检"))
            elif incomplete:
                out.append(_finding(
                    "unknown", rid, label,
                    f"{name} {cc_name} 未检出下拉电阻，但引脚提取"
                    "不完整，待确认", "补齐 pins 提取后复检"))
            else:
                out.append(_finding(
                    "red", rid, label,
                    f"{name} {cc_name} 网络 {net} 无下拉电阻到 GND，"
                    "Type-C 供电端无法识别设备、可能不给电",
                    f"{cc_name} 各加 5.1k 下拉到 GND（CC1/CC2 独立）"))
    return out


def check_esp32_decoupling(ir):
    rid, item = "ERC-ESP32-004", "ESP32 3V3 去耦"
    esps = _esp32_comps(ir)
    if not esps:
        return _no_esp32(ir, rid, item, "ESP32 系列器件")
    pins_by_comp = _pins_by_comp(ir)
    incomplete = isinstance(ir, dict) and ir.get("pins_complete") is False
    caps = [c for c in _components(ir)
            if re.match(r"C\d", _comp_name(c).upper())
            or "CAP" in _comp_part(c)]
    out = []
    for c in esps:
        name = _comp_name(c)
        rail_nets = set()
        for pin in pins_by_comp.get(name, []):
            net = _pin_net(pin)
            if net and ("3V3" in net.upper()
                        or _net_voltage({"name": net}) == 3.3):
                rail_nets.add(net)
        if not rail_nets:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                f"{name} 引脚数据未检出 3V3 电源网，去耦待确认"
                "（与 power 去耦距离规则互补，本条只查存在性）",
                "补齐 pins/电源网命名后复检"))
            continue
        found = None
        for cap in caps:
            cnets = [_pin_net(p) for p in
                     pins_by_comp.get(_comp_name(cap), [])]
            cnets = [n for n in cnets if n]
            if any(n in rail_nets for n in cnets) \
                    and any(_GND_RE.search(n) for n in cnets):
                found = cap
                break
        if found:
            out.append(_finding(
                "green", rid, f"{item} · {name}",
                f"{name} 3V3 网有去耦电容 {_comp_name(found)} 到 GND"
                "（容值/距离未核对，距离见 power 规则）"))
        elif incomplete or not pins_by_comp:
            out.append(_finding(
                "unknown", rid, f"{item} · {name}",
                f"{name} 3V3 网未检出去耦电容，但引脚提取不完整，"
                "待确认", "补齐 pins 提取后复检"))
        else:
            out.append(_finding(
                "yellow", rid, f"{item} · {name}",
                f"{name} 3V3 网未检出到 GND 的去耦电容，"
                "射频发射电流尖峰可能致复位/掉线"
                "（模组内部可能已带，不假红）",
                "3V3 脚就近加去耦电容到 GND，容值按数据手册"))
    return out


_PWR_NAME_RE = re.compile(
    r"(^|_)(A|D|P)?GND($|_)|GROUND|^(\+)?(\d+V\d*|VCC|VDD|VBAT|VBUS|"
    r"VSYS|VIN|VOUT|AGND|DGND|PGND)(_|$)", re.I)
_LENGTH_CLASS_RE = re.compile(
    r"等长|长度|公差|LENGTH|MATCH|TOLERANCE|SKEW", re.I)


def _net_classes(ir):
    """[(类名, [网络名], 是否等长/公差类)]；无字段返回 None。"""
    if not isinstance(ir, dict):
        return None
    raw = None
    for key in ("net_classes", "network_classes", "length_classes",
                "netclass", "classes"):
        if key in ir:
            raw = ir[key]
            break
    classes = []
    if isinstance(raw, dict):
        for cname, val in raw.items():
            nets = val.get("nets") or val.get("members") \
                if isinstance(val, dict) else val
            tol = val.get("tolerance_mm") or val.get("length_tolerance") \
                if isinstance(val, dict) else None
            classes.append((str(cname),
                            [str(n) for n in nets]
                            if isinstance(nets, list) else [],
                            bool(_LENGTH_CLASS_RE.search(str(cname)))
                            or tol is not None))
    elif isinstance(raw, list):
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            cname = str(entry.get("name") or entry.get("class") or "未命名类")
            nets = entry.get("nets") or entry.get("members") or []
            tol = entry.get("tolerance_mm", entry.get("length_tolerance"))
            classes.append((cname,
                            [str(n) for n in nets]
                            if isinstance(nets, list) else [],
                            bool(_LENGTH_CLASS_RE.search(cname))
                            or tol is not None))
    # nets[].net_class + 公差字段形态
    grouped = {}
    for net in _nets(ir):
        cname = net.get("net_class") or net.get("class")
        if cname:
            tol = net.get("length_tolerance_mm", net.get("tolerance_mm"))
            g = grouped.setdefault(str(cname), [[], False])
            g[0].append(str(net.get("name")))
            g[1] = g[1] or tol is not None \
                or bool(_LENGTH_CLASS_RE.search(str(cname)))
    classes += [(k, v[0], v[1]) for k, v in grouped.items()]
    if classes:
        return classes
    # 字段存在但为空 = 已提取且无网络类（绿）；字段缺失 = 未提取（灰）
    return [] if raw is not None else None


def check_power_net_length_class(ir):
    rid, item = "ERC-NETCLASS-001", "电源网误入等长类"
    classes = _net_classes(ir)
    if classes is None:
        return [_finding(
            "unknown", rid, item,
            "网络类/等长字段未提取（BoardIR 无 net_classes 字段），"
            "电源/地网是否误入等长类待确认，待 dot 定版字段形态",
            "dot 定版网络类字段后复检；先在 EDA 里人工核对"
            "GND/电源网不在等长/长度公差类中")]
    if not classes:
        return [_finding("green", rid, item,
                         "网络类字段已提取且为空，无等长类，"
                         "电源网误入不适用")]
    length_classes = [c for c in classes if c[2]]
    if not length_classes:
        return [_finding("green", rid, item,
                         f"已提取 {len(classes)} 个网络类，"
                         "无等长/长度公差类，电源网误入不适用")]
    net_by_name = {str(n.get("name")): n for n in _nets(ir)}
    out = []
    for cname, nets, _is_len in length_classes:
        for net_name in nets:
            if not _PWR_NAME_RE.search(net_name):
                continue
            net = net_by_name.get(net_name, {})
            evidence = 1  # 命名证据
            kind = str(net.get("kind") or "").lower()
            if kind in ("power", "ground", "gnd", "电源", "地") \
                    or _net_voltage(net) is not None:
                evidence += 1
            if any(str(p.get("pin_type") or p.get("type") or "").lower()
                   in ("power_in", "power_out", "power-input",
                       "power-output", "power")
                   for p in _pins_of(net)):
                evidence += 1
            if evidence >= 2:
                out.append(_finding(
                    "red", rid, f"{item} · {net_name}",
                    f"电源/地网 {net_name} 在等长/长度公差类 {cname} 中"
                    "（命名+类型/电压多路证据），等长约束对电源网"
                    "无意义且必误报/逼走线绕远",
                    f"把 {net_name} 移出 {cname}，电源网单独建类管线宽"))
            else:
                out.append(_finding(
                    "yellow", rid, f"{item} · {net_name}",
                    f"网络 {net_name} 命名像电源/地网且在等长类 "
                    f"{cname} 中（仅命名证据，单靠命名不假红），"
                    "需确认是否为电源网",
                    "确认后移出等长类；是信号网则改名避误判"))
    if not out:
        out.append(_finding(
            "green", rid, item,
            f"{len(length_classes)} 个等长/长度公差类中未检出"
            "电源/地网（命名+类型证据）"))
    return out


# ---- v0.58 小红书队列 P0-6 差分对补强 + P1-8 I2C 地址脚 ----
# 差分：显式差分类/类成员数据完整时可红；命名配对（_P/_N、+/-）
# 推断只黄；长度/过孔/参考平面数据缺失灰，不编造阈值。
# CAN 终端位置静态无法确认时黄/灰，不假红。

_ADDR_PIN_NAMES = ("SDO", "ADDR", "A0", "A1", "A2", "SA0", "AD0")


def check_i2c_address_pin(ir):
    rid, item = "ERC-I2C-003", "I2C 地址脚"
    comps = _components(ir)
    if not comps:
        return [_finding("unknown", rid, item,
                         "无 components 数据，无法确认 I2C 地址脚连接",
                         "补齐 BoardIR components/pins 后复检")]
    entries = {e[0]: e for e in _i2c_entries(ir)}
    if not entries:
        if _parts_known(comps):
            return [_finding("green", rid, item,
                             "未检出已知 I2C 器件，地址脚检查不适用"
                             "（地址表待数据手册核对）")]
        return [_finding("unknown", rid, item,
                         "元件缺器件名/属性，无法识别 I2C 器件与地址脚",
                         "补齐器件名/pins 后复检")]
    pins_by_comp = _pins_by_comp(ir)
    out, checked = [], 0
    for name, (_n, dev, _addrs, fixed, _bus) in entries.items():
        pins = pins_by_comp.get(name, [])
        addr_pins = [pin for pin in pins
                     if _pin_name(pin) in _ADDR_PIN_NAMES]
        if not addr_pins:
            if not fixed:
                out.append(_finding(
                    "unknown", rid, f"{item} · {name}",
                    f"{name}({dev}) 地址可选，但引脚数据未检出 "
                    "SDO/ADDR/A0-A2 地址脚，地址电平待确认"
                    "（地址表待数据手册核对）",
                    "补齐引脚功能名后复检"))
            continue
        for pin in addr_pins:
            checked += 1
            if _pin_net(pin) is None:
                out.append(_finding(
                    "yellow", rid, f"{item} · {name}.{_pin_name(pin)}",
                    f"{name}({dev}) 地址脚 {_pin_name(pin)} 悬空/标 NC，"
                    "地址电平不确定、可能与同总线器件撞址"
                    "（地址表待数据手册核对，不假红）",
                    "地址脚按数据手册接 GND/电源确定地址"))
    if not out:
        if isinstance(ir, dict) and ir.get("pins_complete") is False:
            out.append(_finding(
                "unknown", rid, item,
                "已提取地址脚均已连接，但引脚提取不完整，结论待确认",
                "补齐 pins 提取后复检"))
        else:
            out.append(_finding(
                "green", rid, item,
                f"I2C 地址脚均已连接（核 {checked} 脚；"
                "地址表待数据手册核对）"))
    return out


def _diff_pairs_found(ir):
    """[(P网, N网, 是否显式类, 公差mm或None, 类名)]"""
    nets = _nets(ir)
    names = [str(n.get("name")) for n in nets if n.get("name")]
    name_set = set(names)
    pairs, used = [], set()
    # 显式差分类：类名/类型含差分，成员两两成对
    classes = _net_classes(ir) or []
    raw = ir.get("net_classes") if isinstance(ir, dict) else None
    tol_by_class = {}
    if isinstance(raw, list):
        for e in raw:
            if isinstance(e, dict):
                tol_by_class[str(e.get("name") or "")] = e.get(
                    "tolerance_mm", e.get("length_tolerance_mm"))
    elif isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, dict):
                tol_by_class[str(k)] = v.get(
                    "tolerance_mm", v.get("length_tolerance_mm"))
    for cname, members, _is_len in classes:
        if not re.search(r"差分|DIFF", cname, re.I):
            continue
        mem = [m for m in members if m in name_set]
        for i in range(0, len(mem) - 1, 2):
            pairs.append((mem[i], mem[i + 1], True,
                          tol_by_class.get(cname), cname))
            used |= {mem[i], mem[i + 1]}
    # nets[].diff_pair 显式标注
    grouped = {}
    for net in nets:
        dp = net.get("diff_pair") or net.get("differential_pair")
        if dp:
            grouped.setdefault(str(dp), []).append(str(net.get("name")))
    for dp, mem in grouped.items():
        mem = [m for m in mem if m in name_set and m not in used]
        if len(mem) >= 2:
            pairs.append((mem[0], mem[1], True, None, dp))
            used |= {mem[0], mem[1]}
    # 命名配对 _P/_N、+/-
    for name in names:
        if name in used:
            continue
        m = re.match(r"(.+?)(_P|\+)$", name)
        if not m:
            continue
        partner = m.group(1) + ("_N" if m.group(2) == "_P" else "-")
        if partner in name_set and partner not in used:
            tol = next((tol_by_class.get(cn) for cn, mem, _l in classes
                        if name in mem and partner in mem), None)
            pairs.append((name, partner, False, tol, "命名配对"))
            used |= {name, partner}
    return pairs


def _net_length_mm(ir, net_name, net_by_name):
    net = net_by_name.get(net_name, {})
    for key in ("length_mm", "trace_length_mm", "routed_length_mm"):
        v = net.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool) \
                and math.isfinite(v) and v > 0:
            return float(v)
    traces = ir.get("traces") if isinstance(ir, dict) else None
    if isinstance(traces, list):
        total, found = 0.0, False
        for tr in traces:
            if not isinstance(tr, dict) \
                    or str(tr.get("net")) != net_name:
                continue
            pts = tr.get("points")
            if isinstance(pts, list) and len(pts) >= 2:
                for a, b in zip(pts, pts[1:]):
                    try:
                        total += math.hypot(float(b[0]) - float(a[0]),
                                            float(b[1]) - float(a[1]))
                        found = True
                    except (TypeError, ValueError, IndexError):
                        pass
        if found:
            return total
    return None


def _net_via_count(ir, net_name, net_by_name):
    net = net_by_name.get(net_name, {})
    v = net.get("via_count", net.get("vias"))
    if isinstance(v, (int, float)) and not isinstance(v, bool) \
            and math.isfinite(v) and v >= 0:
        return int(v)
    vias = ir.get("vias") if isinstance(ir, dict) else None
    if isinstance(vias, list) and vias:
        return sum(1 for x in vias if isinstance(x, dict)
                   and str(x.get("net")) == net_name)
    return None


def check_diff_pairs(ir):
    rid, item = "ERC-DIFF-001", "差分对"
    nets = _nets(ir)
    if not nets:
        return [_finding("unknown", rid, item,
                         "无 nets 数据，无法识别差分对"
                         "（显式差分类/命名配对均待提取）",
                         "补齐 BoardIR nets 后复检")]
    pairs = _diff_pairs_found(ir)
    if not pairs:
        if isinstance(ir, dict) and ir.get("nets_complete") is False:
            return [_finding("unknown", rid, item,
                             "已提取网络未检出差分对，但网络提取不完整，"
                             "待确认", "补齐 nets 提取后复检")]
        return [_finding("green", rid, item,
                         "未检出显式差分类/命名（_P/_N、+/-）差分对"
                         "（类字段未提取时可能漏检）")]
    net_by_name = {str(n.get("name")): n for n in nets}
    out = []
    for p_net, n_net, explicit, tol, cname in pairs:
        aspects, levels = [], []
        len_p = _net_length_mm(ir, p_net, net_by_name)
        len_n = _net_length_mm(ir, n_net, net_by_name)
        tol_v = tol if isinstance(tol, (int, float)) \
            and not isinstance(tol, bool) and math.isfinite(tol) \
            and tol >= 0 else None
        if len_p is None or len_n is None:
            aspects.append("走线长度数据缺失，对内等长待确认")
            levels.append("unknown")
        else:
            skew = abs(len_p - len_n)
            aspects.append(f"P {len_p:.2f}mm/N {len_n:.2f}mm，"
                           f"偏差 {skew:.2f}mm")
            if tol_v is not None and explicit:
                if skew > tol_v + 1e-9:
                    aspects.append(f"超显式类公差 {tol_v:g}mm")
                    levels.append("red")
                else:
                    levels.append("green")
            elif tol_v is not None:
                if skew > tol_v + 1e-9:
                    aspects.append(f"超公差 {tol_v:g}mm（命名推断只黄）")
                    levels.append("yellow")
                else:
                    levels.append("green")
            else:
                aspects.append("无等长公差阈值，只报实测待核对")
                levels.append("yellow" if skew > 0 else "green")
        via_p = _net_via_count(ir, p_net, net_by_name)
        via_n = _net_via_count(ir, n_net, net_by_name)
        if via_p is None or via_n is None:
            aspects.append("过孔数数据缺失，成对性待确认")
            levels.append("unknown")
        elif via_p != via_n:
            aspects.append(f"过孔不对称 P {via_p}/N {via_n}")
            levels.append("yellow")
        else:
            aspects.append(f"过孔成对 {via_p}/{via_n}")
            levels.append("green")
        planes = []
        for nm in (p_net, n_net):
            net = net_by_name.get(nm, {})
            planes.append(net.get("reference_plane")
                          or net.get("plane") or net.get("ref_plane"))
        if planes[0] is None or planes[1] is None:
            aspects.append("参考平面数据缺失，跨分割待确认")
            levels.append("unknown")
        elif str(planes[0]) != str(planes[1]):
            aspects.append(f"参考平面不一致 {planes[0]}/{planes[1]}，"
                           "可能跨分割")
            levels.append("yellow")
        else:
            aspects.append(f"同参考平面 {planes[0]}")
            levels.append("green")
        if "red" in levels:
            level = "red"
        elif "unknown" in levels:
            level = "unknown"
        elif "yellow" in levels:
            level = "yellow"
        else:
            level = "green"
        src = f"显式差分类 {cname}" if explicit else "命名配对推断"
        out.append(_finding(
            level, rid, f"{item} · {p_net}/{n_net}",
            f"{src}：{'；'.join(aspects)}",
            "等长绕线/过孔成对/避开参考平面分割后复检"
            if level != "green" else ""))
    return out


_CAN_WORDS = ("TJA10", "TJA11", "SN65HVD", "MCP2551", "ISO1050",
              "TCAN", "CAN收发", "CAN TRANSCEIVER")


def check_can_termination(ir):
    rid, item = "ERC-DIFF-002", "CAN 终端电阻"
    comps = _components(ir)
    if not comps:
        return [_finding("unknown", rid, item,
                         "无 components 数据，无法确认是否有 CAN 总线",
                         "补齐 BoardIR components/pins 后复检")]
    pins_by_comp = _pins_by_comp(ir)
    can_comps = []
    for c in comps:
        pin_names = {_pin_name(p)
                     for p in pins_by_comp.get(_comp_name(c), [])}
        if any(w in _comp_text(c) for w in _CAN_WORDS) \
                or {"CANH", "CANL"} <= pin_names:
            can_comps.append(c)
    if not can_comps:
        if _parts_known(comps):
            return [_finding("green", rid, item,
                             "未检出 CAN 收发器，终端检查不适用"
                             "（关键词/CANH-CANL 引脚识别）")]
        return [_finding("unknown", rid, item,
                         "元件缺器件名/属性，无法识别 CAN 收发器",
                         "补齐器件名/pins 后复检")]
    can_nets = set()
    for c in can_comps:
        for pin in pins_by_comp.get(_comp_name(c), []):
            if _pin_name(pin) in ("CANH", "CANL"):
                net = _pin_net(pin)
                if net:
                    can_nets.add(net)
    for net in _nets(ir):
        if re.search(r"CANH|CANL", str(net.get("name") or "").upper()):
            can_nets.add(str(net.get("name")))
    resistors = [c for c in comps
                 if re.match(r"R\d", _comp_name(c).upper())
                 or "RES" in _comp_part(c)]
    term = None
    for r in resistors:
        v = _resistor_value(r)
        if v is None or not (110 <= v <= 130):
            continue
        rnets = {_pin_net(p) for p in pins_by_comp.get(_comp_name(r), [])}
        rnets.discard(None)
        if len(rnets & can_nets) >= 2 or (can_nets and rnets <= can_nets
                                          and len(rnets) == 2):
            term = (r, v)
            break
    names = "、".join(_comp_name(c) for c in can_comps)
    if term:
        r, v = term
        pos = r.get("position") or r.get("placement")
        if str(pos).lower() in ("bus_end", "end", "端部", "总线端"):
            return [_finding(
                "green", rid, item,
                f"CAN 收发器 {names}，终端 {_comp_name(r)} {v:g}Ω "
                "标注在总线端部")]
        return [_finding(
            "yellow", rid, item,
            f"CAN 收发器 {names}，检出终端电阻 {_comp_name(r)} "
            f"{v:g}Ω 跨 CANH/CANL，但是否在总线端部静态无法确认",
            "终端应放在总线物理端部；中间节点不要加终端")]
    if isinstance(ir, dict) and ir.get("pins_complete") is False:
        return [_finding(
            "unknown", rid, item,
            f"检出 CAN 收发器 {names}，未检出 120Ω 终端，"
            "但引脚提取不完整，待确认",
            "补齐 pins 后复检；总线两端各需 120Ω")]
    return [_finding(
        "yellow", rid, item,
        f"检出 CAN 收发器 {names}，板上未检出跨 CANH/CANL 的 "
        "120Ω 终端（可能在总线另一端/外部，不假红）",
        "确认本板是否总线端部：端部加 120Ω，中间节点不加")]


def check_erc(ir):
    """ERC 全套检查，返回与 couponguard.check() 兼容的 Finding 列表。"""
    if not isinstance(ir, dict):
        ir = {}
    return (check_i2c_address(ir) + check_i2c_pullup(ir)
            + check_power_short(ir) + check_floating_pins(ir)
            + check_relay_flyback(ir) + check_uln_com(ir)
            + check_control_pins(ir) + check_esp32_strapping(ir)
            + check_esp32_en_boot(ir) + check_typec_cc(ir)
            + check_esp32_decoupling(ir)
            + check_power_net_length_class(ir)
            + check_i2c_address_pin(ir) + check_diff_pairs(ir)
            + check_can_termination(ir))
