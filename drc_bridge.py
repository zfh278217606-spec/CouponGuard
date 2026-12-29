"""CouponGuard 官方 DRC 聚合桥（v0.8 骨架）。

定位：官方 DRC（嘉立创 EDA 桌面端 lceda-pro CLI）查电气/几何硬伤
最准，CouponGuard 不复刻，只做聚合——把官方结果归一化成与自有
规则同一套 Finding 结构（level/rule_id/item/detail/advice/
coupon_impact），做中文归因，并与自有 Finding 去重（官方优先）。

当前状态（重要）：lceda-pro 的 DRC 命令接口尚未实机确认，本模块
不编造命令名。已实现：
- probe_lceda()：探测 lceda-pro 是否在 PATH，跑 --help 捕获摘要；
  找不到/超时/非零退出一律结构化返回不可用原因，不抛异常。
- normalize_official_findings(raw)：容忍多种官方结果形态
  （list / 含 findings|errors|results|violations 键的 dict /
  单条 dict），归一化为 Finding，rule_id 前缀 OFFICIAL-，
  source="official"；坐标/网络/元件字段有则带、无则不编造。
- check_official_drc(ir_or_path, raw=None)：raw 提供时归一化；
  未提供时无论探测结果如何都报 ⚪ 灰灯阻断绿灯——不可用说明
  原因，可用则说明 DRC 命令接口待 dot 实机验证后接通。
- dedupe_findings(findings)：按 类别+层+坐标量化 去重，
  同键保留官方 Finding。

等 dot 在装有嘉立创 EDA 桌面端的电脑上实机确认 DRC 命令与
结果格式后，再把真实调用接进 check_official_drc，届时灰灯
换成真实官方结果；在此之前绝不假装跑过官方 DRC。
"""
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


def _finding(level, rule_id, item, detail, advice="", reason=None,
             category=None, layer=None, net=None, component=None,
             x_mm=None, y_mm=None):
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
    return f


def _num(val):
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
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


def _coords(entry):
    x = _num(_first(entry, "x_mm", "x"))
    y = _num(_first(entry, "y_mm", "y"))
    if x is None or y is None:
        for key in ("position", "location", "coord", "point"):
            pos = entry.get(key)
            if isinstance(pos, dict):
                x = _num(_first(pos, "x_mm", "x"))
                y = _num(_first(pos, "y_mm", "y"))
            elif isinstance(pos, (list, tuple)) and len(pos) >= 2:
                x, y = _num(pos[0]), _num(pos[1])
            if x is not None and y is not None:
                break
    return x, y


def _normalize_entry(entry):
    if isinstance(entry, str):
        entry = {"message": entry}
    if not isinstance(entry, dict):
        return _finding("unknown", "OFFICIAL-UNKNOWN", "官方 DRC·未分类",
                        f"官方结果条目形态无法识别：{entry!r}",
                        "核对官方 DRC 结果格式后复检",
                        reason=REASON_UNRECOGNIZED, category="unknown")
    raw_category = _first(entry, "category", "type", "rule", "code",
                          "name", "kind")
    suffix, zh, advice, category = _categorize(raw_category)
    level_raw = _text(_first(entry, "severity", "level", "status"))
    level = _LEVEL_MAP.get(level_raw.lower(), "red") if level_raw else "red"
    message = _text(_first(entry, "message", "detail", "description",
                           "msg", "text"))
    net = _text(_first(entry, "net", "net_name", "network"))
    component = _text(_first(entry, "component", "designator", "ref",
                             "refdes", "object"))
    layer = _text(_first(entry, "layer", "layer_name"))
    x, y = _coords(entry)
    parts = [message or zh]
    if net:
        parts.append(f"网络 {net}")
    if component:
        parts.append(f"对象 {component}")
    if layer:
        parts.append(f"层 {layer}")
    if x is not None and y is not None:
        parts.append(f"坐标 ({x:g}, {y:g})mm")
    measured = _num(_first(entry, "measured_mm", "measured", "actual_mm"))
    required = _num(_first(entry, "required_mm", "required", "limit_mm"))
    if measured is not None:
        parts.append(f"实测 {measured:g}mm")
    if required is not None:
        parts.append(f"要求 {required:g}mm")
    return _finding(level, f"OFFICIAL-{suffix}", f"官方 DRC·{zh}",
                    "；".join(parts), advice, category=category,
                    layer=layer, net=net, component=component,
                    x_mm=x, y_mm=y)


def _extract_entries(raw):
    """从多种形态里抽条目列表；返回 (entries, 是否识别)。"""
    if isinstance(raw, list):
        return raw, True
    if isinstance(raw, dict):
        for key in _RESULT_KEYS:
            if isinstance(raw.get(key), list):
                return raw[key], True
        # 单条 dict（带类别/消息/严重度等任一特征键）
        if any(k in raw for k in ("category", "type", "rule", "code",
                                  "message", "severity", "level")):
            return [raw], True
    return [], False


def normalize_official_findings(raw) -> list[dict]:
    """官方 DRC 结果归一化为 Finding 列表。

    空结果（官方跑完无报错）返回一条绿灯；形态无法识别返回
    灰灯，绝不把「没看懂」当「没问题」。
    """
    entries, recognized = _extract_entries(raw)
    if not recognized:
        return [_finding("unknown", "OFFICIAL-UNKNOWN", "官方 DRC",
                         "官方 DRC 结果形态无法识别，未能归一化",
                         "核对官方结果格式（list 或含 findings/errors/"
                         "results 键的 dict）后复检",
                         reason=REASON_UNRECOGNIZED, category="unknown")]
    if not entries:
        return [_finding("green", "OFFICIAL-DRC", "官方 DRC",
                         "官方 DRC 无报错条目", category="drc")]
    out = [_normalize_entry(e) for e in entries[:10000]]
    if len(entries) > 10000:
        out.append(_finding(
            "unknown", "OFFICIAL-DRC-TRUNCATED", "官方 DRC",
            f"官方结果 {len(entries)} 条超过归一化上限，已截断，结论待确认",
            "分批导出官方结果后复检", reason=REASON_UNRECOGNIZED,
            category="drc"))
    return out


# ------------------------------------------------------------------- 入口
def check_official_drc(ir_or_path=None, raw=None, probe_result=None
                       ) -> list[dict]:
    """官方 DRC 聚合入口。

    raw 提供时直接归一化（演示/离线结果文件）；未提供时探测
    lceda-pro：不可用灰灯说明原因，可用也灰灯——DRC 命令接口
    未实机确认，不编造命令名，待 dot 实机验证后接通真实调用。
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
        f"（{probe.get('path')}），但 DRC 命令接口尚未实机确认，"
        "不编造命令名",
        "待 dot 在嘉立创 EDA 桌面端实机验证 DRC 命令与结果格式后接通",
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


def _dedupe_key(finding):
    category = _own_category(finding)
    layer = _text(finding.get("layer")) or ""
    x, y = _num(finding.get("x_mm")), _num(finding.get("y_mm"))
    if x is not None and y is not None:
        # 坐标量化到 0.01mm：同一位置的官方/自有报告视为同一问题
        return (category, layer, round(x * 100), round(y * 100))
    # 无坐标时用 网络+对象 区分，避免把不同位置的同类问题误合并
    return (category, layer, _text(finding.get("net")) or "",
            _text(finding.get("component")) or "",
            str(finding.get("rule_id", "")))


_SEVERITY_RANK = {"red": 3, "unknown": 2, "yellow": 1, "green": 0}


def dedupe_findings(findings) -> list[dict]:
    """按 类别+层+坐标量化 去重；同键保留更严重者（红>灰>黄），
    同级官方 Finding 优先（v0.9：官方黄灯不得覆盖自有红灯/灰灯
    把问题洗白）。保留首次出现的位置顺序。绿灯不参与去重。"""
    out = []
    index_by_key = {}
    for finding in findings or []:
        if not isinstance(finding, dict) or finding.get("level") == "green":
            out.append(finding)
            continue
        key = _dedupe_key(finding)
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
