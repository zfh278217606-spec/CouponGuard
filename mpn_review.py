"""v1.82（dot 22:18 后续）：批准 MPN 与实际料号身份/功能/封装审查 API。

纯标准库、仅审查：不提供替代料推荐/采购决策，release_allowed 恒 False。
精确比较 MPN 字符串，不做大小写/后缀规范化（例如保留 -1 等功能后缀）；
三类结果分开：
- 采购/订购差异（同功能同封装但 MPN 不同）→ MPN-PURCHASE-DIFF unknown；
- 明确功能或封装冲突 → MPN-FUNCTION-PACKAGE-CONFLICT red；
- 批准/实际/厂商/功能/封装权威缺失或占位 → unknown 灰灯。
"""
import re

_FINDING_KEYS = ("level", "rule_id", "item", "detail", "advice")
_PLACEHOLDER_EXACT = {
    "tbd", "tba", "unknown", "unk", "n/a", "na", "none", "null", "nil",
    "-", "--", "?", "待定", "未定", "待确认", "未知", "暂定", "dummy",
    "placeholder", "x", "xx", "xxx", "dnp", "not available",
    "not_available", "notavailable", "not known", "not_known",
    "notknown", "待定料号", "n.a.", "n.a", "not applicable",
}


def _finding(level, rule_id, item, detail, advice=""):
    return {"level": level, "rule_id": rule_id, "item": item,
            "detail": detail, "advice": advice,
            "coupon_impact": "unknown" if level == "unknown" else "none",
            "source": "review"}


def _safe_val(value):
    """任何输入（含 10**5000 超大 int）都可安全放入 detail，不触发 repr 位数异常。"""
    try:
        text = str(value)
    except Exception:
        return "<unprintable>"
    if len(text) > 80:
        return text[:77] + "..."
    return text


def _placeholder(value):
    if not isinstance(value, str):
        return False
    text = value.strip()
    if not text:
        return False
    low = " ".join(text.lower().split())
    if low in _PLACEHOLDER_EXACT:
        return True
    for token in ("tbd", "tba", "unknown", "待定", "未定", "待确认",
                  "未知", "暂定"):
        if low.startswith(token):
            rest = low[len(token):]
            if not rest or rest[0].isspace() or rest[0] in "(:：,，;；/":
                return True
    return False


def _valid_mpn(value):
    return isinstance(value, str) and bool(value.strip()) \
        and value == value.strip() and not _placeholder(value)


def _valid_text(value):
    return isinstance(value, str) and bool(value.strip()) \
        and value == value.strip() and not _placeholder(value)


def _index_entries(entries, side, findings):
    """按 ref 唯一索引；重复/畸形/空白位号均不静默覆盖。

    返回 (index, ok, conflict_refs)；同一 ref 重复且内容矛盾时按组
    只报一次 MPN-DUPLICATE-CONFLICT，顺序无关，且该 ref 不进入红/灰比较。
    """
    index = {}
    conflict_refs = set()
    if entries is None:
        findings.append(_finding(
            "unknown", "MPN-SOURCE-MISSING", f"{side} MPN 清单",
            f"{side} 缺失，不能核对批准料号与实际料号身份",
            f"提供无重复的精确 ref {side} 清单后复检"))
        return index, False, conflict_refs
    if not isinstance(entries, list):
        findings.append(_finding(
            "unknown", "MPN-SOURCE-SHAPE", f"{side} MPN 清单",
            f"{side} 不是条目列表，无法做精确比较",
            f"提供条目列表后复检"))
        return index, False, conflict_refs
    ok = True
    groups = {}
    for entry in entries:
        if not isinstance(entry, dict):
            ok = False
            findings.append(_finding(
                "unknown", "MPN-SOURCE-REF", f"{side} MPN 清单",
                "条目不是对象，无法确认位号", "提供对象条目后复检"))
            continue
        ref = entry.get("ref")
        if not isinstance(ref, str) or not ref.strip() \
                or ref != ref.strip():
            ok = False
            findings.append(_finding(
                "unknown", "MPN-SOURCE-REF", f"{side} MPN 清单",
                "位号缺失、非字符串或含首尾空白，不能做精确连接",
                "使用精确位号后复检"))
            continue
        groups.setdefault(ref, []).append(entry)
    for ref, items in groups.items():
        if len(items) > 1:
            ok = False
            distinct = any(item != items[0] for item in items[1:])
            if distinct:
                conflict_refs.add(ref)
                findings.append(_finding(
                    "unknown", "MPN-DUPLICATE-CONFLICT", f"{side} MPN 清单",
                    f"{ref}: 位号重复且记录内容互相矛盾；"
                    "按组只报一次、顺序无关，保持 unknown 且不进入红/灰比较",
                    "为每个位号仅保留一条权威记录后复检"))
            findings.append(_finding(
                "unknown", "MPN-SOURCE-REF", f"{side} MPN 清单",
                f"{ref}: 位号重复，不静默覆盖", "去重后复检"))
            continue
        index[ref] = items[0]
    return index, ok, conflict_refs


def _class_missing(entry, key):
    value = entry.get(key) if isinstance(entry, dict) else None
    return not _valid_text(value)


def review_mpn_identity(data):
    """返回 {status, release_allowed, findings, summary}。

    data: {"approved":[{"ref","mpn","manufacturer","function_class",
    "package"}], "actual":[{...}]}。缺任何权威字段都灰灯，不猜。
    """
    findings = []
    if not isinstance(data, dict):
        return {"status": "unknown", "release_allowed": False,
                "findings": [_finding(
                    "unknown", "MPN-INPUT", "MPN 身份审查",
                    "输入不是对象，无法核对", "提供匿名结构输入")],
                "summary": {}}
    approved, _, appr_conf = _index_entries(
        data.get("approved"), "approved", findings)
    actual, _, act_conf = _index_entries(
        data.get("actual"), "actual", findings)
    conflict_refs = appr_conf | act_conf
    refs = sorted((set(approved) | set(actual)) - conflict_refs)
    counts = {"exact": 0, "purchase_diff": 0, "conflict": 0,
              "missing": 0}
    for ref in refs:
        a = approved.get(ref)
        b = actual.get(ref)
        if a is None:
            counts["missing"] += 1
            findings.append(_finding(
                "unknown", "MPN-APPROVAL-MISSING", ref,
                "实际 BOM 有该位号但批准拟装 MPN 清单缺失",
                "提供批准 MPN/厂商/功能/封装权威清单后复检"))
            continue
        if b is None:
            counts["missing"] += 1
            findings.append(_finding(
                "unknown", "MPN-ACTUAL-MISSING", ref,
                "批准清单有该位号但实际 BOM 料号缺失",
                "提供实际 BOM 料号后复检"))
            continue
        approved_mpn = a.get("mpn")
        actual_mpn = b.get("mpn")
        if not _valid_mpn(approved_mpn):
            counts["missing"] += 1
            findings.append(_finding(
                "unknown", "MPN-APPROVED-INVALID", ref,
                f"批准 MPN={_safe_val(approved_mpn)!r} 为空/占位/非字符串/含空白，"
                "不是权威可订购身份",
                "提供权威批准 MPN 后复检"))
            continue
        if not _valid_mpn(actual_mpn):
            counts["missing"] += 1
            findings.append(_finding(
                "unknown", "MPN-ACTUAL-INVALID", ref,
                f"实际 MPN={_safe_val(actual_mpn)!r} 为空/占位/非字符串/含空白，"
                "不能与批准料号比较",
                "提供权威实际 MPN 后复检"))
            continue
        # 厂商/功能/封装：任何一侧缺失或占位都保持灰灯，不猜冲突。
        missing_fields = []
        for key, label in (("manufacturer", "厂商"),
                           ("function_class", "功能类别"),
                           ("package", "封装")):
            if _class_missing(a, key) or _class_missing(b, key):
                missing_fields.append(label)
        if missing_fields:
            counts["missing"] += 1
            findings.append(_finding(
                "unknown", "MPN-CLASS-MISSING", ref,
                f"缺少权威{'/'.join(missing_fields)}元数据，"
                "无法判断相同/采购差异/功能封装冲突",
                "补齐批准与实际厂商/功能/封装权威字段后复检"))
            continue
        manufacturer_diff = \
            a.get("manufacturer") != b.get("manufacturer")
        function_diff = a.get("function_class") != b.get("function_class")
        package_diff = a.get("package") != b.get("package")
        if approved_mpn == actual_mpn:
            if manufacturer_diff or function_diff or package_diff:
                counts["conflict"] += 1
                findings.append(_finding(
                    "unknown", "MPN-CLASS-CONFLICT", ref,
                    "同一 MPN 但批准/实际厂商/功能/封装元数据互相矛盾，"
                    "权威分类不足，不猜哪侧正确",
                    "核对权威目录/批准清单后复检"))
            else:
                counts["exact"] += 1
                findings.append(_finding(
                    "unknown", "MPN-EXACT-MATCH", ref,
                    "批准与实料 MPN 精确一致且厂商/功能/封装元数据一致；"
                    "仅料号身份一致，不等全板装配/采购/功能验证",
                    "仍需批准清单与全板装配审查，不解释为放行"))
            continue
        # MPN 不同：不做大小写/后缀规范化；功能或封装明确冲突判红。
        if function_diff or package_diff:
            counts["conflict"] += 1
            findings.append(_finding(
                "red", "MPN-FUNCTION-PACKAGE-CONFLICT", ref,
                f"批准 MPN={_safe_val(approved_mpn)!r}（function="
                f"{_safe_val(a.get('function_class'))!r}, package={_safe_val(a.get('package'))!r}）"
                f"与实际 MPN={_safe_val(actual_mpn)!r}（function="
                f"{_safe_val(b.get('function_class'))!r}, package={_safe_val(b.get('package'))!r}）"
                "存在明确功能/封装冲突；不按后缀或名称相似归一化",
                "按权威批准清单与目录核对后修正，不做替代推荐"))
        elif manufacturer_diff:
            counts["purchase_diff"] += 1
            findings.append(_finding(
                "unknown", "MPN-MANUFACTURER-DIFF", ref,
                f"批准 MPN={_safe_val(approved_mpn)!r} 与实际 MPN={_safe_val(actual_mpn)!r} "
                "厂商不同、功能/封装元数据相同；采购/品牌变体需权威确认，"
                "不等于批准料号相同",
                "由批准清单/采购权威确认后复检"))
        else:
            counts["purchase_diff"] += 1
            findings.append(_finding(
                "unknown", "MPN-PURCHASE-DIFF", ref,
                f"批准 MPN={_safe_val(approved_mpn)!r} 与实际 MPN={_safe_val(actual_mpn)!r} "
                "功能/封装元数据相同但订购 MPN 不同（如包装/载带差异）；"
                "采购不同标记，不等同批准料号，不丢弃后缀规范化",
                "由批准清单/采购权威确认是否允许该订购差异后复检"))
    # 跨 ref 同一 MPN 但厂商/功能/封装元数据不一致 -> 灰灯，不猜哪条权威。
    by_mpn = {}
    for side_entries in (approved, actual):
        for ref, entry in side_entries.items():
            if ref in conflict_refs or not isinstance(entry, dict):
                continue
            mpn = entry.get("mpn")
            if not _valid_mpn(mpn):
                continue
            manufacturer = entry.get("manufacturer")
            function_class = entry.get("function_class")
            package = entry.get("package")
            # v1.94（dot 00:03 P0）：JSON list/dict 等不可哈希元数据
            # 不得送进 set() 触发 TypeError 吞已算独立红；仅合法文本参与。
            if not (_valid_text(manufacturer)
                    and _valid_text(function_class)
                    and _valid_text(package)):
                continue
            by_mpn.setdefault(mpn, set()).add(
                (manufacturer, function_class, package))
    for mpn, metas in sorted(by_mpn.items()):
        if len(metas) > 1:
            findings.append(_finding(
                "unknown", "MPN-CROSS-REF-CLASS-CONFLICT", "跨位号 MPN 元数据",
                f"同一 MPN={_safe_val(mpn)!r} 在不同记录中厂商/功能/封装"
                "元数据不一致；跨位号权威分类冲突，不猜哪条正确",
                "核对权威目录/批准清单后复检"))
            counts["missing"] += 1

    levels = [f["level"] for f in findings]
    status = "red" if "red" in levels else "unknown"
    return {"status": status, "release_allowed": False,
            "findings": findings,
            "summary": {"refs": len(refs), **counts}}
