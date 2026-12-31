"""CouponGuard 匿名合成电机驱动诊断切片（CG026，v1.25）。

定位：`--checks motor` 可选检查组，只处理调用方显式提供的
`board["motor_driver"]` 匿名合成声明，不读取第三方截图、身份、
私信或私有工程；用于回答「静态 DRC/证据清单能说什么、不能说什么」。
所有结论带输入证据与缺项；缺证一律灰灯，不把缺证当不存在，也不把
静态检查冒充实际功能、热或电气安全。

规则（CG026 匿名需求 B–E 小切片，A 图片/非工程 ZIP 拒绝已在 v1.20）：
- MOTOR-EN-DEFAULT：驱动器型号/有效使能极性/实际装配/复位默认
  禁能。已核型号表 IR2104（v1.29 更正，dot 17:01 P0）：SD 为
  低电平关断 / 高电平使能（Infineon 数据手册第 4 页 SD 内部下拉，
  第 5 页 Figure 1/3 SD 带反相线，下降沿后 HO/LO 关闭；阈值
  VSD,TH+ 3V / VSD,TH- 0.8V），开路时内部下拉 → 默认关断（禁能）。
  * 缺型号/缺装配或引脚映射证据/极性未知或与已核极性不一致 →
    灰灯，禁止据 SD 引脚名猜；
  * MCU 复位高阻 + 外部上拉（SD 高=使能）→ 黄灯：该复位/上电
    窗口未证明硬件禁能，且不能由此断定电机运动；复位高阻且无
    上拉（无外部件/下拉）→ 内部下拉默认关断，绿灯（静态声明）；
  * 测量声明只从 enable.disable_evidence 读取，窗口须覆盖声明的
    复位/上电时长。与外层声明冲突或证据不完整时不得回退到静态
    绿灯。通过只说明用户声明符合检查条件，未独立实测。
  * 复位窗口 MCU 输出低或外部下拉拉低 → 关断有效绿灯；输出高
    → 黄灯未证明硬件禁能；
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
import re

KNOWN_DRIVERS = {
    "IR2104": {
        "pin": "SD",
        # v1.29（dot 17:01 P0）：旧版误把 SD 当 active_high shutdown /
        # default_open enabled，方向完全相反。Infineon 原厂数据手册
        # 第 4 页 SD 内部下拉、第 5 页 Figure 1/3 SD 带反相线（下降沿
        # 后 HO/LO 关闭）：低电平关断、高电平使能；开路经内部下拉为
        # 低 → 默认关断。
        "shutdown_polarity": "active_low",
        "enable_level": "high",
        "shutdown_level": "low",
        "default_open": "disabled",
        "source": "Infineon IR2104 数据手册第 4 页（SD 内部下拉）与"
                  "第 5 页 Figure 1/3（SD 带反相线，下降沿后 HO/LO "
                  "关闭；低电平关断、高电平使能）；VSD,TH+ 3V / "
                  "VSD,TH- 0.8V",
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
        try:
            return float(v) if math.isfinite(v) else None
        except OverflowError:  # JSON 整数可能超出浮点范围
            return None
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
    """MOTOR-EN-DEFAULT：IR2104 SD 低电平关断 / 高电平使能（v1.29）。"""
    if not isinstance(drv, dict):
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            "缺 motor_driver 匿名合成声明，驱动器型号/有效使能极性/"
            "复位默认禁能无可判证据，结论待确认",
            "按文档补 motor_driver 字段（仅匿名合成数据）后复检")
    # v1.62（dot 23:03 Q68 父层7）：已知禁能测量/反证字段只能放在
    # enable.disable_evidence（或 enable 内对应字段）；错放在
    # motor_driver 父层不能忽略，否则父层 measured:false / 高脉冲 /
    # 复位时长等反证会被静态绿无视。
    misplaced = sorted(set(drv.keys()) & {
        "disable_evidence", "measured", "reset_or_power_up_ms",
        "high_pulse", "mcu_reset_pin_state", "reset_state",
        "proven_disable_during_reset", "max_voltage_v",
        "low_threshold_v", "window_start_ms", "window_end_ms",
        "method", "probe"})
    if misplaced:
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"motor_driver 父层出现已知禁能测量/反证字段 {misplaced!r}；"
            "这些字段必须放在 enable.disable_evidence（或 enable 内"
            "对应声明），错放父层不能忽略，已撤销父层局部绿，复位窗口禁能待确认",
            "把测量/反证字段移入 enable.disable_evidence 并核对原始记录")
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
    # v1.34（dot 17:31/17:32/17:34）：enable.pin 必须精确映射到原厂
    # SD 引脚；缺 pin 或 pin='IN' 等其它引脚一律灰（旧版忽略 pin，
    # 拿 IN 的低电平也判 SD 硬件禁能绿，属安全误导）。
    pin_norm = _norm(en.get("pin"))
    if pin_norm != "sd":
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"enable.pin 缺失或不是原厂 SD 关断引脚（当前 "
            f"{en.get('pin')!r}）；{model} 仅 SD（{facts['pin']}）"
            "具有低电平关断/高电平使能语义，其它引脚不能映射为"
            "硬件禁能证据，结论待确认",
            "补 enable.pin='SD' 并核对实际引脚映射后复检")
    pol = _norm(en.get("polarity"))
    if pol is None or pol in ("unknown", "unverified"):
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            "缺有效使能极性证据（polarity），禁止按引脚名猜极性，"
            "结论待确认", "补 polarity（如 active_low）后复检")
    if pol not in ("active_low", "active_low_shutdown"):
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"声明极性 {pol!r} 与已核 {model} 事实不一致（{model} "
            f"{facts['pin']} 低电平关断/高电平使能、内部下拉开路默认"
            "关断），不得据 SD 名字猜，结论待确认",
            "按数据手册把 polarity 改为 active_low 后复检")
    reset_state = _norm(en.get("mcu_reset_pin_state")) or "unknown"
    if reset_state in ("highz", "high_impedance", "floating", "hi_z"):
        reset_state = "high_z"
    ext = _norm(en.get("external_pull")) or "unknown"
    # v1.34（dot 17:31/17:32/17:34）：枚举严格校验，未知/任意字符串
    # （如 gibberish）不再落入 low/high 的宽松分支判绿。
    _RESET_ENUM = {"high_z", "low", "high", "unknown"}
    _PULL_ENUM = {"none", "pull_up", "pull_down", "open_drain",
                  "open_drain_release", "unknown"}
    if reset_state not in _RESET_ENUM:
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"mcu_reset_pin_state 枚举非法（{en.get('mcu_reset_pin_state')!r}），"
            "须为 high_z/low/high，复位窗口实际电平无法确认，结论待确认",
            "改为 high_z/low/high 后复检")
    if ext not in _PULL_ENUM:
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"external_pull 枚举非法（{en.get('external_pull')!r}），"
            "须为 none/pull_up/pull_down（开漏/未知单列灰），"
            "外部上下拉证据无法确认，结论待确认",
            "改为 none/pull_up/pull_down 后复检")
    proven = en.get("proven_disable_during_reset")
    if "proven_disable_during_reset" in en and not isinstance(proven, bool):
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"proven_disable_during_reset 必须是 true/false 布尔值"
            f"（不接受 {type(proven).__name__}：{proven!r}），复位窗口"
            "禁能结论待确认", "改为 true/false 后复检")
    # 测量字段只能放在 disable_evidence 内，不能跨层挑选有利值。
    allowed = {"pin", "polarity", "mcu_reset_pin_state", "external_pull",
               "proven_disable_during_reset", "disable_evidence"}
    extra = [key for key in en if key not in allowed]
    if proven is not True:
        static = _static_enable(model, facts, reset_state, ext)
        # 保留已有风险警告。仅在没有额外证据或未定义字段时沿用静态绿灯。
        if static["level"] != "green" or (not extra and "disable_evidence" not in en):
            return static
    if extra:
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"enable 含未定义的同级字段 {extra!r}，无法排除与 "
            "disable_evidence 的冲突，复位窗口禁能待确认",
            "核对原始记录，只在 enable.disable_evidence 中填写测量声明")
    if proven is True:
        if reset_state == "high" or ext == "pull_up":
            return _finding(
                "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
                "禁能声明自相矛盾：proven_disable_during_reset=true "
                "声称整个窗口 SD 被拉低（关断），但复位引脚状态 "
                f"{reset_state!r}、外部上下拉 {ext!r} 中至少一项为高/"
                "上拉（IR2104 SD 高电平使能），结论待确认",
                "核对复位窗口实际电平后复检")
        if ext in ("open_drain", "open_drain_release", "unknown") \
                or reset_state == "unknown":
            return _finding(
                "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
                "禁能通过结论撤销：declared proven_disable_during_reset"
                f"=true 但外部上下拉为 {ext!r}、复位引脚状态 "
                f"{reset_state!r}（开漏释放/未知不保证整个窗口 SD 被"
                "拉低），复位窗口禁能结论撤回，待确认",
                "补整个上电/复位窗口 SD 保持低电平的独立证据后复检")
    ev_norm, ev_err = _enable_evidence_check(en.get("disable_evidence"))
    if ev_err:
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"disable_evidence 无法证明整个复位窗口 SD 保持低电平。{ev_err}。"
            "结论待确认，不声称实测禁能",
            "补结构化证据（method=oscilloscope/示波器/probe=SD/"
            "window_start_ms<=0/window_end_ms 覆盖 reset_or_power_up_ms/"
            "max_voltage_v/low_threshold_v"
            "≤0.8/high_pulse=false）后复检")
    if proven is not True:
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            "已提供 disable_evidence，但 proven_disable_during_reset "
            "为 false 或缺失，不能据静态电平判定整个复位窗口禁能",
            "核对复位窗口实测记录与禁能声明是否一致")
    return _finding(
        "green", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
        f"复位/上电窗口禁能通过：{model} {facts['pin']} 低电平关断"
        f"（高电平使能），结构化证据（用户声明，非独立实测）表明"
        f"所声明窗口 SD 被拉低"
        f"（method={ev_norm['method']}，probe={ev_norm['probe']}，"
        f"窗口 {ev_norm['window_start_ms']}–{ev_norm['window_end_ms']}ms"
        f"（声明复位/上电时长 {ev_norm['reset_or_power_up_ms']}ms），"
        f"max={ev_norm['max_voltage_v']}V ≤ 阈值 "
        f"{ev_norm['low_threshold_v']}V，high_pulse=false；"
        f"窗口覆盖声明时长但非独立实测；"
        f"外部上下拉/复位引脚状态 {ext}/{reset_state} 不撤销该证据，"
        "非完整硬件安全认证）")


def _static_enable(model, facts, reset_state, ext):
    # ① MCU 复位高阻：SD 默认经内部下拉为低（关断）；外部上拉会
    # 把 SD 拉高变为使能 → 未证明硬件禁能（黄灯，风险记录）。
    if reset_state == "high_z":
        if ext == "pull_up":
            return _finding(
                "yellow", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
                f"MCU 复位高阻但 SD 经外部上拉为高：{model} {facts['pin']}"
                " 高电平使能（低电平关断），该复位/上电窗口未证明硬件"
                "禁能；这不能据此断定电机运动（实际运动还取决于 IN、"
                "自举与实际装配），风险已记录不被其它未知项掩盖",
                "去掉 SD 外部上拉、改为外部下拉到 GND，或给出整个窗口"
                " SD 被拉低的独立证据后复检")
        if ext in ("none", "pull_down"):
            return _finding(
                "green", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
                f"MCU 复位高阻且 SD 无外部上拉（external_pull={ext}）："
                f"{model} {facts['pin']} 内部下拉，低电平关断，开路"
                "默认关断（disabled），该复位/上电窗口硬件禁能成立"
                "（静态声明证据，不等于实机验证）")
        return _finding(
            "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"MCU 复位高阻但外部上下拉证据为 {ext!r}（开漏释放/未知"
            "不能确认 SD 在复位窗口的实际电平；依赖内部下拉强度"
            "待确认），结论待确认",
            "补外部上拉/下拉实际装配证据或整个窗口独立电平证据后复检")
    if reset_state == "low":
        if ext == "pull_up":
            return _finding(
                "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
                "复位窗口 MCU 输出低（关断）与外部上拉（使能）电平"
                "冲突并存，实际电平待确认",
                "确认上下拉强度/复位引脚驱动能力后复检")
        if ext in ("open_drain", "open_drain_release", "unknown"):
            return _finding(
                "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
                f"复位窗口 MCU 输出低，但外部上下拉为 {ext!r}（开漏释放/"
                "未知），复位窗口实际电平与驱动冲突无法确认，结论待确认",
                "补外部上下拉实际装配证据后复检")
        return _finding(
            "green", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"复位窗口 MCU 输出低电平到 SD（{model} {facts['pin']} 低="
            "关断），该窗口硬件禁能成立（仅静态声明，未验证实机波形）")
    if reset_state == "high":
        if ext == "pull_down":
            return _finding(
                "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
                "复位窗口 MCU 输出高（使能）与外部下拉到地（关断）"
                "电平冲突并存，实际电平待确认",
                "确认驱动强度/上下拉后复检")
        if ext in ("open_drain", "open_drain_release", "unknown"):
            return _finding(
                "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
                f"复位窗口 MCU 输出高，但外部上下拉为 {ext!r}（开漏释放/"
                "未知），复位窗口实际电平无法确认，结论待确认",
                "补外部上下拉实际装配证据后复检")
        return _finding(
            "yellow", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
            f"MCU 复位窗口输出高电平到 SD（{model} {facts['pin']} 高="
            "使能），该窗口未证明硬件禁能；不能由此断定电机运动",
            "改为复位窗口输出低/外部下拉到地后复检")
    return _finding(
        "unknown", "MOTOR-EN-DEFAULT", "电机驱动·使能默认禁能",
        f"复位窗口电平（mcu_reset_pin_state={reset_state!r}）与外部"
        f"上下拉（external_pull={ext!r}）证据不足，复位默认禁能结论"
        "待确认", "补复位引脚状态与外部上下拉后复检")


_KNOWN_DECAY = {"fast", "slow", "mixed", "fast_decay", "slow_decay",
                "mixed_decay", "synchronous", "asynchronous", "sync",
                "async", "freewheel", "active_freewheel",
                "diode_freewheel"}
_INDEP_SUPPLY = ("independent", "isolated", "aux", "auxiliary", "独立")


def _one_bridge(name, br):
    label = _text(name) or _text(br.get("name")) or "?"
    if "independent_high_side_supply" in br \
            and not isinstance(br.get("independent_high_side_supply"), bool):
        return _finding(
            "unknown", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
            f"桥臂 {label} independent_high_side_supply 必须是布尔值"
            f"（不接受 {br.get('independent_high_side_supply')!r}），"
            "高侧供电方式待确认", "改为 true/false 后复检")
    indep_flag = br.get("independent_high_side_supply")
    supply = _norm(br.get("high_side_supply"))
    # 独立高侧电源与 bootstrap 声明矛盾：不静默取布尔值判绿（旧版
    # 只要 independent_high_side_supply=true 就绿，即使同时写
    # bootstrap / 零刷新窗口也绿）。
    if indep_flag is True and supply == "bootstrap":
        return _finding(
            "unknown", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
            f"桥臂 {label} 高侧供电声明矛盾："
            "independent_high_side_supply=true 但 "
            "high_side_supply=bootstrap，自举刷新结论待确认",
            "只保留一种高侧供电方式后复检")
    if indep_flag is False and supply in _INDEP_SUPPLY:
        return _finding(
            "unknown", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
            f"桥臂 {label} 高侧供电声明矛盾："
            "independent_high_side_supply=false 但 "
            f"high_side_supply={supply!r}，自举刷新结论待确认",
            "只保留一种高侧供电方式后复检")
    if indep_flag is True or (indep_flag is None
                              and supply in _INDEP_SUPPLY):
        return _finding(
            "green", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
            f"桥臂 {label} 为独立高侧电源（阴性对照），不受自举刷新"
            "约束，本项不构成限制（不因占空比判红）")
    if supply != "bootstrap":
        return _finding(
            "unknown", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
            f"桥臂 {label} 高侧供电方式未声明或无法识别"
            f"（high_side_supply={supply!r}），自举刷新结论待确认",
            "改为 bootstrap 或 independent（并给布尔标记一致）后复检")
    pwm = _num(br.get("pwm_freq_hz"))
    duty = _num(br.get("duty"))
    decay = _norm(br.get("decay_mode"))
    cont = _num(br.get("high_side_continuous_on_us"))
    low = _num(br.get("switch_node_low_refresh_us"))
    req = _num(br.get("refresh_low_min_us"))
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
    if low is not None and isinstance(req, float) and req > 0 \
            and low < req - 1e-12:
        return _finding(
            "red", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
            f"桥臂 {label} 开关节点低电平刷新窗口 {low:g}us 小于要求 "
            f"{req:g}us（最长连续高边导通 "
            f"{cont if cont is not None else '未知'}us，衰减方式 "
            f"{decay}），自举刷新不足（已证实风险优先于缺证灰灯）",
            "降低最长连续高边导通/提高刷新窗口或改独立高侧供电后复检")
    missing = []
    invalid = []
    if pwm is None or pwm <= 0:
        missing.append("pwm_freq_hz")
    if duty is None or not (0 < duty < 1):
        missing.append("duty")
    if decay is None or decay in ("unknown", "unverified"):
        missing.append("decay_mode")
    elif decay not in _KNOWN_DECAY:
        invalid.append(f"decay_mode={decay!r}（不在已知衰减方式）")
    if cont is None or cont <= 0:
        missing.append("high_side_continuous_on_us")
    if low is None or low < 0:
        missing.append("switch_node_low_refresh_us")
    if req is None or req <= 0:
        # v1.29（dot 17:02）：缺/负 refresh_low_min_us 旧版不查直接
        # 绿；现缺失或 <=0 非法 → 灰（不能当已满足刷新要求）。
        invalid.append("refresh_low_min_us（缺失或 <=0）")
    if missing or invalid:
        parts = []
        if missing:
            parts.append(f"缺/非法 {'、'.join(missing)}")
        if invalid:
            parts.append(f"非法 {'、'.join(invalid)}")
        return _finding(
            "unknown", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
            f"桥臂 {label} 自举刷新证据不足：{'；'.join(parts)}；仅按"
            "90% 占空比不足以强判（不能仅凭占空比判红/判绿），未知"
            "PWM/衰减方式或最长连续高边导通/开关节点实际低电平刷新"
            "窗口/刷新下限要求时结论待确认",
            "补 PWM、已知衰减方式、最长连续高边导通、开关节点低电平"
            "刷新窗口与 refresh_low_min_us（>0）后复检")
    return _finding(
        "green", "MOTOR-BOOTSTRAP", "电机驱动·自举刷新",
        f"桥臂 {label} 自举刷新窗口存在：最长连续高边导通 "
        f"{cont:g}us、开关节点实际低电平刷新 {low:g}us ≥ 要求 "
        f"{req:g}us（PWM {pwm:g}Hz，占空比 {duty:g}，衰减 {decay}）；"
        "按实际连续导通与刷新窗口判定，不按占空比单独强判；自举"
        "电容压降仍需器件/实测数据核验")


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


_EVIDENCE_KEYS = ("actual_load", "braking_energy_evidence",
                  "decoupling", "return_path_evidence")
_BAD_EVIDENCE_WORDS = {"unknown", "unverified", "false", "no", "none",
                       "n/a", "na", "null", "未", "无", "未知", "未验证",
                       "未测", "没有", "尚未", "无效"}


def _evidence_text_ok(v):
    """v1.29（dot 17:02）：证据字段严格类型/语义——只收布尔 true 或
    非空肯定描述字符串；拒绝 false/[]/数字/None 及 no/unknown/未测
    等否定或未知文本。"""
    if v is True:
        return True
    if not isinstance(v, str):
        return False
    s = v.strip()
    low = s.lower()
    if not s or low in _BAD_EVIDENCE_WORDS:
        return False
    if low.startswith(("no ", "not ", "none", "unknown", "unverified",
                       "尚未", "没有", "未", "无")):
        return False
    return True


def _enable_evidence_check(ev):
    """v1.38（dot 18:01 P1/安全假绿）：proven_disable_during_reset 的
    独立证据必须是结构化声明，不得再由关键词+数字的文本形态断言
    整个窗口实测禁能。返回 (normalized, error)。

    结构（除 measured 外均必填）：
      method: 测量手段，仅接受 oscilloscope/示波器（v1.44：
    unknown/未测/simulation/not measured/multimeter 全部拒绝灰灯）
      probe: 测点，必须为 SD（VCC/motor 等其它测点拒绝）
      reset_or_power_up_ms: 声明的复位/上电时长，必须大于零
      window_start_ms / window_end_ms: 须覆盖从零到上述时长的窗口
      measured: 若填写则只接受布尔值 true
      max_voltage_v: 窗口内 SD 最大电压（V）
      low_threshold_v: 判低阈值（V），须 >0 且不高于 IR2104
        数据手册 VSD,TH- 0.8V
      high_pulse: 布尔，窗口内是否出现高脉冲；true 直接拒绝
    最大电压超阈值/超 0.8V、高脉冲、测点非 SD、窗口未覆盖、
    字段缺失或文本/数字/任意字符串一律不判绿且不声称实测。
    """
    if not isinstance(ev, dict):
        return None, (
            "disable_evidence 须为结构化对象（method/probe/"
            "window_start_ms/window_end_ms/max_voltage_v/"
            "low_threshold_v/high_pulse/reset_or_power_up_ms），文本无法核证整个窗口"
            "实测禁能")
    allowed_keys = {"method", "probe", "window_start_ms",
                    "window_end_ms", "max_voltage_v",
                    "low_threshold_v", "high_pulse",
                    "reset_or_power_up_ms", "measured"}
    extra_keys = sorted(set(ev.keys()) - allowed_keys)
    if extra_keys:
        return None, (
            "结构化证据含未定义/未定版字段 "
            f"{extra_keys}，不能以未知字段暗示已覆盖实际复位/上电"
            "过程，结论待确认")
    if "measured" in ev and ev.get("measured") is not True:
        return None, (
            f"结构化证据 measured={ev.get('measured')!r} 非 true"
            "（明确未测量/声明不算实测波形），不得判绿")
    method = _text(ev.get("method"))
    if not method:
        return None, "结构化证据缺 method（测量手段）"
    # v1.44（dot 18:31 P1）：method 仅非空校验会把 unknown/未测/
    # simulation/not measured/multimeter 当有效波形测量手段判绿。
    # 只有示波器可证明窗口内最大电压/无高脉冲；其余保守灰灯。
    if _norm(method) not in ("oscilloscope", "示波器"):
        return None, (
            f"结构化证据 method={ev.get('method')!r} 不是示波器波形测量"
            "（仅接受 oscilloscope/示波器；unknown/未测/simulation/"
            "not measured/multimeter 不能证明窗口内最大电压与无高脉冲）")
    probe = _norm(ev.get("probe"))
    if probe != "sd":
        return None, (
            f"结构化证据测点 probe={ev.get('probe')!r} 不是原厂 SD"
            "（VCC/电机电压等其它测点不能证明 SD 禁能）")
    ws, we = _num(ev.get("window_start_ms")), _num(ev.get("window_end_ms"))
    if ws is None or we is None:
        return None, "结构化证据缺有效数值窗口 window_start_ms/window_end_ms"
    if ws >= we:
        return None, f"结构化证据窗口起点 {ws}ms 不早于终点 {we}ms"
    if ws > 0:
        return None, (
            f"结构化证据窗口 {ws}–{we}ms 未从 0ms 前覆盖复位/上电起点"
            "（仅开机后窗口不能证明复位/上电过程）")
    rp = _num(ev.get("reset_or_power_up_ms"))
    if rp is None:
        return None, (
            "结构化证据缺显式 reset_or_power_up_ms（实际复位/上电"
            "时长声明；0–3ms 只是固定范例，不能代替实际时长）")
    if rp <= 0:
        return None, (
            f"结构化证据 reset_or_power_up_ms={rp}ms 须为正")
    if we < rp:
        return None, (
            f"结构化证据窗口 {ws}–{we}ms 未覆盖声明的实际复位/上电"
            f"时长 {rp}ms，不能证明整个窗口 SD 被拉低")
    vmax = _num(ev.get("max_voltage_v"))
    vth = _num(ev.get("low_threshold_v"))
    if vmax is None or vth is None:
        return None, (
            "结构化证据缺有效数值 max_voltage_v/low_threshold_v")
    if vmax < 0:
        return None, f"结构化证据 max_voltage_v={vmax}V 非法（负值）"
    if vth <= 0:
        return None, f"结构化证据 low_threshold_v={vth}V 须为正"
    if vth > 0.8:
        return None, (
            f"结构化证据低阈值 {vth}V 高于 IR2104 数据手册 VSD,TH- "
            "0.8V，不能把高电平判为关断")
    if vmax > vth or vmax > 0.8:
        return None, (
            f"结构化证据最大电压 {vmax}V 超过低阈值 {vth}V/手册 "
            "VSD,TH- 0.8V，窗口内明确高电平或矛盾，不得判绿")
    hp = ev.get("high_pulse")
    if not isinstance(hp, bool):
        return None, "结构化证据 high_pulse 须为 true/false 布尔值（有无高脉冲待确认）"
    if hp is True:
        return None, (
            f"结构化证据报告窗口内存在高脉冲（max={vmax}V，"
            f"阈值={vth}V），明确高电平/矛盾不得判绿")
    return ({"method": method, "probe": "SD", "window_start_ms": ws,
             "window_end_ms": we, "max_voltage_v": vmax,
             "low_threshold_v": vth, "high_pulse": False,
             "reset_or_power_up_ms": rp}, None)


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
            if not isinstance(v, str) or _norm(v) not in ("input",
                                                           "output"):
                missing.append("power_scope(input/output)")
        elif key in _EVIDENCE_KEYS:
            if not _evidence_text_ok(v):
                missing.append(f"{key}(true 或非空肯定证据描述)")
        elif key == "layers":
            if isinstance(v, bool) or not isinstance(v, int) \
                    or not (1 <= v <= 32):
                missing.append("layers(1-32 整数)")
        else:
            n = _num(v)
            if n is None or n <= 0:
                missing.append(key)
    if missing:
        return _finding(
            "unknown", rule_id, item,
            f"{missing_msg}：缺/非法 {'、'.join(missing)}；{extra}"
            .strip("；"),
            "补齐缺失证据后复检（缺证/类型非法不得判绿）")
    return _finding("green", rule_id, item, ok_msg)


def _check_evidence(drv):
    out = []
    load = drv.get("load") if isinstance(drv, dict) else None
    note = ""
    if isinstance(load, dict):
        v = _num(load.get("supply_v"))
        p = _num(load.get("rated_power_w"))
        scope = _norm(load.get("power_scope"))
        if v is not None and p is not None and v > 0 and p > 0 \
                and scope == "input":
            note = (f"条件估算：额定输入功率 {p:g}W / {v:g}V = "
                    f"{p / v:.2f}A（仅额定输入条件估算，不代表启动/"
                    "堵转峰值）")
        elif scope in ("output", "mechanical", None, "unknown"):
            note = ("功率口径非输入（输出/机械/未知），不能把 "
                    f"{p:g}W/{v:g}V={p / v:.2f}A 当输入电流（需效率/"
                    "功率因数/输入功率口径）"
                    if v is not None and p is not None and v > 0 and p > 0
                    else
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
        "实际功能/热/安全需实机测试与热分析；本组绿灯仅为匿名声明"
        "静态检查，未实机验证，不用于实际硬件安全决策；券资格另按"
        "嘉立创券规则判定"))
    return out
