"""CouponGuard benchmark 变异算子（v0.10，纯标准库）。

对 BoardIR / 板子参数 JSON dict 做单点缺陷注入：每个算子深拷贝
输入、只改一处（或注入一组同类缺陷），返回变异副本与期望
rule_id / 灯色，供 runner 判定检出与否。算子不修改输入。

确定性：SEED=20270212（比赛提交截止日），每个算子用
random.Random(SEED + 算子序号) 在缺陷区间内取样，同一输入
多次运行结果逐字节一致，可复现。

注意：变异样本是合成构造的已知缺陷，只验证检查逻辑对已知
缺陷形态的检出，不代表真实工程检出率。期望灯色按当前规则
实现填写；stub 长度阈值未经官方核对，strict 模式只报灰灯，
其期望灯色如实填 unknown（严格口径不算检出）。
"""
import copy
import random

SEED = 20270212


def _result(board, operator, rule_id, level, description):
    return {"board": board, "operator": operator,
            "expected_rule_id": rule_id, "expected_level": level,
            "description": description}


def _components(board):
    comps = board.get("components")
    if not isinstance(comps, list):
        comps = []
        board["components"] = comps
    return comps


def _ensure_i2c(board):
    """确保存在一组干净的 I2C 结构（器件/总线/上拉），供 ERC
    类算子在其上注入单点缺陷；已有则不重复添加。"""
    comps = _components(board)
    names = {str(c.get("designator") or c.get("name") or "")
             for c in comps if isinstance(c, dict)}
    if "U2" not in names:
        comps.append({"designator": "U2", "name": "SHT40",
                      "device_name": "SHT40", "package": "DFN",
                      "pin_pitch_mm": 0.5, "i2c_bus": "I2C0",
                      "i2c_address": "0x44"})
    if "U3" not in names:
        comps.append({"designator": "U3", "name": "MAX17048",
                      "device_name": "MAX17048", "package": "TDFN",
                      "pin_pitch_mm": 0.5, "i2c_bus": "I2C0",
                      "i2c_address": "0x36"})
    for desig in ("R1", "R2"):
        if desig not in names:
            comps.append({"designator": desig, "name": desig,
                          "package": "0402", "value": "4.7k"})
    nets = board.get("nets")
    if not isinstance(nets, list):
        nets = []
        board["nets"] = nets
    net_names = {str(n.get("name") or "") for n in nets
                 if isinstance(n, dict)}
    for name, pins in (
            ("I2C0_SDA", [{"component": "U2", "pin": "SDA"},
                          {"component": "R1", "pin": "1"}]),
            ("I2C0_SCL", [{"component": "U3", "pin": "SCL"},
                          {"component": "R2", "pin": "1"}]),
            ("3V3", [{"component": "R1", "pin": "2"},
                     {"component": "R2", "pin": "2"}])):
        if name not in net_names:
            nets.append({"name": name, "pins": pins})
    return board


def _ensure_power(board):
    power = board.get("power")
    if not isinstance(power, dict):
        power = {}
        board["power"] = power
    if not isinstance(power.get("traces"), list) or not power["traces"]:
        power["traces"] = [{"name": "VBUS", "current_a": 2.0,
                            "width_mm": 1.5, "length_mm": 20.0,
                            "voltage_v": 5.0, "layer": "outer",
                            "copper_oz": 1.0}]
    if "decoupling" not in power:
        power["decoupling"] = [{"component": "C1", "distance_mm": 2.0}]
    return board


def _ensure_traces(board):
    traces = board.get("traces")
    if not isinstance(traces, list) or not traces:
        board["traces"] = [{"net": "SIG1", "layer": "top",
                            "width_mm": 0.3,
                            "points": [[0, 0], [10, 0], [15, 5]],
                            "segments": [{"width_mm": 0.3},
                                         {"width_mm": 0.3}]}]
    pads = board.get("pads")
    if not isinstance(pads, list):
        board["pads"] = [{"x_mm": 0, "y_mm": 0},
                         {"x_mm": 15, "y_mm": 5}]
    return board


# ------------------------------------------------------------ 算子实现
# 每个算子签名 fn(board, rng) -> result dict；board 已是深拷贝。

def _oversize_board(board, rng):
    board["width_mm"] = rng.choice([110.0, 120.0, 165.0])
    return _result(board, "oversize_board", "BRD-SIZE-100", "red",
                   f"板宽放大到 {board['width_mm']:g}mm 超免费券上限")


def _black_board_4layer(board, rng):
    board["solder_mask"] = "black"
    board["layers"] = 4
    return _result(board, "black_board_4layer", "PCB-BLK-2L", "red",
                   "黑色阻焊改 4 层（官网核对：单/四/六层仅绿油，券不可用）")


def _solder_mask_to_black(board, rng):
    # 4 层板把阻焊色改黑：与上一算子改动点不同（改颜色 vs 改层数）
    board["layers"] = max(int(board.get("layers") or 2), 4)
    board["solder_mask"] = "black"
    return _result(board, "solder_mask_to_black", "PCB-BLK-2L", "red",
                   "4 层板阻焊色改黑（官网核对：四/六层仅绿油，券不可用）")


def _enig_finish(board, rng):
    board["surface_finish"] = "ENIG"
    return _result(board, "enig_finish", "PCB-ENIG-FEE", "yellow",
                   "表面处理改沉金（券不覆盖沉金工艺费）")


def _via_in_pad(board, rng):
    board["via_in_pad"] = True
    return _result(board, "via_in_pad", "PCB-VIA-IN-PAD", "red",
                   "需要盘中孔/特殊工艺（废券级）")


def _bga_pitch_04(board, rng):
    _components(board).append(
        {"designator": "U9", "name": "BQ25630", "package": "BGA",
         "bga_pitch_mm": 0.4})
    return _result(board, "bga_pitch_04", "SMT-BGA-04", "red",
                   "注入 0.4mm 球距 BGA（经济型 SMT 不支持）")


def _pin_pitch_small(board, rng):
    pitch = rng.choice([0.3, 0.35, 0.39])
    _components(board).append(
        {"designator": "U10", "name": "细间距芯片", "package": "QFN",
         "pin_pitch_mm": pitch})
    return _result(board, "pin_pitch_small", "SMT-PIN-04", "red",
                   f"注入引脚间距 {pitch:g}mm < 0.4mm")


def _micro_package(board, rng):
    pkg = rng.choice(["0201", "01005"])
    _components(board).append(
        {"designator": "R9", "name": "微型电阻", "package": pkg})
    return _result(board, "micro_package", "SMT-PKG-MICRO", "red",
                   f"注入 {pkg} 微型封装（<0402）")


def _remove_i2c_pullup(board, rng):
    _ensure_i2c(board)
    # 删上拉电阻元件，并把 SDA/SCL 网上的上拉引脚一并摘除，
    # 模拟漏焊/漏画上拉（只动上拉这一处缺陷）
    board["components"] = [
        c for c in board["components"]
        if str(c.get("designator") or c.get("name") or "")
        not in ("R1", "R2")]
    for net in board.get("nets") or []:
        if isinstance(net, dict) and isinstance(net.get("pins"), list):
            net["pins"] = [p for p in net["pins"]
                           if str(p.get("component")) not in ("R1", "R2")]
            net.pop("pullup_ohms", None)
    return _result(board, "remove_i2c_pullup", "ERC-I2C-002", "red",
                   "删除 I2C 上拉电阻（开漏总线无法拉高）")


def _i2c_address_conflict(board, rng):
    _ensure_i2c(board)
    # 同总线再挂一颗同址 MAX17048（0x36 固定地址冲突）
    _components(board).append(
        {"designator": "U4", "name": "MAX17048",
         "device_name": "MAX17048", "package": "TDFN",
         "pin_pitch_mm": 0.5, "i2c_bus": "I2C0",
         "i2c_address": "0x36"})
    return _result(board, "i2c_address_conflict", "ERC-I2C-001", "red",
                   "同总线注入第二颗 0x36 固定地址器件")


def _power_short(board, rng):
    _ensure_i2c(board)
    nets = board.setdefault("nets", [])
    nets.append({"name": "3V3_SHORT", "aliases": ["GND"],
                 "voltage_v": 3.3, "pins": []})
    return _result(board, "power_short", "ERC-PWR-001", "red",
                   "电源网与 GND 别名合并（对地短路）")


def _floating_power_pin(board, rng):
    pins = board.get("pins")
    if not isinstance(pins, list):
        pins = []
        board["pins"] = pins
    pins.append({"component": "U2", "pin": "VDD",
                 "pin_type": "power_in", "net": None})
    return _result(board, "floating_power_pin", "ERC-PIN-001", "red",
                   "电源输入引脚悬空未连接")


def _power_trace_narrow(board, rng):
    _ensure_power(board)
    width = rng.choice([0.15, 0.2, 0.25])
    board["power"]["traces"][0]["width_mm"] = width
    return _result(board, "power_trace_narrow", "PWR-WIDTH-001", "red",
                   f"2A 电源线宽改窄到 {width:g}mm（IPC-2221 不足）")


def _voltage_drop(board, rng):
    _ensure_power(board)
    trace = board["power"]["traces"][0]
    trace["length_mm"] = rng.choice([200.0, 300.0])
    trace["width_mm"] = 0.3
    trace["voltage_v"] = 3.3
    return _result(board, "voltage_drop", "PWR-DROP-001", "red",
                   f"电源走线拉长到 {trace['length_mm']:g}mm 且线宽 "
                   "0.3mm（压降超 5%）")


def _decoupling_far(board, rng):
    _ensure_power(board)
    dist = rng.choice([8.0, 12.0])
    board["power"]["decoupling"] = [
        {"component": "C1", "distance_mm": dist}]
    return _result(board, "decoupling_far", "PWR-DECOUPLE-001",
                   "yellow", f"去耦电容挪到距电源脚 {dist:g}mm > 5mm")


def _acute_trace(board, rng):
    _ensure_traces(board)
    # 内夹角约 26.6° 的锐角拐弯（<45° 红）
    board["traces"].append(
        {"net": "SIG_ACUTE", "layer": "top", "width_mm": 0.25,
         "points": [[20, 0], [30, 0], [22, 4]],
         "segments": [{"width_mm": 0.25}, {"width_mm": 0.25}]})
    board["pads"].extend([{"x_mm": 20, "y_mm": 0},
                          {"x_mm": 22, "y_mm": 4}])
    return _result(board, "acute_trace", "DFM-TRC-001", "red",
                   "注入内夹角约 26.6° 锐角走线（酸液陷阱）")


def _stub_trace(board, rng):
    _ensure_traces(board)
    # 端点悬空的残桩；stub 长度阈值未官方核对，strict 只报灰灯，
    # 期望如实填 unknown（严格口径不算检出）
    length = rng.choice([3.0, 5.0])
    board["traces"].append(
        {"net": "SIG_STUB", "layer": "top", "width_mm": 0.25,
         "points": [[40, 0], [40 + length, 0]],
         "segments": [{"width_mm": 0.25}]})
    board["pads"].append({"x_mm": 40, "y_mm": 0})
    return _result(board, "stub_trace", "DFM-TRC-002", "unknown",
                   f"注入 {length:g}mm 悬空 stub（阈值未核对，"
                   "strict 灰灯只报实测）")


def _neck_trace(board, rng):
    _ensure_traces(board)
    board["traces"].append(
        {"net": "SIG_NECK", "layer": "top", "width_mm": 0.5,
         "points": [[50, 0], [60, 0], [70, 0]],
         "segments": [{"width_mm": 0.5}, {"width_mm": 0.15}]})
    board["pads"].extend([{"x_mm": 50, "y_mm": 0},
                          {"x_mm": 70, "y_mm": 0}])
    return _result(board, "neck_trace", "DFM-TRC-003", "yellow",
                   "注入相邻段线宽 0.5→0.15mm 缩颈（比值 0.3 < 0.5）")


MUTATORS = [
    _oversize_board,
    _black_board_4layer,
    _solder_mask_to_black,
    _enig_finish,
    _via_in_pad,
    _bga_pitch_04,
    _pin_pitch_small,
    _micro_package,
    _remove_i2c_pullup,
    _i2c_address_conflict,
    _power_short,
    _floating_power_pin,
    _power_trace_narrow,
    _voltage_drop,
    _decoupling_far,
    _acute_trace,
    _stub_trace,
    _neck_trace,
]


def apply_mutators(board, seed=SEED):
    """对正样本 dict 逐个应用全部变异算子。

    返回 [{board, operator, expected_rule_id, expected_level,
    description}]；每个算子独立深拷贝，输入不被修改；seed 固定
    时结果完全确定。
    """
    if not isinstance(board, dict):
        raise ValueError("变异输入必须是 dict（BoardIR/板子参数 JSON）")
    out = []
    for idx, fn in enumerate(MUTATORS):
        rng = random.Random(seed + idx)
        out.append(fn(copy.deepcopy(board), rng))
    return out
