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
    power_names = {str(n.get("name")) for n in nets if _is_power_net(n)}
    resistors = [c for c in _components(ir)
                 if re.match(r"R\d", _comp_name(c).upper())
                 or "RES" in _comp_part(c)]
    out = []
    for net in signal_nets:
        name = str(net.get("name"))
        direct = _parse_ohms(net.get("pullup_ohms"))
        values = [direct] if direct is not None else []
        unknown_val = False
        for r in resistors:
            linked = comp_nets.get(_comp_name(r), set())
            if name in linked and linked & power_names:
                v = _resistor_value(r)
                if v is None:
                    unknown_val = True
                else:
                    values.append(v)
        if values:
            v = min(values)  # 并联等效只会更小，取最小作保守判断
            if _PULLUP_MIN <= v <= _PULLUP_MAX:
                out.append(_finding("green", rid, f"{item} · {name}",
                                    f"上拉 {v:g}Ω 在 1k-10k 常用范围内"))
            else:
                out.append(_finding("yellow", rid, f"{item} · {name}",
                                    f"上拉 {v:g}Ω 不在 1k-10k 常用范围内，"
                                    "上升时间/灌电流需复核",
                                    "按总线电容与速率选 1k-10k（常用 4.7k）"))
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


def check_erc(ir):
    """ERC 全套检查，返回与 couponguard.check() 兼容的 Finding 列表。"""
    if not isinstance(ir, dict):
        ir = {}
    return (check_i2c_address(ir) + check_i2c_pullup(ir)
            + check_power_short(ir) + check_floating_pins(ir)
            + check_relay_flyback(ir) + check_uln_com(ir)
            + check_control_pins(ir))
