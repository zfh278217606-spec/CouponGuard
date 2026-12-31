"""CouponGuard 券种目录与匹配（v0.28 嘉立创，v0.30 捷配+到期，
v0.38 嘉立创官网核对回填，v0.41 捷配官网核对回填）。

嘉立创的券不止一种：OSP 券、沉金券、通用券、彩色丝印券、
元器件（LCSC）券、SMT 券、3D 打印券、CNC 券、活动券各有
适用对象与门槛，拿错券判定就会误报。本模块把券种目录外置
成数据，CLI ``--coupons`` 列目录、``--coupon <type>`` 按所选
券判定适用 / 不适用 / 待确认，cost_breakdown 同步带
coupon_type，AI 拿着结论判断换券、改版还是接受付费。

条件纪律（与 rules.toml / 阈值 strict 模式同口径）：
- v0.38 起嘉立创主要券种已于 2026-12-29 在官网
  https://jlc.com/coupons 等页面逐条核对，核对到的条件
  ``verified`` 为 True 并带 ``source_url``/``verified_date``；
  彩色丝印券、CNC 券官网查不到现行券种，如实标注、
  ``verified`` 保持 False；活动券仍为活动记录口径；
- v0.41 起捷配三档已于 2026-12-29 在官网
  https://jiepei.com/Activity/newfree.html 核对，
  ``verified`` 为 True 并带 ``source_url``/``verified_date``；
- 未核对到的条件（叠加规则、部分档位金额等）只写
  「待官网核对」，不编造金额/日期/链接；
- 判定缺数据时报灰灯（unknown）待确认，绝不假绿；
  已知条件明确不满足时报红灯「此券不适用」并给换券建议；
  沉金券即使适用也报黄灯——记录口径称券不抵沉金工艺费，但金额
未找到官网页面出处、官网称「免费沉金」，以结算页是否 0 元为准。
"""
import math
import unicodedata

# 来源说明：嘉立创券种 2026-12-29 官网核对（jlc.com/coupons
# 等页面）；捷配三档 2026-12-29 官网核对
# （jiepei.com/Activity/newfree.html）；活动券为活动页记录。
_SRC_JLC = "2026-12-29 嘉立创官网核对"
_SRC_JLC_URL = "https://jlc.com/coupons"
_SRC_NOT_FOUND = ("2026-12-29 嘉立创官网（jlc.com/coupons 等）"
                  "查不到现行券种，以券包实际显示为准")
_SRC_ACCOUNT = "2026-12 实际账号领券记录整理，待官网当期页面核对"
_SRC_EVENT = "2026-12-29 活动页记录整理，待官网当期页面核对"
_SRC_UNKNOWN = "条件未核对，待官网当期页面核对"
_SRC_JIEPEI = "2026-12-29 捷配官网核对"
_SRC_JIEPEI_URL = "https://jiepei.com/Activity/newfree.html"
_JIEPEI_BANS = ("捷配禁用类目：开源/复刻板、键盘板、工艺品板、"
                "洞洞板、无电气连接板，违规有撤券风险")

COUPON_CATALOG = [
    {
        "id": "osp",
        "name_zh": "OSP 免费打样券",
        "aliases": ["osp券", "喷锡券", "打样券", "pcb券"],
        "category": "pcb",
        "applies_to": "PCB 打样（表面处理 OSP）",
        "known_conditions": [
            "适用层数 1-6 层（官网核对）",
            "板框尺寸 ≤10x10cm（100x100mm，官网核对）",
            "长或宽小于 1cm 不在免费范围（官网核对 2026-12-31）",
            "免费数量 5 片、单片出货（不拼板）（官网核对 2026-12-31）",
            "数量须恰为 5 片，非 5 片券不可用（官网 Q5 · 2026-12-31）",
            "阻抗不支持（官网核对 2026-12-31）",
            "OSP 券分通用券（不限设计软件，上月 PCB 实付 ≥¥20 且已发货可领）与 EDA 专用券（须嘉立创 EDA 原生设计）：原生工程两者皆可，非原生工程仅通用券可用（官网核对 2026-11-17）",
            "板框/阻焊/板厚等免费范围另见 rules.toml 规则",
        ],
        "unknown_conditions": ["样板限量待核对（既有记录为 2 层 20 片、4–6 层 10 片）",
                               "每月张数/叠加规则待官网核对；每月 2 张额度在通用券与 EDA 专用券间如何分配以券包为准"],
        "source": _SRC_JLC, "source_date": "2026-12-29",
        "source_url": _SRC_JLC_URL, "verified_date": "2026-12-29",
        "verified": True, "expiry_date": None,
    },
    {
        "id": "enig",
        "name_zh": "沉金免费打样券",
        "aliases": ["沉金券", "enig券"],
        "category": "pcb",
        "applies_to": "PCB 打样（表面处理沉金 ENIG）",
        "known_conditions": [
            "适用层数 2-4 层及 6 层（官网核对）",
            "沉金是否另收工艺费待结算页核实：2026-12-29 下单页"
            "记录口径为 2 层 ¥30/4 层 ¥40/6 层 ¥50 自付，但官网 "
            "2026-11-17/11-28 页面与 2024-03-05、2026-12-16 通知"
            "称「免费沉金打样」，未找到该金额的官方页面出处",
            "板框尺寸 ≤10x10cm（100x100mm，官网核对）",
            "长或宽小于 1cm 不在免费范围（官网核对 2026-12-31）",
            "免费数量 5 片、单片出货（不拼板）（官网核对 2026-12-31）",
            "数量须恰为 5 片，非 5 片券不可用（官网 Q5 · 2026-12-31）",
            "阻抗不支持（官网核对 2026-12-31）",
            "沉金面积 ≤ 整板 20%，超出不享受免费；单面板不支持沉金免费（官网核对 2026-12-31）",
            "沉金券分通用券（不限设计软件，上月 PCB 实付 ≥¥20 且已发货可领）与 EDA 专用券（须嘉立创 EDA 原生设计）：原生工程两者皆可，非原生工程仅通用券可用（官网核对 2026-11-17）",
        ],
        "unknown_conditions": ["样板限量待核对（既有记录为 2 层 20 片、4–6 层 10 片）",
                               "3 层工艺费/每月张数/叠加规则待官网核对"
                               "；沉金工艺费金额（2 层 ¥30/4 层 ¥40/6 层"
                               "¥50）未找到官网页面出处，与 2024-03-05"
                               "「2-6 层全面支持免费沉金打样」、2026-12-16"
                               "「6 层板沉金+盘中孔免费打样」口径冲突，待"
                               "dot 真机结算页核实是否 0 元"],
        "source": _SRC_JLC, "source_date": "2026-12-29",
        "source_url": _SRC_JLC_URL, "verified_date": "2026-12-29",
        "verified": True, "expiry_date": None,
    },
    {
        "id": "general",
        "name_zh": "通用券",
        "aliases": ["通用", "通用打样券"],
        "category": "pcb",
        "applies_to": "PCB 免费打样（不限设计软件：1–6 层 OSP / "
                      "2–4 层与 6 层沉金）",
        "known_conditions": [
            "通用券 = 不限设计软件的免费打样券：OSP 通用券 1–6 层、"
            "沉金通用券 2–4 层与 6 层（与 EDA 专用券相对，官网核对 "
            "2026-11-17）",
            "领取门槛：上月 PCB 实付 ≥¥20 且订单已发货可领通用券；"
            "未达 ¥20 只能领 EDA 专用券（官网核对）",
            "每月 2 张、单次订单限用 1 张、有效期 30 天（官网核对）",
            "免费范围同 OSP/沉金券：长宽 ≤10cm 且 ≥1cm、数量 5 片"
            "单片出货不拼板、板厚 0.8–1.6mm（4/6 层仅 1.6mm）、"
            "阻焊绿油（单/四/六层）、无阻抗、沉金面积 ≤整板 20%"
            "（官网核对）",
            "盲盒券随机发放，SMT 相关权益以券面为准（官网核对）",
        ],
        "unknown_conditions": ["盲盒随机档位/各档实际发放以券包为准；"
                               "每月 2 张额度在 OSP 与沉金专区之间"
                               "如何分配待官网核对"],
        "source": _SRC_JLC, "source_date": "2026-12-29",
        "source_url": _SRC_JLC_URL, "verified_date": "2026-12-29",
        "validity_days": 30,
        "verified": True, "expiry_date": None,
    },
    {
        "id": "color_silkscreen",
        "name_zh": "彩色丝印券",
        "aliases": ["彩印券", "彩色丝印", "丝印券"],
        "category": "pcb",
        "applies_to": "PCB 彩色丝印工艺",
        "known_conditions": [
            "仅用于下单选了彩色丝印的板子",
            "2026-12-29 官网查不到现行彩色丝印券"
            "（活动券彩印档另见 event）",
        ],
        "unknown_conditions": ["现行是否有此券/额度/层数与板框限制待官网核对"],
        "source": _SRC_NOT_FOUND, "source_date": "2026-12-29",
        "source_url": _SRC_JLC_URL,
        "verified": False, "expiry_date": None,
    },
    {
        "id": "lcsc",
        "name_zh": "元器件券（LCSC/立创商城）",
        "aliases": ["元器件券", "器件券", "lcsc券", "商城券"],
        "category": "components",
        "applies_to": "立创商城元器件订单抵扣",
        "known_conditions": [
            "¥15 券、订单满 ¥16 可用等档位（官网核对，"
            "其余档位以券面为准）",
        ],
        "unknown_conditions": ["其余档位面额/门槛/适用品类/有效期待官网核对"],
        "source": _SRC_JLC, "source_date": "2026-12-29",
        "source_url": _SRC_JLC_URL, "verified_date": "2026-12-29",
        "verified": True, "expiry_date": None,
    },
    {
        "id": "smt",
        "name_zh": "SMT 贴片券",
        "aliases": ["smt券", "贴片券"],
        "category": "smt",
        "applies_to": "SMT 贴片订单抵扣",
        "known_conditions": [
            "官网现行 SMT 券为盲盒形式（官网核对，"
            "面额以券面为准）",
            "经济型 SMT 准入另有红线（官网核对 2026-12-31）："
            "BGA 球径间距 <0.5mm、IC pin 间距 <0.4mm、"
            "0402 以下片式元件不支持（见 rules.toml SMT-* 规则）",
        ],
        "unknown_conditions": ["盲盒面额/经济型与标准型适用范围/有效期待官网核对"],
        "source": _SRC_JLC, "source_date": "2026-12-29",
        "source_url": _SRC_JLC_URL, "verified_date": "2026-12-29",
        "verified": True, "expiry_date": None,
    },
    {
        "id": "3d_print",
        "name_zh": "3D 打印券",
        "aliases": ["3d券", "打印券", "3d打印"],
        "category": "3d_print",
        "applies_to": "3D 打印订单抵扣（外壳/结构件）",
        "known_conditions": [
            "适用于 3D 打印订单，不适用于 PCB 打样",
            "材料 X 树脂（官网核对）",
            "每月 1 张（官网核对）",
            "模型尺寸 ≤100x100x50mm（官网核对）",
        ],
        "unknown_conditions": ["抵扣额度/其他材料是否适用/有效期待官网核对"],
        "source": _SRC_JLC, "source_date": "2026-12-29",
        "source_url": _SRC_JLC_URL, "verified_date": "2026-12-29",
        "verified": True, "expiry_date": None,
    },
    {
        "id": "cnc",
        "name_zh": "CNC 券",
        "aliases": ["cnc券", "机加工券"],
        "category": "cnc",
        "applies_to": "CNC 机加工订单抵扣（外壳/面板）",
        "known_conditions": [
            "适用于 CNC 机加工订单，不适用于 PCB 打样",
            "2026-12-29 官网查不到现行 CNC 券",
        ],
        "unknown_conditions": ["现行是否有此券/额度/材料与尺寸限制待官网核对"],
        "source": _SRC_NOT_FOUND, "source_date": "2026-12-29",
        "source_url": _SRC_JLC_URL,
        "verified": False, "expiry_date": None,
    },
    {
        "id": "event",
        "name_zh": "活动券（桌面有灵等活动）",
        "aliases": ["活动券", "桌面有灵券", "活动"],
        "category": "event",
        "applies_to": "活动参赛项目的 PCB/元器件/彩色丝印抵扣",
        "known_conditions": [
            "桌面有灵活动记录：PCB 券 ¥20/¥50、元器件券 "
            "¥30/¥50、彩色丝印券 ¥50（档位以活动页当期为准）",
            "须先报名活动并按活动要求提交项目/审核后领取",
        ],
        "unknown_conditions": ["各档触发条件/有效期/叠加规则待官网核对"],
        "source": _SRC_EVENT, "source_date": "2026-12-29",
        "verified": False, "expiry_date": None,
    },
    {
        "id": "jiepei240",
        "name_zh": "捷配免费样板券 240 档",
        "aliases": ["捷配240", "jiepei240券", "捷配券", "240档"],
        "category": "pcb_jiepei",
        "applies_to": "捷配 PCB 样板（单双面/铝基板）",
        "known_conditions": [
            "单双面/铝基板 5 片，样板费 ≤¥240 免除（官网核对）",
            "每月可领 2 张，企业每月可用 2 张、非企业可用 1 张"
            "（官网核对）",
            "当月有效，领取与使用须同月（官网核对）",
            "不支持拼版（官网核对）",
            "板材不含铜基/高频/HDI/FPC/无卤（官网核对）",
            _JIEPEI_BANS,
        ],
        "unknown_conditions": ["超额计费方式/叠加规则待官网核对"],
        "source": _SRC_JIEPEI, "source_date": "2026-12-29",
        "source_url": _SRC_JIEPEI_URL, "verified_date": "2026-12-29",
        "verified": True, "expiry_date": None,
    },
    {
        "id": "jiepei400",
        "name_zh": "捷配免费样板券 400 档",
        "aliases": ["捷配400", "jiepei400券", "400档"],
        "category": "pcb_jiepei",
        "applies_to": "捷配 PCB 样板（四层，企业）",
        "known_conditions": [
            "四层 3 片，样板费 ≤¥400 免除（官网核对）",
            "企业会员专享（官网核对）",
            "每月可领 2 张，企业每月可用 2 张、非企业可用 1 张"
            "（官网核对）",
            "当月有效，领取与使用须同月（官网核对）",
            "不支持拼版（官网核对）",
            "板材不含铜基/高频/HDI/FPC/无卤（官网核对）",
            _JIEPEI_BANS,
        ],
        "unknown_conditions": ["超额计费方式/叠加规则待官网核对"],
        "source": _SRC_JIEPEI, "source_date": "2026-12-29",
        "source_url": _SRC_JIEPEI_URL, "verified_date": "2026-12-29",
        "verified": True, "expiry_date": None,
    },
    {
        "id": "jiepei600",
        "name_zh": "捷配免费样板券 600 档",
        "aliases": ["捷配600", "jiepei600券", "600档"],
        "category": "pcb_jiepei",
        "applies_to": "捷配 PCB 样板（六层，企业）",
        "known_conditions": [
            "六层 3 片，样板费 ≤¥600 免除（官网核对）",
            "企业会员专享，非企业用不了（官网核对）",
            "每月可领 2 张，企业每月可用 2 张、非企业可用 1 张"
            "（官网核对）",
            "当月有效，领取与使用须同月（官网核对）",
            "不支持拼版（官网核对）",
            "板材不含铜基/高频/HDI/FPC/无卤（官网核对）",
            _JIEPEI_BANS,
        ],
        "unknown_conditions": ["超额计费方式/叠加规则待官网核对"],
        "source": _SRC_JIEPEI, "source_date": "2026-12-29",
        "source_url": _SRC_JIEPEI_URL, "verified_date": "2026-12-29",
        "verified": True, "expiry_date": None,
    },
]

_BY_ID = {c["id"]: c for c in COUPON_CATALOG}
_ALIASES = {}
for _c in COUPON_CATALOG:
    _ALIASES[_c["id"]] = _c["id"]
    _ALIASES[_c["name_zh"]] = _c["id"]
    for _a in _c["aliases"]:
        _ALIASES[_a.lower()] = _c["id"]


def _norm_text(val):
    """标识符归一（v0.74）：NFKC 全角转半角、去零宽/BOM。
    ＯＳＰ/捷配２４０/ＥＮＩＧ 曾解析不到或误判不适用。"""
    text = unicodedata.normalize("NFKC", str(val))
    return "".join(ch for ch in text
                   if ch not in "\u200b\u200c\u200d\ufeff")


def resolve_coupon_type(value):
    """券种 id/中文名/别名 -> 标准 id；不认识返回 None。"""
    if not isinstance(value, str):
        return None
    return _ALIASES.get(_norm_text(value).strip().lower())


def coupon_ids():
    return [c["id"] for c in COUPON_CATALOG]


def get_coupon(coupon_type):
    cid = resolve_coupon_type(coupon_type)
    return _BY_ID.get(cid) if cid else None


def format_catalog() -> str:
    """--coupons 目录文本：券种/适用对象/已知与未知条件/来源。"""
    lines = ["券种目录（CouponGuard v0.41，嘉立创+捷配）",
             "嘉立创主要券种 2026-12-29 已官网核对"
             "（https://jlc.com/coupons 等）；捷配三档同日"
             "已官网核对（https://jiepei.com/Activity/"
             "newfree.html）；彩印/CNC 券查不到现行，活动券"
             "为记录口径待核对。下单前仍以当期页面与券面为准。",
             ""]
    for c in COUPON_CATALOG:
        lines.append(f"[{c['id']}] {c['name_zh']} — {c['applies_to']}")
        for cond in c["known_conditions"]:
            lines.append(f"  已知：{cond}")
        for cond in c["unknown_conditions"]:
            lines.append(f"  未知：{cond}")
        mark = "已官网核对" if c.get("verified") else "待官网核对"
        lines.append(f"  来源：{c['source']}（{c['source_date']}，"
                     f"{mark}）")
        if c.get("source_url"):
            lines.append(f"  来源链接：{c['source_url']}")
    lines.append("")
    lines.append("用法：python3 couponguard.py <输入> --coupon <券种 id>")
    return "\n".join(lines)


def _num(board, *keys):
    for k in keys:
        v = board.get(k)
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            try:
                num = float(v)
            except OverflowError:
                continue  # v0.70：超大整数不崩、按非法处理
            if num == num and num not in (float("inf"),
                                           float("-inf")):
                return num
    return None


def _num_alias(board, *keys):
    """别名字段归一：返回 (数值或 None, 是否非法/冲突)。

    v0.88 对抗：quantity=5 与 pieces=100 并存曾静默取
    先到者判 OSP 券绿（100 片本超样板限量），
    quantity="abc"/None 与 pieces=5 并存曾把畸形声明
    藏住照样绿。别名只要在场就须是合法有限数值且
    彼此一致，否则非法灰灯不猜；全不在场才算缺失。
    """
    present = [k for k in keys if k in board]
    if not present:
        return None, False
    values = []
    for k in present:
        v = board[k]
        if isinstance(v, bool) \
                or not isinstance(v, (int, float)):
            return None, True
        try:
            num = float(v)
        except OverflowError:
            return None, True
        if num != num or num in (float("inf"),
                                  float("-inf")):
            return None, True
        values.append(num)
    if any(v != values[0] for v in values):
        return None, True
    return values[0], False


def _same_expiry(a, b):
    """只合并去掉首尾空白后相同的文本，非文本留给冲突或格式检查。"""
    return isinstance(a, str) and isinstance(b, str) and a.strip() == b.strip()


def _expiry_raw(board):
    """券到期日双字段归一：返回 (raw, 是否冲突)。

    v0.70：expiry_date=None 曾遮住 coupon_expiry_date
    里的过期日判绿；两处都填且不一致按冲突灰灯不猜。
    v0.80：超大整数曾在 str() 处超 4300 位上限崩溃，
    只对字符串 strip 比较，不把其它形态转成字符串。
    """
    vals = [board.get(k) for k in ("expiry_date",
                                    "coupon_expiry_date")]
    vals = [v for v in vals if v is not None]
    if not vals:
        return None, False
    if len(vals) == 2 and not _same_expiry(*vals):
        return vals[0], True
    return vals[0], False


def merge_expiry(board, expiry):
    """合并到期日，在副本里保留至多两个不同值，足以判定冲突。

    CG022：板内两个别名可能是同一天。此时可复用重复的槽位，
    保留外部不同的声明。已有冲突不能被后续输入消除。
    """
    out = dict(board) if isinstance(board, dict) else {}
    existing, conflict = _expiry_raw(out)
    # 只有显式传入外部参数才调用本函数。null 按空声明校验，
    # 避免与板内可省略的 null 别名混同。
    if expiry is None:
        expiry = ""
    if conflict or _same_expiry(existing, expiry):
        return out
    if out.get("coupon_expiry_date") is None:
        out["coupon_expiry_date"] = expiry
    else:
        out["expiry_date"] = expiry
    return out


def _safe_expiry_repr(raw):
    if isinstance(raw, str):
        text = raw.strip()
        return repr(text[:40] + "…" if len(text) > 40 else text)
    return f"<{type(raw).__name__}>"


def _finish(board):
    v = board.get("surface_finish")
    if not isinstance(v, str) or not v.strip():
        return None
    v = _norm_text(v).strip().upper()
    if v in ("ENIG", "沉金", "化金"):
        return "ENIG"
    if v in ("OSP",):
        return "OSP"
    return v


def _dim_text(v):
    """券评估尺寸文案保精度（v1.51 dot 00:43：临界值不显示假 100/10）。"""
    try:
        fv = float(v)
        s = repr(fv)
        if s.endswith(".0"):
            s = s[:-2]
        return s if s not in ("", "-0", "-0.0") else "0"
    except (TypeError, ValueError):
        return "?"


def _finding(coupon, level, detail, advice, impact):
    return {"level": level,
            "rule_id": f"COUPON-{coupon['id'].upper()}",
            "item": f"券种匹配：{coupon['name_zh']}",
            "detail": detail, "advice": advice,
            "coupon_impact": impact}




def parse_impedance(val):
    """阻抗声明（v0.99）：True 需要 / False 不需要 / None 无法识别。

    下单选项不在工程文件里，只认 JSON/MCP 显式声明
    ``impedance``（bool 或 true/false/yes/no/1/0/需要/不需要/
    是/否）；未声明由调用方跳过，不新增灰灯。
    """
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        low = unicodedata.normalize("NFKC", val).strip().lower()
        if low in {"true", "1", "yes", "需要", "是", "有", "要求",
                   "阻抗", "impedance", "controlled"}:
            return True
        if low in {"false", "0", "no", "不需要", "否", "无", "none",
                   "不要求", "普通"}:
            return False
        return None
    if isinstance(val, (int, float)) and val in (0, 1):
        return bool(val)
    return None


def parse_via_in_pad(val):
    """盘中孔声明解析（v1.02）：与 parse_impedance 同一布尔口径，
    true/1/yes/需要/是/有/盘中孔… → True，false/0/no/不需要/否/无… →
    False，其余（含 bool 以外的畸形/NaN/容器）→ None。"""
    return parse_impedance(val)


def parse_enig_area_ratio(val):
    """沉金面积占整板百分比（v1.00）：0–100 数值或 "15%"/"15％"
    串；bool/NaN/越界/其余类型一律 None（非法待确认）。"""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        num = float(val)
    elif isinstance(val, str):
        text = unicodedata.normalize("NFKC", val).strip()
        text = text.replace("%", "").strip()
        try:
            num = float(text)
        except ValueError:
            return None
    else:
        return None
    if math.isnan(num) or math.isinf(num) or num < 0 or num > 100:
        return None
    return num


def _jlc_panel_state(board):
    """JLC 券匹配用拼板声明状态（v0.98）：True 拼板 / False 显式
    单片 / None 缺失、非法或冲突。

    复用 panelization.parse_panelization 口径（"2x3" 网格串、带
    rows/cols 的 dict 都认拼板；{enabled: false} 为单片；
    enabled:false 但 rows/cols>1 冲突为未知），统一
    panelization/panel/is_panel 三处声明。
    v1.21（dot 16:03 Q33）：删除 parser 失败后的本地 fallback——
    parse_panelization 返回 None 的 dict（enabled:false+rows:0/
    designs:2/is_panel:true/separation:v-cut 等矛盾/畸形组合）
    一律未知灰灯，不再局部补丁猜单片。
    """
    states = []
    for key in ("panelization", "panel", "is_panel"):
        if key not in board:
            continue
        val = board[key]
        if key == "is_panel":
            states.append(val if isinstance(val, bool) else None)
            continue
        try:
            import panelization as _panel_mod
            parsed = _panel_mod.parse_panelization(val)
        except Exception:
            parsed = None
        if isinstance(parsed, dict) \
                and isinstance(parsed.get("is_panel"), bool):
            states.append(parsed["is_panel"])
        elif val is True:
            states.append(True)
        elif val is False or (isinstance(val, str) and val.strip()
                              .lower() in ("none", "single", "no")):
            states.append(False)
        else:
            states.append(None)
    if not states or None in states:
        return None
    if True in states and False in states:
        return None
    return states[0]


def _jlc_wrong_quantity(coupon, qty, layers):
    """仅处理已确认且不等于 5 的正整数片数。未知层数不推断样板限量。"""
    # 样板限量沿用已有记录，只作附注。判红依据是免费券的 5 片要求。
    sample_cap = {2: 20, 4: 10, 5: 10, 6: 10}.get(layers)
    detail = (f"{coupon['name_zh']}：{qty:g} 片 ≠ 官网免费数量 5 片，"
              "券不可用（官网 Q5）")
    if sample_cap is not None and qty > sample_cap:
        detail += (f"。按既有记录还可能超样板限量（{layers:g} 层 "
                   f"{sample_cap} 片，现行限量待核对）")
    return _finding(
        coupon, "red", detail,
        "核对实际下单数量，免费打样须为 5 片", "voucher_void")


def _shipped_state(board):
    """上月 PCB 实付订单是否已发货（v1.11，官网 65083 2026-11-17）。

    官网 65083：上月 PCB 实付订单金额 ≥20 元，且订单已发货 → 本月可领
    通用券或 EDA 专用券；未达 20 元 → 只能领 EDA 专用券。旧版只查
    prior_month_paid_cny，缺「订单已发货」证据即判可用（dot 14:46 反例）。
    返回 (state, invalid)：state 为 True/False/None；声明了非布尔值
    时 invalid=True（按缺证灰灯处理，不猜真假）。
    """
    if "prior_month_shipped" not in board:
        return None, False
    raw = board.get("prior_month_shipped")
    if raw is None:
        return None, False
    if isinstance(raw, bool):
        return raw, False
    return None, True


_FREE_THK_CACHE = None


def _free_thickness_range():
    """v1.23：从 rules.toml PCB-THICK-FREE 的 threshold 读免费板厚
    范围（0.8–1.6mm；4/6 层仅 1.6mm），读不到回落同值，避免与规则
    漂移（4 层 0.8mm 券绿/总体红的旧分栏）。"""
    global _FREE_THK_CACHE
    if _FREE_THK_CACHE is not None:
        return _FREE_THK_CACHE
    lo, hi = 0.8, 1.6
    try:
        import couponguard as _cg
        r = (_cg.load_rules() or {}).get("rules", {}).get(
            "PCB-THICK-FREE", {})
        th = (r.get("condition") or {}).get("threshold")
        if isinstance(th, (list, tuple)) and len(th) == 2:
            a, b = float(th[0]), float(th[1])
            if 0 < a <= b:
                lo, hi = a, b
    except Exception:
        pass
    _FREE_THK_CACHE = (lo, hi)
    return _FREE_THK_CACHE


def _match_pcb_finish(board, coupon, quantity, want_finish, layer_lo, layer_hi,
                      allowed_layers=None, native_required=True):
    """OSP/沉金券：表面处理 + 层数 + EDA 原生 + 尺寸/数量判定。

    v0.38 官网核对：OSP 1-6 层；沉金 2-4 层及 6 层，工艺费
    2 层 ¥30/4 层 ¥40/6 层 ¥50；尺寸 ≤100x100mm、免费
    5 片。普通样板限量另待核对，不参与免费券判定。
    v0.98 官网核对（页面更新 2026-11-17）：长或宽 <1cm 不在
    免费范围（红）；单片出货（不拼板），声明拼板红。
    v1.09：数量和单片出货都须有明确声明，缺失待确认。
    v1.05：通用券（不限设计软件）复用本判定但 native_required=False。
    """
    finish = _finish(board)
    layers = _num(board, "layers")
    native = board.get("eda_native")
    name = coupon["name_zh"]
    if finish is not None and finish != want_finish:
        other = "沉金券（--coupon enig）" if want_finish == "OSP" \
            else "OSP 券（--coupon osp）"
        return _finding(
            coupon, "red",
            f"表面处理是 {finish}，{name} 只适用于 {want_finish}，"
            "此券不适用",
            f"改表面处理为 {want_finish}，或换用{other}",
            "voucher_void")
    if layers is not None and allowed_layers is not None \
            and layers not in allowed_layers:
        return _finding(
            coupon, "red",
            f"{layers:g} 层不在{name}官网核对适用层数"
            "（2-4 层及 6 层）内，此券不适用",
            "改层数到适用范围内，或换其他券种/接受付费",
            "voucher_void")
    if layers is not None and allowed_layers is None \
            and not (layer_lo <= layers <= layer_hi):
        return _finding(
            coupon, "red",
            f"{layers:g} 层不在{name}适用层数 "
            f"{layer_lo}-{layer_hi} 层内，此券不适用",
            "改层数到适用范围内，或换其他券种/接受付费",
            "voucher_void")
    # v1.17（dot 15:33）：阻焊颜色不在免费范围时券种判定自身必须红
    # （旧版 4 层红油券绿 + PCB-BLK-2L 红，分栏矛盾）。官网 65083：
    # 双面板支持杂色；单、四、六层板仅支持绿油。声明且可识别才判，
    # 缺省/未知颜色仍由 PCB-BLK-2L 灰灯提示。
    _KNOWN_MASKS = {"green", "black", "red", "blue", "yellow", "white",
                    "purple", "matte black", "matte green",
                    "绿", "绿色", "黑", "黑色", "哑光黑", "哑黑", "哑黑色",
                    "红", "红色", "蓝", "蓝色", "黄", "黄色", "白", "白色",
                    "紫", "紫色"}
    raw_mask = board.get("solder_mask")
    color = unicodedata.normalize("NFKC", raw_mask).strip().lower() \
        if isinstance(raw_mask, str) else ""
    if color.endswith("油") and len(color) > 1:
        color = color[:-1]
    if color and layers is not None:
        is_green = "green" in color or "绿" in color
        if color in _KNOWN_MASKS and not is_green and layers in (1, 4, 6):
            return _finding(
                coupon, "red",
                f"阻焊颜色 {color}：官网核对双面板支持杂色，单、四、"
                f"六层板仅支持绿油；{color} / {layers:g} 层不在免费"
                f"范围，{name}不适用",
                "阻焊改绿油（单/四/六层免费范围），或改 2 层板用杂色，"
                "或按付费下单", "voucher_void")
    width = _num(board, "width_mm")
    height = _num(board, "height_mm")

    def _dim_err(v):
        try:
            x = float(v)
        except (TypeError, ValueError):
            return 0.0
        return x if math.isfinite(x) and x > 0 else 0.0
    _err_w, _err_h = (_dim_err(board.get("width_error_mm")),
                      _dim_err(board.get("height_error_mm")))
    if width is not None and height is not None and (
            (_err_w and abs(width - 100) <= _err_w) or
            (_err_w and abs(width - 10) <= _err_w) or
            (_err_h and abs(height - 100) <= _err_h) or
            (_err_h and abs(height - 10) <= _err_h)):
        return _finding(
            coupon, "unknown",
            f"{name}板框 {_dim_text(width)}x{_dim_text(height)}mm "
            "处于旋转/解析误差界内（≈100mm 或 ≈10mm 临界），"
            "适用性待确认",
            "补充无旋转/正交板框或人工确认尺寸后复检", "unknown")
    if (width is not None and width > 100) \
            or (height is not None and height > 100):
        return _finding(
            coupon, "red",
            f"板框 {_dim_text(width) if width is not None else '?'}x"
            f"{_dim_text(height) if height is not None else '?'}mm "
            f"超{name}官网核对"
            "尺寸上限 10x10cm（100x100mm），此券不适用",
            "缩小板框到 100x100mm 内，或换捷配/通用券/接受付费",
            "voucher_void")
    # v0.98 官网核对：长或宽小于 1cm 不在免费范围
    if (width is not None and 0 < width < 10) \
            or (height is not None and 0 < height < 10):
        small = min(v for v in (width, height)
                    if v is not None and v > 0)
        return _finding(
            coupon, "red",
            f"长或宽 {_dim_text(small)}mm 小于 1cm（10mm），官网核对不在免费"
            "打样范围，此券不适用",
            "放大板框到长宽均 ≥10mm（且 ≤100mm），或换其他渠道/付费",
            "voucher_void")
    panel_state = _jlc_panel_state(board)
    if panel_state is True:
        return _finding(
            coupon, "red",
            f"{name}官网核对免费仅单片出货（不拼板），声明已选择"
            "拼板，此券不适用",
            "改回单片出货（不拼板），或按付费拼板下单",
            "voucher_void")
    # v0.99 官网核对：免费打样不支持阻抗；声明才判，缺失不要求
    if "impedance" in board and board.get("impedance") is not None:
        imp = parse_impedance(board.get("impedance"))
        if imp is True:
            return _finding(
                coupon, "red",
                f"{name}官网核对免费打样不支持阻抗，声明需要阻抗控制，"
                "此券不适用",
                "取消阻抗要求（按普通板下单），或按付费阻抗板下单",
                "voucher_void")
        if imp is None:
            return _finding(
                coupon, "unknown",
                f"{name}阻抗声明无法识别（应 true/false），"
                "适用性待确认",
                "改为 true/false 后复检", "unknown")
    # v1.02 官网核对：盘中孔分层——双面/四层盘中孔属收费服务项
    # （2026-12-22 通知暂停接单）→ 券不适用；6 层及以上为出厂标配
    # 且免费（2026-12-16 通知）→ 不阻挡；其它层数灰。声明才判。
    if "via_in_pad" in board and board.get("via_in_pad") is not None:
        via_state = parse_via_in_pad(board.get("via_in_pad"))
        if via_state is True:
            if layers is not None and layers >= 6:
                pass
            elif layers in (2, 4):
                return _finding(
                    coupon, "red",
                    f"{name}：{layers:g} 层板盘中孔属收费服务项（官网"
                    " 2026-12-22 通知暂停接单），此券不适用",
                    "把过孔移出焊盘，或改 6 层板（盘中孔免费标配）、"
                    "按付费下单", "voucher_void")
            else:
                return _finding(
                    coupon, "unknown",
                    f"{name}：盘中孔层数口径待确认（仅 6 层及以上免费"
                    "标配、双面/四层收费已核对），适用性待确认",
                    "声明板子层数（layers）后复检", "unknown")
        elif via_state is None:
            return _finding(
                coupon, "unknown",
                f"{name}：盘中孔声明无法识别（应 true/false），"
                "适用性待确认",
                "改为 true/false 后复检", "unknown")
    # v1.26/v1.30（dot 16:34、17:04）：已知超沉金面积（>20%）是硬拒红，
    # 必须优先于板厚无法识别/缺板厚/缺阻焊/缺宽高等待确认灰（旧版
    # ENIG 21%+畸形板厚或 ENIG 21%+缺宽被券灰遮，总体红而券未红）。
    if want_finish == "ENIG" and "enig_area_ratio" in board \
            and board.get("enig_area_ratio") is not None:
        ratio = parse_enig_area_ratio(board.get("enig_area_ratio"))
        if ratio is not None and ratio > 20:
            return _finding(
                coupon, "red",
                f"沉金面积 {ratio:g}% 超过整板 20%，官网核对沉金券"
                "不享受免费，此券不适用",
                "沉金面积压到整板 20% 以内，或改 OSP 用 OSP 券/付费下单",
                "voucher_void")
    # v1.23（dot 16:03）：板厚免费范围并入券种判定——4 层 0.8mm 旧版
    # 券绿而 PCB-THICK-FREE 红（分栏）；缺板厚/非法板厚不得判券绿。
    if "board_thickness_mm" in board and board.get("board_thickness_mm") is not None:
        _thk_raw = board.get("board_thickness_mm")
    elif "thickness_mm" in board and board.get("thickness_mm") is not None:
        _thk_raw = board.get("thickness_mm")
    else:
        _thk_raw = None
    thk = _num(board, "board_thickness_mm")
    if thk is None and "thickness_mm" in board:
        thk = _num(board, "thickness_mm")
    _thk_lo, _thk_hi = _free_thickness_range()
    if _thk_raw is not None and thk is None:
        return _finding(
            coupon, "unknown",
            f"{name}板厚声明无法识别（board_thickness_mm 应为数值，"
            f"免费范围 {_thk_lo:g}-{_thk_hi:g}mm），适用性待确认",
            "改为数值后复检（如 1.6）", "unknown")
    if thk is not None and (thk < 0.05 or thk > 10):
        return _finding(
            coupon, "unknown",
            f"{name}板厚 {thk:g}mm 超出合理界（0.05-10mm），免费板厚"
            "范围待确认", "修正 board_thickness_mm 后复检", "unknown")
    if thk is not None and layers is not None:
        _only_hi = layers in (4, 6)
        _ok_thk = abs(thk - _thk_hi) <= 1e-9 if _only_hi \
            else (_thk_lo - 1e-9 <= thk <= _thk_hi + 1e-9)
        if not _ok_thk:
            return _finding(
                coupon, "red",
                f"板厚 {thk:g}mm 不在免费打样范围（{_thk_lo:g}-"
                f"{_thk_hi:g}mm；4 层和 6 层只能 {_thk_hi:g}mm 板厚），"
                f"{name}不适用",
                "改板厚到免费范围：2 层可 0.8-1.6mm，4/6 层只能 "
                "1.6mm；或换其他券种/接受付费", "voucher_void")
    qty, qty_bad = quantity
    invalid = []
    if qty_bad:
        invalid.append("片数非法")
    if (width is not None and width <= 0) \
            or (height is not None and height <= 0):
        invalid.append("板框尺寸非法")
    # v0.70：板框写了但形态畸形（字符串/NaN/bool）曾被
    # _num 吞成缺失照样判绿；写了就须是合法正数
    for key, val in (("width_mm", width), ("height_mm", height)):
        if key in board and board[key] is not None and val is None:
            invalid.append("板框尺寸非法")
    if layers is not None and (layers <= 0 or layers != int(layers)):
        invalid.append("层数非法")
    if invalid:
        return _finding(
            coupon, "unknown",
            f"{name}参数非法（{'、'.join(invalid)}），适用性待确认",
            "修正参数后复检", "unknown")
    # v1.23（dot 16:03）：板级适用性与实际资格区分——缺板厚 / 缺或
    # 未知阻焊颜色 / 缺板框尺寸时免费资格无证，不得判券绿，点名
    # 具体字段判灰（硬拒红与参数非法灰仍在前）。
    if thk is None:
        return _finding(
            coupon, "unknown",
            f"{name}适用性待确认：缺板厚声明（JSON 字段 "
            f"board_thickness_mm，免费范围 {_thk_lo:g}-{_thk_hi:g}mm；"
            f"4/6 层仅 {_thk_hi:g}mm），无法确认免费资格，确认前不要"
            "当可用",
            "声明 board_thickness_mm（或 --board-thickness）后复检",
            "unknown")
    if not color or color not in _KNOWN_MASKS:
        return _finding(
            coupon, "unknown",
            f"{name}适用性待确认：缺阻焊颜色声明（solder_mask）或颜色"
            f"无法识别（{color or '缺失'}）；官网免费范围：双面板支持"
            "杂色，单/四/六层仅绿油，无法确认免费资格，确认前不要当"
            "可用",
            "声明 solder_mask（如 green；或 --solder-mask）后复检",
            "unknown")
    if width is None or height is None:
        return _finding(
            coupon, "unknown",
            f"{name}适用性待确认：缺板框尺寸声明（JSON 字段 width_mm / "
            "height_mm），无法确认 10x10cm 上限与长宽 ≥10mm 免费范围，"
            "确认前不要当可用",
            "补齐 width_mm/height_mm 后复检", "unknown")
    design_txt = "EDA 原生" if native_required else "不限设计软件"
    missing = []
    if finish is None:
        missing.append("表面处理（--surface-finish）")
    if layers is None:
        missing.append("层数（--layers）")
    if missing:
        return _finding(
            coupon, "unknown",
            f"{name}适用性待确认：缺 {'、'.join(missing)}，"
            "补齐后复检，确认前不要当可用",
            "补齐下单参数后用 --coupon 复检", "unknown")
    # 沉金面积声明无法识别/越界：灰灯点名（v1.00；v1.26 保留在
    # 缺项灰之后、硬拒红之后）
    if want_finish == "ENIG" and "enig_area_ratio" in board \
            and board.get("enig_area_ratio") is not None:
        ratio = parse_enig_area_ratio(board.get("enig_area_ratio"))
        if ratio is None:
            return _finding(
                coupon, "unknown",
                f"{name}沉金面积声明无法识别或越界（JSON 字段 "
                "enig_area_ratio 应为 0–100 百分比；官网要求 ≤ 整板 "
                "20%），适用性待确认",
                "改为 0–100 的百分比数值（如 15 或 \"15%\"）后复检",
                "unknown")
    # v1.06 官网核对（2026-11-17）：OSP/沉金免费券分通用券（不限设计
    # 软件，上月 PCB 实付 ≥¥20 且已发货可领）与 EDA 专用券（须嘉立创
    # EDA 原生设计）。原生工程两者皆可；非原生工程仅通用券可用；缺
    # 上月实付且非原生时不能判定（灰），旧版一律红/一律要求 eda_native
    # 既假红（非原生 + 上月实付 ≥¥20 本可用通用券）又假灰（原生与否
    # 无所谓时仍要求 eda_native）。放在板级红（尺寸/数量/层数/沉金
    # 面积）之后，灰灯不遮蔽红灯。
    if native_required:
        paid = _num(board, "prior_month_paid_cny")
        paid_invalid = paid is not None and paid < 0
        if paid_invalid:
            paid = None
        shipped, shipped_invalid = _shipped_state(board)
        # v1.11：通用券门槛 = 上月 PCB 实付 ≥¥20 且订单已发货；缺发货
        # 证据不能判通用券可用（dot 14:46 反例：≥¥20 无发货证据仍绿）。
        general_ok = (paid is not None and paid >= 20
                      and shipped is True)
        eda_ok = native is True
        if not eda_ok and not general_ok:
            if native is False and paid is not None and paid < 20:
                return _finding(
                    coupon, "red",
                    f"{name}：本工程标记为非嘉立创 EDA 原生设计，且上月 "
                    f"PCB 实付 ¥{paid:g} 未达通用券门槛 ¥20（未达只能领 "
                    "EDA 专用券，须嘉立创 EDA 原生设计），此券不适用",
                    "在嘉立创 EDA 原生重绘/另存为原生工程，或上月实付 "
                    "≥¥20 后领通用券（不限设计软件）", "voucher_void")
            if native is False and shipped is False:
                # v1.14（dot 15:33）：非原生 + 明确未发货即红，不再要求
                # 同时给出实付金额（未发货排除通用券，只剩须原生的 EDA
                # 专用券）；负/畸形实付也不遮此红。
                paid_txt = (f"且上月 PCB 实付 ¥{paid:g} 的订单未发货"
                            if paid is not None else "且上月订单未发货")
                return _finding(
                    coupon, "red",
                    f"{name}：本工程标记为非嘉立创 EDA 原生设计，"
                    f"{paid_txt}（官网：上月实付 ≥¥20 且订单已发货才能"
                    "领通用券；未发货只能领 EDA 专用券，须嘉立创 EDA "
                    "原生设计），此券不适用",
                    "在嘉立创 EDA 原生重绘/另存为原生工程，或待上月订单"
                    "发货后本月领通用券（不限设计软件）", "voucher_void")
            if paid_invalid:
                return _finding(coupon, "unknown",
                                "上月消费金额为负，参数非法待确认",
                                "修正 prior_month_paid_cny 后复检",
                                "unknown")
            if shipped_invalid:
                return _finding(
                    coupon, "unknown",
                    "上月订单发货状态参数非法待确认"
                    "（prior_month_shipped 须 true/false）",
                    "修正 prior_month_shipped 后复检", "unknown")
            if native is False:
                if paid is None:
                    lack = ("缺上月 PCB 实付金额（prior_month_paid_cny）")
                else:
                    lack = ("缺上月 PCB 实付订单是否已发货"
                            "（prior_month_shipped：true/false）")
                why = (f"{name}适用性待确认：本工程标记为非原生，只能用"
                       "通用券（上月 PCB 实付 ≥¥20 且订单已发货可领，"
                       "不限设计软件）；" + lack + "，确认前不要当可用")
            elif paid is not None and paid < 20:
                why = (f"{name}适用性待确认：缺是否嘉立创 EDA 原生设计"
                       f"（JSON 字段 eda_native: true）；上月实付 ¥{paid:g} "
                       "未达通用券门槛 ¥20，只能领 EDA 专用券（须原生），"
                       "确认前不要当可用")
            elif paid is not None and paid >= 20:
                why = (f"{name}适用性待确认：缺是否嘉立创 EDA 原生设计"
                       f"（JSON 字段 eda_native: true）或 上月 PCB 实付订单"
                       f"是否已发货（prior_month_shipped；上月实付 "
                       f"¥{paid:g} ≥¥20，但须订单已发货才能领通用券，"
                       "否则只能领 EDA 专用券（须原生），确认前不要当可用")
            else:
                why = (f"{name}适用性待确认：缺 是否嘉立创 EDA 原生设计"
                       "（eda_native: true）或 上月 PCB 实付金额"
                       "（prior_month_paid_cny：≥¥20 且订单已发货可领"
                       "不限软件的通用券），确认前不要当可用")
            return _finding(coupon, "unknown", why,
                            "补齐 eda_native / prior_month_paid_cny / "
                            "prior_month_shipped 后复检", "unknown")
        if not eda_ok:
            design_txt = "不限设计软件（通用券：上月实付 ≥¥20 且已发货）"
    # 官网免费范围表的「数量 / 出货」须同时成立。最后查缺项，
    # 避免缺声明盖住已知废券原因。工程候选不代表实际下单选择。
    unconfirmed = []
    if qty is None:
        unconfirmed.append("下单数量 5 片（quantity 或 pieces）")
    if panel_state is None:
        unconfirmed.append("单片出货、不拼板（is_panel、panelization 或 panel）")
    if unconfirmed:
        return _finding(
            coupon, "unknown",
            f"{name}无法确认{'、'.join(unconfirmed)}，适用性待确认",
            "请按实际下单选项补齐声明，核对各字段是否有效且一致后复检",
            "unknown")
    if want_finish == "ENIG":
        # v1.15（dot 15:30）：官网 65083 沉金券条件「沉金面积 ≤ 整板
        # 20%」是券适用必需条件，缺/空声明无法证明符合，不能只靠
        # PCB-ENIG-FEE 黄灯降格仍判券绿——缺声明判灰并点名字段。
        raw_area = board.get("enig_area_ratio")
        if raw_area is None or (isinstance(raw_area, str)
                                and not raw_area.strip()):
            return _finding(
                coupon, "unknown",
                f"{name}适用性待确认：官网要求沉金面积 ≤ 整板 20%，"
                "缺 沉金面积占比声明（JSON 字段 enig_area_ratio，0–100 "
                "百分比，如 15 或 \"15%\"），无法确认是否符合 ≤20%，"
                "确认前不要当可用",
                "声明 enig_area_ratio（0–100）后复检；>20% 判红，"
                "或改 OSP 用 OSP 券", "unknown")
        # v1.12（dot 14:46 / 15:03 复核）：官网 65083 明文「符合限定
        # 沉金券范围（2–4/6 层、沉金面积 ≤20% 等）选中后订单金额
        # 应被抵扣至 0 元」——券适用按政策给绿；沉金工艺费实际
        # 结算未证，单列在规则 PCB-ENIG-FEE（黄灯、impact unknown），
        # 不再在券种判定里重复计 surcharge（旧版同一费用双计
        # surcharge2、free_possible=false，且 fix_detail 误导改喷锡）。
        return _finding(
            coupon, "green",
            f"{name}适用（{layers:g} 层沉金、{design_txt}）；官网政策："
            "符合限定沉金券范围（沉金面积 ≤20% 等）应抵扣至 0 元"
            "（65083 第三步/Q7）；实际券资格与结算页实收另见 "
            "PCB-ENIG-FEE 待核（记录口径 2 层 ¥30/4 层 ¥40/6 层 ¥50 "
            "未找到官网页面出处）",
            "结算页核对沉金是否抵扣至 0 元；预算敏感改 OSP（免费券"
            "支持；喷锡按 Q6 不在免费券范围，不要选）",
            "none")
    return _finding(
        coupon, "green",
        f"{name}适用（{layers:g} 层 OSP、{design_txt}；官网核对"
        "尺寸 ≤100x100mm、免费 5 片）；板框/阻焊等免费"
        "范围另看其余规则",
        "下单前核对券面有效期与当期规则", "none")



_BANNED_FIELDS = {
    "is_keyboard": "键盘板", "keyboard": "键盘板",
    "open_source_replica": "开源/复刻板", "replica": "开源/复刻板",
    "craft_board": "工艺品板", "perfboard": "洞洞板",
    "no_electrical_connection": "无电气连接板",
}
_BANNED_CATEGORIES = {"keyboard": "键盘板", "键盘": "键盘板",
                      "craft": "工艺品板", "工艺品": "工艺品板",
                      "perfboard": "洞洞板", "洞洞板": "洞洞板",
                      "replica": "开源/复刻板", "复刻": "开源/复刻板"}


# v0.62 对抗猎杀：board_category 写「开源复刻」/
# open-source/opensource 等复合词曾绕过精确匹配假绿。
# 子串匹配禁用关键词（常规类别 normal/常规 不含这些词）。
_BANNED_CATEGORY_KEYWORDS = (
    (("开源", "复刻", "open-source", "opensource",
      "open_source", "replica"), "开源/复刻板"),
    (("键盘", "keyboard"), "键盘板"),
    (("工艺品", "craft"), "工艺品板"),
    (("洞洞板", "perfboard"), "洞洞板"),
    (("无电气连接", "no-connection", "no_connection",
      "no_electrical"), "无电气连接板"),
)


def _banned_category(board):
    for field, label in _BANNED_FIELDS.items():
        if board.get(field) is True:
            return label
    cat = board.get("board_category")
    if isinstance(cat, str):
        key = cat.strip().lower()
        exact = _BANNED_CATEGORIES.get(key)
        if exact:
            return exact
        for keywords, label in _BANNED_CATEGORY_KEYWORDS:
            if any(kw in key for kw in keywords):
                return label
    return None


_JIEPEI_EXCLUDED_MATERIALS = {
    "copper": "铜基", "copper_base": "铜基", "铜基": "铜基",
    "high_frequency": "高频", "高频": "高频", "hdi": "HDI",
    "fpc": "FPC", "halogen_free": "无卤", "无卤": "无卤",
}
# 明确在捷配券适用范围内的板材声明；未列出的板材字符串
# 不假设可用，报灰灯待核对（v0.45，dot 回归）。
_JIEPEI_ALLOWED_MATERIALS = {
    "fr4", "fr-4", "aluminum", "aluminium", "aluminum_base",
    "aluminium_base", "铝基", "铝基板", "玻纤", "玻纤板",
}


def _jiepei_panel_state(board):
    """拼版状态：True=拼版 / False=显式单板 / None=未知。

    统一 panelization / panel / is_panel 三处声明（v0.45，
    dot 回归）：{enabled: false} 是单板不是拼版；缺失、非法
    形态、多处声明冲突一律未知（灰灯），不假设单板。
    dict 带 rows/cols/separation 视为拼板声明（与 panel.py
    口径一致）；enabled 与行列数矛盾（enabled:false 但
    rows/cols>1）视为冲突未知。
    """
    states = []
    for key in ("panelization", "panel"):
        if key not in board or board[key] is None:
            continue
        val = board[key]
        if val is True:
            states.append(True)
        elif val is False or (isinstance(val, str) and val.strip()
                              .lower() in ("none", "single", "no")):
            states.append(False)
        elif isinstance(val, dict):
            # v1.21：与嘉立创同用 panelization.parse_panelization，
            # 解析失败/矛盾（None）一律未知，不再本地猜单片/拼板
            try:
                import panelization as _pm
                _parsed = _pm.parse_panelization(val)
            except Exception:
                _parsed = None
            if isinstance(_parsed, dict) \
                    and isinstance(_parsed.get("is_panel"), bool):
                states.append(_parsed["is_panel"])
            else:
                states.append(None)
        else:
            states.append(None)
    if "is_panel" in board and board["is_panel"] is not None:
        states.append(board["is_panel"]
                      if isinstance(board["is_panel"], bool) else None)
    if not states or None in states:
        return None
    if True in states and False in states:
        return None
    return states[0]


def _match_jiepei(board, coupon, cap_cny, layer_hi, enterprise_req,
                  qty_cap=5, exact_layers=None):
    """捷配判定（v0.41 官网核对）：240 单双面/铝基 5 片≤¥240；
    400 四层 3 片≤¥400 企业；600 六层 3 片≤¥600 企业；每月领
    2、企业用 2/非企业用 1、当月有效、不支持拼版、禁用类目、
    板材不含铜基/高频/HDI/FPC/无卤。"""
    name = coupon["name_zh"]
    banned = _banned_category(board)
    # v0.70：禁用类目字段写 "true" 等非布尔曾被忽略判绿；
    # 写了就须是布尔，形态畸形灰灯不猜
    malformed_banned = [f for f in _BANNED_FIELDS
                        if f in board and board[f] is not None
                        and not isinstance(board[f], bool)]
    if malformed_banned and not banned:
        return _finding(
            coupon, "unknown",
            f"禁用类目字段 {'/'.join(malformed_banned)} 形态"
            "非法（须为 true/false），适用性待确认",
            "如实填布尔值后复检", "unknown")
    mats = {str(board[k]).strip().lower()
            for k in ("material", "board_material")
            if isinstance(board.get(k), str)
            and board[k].strip()}
    if len(mats) > 1:
        return _finding(
            coupon, "unknown",
            "板材两处声明冲突（material 与 board_material "
            "不一致），适用性待确认",
            "只保留一处板材声明后复检", "unknown")
    if banned:
        return _finding(
            coupon, "red",
            f"本板标记为{banned}，属捷配禁用类目（开源/复刻、"
            "键盘、工艺品、洞洞板、无电气连接板），此券不适用"
            "且违规有撤券风险",
            "换嘉立创券种，或改自研有电气连接的常规板",
            "voucher_void")
    panel_state = _jiepei_panel_state(board)
    if panel_state is True:
        return _finding(
            coupon, "red",
            f"本板为拼版，{name}官网核对不支持拼版，此券不适用",
            "拆成单板下单，或换嘉立创券种",
            "voucher_void")
    material = board.get("material") \
        if board.get("material") is not None \
        else board.get("board_material")
    material_key = material.strip().lower() \
        if isinstance(material, str) else None
    if material_key:
        excluded = _JIEPEI_EXCLUDED_MATERIALS.get(material_key)
        if excluded:
            return _finding(
                coupon, "red",
                f"板材为{excluded}，{name}官网核对板材不含"
                "铜基/高频/HDI/FPC/无卤，此券不适用",
                "换普通板材，或换其他券种/接受付费",
                "voucher_void")
    layers = _num(board, "layers")
    if layers is not None and exact_layers is not None \
            and layers != exact_layers:
        return _finding(
            coupon, "red",
            f"{layers:g} 层与{name}官网核对适用层数 "
            f"{exact_layers} 层不符，此券不适用",
            "按层数选对应档位（240 单双面/400 四层/"
            "600 六层），或换嘉立创券种",
            "voucher_void")
    if layers is not None and layer_hi is not None \
            and layers > layer_hi:
        return _finding(
            coupon, "red",
            f"{layers:g} 层超过{name}官网核对适用上限 "
            f"{layer_hi} 层，此券不适用",
            "升更高档捷配券（400/600 档），或换嘉立创券种",
            "voucher_void")
    enterprise = board.get("enterprise")
    if enterprise_req and enterprise is False:
        return _finding(
            coupon, "red",
            f"{name}官网核对为企业会员专享权益，当前标记非企业，"
            "此券用不了",
            "完成企业认证后复检，或用 240 档/嘉立创券种",
            "voucher_void")
    amount, amount_bad = _num_alias(
        board, "order_amount_cny", "board_amount_cny")
    qty, qty_bad = _num_alias(board, "quantity", "pieces")
    # v0.39 dot 回归：负金额/负片数/非整数片数不得假免费
    # v0.88：金额/片数别名冲突或一侧畸形曾静默取先到
    # 合法值，现不一致一律非法灰灯
    invalid = []
    if amount_bad:
        invalid.append("样板金额非法")
    if qty_bad:
        invalid.append("片数非法")
    if amount is not None and amount < 0:
        invalid.append("样板金额为负")
    if qty is not None and (qty <= 0 or qty != int(qty)):
        invalid.append("片数非法")
    if layers is not None and (layers <= 0 or layers != int(layers)):
        invalid.append("层数非法")
    if invalid:
        return _finding(
            coupon, "unknown",
            f"{name}参数非法（{'、'.join(invalid)}），适用性待确认",
            "修正参数后复检", "unknown")
    used, used_bad = _num_alias(
        board, "coupons_used_this_month",
        "jiepei_used_this_month")
    if used_bad or (used is not None
                    and (used < 0 or used != int(used))):
        return _finding(
            coupon, "unknown",
            f"{name}本月已用张数非法（须为非负整数），待确认",
            "修正 coupons_used_this_month 后复检", "unknown")
    if used is not None and isinstance(enterprise, bool):
        use_cap = 2 if enterprise is True else 1
        if used >= use_cap:
            return _finding(
                coupon, "red",
                f"本月已用 {used:g} 张，达官网核对上限"
                f"（企业每月可用 2 张、非企业 1 张），此券"
                "本月用不了",
                "等下月领券，或换嘉立创券种",
                "voucher_void")
    if used is not None and used >= 2 \
            and not isinstance(enterprise, bool):
        # 企业/非企业上限最高 2 张，会员状态未知也已达上限
        return _finding(
            coupon, "red",
            f"本月已用 {used:g} 张，达官网核对上限"
            "（企业每月可用 2 张、非企业 1 张），此券"
            "本月用不了",
            "等下月领券，或换嘉立创券种",
            "voucher_void")
    missing = []
    if layers is None:
        missing.append("层数（--layers）")
    if panel_state is None:
        missing.append("是否拼版声明（JSON 字段 panelization，"
                       "单板写 false 或 {\"enabled\": false}，"
                       "拼板如实写）")
    if material_key not in _JIEPEI_ALLOWED_MATERIALS:
        missing.append("板材声明（JSON 字段 material，"
                       "如 FR4/铝基；铜基/高频/HDI/FPC/无卤"
                       "不在券范围）")
    if used is None:
        missing.append("本月已用张数（JSON 字段 "
                       "coupons_used_this_month）")
    if enterprise_req and enterprise is not True:
        missing.append("是否企业会员（JSON 字段 enterprise: true）")
    elif not enterprise_req and not isinstance(enterprise, bool):
        missing.append("是否企业会员（JSON 字段 enterprise: "
                       "true/false，决定每月可用张数）")
    if amount is None:
        missing.append("样板金额（JSON 字段 order_amount_cny）")
    if qty is None:
        missing.append("片数（JSON 字段 quantity）")
    if not isinstance(board.get("board_category"), str) \
            or not board["board_category"].strip():
        missing.append("板子类别声明（JSON 字段 board_category，"
                       "常规板写 normal，禁用类目如实写）")
    if _expiry_raw(board)[0] is None:
        missing.append("券到期日（--coupon-expiry YYYY-MM-DD）")
    if missing:
        return _finding(
            coupon, "unknown",
            f"{name}适用性待确认：缺 {'、'.join(missing)}；"
            f"官网核对上限 ¥{cap_cny:g}/{qty_cap} 片、当月"
            "有效、不支持拼版",
            "补齐参数后复检，确认前不要当可用", "unknown")
    over = []
    if amount > cap_cny:
        over.append(f"样板 ¥{amount:g} 超官网核对上限 "
                    f"¥{cap_cny:g}，超出部分大概率自付"
                    "（计费方式待官网核对）")
    if qty is not None and qty > qty_cap:
        over.append(f"{qty:g} 片超官网核对 {qty_cap} 片范围，"
                    "超出大概率自付")
    if over:
        return _finding(
            coupon, "yellow",
            f"{name}方向适用但有自付项：" + "；".join(over),
            "接受超出自付，或减片数/降规格到上限内",
            "surcharge")
    return _finding(
        coupon, "green",
        f"{name}适用（{layers:g} 层、{qty:g} 片、样板 "
        f"¥{amount:g} ≤ ¥{cap_cny:g}，官网核对）；每月领 2、"
        "企业用 2/非企业用 1、当月有效、不支持拼版",
        "下单前核对券面有效期与企业权益状态", "none")


def apply_expiry(finding, board, coupon, today=None):
    """券到期判定：expiry_date 过期红、7 天内临期黄。

    board 字段 expiry_date / coupon_expiry_date（ISO 日期）；
    无字段不判定（目录 expiry_date 为 None，不编造日期）；
    日期格式非法报灰灯。today 可注入便于测试。
    """
    import datetime
    raw, conflict = _expiry_raw(board)
    if raw is None:
        return finding
    if conflict:
        if finding["level"] == "red":
            finding = dict(finding)
            finding["detail"] += ("；另券到期日声明冲突，"
                                   "待核对（不覆盖已知红灯）")
            return finding
        return _finding(
            coupon, "unknown",
            "券到期日声明冲突，是否过期待确认",
            "按券面核对 expiry_date、coupon_expiry_date 和外部传入的"
            "到期日，统一后复检", "unknown")
    try:
        if not isinstance(raw, str) or len(raw.strip()) > 32:
            raise ValueError("expiry not ISO text")
        # v1.18（dot Q31/P2）：Python 3.11+ date.fromisoformat 还接受
        # "20261231"（基本格式）与 "2026-W53-5"（ISO 周日期），文档只
        # 允许 YYYY-MM-DD——旧版这两种也判绿；现严格限 10 位
        # YYYY-MM-DD，其余按格式非法灰灯。
        _s = raw.strip()
        if (len(_s) != 10 or _s[4] != "-" or _s[7] != "-"
                or not (_s[:4].isdigit() and _s[5:7].isdigit()
                        and _s[8:10].isdigit())):
            raise ValueError("expiry not strict YYYY-MM-DD")
        expiry = datetime.date.fromisoformat(_s)
    except ValueError:
        if finding["level"] == "red":
            finding = dict(finding)
            finding["detail"] += (
                f"；另券到期日 {_safe_expiry_repr(raw)} "
                "格式非法，待核对（不覆盖已知红灯）")
            return finding
        return _finding(
            coupon, "unknown",
            f"券到期日 {_safe_expiry_repr(raw)} 不是 ISO "
            "日期（YYYY-MM-DD），是否过期待确认",
            "按券面有效期填 expiry_date 后复检", "unknown")
    if isinstance(today, datetime.datetime):
        today = today.date()
    elif today is not None \
            and not isinstance(today, datetime.date):
        if finding["level"] == "red":
            return finding
        return _finding(
            coupon, "unknown",
            "券到期判定基准日形态非法，是否过期待确认",
            "用合法日期复检", "unknown")
    today = today or datetime.date.today()
    days = (expiry - today).days
    if days < 0:
        return _finding(
            coupon, "red",
            f"券已于 {expiry.isoformat()} 过期（{-days} 天前），"
            "此券用不了",
            "领新券或换其他券种，不要按免费规划下单",
            "voucher_void")
    if days <= 7 and finding["level"] in ("green", "yellow"):
        finding = dict(finding)
        finding["level"] = "yellow"
        # v0.39：临期只是催下单，不是加钱项，impact 不改 surcharge
        finding["detail"] += (f"；券 {expiry.isoformat()} 到期，"
                               f"仅剩 {days} 天，临期尽快下单")
        finding["advice"] = "临期券优先安排下单，过期即失效"
    return finding


def _smt_board_reasons(board):
    """SMT 券独立自查元件红线（v0.74）。

    曾只看传入 findings：--mode pcb_only + --coupon smt
    时 SMT 检查被模式跳过，0.35mm BGA 仍报券绿；
    直接 API findings=None/[] 同样假绿。现按元件声明
    独立判定（v1.01 起阈值从 rules.toml 现读，与 SMT-BGA-04
    <0.5 / SMT-PIN-04 <0.4 同源；读不到时回落内置默认），
    findings 只作补充证据。返回 (red_rule_ids, unknown_details)。"""
    reds, unknowns = set(), []
    bga_min, pin_min = 0.5, 0.4
    try:
        import couponguard as _cg
        _rules = _cg.load_rules().get("rules", {})
        for rid, name in (("SMT-BGA-04", "bga"), ("SMT-PIN-04", "pin")):
            thr = _rules.get(rid, {}).get("condition", {}) \
                .get("threshold")
            if isinstance(thr, (int, float)) and not isinstance(thr, bool) \
                    and thr > 0:
                if name == "bga":
                    bga_min = float(thr)
                else:
                    pin_min = float(thr)
    except Exception:
        pass
    comps = board.get("components") if isinstance(board, dict) \
        else None
    if not isinstance(comps, list) or not comps:
        return reds, ["元件清单缺失"]
    for comp in comps:
        if not isinstance(comp, dict):
            unknowns.append("元件记录形态畸形")
            continue
        seen = False
        for key, rule_id in (("bga_pitch_mm", "SMT-BGA-04"),
                             ("pin_pitch_mm", "SMT-PIN-04")):
            if key not in comp:
                continue
            seen = True
            val = comp.get(key)
            if isinstance(val, str):
                try:
                    val = float(_norm_text(val).strip())
                except ValueError:
                    val = None
            if isinstance(val, bool) \
                    or not isinstance(val, (int, float)) \
                    or not math.isfinite(val) \
                    or not 0 < val <= 10:
                unknowns.append(f"{rule_id} 数据非法")
                continue
            if (val < bga_min - 1e-9 if key == "bga_pitch_mm"
                    else val < pin_min - 1e-9):
                reds.add(rule_id)
        pkg_raw = comp.get("package")
        pkg = _norm_text(pkg_raw).strip().upper() \
            if isinstance(pkg_raw, str) else ""
        if pkg:
            seen = True
            norm = pkg[1:] if len(pkg) > 1 and pkg[0] in "CRL" \
                and pkg[1:].isdigit() else pkg
            if norm in ("0201", "01005"):
                reds.add("SMT-PKG-MICRO")
            elif ("BGA" in pkg or "WLCSP" in pkg) \
                    and "bga_pitch_mm" not in comp:
                unknowns.append("BGA/WLCSP 缺球距数据")
        elif pkg_raw not in (None, ""):
            seen = True
            unknowns.append("封装形态畸形")
        if not seen:
            unknowns.append("元件无封装/间距信息")
    return reds, unknowns


def _match_general(board, coupon, quantity):
    """通用券（v1.05 官网核对 2026-11-17 / 领券页 2026-11-28）。

    官网口径：通用券 = 不限设计软件的免费打样券（OSP 通用券 1–6 层、
    沉金通用券 2–4 层与 6 层），与 EDA 专用券相对；领取门槛为上
    月 PCB 实付 ≥¥20 且订单已发货，未达 ¥20 只能领 EDA 专用券。
    旧版（v0.28 记录口径）把通用券当作「满 ¥20/¥50 档抵扣券」，
    只查 prior_month_paid_cny 即判绿，不查板级免费条件（如 200mm
    大板、8 层、20 片、非 5 片都判绿）——假绿风险。
    现按表面处理分派到 OSP/沉金券同一判定（native_required=False，
    通用券不限设计软件）；缺上月实付金额时：板级已红仍判红，
    否则未知灰灯。v1.11：还须 prior_month_shipped=true（订单已
    发货）——缺发货证据灰、明确未发货红（dot 14:46 反例）。
    """
    paid = _num(board, "prior_month_paid_cny")
    finish = _finish(board)
    if finish == "OSP":
        bf = _match_pcb_finish(board, coupon, quantity, "OSP", 1, 6,
                               native_required=False)
    elif finish == "ENIG":
        bf = _match_pcb_finish(board, coupon, quantity, "ENIG", 2, 6,
                               allowed_layers={2, 3, 4, 6},
                               native_required=False)
    elif finish is None:
        bf = _finding(
            coupon, "unknown",
            "通用券适用性待确认：缺表面处理（--surface-finish）；"
            "通用券仅覆盖无铅 OSP（1–6 层）与沉金（2–4 层及 6 层）"
            "免费打样券",
            "声明表面处理后复检，确认前不要当可用", "unknown")
    else:
        bf = _finding(
            coupon, "red",
            f"表面处理是 {finish}，通用券只覆盖无铅 OSP 与沉金"
            "免费打样券，此券不适用",
            "改表面处理为 OSP/沉金，或换其他券种/按付费下单",
            "voucher_void")
    # v1.14（dot 15:33）：板级硬拒（尺寸/数量/层数/沉金面积/工艺/
    # 拼板等）优先于实付字段非法灰——负付款 + 200mm 曾给券灰/总体红，
    # 现券 finding 直接红。
    if bf["level"] == "red":
        return bf
    shipped, shipped_invalid = _shipped_state(board)
    if shipped is False:
        # v1.21（dot 16:03）：明确未发货即红，优先于实付非法灰——
        # 未发货已排除通用券，负金额等无关畸形不得遮硬拒。
        return _finding(
            coupon, "red",
            "上月 PCB 实付订单未发货，本月还不能领通用券"
            "（官网：上月 PCB 实付 ≥¥20 且订单已发货才能领通用券；"
            "未达或未发货只能领 EDA 专用券），此券暂不可用",
            "待上月订单发货后本月再领通用券，或改用 EDA 专用券"
            "（须嘉立创 EDA 原生设计）", "voucher_void")
    if paid is not None and paid < 0:
        return _finding(coupon, "unknown",
                        "上月消费金额为负，参数非法待确认",
                        "修正 prior_month_paid_cny 后复检",
                        "unknown")
    if paid is not None and paid < 20:
        return _finding(
            coupon, "red",
            f"上月消费 ¥{paid:g} 未达通用券官网核对门槛 ¥20"
            "（上月 PCB 实付 ≥¥20 且订单已发货才能领通用券，未达"
            "只能领 EDA 专用券），此券领不到",
            "改用 OSP/沉金 EDA 专用券（须嘉立创 EDA 原生设计），"
            "或上月消费达标后再领通用券",
            "voucher_void")
    # v1.11：官网 65083（2026-11-17）「上月 PCB 实付 ≥20 元且订单已
    # 发货」才能领通用券；缺发货证据（prior_month_shipped）判灰，明确
    # 未发货判红（已在 paid 检查前），板级已红仍优先。
    if bf["level"] != "red":
        if shipped_invalid:
            return _finding(
                coupon, "unknown",
                "通用券适用性待确认：上月订单发货状态参数非法"
                "（prior_month_shipped 须 true/false）",
                "修正 prior_month_shipped 后复检，确认前不要当可用",
                "unknown")
        if paid is None and shipped is True:
            return _finding(
                coupon, "unknown",
                "通用券适用性待确认：缺上月 PCB 实付金额"
                "（JSON 字段 prior_month_paid_cny）；官网核对门槛为"
                "上月 PCB 实付 ≥¥20 且订单已发货才能领通用券，未达"
                "只能领 EDA 专用券",
                "核对账号上月 PCB 实付后复检，确认前不要当可用",
                "unknown")
        if paid is not None and shipped is None:
            return _finding(
                coupon, "unknown",
                "通用券适用性待确认：缺上月 PCB 实付订单是否已发货"
                "（JSON 字段 prior_month_shipped: true/false）；官网"
                "门槛为上月 PCB 实付 ≥¥20 且订单已发货才能领通用券，"
                "未达或未发货只能领 EDA 专用券",
                "核对上月订单是否已发货后复检，确认前不要当可用",
                "unknown")
    if paid is None and bf["level"] != "red":
        return _finding(
            coupon, "unknown",
            "通用券适用性待确认：缺上月 PCB 实付金额"
            "（JSON 字段 prior_month_paid_cny）或上月订单是否已发货"
            "（prior_month_shipped）；官网核对门槛为"
            "上月 PCB 实付 ≥¥20 且订单已发货才能领通用券，未达"
            "只能领 EDA 专用券",
            "核对账号上月 PCB 实付与发货状态后复检，确认前不要当可用",
            "unknown")
    return bf


def _match_coupon_inner(board, coupon_type, findings=None) -> dict:
    """按所选券判定适用/不适用/待确认，返回 finding dict。

    board 为板子参数 dict（可含 prior_month_paid_cny /
    order_amount_cny / color_silkscreen / eda_native /
    event_registered 等可选字段）；findings 可选（SMT 券借
    SMT-* 红线判定）。不认识的券种返回灰灯，不假绿。
    """
    coupon = get_coupon(coupon_type)
    if coupon is None:
        return {"level": "unknown", "rule_id": "COUPON-UNKNOWN",
                "item": "券种匹配",
                "detail": f"不认识的券种 {coupon_type!r}，可用券种："
                          f"{', '.join(coupon_ids())}（--coupons 看目录）",
                "advice": "用 --coupons 查目录后选券种复检",
                "coupon_impact": "unknown"}
    board = board if isinstance(board, dict) else {}
    cid = coupon["id"]
    if cid in ("osp", "enig", "general"):
        # 官网 65083 免费范围表及 Q2/Q5、37576 六层券规则均要求 5 片。
        # 先排除明确不符的数量，避免通用券缺工艺或其他灰灯遮蔽红灯。
        # 别名冲突、非法、缺失仍交给后续检查，不能据此否掉整张券。
        qty, qty_bad = _num_alias(board, "quantity", "pieces")
        if qty is not None and (qty <= 0 or not qty.is_integer()):
            qty, qty_bad = None, True
        if qty is not None and qty != 5:
            return _jlc_wrong_quantity(coupon, qty, _num(board, "layers"))
        quantity = (qty, qty_bad)
        if cid == "osp":
            return _match_pcb_finish(board, coupon, quantity, "OSP", 1, 6)
        if cid == "enig":
            return _match_pcb_finish(board, coupon, quantity, "ENIG", 2, 6,
                                     allowed_layers={2, 3, 4, 6})
        return _match_general(board, coupon, quantity)
    if cid == "color_silkscreen":
        flag = board.get("color_silkscreen")
        if flag is False:
            return _finding(
                coupon, "red",
                "本板未选彩色丝印，彩色丝印券不适用",
                "下单勾选彩色丝印，或此券留待彩印板使用",
                "voucher_void")
        if flag is not True:
            return _finding(
                coupon, "unknown",
                "彩色丝印券适用性待确认：缺是否选彩色丝印"
                "（JSON 字段 color_silkscreen: true）",
                "确认下单工艺后复检", "unknown")
        return _finding(
            coupon, "green",
            "已选彩色丝印，但 2026-12-29 官网查不到现行"
            "彩色丝印券（活动彩印档另见活动券），以券包"
            "实际显示为准，不要按有券规划",
            "下单前核对券面条件", "none")
    if cid == "lcsc":
        amount, amount_bad = _num_alias(
            board, "order_amount_cny",
            "components_amount_cny")
        if amount_bad:
            return _finding(coupon, "unknown",
                            "订单金额别名冲突/畸形，参数非法待确认",
                            "修正 order_amount_cny 后复检",
                            "unknown")
        if amount is not None and amount < 0:
            return _finding(coupon, "unknown",
                            "订单金额为负，参数非法待确认",
                            "修正 order_amount_cny 后复检", "unknown")
        if amount is None:
            return _finding(
                coupon, "unknown",
                "元器件券适用性待确认：缺元器件订单金额"
                "（JSON 字段 order_amount_cny）；官网核对 "
                "¥15 券满 ¥16 可用等档位，以券面为准",
                "凑单金额确认后复检", "unknown")
        if amount < 16:
            return _finding(
                coupon, "red",
                f"订单 ¥{amount:g} 未达官网核对门槛 ¥16"
                "（¥15 券档，以券面为准），此券用不了",
                "凑单到门槛以上，或留待大额订单", "voucher_void")
        return _finding(
            coupon, "green",
            f"订单 ¥{amount:g} 达到官网核对门槛 ¥16"
            "（¥15 券档）；其余档位/适用品类待核对",
            "下单前核对券面面额与品类限制", "none")
    if cid == "smt":
        smt_reds = [f for f in (findings or [])
                    if isinstance(f, dict)
                    and str(f.get("rule_id", "")).startswith("SMT-")
                    and f.get("level") == "red"]
        # v0.74：独立自查，不依赖调用方 findings/mode
        self_reds, self_unknowns = _smt_board_reasons(board)
        if smt_reds or self_reds:
            ids = "、".join(sorted(
                {f["rule_id"] for f in smt_reds} | self_reds))
            return _finding(
                coupon, "red",
                f"检出经济型 SMT 红线（{ids}），SMT 盲盒券若只"
                "适用经济型则用不了（适用范围待官网核对）",
                "换大间距封装/升标准型 SMT 前先核对券面范围",
                "voucher_void")
        if self_unknowns:
            # v0.70：components=[None]/字符串曾判 SMT 券绿；
            # v0.74：无封装/BGA 缺球距/间距非法同样灰灯
            return _finding(
                coupon, "unknown",
                "SMT 券适用性待确认："
                + "、".join(sorted(set(self_unknowns)))
                + "，无法判断经济型 SMT 准入；额度/适用"
                "范围待官网核对",
                "补齐 components 封装/间距后复检", "unknown")
        return _finding(
            coupon, "green",
            "未检出经济型 SMT 红线，SMT 盲盒券方向适用"
            "（官网核对为盲盒形式）；面额/经济型与标准型"
            "适用范围待核对",
            "下单前核对券面范围", "none")
    if cid in ("3d_print", "cnc"):
        field = "print_model" if cid == "3d_print" else "cnc_model"
        if board.get(field):
            if cid == "3d_print":
                dims = board.get("print_size_mm")
                if dims is not None and not (
                        isinstance(dims, (list, tuple))
                        and len(dims) == 3 and all(
                            _num({"d": d}, "d") is not None
                            and _num({"d": d}, "d") > 0
                            for d in dims)):
                    # v0.70：负数/NaN 尺寸曾判 3D 券绿
                    return _finding(
                        coupon, "unknown",
                        "3D 打印模型尺寸形态非法（须为三个正数 "
                        "mm），适用性待确认",
                        "修正 print_size_mm 后复检", "unknown")
                if isinstance(dims, (list, tuple)) \
                        and len(dims) == 3:
                    caps = (100, 100, 50)
                    if any(d > cap for d, cap in zip(dims, caps)):
                        return _finding(
                            coupon, "red",
                            f"模型尺寸 {dims[0]:g}x{dims[1]:g}x"
                            f"{dims[2]:g}mm 超 3D 打印券官网核对"
                            "上限 100x100x50mm，此券不适用",
                            "缩小/拆分模型，或接受付费打印",
                            "voucher_void")
                return _finding(
                    coupon, "green",
                    "已提供 3D 打印模型参数，3D 打印券方向适用"
                    "（官网核对：X 树脂、每月 1 张、"
                    "≤100x100x50mm）；抵扣额度待核对",
                    "下单前核对材料与券面条件", "none")
            return _finding(
                coupon, "unknown",
                "已提供 CNC 模型参数，但 2026-12-29 官网查不"
                "到现行 CNC 券，以券包实际显示为准，"
                "不要按有券规划",
                "核对券包里是否真有 CNC 券后复检", "unknown")
        return _finding(
            coupon, "unknown",
            f"{coupon['name_zh']}适用于{coupon['applies_to']}，"
            f"当前输入是 PCB 参数、缺模型参数（JSON 字段 "
            f"{field}），适用性待确认，不要拿它抵 PCB 打样",
            "用外壳/结构件模型参数另行核对", "unknown")
    if cid == "event":
        reg = board.get("event_registered")
        if reg is False:
            return _finding(
                coupon, "red",
                "未报名对应活动，活动券领不到/用不了",
                "先报名活动并按要求提交项目/审核", "voucher_void")
        if reg is not True:
            return _finding(
                coupon, "unknown",
                "活动券适用性待确认：缺是否已报名活动"
                "（JSON 字段 event_registered: true）；桌面有灵"
                "记录档位 PCB ¥20/¥50、元器件 ¥30/¥50、"
                "彩印 ¥50，触发条件待官网核对",
                "确认报名与审核状态后复检", "unknown")
        return _finding(
            coupon, "green",
            "已报名活动，活动券方向适用；各档触发条件/有效期"
            "待官网核对",
            "按活动页要求提交后领取，下单前核对券面", "none")
    if cid == "jiepei240":
        return _match_jiepei(board, coupon, 240, 2, False, qty_cap=5)
    if cid == "jiepei400":
        return _match_jiepei(board, coupon, 400, 4, True,
                             qty_cap=3, exact_layers=4)
    if cid == "jiepei600":
        return _match_jiepei(board, coupon, 600, 6, True,
                             qty_cap=3, exact_layers=6)
    return _finding(coupon, "unknown", "券种判定未实现，待确认",
                    "用 --coupons 查目录", "unknown")


def match_coupon(board, coupon_type, findings=None, today=None) -> dict:
    """券种匹配 + 到期判定（v0.30 expiry_date）。"""
    finding = _match_coupon_inner(board, coupon_type, findings=findings)
    coupon = get_coupon(coupon_type)
    if coupon is None or not isinstance(board, dict):
        return finding
    return apply_expiry(finding, board, coupon, today=today)
