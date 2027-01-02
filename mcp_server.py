#!/usr/bin/env python3
"""CouponGuard MCP Server（v0.6 原型，v0.15 接下单参数与盘中孔几何，
v0.20 check_board 结果带 cost_breakdown 不能白嫖清单，
v0.29 check_board 接 coupon 券种参数）。

纯 Python 标准库实现的 JSON-RPC over stdio（逐行 JSON），
供 AI Agent 调用 CouponGuard 检查。工具：
- check_board：入参 board（板子参数 dict）或 path（JSON 文件 /
  .eprj3 工程路径），可选 mode / checks / bill；下单参数
  solder_mask/surface_finish/layers/board_thickness_mm 可顶层传
  或放 order_params 对象（v0.15，与 CLI 同口径：缺失灰灯不猜
  默认值、溯源进结果、枚举非法 isError）；pads/vias 几何
  （board dict 或工程 IR）自动做盘中孔判定；coupon 券种
  （v0.29，与 CLI --coupon 同口径：id/中文名/别名可解析，
  不认识的券种 isError，按所选券判定适用/不适用/待确认，
  finding 并入报告与费用清单，cost_breakdown 带 coupon_type）
- explain_rule：按 rule_id 返回 rules.toml 中的规则条目
- list_rules：列出全部规则摘要

错误分工：协议级错误走 JSON-RPC error（未知方法 -32601、
非法参数 -32602、解析失败 -32700）；工具执行错误走结果内容
isError=true。日志一律走 stderr，不污染 stdout 协议流。

协议版本：SUPPORTED_PROTOCOL_VERSIONS 为当前已知版本列表，
待与 MCP 官方规范核对后定版；initialize 时客户端版本在
支持列表内则用其版本，否则回退到本端最新支持版本（握手
兼容降级），不因版本不一致直接拒绝。
"""
import argparse, json, os, stat, sys, unicodedata
from pathlib import Path

# v0.9 硬化：单行请求上限（防超大行吃内存）；path 参数只允许
# 白名单根目录内（默认当前工作目录 + 本文件目录，--allow-root
# 或环境变量 COUPONGUARD_MCP_ROOTS 追加），符号链接解析后判定，
# ../ 与绝对路径穿越一律明确拒绝。
MAX_REQUEST_CHARS = 1_000_000
MAX_INPUT_BYTES = 128 * 1024 * 1024

# 待与 MCP 官方规范核对：当前按已知版本列出，新版发布后在此追加。
SUPPORTED_PROTOCOL_VERSIONS = ["2025-06-18", "2025-03-26", "2024-11-05"]
SERVER_INFO = {"name": "couponguard", "version": "1.104.0"}

# 下单参数枚举（v0.15）：与 couponguard 已知颜色/工艺表同口径。
# 显式传入的枚举外值是调用方拼写/取值错误，isError 明确拒绝；
# board dict/输入文件内的未知值仍按原语义灰灯待确认（向后兼容）。
_MASK_ENUM = ["green", "black", "red", "blue", "yellow", "white",
              "purple", "matte black", "matte green",
              "绿", "绿色", "黑", "黑色", "哑光黑", "哑黑", "哑黑色", "红", "红色",
              "蓝", "蓝色", "黄", "黄色", "白", "白色", "紫", "紫色"]
_FINISH_ENUM = ["OSP", "ENIG", "HASL", "ENEPIG",
                "沉金", "化金", "喷锡", "有铅喷锡", "无铅喷锡", "抗氧化"]
_ORDER_FIELDS = ("solder_mask", "surface_finish", "layers",
                 "board_thickness_mm")

_TOOLS = [
    {
        "name": "check_board",
        "description": "检查一块板子的免费打样工艺风险（红黄绿灰中文报告）。"
                       "传 board（板子参数 dict）或 path（JSON 文件或 "
                       ".eprj3 工程路径）二选一；可选 mode=pcb_only、"
                       "checks=[erc,power,dfm,trace,panel,silkscreen,"
                       "advanced,mech,pour,motor]（pour 含铺铜孤岛/地回流，"
                       "几何未定版恒灰灯；erc 含继电器续流/ULN COM/"
                       "控制脚悬空）、bill=true 附 SMT 账单。"
                       "下单参数 solder_mask/surface_finish/layers/"
                       "board_thickness_mm 顶层或 order_params 对象传入"
                       "（缺失报灰灯不猜默认值，溯源进 order_params 结果）；"
                       "board/IR 带 pads/vias 几何时自动判定盘中孔。"
                       "coupon 传所选嘉立创券种（osp/enig/general/"
                       "color_silkscreen/lcsc/smt/3d_print/cnc/event，"
                       "中文名/别名亦可，与 CLI --coupon 同口径）："
                       "按券判定适用/不适用/待确认，不认识的券种报错；"
                       "不传则不做券种匹配。"
                       "结果带 cost_breakdown：free_possible 纯白嫖判定 + "
                       "non_free_items 不能白嫖清单（价格未官方核对为 "
                       "unknown，加多少钱去嘉立创官网计价器核）+ "
                       "unknown_items + summary_for_ai。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "board": {"type": "object",
                          "description": "板子参数：width_mm/height_mm/layers/"
                                         "solder_mask/surface_finish/components 等"},
                "path": {"type": "string",
                         "description": "板子参数 JSON 文件或工程路径（.eprj3/.epru/.epro 等）"},
                "mode": {"type": "string", "enum": ["smt_econ", "pcb_only"]},
                "checks": {"type": "array", "items": {"type": "string",
                           "enum": ["erc", "power", "dfm", "trace",
                                                   "panel", "silkscreen",
                                                   "advanced", "mech",
                                                   "pour", "motor"]}},
                "line_width_screen": {"type": "boolean",
                    "description": "独立原生单段名义线宽筛查（局部来源，不代替DRC/下单）"},
                "line_width_profile": {"type": "string",
                    "enum": ["jlc-cn-fr4-4l-1oz-nominal"],
                    "description": "明确选择假设普通FR-4四层1oz名义比较，与line_width_screen=true同用"},
                "bill": {"type": "boolean",
                         "description": "是否附 SMT 准入与费用账单"},
                "official_drc_json": {
                    "type": ["object", "array", "string"],
                    "description": "嘉立创 EDA 官方 DRC 结果 JSON（对象/数组）或 JSON 文件路径。"
                                   "不支持 KiCad 原生报告。"
                                   "文件路径受 --allow-root/COUPONGUARD_MCP_ROOTS 白名单约束，"
                                   "与 CLI --official-drc-json 同口径，结果并入 findings"
                                   "（v1.41；MCP schema 缺此参数曾只能真实拒绝）"},
                "coupon": {"type": "string",
                           "description": "所选嘉立创券种 id（osp/enig/"
                                          "general/color_silkscreen/lcsc/"
                                          "smt/3d_print/cnc/event）或"
                                          "中文名/别名（如 沉金券）；"
                                          "与 CLI --coupon 同口径，"
                                          "不认识的券种 isError"},
                "source_outline_material": {"type": "string",
                    "description": "源名义板框尺寸局部筛查的明确板材场景（仅FR-4已核）；不替代实际板材或券资格"},
                "coupon_expiry": {"type": "string",
                                  "description": "所选券到期日 YYYY-MM-DD"
                                                 "（须与 coupon 一起传，"
                                                 "与 CLI --coupon-expiry"
                                                 " 同口径）"},
                "solder_mask": {"type": "string",
                                "enum": _MASK_ENUM,
                                "description": "下单阻焊颜色（下单选项，不在工程文件里）"},
                "surface_finish": {"type": "string",
                                   "enum": _FINISH_ENUM,
                                   "description": "下单表面处理（下单选项，不在工程文件里）"},
                "layers": {"type": "integer", "minimum": 1, "maximum": 32,
                           "description": "下单层数"},
                "board_thickness_mm": {"type": "number",
                                       "minimum": 0.05, "maximum": 10,
                                       "description": "下单板厚（mm）；合理界 0.05-10mm（只挡荒谬值），免费打样范围 0.8-1.6mm / 4、6 层仅 1.6mm 另见规则"},
                "quantity": {"type": "integer", "minimum": 1,
                             "maximum": 10000,
                             "description": "订单默认片数（v1.19 订单补录："
                                            "path 工程输入不含片数；免费券 5 片）"},
                "is_panel": {"type": "boolean",
                             "description": "是否拼板（v1.19 订单补录：单片出货 "
                                            "false）"},
                "prior_month_paid_cny": {"type": "number", "minimum": 0,
                                         "description": "上月 PCB 实付金额（元，"
                                                        "通用券门槛 ≥¥20；v1.19 订单补录）"},
                "prior_month_shipped": {"type": "boolean",
                                        "description": "上月 PCB 实付订单是否已发货"
                                                       "（通用券门槛；v1.19 订单补录）"},
                "eda_native": {"type": "boolean",
                               "description": "是否嘉立创 EDA 原生设计（v1.19 订单补录）"},
                "enig_area_ratio": {"type": "number", "minimum": 0,
                                    "maximum": 100,
                                    "description": "沉金面积占整板百分比 0-100（v1.22 声明层；沉金券要求 ≤20）"},
                "impedance": {"type": "boolean",
                              "description": "是否需要阻抗控制（v1.22 声明层：免费打样不支持）"},
                "via_in_pad": {"type": "boolean",
                               "description": "是否有盘中孔（v1.22 声明层：2/4 层不在免费券范围）"},
                "width_mm": {"type": "number", "exclusiveMinimum": 0,
                             "maximum": 10000,
                             "description": "板框宽度人工声明（mm；v1.27 独立来源写入 ORDER-CLAIMS，不伪造工程解析；与板框几何候选冲突报黄/灰）"},
                "height_mm": {"type": "number", "exclusiveMinimum": 0,
                              "maximum": 10000,
                              "description": "板框高度人工声明（mm；v1.27 同上）"},
                "order_params": {
                    "type": "object",
                    "description": "下单参数对象（与顶层字段等价，"
                                   "同字段两处取值冲突报错）",
                    "properties": {
                        "solder_mask": {"type": "string", "enum": _MASK_ENUM},
                        "surface_finish": {"type": "string",
                                           "enum": _FINISH_ENUM},
                        "layers": {"type": "integer",
                                   "minimum": 1, "maximum": 32},
                        "board_thickness_mm": {"type": "number",
                                               "minimum": 0.05,
                                               "maximum": 10},
                        "quantity": {"type": "integer", "minimum": 1,
                                     "maximum": 10000},
                        "is_panel": {"type": "boolean"},
                        "prior_month_paid_cny": {"type": "number",
                                                 "minimum": 0},
                        "prior_month_shipped": {"type": "boolean"},
                        "eda_native": {"type": "boolean"},
                        "enig_area_ratio": {"type": "number",
                                            "minimum": 0,
                                            "maximum": 100},
                        "impedance": {"type": "boolean"},
                        "via_in_pad": {"type": "boolean"},
                        "width_mm": {"type": "number",
                                     "exclusiveMinimum": 0,
                                     "maximum": 10000},
                        "height_mm": {"type": "number",
                                      "exclusiveMinimum": 0,
                                      "maximum": 10000},
                    },
                    "additionalProperties": False,
                },
            },
        },
    },
    {
        "name": "review_assembly",
        "description": "离线装配局部一致性审查（DNP/BOM/CPL/MPN），"
                       "输入匿名 JSON 对象；release_allowed 恒 false，"
                       "只作预制造审查提示，不代替全板放行。",
        "inputSchema": {
            "type": "object",
            "properties": {"data": {"type": "object",
                                    "description": "装配审查输入对象"}},
            "required": ["data"],
        },
    },
    {
        "name": "review_mpn",
        "description": "离线 MPN 身份审查（批准 vs 实际 MPN/厂商/功能/封装），"
                       "输入匿名 JSON 对象；release_allowed 恒 false。",
        "inputSchema": {
            "type": "object",
            "properties": {"data": {"type": "object",
                                    "description": "MPN 审查输入对象"}},
            "required": ["data"],
        },
    },
    {
        "name": "explain_rule",
        "description": "按 rule_id 返回 rules.toml 中的完整规则条目"
                       "（阈值/文案/券影响/来源）。",
        "inputSchema": {
            "type": "object",
            "properties": {"rule_id": {"type": "string"}},
            "required": ["rule_id"],
        },
    },
    {
        "name": "list_rules",
        "description": "列出 rules.toml 全部规则摘要（rule_id/标题/券影响）。",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _norm_text(val):
    """标识符归一（v0.74）：NFKC 全角转半角、去零宽/BOM，
    checks/mode/枚举与 CLI 同口径。"""
    text = unicodedata.normalize("NFKC", str(val))
    return "".join(ch for ch in text
                   if ch not in "\u200b\u200c\u200d\ufeff")


def _safe_repr(val):
    """畸形参数安全展示：超大整数 repr 曾崩溃（v0.76）。"""
    if isinstance(val, int) and not isinstance(val, bool) \
            and abs(val) >= 10 ** 15:
        return "<超大整数>"
    if isinstance(val, str):
        return repr(val[:80])
    if isinstance(val, (list, dict, tuple, set)):
        return f"<{type(val).__name__} len={len(val)}>"
    return repr(val)[:80]


def _log(msg):
    text = str(msg).encode("utf-8", "replace").decode("utf-8")
    text = "".join(" " if ch in "\t\r\n" else
                   "�" if ord(ch) < 0x20 or 0x7F <= ord(ch) < 0xA0
                   else ch for ch in text)
    print(f"[couponguard-mcp] {text}", file=sys.stderr)


def _result(req_id, result):
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id,
            "error": {"code": code, "message": message}}


def _tool_text(payload, is_error=False):
    text = payload if isinstance(payload, str) else json.dumps(
        payload, ensure_ascii=False, indent=2)
    # v0.18：孤代理替换，防 stdout 协议流 write 崩溃断连
    text = text.encode("utf-8", "replace").decode("utf-8")
    return {"content": [{"type": "text", "text": text}],
            "isError": is_error}


def _allowed_roots(allowed_roots=None):
    roots = [Path.cwd(), Path(__file__).resolve().parent]
    env = os.environ.get("COUPONGUARD_MCP_ROOTS", "")
    roots += [Path(x) for x in env.split(os.pathsep) if x]
    if allowed_roots:
        roots += [Path(x) for x in allowed_roots]
    out = []
    for r in roots:
        try:
            out.append(r.resolve())
        except OSError:
            pass
    return out


def _load_board_from_path(path_str, allowed_roots=None):
    """返回 (board, ir 或 None)；失败抛 ValueError。
    路径解析（符号链接）后必须落在白名单根目录内。"""
    import couponguard
    path = Path(path_str)
    try:
        resolved = path.resolve()
    except OSError as exc:
        raise ValueError(f"路径无法解析：{path_str}（{exc}）")
    if not any(resolved.is_relative_to(root)
               for root in _allowed_roots(allowed_roots)):
        raise ValueError(
            f"路径不在允许范围内，已拒绝：{path_str}"
            "（用 --allow-root 或 COUPONGUARD_MCP_ROOTS 追加工程目录）")
    path = resolved
    if not path.exists():
        raise ValueError(f"路径不存在：{path_str}")
    if not path.is_dir() and not stat.S_ISREG(path.stat().st_mode):
        raise ValueError(
            f"路径不是普通文件（FIFO/设备等），已拒绝：{path_str}")
    if path.is_dir() or path.suffix.lower() in (
            ".eprj3", ".epcb2", ".esch2", ".epan2",
            ".epru", ".epro", ".epro2", ".eprj2"):
        import eprj3_parser
        ir = eprj3_parser.parse_project(path)
        return eprj3_parser.board_to_check_input(ir), ir
    if path.stat().st_size > MAX_INPUT_BYTES:
        raise ValueError("输入 JSON 超过 128MB 上限，拒绝解析")
    with open(path, "rb") as fb:
        raw = fb.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("输入 JSON 超过 128MB 上限，拒绝解析")
    # v1.20（CG026）：图片/压缩包/PDF 等二进制输入友好拒绝，不把
    # codec 异常原样抛给调用方
    _kind = couponguard.detect_binary_input(raw[:4096], path.suffix)
    if _kind and not raw.lstrip(b"\xef\xbb\xbf \t\r\n")[:1] in (
            b"{", b"["):
        raise ValueError(couponguard.non_json_input_message(
            _kind, path.suffix))
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        _k = couponguard.detect_binary_input(b"", path.suffix) or "二进制文件"
        raise ValueError(couponguard.non_json_input_message(
            _k, path.suffix))
    board = json.loads(
        text, parse_constant=lambda v: (_ for _ in ()).throw(
            ValueError(f"非标准 JSON 常量 {v}")),
        object_pairs_hook=couponguard._reject_duplicate_json_keys)
    if not isinstance(board, dict):
        raise ValueError("板子参数 JSON 顶层必须是对象")
    return board, None


def _extract_order_params(args):
    """提取 MCP 下单参数，返回 {field: value}；非法抛 ValueError。

    顶层四字段与 order_params 对象等价；同字段两处都有且取值不同
    报错不猜；order_params 未知键报错（拼错键名静默忽略=假绿灯）；
    solder_mask/surface_finish 枚举外值报错；layers/板厚范围校验
    复用 order_params。未提供的字段不出现在结果里（缺失灰灯）。
    """
    import order_params
    nested = args.get("order_params")
    if nested is not None and not isinstance(nested, dict):
        raise ValueError("order_params 必须是对象")
    nested = nested or {}
    _allowed = tuple(_ORDER_FIELDS) + tuple(order_params.CLAIM_FIELDS)
    unknown = [k for k in nested if k not in _allowed]
    if unknown:
        raise ValueError(
            f"order_params 有未知键 {unknown}（可用："
            f"{', '.join(_allowed)}），拒绝静默忽略")
    def _norm_source(field, val, src):
        # v1.26（dot 16:34）：逐来源严格类型验证后再比较——顶层
        # layers=1 与嵌套 order_params layers=true、板厚 1.0 与 true
        # 曾因 Python 1==True / 1.0==True 被吞成相等并假绿。
        if field == "solder_mask":
            norm = _norm_text(val).strip().lower() \
                if isinstance(val, str) else None
            if norm not in _MASK_ENUM:
                raise ValueError(
                    f"MCP {src} solder_mask 枚举非法：{_safe_repr(val)}"
                    f"（可选：{'/'.join(_MASK_ENUM)}）")
            return norm
        if field == "surface_finish":
            norm = _norm_text(val).strip() \
                if isinstance(val, str) else None
            if norm is not None and norm.upper() in _FINISH_ENUM:
                norm = norm.upper()
            if norm not in _FINISH_ENUM:
                raise ValueError(
                    f"MCP {src} surface_finish 枚举非法：{_safe_repr(val)}"
                    f"（可选：{'/'.join(_FINISH_ENUM)}）")
            return norm
        return order_params._validate(field, val, f"MCP {src} {field}")

    out = {}
    for field in _ORDER_FIELDS:
        vals = []
        for src, container in (("顶层", args), ("order_params", nested)):
            if field not in container:
                continue
            raw = container[field]
            if raw is None:
                raise ValueError(
                    f"下单参数 {field}（{src}）不接受 null，请显式给值"
                    "或省略该键")
            vals.append((src, _norm_source(field, raw, src)))
        if not vals:
            continue
        first = vals[0][1]
        for src, v in vals[1:]:
            if v != first:
                raise ValueError(
                    f"下单参数 {field} 顶层与 order_params 取值冲突"
                    f"（{_safe_repr(first)} vs {_safe_repr(v)}），"
                    "请只保留一处")
        out[field] = first
    return out


def _extract_claim_fields(args):
    """v1.19：提取 MCP 订单补录声明（quantity/is_panel/
    prior_month_paid_cny/prior_month_shipped/eda_native），顶层与
    order_params 对象等价，冲突/非法抛 ValueError。
    v1.21（dot 16:03）：逐来源严格类型验证后再比较——布尔只收
    真 bool（0/1/null/"true" 不收），数量只收 int；明确冲突拒绝。"""
    import order_params
    nested = args.get("order_params")
    if nested is not None and not isinstance(nested, dict):
        raise ValueError("order_params 必须是对象")
    nested = nested or {}
    out = {}
    for field in order_params.CLAIM_FIELDS:
        vals = []
        for src, container in (("顶层", args), ("order_params", nested)):
            if field not in container:
                continue
            raw = container[field]
            if raw is None:
                raise ValueError(
                    f"订单声明 {field}（{src}）不接受 null，请显式给"
                    "true/false 或数值")
            vals.append((src, order_params._validate_claim(
                field, raw, f"MCP {src} {field}", strict_int=True)))
        if not vals:
            continue
        first = vals[0][1]
        for src, v in vals[1:]:
            if v != first:
                raise ValueError(
                    f"订单声明 {field} 顶层与 order_params 取值冲突"
                    f"（{_safe_repr(first)} vs {_safe_repr(v)}），请只保留一处")
        out[field] = first
    return out


def _reject_json_const(v):
    raise ValueError(f"非标准 JSON 常量 {v}")


def _load_official_drc_arg(val, allowed_roots=None):
    """v1.41：MCP official_drc_json 参数加载。对象/数组直接返回；
    字符串按 CLI 同口径读 JSON 文件，路径解析后必须落在允许根目录
    内、普通文件、<=128MB，拒绝非标准 JSON 常量。
    顶层仅对象/数组，文件拒绝重复键。内联和文件由 DRC 桥统一校验数值。
    null 不因 args.get 为 None 被跳过，标量/字符串/null 均 isError。"""
    import couponguard
    if isinstance(val, (dict, list)):
        return val
    if not isinstance(val, str) or not val.strip():
        raise ValueError(
            "official_drc_json 必须是 JSON 对象/数组或非空文件路径字符串")
    path = Path(val)
    try:
        resolved = path.resolve()
    except OSError as exc:
        raise ValueError(f"路径无法解析：{val}（{exc}）")
    if not any(resolved.is_relative_to(root)
               for root in _allowed_roots(allowed_roots)):
        raise ValueError(
            f"官方 DRC JSON 路径不在允许范围内，已拒绝：{val}"
            "（用 --allow-root 或 COUPONGUARD_MCP_ROOTS 追加目录）")
    if not resolved.exists():
        raise ValueError(f"路径不存在：{val}")
    if not stat.S_ISREG(resolved.stat().st_mode):
        raise ValueError(f"路径不是普通文件（FIFO/设备等），已拒绝：{val}")
    if resolved.stat().st_size > MAX_INPUT_BYTES:
        raise ValueError("官方 DRC JSON 超过 128MB 上限，拒绝解析")
    with open(resolved, "rb") as fb:
        raw = fb.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("官方 DRC JSON 超过 128MB 上限，拒绝解析")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"官方 DRC JSON 编码非 UTF-8：{exc}")
    try:
        obj = json.loads(
            text, parse_constant=_reject_json_const,
            object_pairs_hook=couponguard._reject_duplicate_json_keys)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"官方 DRC JSON 解析失败：{exc}")
    if not isinstance(obj, (dict, list)):
        raise ValueError("官方 DRC JSON 顶层必须是对象或数组（null/标量拒绝）")
    return obj


def _call_check_board(args, rules_path, allowed_roots=None):
    import couponguard
    if not isinstance(args, dict):
        return _tool_text("check_board 参数必须是对象", is_error=True)
    # 券种（v0.29，与 CLI --coupon 同口径）：id/中文名/别名解析，
    # 不认识的券种明确报错（CLI 退出码 2，MCP isError），不静默
    # 忽略假绿；未传 coupon 则不做券种匹配，coupon_type 为 None。
    # v0.78：顶层未知键明确报错（拼错 checks/coupon
    # 曾静默忽略=假绿，与 order_params 未知键同纪律）；
    # coupon_expiry 无 coupon 同样不静默吞。
    import order_params as _op
    _known = {"board", "path", "mode", "checks", "bill",
              "official_drc_json",
              "coupon", "coupon_expiry", "order_params", "source_outline_material",
              "line_width_screen", "line_width_profile",
              *_ORDER_FIELDS, *_op.CLAIM_FIELDS}
    _unknown = [k for k in args if k not in _known]
    if _unknown:
        return _tool_text(
            f"check_board 有未知参数 {_safe_repr(_unknown)}"
            f"（可用：{', '.join(sorted(_known))}），"
            "拒绝静默忽略", is_error=True)
    if "line_width_screen" in args and type(args["line_width_screen"]) is not bool:
        return _tool_text("line_width_screen 必须是布尔值", is_error=True)
    if "line_width_profile" in args and (args.get("line_width_screen") is not True
            or args["line_width_profile"] != "jlc-cn-fr4-4l-1oz-nominal"):
        return _tool_text("line_width_profile 需匹配普通FR-4四层1oz假设且 line_width_screen=true",
                          is_error=True)
    if "coupon_expiry" in args and args.get("coupon") is None:
        return _tool_text(
            "coupon_expiry 需与 coupon 一起传"
            "（单独传不会做到期判定）", is_error=True)
    coupon_type = None
    if args.get("coupon") is not None:
        try:
            import coupons as _coupons
        except ImportError:
            return _tool_text(
                "找不到 coupons.py：coupon 需要它与 "
                "mcp_server.py 同目录", is_error=True)
        coupon_type = _coupons.resolve_coupon_type(args["coupon"])
        if coupon_type is None:
            return _tool_text(
                f"coupon 不认识的券种：{_safe_repr(args['coupon'])}"
                f"（可选 {', '.join(_coupons.coupon_ids())}，"
                "中文名/别名亦可）", is_error=True)
    # v0.80：组合参数形态畸形不静默忽略——mode=""/0/
    # False 曾默认 smt_econ、checks=""/0/False 曾当没传
    # 检查组、path=123/board="garbage" 与另一来源并传
    # 曾被吞、bill="garbage" 曾当 True。显式传了就须
    # 形态合法（None 仍按未传）。
    if args.get("board") is not None \
            and not isinstance(args["board"], dict):
        return _tool_text("board 必须是对象", is_error=True)
    if args.get("path") is not None \
            and not (isinstance(args["path"], str)
                     and args["path"].strip()):
        return _tool_text("path 必须是非空字符串",
                          is_error=True)
    if args.get("bill") is not None \
            and not isinstance(args["bill"], bool):
        return _tool_text("bill 必须是布尔值", is_error=True)
    official = None
    # v1.44：显式存在即校验，null 不得因 args.get 为 None 被当未传
    if "official_drc_json" in args:
        try:
            import drc_bridge
            raw = _load_official_drc_arg(
                args["official_drc_json"], allowed_roots)
            official = drc_bridge.normalize_official_findings(
                raw, strict_json=True, for_merge=True)
        except Exception as exc:
            return _tool_text(f"官方 DRC 结果 JSON 读取失败：{exc}",
                              is_error=True)
    board, ir = None, None
    if isinstance(args.get("board"), dict) \
            and isinstance(args.get("path"), str) and args["path"]:
        return _tool_text(
            "board 与 path 二选一（同时传曾静默只用 board，"
            "path 被忽略）", is_error=True)
    if isinstance(args.get("board"), dict):
        board = args["board"]
    elif isinstance(args.get("path"), str) and args["path"]:
        try:
            board, ir = _load_board_from_path(args["path"], allowed_roots)
        except Exception as exc:
            return _tool_text(f"读取输入失败：{exc}", is_error=True)
    else:
        return _tool_text("check_board 需要 board（dict）或 path（字符串）",
                          is_error=True)
    line_width_review = None
    if args.get("line_width_screen") is True:
        import source_nominal_width_review
        # Re-resolve and enforce the same authorized input roots. Never
        # consume a JSON board as BoardIR or follow an embedded receipt path.
        native_path = None
        if ir is not None and isinstance(args.get("path"), str):
            try:
                resolved = Path(args["path"]).resolve()
                if any(resolved.is_relative_to(root)
                       for root in _allowed_roots(allowed_roots)):
                    native_path = resolved
            except OSError:
                pass
        line_width_review = source_nominal_width_review.review_project(
            native_path, ir, args.get("line_width_profile"))
        line_width_text = source_nominal_width_review.format_review(line_width_review)
    if args.get("mode") is not None \
            and not isinstance(args["mode"], str):
        return _tool_text(
            f"mode 非法：{_safe_repr(args['mode'])}"
            "（可选 smt_econ/pcb_only）", is_error=True)
    mode = args.get("mode")
    mode = _norm_text(mode).strip().lower() \
        if isinstance(mode, str) else "smt_econ"
    if mode not in ("smt_econ", "pcb_only"):
        return _tool_text(
            f"mode 非法：{_safe_repr(mode)}（可选 smt_econ/pcb_only）",
                          is_error=True)
    checks = args.get("checks")
    if checks is None:
        checks = []
    # v0.72：与 CLI 同口径大小写/空白归一 + 重复组去重
    # （重复组曾整组 findings 重复）；非法仍 isError
    # v0.76：条目非字符串（嵌套 list/dict 不可哈希、
    # 超大整数）曾在去重/报错格式化时崩溃，先校验
    if not isinstance(checks, list) or any(
            not isinstance(name, str) for name in checks):
        return _tool_text(
            "checks 必须是字符串数组（可选 erc,power,dfm,trace,"
            "panel,silkscreen,advanced,mech,pour,motor）",
            is_error=True)
    checks = list(dict.fromkeys(
        _norm_text(name).strip().lower() for name in checks))
    if any(name not in ("erc", "power", "dfm", "trace", "panel",
                        "silkscreen", "advanced", "mech", "pour",
                        "motor")
           for name in checks):
        return _tool_text(
            f"checks 不认识的检查：{_safe_repr(checks)}"
            "（可选 erc,power,dfm,trace,panel,silkscreen,"
            "advanced,mech,pour,motor）",
            is_error=True)
    # 下单参数：MCP 参数 > 输入文件字段，工程铜层计数仅供核对，
    # 缺失灰灯不猜默认值，溯源进结果；枚举/取值非法 isError。
    try:
        mcp_order = _extract_order_params(args)
    except Exception as exc:
        return _tool_text(f"下单参数错误：{exc}", is_error=True)
    import order_params
    try:
        board, provenance, order_findings = \
            order_params.resolve_order_params(
                board, cli=mcp_order, ir=ir,
                cli_source="MCP check_board 参数")
    except order_params.OrderConfigError as exc:
        return _tool_text(f"下单参数错误：{exc}", is_error=True)
    try:
        mcp_claim = _extract_claim_fields(args)
        board, claim_prov = order_params.resolve_claim_fields(
            board, cli=mcp_claim, cli_source="MCP check_board 参数")
    except Exception as exc:
        return _tool_text(f"订单声明错误：{exc}", is_error=True)
    if claim_prov:
        board["_claim_provenance"] = claim_prov
        order_findings.append(
            order_params.claim_provenance_finding(claim_prov))
        order_findings.extend(
            order_params.geometry_conflict_findings(claim_prov))
    board["_order_provenance"] = provenance
    ruleset = couponguard.load_rules(rules_path)
    findings = couponguard.check(
        board, mode=couponguard.scoped_check_mode(mode, coupon_type),
        rules=ruleset)
    if not ruleset["error"]:
        findings = order_findings + findings
        # 盘中孔几何判定（v0.15，与 CLI v0.13 同口径）：IR/board 带
        # pads/vias 时圆心距判定；无几何输入保持原语义。
        try:
            import via_in_pad
            geometry = via_in_pad.check_via_in_pad(
                ir if ir is not None else board, layers=board.get("layers"))
            findings = via_in_pad.merge_via_findings(findings, geometry)
        except Exception as exc:  # 几何异常降灰灯，不崩不假绿
            findings.append({
                "level": "unknown", "rule_id": "PCB-VIA-IN-PAD",
                "item": "盘中孔（几何判定）",
                "detail": f"盘中孔几何判定异常（{exc}），结论待确认",
                "advice": "修复 pads/vias 数据后复检",
                "coupon_impact": "unknown"})
    if ir is not None and not ruleset["error"]:
        import eprj3_parser
        parse_finding = eprj3_parser.parse_warning_finding(ir)
        if parse_finding:
            findings.append(parse_finding)
        metadata_finding = eprj3_parser.legacy_device_footprint_default_finding(ir)
        if metadata_finding:
            findings.append(metadata_finding)
    if not ruleset["error"]:
        for name in checks:
            try:
                module = __import__(name)
                findings.extend(getattr(module, f"check_{name}")(
                    ir if ir is not None else board))
            except Exception as exc:
                findings.append({
                    "level": "unknown", "rule_id": f"{name.upper()}-CHECK-ERR",
                    "item": f"{name} 检查",
                    "detail": f"{name} 检查执行异常（{exc}），结论待确认",
                    "advice": "修复输入数据后复检",
                    "coupon_impact": "unknown"})
    if official is not None and not ruleset["error"]:
        try:
            findings = drc_bridge.merge_official_findings(findings, official)
        except Exception as exc:
            findings.append({
                "level": "unknown", "rule_id": "OFFICIAL-DRC-ERR",
                "item": "官方 DRC",
                "detail": f"官方 DRC 聚合异常（{exc}），待确认",
                "advice": "核对官方结果后复检",
                "coupon_impact": "unknown"})
    if coupon_type and not ruleset["error"]:
        findings = couponguard.filter_for_coupon(findings, coupon_type)
        # 券种匹配（v0.29，与 CLI v0.28 同口径）：按所选券判定
        # 适用/不适用/待确认，finding 并入报告与费用清单
        # （红=此券不适用，SMT 券借 SMT-* 红线判定）。
        try:
            _board = dict(board)
            if "coupon_expiry" in args:
                # CG022：显式空值也参与校验，冲突走灰灯。
                _board = _coupons.merge_expiry(
                    _board, args["coupon_expiry"])
            findings.append(_coupons.match_coupon(
                _board, coupon_type, findings=findings, rules=ruleset))
        except Exception as exc:  # 匹配异常降灰灯，不崩不假绿
            findings.append({
                "level": "unknown", "rule_id": "COUPON-MATCH-ERR",
                "item": "券种匹配",
                "detail": f"券种匹配异常（{exc}），适用性待确认",
                "advice": "核对券种与下单参数后复检",
                "coupon_impact": "unknown"})
    # Independent local size evidence after coupon matching, same CLI path.
    if not ruleset["error"]:
        import nominal_outline_review
        nominal_finding = nominal_outline_review.finding(
            ir, board, coupon_type, ruleset, args.get("source_outline_material"))
        if nominal_finding:
            findings.append(nominal_finding)
    bill = None
    if args.get("bill"):
        import billing
        bill = billing.assess_smt(board, findings, rules=ruleset)
    # 不能白嫖的部分（v0.20）：AI 直接读 cost_breakdown 判断
    # 改版消除还是去官网计价器核加多少钱；价格未核对 unknown。
    import cost_breakdown as _cb
    breakdown = _cb.build_cost_breakdown(
        findings, bill=bill, coupon_type=coupon_type)
    payload = {
        "report": couponguard.report(board, findings,
                                     rules_version=ruleset["version"],
                                     cost_breakdown=breakdown,
                                     line_width_review=line_width_review),
        "findings": findings,
        "cost_breakdown": breakdown,
        # 所选券种标准 id（未传 coupon 为 None），与
        # cost_breakdown.coupon_type 一致，供 AI 判断换券/改版
        "coupon_type": coupon_type,
        "rules_version": ruleset["version"],
        # 下单参数溯源：每项值+来源（MCP 参数/输入文件/缺失）
        "order_params": provenance,
        "has_red": any(f["level"] == "red" for f in findings),
        # 灰灯状态不丢：调用方不得只看 has_red 把待确认当通过
        "has_unknown": any(f["level"] == "unknown" for f in findings),
        "verdict": ("red" if any(f["level"] == "red" for f in findings)
                    else "unknown" if any(
                        f["level"] == "unknown" for f in findings)
                    else "yellow" if any(
                        f["level"] == "yellow" for f in findings)
                    else "green" if findings else "unknown"),
        # v1.31（dot 14:46「MCP 缺同结构 extraction」）：工程输入透传
        # 与 CLI --json 同结构提取统计（含 by_type/rate/records/
        # denominator），JSON 输入为 None 不冒充已提取；非准确率。
        "extraction": couponguard.extraction_summary(ir),
    }
    if bill is not None:
        payload["bill"] = bill
    if line_width_review is not None:
        payload["line_width_review"] = line_width_review
        payload["report"] += "\n" + line_width_text
        payload["base_verdict"] = payload["verdict"]
        payload["base_has_unknown"] = payload["has_unknown"]
        if line_width_review.get("overall_status") == "unknown":
            payload["has_unknown"] = True
            if payload["verdict"] != "red":
                payload["verdict"] = "unknown"
    return _tool_text(payload)


def _call_review_assembly(args, rules_path, allowed_roots=None):
    import assembly_review
    data = args.get("data") if isinstance(args, dict) else None
    if not isinstance(data, dict):
        return _tool_text("review_assembly 需要 data 对象", is_error=True)
    return _tool_text(assembly_review.review_assembly(data))


def _call_review_mpn(args, rules_path, allowed_roots=None):
    import mpn_review
    data = args.get("data") if isinstance(args, dict) else None
    if not isinstance(data, dict):
        return _tool_text("review_mpn 需要 data 对象", is_error=True)
    return _tool_text(mpn_review.review_mpn_identity(data))


def _call_explain_rule(args, rules_path, allowed_roots=None):
    import couponguard
    rule_id = args.get("rule_id") if isinstance(args, dict) else None
    if not isinstance(rule_id, str) or not rule_id:
        return _tool_text("explain_rule 需要 rule_id 字符串", is_error=True)
    ruleset = couponguard.load_rules(rules_path)
    if ruleset["error"]:
        return _tool_text(f"规则文件错误：{ruleset['error']}", is_error=True)
    rule = ruleset["rules"].get(rule_id)
    if rule is None:
        known = ", ".join(sorted(ruleset["rules"]))
        return _tool_text(f"未知 rule_id：{rule_id}（现有：{known}）",
                          is_error=True)
    return _tool_text(rule)


def _call_list_rules(args, rules_path, allowed_roots=None):
    import couponguard
    ruleset = couponguard.load_rules(rules_path)
    if ruleset["error"]:
        return _tool_text(f"规则文件错误：{ruleset['error']}", is_error=True)
    summary = [{"rule_id": r["rule_id"], "title": r["title"],
                "severity": r["severity"],
                "voucher_impact": r["voucher_impact"],
                "effective_from": r["effective_from"]}
               for r in ruleset["rules"].values()]
    return _tool_text({"rules_version": ruleset["version"],
                       "rules": summary,
                       "conflicts": ruleset.get("conflicts") or {}})


_TOOL_HANDLERS = {"check_board": _call_check_board,
                  "review_assembly": _call_review_assembly,
                  "review_mpn": _call_review_mpn,
                  "explain_rule": _call_explain_rule,
                  "list_rules": _call_list_rules}


def _valid_req_id(req_id):
    """MCP 2025-06-18：请求 id 必须是字符串或整数（不能 null/
    bool/小数/容器）；bool 是 int 子类要单独排除。"""
    return isinstance(req_id, (str, int)) \
        and not isinstance(req_id, bool)


def handle_request(req, rules_path=None, allowed_roots=None):
    """处理一条 JSON-RPC 请求 dict，返回响应 dict；
    通知（无 id 或 notifications/*）返回 None。协议级错误走 error 对象。"""
    if not isinstance(req, dict) or req.get("jsonrpc") != "2.0" \
            or not isinstance(req.get("method"), str):
        req_id = req.get("id") if isinstance(req, dict) else None
        if not _valid_req_id(req_id):
            req_id = None
        return _error(req_id, -32600, "Invalid Request")
    method, req_id = req["method"], req.get("id")
    if method.startswith("notifications/"):
        return None
    # v0.94：MCP 通知不得带 id，接收方不得回包——无 id 的请求方法
    # 按通知处理，不回 id:null 响应（曾违反 JSON-RPC/MCP）
    if "id" not in req:
        return None
    # v0.94：MCP 请求 id MUST 为字符串或整数、MUST NOT 为 null
    if not _valid_req_id(req_id):
        return _error(None, -32600,
                      "Invalid Request：请求 id 必须是字符串或整数")
    params = req.get("params") if isinstance(req.get("params"), dict) else {}

    if method == "initialize":
        client_version = params.get("protocolVersion")
        version = client_version if client_version in \
            SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]
        return _result(req_id, {
            "protocolVersion": version,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
            "instructions": "CouponGuard 免费打样工艺风险检查："
                            "check_board 查板子，explain_rule/list_rules 查规则。"
                            "提取不到的数据报待确认，绝不给假绿灯。",
        })
    if method == "ping":
        return _result(req_id, {})
    if method == "tools/list":
        return _result(req_id, {"tools": _TOOLS})
    if method == "tools/call":
        name = params.get("name")
        if name not in _TOOL_HANDLERS:
            return _error(req_id, -32602, f"未知工具：{name}")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return _error(req_id, -32602, "tools/call 的 arguments 必须是对象")
        try:
            return _result(req_id, _TOOL_HANDLERS[name](
                arguments, rules_path, allowed_roots))
        except Exception as exc:  # 工具执行错误走 isError，不崩协议
            _log(f"工具 {name} 执行异常：{exc}")
            return _result(req_id, _tool_text(f"工具执行失败：{exc}",
                                              is_error=True))
    return _error(req_id, -32601, f"未知方法：{method}")


def serve(stdin=None, stdout=None, rules_path=None, allowed_roots=None):
    """stdio 逐行 JSON-RPC 循环；空行跳过，坏 JSON 回 -32700，
    超长行回 -32600 并丢弃该行剩余内容，不吃内存不崩。"""
    stdin = stdin if stdin is not None else sys.stdin
    stdout = stdout if stdout is not None else sys.stdout

    def emit(resp):
        if resp is not None:
            text = (json.dumps(resp, ensure_ascii=False)
                    .encode("utf-8", "replace").decode("utf-8")
                    + "\n")
            buf = getattr(stdout, "buffer", None)
            if buf is not None:
                # v0.91：直接写 UTF-8 字节。Windows 默认 cp936 控制台
                # 下含 emoji（🔴🟡🟢⚪）的报告曾 UnicodeEncodeError
                # 崩服务端，真客户端等了 3 分钟超时。
                buf.write(text.encode("utf-8", "replace"))
                buf.flush()
            else:
                stdout.write(text)
                stdout.flush()

    import couponguard
    while True:
        line = stdin.readline(MAX_REQUEST_CHARS + 2)
        if not line:
            break
        if len(line) > MAX_REQUEST_CHARS and not line.endswith("\n"):
            # 丢弃超长行剩余部分直到换行
            while True:
                chunk = stdin.readline(MAX_REQUEST_CHARS + 2)
                if not chunk or chunk.endswith("\n"):
                    break
            emit(_error(None, -32600,
                        f"请求行超过 {MAX_REQUEST_CHARS} 字符上限，已拒绝"))
            continue
        line = line.strip()
        if not line:
            continue
        try:
            # v1.16：请求行内同名重复键拒绝（board 里
            # prior_month_shipped false→true 曾静默取后值）
            req = json.loads(
                line, object_pairs_hook=couponguard._reject_duplicate_json_keys,
                parse_constant=_reject_json_const)
        except (json.JSONDecodeError, RecursionError, ValueError) as exc:
            emit(_error(None, -32700, f"Parse error: {exc}"))
            continue
        emit(handle_request(req, rules_path=rules_path,
                            allowed_roots=allowed_roots))
    return 0


def _configure_stdio_utf8():
    """v0.91：MCP stdio 按 UTF-8 通信。Windows 默认控制台编码
    （cp936）下中文入参解码错位、emoji 报告写 stdout 抛
    UnicodeEncodeError 崩服务端；启动时统一切到 UTF-8。
    测试注入的 StringIO 没有 reconfigure，跳过。"""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        tune = getattr(stream, "reconfigure", None)
        if tune is not None:
            try:
                tune(encoding="utf-8", errors="replace")
            except Exception:
                pass


def main(argv=None):
    ap = argparse.ArgumentParser(description="CouponGuard MCP Server（stdio）")
    ap.add_argument("--rules", default=None,
                    help="规则文件路径（默认同目录 rules.toml）")
    ap.add_argument("--allow-root", action="append", default=[],
                    metavar="DIR",
                    help="允许 check_board path 读取的工程根目录（可重复；"
                         "默认当前目录与本文件目录）")
    args = ap.parse_args(argv)
    _configure_stdio_utf8()
    _log("CouponGuard MCP Server 启动（stdio）")
    return serve(rules_path=args.rules, allowed_roots=args.allow_root)


if __name__ == "__main__":
    sys.exit(main())
