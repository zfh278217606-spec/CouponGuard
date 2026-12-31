"""CouponGuard 下单参数（v0.13）。

阻焊颜色/表面处理/层数/板厚是下单选项，不在工程文件里（层数至多
能从工程推断候选）。本模块负责把它们显式收进来，禁止静默默认：

优先级：CLI 参数 > --order-config TOML > 输入文件字段（JSON 输入）
/ 工程推断（工程输入，仅层数有候选）。四项任一缺失都不猜默认值，
由调用方报 ⚪ 灰灯（退出码 3），其余检查照常。

每个参数的来源（溯源）随结果返回，进报告与 --json，评审/复检时
能看出每个值是谁给的。层数与工程候选不一致时报冲突（黄/灰），
但仍按高优先级值判定——下单参数以用户确认为准，冲突只提示核对。

--order-config TOML 格式（顶层键或 [order] 表，二选一混写也认，
同键冲突报错不猜）：

    solder_mask = "black"
    surface_finish = "OSP"
    layers = 2
    board_thickness_mm = 1.6

未知键/错类型/非法值一律报错（调用方退出码 2），不静默忽略——
拼错键名若被忽略，用户会以为参数已生效，是假绿灯的一种。

v0.95：输入文件字段与 CLI/TOML/MCP 同口径校验（板厚合理界
0.05-10.0mm，与 board_thickness 候选同一口径）；输入文件字段
值非法时不采用、不猜默认，ORDER-PARAMS 灰灯（退出码 3），
不再假绿（CG023 残留：原始 −1/0/False/banana/[]/20.1/0.0001
曾全部绿）。
"""
import io, math, stat, unicodedata
from pathlib import Path

# 字段 -> (中文名, CLI 参数名)
FIELDS = {
    "solder_mask": ("阻焊颜色", "--solder-mask"),
    "surface_finish": ("表面处理", "--surface-finish"),
    "layers": ("层数", "--layers"),
    "board_thickness_mm": ("板厚", "--board-thickness"),
}
# TOML/JSON 里可接受的别名键 -> 标准字段
_ALIASES = {"board_thickness": "board_thickness_mm",
            "thickness_mm": "board_thickness_mm"}
# v1.19（dot 15:33）：真实工程/JSON 输入不含的订单补录声明——工程
# 文件里没有 quantity/is_panel/上月实付/发货状态，旧版三入口都拒，
# 真实 .epro 永远拿不到券绿/红结论。CLI > --order-config > 输入文件。
CLAIM_FIELDS = {
    "quantity": ("订单默认片数", "--quantity"),
    "is_panel": ("是否拼板（单片出货=false）", "--is-panel"),
    "prior_month_paid_cny": ("上月 PCB 实付（元）", "--prior-paid"),
    "prior_month_shipped": ("上月订单已发货", "--prior-shipped"),
    "eda_native": ("嘉立创 EDA 原生设计", "--eda-native"),
    "enig_area_ratio": ("沉金面积占比（%）", "--enig-area-ratio"),
    "impedance": ("需要阻抗控制", "--impedance"),
    "via_in_pad": ("盘中孔", "--via-in-pad"),
    # v1.27（dot 16:34 残余）：真实工程提取缺板框宽高时旧版三入口全拒，
    # 人工明知实际尺寸也无法声明；现加独立声明层（不伪造解析、不改
    # 工程原件），来源写入 ORDER-CLAIMS，与板框几何候选冲突由
    # board_outline.candidate_finding 报黄/灰。
    "width_mm": ("板宽（mm）", "--width-mm"),
    "height_mm": ("板高（mm）", "--height-mm"),
}
_CLAIM_ALIASES = {"qty": "quantity", "panels": "is_panel",
                  "width": "width_mm", "board_width_mm": "width_mm",
                  "height": "height_mm", "board_height_mm": "height_mm",
                  "prior_paid": "prior_month_paid_cny",
                  "prior_month_paid": "prior_month_paid_cny",
                  "shipped": "prior_month_shipped",
                  "enig_area": "enig_area_ratio",
                  "impedance_control": "impedance"}
# v0.95：板厚合理界与 board_thickness 候选模块同一口径
# （只挡荒谬值，不冒充工艺限值；免费打样名义档位另见
# rules.toml PCB-THICK-FREE）。此前 0-20mm 界与候选
# 0.05-10mm 不一致：0.0001 三入口绿而候选自身拒。
_THICK_MIN_MM = 0.05
_THICK_MAX_MM = 10.0


def _finite(val):
    try:
        return math.isfinite(val)
    except OverflowError:
        return False  # v0.70：超大整数不崩、按非法参数报错


class OrderConfigError(ValueError):
    """下单参数配置/取值非法，调用方应退出码 2。"""


def _validate(field, val, source_desc):
    """校验单个参数值，返回规范化值；非法抛 OrderConfigError。"""
    label = FIELDS[field][0]
    if field in ("solder_mask", "surface_finish"):
        if not isinstance(val, str) or not val.strip():
            raise OrderConfigError(
                f"{source_desc} 的{label}必须是非空字符串：{val!r}")
        # v0.74：全角 ｂｌａｃｋ/ＥＮＩＧ 归一后判定
        text = unicodedata.normalize("NFKC", val)
        text = "".join(ch for ch in text
                       if ch not in "\u200b\u200c\u200d\ufeff")
        return text.strip()
    if field == "layers":
        if isinstance(val, bool) or not isinstance(val, (int, float)) \
                or not _finite(val) or val != int(val) \
                or not 1 <= val <= 32:
            raise OrderConfigError(
                f"{source_desc} 的层数必须是 1-32 的整数：{val!r}")
        return int(val)
    # board_thickness_mm
    if isinstance(val, bool) or not isinstance(val, (int, float)) \
            or not _finite(val) \
            or not (_THICK_MIN_MM <= val <= _THICK_MAX_MM):
        raise OrderConfigError(
            f"{source_desc} 的板厚必须是 {_THICK_MIN_MM}-"
            f"{_THICK_MAX_MM}mm 的数值（只挡荒谬值，非工艺限值）："
            f"{val!r}")
    return float(val)


def _validate_claim(field, val, source_desc, allow_bool_text=False,
                    strict_int=False):
    """校验订单补录声明字段，返回规范化值；非法抛 OrderConfigError。

    v1.21（dot 16:03）：逐来源类型验证——只有 CLI 允许字符串
    true/false（allow_bool_text）；TOML/MCP 布尔必须是真布尔，
    数量必须是整数（strict_int，5.0/True/0/1 不收）；拒绝 None/
    字符串数字等在来源之间被 Python 相等性吞掉。"""
    label = CLAIM_FIELDS[field][0]
    if field == "quantity":
        ok_types = (int,) if strict_int else (int, float)
        if isinstance(val, bool) or not isinstance(val, ok_types) \
                or not _finite(val) or val != int(val) \
                or not 1 <= val <= 10000:
            raise OrderConfigError(
                f"{source_desc} 的{label}必须是 1-10000 的整数：{val!r}")
        return int(val)
    if field in ("is_panel", "prior_month_shipped", "eda_native",
                 "impedance", "via_in_pad"):
        if isinstance(val, bool):
            return val
        if allow_bool_text and isinstance(val, str):
            s = unicodedata.normalize("NFKC", val).strip().lower()
            if s in ("true", "yes", "1"):
                return True
            if s in ("false", "no", "0"):
                return False
        raise OrderConfigError(
            f"{source_desc} 的{label}必须是 true/false 布尔值"
            f"（不接受 {type(val).__name__}）：{val!r}")
    if field == "enig_area_ratio":
        # v1.22（dot 16:03）：沉金面积声明层——TOML/MCP 只收 0–100
        # 数值；CLI 文本模式另收 "15"/"15%"。
        num = None
        if isinstance(val, bool):
            num = None
        elif isinstance(val, (int, float)) and _finite(val):
            num = float(val)
        elif allow_bool_text and isinstance(val, str):
            s = unicodedata.normalize("NFKC", val).strip()
            s = s.replace("%", "").strip()
            try:
                num = float(s)
            except ValueError:
                num = None
        if num is None or not (0 <= num <= 100):
            raise OrderConfigError(
                f"{source_desc} 的{label}必须是 0-100 的百分比数值：{val!r}")
        return num
    if field in ("width_mm", "height_mm"):
        # v1.27：板框尺寸人工声明——严格数值（拒 bool/字符串/null），
        # 0 < 值 <= 10000mm（只挡荒谬值；10x10cm 免费上限在规则里）。
        if isinstance(val, bool) or not isinstance(val, (int, float)) \
                or not _finite(val) or not (0 < val <= 10000):
            raise OrderConfigError(
                f"{source_desc} 的{label}必须是 0-10000mm 的正数值："
                f"{val!r}")
        return float(val)
    # prior_month_paid_cny
    if isinstance(val, bool) or not isinstance(val, (int, float)) \
            or not _finite(val) or val < 0 or val > 1e9:
        raise OrderConfigError(
            f"{source_desc} 的{label}必须是 0-1e9 的金额（元）：{val!r}")
    return float(val)


def resolve_claim_fields(board, cli=None, config=None, config_path=None,
                         cli_source=None):
    """v1.19：合并订单补录声明（CLI > 配置 > 输入），返回
    (effective_board, provenance)；未提供不改 board；非法抛
    OrderConfigError。只补已提供的字段，不新增灰灯。"""
    cli = cli or {}
    config = config or {}
    out = dict(board)
    prov = {}
    for field, (_label, cli_name) in CLAIM_FIELDS.items():
        if cli.get(field) is not None:
            val = _validate_claim(field, cli[field], f"CLI {cli_name}",
                                  allow_bool_text=True)
            src = cli_source or f"CLI {cli_name}"
        elif config.get(field) is not None:
            val = _validate_claim(
                field, config[field],
                f"下单配置 {config_path}" if config_path else "下单配置")
            src = f"下单配置 {config_path}" if config_path else "下单配置"
        else:
            continue
        out[field] = val
        final_src = src
        entry_prov = {"value": val, "source": final_src}
        if field in ("width_mm", "height_mm"):
            old = board.get(field)
            if old not in (None, "") and old != val:
                # 不静默覆盖：旧值在溯源里显式标出，并记录证据冲突供
                # geometry_conflict_findings 输出黄灯（dot 17:04）
                final_src = f"{src}（覆盖输入文件旧值 {old!r}）"
                entry_prov = {"value": val, "source": final_src,
                              "superseded": old, "conflict": True}
        prov[field] = entry_prov
    return out, prov


def geometry_conflict_findings(prov):
    """v1.30（dot 17:04）：外部宽高声明覆盖输入文件旧值且不一致时，
    除溯源标注外单独报黄灯证据冲突（旧版只改来源字符串无黄灯）。"""
    out = []
    if not isinstance(prov, dict):
        return out
    for field in ("width_mm", "height_mm"):
        p = prov.get(field)
        if not isinstance(p, dict) or not p.get("conflict"):
            continue
        label = CLAIM_FIELDS[field][0]
        val = p.get("value")
        old = p.get("superseded")
        out.append({
            "level": "yellow", "rule_id": "ORDER-GEOMETRY-CONFLICT",
            "item": "板框尺寸声明与输入不一致",
            "detail": f"外部声明 {label}={val:g}mm（{p.get('source')}）"
                      f"覆盖输入文件旧值 {old!r}；两者不一致属证据冲突，"
                      "已按外部声明判定但未静默丢弃旧值，真实板框需核对",
            "advice": "核对实际板框/工程后只保留一个一致来源再复检",
            "coupon_impact": "unknown"})
    return out


def claim_provenance_finding(prov):
    """v1.21（dot 16:03）：把订单补录声明溯源作为可见 finding 输出
    （旧版只存内部 _claim_provenance，报告仅显示旧 4 项下单参数）。"""
    parts = []
    for field, (label, _cli) in CLAIM_FIELDS.items():
        if field not in prov:
            continue
        v = prov[field]["value"]
        if isinstance(v, bool):
            shown = "true" if v else "false"
        elif field == "prior_month_paid_cny":
            shown = f"¥{v:g}"
        elif field in ("width_mm", "height_mm"):
            shown = f"{v:g}mm"
        else:
            shown = str(v)
        parts.append(f"{label}={shown}（{prov[field]['source']}）")
    return {"level": "green", "rule_id": "ORDER-CLAIMS",
            "item": "订单补录声明",
            "detail": "订单补录声明：" + "；".join(parts)
            + "。仅补券适用判定所需订单字段与板框尺寸人工声明，"
            "不改变工程原件或提取数据",
            "advice": "", "coupon_impact": "none", "provenance": prov}


def load_order_config(path):
    """读 --order-config TOML，返回 {field: value}（已校验）。

    文件缺失/损坏/未知键/错类型抛 OrderConfigError，不降级猜测。
    """
    p = Path(path)
    try:
        import tomllib
    except ImportError:
        raise OrderConfigError("当前 Python 无 tomllib（需 3.11+），"
                               "无法读取下单参数配置")
    if p.exists():
        try:
            if not stat.S_ISREG(p.stat().st_mode):
                raise OrderConfigError(
                    f"下单参数配置文件不是普通文件，已拒绝：{p}")
        except OSError as exc:
            raise OrderConfigError(
                f"下单参数配置文件无法读取：{p}（{exc}）")
    try:
        with open(p, "rb") as f:
            raw = f.read(16 * 1024 * 1024 + 1)
        if len(raw) > 16 * 1024 * 1024:
            raise OrderConfigError(
                f"下单参数配置文件超过 16MB 上限，已拒绝：{p}")
        data = tomllib.load(io.BytesIO(raw))
    except OrderConfigError:
        raise
    except FileNotFoundError:
        raise OrderConfigError(f"下单参数配置文件不存在：{p}")
    except Exception as exc:
        raise OrderConfigError(f"下单参数配置文件损坏或无法读取：{p}（{exc}）")
    if not isinstance(data, dict):
        raise OrderConfigError(f"下单参数配置 {p} 顶层必须是表")
    merged = {}
    for scope_name, scope in (("顶层", data), ("[order]", data.get("order"))):
        if scope is None:
            continue
        if not isinstance(scope, dict):
            raise OrderConfigError(f"下单参数配置 {p} 的 {scope_name} 不是表")
        for key, val in scope.items():
            if scope_name == "顶层" and key == "order":
                continue
            field = _ALIASES.get(key, _CLAIM_ALIASES.get(key, key))
            if field not in FIELDS and field not in CLAIM_FIELDS:
                raise OrderConfigError(
                    f"下单参数配置 {p} 有未知键 {key!r}（可用："
                    f"{', '.join(sorted(list(FIELDS) + list(CLAIM_FIELDS)))}），"
                    "拒绝静默忽略")
            # v1.21：先逐键按来源类型验证（TOML 布尔必须真布尔、
            # 整数必须整数），再比较——0 与 false 在 Python 里相等，
            # 旧版先比较后验证导致别名 0 后 false 假绿、反序才报错。
            if field in FIELDS:
                validated = _validate(field, val, f"配置 {p} 的 {key}")
            else:
                validated = _validate_claim(
                    field, val, f"配置 {p} 的 {key}", strict_int=True)
            if field in merged and merged[field] != validated:
                raise OrderConfigError(
                    f"下单参数配置 {p} 中 {field} 在顶层与 [order] "
                    "或别名键间取值冲突，请只保留一处")
            merged[field] = validated
    return merged


def _project_layer_inference(ir):
    """工程层数推断：返回 (exact, lower_bound)。

    exact 只认 LAYER_PHYS 铜层计数（仍是候选，溯源标「工程推断」）；
    实际用到的铜层代码数只是下界（内层平面可能没被任何对象引用），
    不冒充确切层数，只用于冲突检测（下单层数小于下界必有问题）。
    """
    if not isinstance(ir, dict):
        return None, None
    cand = ((ir.get("board") or {}).get("layers_candidate") or {})
    exact = cand.get("layer_phys_copper_count")
    if not (isinstance(exact, int) and not isinstance(exact, bool)
            and 1 <= exact <= 32):
        exact = None
    lower = cand.get("copper_layer_count_lower_bound")
    if not (isinstance(lower, int) and not isinstance(lower, bool)
            and lower >= 1):
        codes = cand.get("epru_copper_layer_codes_used") \
            or cand.get("copper_layer_codes_used")
        lower = len(codes) if isinstance(codes, list) and codes else None
    return exact, lower


def resolve_order_params(board, cli=None, config=None, config_path=None,
                         ir=None, cli_source=None):
    """合并下单参数，返回 (effective_board, provenance, findings)。

    board：check() 输入 dict（JSON 原样或 board_to_check_input 结果）。
    cli/config：{field: value}，None 值视为未提供。
    provenance：{field: {"value": 值或 None, "source": 来源说明}}。
    findings：一条 ORDER-PARAMS 溯源结论（齐全绿/推断黄/缺失灰）
    + 可能的层数冲突条目。effective_board 是 board 的浅拷贝，
    四字段写入胜出值（缺失写 None），原 board 不改。
    CLI/config 取值非法抛 OrderConfigError。
    """
    cli = cli or {}
    config = config or {}
    for field, val in cli.items():
        if val is not None:
            cli[field] = _validate(field, val, f"CLI {FIELDS[field][1]}")
    exact_layers, lower_layers = _project_layer_inference(ir)
    effective = dict(board)
    provenance, missing, inferred, malformed = {}, [], [], []
    for field, (label, cli_name) in FIELDS.items():
        if cli.get(field) is not None:
            value = cli[field]
            source = cli_source or f"CLI {cli_name}"
        elif config.get(field) is not None:
            value = config[field]
            source = f"下单配置 {config_path}" if config_path else "下单配置"
        elif field == "layers" and ir is not None and exact_layers:
            value, source = exact_layers, "工程推断（LAYER_PHYS 铜层计数）"
            inferred.append(field)
        elif field == "board_thickness_mm":
            # v1.26（dot 16:34）：同板 thickness 别名冲突（如
            # board_thickness_mm=1.6 与 thickness_mm=0.8 并存）旧版
            # 静默取首个判绿；现逐别名校验后比较，冲突即灰不采用。
            _present_thk = [k for k in ("board_thickness_mm",
                                        "thickness_mm", "board_thickness")
                            if k in board]
            _null_thk = [k for k in _present_thk
                         if board.get(k) is None]
            aliases = [(k, board.get(k)) for k in _present_thk
                       if board.get(k) not in (None, "")]
            if aliases and _null_thk:
                # v1.30（dot 17:04）：显式 null 别名与有效数值别名并存
                # （如 board_thickness_mm=null 与 thickness_mm=1.6）旧版
                # 忽略 null 取数值判绿，语义不明；现按别名冲突灰、不采用。
                shown_null = "、".join(f"{k}=null" for k in _null_thk)
                shown_val = "、".join(f"{k}={v!r}" for k, v in aliases)
                malformed.append((
                    field,
                    f"输入文件板厚别名语义冲突：{shown_null} 与 "
                    f"{shown_val} 并存，无法确定哪项为准，拒绝猜测"))
                value, source = None, "输入文件（板厚别名 null 与数值并存，未采用）"
            elif not aliases:
                value, source = None, "缺失（未提供，不猜默认值）"
                missing.append(field)
            else:
                norm_vals, alias_err = [], None
                for k, rv in aliases:
                    try:
                        v = _validate(field, rv, f"输入文件 {k}")
                    except OrderConfigError as exc:
                        alias_err = str(exc)
                        break
                    if v not in norm_vals:
                        norm_vals.append(v)
                if alias_err is not None:
                    malformed.append((field, alias_err))
                    if len(aliases) == 1:
                        # 单别名非法：保留原值与旧溯源口径（v0.95 兼容）
                        value = aliases[0][1]
                        source = "输入文件（值非法，未采用）"
                    else:
                        value = None
                        source = "输入文件（板厚别名含非法值，未采用）"
                elif len(norm_vals) > 1:
                    shown = "、".join(f"{k}={rv!r}" for k, rv in aliases)
                    malformed.append((
                        field,
                        f"输入文件板厚别名冲突：{shown} 取值不同，"
                        "拒绝猜测取哪个"))
                    value, source = None, "输入文件（板厚别名冲突，未采用）"
                else:
                    value = norm_vals[0]
                    keys = "/".join(k for k, _ in aliases)
                    source = "输入文件" if keys == "board_thickness_mm" \
                        else f"输入文件（{keys}）"
        else:
            raw = board.get(field)
            if raw is not None and raw != "":
                # v0.95：输入文件字段与 CLI/TOML/MCP 同口径校验。
                # 非法值不采用也不猜默认（原值保留进溯源便于定位），
                # ORDER-PARAMS 记灰灯；曾 −1/0/False/banana/[]/20.1
                # 原始板厚全部 ORDER-PARAMS 绿、免费判定 true。
                try:
                    value = _validate(field, raw, "输入文件")
                except OrderConfigError as exc:
                    malformed.append((field, str(exc)))
                    value, source = raw, "输入文件（值非法，未采用）"
                else:
                    source = "输入文件"
            else:
                value, source = None, "缺失（未提供，不猜默认值）"
                missing.append(field)
        effective[field] = value
        if field == "board_thickness_mm" and value is None \
                and aliases:
            # v1.26：别名冲突未采用时清掉残留别名键，防下游券/规则
            # 回读 thickness_mm=0.8 把冲突板重新判绿。
            for _ak in ("thickness_mm", "board_thickness"):
                if _ak in effective:
                    effective[_ak] = None
        provenance[field] = {"value": value, "source": source}
    malformed_fields = {f for f, _ in malformed}

    def _desc(field):
        p = provenance[field]
        val = p["value"]
        if field in malformed_fields:
            shown = str(val)
            if len(shown) > 40:
                shown = shown[:37] + "..."
            shown += "（非法）"
        else:
            shown = f"{val:g}mm" if field == "board_thickness_mm" \
                and isinstance(val, (int, float)) \
                and not isinstance(val, bool) else \
                f"{val}层" if field == "layers" and val is not None else \
                str(val) if val is not None else "缺失"
        return f"{FIELDS[field][0]}={shown}（{p['source']}）"

    summary = "；".join(_desc(f) for f in FIELDS)
    findings = []
    if missing or malformed:
        parts = []
        if missing:
            names = "、".join(FIELDS[f][0] for f in missing)
            parts.append(f"下单参数缺失：{names}")
        if malformed:
            parts.append("输入文件下单参数值非法："
                         + "；".join(r for _, r in malformed))
        findings.append({
            "level": "unknown", "rule_id": "ORDER-PARAMS",
            "item": "下单参数",
            "detail": f"{'；'.join(parts)}。{summary}。"
                      "缺失/非法项不猜默认值，相关结论待确认",
            "advice": "用 --solder-mask/--surface-finish/--layers/"
                      "--board-thickness 或 --order-config 补齐/改正后复检",
            "coupon_impact": "unknown", "provenance": provenance})
    elif inferred:
        findings.append({
            "level": "yellow", "rule_id": "ORDER-PARAMS",
            "item": "下单参数",
            "detail": f"{summary}。层数为工程推断值，下单前请与"
                      "下单页选项核对",
            "advice": "确认层数后可用 --layers 显式指定",
            "coupon_impact": "unknown", "provenance": provenance})
    else:
        findings.append({
            "level": "green", "rule_id": "ORDER-PARAMS",
            "item": "下单参数",
            "detail": f"下单参数齐全：{summary}",
            "advice": "", "coupon_impact": "none",
            "provenance": provenance})

    # 层数冲突：胜出值来自 CLI/配置/输入而与工程候选不一致时提示；
    # 判定仍按胜出值（下单以用户确认为准），冲突不静默吞掉。
    layers = provenance["layers"]["value"]
    layers_src = provenance["layers"]["source"]
    if isinstance(layers, int) and not isinstance(layers, bool) \
            and "layers" not in malformed_fields \
            and not layers_src.startswith("工程推断"):
        if lower_layers and layers < lower_layers:
            findings.append({
                "level": "unknown", "rule_id": "ORDER-LAYERS-CONFLICT",
                "item": "层数与工程不一致",
                "detail": f"下单层数 {layers} 层（{layers_src}）小于工程"
                          f"实际用到的铜层数下界 {lower_layers}，"
                          "工程不可能装进该层数，待确认",
                "advice": "核对工程层叠与下单层数后复检",
                "coupon_impact": "unknown"})
        elif exact_layers and layers != exact_layers:
            findings.append({
                "level": "yellow", "rule_id": "ORDER-LAYERS-CONFLICT",
                "item": "层数与工程不一致",
                "detail": f"下单层数 {layers} 层（{layers_src}）与工程推断"
                          f" {exact_layers} 层（LAYER_PHYS 铜层计数）不一致，"
                          "已按下单值判定",
                "advice": "下单前核对层叠设置与下单选项是否一致",
                "coupon_impact": "unknown"})
    return effective, provenance, findings
