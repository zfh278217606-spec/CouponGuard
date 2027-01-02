"""CouponGuard 官方 DRC 聚合桥（v0.8 骨架，v0.11 按真机证据修复）。

定位：官方 DRC（嘉立创 EDA 桌面端）查电气/几何硬伤最准，
CouponGuard 不复刻，只做聚合——把官方结果归一化成与自有规则
同一套 Finding 结构（level/rule_id/item/detail/advice/
coupon_impact），做中文归因，并与自有 Finding 去重（官方优先）。

dot 真机证据（嘉立创 EDA 专业版 V4.1.140）：官方 DRC 经内部
API eda.pcb_Drc.check(strict, userInterface, includeVerboseError)
调用；无违规 passed=true、details=[]；有违规 passed=false，
details 是嵌套分类树——顶层节点 {name, count, list}（如
Clearance Error / Physical Error），叶子含 errorType /
errorObjType(Track/Pad/Via) / errorInfo / globalIndex /
pos{x,y} / objs。v0.11 的 normalize_official_findings 递归
展开分类树逐叶子成 Finding，并校验 count 与实际叶子数，
不一致附加灰灯；旧扁平形态（list / 含 findings|errors|
results|violations 键的 dict / 单条 dict）保持兼容。

当前状态（重要）：内部 API 的结果形态已实机确认，但从本工具
进程内调用该 API 的通道尚未接通，本模块不编造命令名。已实现：
- probe_lceda()：探测 lceda-pro 是否在 PATH，跑 --help 捕获摘要；
  找不到/超时/非零退出一律结构化返回不可用原因，不抛异常。
- normalize_official_findings(raw)：上述归一化，rule_id 前缀
  OFFICIAL-，source="official"；pos/globalIndex/errorObjType/
  errorInfo/objs 原样保留，pos 单位未经证据确认不换算冒充 mm。
- check_official_drc(ir_or_path, raw=None)：raw 提供时归一化；
  未提供时无论探测结果如何都报 ⚪ 灰灯阻断绿灯。
- merge_official_findings(own, official)：实际报告保留全部自有发现；
  只对同一已识别官方报告内完整原生身份与原始叶证据一致者去重。
- dedupe_findings(findings)：历史兼容的类别/位置启发式接口，
  不用于实际自有+官方报告合并。

等 dot 复跑确认调用通道后，再把真实调用接进
check_official_drc；在此之前绝不假装跑过官方 DRC。
"""
import hashlib
import json
import math
import re
import shutil
import subprocess

# lceda-pro 候选命令名（官方 CLI 文档称 lceda-pro；其余为容错候选，
# 探测到哪个用哪个，探测结果如实报告，不代表官方命名）
CANDIDATE_NAMES = ("lceda-pro", "lceda_pro", "lcedapro", "lceda-pro.exe",
                   "lceda_pro.exe")

REASON_UNAVAILABLE = "OFFICIAL_DRC_UNAVAILABLE"
REASON_PENDING = "OFFICIAL_DRC_INTERFACE_UNVERIFIED"
REASON_UNRECOGNIZED = "OFFICIAL_DRC_RESULT_UNRECOGNIZED"
REASON_UNSUPPORTED = "OFFICIAL_DRC_UNSUPPORTED_FORMAT"
REASON_COUNT_MISMATCH = "OFFICIAL_DRC_COUNT_MISMATCH"
REASON_PASSED_MISMATCH = "OFFICIAL_DRC_PASSED_MISMATCH"
# v1.26（dot 16:34）：显式状态失败/未完成、结果容器冲突、计数矛盾
REASON_STATE_ERROR = "OFFICIAL_DRC_STATE_NOT_COMPLETE"
REASON_CONFLICT = "OFFICIAL_DRC_CONFLICT"
_FAIL_STATES = {"failed", "fail", "error", "errored", "running", "pending",
                "queued", "aborted", "timeout", "timed_out", "cancelled",
                "canceled", "invalid", "incomplete", "interrupted",
                "stopped", "unknown_error"}
_OK_STATES = {"passed", "pass", "ok", "success", "succeeded", "done",
              "completed", "finished", "clean", "no_error", "no_errors"}
_FAIL_FLAGS = ("failed", "running", "pending", "aborted", "cancelled",
               "canceled", "timed_out", "timeout", "incomplete")
_FAIL_COUNT_KEYS = ("failed", "failedItems", "failed_items", "errorCount",
                    "error_count", "violationCount", "violation_count")
_ALL_COUNT_KEYS = ("count", "totalCount", "total_count", "total",
                   "failedItems", "failed_items", "errorCount",
                   "error_count", "violationCount", "violation_count",
                   "violations", "failed")

# 类别关键词 -> (rule_id 后缀, 中文归因, 修复建议)
# 关键词同时匹配英文类别名与中文原文；未命中保留原文类别。
_CATEGORY_MAP = [
    (("clearance", "spacing", "gap", "间距", "间隙", "净距"),
     "CLEARANCE", "间距不足", "拉开间距或调整 DRC 规则后复检"),
    (("short", "短路"),
     "SHORT", "短路", "定位短路网络并断开错误连接"),
    (("unconnected", "unrouted", "not connected", "no connect",
      "未连接", "未布线", "飞线"),
     "UNCONNECTED", "未连接", "补布线或确认该网络可悬空"),
    (("acute", "锐角", "酸液"),
     "ACUTE-ANGLE", "锐角拐弯（酸液陷阱风险）", "改 135° 拐弯或圆弧走线"),
    (("annular", "环宽"),
     "ANNULAR", "环宽不足", "加大焊盘或减小钻孔"),
    (("via-in-pad", "via in pad", "盘中孔"),
     "VIA-IN-PAD", "盘中孔", "确认盘中孔工艺（树脂塞孔）与费用"),
    (("mask", "阻焊"),
     "SOLDER-MASK", "阻焊问题", "调整阻焊开窗/阻焊桥后复检"),
    (("silk", "丝印"),
     "SILKSCREEN", "丝印问题", "移开丝印避开焊盘/板边"),
    (("hole", "drill", "孔"),
     "HOLE", "钻孔问题", "核对孔径/孔距与工艺下限"),
    (("width", "线宽"),
     "TRACE-WIDTH", "线宽问题", "加宽走线或核对线宽规则"),
    (("overlap", "重叠", "碰撞"),
     "OVERLAP", "重叠/碰撞", "移开重叠对象"),
    (("outline", "board edge", "板框", "板边"),
     "BOARD-EDGE", "板框/板边问题", "对象内移远离板边"),
    # dot 真机证据：Physical Error 为顶层分类名
    (("physical", "物理"),
     "PHYSICAL", "物理", "按官方 errorInfo 定位对象并修正后复检"),
    (("connection", "connectivity", "连接"),
     "CONNECTION", "连接", "按官方 errorInfo 核对连接后复检"),
]

_LEVEL_MAP = {
    "error": "red", "fatal": "red", "critical": "red", "red": "red",
    "fail": "red", "failed": "red", "violation": "red",
    "warning": "yellow", "warn": "yellow", "yellow": "yellow",
    "info": "yellow", "notice": "yellow",
    "ok": "green", "pass": "green", "passed": "green", "green": "green",
    "unknown": "unknown", "grey": "unknown", "gray": "unknown",
}

_RESULT_KEYS = ("findings", "errors", "results", "violations", "items",
                "drc_results", "checks")


_PRESERVE_STRONG_WRAPPER_KEYS = (
    "value", "result", "list", "violations", "errors", "findings",
    "results", "drc_results", "checks")
# v1.75（dot 21:33）：报告层 items 需遍历，但 KiCad 违例叶子自身的
# items/details 是受影响对象或描述性元数据，不能把叶子误当 wrapper。
_PRESERVE_RED_CONTAINERS = _PRESERVE_STRONG_WRAPPER_KEYS + (
    "details", "items")


def _unsupported_drc_marker(node):
    """检查报告本身，避免把其他格式的 violations 或 items 当成全部结果。

    KiCad drc.v1 的三个通道相互独立。即使数组为空、版本损坏或
    只剩一个通道，也不能据此断言嘉立创 DRC 通过。当前没有经验证的
    带 provider/schema 声明的适配器。只返回键名，不回显用户路径。
    """
    for key in ("kicad_version", "unconnected_items", "schematic_parity",
                "included_severities", "ignored_checks", "$schema", "schema",
                "schema_version", "schemaVersion", "provider"):
        if key in node:
            return key
    for key in ("source", "tool", "generator"):
        value = node.get(key)
        if isinstance(value, str) and value.strip().lower().startswith("kicad"):
            return key
    source = node.get("source")
    if isinstance(source, str) and source.strip().lower().endswith(".kicad_pcb"):
        return "source"
    if "version" in node and any(k in node for k in (
            *_RESULT_KEYS, "value", "result", "details", "passed", "ok", "status")):
        return "version"
    if "violations" in node and "coordinate_units" in node:
        return "coordinate_units"
    # 剥离报告头后的原生违规项，其 items 是受影响对象，不是子违规。
    if "items" in node and "severity" in node and "type" in node:
        return "items"
    return None


def _iter_nested_container_dicts(value, depth_left=6):
    """v1.99.43（dot 02:38 DRC）：checks/items 等可能是 {id: leaf} 或
    {items:[leaf]} 嵌套映射；递归枚举其中字典候选，供显式红 child 保留。
    仅产出容器内字典本身，由调用方按同一显式身份/红+定位门槛筛选。"""
    if depth_left < 0:
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            yield from _iter_nested_container_dicts(item, depth_left - 1)
    elif isinstance(value, dict):
        yield value
        for item in value.values():
            yield from _iter_nested_container_dicts(item, depth_left - 1)


def _preserve_explicit_red(node, out, category_path, depth=0, seen=None,
                           in_violations=False):
    """v1.72（dot 21:06）：未支持报告整体拒收前，递归保留嵌套
    wrapper/details/list/violations 中显式 error/fatal/critical 或无
    severity 但带 errorType/errorInfo 的明确红叶子；warning/未支持
    独立通道不解释，Wrapper 元数据不冒充红。"""
    if seen is None:
        seen = set()
    if depth > 32:
        # v1.92（dot 23:05）：深 9/12 层 wrapper 不再被 8 层上限吞红；
        # 超过 32 层仍截断但明确附加灰灯截断标记。
        if not any(f.get("rule_id") == "OFFICIAL-DRC-TRUNCATED"
                   and f.get("reason") == "OFFICIAL_DRC_TRUNCATED_DEPTH"
                   for f in out if isinstance(f, dict)):
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-TRUNCATED", "官方 DRC",
                "官方结果包装嵌套超过 32 层，已截断，结论待确认",
                "分批导出官方结果后复检",
                reason="OFFICIAL_DRC_TRUNCATED_DEPTH", category="drc"))
        return 0
    if isinstance(node, (list, tuple)):
        n = 0
        for child in node:
            n += _preserve_explicit_red(child, out, category_path,
                                        depth + 1, seen, in_violations)
        return n
    if not isinstance(node, dict):
        return 0
    if id(node) in seen:
        return 0
    seen.add(id(node))
    # v1.79（dot 22:02）：status:error 的外层报告 wrapper 不是违例叶；
    # warning 违例叶的 items/details 是受影响对象/元数据，必须终止，
    # 不把其后代当子违规扫描（避免 warning affected items 假红）；
    # 只有显式 severity/level（或 errorType/errorInfo）且叶形节点才保留。
    sev = (_text(_first(node, "severity", "level")) or "").lower()
    explicit_sev = bool(sev)
    if explicit_sev:
        red = _LEVEL_MAP.get(sev) == "red"
    else:
        red = any(k in node for k in ("errorType", "errorObjType",
                                      "errorInfo"))
    strong_wrapper = any(k in node for k in _PRESERVE_STRONG_WRAPPER_KEYS)
    # v1.83（dot 22:33）：source/tool/generator 既可能是报告头，也常是
    # 显式违规叶的 provenance 元数据；只有显式 severity/errorType 叶形
    # 节点优先按叶处理（不因 provenance 丢红），其余仍照常向下递归。
    meta_wrapper = any(k in node for k in (
        "provider", "kicad_version", "$schema", "schema",
        "schema_version", "schemaVersion", "unconnected_items",
        "schematic_parity", "included_severities", "ignored_checks",
        "coordinate_units"))
    leaf_shape = any(k in node for k in (
        "type", "errorType", "errorObjType", "errorInfo", "message",
        "description", "msg", "text", "category", "rule", "code"))
    leaf_type = node.get("type")
    if leaf_shape and isinstance(leaf_type, str) \
            and leaf_type.strip().lower() in (
                "report", "drc_report", "summary", "drc", "result"):
        leaf_shape = False
    # v1.96（dot 00:03）：显式违例身份叶（errorType/errorInfo/globalIndex）
    # 即使带 checks/items/details 容器也直接按叶；checks 是受影响对象，
    # 不递归成子违规虚红，也不丢真正 leaf ID。
    _has_err_identity = any(k in node for k in (
        "errorType", "errorObjType", "errorInfo"))
    _provider_only_report = (
        isinstance(node.get("provider"), str) and not in_violations
        and not any(k in node for k in (
            "type", "category", "rule", "code", "errorType",
            "errorObjType", "errorInfo")))
    _has_idx_only = any(k in node for k in (
        "globalIndex", "global_index")) and not _has_err_identity
    _has_container = any(k in node for k in (
        "details", "checks", "items", "list", "violations", "errors",
        "findings", "result", "results", "passed", "ok", "value",
        "status", "state", "result_status", "run_status", "drc_status"))
    _ecode = _text(node.get("code")) or ""
    _etype = _text(node.get("type")) or ""
    _etl = _etype.lower()
    _etype_report = (_etl in ("report", "drc_report", "report_status",
                              "summary", "drc", "result")
                     or _etl.startswith("report_"))
    _eviol_type = (any(k in node for k in ("type", "category", "rule",
                                           "code"))
                   and not _ecode.upper().startswith("REPORT_")
                   and not _etype_report)
    _esev_desc = (any(k in node for k in ("severity", "level"))
                  and any(k in node for k in ("description", "message",
                                              "detail", "msg", "text",
                                              "errorInfo")))
    _ehard = any(k in node for k in (
        "details", "errors", "findings", "violations", "result",
        "results", "value"))
    if not _provider_only_report and (_has_err_identity or (_has_idx_only
                             and not _etype_report
                             and not _ecode.upper().startswith("REPORT_")
                             and not _ehard
                             and (_eviol_type or _esev_desc))):
        if explicit_sev:
            if red:
                out.append(_normalize_entry(node, category_path))
                return 1
            # v1.99.36（dot 02:38 DRC）：warning 根（含 items 触发
            # UNSUPPORTED 的同一形状）中带 errorType 强身份，或显式
            # 红 severity+type+layer/net/几何定位的独立红 child 仍
            # 保留；无定位 affected 控制不冒红。
            _nw0 = 0
            _nw0_seen = set()
            _nw0_ptype = (_etype or _text(node.get("category"))
                          or _text(node.get("rule"))).lower()
            if _eviol_type:
                for _ik in ("items", "details"):
                    _iv = node.get(_ik)
                    _ich = _iter_nested_container_dicts(_iv)
                    for _c in _ich:
                        if id(_c) in _nw0_seen:
                            continue
                        _nw0_seen.add(id(_c))
                        _cs = (_text(_first(_c, "severity", "level"))
                               or "").lower()
                        _ct = any(_k in _c for _k in (
                            "type", "category", "rule", "code"))
                        _ctv = (_text(_c.get("type"))
                                or _text(_c.get("category"))
                                or _text(_c.get("rule"))
                                or _text(_c.get("code")) or "").lower()
                        _cg = any(_k in _c and _c.get(_k) is not None
                                  for _k in (
                                      "layer", "layer_code", "net", "net1",
                                      "net2", "layer1", "layer2", "x", "y",
                                      "x_mm", "y_mm", "x1", "y1", "x2",
                                      "y2", "distance", "clearance",
                                      "actual_mm", "required_mm"))
                        _cstrong = any(_k in _c for _k in (
                            "errorType", "errorObjType", "errorInfo"))
                        _same = bool(_nw0_ptype and _ctv
                                     and _ctv == _nw0_ptype)
                        if (_cstrong and (
                                _ct or any(_k in _c for _k in (
                                    "description", "message", "msg",
                                    "text")))) or (
                                _LEVEL_MAP.get(_cs) == "red"
                                and _ct and _cg):
                            _nw0 += _preserve_explicit_red(
                                _c, out, category_path, depth + 1, seen,
                                True)
            return _nw0
        out.append(_normalize_entry(node, category_path))
        return 1
    # v1.94（dot 00:03 P0）：根报告角色（只有 description/severity/
    # provider/report_status + items，无违例身份 errorType/globalIndex/
    # type/category/rule）不是违例叶；不把 report job failed 当红，且
    # 继续递归 items 以保留真实 child ID31 红。
    code_val = _text(node.get("code")) or ""
    report_code = code_val.upper().startswith("REPORT_")
    type_val = _text(node.get("type")) or ""
    tl = type_val.lower()
    type_report = (tl in ("report", "drc_report", "report_status",
                          "summary", "drc", "result")
                   or tl.startswith("report_"))
    id_keys = ["errorType", "errorObjType", "errorInfo", "globalIndex",
               "error_type", "error_obj_type", "error_info", "global_index",
               "category", "rule"]
    if not report_code:
        id_keys.append("code")
    if not type_report:
        id_keys.append("type")
    violation_identity = any(k in node for k in id_keys) \
        and not _provider_only_report
    desc_keys = ("description", "message", "detail", "msg", "text")
    sev_keys = ("severity", "level", "status", "report_status",
                "reportStatus")
    cont_keys = ("items", "details", "list", "violations", "errors",
                 "findings", "result", "results", "checks", "value")
    report_marker = (report_code or type_report
                     or any(k in node for k in (
                         "provider", "report_status", "reportStatus")))
    _has_sev = any(k in node for k in sev_keys)
    _has_cont = any(k in node for k in cont_keys)
    report_root = (not violation_identity and _has_sev
                   and (report_marker
                        or (_has_cont and not in_violations
                            and any(k in node for k in desc_keys))))
    # v1.99.53（dot 02:38 DRC）：scoped violations 内已知 provider（如
    # KiCad）的无类型显式 error/warning 是违例叶，不是 report wrapper；
    # provider=unknown 的 report job 仍按 wrapper 处理。
    if report_root and in_violations and isinstance(
            node.get("provider"), str) and node.get("provider").strip(
            ).lower() not in ("", "unknown", "none") and not type_report:
        report_root = False
    if report_root:
        n = 0
        for key in cont_keys:
            if key in node:
                child_viol = key in ("violations", "errors", "findings",
                                     "result", "results", "checks")
                n += _preserve_explicit_red(node[key], out, category_path,
                                            depth + 1, seen, child_viol)
        return n
    # v1.92（dot 23:05）：显式 severity/errorType 的叶形节点即使带
    # provider/schema_version/coordinate_units 元数据也按叶处理：
    # 显式红不再降灰；warning 叶的 affected items/details 不递归成假红。
    if leaf_shape and not strong_wrapper and not _provider_only_report:
        if explicit_sev:
            if red:
                out.append(_normalize_entry(node, category_path))
                return 1
            # v1.99.13（dot 02:04）：warning 根 items 内若另有带
            # 明确 globalIndex/errorType 身份的独立红 child，不得整根吞掉；
            # 普通 affected items（无身份）保持不冒红（旧正控不变）。
            _nw = 0
            _nw_ptype = (_etype or _text(node.get("category"))
                         or _text(node.get("rule")) or "").lower()
            _nw_pidx = any(_k in node for _k in (
                "globalIndex", "global_index"))
            if _eviol_type:
                for _ik in ("items", "details"):
                    _iv = node.get(_ik)
                    _ich = _iv if isinstance(_iv, (list, tuple)) else (
                        [_iv] if isinstance(_iv, dict) else [])
                    for _c in _ich:
                        if not isinstance(_c, dict):
                            continue
                        _csev = (_text(_first(_c, "severity", "level"))
                                 or "").lower()
                        _c_has_type = any(_k in _c for _k in (
                            "type", "category", "rule", "code")) \
                            and not (_text(_c.get("code")) or ""
                                     ).upper().startswith("REPORT_") \
                            and (_text(_c.get("type")) or "").lower() not in (
                                "report", "drc_report", "summary", "drc",
                                "result")
                        _ctv = (_text(_c.get("type"))
                                or _text(_c.get("category"))
                                or _text(_c.get("rule"))
                                or _text(_c.get("code")) or "").lower()
                        _cg = any(_k in _c and _c.get(_k) is not None
                                  for _k in (
                                      "layer", "layer_code", "net", "net1",
                                      "net2", "layer1", "layer2", "x", "y",
                                      "x_mm", "y_mm", "x1", "y1", "x2",
                                      "y2", "distance", "clearance",
                                      "actual_mm", "required_mm"))
                        _c_has_id = any(_k in _c for _k in (
                            "globalIndex", "global_index", "errorType",
                            "errorObjType", "errorInfo"))
                        _cstrong = any(_k in _c for _k in (
                            "errorType", "errorObjType", "errorInfo"))
                        _same = bool(_nw_ptype and _ctv
                                     and _ctv == _nw_ptype)
                        if _c_has_id and (
                                (_cstrong and (
                                    _c_has_type or any(_k in _c for _k in (
                                        "description", "message", "msg",
                                        "text")))) or (
                                    _csev and _LEVEL_MAP.get(_csev) == "red"
                                    and _c_has_type
                                    and ((_cg and _nw_pidx)
                                         or (_same and not _nw_pidx)))):
                            _nw += _preserve_explicit_red(
                                _c, out, category_path, depth + 1, seen,
                                True)
            return _nw
        if red:
            out.append(_normalize_entry(node, category_path))
            return 1
    n = 0
    for key in _PRESERVE_RED_CONTAINERS:
        if key in node:
            child_viol = in_violations or key in (
                "violations", "errors", "findings", "results", "checks")
            n += _preserve_explicit_red(node[key], out, category_path,
                                        depth + 1, seen, child_viol)
    # v1.99.45（dot 02:38 DRC）：纯映射字典（如 checks:{id:leaf}）无
    # 已知容器键名，递归其值避免丢显式红 child。
    _preserve_known_keys = (
        "errorType", "errorObjType", "errorInfo", "globalIndex",
        "global_index", "type", "category", "rule", "code", "severity",
        "level", "description", "message", "detail", "msg", "text",
        "status", "state", "passed", "ok", "count", "list", "items",
        "checks", "details", "findings", "errors", "results", "violations",
        "value", "result", "name", "provider", "report_status",
        "reportStatus", "error", "failedItems", "failed_items",
        "errorCount", "error_count", "totalCount", "total_count",
        "violationCount", "violation_count")
    if node and not any(k in node for k in _preserve_known_keys) and all(
            isinstance(v, (dict, list, tuple)) for v in node.values()):
        for _mv in node.values():
            n += _preserve_explicit_red(
                _mv, out, category_path, depth + 1, seen, in_violations)
    return n


def _wrapper_payload(value):
    """仅解开已识别的 value，保留未支持报告的原始边界和外层独立明细。"""
    if isinstance(value, dict) and "result" in value and not _unsupported_drc_marker(value):
        return value["result"], value
    return value, None


def _finding(level, rule_id, item, detail, advice="", reason=None,
             category=None, layer=None, net=None, component=None,
             x_mm=None, y_mm=None, extra=None):
    f = {"level": level, "rule_id": rule_id, "item": item,
         "detail": detail, "advice": advice,
         "coupon_impact": "unknown" if level == "unknown" else "none",
         "source": "official", "reason": reason, "category": category}
    # 坐标/网络/元件/层：有则带，无则不编造（键缺失而非 None 冒充）
    if layer is not None:
        f["layer"] = layer
    if net is not None:
        f["net"] = net
    if component is not None:
        f["component"] = component
    if x_mm is not None:
        f["x_mm"] = x_mm
    if y_mm is not None:
        f["y_mm"] = y_mm
    if extra:
        f.update(extra)
    return f


def _sanitize(val, depth=0):
    """官方 objs 等原样保留但限深/限长/限条数，且保证可 JSON 序列化；
    非 JSON 形态降为截断字符串，不让报告渲染崩溃。"""
    if val is None or isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val if isinstance(val, int) or math.isfinite(val) else None
    if isinstance(val, str):
        if len(val) > 500:
            try:
                _h = hashlib.sha256(
                    val.encode("utf-8", "replace")).hexdigest()[:8]
            except Exception:
                _h = ""
            return val[:500] + (f"…（已截断#{_h}）" if _h
                               else "…（已截断）")
        return val
    if depth >= 6:
        return "…（嵌套过深已截断）"
    if isinstance(val, (list, tuple)):
        out = [_sanitize(v, depth + 1) for v in val[:50]]
        if len(val) > 50:
            out.append(f"…（共 {len(val)} 项已截断）")
        return out
    if isinstance(val, dict):
        out = {}
        for k, v in list(val.items())[:50]:
            out[str(k)[:100]] = _sanitize(v, depth + 1)
        if len(val) > 50:
            out["…"] = f"共 {len(val)} 键已截断"
        return out
    return str(val)[:500]


def _num(val):
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError, OverflowError):
        return None
    return num if math.isfinite(num) else None


def _first(obj, *keys):
    for key in keys:
        if isinstance(obj, dict) and obj.get(key) is not None:
            return obj[key]
    return None


def _text(val):
    if val is None:
        return None
    s = str(val).strip()
    if len(s) > 500:
        s = s[:500] + "…（已截断）"
    return s or None


# ------------------------------------------------------------------- 探测
def probe_lceda(candidates=None, timeout=5.0) -> dict:
    """探测 lceda-pro 是否可用。永不抛异常，结构化返回：
    {"available": bool, "path": str|None, "name": str|None,
     "reason": str, "help_summary": str, "returncode": int|None}
    """
    names = tuple(candidates) if candidates else CANDIDATE_NAMES
    result = {"available": False, "path": None, "name": None,
              "reason": "", "help_summary": "", "returncode": None}
    path = name = None
    for cand in names:
        found = shutil.which(cand)
        if found:
            path, name = found, cand
            break
    if not path:
        result["reason"] = (f"PATH 中未找到 {'/'.join(names)}"
                            "（需安装嘉立创 EDA 桌面端并把 CLI 加入 PATH）")
        return result
    result["path"], result["name"] = path, name
    try:
        proc = subprocess.run([path, "--help"], capture_output=True,
                              text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        result["reason"] = f"{name} --help 超时（>{timeout:g}s），视为不可用"
        return result
    except OSError as exc:
        result["reason"] = f"{name} 无法执行：{exc}"
        return result
    result["returncode"] = proc.returncode
    output = (proc.stdout or "") + (proc.stderr or "")
    lines = [ln.rstrip() for ln in output.splitlines() if ln.strip()]
    result["help_summary"] = "\n".join(lines[:20])[:2000]
    if proc.returncode != 0:
        result["reason"] = (f"{name} --help 非零退出（{proc.returncode}），"
                            "视为不可用")
        return result
    result["available"] = True
    result["reason"] = f"已找到 {name}（{path}），--help 正常返回"
    return result


# ----------------------------------------------------------------- 归一化
def _categorize(raw_category):
    """返回 (rule_id 后缀, 中文归因, 建议, 类别键)；未知类别保留原文。"""
    text = _text(raw_category) or ""
    low = text.lower()
    for keywords, suffix, zh, advice in _CATEGORY_MAP:
        if any(k in low or k in text for k in keywords):
            return suffix, zh, advice, suffix.lower()
    slug = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").upper()
    return (slug or "UNKNOWN"), (text or "未分类"), "", \
        (slug.lower() or "unknown")


_MM_UNITS = ("mm", "millimeter", "millimetre", "millimeters",
             "millimetres", "毫米")


def _unit_key(u):
    low = u.strip().lower()
    return "mm" if low in _MM_UNITS else low


def _coords(entry, raw_units=False):
    """拆出 (x_mm, y_mm, raw_xy, unit)。

    v1.34（dot 17:32/17:34）：单位只从「实际选中的坐标容器自身」或
    显式 coord_unit/coordinate_unit 读取，绝不跨容器借用（pos 裸 xy
    不能借 position.mm）；显式坐标对象之间不互相覆盖；顶层泛化
    unit 未绑定坐标对象不洗裸 xy；legacy 无真机键扁平形态按 v0.8
    兼容。显式单位冲突标 conflict，原值保留不猜。
    """
    real_shape = raw_units or any(
        k in entry for k in ("errorType", "errorObjType", "errorInfo",
                             "globalIndex", "pos"))
    coord_keys = ("pos", "position", "location", "coord", "point")
    vals, kind, source_obj, source_key = None, None, None, None
    for key in coord_keys:
        obj = entry.get(key)
        if isinstance(obj, dict):
            px, py = _num(obj.get("x_mm")), _num(obj.get("y_mm"))
            if px is not None and py is not None:
                vals, kind, source_obj, source_key = (px, py), "explicit_obj", obj, key
                break
            px, py = _num(obj.get("x")), _num(obj.get("y"))
            if px is not None and py is not None:
                vals, kind, source_obj, source_key = (px, py), "raw_obj", obj, key
                break
        elif isinstance(obj, (list, tuple)) and len(obj) >= 2:
            px, py = _num(obj[0]), _num(obj[1])
            if px is not None and py is not None:
                vals, kind, source_obj, source_key = (px, py), "pos_list", None, key
                break
    if vals is None:
        ex, ey = _num(entry.get("x_mm")), _num(entry.get("y_mm"))
        if ex is not None and ey is not None:
            vals, kind = (ex, ey), "explicit_entry"
    if vals is None:
        tx, ty = _num(entry.get("x")), _num(entry.get("y"))
        if tx is not None and ty is not None:
            vals, kind = (tx, ty), "bare"
    if vals is None:
        unit = None
        for k in ("coord_unit", "coordinate_unit", "unit", "units",
                  "pos_unit"):
            unit = _text(entry.get(k))
            if unit:
                break
        return None, None, None, unit
    decls = []
    for k in ("coord_unit", "coordinate_unit"):
        u = _text(entry.get(k))
        if u:
            decls.append((k, u))
    if source_obj is not None:
        # v1.38（dot 18:01）：聚合所选容器全部单位别名，不能读第一个
        # 就 break；同对象 unit:mm + units:mil 等必须显式冲突灰。
        for uk in ("unit", "units", "coord_unit", "coordinate_unit"):
            u = _text(source_obj.get(uk))
            if u:
                decls.append((f"{source_key}.{uk}", u))
    untrusted_unit = None
    if kind != "bare" or not real_shape:
        # 坐标对象存在（pos 等）或 legacy 无真机键扁平形态：顶层 unit
        # 作为同一记录的单位声明参与一致性/冲突判断；真机形态裸 x/y
        # （无坐标对象）仍不把顶层泛化 unit 当作 mm 依据。
        for k in ("unit", "units", "pos_unit"):
            u = _text(entry.get(k))
            if u:
                decls.append((k, u))
    else:
        _untrusted = []
        for k in ("unit", "units", "pos_unit"):
            u = _text(entry.get(k))
            if u:
                _untrusted.append((k, u))
        if len({_unit_key(u) for _, u in _untrusted}) > 1:
            return None, None, vals, "conflict"
        if _untrusted:
            # v1.45：真机裸 x/y 顶层 coordinate_unit:mm + unit:mil
            # 两容器冲突曾静默写 mm；显式坐标单位与泛化 unit 冲突
            # 必须标 conflict 不换算。
            if decls and {_unit_key(u) for _, u in decls} != {
                    _unit_key(_untrusted[0][1])}:
                return None, None, vals, "conflict"
            untrusted_unit = _untrusted[0][1]
    norms = {_unit_key(u) for _, u in decls}
    if len(norms) > 1:
        return None, None, vals, "conflict"
    declared = decls[0][1] if decls else None
    if kind in ("explicit_obj", "explicit_entry"):
        if declared and _unit_key(declared) != "mm":
            return None, None, vals, "conflict"
        return vals[0], vals[1], None, "mm"
    if declared:
        if _unit_key(declared) == "mm":
            return vals[0], vals[1], None, "mm"
        return None, None, vals, declared
    if untrusted_unit and _unit_key(untrusted_unit) != "mm":
        # 真机裸 xy 的顶层非 mm 单位可原样标注（不换算），mm 不可信
        return None, None, vals, untrusted_unit
    if not real_shape and kind in ("bare", "pos_list", "raw_obj"):
        return vals[0], vals[1], None, "mm"
    return None, None, vals, "unknown"


def _search_objs(objs, keys, depth=0):
    """在 objs 里找显式键（net/designator 等），找到才用，不推测。"""
    if depth > 6:
        return None
    if isinstance(objs, dict):
        for k in keys:
            if objs.get(k) not in (None, ""):
                return objs[k]
        for v in objs.values():
            found = _search_objs(v, keys, depth + 1)
            if found is not None:
                return found
    elif isinstance(objs, (list, tuple)):
        for v in objs[:50]:
            found = _search_objs(v, keys, depth + 1)
            if found is not None:
                return found
    return None


def _merge_raw_digest(entry):
    return hashlib.sha256(
        json.dumps(entry, ensure_ascii=True, sort_keys=True,
                   allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()


def _normalize_entry(entry, category_path=(), raw_units=False):
    """单条叶子归一化。category_path 为嵌套分类树路径（真机形态），
    分类优先取最内层分类名，其次叶子 errorType/旧扁平类别字段。
    raw_units=True 表示来自官方 wrapper 上下文：x/y 不当 mm。"""
    if isinstance(entry, str):
        entry = {"message": entry}
    if not isinstance(entry, dict):
        return _finding("unknown", "OFFICIAL-UNKNOWN", "官方 DRC·未分类",
                        f"官方结果条目形态无法识别：{str(entry)[:200]!r}",
                        "核对官方 DRC 结果格式后复检",
                        reason=REASON_UNRECOGNIZED, category="unknown")
    raw_category = category_path[-1] if category_path else _first(
        entry, "category", "type", "rule", "code", "name", "kind",
        "errorType")
    suffix, zh, advice, category = _categorize(raw_category)
    level_raw = _text(_first(entry, "severity", "level", "status"))
    level = _LEVEL_MAP.get(level_raw.lower(), "red") if level_raw else "red"
    _raw_message = _first(entry, "message", "detail", "description",
                          "msg", "text", "errorInfo")
    message = _text(_raw_message)
    objs = entry.get("objs")
    net = _text(_first(entry, "net", "net_name", "network")
                or _search_objs(objs, ("net", "netName", "net_name",
                                       "network")))
    component = _text(_first(entry, "component", "designator", "ref",
                             "refdes", "object")
                      or _search_objs(objs, ("designator", "component",
                                             "ref", "refdes")))
    layer = _text(_first(entry, "layer", "layer_name")
                  or _search_objs(objs, ("layer", "layerName",
                                         "layer_name")))
    x, y, raw_xy, coord_unit = _coords(entry, raw_units=raw_units)
    # 真机叶子字段原样保留（限深限长且可 JSON 序列化）
    extra = {}
    if category_path:
        extra["category_path"] = list(category_path)
    for src_key, dst_key in (("errorType", "error_type"),
                             ("errorObjType", "error_obj_type"),
                             ("errorInfo", "error_info")):
        if entry.get(src_key) is not None:
            extra[dst_key] = _sanitize(entry[src_key])
    _gi_vals = []
    for src_key in ("globalIndex", "global_index"):
        if entry.get(src_key) is not None:
            _gi_vals.append((src_key, _sanitize(entry[src_key])))
    if len(_gi_vals) >= 2:
        _uniq = []
        for _, _gv in _gi_vals:
            if _gv not in _uniq:
                _uniq.append(_gv)
        if len(_uniq) > 1:
            extra["global_index_conflict"] = True
            extra["global_index_values"] = [gv for _, gv in _gi_vals]
            if level_raw and _LEVEL_MAP.get(level_raw.lower()) == "red":
                # v1.99.51（dot 02:38 DRC）：显式红严重级不因索引身份
                # 歧义被灰抹除；保留红色级 finding + 冲突灰，原两值在
                # 冲突 finding 的 global_index_values。
                extra["_red_severity_before_conflict"] = True
            level = "unknown"
            message = ((message or "") + " globalIndex/global_index 冲突；").strip()
        else:
            extra["global_index"] = _gi_vals[0][1]
    elif len(_gi_vals) == 1:
        extra["global_index"] = _gi_vals[0][1]
    if _raw_message is not None and len(str(_raw_message).strip()) > 500:
        try:
            _h = hashlib.sha256(
                str(_raw_message).encode("utf-8", "replace")
            ).hexdigest()[:8]
            message = (message or "") + f" [#{_h}]"
        except Exception:
            pass
    pos = entry.get("pos")
    if pos is not None:
        extra["pos"] = _sanitize(pos)
    if objs is not None:
        extra["objs"] = _sanitize(objs)
        # v1.99.51（dot 02:38 DRC）：展示截断（>50）不得让尾部不同的
        # 独立对象数组在 dedupe 中合并；保留完整原始数组指纹。
        if isinstance(objs, (list, tuple)) and len(objs) > 50:
            try:
                extra["objs_full_sha256"] = hashlib.sha256(
                    json.dumps(objs, ensure_ascii=False, sort_keys=True,
                               default=str).encode("utf-8")).hexdigest()
            except (TypeError, ValueError):
                pass
    parts = [message or zh]
    if extra.get("error_obj_type"):
        parts.append(f"对象类型 {extra['error_obj_type']}")
    if net:
        parts.append(f"网络 {net}")
    if component:
        parts.append(f"对象 {component}")
    if layer:
        parts.append(f"层 {layer}")
    if x is not None and y is not None:
        parts.append(f"坐标 ({x:g}, {y:g})mm")
    elif raw_xy is not None:
        extra["coordinate_raw"] = {"x": raw_xy[0], "y": raw_xy[1],
                                   "unit": coord_unit or "unknown"}
        if coord_unit == "conflict":
            parts.append(
                f"坐标 ({raw_xy[0]:g}, {raw_xy[1]:g}) 单位声明冲突"
                "（未换算，不按毫米处理；禁止猜换算比例）")
        elif coord_unit and coord_unit != "unknown":
            parts.append(
                f"坐标 ({raw_xy[0]:g}, {raw_xy[1]:g}) 原厂单位 "
                f"{coord_unit}（未换算，禁止猜换算比例）")
        else:
            parts.append(
                f"坐标 ({raw_xy[0]:g}, {raw_xy[1]:g})（原始单位"
                "未声明，未换算，不按毫米处理；禁止猜换算比例）")
    if extra.get("global_index") is not None:
        parts.append(f"globalIndex={extra['global_index']}")
    # v1.26（dot 16:34）：measured/required 只有显式 *_mm 或显式
    # unit=mm 才写 mm；裸 measured/required 标原始单位未声明。
    _entry_unit = _text(_first(entry, "unit", "units", "coord_unit",
                               "coordinate_unit"))

    def _dim(mm_keys, raw_keys, label):
        for k in mm_keys:
            v = _num(entry.get(k))
            if v is not None:
                return f"{label} {v:g}mm"
        for k in raw_keys:
            v = _num(entry.get(k))
            if v is not None:
                if _entry_unit and _entry_unit.strip().lower() in _MM_UNITS:
                    return f"{label} {v:g}mm（单位 {_entry_unit}）"
                return f"{label} {v:g}（原始单位未声明，未换算）"
        return None

    _m = _dim(("measured_mm", "actual_mm"), ("measured",), "实测")
    if _m:
        parts.append(_m)
    _r = _dim(("required_mm", "limit_mm"), ("required",), "要求")
    if _r:
        parts.append(_r)
    # 实际报告合并只认同一声明原生整数索引的完整原始叶身份；
    # 展示字段经过裁剪、归类及单位处理，不能作为完整原始证据。
    # 此内部指纹在默认规范化 API 或实际合并输出前移除。
    raw_ids = [entry[k] for k in ("globalIndex", "global_index")
               if k in entry]
    if (level in ("red", "yellow") and raw_ids
            and all(type(v) is int and 0 <= v <= 2**53 - 1
                    and v == raw_ids[0] for v in raw_ids)
            and extra.get("global_index") == raw_ids[0]
            and not extra.get("global_index_conflict")):
        try:
            extra["_official_merge_raw_sha256"] = _merge_raw_digest(entry)
        except (TypeError, ValueError, OverflowError, RecursionError):
            pass  # 无完整原始证据只保留，不参与去重。
    return _finding(level, f"OFFICIAL-{suffix}", f"官方 DRC·{zh}",
                    "；".join(parts), advice, category=category,
                    layer=layer, net=net, component=component,
                    x_mm=x, y_mm=y, extra=extra)


_MAX_TREE_DEPTH = 20
_MAX_LEAVES = 10000
_LEAF_KEYS = ("errorType", "errorObjType", "errorInfo", "globalIndex",
              "category", "type", "rule", "code", "kind", "message",
              "severity", "level", "status", "detail", "description",
              "msg", "text")


def _is_category_node(node):
    """真机分类节点：{name, count, list} 且无叶子特征键。"""
    return isinstance(node, dict) and isinstance(node.get("list"), list) \
        and _text(node.get("name")) is not None \
        and not any(k in node for k in
                    ("errorType", "errorInfo", "globalIndex"))


def _is_leaf(node):
    return isinstance(node, str) or (
        isinstance(node, dict) and any(k in node for k in _LEAF_KEYS))


def _valid_count_value(raw):
    """计数必须是非负整数（拒 bool/小数/负数/字符串/NaN/inf）；非法 None。"""
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    if isinstance(raw, float) and not math.isfinite(raw):
        return None
    try:
        if raw != int(raw) or raw < 0:
            return None
    except (ValueError, OverflowError):
        return None
    return int(raw)


def _flatten_status_payload(node, category_path, out, state, depth):
    """v1.29：状态 failed/running 等仍保留显式明细（真实 35d0 回归：
    state=failed,totalCount=2 的 2 条违规旧版被状态灰丢弃）。"""
    _rec, _lv = False, 0
    if isinstance(node.get("details"), (list, tuple, dict)):
        _rec, _lv = _flatten_official(
            node["details"], category_path, out, state, depth + 1)
        if _lv:
            return _rec, _lv
    # v1.99.47（dot 02:38 DRC）：details 显式为空时仍检查其他结果容器
    # （checks/items/list/findings/errors/results/violations/value/result），
    # 不因空 details 丢掉独立红 child。
    for k in _RESULT_KEYS + ("list", "value", "result"):
        if k == "details":
            continue
        if isinstance(node.get(k), (list, tuple, dict)):
            _r, _l = _flatten_official(
                node[k], category_path, out, state, depth + 1)
            _rec = _rec or _r
            _lv += _l
    return _rec, _lv


def _status_pairs(node):
    pairs = []
    for k in ("status", "state", "result_status", "run_status",
              "drc_status"):
        v = _text(node.get(k))
        if v:
            pairs.append((k, v))
    if isinstance(node.get("result"), str):
        pairs.append(("result", node["result"]))
    return pairs


def _wrapper_value_checks(val, leaves, out):
    """v1.39（dot 18:05）：wrapper value 兄弟元数据（passed/status/
    state/count/失败旗标/error）不再吞掉。旧版只检查 outer node，
    {ok:true,value:{board,result:[],passed:false}} 等 7 类在 result
    空数组或 {passed:true,details:[]} 时被判绿。保留显式明细后
    追加元数据灰，绝不把矛盾元数据当完整成功。"""
    if not isinstance(val, dict):
        return False
    hit = False
    pairs = _status_pairs(val)
    lows = {v.strip().lower() for _, v in pairs}
    if len(lows) > 1:
        out.append(_finding(
            "unknown", "OFFICIAL-DRC-CONFLICT", "官方 DRC",
            "官方 wrapper value 状态别名冲突（"
            + "、".join(f"{k}={v}" for k, v in pairs)
            + "），结论待确认", "重跑官方 DRC 并核对 value 状态后复检",
            reason=REASON_CONFLICT, category="drc"))
        hit = True
    elif len(lows) == 1:
        low = next(iter(lows))
        if low in _FAIL_STATES:
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-STATUS-ERROR", "官方 DRC",
                f"官方 wrapper value 状态 {pairs[0][0]}={pairs[0][1]}"
                "（失败/运行中/未完成），不能当完整成功，结论待确认",
                "等待官方 DRC 完成或重跑并核对 value 后复检",
                reason=REASON_STATE_ERROR, category="drc"))
            hit = True
        elif low not in _OK_STATES:
            out.append(_finding(
                "unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                f"官方 wrapper value 状态 {pairs[0][0]}={pairs[0][1]} "
                "无法识别，结论待确认", "核对官方结果格式后复检",
                reason=REASON_UNRECOGNIZED, category="unknown"))
            hit = True
    if "passed" in val:
        pv = val.get("passed")
        if pv is False:
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-STATUS-ERROR", "官方 DRC",
                "官方 wrapper value passed=false（存在失败/未通过声明），"
                "不能当完整成功，结论待确认",
                "重跑官方 DRC 并核对 value.passed 后复检",
                reason=REASON_STATE_ERROR, category="drc"))
            hit = True
        elif pv is not True:
            out.append(_finding(
                "unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                f"官方 wrapper value passed 非布尔值（{pv!r}），结果是否"
                "有效无法确认，结论待确认", "核对官方结果格式后复检",
                reason=REASON_UNRECOGNIZED, category="unknown"))
            hit = True
    for k in _FAIL_FLAGS:
        if val.get(k) is True:
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-STATUS-ERROR", "官方 DRC",
                f"官方 wrapper value {k}=true（失败/运行中/未完成），"
                "不能当完整成功，结论待确认",
                "等待官方 DRC 完成或重跑后复检",
                reason=REASON_STATE_ERROR, category="drc"))
            hit = True
            break
    err = val.get("error")
    if err not in (None, False, "", [], {}):
        out.append(_finding(
            "unknown", "OFFICIAL-DRC-STATUS-ERROR", "官方 DRC",
            f"官方 wrapper value 带 error={_text(err) or str(err)[:160]}，"
            "不能当完整成功，结论待确认", "核对错误后重跑复检",
            reason=REASON_STATE_ERROR, category="drc"))
        hit = True
    for ck in _ALL_COUNT_KEYS:
        if ck not in val:
            continue
        raw = val.get(ck)
        if ck in ("failed", "violations") and (
                isinstance(raw, bool)
                or isinstance(raw, (list, tuple, dict))):
            continue
        cv = _valid_count_value(raw)
        if cv is None:
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-COUNT-MISMATCH", "官方 DRC",
                f"官方 wrapper value 计数 {ck} 畸形（{raw!r}，须非负整数），"
                "结论待确认", "重跑官方 DRC 并核对计数后复检",
                reason=REASON_COUNT_MISMATCH, category="drc"))
            hit = True
            continue
        if cv != leaves:
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-COUNT-MISMATCH", "官方 DRC",
                f"官方 wrapper value 声明 {ck}={cv}，内层实际展开叶子 "
                f"{leaves} 条，自相矛盾，结论待确认",
                "重跑官方 DRC 并核对结果后复检",
                reason=REASON_COUNT_MISMATCH, category="drc",
                extra={"declared_count": cv,
                       "actual_leaf_count": leaves}))
            hit = True
    return hit


def _wrapper_outer_checks(node, leaves, out, extra=None):
    """v1.29：wrapper 外层自身 failed/failedItems/状态与内层 passed 空
    矛盾时灰灯（旧版 ok=true 直接解包，外层 failedItems=2 被忽略假绿）。
    v1.39（dot 18:05）：extra=value 时同步检查 value 兄弟元数据
    （passed/status/count/failedItems/error 等）。
    返回 True 表示已追加问题灰灯。"""
    hit = False
    pairs = _status_pairs(node)
    lows = {v.strip().lower() for _, v in pairs}
    if len(lows) > 1:
        out.append(_finding(
            "unknown", "OFFICIAL-DRC-CONFLICT", "官方 DRC",
            "官方 wrapper 状态别名冲突（"
            + "、".join(f"{k}={v}" for k, v in pairs)
            + "），结论待确认", "重跑官方 DRC 并核对状态后复检",
            reason=REASON_CONFLICT, category="drc"))
        hit = True
    elif len(lows) == 1:
        low = next(iter(lows))
        if low in _FAIL_STATES:
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-STATUS-ERROR", "官方 DRC",
                f"官方 wrapper 外层状态 {pairs[0][0]}={pairs[0][1]}"
                "（失败/运行中/未完成），不能当完整成功，结论待确认",
                "重跑官方 DRC 并核对 wrapper 后复检",
                reason=REASON_STATE_ERROR, category="drc"))
            hit = True
        elif low not in _OK_STATES:
            out.append(_finding(
                "unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                f"官方 wrapper 外层状态 {pairs[0][0]}={pairs[0][1]} "
                "无法识别，结论待确认", "核对官方结果格式后复检",
                reason=REASON_UNRECOGNIZED, category="drc"))
            hit = True
    for k in _FAIL_FLAGS:
        if node.get(k) is True:
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-STATUS-ERROR", "官方 DRC",
                f"官方 wrapper 外层 {k}=true（失败/运行中/未完成），"
                "不能当完整成功，结论待确认",
                "等待官方 DRC 完成或重跑后复检",
                reason=REASON_STATE_ERROR, category="drc"))
            hit = True
            break
    err = node.get("error")
    if err not in (None, False, "", [], {}):
        out.append(_finding(
            "unknown", "OFFICIAL-DRC-STATUS-ERROR", "官方 DRC",
            f"官方 wrapper 外层带 error={_text(err) or str(err)[:160]}，"
            "不能当完整成功，结论待确认", "核对错误后重跑复检",
            reason=REASON_STATE_ERROR, category="drc"))
        hit = True
    for ck in ("failedItems", "failed_items", "errorCount", "error_count",
               "violationCount", "violation_count", "totalCount",
               "total_count", "count", "total"):
        if ck not in node:
            continue
        raw = node.get(ck)
        cv = _valid_count_value(raw)
        if cv is None:
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-COUNT-MISMATCH", "官方 DRC",
                f"官方 wrapper 外层计数 {ck} 畸形（{raw!r}，须非负整数），"
                "结论待确认", "重跑官方 DRC 并核对计数后复检",
                reason=REASON_COUNT_MISMATCH, category="drc"))
            hit = True
            continue
        if cv > 0 and cv != leaves:
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-COUNT-MISMATCH", "官方 DRC",
                f"官方 wrapper 外层声明 {ck}={cv}，内层实际展开叶子 "
                f"{leaves} 条，自相矛盾，结论待确认",
                "重跑官方 DRC 并核对结果后复检",
                reason=REASON_COUNT_MISMATCH, category="drc",
                extra={"declared_count": cv, "actual_leaf_count": leaves}))
            hit = True
    if isinstance(extra, dict):
        if _wrapper_value_checks(extra, leaves, out):
            hit = True
    return hit


def _wrapper_same_level_conflict(node, res_container, category_path, out,
                                 state, depth, extra=None):
    """wrapper.value.result 与同层 errors/findings 等容器并存且不一致：
    保留各自明确明细（红不丢弃）+ 冲突灰灯；一致返回 None 继续单路。
    v1.34（dot 17:32/17:34）：extra=value 字典时同时检查 value 内与
    result 并列的 errors/findings（旧版只看外层，value.result=[] 与
    value.errors[真叶] 被吞成绿）。
    返回 (handled, leaves)。"""
    if res_container is None:
        return False, 0
    same = [(k, node[k]) for k in _RESULT_KEYS
            if isinstance(node.get(k), (list, tuple, dict))]
    if isinstance(extra, dict):
        same += [(f"value.{k}", extra[k]) for k in _RESULT_KEYS
                 if k != "result"
                 and isinstance(extra.get(k), (list, tuple, dict))]
    if not same:
        return False, 0
    if not any(v != res_container for _, v in same):
        return True, None  # 内容相同：去重只走 wrapper 一路
    leaves = 0
    _r1, n1 = _flatten_official(res_container, category_path, out, state,
                                depth + 1)
    leaves += n1
    for _, v in same:
        _r2, n2 = _flatten_official(v, category_path, out, state,
                                    depth + 1)
        leaves += n2
    out.append(_finding(
        "unknown", "OFFICIAL-DRC-CONFLICT", "官方 DRC",
        "官方 wrapper 的 value.result 与同层结果容器（"
        + "、".join(k for k, _ in same)
        + "）内容不一致，拒绝择一，明确明细已保留，结论待确认",
        "重跑官方 DRC 并导出唯一结果容器后复检",
        reason=REASON_CONFLICT, category="drc"))
    return True, leaves


def _flatten_official(node, category_path, out, state, depth=0):
    """递归展开官方结果，叶子逐条进 out。

    返回 (recognized, leaf_count)：recognized 表示形态可识别
    （含空分类/空 details）；count 与实际叶子数不一致、
    passed 与 details 矛盾、超深/超量时附加灰灯 Finding，
    绝不把对不上的账当没问题。state 记截断状态防重复告警。
    """
    if depth > _MAX_TREE_DEPTH:
        if not state.get("depth_warned"):
            state["depth_warned"] = True
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-TRUNCATED", "官方 DRC",
                f"官方结果嵌套超过 {_MAX_TREE_DEPTH} 层，已截断，结论待确认",
                "分批导出官方结果后复检", reason=REASON_UNRECOGNIZED,
                category="drc"))
        return True, 0
    if isinstance(node, (list, tuple)):
        recognized, leaves = True, 0
        for child in node:
            ok, n = _flatten_official(child, category_path, out, state,
                                      depth + 1)
            recognized = recognized and ok
            leaves += n
            if leaves > _MAX_LEAVES and not state.get("trunc_warned"):
                state["trunc_warned"] = True
                out.append(_finding(
                    "unknown", "OFFICIAL-DRC-TRUNCATED", "官方 DRC",
                    f"官方结果叶子超过 {_MAX_LEAVES} 条上限，"
                    "已截断，结论待确认",
                    "分批导出官方结果后复检",
                    reason=REASON_UNRECOGNIZED, category="drc"))
                break
        return recognized, leaves
    if not isinstance(node, dict):
        out.append(_normalize_entry(node, category_path,
                                    raw_units=bool(state.get("official_wrapper"))))
        return False, 0
    # v1.99.37（dot 02:04 空集合无完整证据绿）：仅含空结果容器的
    # 裸对象（如 {status:ok, findings:[]}）不是完整官方通过证据；
    # 保留公开契约 [] / {violations:[]} / {passed:true,details:[]} 绿，
    # 其余空容器裸对象归 unknown（外层 ok/value 等已有专门校验）。
    _empty_keys = {"findings", "items", "checks", "errors", "details",
                   "list", "result", "results", "value"}
    # v1.99.51（dot 02:38 DRC 真实矩阵）：显式 ok=true 且仅空 details
    # 是已知完整干净正控（new19914 supported-ok-true-clean-details），
    # 不落入空的空容器保守拒收；其余空容器仍降灰。
    _ok_true_empty_details = (
        node.get("ok") is True and set(node) == {"ok", "details"}
        and node.get("details") == [])
    if node and not _ok_true_empty_details \
            and set(node) <= (_empty_keys | {"status", "severity",
                            "description", "globalIndex", "global_index",
                            "passed", "ok"}) \
            and node.get("ok") is not False \
            and ("findings" in node or "items" in node
                 or "checks" in node or "details" in node
                 or "list" in node or "result" in node
                 or "results" in node or "value" in node
                 or ("errors" in node and len(node) > 1)) \
            and all(v is None or (isinstance(v, (list, tuple, dict, str))
                                  and len(v) == 0)
                    for k, v in node.items()
                    if k in _empty_keys) \
            and "passed" not in node \
            and "violations" not in node:
        out.append(_finding(
            "unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
            "官方 DRC 仅含空结果容器且无完整通过证据，结论待确认",
            "重跑官方 DRC 并导出完整结果后复检",
            reason=REASON_STATE_ERROR, category="unknown"))
        return False, 0
    marker = _unsupported_drc_marker(node)
    if marker:
        # v1.69/v1.72（dot 20:05/21:06）：未支持报告整体拒收，但报告
        # 顶层及嵌套 wrapper/details/list/violations 中显式标为
        # error/fatal/critical 的已知红条目仍单独保留，避免被未知/
        # 异常吞掉；警告与未支持通道（unconnected_items/
        # schematic_parity）不在此解释，交由拒收灰灯覆盖。
        _out_before = len(out)
        _preserved = _preserve_explicit_red(node, out, category_path)
        _preserved_red = sum(
            1 for _f in out[_out_before:]
            if isinstance(_f, dict) and _f.get("level") == "red")
        _preserved = _preserved_red
        out.append(_finding(
            "unknown", "OFFICIAL-DRC-UNSUPPORTED", "官方 DRC",
            f"DRC 报告来源、格式或版本未支持（{marker}），已拒绝导入。"
            "嘉立创 EDA 官方 DRC 入口不支持 KiCad 原生报告，无法确认通过。"
            + (f"已保留报告内显式已知红 {_preserved} 条，但不能据此确认整份"
               "报告覆盖完整。" if _preserved else ""),
            "请在原工具中核对完整报告，或提供嘉立创 EDA 的 passed/details 结果",
            reason=REASON_UNSUPPORTED, category="drc"))
        return False, _preserved
    # v1.96（dot 00:03）：显式违例叶（含 errorType/errorInfo/globalIndex）
    # 即使带 checks/items 等受影响对象容器也先按叶，不把 checks 当子违规
    # 虚红或丢真正 leaf ID/时。
    _fl_err_id = any(node.get(k) not in (None, "")
                     for k in ("errorType", "errorObjType", "errorInfo"))
    _fl_null_err = any(k in node and node.get(k) is None
                       for k in ("errorType", "errorObjType"))
    _fl_idx_only = any(k in node for k in (
        "globalIndex", "global_index")) and not _fl_err_id
    _fl_container = any(k in node for k in (
        "details", "checks", "items", "list", "violations", "errors",
        "findings", "result", "results", "passed", "ok", "value",
        "status", "state", "result_status", "run_status", "drc_status"))
    _fcode = _text(node.get("code")) or ""
    _ftype = _text(node.get("type")) or ""
    _ftl = _ftype.lower()
    _ftype_report = (_ftl in ("report", "drc_report", "report_status",
                              "summary", "drc", "result")
                     or _ftl.startswith("report_"))
    if _ftype_report:
        # v1.99.51：显式 report 根里的 errorInfo 是 job 元数据，不是
        # 违例身份；必须继续展开 details 保留独立红 child。
        _fl_err_id = False
    _fviol_type = (any(k in node for k in ("type", "category", "rule",
                                           "code"))
                   and not _fcode.upper().startswith("REPORT_")
                   and not _ftype_report)
    _fsev_desc = (any(k in node for k in ("severity", "level"))
                  and any(k in node for k in ("description", "message",
                                              "detail", "msg", "text",
                                              "errorInfo")))
    _fhard = any(k in node for k in (
        "details", "errors", "findings", "violations", "result",
        "results", "value"))
    _leaf_sev_low = (_text(_first(node, "severity", "level")) or "").lower()
    _leaf_geo = any(
        k in node and node.get(k) is not None for k in (
            "layer", "layer_code", "net", "net1", "net2", "layer1",
            "layer2", "x", "y", "x_mm", "y_mm", "x1", "y1", "x2", "y2",
            "distance", "clearance", "actual_mm", "required_mm"))
    _leaf_typed_details_affected = (
        _fl_idx_only and not _fl_err_id and not _ftype_report
        and not _fcode.upper().startswith("REPORT_")
        and _fviol_type and _leaf_sev_low in (
            "error", "fatal", "critical", "warning", "warn")
        and _leaf_geo
        and any(k in node for k in ("details", "errors"))
        and not any(k in node for k in (
            "checks", "items", "list", "findings", "violations",
            "result", "results", "value")))
    if _leaf_typed_details_affected and not _is_category_node(node):
        # v1.99.51（dot 02:38 DRC 真实矩阵）：显式 severity/type/index
        # 的违例叶，其 details/errors 是受影响对象元数据（可带自身
        # 索引/定位），不得提升为子红覆盖父身份；保留父级反例/警告。
        if state.get("leaf_total", 0) >= _MAX_LEAVES:
            return True, 1
        state["leaf_total"] = state.get("leaf_total", 0) + 1
        _ldf = _normalize_entry(
            node, category_path,
            raw_units=bool(state.get("official_wrapper")))
        out.append(_ldf)
        return True, 1
    if (_fl_err_id or (_fl_idx_only
                       and not _ftype_report
                       and not _fcode.upper().startswith("REPORT_")
                       and not _fhard
                       and (_fviol_type or _fsev_desc
                            or not _fl_container))) \
            and not _is_category_node(node):
        # v1.99.28（dot 02:04 DRC 残余）：warning typed+index 叶的
        # checks/list 内若另有带显式 errorType/errorInfo 身份的独立
        # 红 child（真实违规），不能整根吞成 yellow；无 errorType 的
        # affected/相邻对象（旧 v1107 控制）仍不冒红。
        _extra_red = 0
        if _fl_idx_only and not _fl_err_id and not _fhard:
            _sv = (_text(_first(node, "severity", "level")) or "").lower()
            # v1.99.37（dot 02:38 DRC）：checks/items/list 内独立红 child
            # 在 warning/ok/green 根下都要扫描保留；ok 根带红 child 时
            # 根 green 降为 unknown（不再整板绿）。
            if True:
                _w_seen = set()
                for _wk in ("checks", "list", "items"):
                    _wv = node.get(_wk)
                    _wch = _iter_nested_container_dicts(_wv)
                    for _c in _wch:
                        if id(_c) in _w_seen:
                            continue
                        _w_seen.add(id(_c))
                        _c_strong = any(_k in _c for _k in (
                            "errorType", "errorObjType", "errorInfo"))
                        # v1.99.36（dot 02:38 DRC 真实 checks 形状）：
                        # 无 errorType 但显式红 severity/type 且带
                        # layer/net/几何定位字段的独立红 child 也保留；
                        # 旧无 errorType、无定位 affected(description)
                        # 控制仍不冒红。
                        _csev = (_text(_first(_c, "severity", "level"))
                                 or "").lower()
                        _c_typed = any(_k in _c for _k in (
                            "type", "category", "rule", "code"))
                        _c_geo = any(_k in _c and _c.get(_k) is not None
                                     for _k in (
                                         "layer", "layer_code", "net",
                                         "net1", "net2", "layer1",
                                         "layer2", "x", "y", "x_mm",
                                         "y_mm", "x1", "y1", "x2", "y2",
                                         "distance", "clearance",
                                         "actual_mm", "required_mm"))
                        if not (_c_strong or (
                                _LEVEL_MAP.get(_csev) == "red"
                                and _c_typed and _c_geo)):
                            continue
                        # v1.99.32（dot 02:04）：errorType/errorInfo 强身份
                        # 本身即红；无 severity/type 也保留于 warning 根
                        # checks/list 的红 child（旧无 errorType affected
                        # 控制仍不冒红）。
                        _extra_red += _preserve_explicit_red(
                            _c, out, category_path, depth + 1,
                            None, True)
                if _extra_red and state.get("leaf_total", 0) \
                        + _extra_red >= _MAX_LEAVES:
                    _extra_red = 0
        if state.get("leaf_total", 0) >= _MAX_LEAVES:
            return True, 1
        state["leaf_total"] = state.get("leaf_total", 0) + 1 + _extra_red
        _lf = _normalize_entry(
            node, category_path,
            raw_units=bool(state.get("official_wrapper")))
        if isinstance(_lf, dict) and _lf.get("level") == "green":
            _map_bad = False
            for _mk in ("checks", "list", "items"):
                _mv = node.get(_mk)
                if not isinstance(_mv, dict) or not _mv:
                    continue
                _map_has_leaf = False
                for _mc in _iter_nested_container_dicts(_mv):
                    if any(_k in _mc for _k in (
                            "errorType", "errorObjType", "errorInfo",
                            "globalIndex", "global_index", "type",
                            "category", "rule", "code", "severity",
                            "level", "status", "description",
                            "message", "detail", "msg", "text")):
                        _map_has_leaf = True
                    _msev = (_text(_first(_mc, "severity", "level"))
                             or "").lower()
                    if _LEVEL_MAP.get(_msev) == "red":
                        _map_bad = True
                if not _map_has_leaf:
                    _map_bad = True
            if _extra_red or _map_bad:
                if _extra_red and not _map_bad:
                    # v1.99.51（dot 02:38 DRC）：ok 根 + list 容器内
                    # 独立显式红 child 是真实红，保留红而不再附加
                    # 根元数据灰（真实判例期望 red only）；映射畸形仍灰。
                    _lf = None
                else:
                    _lf = dict(_lf)
                    _lf.update(level="unknown", rule_id="OFFICIAL-UNKNOWN",
                               reason=REASON_UNRECOGNIZED,
                               detail="根状态 ok/green 与独立红 child/无法识别的"
                                      "明细映射冲突，结论待确认")
        if _lf is not None:
            out.append(_lf)
        return True, 1 + _extra_red
    # v1.26：结果容器键（count/errors/list...）优先于 status/level 等
    # 叶子键——{status:"failed",count:0,errors:[]} 旧版被当叶子判绿/判红。
    _result_like = any(
        k in node for k in ("details", "passed", "list", "count",
                            "errors", "findings", "results", "violations",
                            "items", "value", "ok", "failedItems",
                            "failed_items", "drc_results", "checks",
                            "failed", "running", "pending", "state",
                            "status", "result_status", "run_status",
                            "drc_status", "totalCount", "total_count",
                            "total", "errorCount", "error_count",
                            "violationCount", "violation_count", "error"))
    _leaf_like = (not _result_like) and any(
        k in node for k in ("errorType", "errorObjType", "errorInfo",
                            "globalIndex", "category", "type", "rule",
                            "code", "kind", "message", "severity", "level",
                            "detail", "description", "msg", "text",
                            "status", "state"))
    # v1.26（dot 16:34）：显式 ok 在任何层级都先验——ok=false 且
    # value:null / errors:[] / findings:[] 旧版落到空数组当完整成功；
    # ok=true 且 value:null 同样灰；错误优先，不当通过。
    if "ok" in node and not _leaf_like:
        okv = node.get("ok")
        if okv is False:
            detail = _text(_first(node, "error", "message", "msg",
                                  "errorInfo"))
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-WRAPPER-ERROR", "官方 DRC",
                "官方结果 ok=false（命令失败、未返回结果或内层结果"
                "失败）"
                + (f"：{detail[:200]}" if detail else "")
                + "，结论待确认（错误优先，不因 errors/findings 为空"
                "当成功）",
                "重跑官方 DRC 并核对 wrapper 后复检",
                reason=REASON_STATE_ERROR, category="drc"))
            return False, 0
        if okv is not True:
            out.append(_finding(
                "unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                f"官方结果 ok 非布尔值（{okv!r}），结果是否有效无法"
                "确认，结论待确认",
                "核对官方结果格式后复检",
                reason=REASON_UNRECOGNIZED, category="unknown"))
            return False, 0
        state["explicit_success"] = True
        if "value" in node:
            val = node.get("value")
            if val is None:
                out.append(_finding(
                    "unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                    "官方结果 ok=true 但 value=null，无实际结果内容，"
                    "不能当完整成功，结论待确认",
                    "重跑官方 DRC 并核对结果后复检",
                    reason=REASON_STATE_ERROR, category="unknown"))
                return False, 0
            if isinstance(val, (dict, list)) and not val:
                out.append(_finding(
                    "unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                    "官方结果 ok=true 但 value 为空"
                    f"{'字典' if isinstance(val, dict) else '数组'}，"
                    "无实际 DRC 结果内容，不能当完整成功，结论待确认",
                    "重跑官方 DRC 并导出非空结果后复检",
                    reason=REASON_STATE_ERROR, category="unknown"))
                return False, 0
            _empty_container_keys = {
                "result", "results", "details", "errors", "findings",
                "list", "violations", "items", "checks"}
            if isinstance(val, dict) and val \
                    and set(val) <= _empty_container_keys and all(
                        v is None or (isinstance(
                            v, (dict, list, tuple, str)) and len(v) == 0)
                        for v in val.values()):
                out.append(_finding(
                    "unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                    "官方结果 ok=true 但 value 仅含空结果容器（"
                    + "、".join(sorted(val)) + "），无实际 DRC 明细，"
                    "不能当完整成功，结论待确认",
                    "重跑官方 DRC 并导出非空结果后复检",
                    reason=REASON_STATE_ERROR, category="unknown"))
                return False, 0
            if isinstance(val, (dict, list)):
                state["official_wrapper"] = True
                res_c, _extra_val = _wrapper_payload(val)
                handled, hleaves = _wrapper_same_level_conflict(
                    node, res_c, category_path, out, state, depth,
                    extra=_extra_val)
                if handled:
                    if hleaves is None:
                        _rr, _rn = _flatten_official(
                            res_c, category_path, out, state, depth + 1)
                        hleaves = _rn
                    _wrapper_outer_checks(node, hleaves, out,
                                          extra=_extra_val)
                    return False, hleaves
                rec, leaves = _flatten_official(
                    res_c, category_path, out, state, depth + 1)
                _wrapper_outer_checks(node, leaves, out, extra=_extra_val)
                return rec, leaves
            out.append(_finding(
                "unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                f"官方结果 ok=true 但 value 形态无法识别"
                f"（{type(val).__name__}），未能归一化，结论待确认",
                "核对官方结果格式后复检",
                reason=REASON_UNRECOGNIZED, category="unknown"))
            return False, 0
    if "value" in node and isinstance(node.get("value"), dict) \
            and "result" in node["value"] and "board" in node["value"]:
        state["official_wrapper"] = True
        res_c, _extra_v = _wrapper_payload(node["value"])
        handled, hleaves = _wrapper_same_level_conflict(
            node, res_c, category_path, out, state, depth, extra=_extra_v)
        if handled:
            if hleaves is None:
                _rr, hleaves = _flatten_official(
                    res_c, category_path, out, state, depth + 1)
            _wrapper_outer_checks(node, hleaves, out, extra=_extra_v)
            return False, hleaves
        rec, leaves = _flatten_official(
            res_c, category_path, out, state, depth + 1)
        _wrapper_outer_checks(node, leaves, out, extra=_extra_v)
        return rec, leaves
    if "result" in node and "board" in node \
            and isinstance(node.get("result"), (dict, list)):
        state["official_wrapper"] = True
        handled, hleaves = _wrapper_same_level_conflict(
            node, node["result"], category_path, out, state, depth)
        if handled:
            if hleaves is None:
                _rr, hleaves = _flatten_official(
                    node["result"], category_path, out, state, depth + 1)
            _wrapper_outer_checks(node, hleaves, out)
            return False, hleaves
        rec, leaves = _flatten_official(node["result"], category_path, out,
                                        state, depth + 1)
        _wrapper_outer_checks(node, leaves, out)
        return rec, leaves
    # v1.26：非叶子节点的显式状态/失败布尔/错误字段——failed、
    # running、pending 等明确状态与计数矛盾时灰灯，错误优先。
    if not _leaf_like:
        # v1.29：畸形计数先验（count/totalCount/violations/failedItems 等
        # 负数/小数/字符串/布尔/NaN 旧版可能被当 0 或跳过而假绿）。
        for _ck in _ALL_COUNT_KEYS:
            if _ck not in node:
                continue
            _raw = node.get(_ck)
            if _ck in ("failed", "violations") and (
                    isinstance(_raw, bool)
                    or isinstance(_raw, (list, tuple, dict))):
                continue  # 失败布尔旗标/结果容器另行处理
            _cv = _valid_count_value(_raw)
            if _cv is None:
                _rec, _lv = _flatten_status_payload(
                    node, category_path, out, state, depth)
                out.append(_finding(
                    "unknown", "OFFICIAL-DRC-COUNT-MISMATCH", "官方 DRC",
                    f"官方结果计数 {_ck} 畸形（{_raw!r}，须非负整数），"
                    + (f"已保留其显式明细 {_lv} 条并另列计数待确认"
                       if _lv else "结论待确认"),
                    "重跑官方 DRC 并核对计数后复检",
                    reason=REASON_COUNT_MISMATCH, category="drc",
                    extra={"detail_leaf_count": _lv}))
                return False, _lv
        _pairs = _status_pairs(node)
        _lows = {v.strip().lower() for _, v in _pairs}
        if len(_lows) > 1:
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-CONFLICT", "官方 DRC",
                "官方结果状态别名冲突（"
                + "、".join(f"{k}={v}" for k, v in _pairs)
                + "），拒绝择一，结论待确认",
                "重跑官方 DRC 并核对状态后复检",
                reason=REASON_CONFLICT, category="drc"))
            _rec, _lv = _flatten_status_payload(
                node, category_path, out, state, depth)
            return False, _lv
        if len(_lows) == 1:
            _k, _sv = _pairs[0]
            _low = next(iter(_lows))
            if _low in _FAIL_STATES:
                # v1.29（dot 17:02 P1）：真实 reopen-drc 结果
                # state=failed,totalCount=2,violations=2 表示 DRC 已
                # 检查并发现违规：先保留显式明细红，再另列状态灰；
                # 旧版直接返回灰把两条真实违规丢弃。
                _rec, _lv = _flatten_status_payload(
                    node, category_path, out, state, depth)
                out.append(_finding(
                    "unknown", "OFFICIAL-DRC-STATUS-ERROR", "官方 DRC",
                    f"官方结果 {_k}={_sv}（失败/运行中/未完成），"
                    + (f"已保留其显式明细 {_lv} 条并另列状态待确认；"
                       if _lv else "无显式明细，")
                    + "不能当完整成功，结论待确认",
                    "等待官方 DRC 完成或重跑并核对结果后复检",
                    reason=REASON_STATE_ERROR, category="drc",
                    extra={"state_key": _k, "state_value": _sv,
                           "detail_leaf_count": _lv}))
                return False, _lv
            if _low in _OK_STATES:
                state["explicit_success"] = True
            else:
                _rec, _lv = _flatten_status_payload(
                    node, category_path, out, state, depth)
                out.append(_finding(
                    "unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                    f"官方结果 {_k}={_sv} 状态无法识别，"
                    + (f"已保留其显式明细 {_lv} 条并另列状态待确认"
                       if _lv else "结论待确认"),
                    "核对官方结果格式后复检",
                    reason=REASON_UNRECOGNIZED, category="unknown",
                    extra={"detail_leaf_count": _lv}))
                return False, _lv
        for _k in _FAIL_FLAGS:
            if node.get(_k) is True:
                _rec, _lv = _flatten_status_payload(
                    node, category_path, out, state, depth)
                out.append(_finding(
                    "unknown", "OFFICIAL-DRC-STATUS-ERROR", "官方 DRC",
                    f"官方结果 {_k}=true（失败/运行中/未完成），不能"
                    "当完整成功，结论待确认",
                    "等待官方 DRC 完成或重跑后复检",
                    reason=REASON_STATE_ERROR, category="drc"))
                return False, _lv
        _err = node.get("error")
        if _err not in (None, False, "", [], {}):
            # v1.99.51（dot 02:38 DRC 真实矩阵）：status ok + error
            # job 元数据仍须保留 details 中独立红 child；另列错误灰。
            _rec, _lv = _flatten_status_payload(
                node, category_path, out, state, depth)
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-STATUS-ERROR", "官方 DRC",
                f"官方结果带 error={_text(_err) or str(_err)[:160]}，不能当完整成功，"
                + (f"已保留其显式明细 {_lv} 条并另列错误待确认；"
                   if _lv else "结论待确认"),
                "核对官方错误后重跑复检",
                reason=REASON_STATE_ERROR, category="drc",
                extra={"detail_leaf_count": _lv}))
            return False, _lv
        # 重复错误容器冲突：同时存在多个结果容器且内容不一致，拒绝择一
        _containers = [(k, node[k]) for k in _RESULT_KEYS
                       if isinstance(node.get(k), (list, tuple, dict))]
        if len(_containers) >= 2:
            _base_k, _base_v = _containers[0]
            if any(v != _base_v for _, v in _containers[1:]):
                out.append(_finding(
                    "unknown", "OFFICIAL-DRC-CONFLICT", "官方 DRC",
                    "官方结果同时含多个结果容器（"
                    + "、".join(k for k, _ in _containers)
                    + "）且内容不一致，拒绝择一，结论待确认",
                    "重跑官方 DRC 并导出唯一结果容器后复检",
                    reason=REASON_CONFLICT, category="drc"))
                # v1.99.51：冲突容器内已有独立显式明细仍须逐路保留，
                # 不因冲突只输出一条灰而吞红。
                _cleaves = 0
                for _ck, _cv in _containers:
                    _cr, _cl = _flatten_official(
                        _cv, category_path, out, state, depth + 1)
                    _cleaves += _cl
                return False, _cleaves
    # 真机顶层：{passed, details}
    if "details" in node or "passed" in node:
        details = node.get("details")
        passed = node.get("passed")
        had_details = "details" in node
        if passed is not None and not isinstance(passed, bool):
            out.append(_finding(
                "unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                f"官方结果 passed 非布尔值（{passed!r}），结果是否有效"
                "无法确认，结论待确认", "核对官方结果格式后复检",
                reason=REASON_UNRECOGNIZED, category="unknown"))
            return False, 0
        if not had_details:
            # v1.29：passed 与同层 errors/findings 等容器并存时按容器
            # 展开（旧版忽略容器、passed=false 被误判「details 无叶子」）
            for _k in _RESULT_KEYS + ("list", "result", "value"):
                if isinstance(node.get(_k), (list, tuple, dict)):
                    details = node[_k]
                    break
            else:
                details = []
            if passed is True and not details:
                out.append(_finding(
                    "unknown", "OFFICIAL-DRC-COUNT-MISMATCH", "官方 DRC",
                    "官方 passed=true 但缺 details 清单（未给出任何明细"
                    "数组），不能确认完整成功，结论待确认",
                    "重跑官方 DRC 并导出 details（空数组也须显式给出）"
                    "后复检", reason=REASON_PASSED_MISMATCH,
                    category="drc"))
                return False, 0
        if details is None:
            details = []
        if not isinstance(details, (list, tuple, dict)):
            out.append(_finding(
                "unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                "官方结果 details 形态无法识别，未能归一化",
                "核对官方结果格式后复检",
                reason=REASON_UNRECOGNIZED, category="unknown"))
            return False, 0
        recognized, leaves = _flatten_official(
            details, category_path, out, state, depth + 1)
        _sib_containers = [
            (k, node[k]) for k in (
                "findings", "errors", "results", "violations", "items",
                "drc_results", "checks", "list", "result", "value")
            if k in node and isinstance(node.get(k), (list, tuple, dict))]
        if leaves and any(v != details for _, v in _sib_containers):
            # v1.99.51（dot 02:38 DRC）：details 有真实明细且同层其他
            # 结果容器内容不一致（如 findings=[]），保留明细并另列冲突。
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-CONFLICT", "官方 DRC",
                "官方结果 details 与同层其他结果容器（"
                + "、".join(k for k, _ in _sib_containers)
                + "）内容不一致，已保留 details 显式明细，结论待确认",
                "重跑官方 DRC 并导出唯一结果容器后复检",
                reason=REASON_CONFLICT, category="drc"))
        _has_index_marker = any(
            node.get(_gk) is not None
            for _gk in ("globalIndex", "global_index"))
        if _has_index_marker and leaves == 0 and not out:
            _extra_leaves = 0
            for _ek in ("findings", "errors", "results", "checks",
                        "violations", "items", "list", "value", "result"):
                if _ek in node and isinstance(
                        node.get(_ek), (list, tuple, dict)) and node[_ek]:
                    _er, _el = _flatten_official(
                        node[_ek], category_path, out, state, depth + 1)
                    _extra_leaves += _el
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-PASSED-MISMATCH", "官方 DRC",
                "官方结果带 globalIndex 索引但 details 无任何叶子"
                + (f"，其他容器显式明细 {_extra_leaves} 条已保留，"
                   "结论待确认" if _extra_leaves else "，结论待确认"),
                "重跑官方 DRC 并导出完整 details 后复检",
                reason=REASON_PASSED_MISMATCH, category="drc"))
            return False, _extra_leaves
        if leaves == 0 and not _has_index_marker:
            _p_reds = 0
            for _pk in ("checks", "items", "list", "findings", "errors",
                        "results", "violations", "value", "result"):
                if _pk == "details" or _pk not in node:
                    continue
                _pv = node.get(_pk)
                if not isinstance(_pv, (list, tuple, dict)):
                    continue
                for _pc in _iter_nested_container_dicts(_pv):
                    _psev = (_text(_first(_pc, "severity", "level"))
                             or "").lower()
                    _ptyped = any(_k in _pc for _k in (
                        "type", "category", "rule", "code"))
                    _pgeo = any(_k in _pc and _pc.get(_k) is not None
                                for _k in (
                                    "layer", "layer_code", "net", "net1",
                                    "net2", "layer1", "layer2", "x", "y",
                                    "x_mm", "y_mm", "x1", "y1", "x2",
                                    "y2", "distance", "clearance",
                                    "actual_mm", "required_mm"))
                    _pstrong = any(_k in _pc for _k in (
                        "errorType", "errorObjType", "errorInfo"))
                    if not (_pstrong or (
                            _LEVEL_MAP.get(_psev) == "red"
                            and _ptyped and _pgeo)):
                        continue
                    _p_reds += _preserve_explicit_red(
                        _pc, out, category_path, depth + 1, None, True)
            if _p_reds:
                if passed is not None:
                    _p_rule = "OFFICIAL-DRC-PASSED-MISMATCH"
                    _p_reason = REASON_PASSED_MISMATCH
                    _p_detail = (f"官方 passed={passed!r}、details 无叶子"
                                 f"但其他容器含 {_p_reds} 条独立红 child，"
                                 "结果自相矛盾，结论待确认")
                else:
                    _p_rule = "OFFICIAL-DRC-CONFLICT"
                    _p_reason = REASON_CONFLICT
                    _p_detail = (f"官方状态声明但 details 无叶子、其他容器含 "
                                 f"{_p_reds} 条独立红 child，结果自相矛盾，"
                                 "结论待确认")
                out.append(_finding(
                    "unknown", _p_rule, "官方 DRC", _p_detail,
                    "重跑官方 DRC 并核对结果后复检",
                    reason=_p_reason, category="drc"))
                return False, _p_reds
        if passed is True:
            state["explicit_success"] = True
        # v1.26/1.29：passed 与 failedItems/计数/明细矛盾灰灯；totalCount/
        # violations 等统一按非负整数核对（畸形已在入口拦截）。
        for _ck in _ALL_COUNT_KEYS:
            if _ck not in node:
                continue
            _raw = node.get(_ck)
            if _ck in ("failed", "violations") and (
                    isinstance(_raw, bool)
                    or isinstance(_raw, (list, tuple, dict))):
                continue
            _cv = _valid_count_value(_raw)
            if _cv is None:
                out.append(_finding(
                    "unknown", "OFFICIAL-DRC-COUNT-MISMATCH", "官方 DRC",
                    f"官方结果计数 {_ck} 畸形（{_raw!r}），结论待确认",
                    "重跑官方 DRC 并核对计数后复检",
                    reason=REASON_COUNT_MISMATCH, category="drc"))
                continue
            if _cv != leaves or (_cv > 0 and passed is True):
                out.append(_finding(
                    "unknown", "OFFICIAL-DRC-COUNT-MISMATCH", "官方 DRC",
                    f"官方结果声明 {_ck}={_cv:g} 但 passed={passed!r}、"
                    f"实际展开明细 {leaves} 条，自相矛盾，结论待确认",
                    "重跑官方 DRC 并核对结果后复检",
                    reason=REASON_COUNT_MISMATCH, category="drc",
                    extra={"declared_count": _cv,
                           "actual_leaf_count": leaves}))
                break
        if passed is True and leaves:
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-PASSED-MISMATCH", "官方 DRC",
                f"官方 passed=true 但 details 含 {leaves} 条叶子，"
                "结果自相矛盾，结论待确认",
                "重跑官方 DRC 并核对结果后复检",
                reason=REASON_PASSED_MISMATCH, category="drc"))
        elif passed is False and not leaves and recognized:
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-PASSED-MISMATCH", "官方 DRC",
                "官方 passed=false 但 details 无叶子条目，"
                "违规明细缺失，结论待确认",
                "重跑官方 DRC 并导出完整 details 后复检",
                reason=REASON_PASSED_MISMATCH, category="drc"))
            return True, 0
        _status_only_success = (
            passed is None
            and not any(node.get(_k) is True for _k in ("passed", "ok"))
            and any(_k in node for _k in (
                "status", "state", "severity", "level",
                "result_status", "run_status", "drc_status"))
            and "value" not in node and "result" not in node)
        if (_status_only_success and leaves == 0 and not out
                and recognized):
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-EMPTY-UNVERIFIED", "官方 DRC",
                "官方结果仅状态成功且 details 无叶子，缺 passed/board "
                "完整成功证据，不能当完整通过，结论待确认",
                "重跑官方 DRC 并导出 passed/details 后复检",
                reason=REASON_STATE_ERROR, category="drc"))
            return False, 0
        if _fl_null_err:
            # v1.99.51：errorType/errorObjType 占位 null 不是有效违例
            # 身份；保留 details 独立红 child 并另列身份灰色。
            out.append(_finding(
                "unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                "官方结果 errorType/errorObjType 为空占位，非有效违例身份，"
                "结论待确认", "重跑官方 DRC 并核对结果后复检",
                reason=REASON_UNRECOGNIZED, category="unknown"))
        return recognized, leaves
    # 旧扁平容器：{findings|errors|results|...: [...]}
    for key in _RESULT_KEYS:
        if isinstance(node.get(key), (list, tuple)):
            _recognized, _leaves = _flatten_official(
                node[key], category_path, out, state, depth + 1)
            for _ck in _ALL_COUNT_KEYS:
                if _ck not in node:
                    continue
                _raw = node.get(_ck)
                if _ck in ("failed", "violations") and (
                        isinstance(_raw, bool)
                        or isinstance(_raw, (list, tuple, dict))):
                    continue
                _cv = _valid_count_value(_raw)
                if _cv is None:
                    continue
                _bad = _cv != _leaves
                if _bad:
                    out.append(_finding(
                        "unknown", "OFFICIAL-DRC-COUNT-MISMATCH",
                        "官方 DRC",
                        f"官方结果声明 {_ck}={_cv:g}，实际展开叶子 "
                        f"{_leaves} 条，账对不上，结论待确认",
                        "重跑官方 DRC 并核对结果后复检",
                        reason=REASON_COUNT_MISMATCH, category="drc",
                        extra={"declared_count": _cv,
                               "actual_leaf_count": _leaves}))
                    break
            return _recognized, _leaves
    # 真机分类节点：{name, count, list}
    if _is_category_node(node):
        name = _text(node.get("name"))
        path = category_path + (name,)
        recognized, leaves = _flatten_official(
            node["list"], path, out, state, depth + 1)
        declared = _valid_count_value(node.get("count"))
        if declared is not None and declared != leaves:
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-COUNT-MISMATCH", "官方 DRC",
                f"分类 {' / '.join(path)} 声明 count={declared:g}，"
                f"实际展开叶子 {leaves} 条，账对不上，结论待确认",
                "重跑官方 DRC 并核对 details 后复检",
                reason=REASON_COUNT_MISMATCH, category="drc",
                extra={"category_path": list(path),
                       "declared_count": declared,
                       "actual_leaf_count": leaves}))
        return recognized, leaves
    # v1.99.44（dot 02:38 DRC）：checks/findings 等可能是 {id: leaf}
    # 纯映射字典（无任何已知报告/违例键）；遍历其值保留显式红 child，
    # 不能把映射当不可识别空容器丢掉红明细（旧 status ok/globalIndex
    # + checks:{31:红31} 只报 PASSED-MISMATCH 丢红）。
    _known_map_keys = (
        "errorType", "errorObjType", "errorInfo", "globalIndex",
        "global_index", "type", "category", "rule", "code", "severity",
        "level", "description", "message", "detail", "msg", "text",
        "status", "state", "passed", "ok", "count", "list", "items",
        "checks", "details", "findings", "errors", "results", "violations",
        "value", "result", "name", "provider", "report_status",
        "reportStatus", "error", "failedItems", "failed_items",
        "errorCount", "error_count", "totalCount", "total_count",
        "violationCount", "violation_count")
    if node and not any(k in node for k in _known_map_keys) and all(
            isinstance(v, (dict, list, tuple)) for v in node.values()):
        _mr, _ml = False, 0
        for _mv in node.values():
            _r, _l = _flatten_official(
                _mv, category_path, out, state, depth + 1)
            _mr = _mr or _r
            _ml += _l
        if _ml:
            return _mr, _ml

    # v1.99.7（dot 01:34）：status ok/globalIndex 的 value/result/findings
    # 等容器 wrapper 不能落到 _is_leaf 当绿/红叶；递归容器保真实 child。
    _wrap_containers = ("value", "result", "results", "checks", "errors",
                        "findings", "violations", "items", "list",
                        "details")
    if not _fl_err_id and any(
            isinstance(node.get(_k), (list, tuple, dict))
            and node.get(_k) for _k in _wrap_containers):
        _wr, _wl = False, 0
        for _wk in _wrap_containers:
            if _wk in node and isinstance(
                    node.get(_wk), (list, tuple, dict)):
                _rec, _lv = _flatten_official(
                    node[_wk], category_path, out, state, depth + 1)
                _wr = _wr or _rec
                _wl += _lv
        if _wl == 0 and any(node.get(_gk) is not None for _gk in (
                "globalIndex", "global_index")) and not out:
            out.append(_finding(
                "unknown", "OFFICIAL-DRC-PASSED-MISMATCH", "官方 DRC",
                "官方结果带 globalIndex 索引但容器无叶子，结论待确认",
                "重跑官方 DRC 并导出完整 details 后复检",
                reason=REASON_PASSED_MISMATCH, category="drc"))
            return False, 0
        if _wl or _wr:
            return _wr, _wl
    _status_only = (any(k in node for k in (
        "status", "state", "severity", "level", "result_status",
        "run_status", "drc_status"))
        and not any(node.get(k) is True for k in ("passed", "ok"))
        and "value" not in node and "result" not in node)
    if _status_only and state.get("explicit_success") and all(
            isinstance(node.get(k), (list, tuple, dict)) and not node.get(k)
            for k in ("details", "checks", "items", "list", "violations",
                      "errors", "findings", "results") if k in node):
        out.append(_finding(
            "unknown", "OFFICIAL-DRC-EMPTY-UNVERIFIED", "官方 DRC",
            "官方结果仅状态成功且明细为空，缺 passed/board 完整成功证据，"
            "不能当完整通过，结论待确认",
            "重跑官方 DRC 并导出 passed/details 后复检",
            reason=REASON_STATE_ERROR, category="drc"))
        return False, 0
    if not _leaf_like and state.get("explicit_success") \
            and not any(k in node for k in ("type", "message", "errorType",
                                            "errorInfo", "globalIndex",
                                            "category", "rule", "code")):
        return True, 0
    if _is_leaf(node):
        if state.get("leaf_total", 0) >= _MAX_LEAVES:
            return True, 1
        state["leaf_total"] = state.get("leaf_total", 0) + 1
        out.append(_normalize_entry(
            node, category_path,
            raw_units=bool(state.get("official_wrapper"))))
        return True, 1
    # 无法识别的 dict：灰灯，不当没问题
    out.append(_finding(
        "unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
        "官方 DRC 结果形态无法识别，未能归一化",
        "核对官方结果格式（passed/details 嵌套树或扁平 list）后复检",
        reason=REASON_UNRECOGNIZED, category="unknown"))
    return False, 0


class InvalidOfficialJSON(ValueError):
    """官方 DRC 输入不符合 JSON 数值、类型或嵌套限制。"""


def _check_finite_json_tree(val, depth=0):
    """检查所有字段，包括归一化不读取的附加数据。解析器可能把
    1e999 读成无穷大，此时 parse_constant 不会触发。"""
    if depth > 200:
        raise InvalidOfficialJSON("官方 DRC JSON 嵌套过深")
    if isinstance(val, float):
        if not math.isfinite(val):
            raise InvalidOfficialJSON("官方 DRC JSON 含非有限数值 NaN/Infinity")
    elif isinstance(val, dict):
        for key, child in val.items():
            if not isinstance(key, str):
                raise InvalidOfficialJSON("官方 DRC JSON 对象键必须是字符串")
            _check_finite_json_tree(child, depth + 1)
    elif isinstance(val, list):
        for child in val:
            _check_finite_json_tree(child, depth + 1)
    elif val is not None and not isinstance(val, (str, int)):
        raise InvalidOfficialJSON("官方 DRC JSON 含不支持的值类型")


def _bind_native_merge_source(raw, findings):
    """只绑定单一明确原生报告内同一真实分类列表，绝不猜 wrapper 血统。

    原生报告的 globalIndex 可能在不同报告/分类容器重复。同名分类、
    相同原始 leaf 都不足以证明来源相同。仅接受直接 passed/details
    和完整分类 list 的已知形态；以实际分类列表序号、每次规范化专属
    内部令牌绑定原始 leaf。任何无法唯一绑定或计数不一致均不去重。
    """
    identity_keys = ("report_id", "reportId", "board_id", "boardId")
    if (not isinstance(raw, dict) or raw.get("passed") is not False
            or set(raw) - {"passed", "details", *identity_keys}
            or not isinstance(raw.get("details"), list)
            or not raw["details"]):
        return False
    for names in (("report_id", "reportId"), ("board_id", "boardId")):
        values = [raw[k] for k in names if k in raw]
        if values and (not all(
                (type(v) is int and 0 <= v <= 2**53 - 1)
                or (type(v) is str and bool(v.strip()) and len(v) <= 200)
                for v in values) or any(
                type(v) is not type(values[0]) or v != values[0]
                for v in values)):
            return False
    by_digest, raw_counts = {}, {}
    raw_total = 0
    native_leaf_keys = {"errorType", "errorObjType", "errorInfo",
                        "globalIndex", "global_index", "pos", "objs",
                        "severity", "level", "status"}
    try:
        for index, category in enumerate(raw["details"]):
            if (not isinstance(category, dict)
                    or set(category) != {"name", "count", "list"}
                    or not isinstance(category["name"], str)
                    or not category["name"].strip()
                    or not isinstance(category["list"], list)
                    or type(category["count"]) is not int
                    or category["count"] != len(category["list"])):
                return False
            for leaf in category["list"]:
                if (not isinstance(leaf, dict) or set(leaf) - native_leaf_keys
                        or not isinstance(leaf.get("errorType"), str)
                        or not leaf["errorType"].strip()
                        or any(k in leaf and not isinstance(leaf[k], str)
                               for k in ("errorObjType", "errorInfo"))
                        or ("pos" in leaf and not isinstance(leaf["pos"], dict))
                        or ("objs" in leaf and not isinstance(leaf["objs"],
                                                               (list, dict)))):
                    return False
                digest = _merge_raw_digest(leaf)
                if digest in by_digest and by_digest[digest] != index:
                    # 两个容器里的同一 digest 无法凭归一化结果反推其来源。
                    return False
                by_digest[digest] = index
                raw_counts[digest] = raw_counts.get(digest, 0) + 1
                raw_total += 1
                if raw_total > _MAX_LEAVES:
                    return False
    except (TypeError, ValueError, OverflowError, RecursionError):
        return False
    normalized_counts = {}
    for f in findings:
        digest = f.get("_official_merge_raw_sha256") if isinstance(f, dict) else None
        if digest not in by_digest:
            return False
        normalized_counts[digest] = normalized_counts.get(digest, 0) + 1
    if not raw_counts or normalized_counts != raw_counts:
        return False
    # 不序列化、不公开、不跨 normalize 调用复用的内部来源令牌。
    report_token = object()
    for f in findings:
        f["_official_merge_source_scope"] = (
            report_token, by_digest[f["_official_merge_raw_sha256"]])
    return True


def normalize_official_findings(raw, *, strict_json=False,
                                for_merge=False) -> list[dict]:
    """官方 DRC 结果归一化为 Finding 列表。

    支持真机形态 {passed, details:[{name,count,list:[叶子]}]}
    递归展开（2 分类 4 叶子得 4 条），兼容旧扁平形态。
    空结果（官方跑完无报错）返回一条绿灯；形态无法识别 /
    count 对不上 / passed 与 details 矛盾返回灰灯。
    CLI 和 MCP 使用 strict_json 将非有限数值作为输入错误返回。
    直接调用默认保留 Finding 接口，非法输入返回灰灯。
    for_merge=True 仅供实际合并：保留内部原始叶指纹直到合并。
    """
    try:
        _check_finite_json_tree(raw)
    except InvalidOfficialJSON as exc:
        if strict_json:
            raise
        return [_finding("unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                         str(exc), "核对官方结果文件后复检",
                         reason=REASON_UNRECOGNIZED, category="unknown")]
    out, state = [], {}
    recognized, _leaves = _flatten_official(raw, (), out, state)
    if out and any(isinstance(f, dict) and f.get(
            "_red_severity_before_conflict") for f in out):
        _expanded = []
        for _f in out:
            if isinstance(_f, dict) and _f.get(
                    "_red_severity_before_conflict"):
                _red = dict(_f)
                _red.pop("_red_severity_before_conflict", None)
                _red["level"] = "red"
                _red.pop("global_index_conflict", None)
                _red.pop("global_index_values", None)
                _red["detail"] = str(_red.get("detail") or "").replace(
                    "globalIndex/global_index 冲突；", "").replace(
                    "；；", "；").strip()
                _expanded.append(_red)
            if isinstance(_f, dict):
                _f.pop("_red_severity_before_conflict", None)
            _expanded.append(_f)
        out = _expanded
    if not out:
        if recognized:
            return [_finding("green", "OFFICIAL-DRC", "官方 DRC",
                             "官方 DRC 无报错条目", category="drc")]
        return [_finding("unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                         "官方 DRC 结果形态无法识别，未能归一化",
                         "核对官方结果格式后复检",
                         reason=REASON_UNRECOGNIZED, category="unknown")]
    if (not for_merge or not recognized
            or not _bind_native_merge_source(raw, out)):
        for f in out:
            if isinstance(f, dict):
                f.pop("_official_merge_raw_sha256", None)
                f.pop("_official_merge_source_scope", None)
    return out


# ------------------------------------------------------------------- 入口
def check_official_drc(ir_or_path=None, raw=None, probe_result=None
                       ) -> list[dict]:
    """官方 DRC 聚合入口。

    raw 提供时直接归一化（离线结果文件）；未提供时探测
    lceda-pro：不可用灰灯说明原因，可用也灰灯——dot 真机证据
    已确认内部 API eda.pcb_Drc.check 与嵌套树结果形态，但从
    本工具调用该 API 的通道尚未接通，不编造命令名。
    ir_or_path 预留给接通后指定工程，当前不使用。
    """
    if raw is not None:
        return normalize_official_findings(raw)
    probe = probe_result if isinstance(probe_result, dict) \
        else probe_lceda()
    if not probe.get("available"):
        return [_finding(
            "unknown", "OFFICIAL-DRC-UNAVAILABLE", "官方 DRC",
            f"未运行官方 DRC：{probe.get('reason') or 'lceda-pro 不可用'}",
            "在装有嘉立创 EDA 桌面端的电脑上运行，或用 "
            "--official-drc-json 喂官方结果 JSON",
            reason=REASON_UNAVAILABLE, category="drc")]
    return [_finding(
        "unknown", "OFFICIAL-DRC-PENDING", "官方 DRC",
        f"未运行官方 DRC：已探测到 {probe.get('name')}"
        f"（{probe.get('path')}）；内部 API 与结果形态已由 dot "
        "真机证据确认（V4.1.140），但本工具调用通道尚未接通，"
        "不编造命令名",
        "待 dot 复跑确认调用通道后接通；期间可用 "
        "--official-drc-json 喂官方结果 JSON 聚合",
        reason=REASON_PENDING, category="drc")]


# ------------------------------------------------------------------- 去重
def _own_category(finding):
    """自有 Finding 的类别键：优先已有 category，否则按 rule_id/文案映射。"""
    cat = finding.get("category")
    if cat:
        return str(cat).lower()
    text = f"{finding.get('rule_id', '')} {finding.get('item', '')} " \
           f"{finding.get('detail', '')}"
    _, _, _, category = _categorize(text)
    return category


def _coord_quant(v):
    """v1.54（dot 01:04 Q67）：巨大有限坐标不因 *100/round 溢出
    丢 finding；可量化按 0.01mm，不可量化保留原值键。"""
    try:
        prod = v * 100.0
        if not math.isfinite(prod):
            return ("raw", repr(v))
        return ("q", round(prod))
    except (OverflowError, ValueError):
        return ("raw", repr(v))


def _objs_key(value):
    if value is None:
        return ""
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True,
                          default=str)
    except (TypeError, ValueError):
        return str(value)


def _dedupe_key(finding):
    category = _own_category(finding)
    layer = _text(finding.get("layer")) or ""
    _objs_sha = str(finding.get("objs_full_sha256") or "")
    x, y = _num(finding.get("x_mm")), _num(finding.get("y_mm"))
    if x is not None and y is not None:
        # 坐标量化到 0.01mm；但不同 globalIndex 身份不得因同/近位置
        # 被合并（v1.92 dot 23:05：31/32 被误合成 1 且 detail 称 2）。
        if finding.get("global_index") is not None:
            return (category, layer, _coord_quant(x), _coord_quant(y),
                    "globalIndex", str(finding["global_index"]),
                    "detail", str(finding.get("detail") or ""),
                    "objs", _objs_key(finding.get("objs")),
                    "objs_sha", _objs_sha)
        return (category, layer, _coord_quant(x), _coord_quant(y),
                "net", _text(finding.get("net")) or "",
                "objs", _objs_key(finding.get("objs")),
                "objs_sha", _objs_sha)
    # 真机叶子无 mm 坐标：用 globalIndex / 原始 pos 区分，
    # 避免同分类同网络的不同叶子被误合并丢条
    if finding.get("global_index") is not None:
        return (category, layer, "globalIndex",
                str(finding["global_index"]),
                "detail", str(finding.get("detail") or ""),
                "objs", _objs_key(finding.get("objs")),
                "objs_sha", _objs_sha)
    pos = finding.get("pos")
    if isinstance(pos, dict) and _num(pos.get("x")) is not None \
            and _num(pos.get("y")) is not None:
        return (category, layer, "pos", _num(pos["x"]), _num(pos["y"]),
                _text(finding.get("net")) or "")
    # 无坐标时用 网络+对象+分类路径 区分，避免误合并
    return (category, layer, _text(finding.get("net")) or "",
            _text(finding.get("component")) or "",
            str(finding.get("global_index", "")),
            str(finding.get("rule_id", "")),
            "/".join(finding.get("category_path") or []))


_SEVERITY_RANK = {"red": 3, "unknown": 2, "yellow": 1, "green": 0}


def dedupe_findings(findings) -> list[dict]:
    """历史兼容启发式接口；实际合并须使用 merge_official_findings。
    按 类别+层+坐标量化 去重；同键保留更严重者（红>灰>黄），
    同级官方 Finding 优先（v0.9：官方黄灯不得覆盖自有红灯/灰灯
    把问题洗白）。保留首次出现的位置顺序。绿灯不参与去重。"""
    out = []
    index_by_key = {}
    for finding in findings or []:
        if not isinstance(finding, dict) or finding.get("level") == "green":
            out.append(finding)
            continue
        key = _dedupe_key(finding)
        if finding.get("global_index_conflict") is True:
            key = (key, "gi_conflict", True)
        if key in index_by_key:
            kept = out[index_by_key[key]]
            # v1.99.3（dot 01:04）：两个官方来源同坐标/同网但消息不同
            # （或长 detail 尾不同）不得合并；自有 vs 官方仍按旧合并
            # 且官方优先。
            if kept.get("source") == "official" \
                    and finding.get("source") == "official" \
                    and ((str(kept.get("detail") or ""))
                         != (str(finding.get("detail") or ""))
                         ):
                key = (key, "detail", str(finding.get("detail") or ""))
        if key not in index_by_key:
            index_by_key[key] = len(out)
            out.append(finding)
            continue
        kept = out[index_by_key[key]]
        kept_rank = _SEVERITY_RANK.get(kept.get("level"), 2)
        new_rank = _SEVERITY_RANK.get(finding.get("level"), 2)
        if new_rank > kept_rank or (
                new_rank == kept_rank
                and kept.get("source") != "official"
                and finding.get("source") == "official"):
            out[index_by_key[key]] = finding
    return out



def merge_official_findings(own, official) -> list[dict]:
    """实际 CLI/MCP 合并：自有清单的每一条、顺序、对象原样保留。

    当前没有证据表明自有 ID 与原生 DRC globalIndex 共享命名空间，
    因此不按分类/坐标/文案猜测跨源等义。只有在同一明确原生
    报告的同一个分类列表内，合法原生索引、完整原始叶指纹及
    规范化证据均相同且该索引无其它证据冲突时，才合并官方重复诊断。此处的
    原生身份仍是所给报告的声明，不认证报告或 PCB 实物。
    """
    out = list(own or [])
    rows = []
    identities = {}
    conflicts = set()
    known = {"OFFICIAL-" + suffix: suffix.lower()
             for _, suffix, _, _ in _CATEGORY_MAP}
    complete = True
    for raw in official or []:
        if not isinstance(raw, dict):
            rows.append((raw, None, None))
            complete = False
            continue
        f = dict(raw)
        digest = f.pop("_official_merge_raw_sha256", None)
        scope = f.pop("_official_merge_source_scope", None)
        gi = f.get("global_index")
        identity = None
        key = None
        if (f.get("source") == "official" and f.get("reason") is None
                and f.get("level") in ("red", "yellow")
                and f.get("coupon_impact") == "none"
                and isinstance(f.get("rule_id"), str)
                and f["rule_id"] in known
                and f.get("category") == known[f["rule_id"]]
                and type(gi) is int and 0 <= gi <= 2**53 - 1
                and not f.get("global_index_conflict")
                and isinstance(scope, tuple) and len(scope) == 2
                and type(scope[0]) is object
                and type(scope[1]) is int and scope[1] >= 0
                and isinstance(digest, str)
                and re.fullmatch(r"[0-9a-f]{64}", digest)):
            try:
                canonical = json.dumps(f, ensure_ascii=False,
                                       sort_keys=True, allow_nan=False,
                                       separators=(",", ":"))
                # 即便原始指纹相同，受限展示/单位冲突仍不消重复，
                # 避免把任何已截断或不完整证据误称完整同源记录。
                if ("已截断" not in canonical and "…" not in canonical
                        and "单位声明冲突" not in canonical):
                    identity = (scope, gi)
                    key = (digest, canonical)
            except (TypeError, ValueError, OverflowError, RecursionError):
                pass
        if key is None:
            # 不完整/不可用/不支持/矛盾或无原生身份时，整批保留；
            # 不让其触发任何自有或官方证据消失。
            complete = False
        elif identity in identities and identities[identity] != key:
            conflicts.add(identity)
        elif identity not in identities:
            identities[identity] = key
        rows.append((f, identity, key))
    seen = set()
    for row, identity, key in rows:
        if complete and key is not None and identity not in conflicts:
            if identity in seen:
                continue
            seen.add(identity)
        out.append(row)
    return out
