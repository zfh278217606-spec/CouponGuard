"""装配审查：DNP / BOM / CPL / 拟装清单 / MPN 的离线确定性核对。

v1.77（dot 21:48）：只做审查，不替代 EDA 导出、不猜测装配意图。
输入全部为匿名合成结构；任何不确定、重复、缺来源或位置范围不明
均降灰并阻断放行，绝不用总数/名称相似推断。

输入字段（所有 ref 均为精确字符串；重复即灰）：
- text_dnp / schematic_dnp / pcb_dnp：各自 DNP 位号列表
- bom / cpl：实际导出包含的位号列表
- approved_install：明确批准的拟装位号列表
- bom_items：[{ref, mpn, value}]（或 mpn/value 两个映射）
- source_sha256：64 位十六进制来源哈希
- conditions：{side, variant, excluded}（side/variant 非空，excluded 列表）
- orientation_complete：bool；placement_range_mm：{x_min,x_max,y_min,y_max}
"""
import math
import re

_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")
_REF_ITEM_KEYS = ("ref", "reference", "designator")
_PASSIVE_VALUE = re.compile(
    r"^\s*\d+(?:\.\d+)?\s*"
    r"(?:[rRkKmMuUnNpP]\d*)?\s*"
    r"(?:ohm|Ω|f|h|v|a|w|%)?\s*$", re.IGNORECASE)
_PASSIVE_CONTENT = re.compile(
    r"(?:ohm|Ω|\b(?:pf|nf|uf|mf|nf|pf|uh|nh|mh|mv|ma|kw|hz|khz|mhz)\b|"
    r"\d\s*(?:%|v|a|w|f|h)\b|\bx5r\b|\bx7r\b|\bx7s\b|\bc0g\b|"
    r"\bnp0\b|\by5v\b)", re.IGNORECASE)


def _finding(level, rule_id, item, detail, advice=""):
    return {"level": level, "rule_id": rule_id, "item": item,
            "detail": detail, "advice": advice,
            "blocks_release": level in ("red", "unknown")}


def _refs(value):
    """返回 (set, invalid, duplicates)。拒绝非字符串/空白/重复。"""
    if not isinstance(value, list):
        return None, False, False
    refs, dup, invalid = set(), False, False
    for entry in value:
        raw = None
        if isinstance(entry, dict):
            for key in _REF_ITEM_KEYS:
                if key in entry:
                    raw = entry[key]
                    break
        else:
            raw = entry
        if not isinstance(raw, str) or not raw.strip() or raw != raw.strip():
            invalid = True
            continue
        ref = raw
        if ref in refs:
            dup = True
        refs.add(ref)
    return refs, invalid, dup


def _looks_like_model(value):
    if not isinstance(value, str):
        return False
    text = value.strip()
    if len(text) < 5 or any(ch.isspace() for ch in text):
        return False
    if "%" in text or _PASSIVE_VALUE.match(text) \
            or _PASSIVE_CONTENT.search(text):
        return False
    if any(tok in text.lower() for tok in ("uf", "nf", "pf", "ohm",
                                           "x7r", "x5r", "c0g", "np0")):
        return False
    if re.fullmatch(r"[0-9.]+", text):
        return False
    return bool(re.search(r"[A-Za-z]", text) and re.search(r"[0-9]", text))


_PLACEHOLDER_EXACT = {
    "tbd", "tba", "unknown", "unk", "n/a", "na", "none", "null", "nil",
    "-", "--", "?", "待定", "未定", "待确认", "未知", "暂定", "dummy",
    "placeholder", "x", "xx", "xxx",
}


def _mpn_placeholder(value):
    """v1.81（dot 22:18）：TBD/unknown/待定等占位不是订购身份。

    只识别占位词，不猜具体厂商/料号；空字符串继续走空 MPN 分支。
    """
    if not isinstance(value, str):
        return False
    text = value.strip()
    if not text:
        return False
    low = text.lower()
    if low in _PLACEHOLDER_EXACT:
        return True
    # TBD / unknown / 待定 后接说明（如 TBD (see BOM)）仍属占位。
    for token in ("tbd", "tba", "unknown", "待定", "未定", "待确认",
                  "未知", "暂定"):
        if low.startswith(token) and (
                len(low) == len(token) or not low[len(token)].isalnum()):
            return True
    return False


def _safe_num(val):
    """v1.79：拒绝超大 int/非有限/非数值，绝不因 float(10**400) 崩溃。"""
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        if abs(val) >= 10 ** 15:
            return None
        return float(val)
    if isinstance(val, float) and math.isfinite(val):
        return val
    return None


def _placement_ok(data):
    if data.get("orientation_complete") is not True:
        return False
    span = data.get("placement_range_mm")
    if not isinstance(span, dict):
        return False
    nums = []
    for key in ("x_min", "x_max", "y_min", "y_max"):
        val = _safe_num(span.get(key))
        if val is None:
            return False
        nums.append(val)
    x_min, x_max, y_min, y_max = nums
    return x_min <= x_max and y_min <= y_max


_VALID_SIDES = {"top", "bottom", "both", "single", "double",
                "top+bottom"}


def _conditions_ok(data):
    cond = data.get("conditions")
    if not isinstance(cond, dict):
        return False
    side = cond.get("side")
    if not isinstance(side, str) or side.strip().lower() not in _VALID_SIDES:
        return False
    variant = cond.get("variant")
    if not isinstance(variant, str) or not variant.strip() \
            or variant != variant.strip():
        return False
    excluded = cond.get("excluded")
    if not isinstance(excluded, list):
        return False
    for item in excluded:
        if not isinstance(item, str) or not item.strip() \
                or item != item.strip():
            return False
    return True


def _mpn_value(data):
    """返回 (mpn_map, value_map, issues)；不静默覆盖重复 ref。"""
    mpn, value, issues = {}, {}, []
    items = data.get("bom_items")
    if isinstance(items, list):
        seen = set()
        for entry in items:
            if not isinstance(entry, dict):
                issues.append("bom_items_entry_not_object")
                continue
            ref = entry.get("ref")
            if not isinstance(ref, str) or not ref.strip() \
                    or ref != ref.strip():
                issues.append("bom_items_ref_invalid")
                continue
            if ref in seen:
                issues.append(f"bom_items_duplicate_ref:{ref}")
                continue
            seen.add(ref)
            mpn[ref] = entry.get("mpn")
            value[ref] = entry.get("value")
        return mpn, value, issues
    if isinstance(data.get("mpn"), dict):
        mpn = dict(data["mpn"])
    if isinstance(data.get("value"), dict):
        value = dict(data["value"])
    return mpn, value, issues


def review_assembly(data):
    """返回 {status, release_allowed, local_consistent, findings, summary}。

    status: "red"（已知矛盾）、"unknown"（意图/来源/位置/MPN 未定）、
    "local_consistent"（仅局部省略一致但不构成全板通过）或
    "insufficient"（输入缺失/重复）。release_allowed 恒为 False：
    本模块不做全板装配放行。
    """
    findings = []
    if not isinstance(data, dict):
        return {"status": "insufficient", "release_allowed": False,
                "local_consistent": False,
                "findings": [_finding(
                    "unknown", "ASSY-INPUT", "装配审查",
                    "输入不是对象，无法核对", "提供匿名结构输入")],
                "summary": {}}
    fields = {}
    bad_source = False
    # v1.79：approved 缺失只阻断放行，不能吞掉独立 DNP/MPN 局部问题。
    for name in ("text_dnp", "schematic_dnp", "pcb_dnp", "bom", "cpl"):
        refs, invalid, dup = _refs(data.get(name))
        if refs is None or invalid or dup:
            bad_source = True
            findings.append(_finding(
                "unknown", "ASSY-SOURCE-REF", "装配审查",
                f"{name} 缺失、非列表、空元素、空白或位号重复，无法做精确唯一连接",
                "为每个来源提供无重复的精确位号列表后复检"))
            fields[name] = set()
        else:
            fields[name] = refs
    approved_refs, approved_invalid, approved_dup = _refs(
        data.get("approved_install"))
    approved_available = not (approved_refs is None or approved_invalid
                              or approved_dup)
    approved = approved_refs if approved_available else set()
    if not approved_available:
        findings.append(_finding(
            "unknown", "ASSY-APPROVED-MISSING", "装配审查",
            "approved_install 缺失、非列表、空白、空元素或重复；"
            "阻断放行但不吞并独立 DNP/BOM/CPL/MPN 局部问题",
            "提供无重复的精确批准拟装清单后复检"))
    if bad_source:
        return {"status": "insufficient", "release_allowed": False,
                "local_consistent": False, "findings": findings,
                "summary": {"source_invalid": True}}

    text_dnp = fields["text_dnp"]
    sch_dnp = fields["schematic_dnp"]
    pcb_dnp = fields["pcb_dnp"]
    bom = fields["bom"]
    cpl = fields["cpl"]
    all_refs = text_dnp | sch_dnp | pcb_dnp | bom | cpl | approved

    # E：来源哈希、side/variant/排除条件、位置/朝向范围不明一律灰。
    sha = data.get("source_sha256")
    if not isinstance(sha, str) or not _HEX64.match(sha):
        findings.append(_finding(
            "unknown", "ASSY-SOURCE-SHA", "装配审查",
            "source_sha256 缺失或不是 64 位十六进制，来源不可绑定",
            "提供原件冻结 SHA-256 后复检"))
    if not _conditions_ok(data):
        findings.append(_finding(
            "unknown", "ASSY-CONDITIONS", "装配审查",
            "side/variant/excluded 条件缺失、非法或形态不明，不能按精确连接比较",
            "补齐合法 side、variant 与 excluded 条件后复检"))
    if not _placement_ok(data):
        findings.append(_finding(
            "unknown", "ASSY-PLACEMENT", "装配审查",
            "封装朝向或位置范围缺失/非法/超大（orientation_complete/"
            "placement_range_mm），同 refs 也不能证明装配可行",
            "补齐有限数值朝向与 XY 范围证据后复检"))

    # BOM 与 CPL 不一致（未被 DNP 解释）先记灰，不靠总数或集合相减洗白。
    if bom != cpl:
        findings.append(_finding(
            "unknown", "ASSY-BOM-CPL", "装配审查",
            f"BOM 与 CPL 位号集合不一致：BOM 独有 {sorted(bom - cpl)}，"
            f"CPL 独有 {sorted(cpl - bom)}，需逐位号核对",
            "逐位号核对 BOM/CPL 与 DNP 排除条件"))

    # A/B/混合/native 双 flag：文本 DNP 与 SCH/PCB flag、BOM/CPL 输出。
    local_consistent = False
    for ref in sorted(text_dnp | sch_dnp | pcb_dnp):
        in_text = ref in text_dnp
        in_sch = ref in sch_dnp
        in_pcb = ref in pcb_dnp
        in_bom = ref in bom
        in_cpl = ref in cpl
        if in_sch and in_pcb and not in_bom and not in_cpl:
            # B：双 flag DNP 且两输出缺失（有无文本均局部一致）；
            # 不产生绿/红，也不是全板装配通过。
            local_consistent = True
            findings.append(_finding(
                "unknown", "ASSY-DNP-LOCAL-CONSISTENT", "装配审查",
                f"{ref}: SCH/PCB 双 DNP flag（text={in_text}）且 BOM/CPL "
                "均缺失，仅局部一致；不证明全板装配意图或其余位号正确",
                "仍需全板拟装清单、批准清单与来源哈希独立确认"))
        elif in_text and not in_sch and not in_pcb and in_bom and in_cpl:
            # A：文本 DNP 与双 flag 拟装、BOM/CPL 均有冲突 -> unknown 阻断。
            findings.append(_finding(
                "unknown", "ASSY-DNP-INTENT", "装配审查",
                f"{ref}: 文本 DNP 与 SCH dnp=no、PCB FP_DNP 未置且 BOM/CPL "
                "均有冲突，装配意图不明；不猜文本优先",
                "由权威装配意图/批准清单确认后复检，暂阻断放行"))
        elif in_sch and in_pcb and (in_bom or in_cpl):
            # 双 native DNP 但输出仍包含：明确具体冲突，不落泛灰。
            findings.append(_finding(
                "unknown", "ASSY-DNP-CONFLICT", "装配审查",
                f"{ref}: SCH/PCB 双 DNP flag（text={in_text}）但 "
                f"BOM={in_bom}/CPL={in_cpl} 仍包含，原生 DNP 与输出冲突",
                "逐字段核对原生 DNP 与导出条件后复检"))
        else:
            # 混合 flag、仅 text 省去双 flag 拟装、声明 DNP 却被输出
            # 包含/缺失等未归类情形：保留具体 ASSY-DNP-CONFLICT，不泛灰。
            findings.append(_finding(
                "unknown", "ASSY-DNP-CONFLICT", "装配审查",
                f"{ref}: 文本/SCH/PCB DNP 与 BOM/CPL 输出不一致组合"
                f"（text={in_text}, sch={in_sch}, pcb={in_pcb}, "
                f"bom={in_bom}, cpl={in_cpl}），装配意图不明",
                "逐字段核对 DNP 与导出条件，不按单一来源覆盖"))

    # C：已批准拟装清单与实际 BOM/CPL 的漏件/多装 -> 明确红。
    # 与 text_dnp 是否存在无关；approved 缺失时只灰不伪造红。
    if approved_available:
        missing_bom = approved - bom
        missing_cpl = approved - cpl
        extra_bom = bom - approved
        extra_cpl = cpl - approved
        if missing_bom or missing_cpl or extra_bom or extra_cpl:
            findings.append(_finding(
                "red", "ASSY-APPROVED-MISMATCH", "装配审查",
                f"批准拟装 {len(approved)} 项与实际不一致："
                f"缺于 BOM {sorted(missing_bom)}、缺于 CPL {sorted(missing_cpl)}、"
                f"BOM 多装 {sorted(extra_bom)}、CPL 多装 {sorted(extra_cpl)}",
                "逐位号修正 BOM/CPL 或批准清单后复检"))

    # D：MPN 为空/非法但 Value 恰似精确型号 -> 只灰并请求权威映射。
    mpn_map, value_map, mpn_issues = _mpn_value(data)
    placeholder_count = 0
    if mpn_issues:
        findings.append(_finding(
            "unknown", "ASSY-BOM-ITEMS", "装配审查",
            f"bom_items 存在重复/畸形位号或条目不唯一：{sorted(set(mpn_issues))}；"
            "不静默覆盖",
            "提供唯一精确 ref 的 BOM 条目后复检"))
    for ref in sorted(bom | cpl):
        mpn = mpn_map.get(ref)
        value = value_map.get(ref)
        mpn_invalid = mpn is not None and not isinstance(mpn, str)
        mpn_empty = mpn is None or (isinstance(mpn, str) and not mpn.strip())
        mpn_placeholder = _mpn_placeholder(mpn)
        if mpn_placeholder:
            placeholder_count += 1
            findings.append(_finding(
                "unknown", "ASSY-MPN-PLACEHOLDER", "装配审查",
                f"{ref}: MPN={mpn!r} 是 TBD/unknown/待定等占位值，"
                "不是权威厂商+可订购身份",
                "请求厂商+可订购料号权威映射后复检；占位值不视为已验证"))
        if mpn_invalid:
            findings.append(_finding(
                "unknown", "ASSY-MPN-INVALID", "装配审查",
                f"{ref}: MPN 为非字符串/非法类型，不能当作有效料号",
                "提供权威字符串 MPN 映射后复检"))
        if (mpn_empty or mpn_invalid) and _looks_like_model(value):
            findings.append(_finding(
                "unknown", "ASSY-MPN-VALUE-MODEL", "装配审查",
                f"{ref}: MPN 为空/非法而 Value={value!r} 恰似精确型号；"
                "不从 Value 推造 MPN",
                "请求权威料号映射后复检"))

    levels = [f["level"] for f in findings]
    if "red" in levels:
        status = "red"
    elif not findings:
        status = "unknown"
        findings.append(_finding(
            "unknown", "ASSY-INCOMPLETE", "装配审查",
            "输入字段完整但未给出任何装配通过证据，不能放行",
            "补齐全板装配验证证据"))
    elif "unknown" in levels:
        status = "unknown"
    else:
        status = "local_consistent"
    return {"status": status, "release_allowed": False,
            "local_consistent": local_consistent,
            "findings": findings,
            "summary": {"joined_refs": len(all_refs),
                        "bom": len(bom), "cpl": len(cpl),
                        "approved": len(approved),
                        "mpn_placeholder_count": placeholder_count}}
