"""CouponGuard 匿名合成电机驱动诊断切片（CG026，v1.25）。

定位：`--checks motor` 可选检查组，只处理调用方显式提供的
`board["motor_driver"]` 匿名合成声明，不读取第三方截图、身份、
私信或私有工程；用于回答「静态 DRC/证据清单能说什么、不能说什么」。
所有结论带输入证据与缺项；缺证一律灰灯，不把缺证当不存在，也不把
静态检查冒充实际功能、热或电气安全。

规则（CG026 匿名需求 B–E 小切片，A 图片/非工程 ZIP 拒绝已在 v1.20）：
- MOTOR-EN-DEFAULT：驱动器型号/有效使能极性/实际装配/复位默认
  禁能。已核型号表 IR2104：SD 高电平关断（数据手册 Figure 1/3，
  SD 正阈值 3V / 负阈值 0.8V），SD 无效（未被拉高）时默认允许驱动。
  * 缺型号/缺装配或引脚映射证据/极性未知或与已核极性不一致 →
    灰灯，禁止据 SD 引脚名猜；
  * MCU 复位高阻 + 无额外禁能 → 黄灯：指出 SD 默认允许驱动、该
    窗口未证明硬件禁能，且不能由此断定电机运动；
  * 独立证据表明整个上电/复位窗口 SD 被拉低 → 绿灯通过；证据退化
    为开漏释放/未知 → 撤销通过结论，灰灯；
  * 复位窗口 MCU 输出高或外部上拉拉高 → 关断有效绿灯；
  * 已证实风险不被其它 unknown 掩掉（每条规则独立输出）。
- MOTOR-BOOTSTRAP：按每条桥臂最长连续高边导通与开关节点实际
  低电平刷新窗口判定；独立高侧电源为阴性对照（绿灯不受约束）；
  未知 PWM/衰减方式或缺窗口证据灰灯；不得仅按 90% 占空比强判红。
- MOTOR-LOAD / MOTOR-COPPER / MOTOR-BUS / MOTOR-STACKUP：堵转/
  峰值/机械功率与实际负荷、最窄铜段/铜厚/过孔载流、母线瞬态吸收
  与去耦、真实叠层/回流缺证灰灯；功率口径不明时不得把 200W/24V
  =8.33A 当输入电流，仅在输入功率口径明确时给条件估算。
- MOTOR-SCOPE：静态 DRC/证据清单不冒充实际功能、热或电气安全；
  外层颜色不作为网名或断铜证据。
"""
import math

KNOWN_DRIVERS = {
    "IR2104": {
        "pin": "SD",
        "shutdown_polarity": "active_high",  # SD 高电平关断两路输出
        "default_open": "enabled",           # SD 未被拉高时默认允许驱动
        "source": "Infineon IR2104 数据手册 Figure 1/3（SD 高电平关断，"
                  "VSD,TH+ 3V / VSD,TH- 0.8V）；dot 15:13 CG026 匿名需求",
    },
}


def _finding(level, rule_id, item, detail, advice="", impact=None):
    if impact is None:
        impact = "none" if level == "green" else "unknown"
    return {"level": level, "rule_id": rule_id, "item": item,
            "detail": detail, "advice": advice,
            "coupon_impact": impact}


def _num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    return None


def _text(v):
    return v.strip() if isinstance(v, str) and v.strip() else None


def _norm(v):
    t = _text(v)
    return t.lower().replace("-", "_").replace(" ", "_") if t else None


def _drv(board):
    if not isinstance(board, dict):
        return None
    d = board.get("motor_driver")
    return d if isinstance(d, dict) else None


def _check_enable(drv):
    if not isinstance(drv, dict):
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            "缺 motor_driver 匿名合成声明，驱动器型号/有效使能极性/"
            "复位默认禁能无可判证据，结论待确认",
            "按文档补 motor_driver 字段（仅匿名合成数据）后复检")
    model_raw = _text(drv.get("model"))
    model = model_raw.upper() if model_raw else None
    facts = KNOWN_DRIVERS.get(model) if model else None
    if facts is None:
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"驱动型号缺失或未核实（model={model_raw!r}），不能按引脚名"
            " SD 猜使能极性或默认状态，结论待确认",
            "补已核型号（如 IR2104）与引脚证据后复检")
    if drv.get("assembly_verified") is not True:
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            "缺实际装配/引脚映射证据（assembly_verified 不为 true），"
            "不能据 SD 引脚名推断极性与默认状态，结论待确认",
            "提供实际装配/引脚映射核对证据后复检")
    en = drv.get("enable")
    if not isinstance(en, dict):
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            "缺 enable 声明（有效极性/复位窗口电平/外部上下拉），"
            "复位默认禁能无可判证据，结论待确认",
            "补 enable 字段后复检")
    pol = _norm(en.get("polarity"))
    if pol is None or pol in ("unknown", "unverified"):
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            "缺有效使能极性证据（polarity），禁止按引脚名猜极性，"
            "结论待确认", "补 polarity（如 active_high）后复检")
    if pol not in ("active_high", "active_high_shutdown"):
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"声明极性 {pol!r} 与已核 {model} 事实不一致或属不同极性"
            f"型号（{facts['pin']} 高电平关断、无效默认允许驱动），"
            "不得据 SD 名字猜，结论待确认",
            "核对该型号数据手册极性后复检")
    reset_state = _norm(en.get("mcu_reset_pin_state")) or "unknown"
    if reset_state in ("highz", "high_impedance", "floating", "hi_z"):
        reset_state = "high_z"
    ext = _norm(en.get("external_pull")) or "unknown"
    proven = en.get("proven_disable_during_reset")
    evidence = _text(en.get("disable_evidence"))
    # ② 独立已证实整个上电/复位窗口 SD 被拉低 → 绿；若证据改为
    # 开漏释放/未知 → 撤销该结论（灰），不得沿用通过。
    if proven is True:
        if ext in ("open_drain", "open_drain_release", "unknown") \
                or reset_state == "unknown":
            return _finding(
                "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
                "禁能通过结论撤销：declared proven_disable_during_reset"
                f"=true 但外部下拉证据为 {ext!r}、复位引脚状态 "
                f"{reset_state!r}（开漏释放/未知不保证整个窗口 SD 被"
                "拉低），复位窗口禁能结论撤回，待确认",
                "补整个上电/复位窗口 SD 保持低电平的独立证据后复检")
        if not evidence:
            return _finding(
                "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
                "声明已证实复位窗口禁能但缺独立证据字段"
                "（disable_evidence），结论待确认",
                "补独立证据描述后复检")
        return _finding(
            "green", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"复位/上电窗口禁能通过：{model} {facts['pin']} 高电平"
            f"关断，独立证据表明整个窗口 SD 被拉低（{evidence}）"
            "（上拉/复位引脚状态 "
            f"{ext}/{reset_state} 不撤销该独立证据）")
    if proven not in (None, False, "unknown", "unverified"):
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"proven_disable_during_reset 取值无法识别（{proven!r}），"
            "复位窗口禁能结论待确认", "改为 true/false 后复检")
    # ① MCU 复位高阻 + 无额外禁能：SD 默认允许驱动；窗口未证明硬件
    # 禁能；不能由此断定电机运动（IN/自举/实际装配未定）。
    if reset_state == "high_z":
        if ext in ("pull_down",):
            return _finding(
                "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
                "外部下拉可拉低 SD，但缺整个上电/复位窗口的独立证据"
                "（proven_disable_during_reset 不为 true），窗口禁能"
                "待确认", "补独立窗口证据后复检")
        if ext in ("none", "unknown", "open_drain"):
            return _finding(
                "yellow", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
                f"MCU 复位高阻且无额外禁能：{model} {facts['pin']} "
                "无效（未被拉高）时默认允许驱动，该复位/上电窗口未"
                "证明硬件禁能；这不能据此断定电机运动（实际运动还"
                "取决于 IN、自举与实际装配），风险已记录不被其它"
                "未知项掩盖",
                "在 SD 加外部上拉（拉高关断）或给出整个窗口禁能的"
                "独立证据后复检")
        # 外部上拉：SD 被拉高 → 关断
        if ext == "pull_up" and reset_state == "high_z":
            return _finding(
                "green", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
                f"MCU 复位高阻但 SD 经外部上拉为高（{model} {facts['pin']}"
                " 高电平关断两路输出），该窗口硬件禁能成立")
    if reset_state == "high":
        return _finding(
            "green", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"复位窗口 MCU 输出高电平到 SD（{model} SD 高=关断），"
            "该窗口硬件禁能成立")
    if reset_state == "low":
        if ext == "pull_up":
            return _finding(
                "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
                "复位窗口 MCU 输出低、同时存在外部上拉到 SD（电平"
                "冲突：低=允许驱动与上拉=关断并存），实际电平待确认",
                "确认上下拉强度/复位引脚驱动能力后复检")
        return _finding(
            "yellow", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"MCU 复位窗口输出低电平到 SD（{model} SD 低=允许驱动），"
            "该窗口未证明硬件禁能；不能由此断定电机运动",
            "改为复位窗口输出高/外部上拉拉高 SD 后复检")
    return _finding(
        "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
        f"复位窗口电平（mcu_reset_pin_state={reset_state!r}）与外部"
        f"上下拉（external_pull={ext!r}）证据不足，复位默认禁能结论"
        "待确认", "补复位引脚状态与外部上下拉后复检")


def _one_bridge(name, br):
    label = _text(name) or _text(br.get("name")) or "?"
    if br.get("independent_high_side_supply") is True \
            or _norm(br.get("high_side_supply")) in (
                "independent", "isolated", "aux", "auxiliary", "独立"):
        return _finding(
            "green", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
            f"桥臂 {label} 为独立高侧电源（阴性对照），不受自举刷新"
            "约束，本项不构成限制（不因占空比判红）")
    supply = _norm(br.get("high_side_supply"))
    if supply not in ("bootstrap", None, "unknown"):
        return _finding(
            "unknown", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
            f"桥臂 {label} 高侧供电方式无法识别（{supply!r}），自举"
            "刷新结论待确认", "改为 bootstrap/independent 后复检")
    pwm = _num(br.get("pwm_freq_hz"))
    duty = _num(br.get("duty"))
    decay = _norm(br.get("decay_mode"))
    cont = _num(br.get("high_side_continuous_on_us"))
    low = _num(br.get("switch_node_low_refresh_us"))
    # 已证实风险优先：开关节点刷新窗口为 0 或小于要求是确定风险，
    # 不被未知 PWM/占空比/衰减/连续导通缺证灰灯掩掉（CG026 ④）。
    if low is not None and low == 0:
        return _finding(
            "red", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
            f"桥臂 {label} 开关节点实际低电平刷新窗口为 0（最长连续"
            f"高边导通 {cont if cont is not None else '未知'}us 期间"
            "开关节点无法拉低，自举电容无法刷新），自举高侧驱动条件"
            "不成立（已证实风险不被未知 PWM/衰减/导通时间缺证掩盖）",
            "保证每个开关周期开关节点实际拉低足够时间或改独立高侧"
            "供电后复检")
    req = _num(br.get("refresh_low_min_us"))
    if low is not None and req is not None and req > 0 \
            and low < req - 1e-12:
        return _finding(
            "red", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
            f"桥臂 {label} 开关节点低电平刷新窗口 {low:g}us 小于要求 "
            f"{req:g}us（最长连续高边导通 "
            f"{cont if cont is not None else '未知'}us，衰减方式 "
            f"{decay}），自举刷新不足（已证实风险优先于缺证灰灯）",
            "降低最长连续高边导通/提高刷新窗口或改独立高侧供电后复检")
    missing = []
    if pwm is None or pwm <= 0:
        missing.append("pwm_freq_hz")
    if duty is None or not (0 < duty < 1):
        missing.append("duty")
    if decay in (None, "unknown", "unverified"):
        missing.append("decay_mode")
    if cont is None or cont <= 0:
        missing.append("high_side_continuous_on_us")
    if low is None or low < 0:
        missing.append("switch_node_low_refresh_us")
    if missing:
        return _finding(
            "unknown", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
            f"桥臂 {label} 自举刷新证据不足：缺/非法 "
            f"{'、'.join(missing)}；仅按 90% 占空比不足以强判（不能"
            "仅凭占空比判红/判绿），未知 PWM/衰减方式或最长连续高边"
            "导通/开关节点实际低电平刷新窗口时结论待确认",
            "补 PWM、衰减方式、最长连续高边导通与开关节点低电平"
            "刷新窗口后复检")
    return _finding(
        "green", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
        f"桥臂 {label} 自举刷新窗口存在：最长连续高边导通 "
        f"{cont:g}us、开关节点实际低电平刷新 {low:g}us（PWM "
        f"{pwm:g}Hz，占空比 {duty:g}，衰减 {decay}）；按实际连续"
        "导通与刷新窗口判定，不按占空比单独强判；自举电容压降仍需"
        "器件/实测数据核验")


def _check_bootstrap(drv):
    if not isinstance(drv, dict):
        return [_finding(
            "unknown", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
            "缺 motor_driver 声明，桥臂自举拓扑与刷新窗口无可判证据，"
            "结论待确认", "补 motor_driver.bridges 后复检")]
    bridges = drv.get("bridges")
    if isinstance(bridges, dict):
        bridges = [bridges]
    if not isinstance(bridges, list) or not bridges:
        return [_finding(
            "unknown", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
            "缺桥臂清单（motor_driver.bridges），自举刷新无可判证据，"
            "结论待确认", "补 bridges（每桥臂一条）后复检")]
    out = []
    for i, br in enumerate(bridges):
        if not isinstance(br, dict):
            out.append(_finding(
                "unknown", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
                f"bridges[{i}] 不是对象，自举刷新结论待确认",
                "改为对象后复检"))
            continue
        out.append(_one_bridge(i, br))
    return out


def _group_finding(rule_id, item, group, required, missing_msg, ok_msg,
                   extra=""):
    if not isinstance(group, dict):
        return _finding(
            "unknown", rule_id, item,
            f"{missing_msg}（缺整个声明块）；{extra}".strip("；"),
            "补对应字段（仅匿名合成数据）后复检")
    missing = []
    for key in required:
        v = group.get(key)
        if key == "power_scope":
            if _norm(v) not in ("input", "output"):
                missing.append("power_scope(input/output)")
        elif key in ("actual_load", "braking_energy_evidence",
                     "decoupling", "return_path_evidence"):
            if v in (None, "", "unknown", "unverified"):
                missing.append(key)
        else:
            n = _num(v)
            if n is None or n <= 0:
                missing.append(key)
    if missing:
        return _finding(
            "unknown", rule_id, item,
            f"{missing_msg}：缺/非法 {'、'.join(missing)}；{extra}"
            .strip("；"),
            "补齐缺失证据后复检（缺证不得判绿）")
    return _finding("green", rule_id, item, ok_msg)


def _check_evidence(drv):
    out = []
    load = drv.get("load") if isinstance(drv, dict) else None
    note = ""
    if isinstance(load, dict):
        v = _num(load.get("supply_v"))
        p = _num(load.get("rated_power_w"))
        scope = _norm(load.get("power_scope"))
        if v and p and scope == "input":
            note = (f"条件估算：额定输入功率 {p:g}W / {v:g}V = "
                    f"{p / v:.2f}A（仅额定输入条件估算，不代表启动/"
                    "堵转峰值）")
        elif scope in ("output", "mechanical", None, "unknown"):
            note = ("功率口径非输入（输出/机械/未知），不能把 "
                    f"{p:g}W/{v:g}V={p / v:.2f}A 当输入电流（需效率/"
                    "功率因数/输入功率口径）" if v and p else
                    "功率口径未定，不能据 200W 与 24V 直接当输入电流")
    out.append(_group_finding(
        "MOTOR-LOAD", "电机驱动·负载/堵转证据", load,
        ("supply_v", "rated_power_w", "power_scope", "stall_current_a",
         "peak_current_a", "actual_load"),
        "堵转电流、峰值/机械功率与实际负荷缺证，无法确认启动/堵转"
        "与母线瞬态",
        "负载证据齐全：供电/功率口径/堵转/峰值/实际负荷声明齐全"
        "（仍为匿名声明证据）", note))
    copper = drv.get("copper") if isinstance(drv, dict) else None
    out.append(_group_finding(
        "MOTOR-COPPER", "电机驱动·铜/过孔证据", copper,
        ("min_width_mm", "copper_thickness_oz", "via_current_a"),
        "最窄铜段/铜厚/过孔载流缺证，无法确认大电流路径",
        "铜厚、最窄铜段与过孔载流证据齐全"))
    bus = drv.get("bus") if isinstance(drv, dict) else None
    out.append(_group_finding(
        "MOTOR-BUS", "电机驱动·母线/去耦证据", bus,
        ("bulk_cap_uf", "decoupling", "braking_energy_evidence"),
        "母线瞬态吸收/制动能量/去耦缺证，无法确认母线电压尖峰与"
        "能量回馈", "母线储能/去耦与制动能量证据齐全（仍需板级荷载"
        "制动数据核验）"))
    stack = drv.get("stackup") if isinstance(drv, dict) else None
    out.append(_group_finding(
        "MOTOR-STACKUP", "电机驱动·叠层/回流证据", stack,
        ("layers", "return_path_evidence"),
        "真实叠层/回流路径缺证，无法确认大电流回流",
        "叠层与回流路径证据齐全"))
    return out


def check_motor(ir_or_board) -> list[dict]:
    """CG026 匿名合成电机驱动检查组入口（--checks motor）。"""
    board = ir_or_board
    if isinstance(board, dict) and isinstance(board.get("board"), dict):
        board = board["board"]  # 兼容 BoardIR 外壳（匿名 JSON 无）
    drv = _drv(board)
    out = [_check_enable(drv)]
    out.extend(_check_bootstrap(drv))
    out.extend(_check_evidence(drv))
    out.append(_finding(
        "yellow", "MOTOR-SCOPE", "电机驱动·检查边界",
        "本电机驱动检查仅为静态 DRC/证据完整性清单：不能冒充实际功能、"
        "热或电气安全验证；外层铜色/颜色不作为网名或断铜证据，网名"
        "与断铜须来自网表与铜层几何；券判定与电气判定分开（本组"
        "finding coupon_impact 不为 voucher_void）",
        "实际功能/热/安全需实机测试与热分析；券资格另按嘉立创券"
        "规则判定"))
    return out
