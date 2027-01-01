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
    """返回 (set, invalid, duplicates, alias_conflict)。

    条目若同时含 ref/reference/designator 且值冲突，不静默取第一个；
    视为 invalid 并专报 alias 冲突。
    """
    if not isinstance(value, list):
        return None, False, False, False
    refs, dup, invalid, alias = set(), False, False, False
    for entry in value:
        raw = None
        if isinstance(entry, dict):
            present = [(key, entry[key]) for key in _REF_ITEM_KEYS
                       if key in entry and entry[key] is not None]
            if len(present) > 1 and any(v != present[0][1]
                                        for _, v in present[1:]):
                alias = True
                invalid = True
                continue
            raw = present[0][1] if present else None
        else:
            raw = entry
        if not isinstance(raw, str) or not raw.strip() or raw != raw.strip():
            invalid = True
            continue
        ref = raw
        if ref in refs:
            dup = True
        refs.add(ref)
    return refs, invalid, dup, alias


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
    "placeholder", "x", "xx", "xxx", "dnp", "not available",
    "not_available", "notavailable", "not known", "not_known",
    "notknown", "待定料号", "n.a.", "n.a", "not applicable",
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
    low = " ".join(text.lower().split())
    if low in _PLACEHOLDER_EXACT:
        return True
    # TBD/unknown/待定 后仅接空白或说明标点才算占位；
    # TBD1234 / TBD-1234 等不因前缀/子串误伤。
    for token in ("tbd", "tba", "unknown", "待定", "未定", "待确认",
                  "未知", "暂定"):
        if low.startswith(token):
            rest = low[len(token):]
            if not rest or rest[0].isspace() or rest[0] in "(:：,，;；/":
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
    if isinstance(val, float) and math.isfinite(val) \
            and abs(val) < 10 ** 15:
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


def _conditions_issues(data, approved, fitted=None):
    """v1.83/v1.95：excluded 重复或与批准拟装/实际 fitted 重叠须专项灰。"""
    cond = data.get("conditions")
    if not isinstance(cond, dict):
        return []
    excluded = cond.get("excluded")
    if not isinstance(excluded, list):
        return []
    valid = [x for x in excluded if isinstance(x, str) and x.strip()
             and x == x.strip()]
    issues = []
    seen = set()
    dup = sorted({x for x in valid if x in seen or seen.add(x)})
    if len(valid) != len(excluded) or len(valid) != len(set(valid)):
        issues.append("excluded_duplicate_or_invalid")
    if dup:
        issues.append("excluded_duplicate")
    overlap = sorted(set(valid) & set(approved)) if approved else []
    if overlap:
        issues.append(f"excluded_in_approved:{overlap}")
    if fitted:
        fitted_overlap = sorted(set(valid) & set(fitted))
        if fitted_overlap:
            issues.append(f"excluded_in_fitted:{fitted_overlap}")
    return issues


def _safe_val(value):
    try:
        text = str(value)
    except Exception:
        return "<unprintable>"
    return text[:77] + "..." if len(text) > 80 else text


def _mpn_value(data):
    """返回 (mpn_map, value_map, issues)；不静默覆盖重复 ref。"""
    mpn, value, issues = {}, {}, []
    items = data.get("bom_items")
    if "bom_items" in data and not isinstance(items, list):
        issues.append("bom_items_not_list")
    if "mpn" in data and not isinstance(data.get("mpn"), dict):
        issues.append("mpn_map_not_dict")
    if "value" in data and not isinstance(data.get("value"), dict):
        issues.append("value_map_not_dict")
    if isinstance(items, list):
        seen = set()
        for entry in items:
            if not isinstance(entry, dict):
                issues.append("bom_items_entry_not_object")
                continue
            present = [(k, entry[k]) for k in _REF_ITEM_KEYS
                       if k in entry and entry[k] is not None]
            if len(present) > 1 and any(v != present[0][1]
                                        for _, v in present[1:]):
                issues.append("bom_items_ref_alias_conflict")
                continue
            ref = present[0][1] if present else None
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
        # 双来源（bom_items 与 mpn/value 映射）同时存在时不得静默优先；
        # 冲突/额外键以 issue 标记，仍保留 bom_items 值供审查但不洗白。
        if isinstance(data.get("mpn"), dict):
            for ref, val in data["mpn"].items():
                if not isinstance(ref, str) or not ref.strip() \
                        or ref != ref.strip():
                    issues.append("mpn_map_key_invalid")
                    continue
                if ref not in mpn:
                    issues.append(f"mpn_map_extra_ref:{ref}")
                elif mpn[ref] != val:
                    issues.append(f"mpn_source_conflict:{ref}")
        if isinstance(data.get("value"), dict):
            for ref, val in data["value"].items():
                if not isinstance(ref, str) or not ref.strip() \
                        or ref != ref.strip():
                    issues.append("value_map_key_invalid")
                    continue
                if ref not in value:
                    issues.append(f"value_map_extra_ref:{ref}")
                elif value[ref] != val:
                    issues.append(f"value_source_conflict:{ref}")
        return mpn, value, issues
    if isinstance(data.get("mpn"), dict):
        for ref, val in data["mpn"].items():
            if not isinstance(ref, str) or not ref.strip() \
                    or ref != ref.strip():
                issues.append("mpn_map_key_invalid")
                continue
            mpn[ref] = val
    if isinstance(data.get("value"), dict):
        for ref, val in data["value"].items():
            if not isinstance(ref, str) or not ref.strip() \
                    or ref != ref.strip():
                issues.append("value_map_key_invalid")
                continue
            value[ref] = val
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
    available = {}
    bad_source = False
    # v1.83（dot 22:33）：缺失/None 来源仅标该来源不可用，继续独立
    # approved 漏装红与 BOM/CPL 差；语法错误/重复 ref 仍 insufficient。
    # v1.89（dot 23:04）：畸形/重复无关来源只在最后不降级独立红，
    # 绝不 early-return 吞 approved/BOM/CPL 已明确红。
    for name in ("text_dnp", "schematic_dnp", "pcb_dnp", "bom", "cpl"):
        refs, invalid, dup, alias = _refs(data.get(name))
        if refs is None:
            findings.append(_finding(
                "unknown", "ASSY-SOURCE-REF", "装配审查",
                f"{name} 缺失或非列表，该来源不可用；"
                "继续其他独立批准/BOM/CPL/MPN 检查，不吞已知红",
                "补齐无重复精确位号列表后复检"))
            fields[name] = set()
            available[name] = False
        elif alias:
            bad_source = True
            findings.append(_finding(
                "unknown", "ASSY-SOURCE-REF-CONFLICT", "装配审查",
                f"{name} 条目 ref/reference/designator 别名值冲突，"
                "拒绝静默取第一个",
                "每个位号只保留一个权威 ref 别名后复检"))
            fields[name] = set()
            available[name] = False
        elif invalid or dup:
            bad_source = True
            findings.append(_finding(
                "unknown", "ASSY-SOURCE-REF", "装配审查",
                f"{name} 含空白/空元素/畸形或重复位号，无法做精确唯一连接；"
                "继续其他独立检查",
                "为每个来源提供无重复的精确位号列表后复检"))
            fields[name] = set()
            available[name] = False
        else:
            fields[name] = refs
            available[name] = True
    approved_refs, approved_invalid, approved_dup, approved_alias = _refs(
        data.get("approved_install"))
    approved_available = not (approved_refs is None or approved_invalid
                              or approved_dup or approved_alias)
    approved = approved_refs if approved_available else set()
    if approved_alias:
        findings.append(_finding(
            "unknown", "ASSY-SOURCE-REF-CONFLICT", "装配审查",
            "approved_install 条目 ref/reference/designator 别名值冲突，"
            "拒绝静默取第一个",
            "每个位号只保留一个权威 ref 别名后复检"))
    if not approved_available:
        findings.append(_finding(
            "unknown", "ASSY-APPROVED-MISSING", "装配审查",
            "approved_install 缺失、非列表、空白、空元素、重复或别名冲突；"
            "阻断放行但不吞并独立 DNP/BOM/CPL/MPN 局部问题",
            "提供无重复的精确批准拟装清单后复检"))

    text_dnp = fields["text_dnp"]
    sch_dnp = fields["schematic_dnp"]
    pcb_dnp = fields["pcb_dnp"]
    bom = fields["bom"]
    cpl = fields["cpl"]
    text_avail = available["text_dnp"]
    sch_avail = available["schematic_dnp"]
    pcb_avail = available["pcb_dnp"]
    bom_avail = available["bom"]
    cpl_avail = available["cpl"]
    all_refs = text_dnp | sch_dnp | pcb_dnp | bom | cpl | approved

    # E：来源哈希、side/variant/排除条件、位置/朝向范围不明一律灰。
    sha = data.get("source_sha256")
    if not isinstance(sha, str) or len(sha) != 64 \
            or not _HEX64.fullmatch(sha):
        findings.append(_finding(
            "unknown", "ASSY-SOURCE-SHA", "装配审查",
            "source_sha256 缺失、含换行/空白或不是恰好 64 位十六进制，"
            "来源不可绑定",
            "提供原件冻结 SHA-256（无换行）后复检"))
    conditions_ok = _conditions_ok(data)
    if not conditions_ok:
        findings.append(_finding(
            "unknown", "ASSY-CONDITIONS", "装配审查",
            "side/variant/excluded 条件缺失、非法或形态不明，不能按精确连接比较",
            "补齐合法 side、variant 与 excluded 条件后复检"))
    fitted_set = set()
    if bom_avail:
        fitted_set |= bom
    if cpl_avail:
        fitted_set |= cpl
    cond_issues = _conditions_issues(data, approved, fitted_set)
    if cond_issues:
        findings.append(_finding(
            "unknown", "ASSY-CONDITIONS-CONFLICT", "装配审查",
            f"conditions.excluded 语义冲突/重复/与批准拟装重叠："
            f"{cond_issues}，不静默接受",
            "去除重复 excluded 并核对 excluded 与批准拟装范围后复检"))
    if not _placement_ok(data):
        findings.append(_finding(
            "unknown", "ASSY-PLACEMENT", "装配审查",
            "封装朝向或位置范围缺失/非法/超大（orientation_complete/"
            "placement_range_mm），同 refs 也不能证明装配可行",
            "补齐有限数值朝向与 XY 范围证据后复检"))

    # BOM 与 CPL 不一致（未被 DNP 解释）先记灰；仅两来源均可用时比较。
    if bom_avail and cpl_avail and bom != cpl:
        findings.append(_finding(
            "unknown", "ASSY-BOM-CPL", "装配审查",
            f"BOM 与 CPL 位号集合不一致：BOM 独有 {sorted(bom - cpl)}，"
            f"CPL 独有 {sorted(cpl - bom)}，需逐位号核对",
            "逐位号核对 BOM/CPL 与 DNP 排除条件"))

    # A/B/混合/native 双 flag；缺失来源不猜意图，保留具体冲突/局部一致。
    local_consistent = False
    dnp_refs = text_dnp | sch_dnp | pcb_dnp
    dnp_avail = text_avail and sch_avail and pcb_avail
    for ref in sorted(dnp_refs):
        in_text = ref in text_dnp
        in_sch = ref in sch_dnp
        in_pcb = ref in pcb_dnp
        in_bom = ref in bom
        in_cpl = ref in cpl
        if not dnp_avail:
            if sch_avail and pcb_avail and in_sch and in_pcb \
                    and bom_avail and cpl_avail \
                    and not in_bom and not in_cpl:
                local_consistent = True
                findings.append(_finding(
                    "unknown", "ASSY-DNP-LOCAL-CONSISTENT", "装配审查",
                    f"{ref}: SCH/PCB 双 DNP flag 且 BOM/CPL 均缺失，"
                    f"但来源缺失（text={text_avail}, sch={sch_avail}, "
                    f"pcb={pcb_avail}）仅局部一致，不证明全板意图",
                    "补齐缺失 DNP 来源、批准清单与来源哈希后复检"))
            else:
                findings.append(_finding(
                    "unknown", "ASSY-DNP-CONFLICT", "装配审查",
                    f"{ref}: DNP 来源缺失/不全（text={text_avail}, "
                    f"sch={sch_avail}, pcb={pcb_avail}），"
                    "无法完整判定装配意图，不猜",
                    "补齐缺失 DNP 来源后逐位号复检"))
            continue
        if in_sch and in_pcb and bom_avail and cpl_avail \
                and not in_bom and not in_cpl:
            local_consistent = True
            findings.append(_finding(
                "unknown", "ASSY-DNP-LOCAL-CONSISTENT", "装配审查",
                f"{ref}: SCH/PCB 双 DNP flag（text={in_text}）且 BOM/CPL "
                "均缺失，仅局部一致；不证明全板装配意图或其余位号正确",
                "仍需全板拟装清单、批准清单与来源哈希独立确认"))
        elif in_text and not in_sch and not in_pcb \
                and bom_avail and cpl_avail and in_bom and in_cpl:
            findings.append(_finding(
                "unknown", "ASSY-DNP-INTENT", "装配审查",
                f"{ref}: 文本 DNP 与 SCH dnp=no、PCB FP_DNP 未置且 BOM/CPL "
                "均有冲突，装配意图不明；不猜文本优先",
                "由权威装配意图/批准清单确认后复检，暂阻断放行"))
        elif in_sch and in_pcb and (
                (bom_avail and in_bom) or (cpl_avail and in_cpl)):
            findings.append(_finding(
                "unknown", "ASSY-DNP-CONFLICT", "装配审查",
                f"{ref}: SCH/PCB 双 DNP flag（text={in_text}）但 "
                f"BOM={in_bom}/CPL={in_cpl} 仍包含，原生 DNP 与输出冲突",
                "逐字段核对原生 DNP 与导出条件后复检"))
        else:
            findings.append(_finding(
                "unknown", "ASSY-DNP-CONFLICT", "装配审查",
                f"{ref}: 文本/SCH/PCB DNP 与 BOM/CPL 输出不一致组合"
                f"（text={in_text}, sch={in_sch}, pcb={in_pcb}, "
                f"bom={in_bom}, cpl={in_cpl}），装配意图不明",
                "逐字段核对 DNP 与导出条件，不按单一来源覆盖"))

    # C：批准拟装清单与实际 BOM/CPL 的漏件/多装 -> 明确红；
    # 对每个可用来源独立比较，缺 BOM 不吞 CPL 的明确差。
    if approved_available:
        missing_bom = approved - bom if bom_avail else set()
        missing_cpl = approved - cpl if cpl_avail else set()
        extra_bom = bom - approved if bom_avail else set()
        extra_cpl = cpl - approved if cpl_avail else set()
        if missing_bom or missing_cpl or extra_bom or extra_cpl:
            scope = "" if conditions_ok else (
                "；side/variant/excluded 条件未定，批准集差仅限当前输入 scope，"
                "不代表实板/实物")
            findings.append(_finding(
                "red", "ASSY-APPROVED-MISMATCH", "装配审查",
                f"批准拟装 {len(approved)} 项与实际可用来源不一致："
                f"缺于 BOM {sorted(missing_bom)}（BOM可用={bom_avail}）、"
                f"缺于 CPL {sorted(missing_cpl)}（CPL可用={cpl_avail}）、"
                f"BOM 多装 {sorted(extra_bom)}、CPL 多装 {sorted(extra_cpl)}"
                + scope,
                "逐位号修正 BOM/CPL 或批准清单后复检"))

    # D：MPN 为空/占位/非法但 Value 恰似精确型号 -> 只灰并请求权威映射。
    mpn_map, value_map, mpn_issues = _mpn_value(data)
    issues = list(mpn_issues)
    if bom_avail and isinstance(data.get("bom_items"), list) \
            and set(mpn_map) != bom:
        issues.append("bom_items_refs_vs_bom")
    if bom_avail and not isinstance(data.get("bom_items"), list):
        extra_mpn = set(mpn_map) - bom
        extra_val = set(value_map) - bom
        if extra_mpn:
            issues.append("mpn_map_extra_ref_without_bom_items:"
                          + ",".join(sorted(map(str, extra_mpn))))
        if extra_val:
            issues.append("value_map_extra_ref_without_bom_items:"
                          + ",".join(sorted(map(str, extra_val))))
    conflict_markers = ("source_conflict", "extra_ref", "refs_vs_bom",
                        "map_not_dict", "bom_items_not_list", "key_invalid",
                        "alias_conflict")
    source_conflicts = [i for i in issues
                        if any(m in i for m in conflict_markers)]
    plain_issues = [i for i in issues if i not in source_conflicts]
    if plain_issues:
        findings.append(_finding(
            "unknown", "ASSY-BOM-ITEMS", "装配审查",
            f"bom_items 存在重复/畸形位号或条目不唯一：{sorted(set(plain_issues))}；"
            "不静默覆盖",
            "提供唯一精确 ref 的 BOM 条目后复检"))
    if source_conflicts:
        findings.append(_finding(
            "unknown", "ASSY-MPN-SOURCE-CONFLICT", "装配审查",
            f"bom_items 与 mpn/value 映射或 bom 位号来源冲突："
            f"{sorted(set(source_conflicts))}，不静默优先",
            "统一为单一权威 BOM 料号来源后复检"))
    placeholder_count = 0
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
                f"{ref}: MPN={mpn!r} 是 TBD/unknown/DNP/待定等占位值，"
                "不是权威厂商+可订购身份",
                "请求厂商+可订购料号权威映射后复检；占位值不视为已验证"))
        if mpn_empty:
            findings.append(_finding(
                "unknown", "ASSY-MPN-EMPTY", "装配审查",
                f"{ref}: MPN 为空（即使 Value={_safe_val(value)!r} 是普通无源规格），"
                "也不能证明订购身份/料号已验",
                "提供权威厂商+可订购 MPN 后复检"))
        if mpn_invalid:
            findings.append(_finding(
                "unknown", "ASSY-MPN-INVALID", "装配审查",
                f"{ref}: MPN 为非字符串/非法类型，不能当作有效料号",
                "提供权威字符串 MPN 映射后复检"))
        if (mpn_empty or mpn_invalid) and _looks_like_model(value):
            findings.append(_finding(
                "unknown", "ASSY-MPN-VALUE-MODEL", "装配审查",
                f"{ref}: MPN 为空/非法而 Value={_safe_val(value)!r} 恰似精确型号；"
                "不从 Value 推造 MPN",
                "请求权威料号映射后复检"))

    levels = [f["level"] for f in findings]
    if "red" in levels:
        status = "red"
    elif bad_source:
        status = "insufficient"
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
