#!/usr/bin/env python3
"""CouponGuard 工程离线解析器（纯标准库，零第三方依赖）。

两代格式并存：
- 旧 .eprj3 文件夹化工程（v0.3 原型）：根目录 <工程名>.eprj3 索引，
  sch/<原理图>/<图页>.esch2、pcb/<PCB名>.epcb2、panel/<面板名>.epan2；
  每行 {"type":...,"ticket":N,"id":...}||{内层字段}| 追加日志，
  同 id ticket 大者胜、空内层为删除。PCB 单位 mil。
  规范：https://prodocs.lceda.cn/en/format/index/
- dot 真机证据格式（嘉立创 EDA 专业版 V4.1.140，v0.11）：
  .eprj2 为 SQLite（本版不解析，明确灰灯说明）；解包 .epro 为 ZIP
  （含 project2.json、*.epru、*.epsb 二进制符号库——只读成员、
  不落盘、只解析 .epru 与 project2.json）；.epru 为 JSON Lines，
  首行 {"type":"DOCHEAD"}、次行 {"type":"CANVAS",...}，其后
  记录为数组、首字段类型字符串，如
  ["COMPONENT","e1",x,y,rotation,layer,0,null,0,0,0]、
  ["ATTR",id,parentId,key,value,...]，另有 PAD/LINE/ARC/POLY/
  TEXT/VIA/REGION/FILL/POUR/NET 等。图层 1=TopLayer、
  2=BottomLayer、3=TopSilkscreen、7=BoardOutline（旧候选）、
  11=MultiLayer；真实 .epro 板框 POLY 的 layer=11（v0.42
  dot 复跑），故 POLY layer 7/11 均作板框提取。
  单位已定版（dot 实测，2026-12-29）：PCB 数组记录坐标
  1 单位 = 1 mil = 0.0254mm（40x30mm 板 POLY 原始
  1575x1181、VIA 4119/2455.8/12 与 Gerber 钻孔坐标/孔径
  严格吻合）；旧 0.1 mil 表述已撤回。官方 DRC marker 的
  pos 单位独立，不套用此换算（见 drc_bridge.py）。

诚实边界：只提取能确定的字段。COMPONENT/ATTR 位置由证据确认；
PAD/LINE/VIA/POLY 真实数组布局已按 dot 证据定版（v0.45，
index 见各 _parse_* 的 real-epro 分支），旧候选布局保留兼容；
ARC/pins/VIA 层跨度等未定版部分不编造，布局不识别的记录
计数告警进灰灯。层数只给候选（实际用到的铜层代码），不冒充
确定值；阻焊色/表面处理是下单选项、不在工程文件里。
完整真实工程提取率仍待 dot 复跑验证。
"""
import io, json, math, re, stat, zipfile
from pathlib import Path, PurePosixPath

MIL_TO_MM = 0.0254
# v0.9 硬化上限：防大文件/超长行/海量文档吃内存。超限不崩溃，
# 截断并记 warning -> 上层灰灯（parse_warning_finding），不静默绿。
MAX_FILE_BYTES = 128 * 1024 * 1024
MAX_LINE_CHARS = 8 * 1024 * 1024
MAX_LINES_PER_DOC = 2_000_000
MAX_DOCS = 1000
MAX_PATH_POINTS = 200_000
DOC_SUFFIX_KIND = {".esch2": "sch", ".epcb2": "pcb", ".epan2": "panel"}
# dot 真机证据（V4.1.140）：.epru 数组记录 + .epro ZIP 包
EPRU_SUFFIX = ".epru"
ARCHIVE_SUFFIXES = {".epro", ".epro2"}
# 单位定版（dot 实测）：PCB 数组记录 1 单位 = 1 mil。
EPRU_UNIT_MM = 0.0254
EPRU_LAYER_NAMES = {1: "TopLayer", 2: "BottomLayer",
                    3: "TopSilkscreen", 7: "BoardOutline",
                    11: "MultiLayer",
                    # 12 为 dot v0.45 实测 NPTH 机械孔所在层码，
                    # 官方层名未核，不冒充官方命名。
                    12: "NPTHLayer(dot实测)"}
# 内层铜代码段与旧格式一致（15 起）；11 为 MultiLayer/板框
# POLY，不计铜层下界。隐藏但启用的内层仍计（见 LAYER 处理）。
EPRU_COPPER_LAYERS = {1, 2} | set(range(15, 47))
EPRU_BOARD_OUTLINE_LAYER = 7
EPRU_BOARD_OUTLINE_LAYERS = {7, 11}  # 真实 .epro POLY layer=11
# .epro ZIP 安全上限：成员数 / 单成员与总解压大小（只读不落盘）
MAX_ZIP_MEMBERS = 1000
MAX_ZIP_MEMBER_BYTES = 64 * 1024 * 1024
MAX_ZIP_TOTAL_BYTES = 128 * 1024 * 1024
MAX_EPRU_RECORD_FIELDS = 10000
# ELayerCode: 1=顶层铜，11=板框层，15 起为内层（官方格式文档 ELayerCode 页）。
# 底层铜的代码未在已查页面中确认，故铜层候选只统计能确认的 1 与内层段，
# 并在 unknowns 里说明，不拿它当确定层数。
COPPER_LAYER_CODES_KNOWN = {1, 2} | set(range(15, 47))  # 2=BottomLayer（dot 回归）
BOARD_OUTLINE_LAYER_ID = 11

_PITCH_VALUE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*mm", re.IGNORECASE)
# 数字封装常带 R/C 前缀（R0402），故只挡数字相邻；字母封装要求词界。
_PACKAGE_TOKEN_RE = re.compile(
    r"(?<![0-9])(01005|0201|0402|0603|0805|1206|1210)(?![0-9])"
    r"|(?<![0-9A-Za-z])(BGA|WLCSP|QFN|QFP|LGA|SOT-?\d+|SOIC|TSSOP|MSOP)(?![0-9A-Za-z])",
    re.IGNORECASE)


def _reject_constant(val):
    raise ValueError(f"非标准 JSON 常量 {val}")


def _loads(text):
    """严格 JSON：拒绝 NaN/Infinity 字面量（Python 默认接受，
    会让 NaN 球距之类脏数据混进 BoardIR）。深嵌套 RecursionError
    由调用方捕获降级坏行。"""
    return json.loads(text, parse_constant=_reject_constant)


def _warn(warnings, source, line, message):
    warnings.append({"source": str(source), "line": line, "message": message})


def parse_record_line(line, source="", line_no=0):
    """解析一行记录，返回 (record|None, warning|None)。

    record: {type, id, ticket, inner(dict|None), deleted, line_no}
    兼容：标准 head||body| 、空内层删除行、纯 JSON 行（无 || 时把
    type/id/ticket 当外层、其余字段当内层）。空行返回 (None, None)。
    坏行返回 (None, warning)，不抛异常。
    """
    s = line.strip()
    if not s:
        return None, None
    if "||" in s:
        head_s, body_s = s.split("||", 1)
        body_s = body_s.strip()
        if body_s.endswith("|"):
            body_s = body_s[:-1].strip()
        try:
            head = _loads(head_s)
        except (ValueError, TypeError, RecursionError):
            return None, {"source": str(source), "line": line_no,
                          "message": "外层 JSON 解析失败，已跳过该行"}
        if not isinstance(head, dict) or not isinstance(head.get("type"), str):
            return None, {"source": str(source), "line": line_no,
                          "message": "外层缺少 type 字段，已跳过该行"}
        if body_s == "":
            return ({"type": head["type"], "id": head.get("id"),
                     "ticket": head.get("ticket"), "inner": None,
                     "deleted": True, "line_no": line_no}, None)
        try:
            inner = _loads(body_s)
        except (ValueError, TypeError, RecursionError):
            return None, {"source": str(source), "line": line_no,
                          "message": "内层 JSON 解析失败，已跳过该行"}
        if not isinstance(inner, dict):
            return None, {"source": str(source), "line": line_no,
                          "message": "内层不是 JSON 对象，已跳过该行"}
        return ({"type": head["type"], "id": head.get("id"),
                 "ticket": head.get("ticket"), "inner": inner,
                 "deleted": False, "line_no": line_no}, None)
    # 纯 JSON 行（容错兼容，非官方格式）
    try:
        obj = _loads(s[:-1] if s.endswith("|") else s)
    except (ValueError, TypeError, RecursionError):
        return None, {"source": str(source), "line": line_no,
                      "message": "无法解析的记录行，已跳过"}
    if not isinstance(obj, dict) or not isinstance(obj.get("type"), str):
        return None, {"source": str(source), "line": line_no,
                      "message": "纯 JSON 行缺少 type 字段，已跳过"}
    inner = {k: v for k, v in obj.items() if k not in ("type", "id", "ticket")}
    return ({"type": obj["type"], "id": obj.get("id"),
             "ticket": obj.get("ticket"), "inner": inner,
             "deleted": False, "line_no": line_no}, None)


def _ticket_key(rec):
    t = rec.get("ticket")
    return t if isinstance(t, (int, float)) and not isinstance(t, bool) else -1


def resolve_records(records):
    """最终一致性归约：同 id 按 ticket 大者胜，删除行移除该 id。

    判优键是「文档 + 归一化 id」，type 不参与（官方规范）。DOCHEAD 等
    无 id 记录各自保留。ticket 相同官方按 DOCHEAD client 字典序判优，
    同一文件内 client 相同，这里退化为后写行胜。
    返回 (resolved_list, superseded_count, deleted_count)。
    """
    by_id, no_id = {}, []
    superseded = deleted = 0
    for rec in records:
        rid = rec.get("id")
        if rid is None:
            if not rec["deleted"]:
                no_id.append(rec)
            continue
        key = json.dumps(rid, ensure_ascii=False, sort_keys=True)
        cur = by_id.get(key)
        if cur is not None:
            superseded += 1
            if _ticket_key(rec) < _ticket_key(cur):
                continue
        by_id[key] = rec
    resolved = list(no_id)
    for rec in by_id.values():
        if rec["deleted"]:
            deleted += 1
        else:
            resolved.append(rec)
    resolved.sort(key=lambda r: r["line_no"])
    return resolved, superseded, deleted


def _is_regular_file(path) -> bool:
    """只认普通文件：FIFO/设备打开会阻塞（v0.18 安全二轮）。"""
    try:
        return stat.S_ISREG(Path(path).stat().st_mode)
    except OSError:
        return False


def parse_document(path, root=None):
    """解析单个 .esch2/.epcb2/.epan2 文档，返回文档 dict（含 _records）。

    v0.9：流式逐行读（不整文件进内存），文件字节/行数/单行长度
    超上限截断并记 warning + truncated=True；坏编码替换并警告；
    BOM 容忍（utf-8-sig）。截断/坏行最终经 parse_warning_finding
    变成灰灯，不静默绿。
    """
    path = Path(path)
    warnings = []
    records, bad = [], 0
    truncated = False
    total_chars = 0
    saw_replacement = False
    if path.exists() and not _is_regular_file(path):
        truncated = True
        _warn(warnings, path, 0,
              "文档不是普通文件（FIFO/设备等），已拒绝读取，结论待确认")
    try:
        if truncated:
            raise OSError("非普通文件，已跳过")
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            for i, line in enumerate(f, 1):
                total_chars += len(line)
                if i > MAX_LINES_PER_DOC or total_chars > MAX_FILE_BYTES:
                    truncated = True
                    _warn(warnings, path, i,
                          f"文档超过解析上限（{MAX_FILE_BYTES // 1024 // 1024}MB/"
                          f"{MAX_LINES_PER_DOC} 行），已截断，结论待确认")
                    break
                if len(line) > MAX_LINE_CHARS:
                    bad += 1
                    _warn(warnings, path, i,
                          f"单行超过 {MAX_LINE_CHARS // 1024 // 1024}MB 上限，已跳过该行")
                    continue
                if "�" in line:
                    saw_replacement = True
                rec, warn = parse_record_line(line, source=path, line_no=i)
                if warn:
                    bad += 1
                    warnings.append(warn)
                if rec:
                    records.append(rec)
    except OSError as e:
        truncated = True
        _warn(warnings, path, 0, f"文件读取失败：{e}")
    if saw_replacement:
        _warn(warnings, path, 0, "文件含无法按 UTF-8 解码的字节，已替换处理")
    resolved, superseded, deleted = resolve_records(records)

    def counts(recs):
        out = {}
        for r in recs:
            out[r["type"]] = out.get(r["type"], 0) + 1
        return dict(sorted(out.items()))

    doc_type = title = None
    for r in resolved:
        if r["type"] == "DOCHEAD" and r["inner"]:
            doc_type = r["inner"].get("docType") or doc_type
        if r["type"] == "META" and r["inner"]:
            title = r["inner"].get("title") or title
    rel = str(path.relative_to(root)) if root and path.is_relative_to(root) else str(path)
    return {
        "path": rel, "kind": DOC_SUFFIX_KIND.get(path.suffix.lower(), "other"),
        "name": path.stem, "doc_type": doc_type, "title": title,
        "record_counts": counts(records), "resolved_counts": counts(resolved),
        "bad_lines": bad, "deleted_records": deleted,
        "superseded_records": superseded, "truncated": truncated,
        "warnings": warnings,
        "_records": resolved,
    }


def _attr_map(doc):
    """ATTR 记录按 parentId 分组：{parentId: {key: value}}（同 key 后写胜）。"""
    out = {}
    for r in doc["_records"]:
        if r["type"] != "ATTR" or not r["inner"]:
            continue
        pid, key = r["inner"].get("parentId"), r["inner"].get("key")
        if pid is None or not isinstance(key, str):
            continue
        out.setdefault(str(pid), {})[key] = r["inner"].get("value")
    return out


def _first_attr(attrs, names):
    low = {k.lower(): v for k, v in attrs.items()}
    for n in names:
        if n.lower() in low and low[n.lower()] not in (None, ""):
            return low[n.lower()]
    return None


def _extract_components(doc):
    attrs_by_parent = _attr_map(doc)
    comps = []
    for r in doc["_records"]:
        if r["type"] != "COMPONENT":
            continue
        inner = r["inner"] or {}
        attrs = attrs_by_parent.get(str(r.get("id")), {})
        comps.append({
            "id": r.get("id"), "document": doc["path"], "doc_kind": doc["kind"],
            "designator": _first_attr(attrs, ["Designator"]),
            "footprint": _first_attr(attrs, ["FootprintName", "Footprint"]),
            "device_name": _first_attr(attrs, ["DeviceName", "Name"]),
            "value": _first_attr(attrs, ["Value"]),
            "part_id": inner.get("partId"),
            "position": ([inner.get("positionX"), inner.get("positionY")]
                         if "positionX" in inner or "positionY" in inner else None),
            "attributes": attrs,
        })
    return comps


def _path_points(path):
    """从 POLY path 提取坐标点 [(x,y),...]（mil），形状不认识返回 None。

    已知形状：扁平数组混命令字母 [x,y,'L',x,y,...]（官方 CLI 示例的
    createPolygon 入参形态）；也兼容 [[x,y],...] 与 [{'x':..,'y':..},...]。
    弧段控制点会被当普通点进包围盒——估算性质已在 unknowns 标注。
    """
    if not isinstance(path, list) or not path or len(path) > MAX_PATH_POINTS:
        return None
    pts = []
    if all(isinstance(p, (list, tuple)) for p in path):
        for p in path:
            if len(p) >= 2 and all(isinstance(v, (int, float))
                                   and not isinstance(v, bool)
                                   and math.isfinite(v) for v in p[:2]):
                pts.append((float(p[0]), float(p[1])))
        return pts or None
    if all(isinstance(p, dict) for p in path):
        for p in path:
            x, y = p.get("x"), p.get("y")
            if isinstance(x, (int, float)) and isinstance(y, (int, float)) \
                    and not isinstance(x, bool) and not isinstance(y, bool) \
                    and math.isfinite(x) and math.isfinite(y):
                pts.append((float(x), float(y)))
        return pts or None
    nums = [float(v) for v in path
            if isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v)]
    if len(nums) < 4 or len(nums) % 2:
        return None
    return list(zip(nums[0::2], nums[1::2]))


def _extract_outline(docs, warnings):
    for doc in docs:
        if doc["kind"] != "pcb":
            continue
        for r in doc["_records"]:
            if r["type"] != "POLY" or not r["inner"]:
                continue
            if r["inner"].get("polyType") != "BOARD_OUTLINE" \
                    and r["inner"].get("layerId") != BOARD_OUTLINE_LAYER_ID:
                continue
            pts = _path_points(r["inner"].get("path"))
            if not pts:
                _warn(warnings, doc["path"], r["line_no"],
                      "找到板框 POLY 但 path 形状无法识别，板框尺寸待确认")
                return None
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            w_mil, h_mil = max(xs) - min(xs), max(ys) - min(ys)
            return {"width_mm": round(w_mil * MIL_TO_MM, 3),
                    "height_mm": round(h_mil * MIL_TO_MM, 3),
                    "width_mil": w_mil, "height_mil": h_mil,
                    "source_document": doc["path"],
                    "method": "BOARD_OUTLINE POLY 中心线包围盒（mil→mm），未扣线宽"}
    return None


def _layer_candidates(docs):
    phys_copper, used_codes = 0, set()
    for doc in docs:
        if doc["kind"] != "pcb":
            continue
        for r in doc["_records"]:
            inner = r["inner"] or {}
            disabled = any(inner.get(k) is False
                           for k in ("use", "used", "enabled"))
            if r["type"] == "LAYER_PHYS" \
                    and str(inner.get("material", "")).upper() == "COPPER" \
                    and not disabled:
                # v0.39 dot 回归：禁用模板层 use:false 不计入层数
                phys_copper += 1
            lid = inner.get("layerId")
            # v0.42 dot 复跑：LAYER 模板 use:false 同样不计入
            # used_codes（v0.39 只过滤了 LAYER_PHYS）；隐藏但
            # 启用的内层（visible/show:false、use 未禁用）仍算，
            # 故只看 use/used/enabled，不看可见性字段。
            if r["type"] in ("LAYER", "LAYER_PHYS") and disabled:
                continue
            if isinstance(lid, int) and not isinstance(lid, bool) \
                    and lid in COPPER_LAYER_CODES_KNOWN:
                used_codes.add(lid)
    return {"layer_phys_copper_count": phys_copper or None,
            "copper_layer_codes_used": sorted(used_codes) or None}


# ------------------------------------------------------- .epru 数组记录
# dot 真机证据（V4.1.140）：.epru 为 JSON Lines，首行 DOCHEAD、
# 次行 CANVAS，其后数组记录首字段为类型字符串。COMPONENT 与
# ATTR 的字段位置已确认；PAD/LINE/VIA/POLY 真实布局 v0.45
# 按 dot 证据定版，旧候选布局保留兼容；识别不了计数告警
# （灰灯），不编造字段含义。

def _is_num(val):
    return isinstance(val, (int, float)) and not isinstance(val, bool) \
        and math.isfinite(val)


def _epru_mm(val):
    """工程单位 -> mm。dot 实测定版：1 单位 = 1 mil = 0.0254mm。"""
    return round(float(val) * EPRU_UNIT_MM, 6) if _is_num(val) else None


def _layer_code(val):
    if _is_num(val) and float(val) == int(val) and 0 < int(val) <= 100:
        return int(val)
    return None


def _layer_name(code):
    return EPRU_LAYER_NAMES.get(code) if code is not None else None


# 已知图层代码（铜/丝印/板框/多层/内层段）。孔径 12 mil
# 之类数值不在其中，避免把 VIA 孔径误认图层（v0.42）。
_KNOWN_LAYER_CODES = {1, 2, 3, 7, 11} | set(range(15, 47))


def _known_layer_code(val):
    code = _layer_code(val)
    return code if code in _KNOWN_LAYER_CODES else None


# dot v0.45 实测：真实电源网络名可数字开头（5V/3V3/5V_CORE），
# 但纯数字（引脚号等）不是网络名，_net_candidate 另行拒绝。
_NET_NAME_RE = re.compile(r"^[+A-Za-z0-9_][A-Za-z0-9_+\-/]{0,63}$")
_HEX_ID_RE = re.compile(r"^[0-9a-fA-F]{16,}$")
_NON_NET_STRINGS = set(EPRU_LAYER_NAMES.values()) | {
    "COMPONENT", "ATTR", "PAD", "LINE", "ARC", "POLY", "TEXT",
    "VIA", "REGION", "FILL", "POUR", "NET", "DOCHEAD", "CANVAS"}


def _net_candidate(val):
    if not isinstance(val, str):
        return None
    s = val.strip()
    if not s or s in _NON_NET_STRINGS or _HEX_ID_RE.match(s) \
            or not _NET_NAME_RE.match(s) \
            or not any(c.isalpha() or c == "+" for c in s):
        return None
    return s


def _dict_tail(fields):
    for f in fields[1:]:
        if isinstance(f, dict):
            return f
    return {}


def parse_epru_lines(lines, source="", name="", kind_hint=None):
    """解析 .epru JSON Lines（可迭代行），返回文档 dict。

    坏行计数告警不崩溃；DOCHEAD/CANVAS 为 dict 行，其余应为
    数组记录。kind 按记录类型推断（PAD/VIA/POUR 等 -> pcb，
    PIN/WIRE 等 -> sch），kind_hint（文件名/成员路径）优先参考。
    """
    warnings, records, bad = [], [], 0
    truncated = False
    total_chars = 0
    doc_type = title = None
    canvas = None
    saw_replacement = False
    for i, line in enumerate(lines, 1):
        if not isinstance(line, str):
            line = str(line)
        total_chars += len(line)
        if i > MAX_LINES_PER_DOC or total_chars > MAX_FILE_BYTES:
            truncated = True
            _warn(warnings, source, i,
                  f"文档超过解析上限（{MAX_FILE_BYTES // 1024 // 1024}MB/"
                  f"{MAX_LINES_PER_DOC} 行），已截断，结论待确认")
            break
        s = line.strip().lstrip("﻿")
        if not s:
            continue
        if len(line) > MAX_LINE_CHARS:
            bad += 1
            _warn(warnings, source, i,
                  f"单行超过 {MAX_LINE_CHARS // 1024 // 1024}MB 上限，已跳过该行")
            continue
        if "�" in line:
            saw_replacement = True
        try:
            obj = _loads(s)
        except (ValueError, TypeError, RecursionError):
            bad += 1
            _warn(warnings, source, i, "JSON 解析失败，已跳过该行")
            continue
        if isinstance(obj, dict) and isinstance(obj.get("type"), str):
            rtype = obj["type"].upper()
            records.append({"type": rtype, "fields": [rtype],
                            "dict": obj, "line_no": i})
            if rtype in ("DOCHEAD", "DOCTYPE"):
                # v0.42：DOCTYPE 是对象归属的第一依据，键名
                # 大小写/下划线形态都认，不靠文件名猜。
                for key in ("docType", "doc_type", "doctype",
                            "DOCTYPE", "documentType", "kind",
                            "value", "name"):
                    if isinstance(obj.get(key), str) and obj[key]:
                        doc_type = obj[key]
                        break
                title = obj.get("title") or title
            elif rtype == "CANVAS":
                canvas = {k: v for k, v in obj.items()
                          if k != "type" and isinstance(
                              v, (str, int, float, bool)) or v is None}
            continue
        if isinstance(obj, list) and obj and isinstance(obj[0], str):
            if len(obj) > MAX_EPRU_RECORD_FIELDS:
                bad += 1
                _warn(warnings, source, i,
                      f"数组记录字段超过 {MAX_EPRU_RECORD_FIELDS} 上限，"
                      "已跳过该行")
                continue
            records.append({"type": obj[0].upper(), "fields": obj,
                            "dict": None, "line_no": i})
            if obj[0].upper() == "DOCTYPE":
                for val in obj[1:]:
                    if isinstance(val, str) and val:
                        doc_type = val
                        break
                    if isinstance(val, dict):
                        for key in ("docType", "doctype", "DOCTYPE",
                                    "kind", "value", "name"):
                            if isinstance(val.get(key), str) \
                                    and val[key]:
                                doc_type = val[key]
                                break
            continue
        bad += 1
        _warn(warnings, source, i,
              "记录既非 DOCHEAD/CANVAS dict 行也非数组记录，已跳过")
    if saw_replacement:
        _warn(warnings, source, 0, "文件含无法按 UTF-8 解码的字节，已替换处理")

    def counts(recs):
        out = {}
        for r in recs:
            out[r["type"]] = out.get(r["type"], 0) + 1
        return dict(sorted(out.items()))

    types = {r["type"] for r in records}
    hint = str(kind_hint or source).lower()
    # v0.42 dot 复跑：对象归属按 DOCTYPE/实际 PCB 文件拆分。
    # DOCTYPE 明确时优先于记录类型与文件名——BLOB/符号/封装
    # 文档即使含 PAD 也不冒充 PCB 板，PCB 文档即使文件名是
    # UUID、无 PAD 也认 PCB。无 DOCTYPE 才退回记录类型推断。
    dtype = re.sub(r"[^A-Z0-9]", "", str(doc_type or "").upper())
    if dtype:
        if "PCB" in dtype:
            kind = "pcb"
        elif "SCH" in dtype:
            kind = "sch"
        elif "PANEL" in dtype:
            kind = "panel"
        elif any(k in dtype for k in
                 ("BLOB", "SYMBOL", "FOOTPRINT", "LIBRARY", "LIB")):
            kind = "blob"
        else:
            kind = "epru"
    elif types & {"PAD", "VIA", "POUR", "REGION", "FILL",
                  "LINE", "POLY"} or "pcb" in hint:
        kind = "pcb"
    elif types & {"PIN", "WIRE", "NETLABEL", "PORT"} \
            or "sch" in hint or "schematic" in hint:
        kind = "sch"
    else:
        kind = "epru"
    # 同 type+id 重复出现时提取按后写胜（快照/日志形态未确认，
    # 计数如实报告，不静默丢弃）
    seen, superseded = set(), 0
    for r in records:
        rid = r["fields"][1] if len(r["fields"]) > 1 else None
        if r["type"] == "PAD_NET" and len(r["fields"]) > 2:
            # PAD_NET: ["PAD_NET", component_id, pin_number, net, ...]
            # (dot v0.45 定版)；fields[1] 是元件 id 而非记录 id，
            # 按 type+id 去重会把同元件多引脚压成一条。
            key = ("PAD_NET", str(rid), str(r["fields"][2]),
                   str(r["fields"][4]) if len(r["fields"]) > 4 else "")
            if key in seen:
                superseded += 1
            seen.add(key)
        elif isinstance(rid, (str, int)) and r["type"] not in (
                "DOCHEAD", "CANVAS"):
            key = (r["type"], str(rid))
            if key in seen:
                superseded += 1
            seen.add(key)
    return {
        "path": str(source), "kind": kind, "name": name or Path(
            str(source)).stem, "doc_type": doc_type, "title": title,
        "format": "epru-array", "canvas": canvas,
        "record_counts": counts(records),
        "resolved_counts": counts(records),
        "bad_lines": bad, "deleted_records": 0,
        "superseded_records": superseded, "truncated": truncated,
        "warnings": warnings, "_records": [], "_array_records": records,
    }


def parse_epru_bytes(data, source="", name="", kind_hint=None):
    if len(data) > MAX_FILE_BYTES:
        doc = parse_epru_lines([], source=source, name=name,
                               kind_hint=kind_hint)
        doc["truncated"] = True
        _warn(doc["warnings"], source, 0,
              f".epru 超过 {MAX_FILE_BYTES // 1024 // 1024}MB 上限，"
              "已拒绝解析，结论待确认")
        return doc
    text = data.decode("utf-8-sig", errors="replace")
    return parse_epru_lines(text.splitlines(), source=source, name=name,
                            kind_hint=kind_hint)


def parse_epru_file(path, root=None):
    path = Path(path)
    rel = str(path.relative_to(root)) if root and path.is_relative_to(root) \
        else str(path)
    warnings = []
    try:
        if path.exists() and not _is_regular_file(path):
            doc = parse_epru_lines([], source=rel, name=path.stem)
            doc["truncated"] = True
            _warn(doc["warnings"], rel, 0,
                  ".epru 不是普通文件（FIFO/设备等），已拒绝读取，"
                  "结论待确认")
            return doc
        if path.stat().st_size > MAX_FILE_BYTES:
            doc = parse_epru_lines([], source=rel, name=path.stem)
            doc["truncated"] = True
            _warn(doc["warnings"], rel, 0,
                  f".epru 超过 {MAX_FILE_BYTES // 1024 // 1024}MB 上限，"
                  "已拒绝解析，结论待确认")
            return doc
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            return parse_epru_lines(f, source=rel, name=path.stem,
                                    kind_hint=str(path))
    except OSError as e:
        doc = parse_epru_lines([], source=rel, name=path.stem)
        doc["truncated"] = True
        _warn(doc["warnings"], rel, 0, f"文件读取失败：{e}")
        return doc


def _split_epru_sections(lines):
    """按 DOCHEAD 把一个成员/文件拆成多份文档段。

    v0.42 dot 复跑：真实 .epro 里 BLOB 与 PCB 对象可能同处
    一个成员，整段当一份文档会把 PAD 等对象误归 BLOB。
    每遇新的 DOCHEAD 起新段，各段独立按 DOCTYPE 分类；
    无 DOCHEAD 时整份一段，行为与旧版一致。
    """
    sections, current = [], []
    for line in lines:
        is_head = False
        text = line.strip().lstrip("﻿") if isinstance(line, str) \
            else ""
        if text.startswith("{"):
            try:
                obj = _loads(text)
                is_head = isinstance(obj, dict) and str(
                    obj.get("type", "")).upper() == "DOCHEAD"
            except (ValueError, TypeError, RecursionError):
                is_head = False
        if is_head and any(str(x).strip() for x in current):
            sections.append(current)
            current = []
        current.append(line)
    if current or not sections:
        sections.append(current)
    return sections


def parse_epru_bytes_multi(data, source="", name="", kind_hint=None):
    """parse_epru_bytes 的多文档版：按 DOCHEAD 拆段逐段解析。"""
    if len(data) > MAX_FILE_BYTES:
        return [parse_epru_bytes(data, source=source, name=name,
                                 kind_hint=kind_hint)]
    text = data.decode("utf-8-sig", errors="replace")
    sections = _split_epru_sections(text.splitlines())
    if len(sections) == 1:
        return [parse_epru_lines(sections[0], source=source,
                                 name=name, kind_hint=kind_hint)]
    return [parse_epru_lines(
        sec, source=f"{source}#doc{i + 1}", name=name,
        kind_hint=kind_hint) for i, sec in enumerate(sections)]


def parse_epru_file_multi(path, root=None):
    """单个 .epru 文件的多文档版（按 DOCHEAD 拆段）。"""
    path = Path(path)
    rel = str(path.relative_to(root)) if root \
        and path.is_relative_to(root) else str(path)
    try:
        if path.exists() and _is_regular_file(path) \
                and path.stat().st_size <= MAX_FILE_BYTES:
            return parse_epru_bytes_multi(
                path.read_bytes(), source=rel, name=path.stem,
                kind_hint=str(path))
    except OSError:
        pass
    return [parse_epru_file(path, root=root)]


def _epru_resolved(doc):
    """同 type+id 后写胜后的数组记录（DOCHEAD/CANVAS 全保留）。"""
    by_key, order = {}, []
    for r in doc.get("_array_records") or []:
        rid = r["fields"][1] if len(r["fields"]) > 1 else None
        if r["type"] == "PAD_NET" and len(r["fields"]) > 2:
            # fields[1] 是元件 id、fields[2] 是引脚号（dot v0.45
            # 定版）；按 type+id 去重会把同元件多引脚压成一条。
            key = ("PAD_NET", str(rid), str(r["fields"][2]),
                   str(r["fields"][4]) if len(r["fields"]) > 4 else "")
            if key not in by_key:
                order.append(key)
            by_key[key] = r
        elif isinstance(rid, (str, int)) and r["type"] not in (
                "DOCHEAD", "CANVAS"):
            key = (r["type"], str(rid))
            if key not in by_key:
                order.append(key)
            by_key[key] = r
        else:
            key = ("__line__", r["line_no"])
            order.append(key)
            by_key[key] = r
    return [by_key[k] for k in order]


def _epru_attr_map(doc):
    """ATTR 数组记录，两种布局（同文档关联，不跨文档猜 id）：

    旧候选：["ATTR", id, parentId, key, value, ...]
    真实 PCB（dot v0.47 实测，201/201 端点与官方网表零差异）：
    ["ATTR", id, 0, parentId, 4, x, y, key, value, ...]
    即下标 3=parent、7=key、8=value。真实形态以 f[2]/f[4]
    为数字、f[5]/f[6] 为坐标数字、f[7] 为字符串 key 识别，
    优先于旧候选，避免把 parent 当 key。
    """
    out = {}
    for r in _epru_resolved(doc):
        f = r["fields"]
        if r["type"] != "ATTR" or len(f) < 5:
            continue
        if len(f) >= 9 and _is_num(f[2]) and _is_num(f[4]) \
                and _is_num(f[5]) and _is_num(f[6]) \
                and isinstance(f[7], str):
            pid, key, value = f[3], f[7], f[8]
        else:
            pid, key, value = f[2], f[3], f[4]
        if pid is None or not isinstance(key, str):
            continue
        out.setdefault(str(pid), {})[key] = value
    return out


def _epru_components(doc):
    """COMPONENT：["COMPONENT", id, x, y, rotation, layer, ...]。"""
    attrs_by_parent = _epru_attr_map(doc)
    comps = []
    for r in _epru_resolved(doc):
        if r["type"] != "COMPONENT":
            continue
        f = r["fields"]
        cid = f[1] if len(f) > 1 else None
        attrs = attrs_by_parent.get(str(cid), {})
        x = f[2] if len(f) > 2 and _is_num(f[2]) else None
        y = f[3] if len(f) > 3 and _is_num(f[3]) else None
        layer = _layer_code(f[5]) if len(f) > 5 else None
        comps.append({
            "id": cid, "document": doc["path"], "doc_kind": doc["kind"],
            "designator": _first_attr(attrs, ["Designator"]),
            "footprint": _first_attr(attrs, ["Footprint", "FootprintName"]),
            "device_name": _first_attr(
                attrs, ["DeviceName", "Name", "Manufacturer Part"]),
            "value": _first_attr(attrs, ["Value"]),
            "supplier_part": _first_attr(attrs, ["Supplier Part"]),
            "manufacturer_part": _first_attr(attrs, ["Manufacturer Part"]),
            "part_id": None,
            "position": ([_epru_mm(x), _epru_mm(y)]
                         if x is not None and y is not None else None),
            "position_units": [x, y] if x is not None else None,
            "rotation": f[4] if len(f) > 4 and _is_num(f[4]) else None,
            "layer_code": layer, "layer": _layer_name(layer),
            "attributes": attrs,
        })
    return comps


def _candidate_net(fields, known_nets=()):
    tail = _dict_tail(fields)
    for key in ("net", "netName", "net_name", "network"):
        cand = _net_candidate(tail.get(key))
        if cand:
            return cand
    strings = [f for f in fields[2:] if isinstance(f, str)]
    for s in strings:
        if s.strip() in known_nets:
            return s.strip()
    for s in strings:
        cand = _net_candidate(s)
        if cand:
            return cand
    return None


def _net_record_name(fields):
    tail = _dict_tail(fields)
    for key in ("name", "net", "netName", "net_name"):
        cand = _net_candidate(tail.get(key))
        if cand:
            return cand
    # 候选布局：["NET", id, name, ...] 或 ["NET", name, ...]
    if len(fields) >= 3:
        return _net_candidate(fields[2]) or _net_candidate(fields[1])
    if len(fields) == 2:
        return _net_candidate(fields[1])
    return None


def _parse_line_record(fields, known_nets=()):
    """LINE 候选布局解析；识别不了返回 None（计数告警，不编造）。

    A: ["LINE", id, net, layer, width, x1, y1, x2, y2, ...]
    B: ["LINE", id, x1, y1, x2, y2, width, layer, net?, ...]
    C: ["LINE", id, layer, net, width, x1, y1, x2, y2, ...]
    D: dict 尾巴含 net/layer/width/start/end 等显式键。
    坐标/线宽按 EPRU_UNIT_MM 换算（1 单位=1 mil，dot 实测定版）。
    """
    tail = _dict_tail(fields)
    if tail:
        def pt(*keys):
            for k in keys:
                v = tail.get(k)
                if isinstance(v, (list, tuple)) and len(v) >= 2 \
                        and _is_num(v[0]) and _is_num(v[1]):
                    return float(v[0]), float(v[1])
                if isinstance(v, dict) and _is_num(v.get("x")) \
                        and _is_num(v.get("y")):
                    return float(v["x"]), float(v["y"])
            return None
        p1 = pt("start", "p1", "from")
        p2 = pt("end", "p2", "to")
        if p1 is None and _is_num(tail.get("x1")) and _is_num(tail.get("y1")):
            p1 = float(tail["x1"]), float(tail["y1"])
        if p2 is None and _is_num(tail.get("x2")) and _is_num(tail.get("y2")):
            p2 = float(tail["x2"]), float(tail["y2"])
        if p1 and p2:
            layer = _layer_code(tail.get("layer", tail.get("layerId")))
            width = tail.get("width")
            return {"net": _candidate_net(fields, known_nets),
                    "layer_code": layer, "layer": _layer_name(layer),
                    "width_mm": _epru_mm(width) if _is_num(width)
                    and width > 0 else None,
                    "width_units": width if _is_num(width) else None,
                    "points": [[_epru_mm(p1[0]), _epru_mm(p1[1])],
                               [_epru_mm(p2[0]), _epru_mm(p2[1])]],
                    "points_units": [list(p1), list(p2)],
                    "layout": "dict-tail"}
        return None
    f = fields
    def nums(idxs):
        return all(len(f) > i and _is_num(f[i]) for i in idxs)
    # R（dot 真实 .epro 定版，v0.45）：
    # ["LINE", id, 0, net, layer, x1, y1, x2, y2, width, ...]
    if len(f) >= 10 and _is_num(f[2]) \
            and (isinstance(f[3], str) or f[3] is None) \
            and _known_layer_code(f[4]) is not None \
            and nums((5, 6, 7, 8, 9)):
        layer, width = _known_layer_code(f[4]), f[9]
        # 位置定版：index3 即网络名（含括号等字符也照实保留）
        net = f[3].strip() if isinstance(f[3], str) \
            and f[3].strip() else None
        return {"net": net,
                "layer_code": layer, "layer": _layer_name(layer),
                "width_mm": _epru_mm(width) if width > 0 else None,
                "width_units": width,
                "points": [[_epru_mm(f[5]), _epru_mm(f[6])],
                           [_epru_mm(f[7]), _epru_mm(f[8])]],
                "points_units": [[f[5], f[6]], [f[7], f[8]]],
                "layout": "real-epro"}
    # A / C：net 与 layer 在前两槽（顺序互换）
    if len(f) >= 9 and nums((4, 5, 6, 7, 8)):
        if (isinstance(f[2], str) or f[2] is None) \
                and _layer_code(f[3]) is not None:
            net, layer, layout = _net_candidate(f[2]), _layer_code(f[3]), "A"
        elif _layer_code(f[2]) is not None \
                and (isinstance(f[3], str) or f[3] is None):
            layer, net, layout = _layer_code(f[2]), _net_candidate(f[3]), "C"
        else:
            net = layer = layout = None
        if layout:
            width = f[4]
            return {"net": net or _candidate_net(f, known_nets),
                    "layer_code": layer, "layer": _layer_name(layer),
                    "width_mm": _epru_mm(width) if width > 0 else None,
                    "width_units": width,
                    "points": [[_epru_mm(f[5]), _epru_mm(f[6])],
                               [_epru_mm(f[7]), _epru_mm(f[8])]],
                    "points_units": [[f[5], f[6]], [f[7], f[8]]],
                    "layout": layout}
    # E：父对象/网络在前，坐标随后，线宽/层在后
    # [LINE, id, parentOrNet, x1, y1, x2, y2, width, layer, ...]
    if len(f) >= 9 and (isinstance(f[2], str) or f[2] is None) \
            and nums((3, 4, 5, 6, 7)) \
            and _known_layer_code(f[8]) is not None:
        width = f[7]
        layer = _known_layer_code(f[8])
        return {"net": _candidate_net(f, known_nets),
                "layer_code": layer, "layer": _layer_name(layer),
                "width_mm": _epru_mm(width) if width > 0 else None,
                "width_units": width,
                "points": [[_epru_mm(f[3]), _epru_mm(f[4])],
                           [_epru_mm(f[5]), _epru_mm(f[6])]],
                "points_units": [[f[3], f[4]], [f[5], f[6]]],
                "layout": "E"}
    # B：坐标在前
    if len(f) >= 8 and nums((2, 3, 4, 5, 6)) \
            and _layer_code(f[7]) is not None:
        width = f[6]
        return {"net": _candidate_net(f, known_nets),
                "layer_code": _layer_code(f[7]),
                "layer": _layer_name(_layer_code(f[7])),
                "width_mm": _epru_mm(width) if width > 0 else None,
                "width_units": width,
                "points": [[_epru_mm(f[2]), _epru_mm(f[3])],
                           [_epru_mm(f[4]), _epru_mm(f[5])]],
                "points_units": [[f[2], f[3]], [f[4], f[5]]],
                "layout": "B"}
    return None


def _parse_point_record(fields, known_nets=()):
    """PAD/VIA 候选布局 -> {net, x_mm, y_mm, layer_code, ...} 或 None。

    A: [type, id, net, x, y, layer, ...]
    B: [type, id, x, y, layer, net?, ...]
    C: [type, id, layer, net, x, y, ...]
    D: dict 尾巴显式键。E: 父对象+网络+坐标+层；
    G/H: 坐标后跟孔径（非已知图层代码，如 VIA 孔径 12 mil）。
    """
    tail = _dict_tail(fields)
    if tail:
        x, y = tail.get("x"), tail.get("y")
        if _is_num(x) and _is_num(y):
            layer = _layer_code(tail.get("layer", tail.get("layerId")))
            out = {"net": _candidate_net(fields, known_nets),
                   "x_mm": _epru_mm(x), "y_mm": _epru_mm(y),
                   "x_units": x, "y_units": y,
                   "layer_code": layer, "layer": _layer_name(layer),
                   "layout": "dict-tail"}
            for src, dst in (("holeDiameter", "hole_diameter_mm"),
                             ("drill", "hole_diameter_mm"),
                             ("padDiameter", "pad_diameter_mm")):
                if _is_num(tail.get(src)) and tail[src] > 0:
                    out[dst] = _epru_mm(tail[src])
            return out
        return None
    f = fields
    def nums(idxs):
        return all(len(f) > i and _is_num(f[i]) for i in idxs)
    diameter = None
    rtype = str(f[0]).upper() if f else ""
    # R（dot 真实 .epro 定版，v0.45）：
    # PAD ["PAD", id, 0, net, layer, number, x, y, angle,
    #      shape, ["ELLIPSE", w, h], ...]
    # VIA ["VIA", id, 0, net, "", x, y, hole_d, via_d, ...]
    # （VIA 层跨度未定版，layer_code 如实 None，不冒充多层）
    if rtype == "PAD" and len(f) >= 8 and _is_num(f[2]) \
            and (isinstance(f[3], str) or f[3] is None) \
            and (_known_layer_code(f[4]) is not None or f[4] == 12) \
            and (isinstance(f[5], (str, int, float))
                 and not isinstance(f[5], bool)) \
            and nums((6, 7)):
        layer = _known_layer_code(f[4]) or 12
        out = {"net": f[3].strip() if isinstance(f[3], str)
               and f[3].strip() else None,
               "x_mm": _epru_mm(f[6]), "y_mm": _epru_mm(f[7]),
               "x_units": f[6], "y_units": f[7],
               "layer_code": layer, "layer": _layer_name(layer),
               "number": str(f[5]), "layout": "real-epro"}
        if len(f) > 8 and _is_num(f[8]):
            out["angle"] = f[8]
        ell = f[10] if len(f) > 10 else None
        if isinstance(ell, list) and len(ell) >= 3 \
                and str(ell[0]).upper() == "ELLIPSE" \
                and _is_num(ell[1]) and _is_num(ell[2]) \
                and ell[1] > 0 and ell[2] > 0:
            out["pad_width_mm"] = _epru_mm(ell[1])
            out["pad_height_mm"] = _epru_mm(ell[2])
            if ell[1] == ell[2]:
                out["pad_diameter_mm"] = _epru_mm(ell[1])
        if layer == 12:
            # dot v0.47 复验：layer12 只证明非镀铜孔候选，不证明
            # 安装用途。普通 CUTOUT/槽型未知/带 net 的矛盾行曾被
            # 一律标 mounting_hole。现单列 NPTH：空 net + 明确
            # ROUND/SLOT 孔型才认 npth/plated=false；安装孔须
            # 编号明确为 MH*（MH1 原文与 Gerber NPTH 对照一致），
            # 其余用途如实 unknown，不冒充定位孔。空 net 合法，
            # 不算未提取。
            hole = f[9] if len(f) > 9 else None
            hole_type = str(hole[0]).upper() if isinstance(
                hole, list) and hole else None
            is_npth = not out["net"] and hole_type in ("ROUND", "SLOT")
            out["npth"] = bool(is_npth)
            out["plated"] = False if is_npth else None
            out["hole_type"] = hole_type
            number = str(f[5]).strip().upper()
            out["mounting_hole"] = bool(
                is_npth and re.fullmatch(r"MH\d+", number))
            out["hole_purpose"] = (
                "mounting" if out["mounting_hole"] else "unknown")
            if hole_type == "ROUND" and isinstance(hole, list) \
                    and len(hole) >= 3 and _is_num(hole[1]) \
                    and hole[1] > 0:
                out["hole_diameter_mm"] = _epru_mm(hole[1])
        return out
    if rtype == "VIA" and len(f) >= 9 and _is_num(f[2]) \
            and (isinstance(f[3], str) or f[3] is None) \
            and (isinstance(f[4], str) or f[4] is None) \
            and nums((5, 6, 7, 8)) and f[7] > 0 and f[8] > 0:
        return {"net": f[3].strip() if isinstance(f[3], str)
                and f[3].strip() else None,
                "x_mm": _epru_mm(f[5]), "y_mm": _epru_mm(f[6]),
                "x_units": f[5], "y_units": f[6],
                "layer_code": None, "layer": None,
                "hole_diameter_mm": _epru_mm(f[7]),
                "diameter_mm": _epru_mm(f[7]),
                "diameter_units": f[7],
                "pad_diameter_mm": _epru_mm(f[8]),
                "layout": "real-epro"}
    # E：父对象 + 网络 + 坐标 + 层
    # [type, id, parentId, net, x, y, layer, ...]
    if len(f) >= 7 and (isinstance(f[2], str) or f[2] is None) \
            and (isinstance(f[3], str) or f[3] is None) \
            and nums((4, 5)) and _known_layer_code(f[6]) is not None:
        net, x, y, layer, layout = (_net_candidate(f[3]), f[4], f[5],
                                    _known_layer_code(f[6]), "E")
    elif len(f) >= 6 and (isinstance(f[2], str) or f[2] is None) \
            and nums((3, 4)) and _known_layer_code(f[5]) is not None:
        net, x, y, layer, layout = (_net_candidate(f[2]), f[3], f[4],
                                    _known_layer_code(f[5]), "A")
    elif len(f) >= 6 and (isinstance(f[2], str) or f[2] is None) \
            and nums((3, 4, 5)) and f[5] > 0:
        # H：网络 + 坐标 + 孔径/焊盘径（非已知图层代码）
        net, x, y, diameter, layout = (_net_candidate(f[2]), f[3],
                                       f[4], f[5], "H")
        layer = next((c for c in (_known_layer_code(v)
                                  for v in f[6:]) if c), None)
    elif len(f) >= 5 and nums((2, 3)) \
            and _known_layer_code(f[4]) is not None:
        x, y, layer, layout = f[2], f[3], _known_layer_code(f[4]), "B"
        net = _candidate_net(f, known_nets)
    elif len(f) >= 5 and nums((2, 3, 4)) and f[4] > 0:
        # G：坐标 + 孔径（如 VIA 4119/2455.8/12，12 mil 孔径
        # 与 Gerber T01C0.30480 吻合，dot 实测），层在后续字段
        x, y, diameter, layout = f[2], f[3], f[4], "G"
        net = _candidate_net(f, known_nets)
        layer = next((c for c in (_known_layer_code(v)
                                  for v in f[5:]) if c), None)
    elif len(f) >= 6 and _known_layer_code(f[2]) is not None \
            and (isinstance(f[3], str) or f[3] is None) and nums((4, 5)):
        layer, net, x, y, layout = (_known_layer_code(f[2]),
                                    _net_candidate(f[3]), f[4], f[5], "C")
    else:
        return None
    out = {"net": net, "x_mm": _epru_mm(x), "y_mm": _epru_mm(y),
           "x_units": x, "y_units": y, "layer_code": layer,
           "layer": _layer_name(layer), "layout": layout}
    if diameter is not None:
        out["diameter_mm"] = _epru_mm(diameter)
        out["diameter_units"] = diameter
        if str(f[0]).upper() == "VIA":
            out["hole_diameter_mm"] = _epru_mm(diameter)
    return out


def _poly_points_units(fields):
    """POLY 坐标点（工程单位）：嵌套点列或扁平数字序列尽量提取。

    真实 .epro（dot 定版，v0.45）：["POLY", id, 0, "", layer,
    line_width, path, ...]，path 为命令式序列，如
    [0, 0, "L", 0, 1181, 1575, 1181, 1575, 0, 0, 0]。
    只解析 M/L 直线命令；含弧线等未定版命令时返回空
    （上层计数告警灰灯，不拿控制点冒充板框包围盒）。
    """
    f = fields
    if len(f) > 6 and _is_num(f[2]) \
            and (isinstance(f[3], str) or f[3] is None) \
            and _known_layer_code(f[4]) is not None \
            and isinstance(f[6], list):
        cmds = [t for t in f[6] if isinstance(t, str)]
        if all(c.strip().upper() in ("M", "L") for c in cmds):
            nums = [float(t) for t in f[6] if _is_num(t)]
            if len(nums) >= 4 and len(nums) % 2 == 0:
                return list(zip(nums[0::2], nums[1::2]))
        return []
    pts = []
    for f in fields[2:]:
        if isinstance(f, list):
            if len(f) >= 2 and _is_num(f[0]) and _is_num(f[1]) \
                    and not isinstance(f[0], list):
                pts.append((float(f[0]), float(f[1])))
            else:
                for p in f:
                    if isinstance(p, (list, tuple)) and len(p) >= 2 \
                            and _is_num(p[0]) and _is_num(p[1]):
                        pts.append((float(p[0]), float(p[1])))
                    elif isinstance(p, dict) and _is_num(p.get("x")) \
                            and _is_num(p.get("y")):
                        pts.append((float(p["x"]), float(p["y"])))
            if pts:
                return pts
    nums = [float(f) for f in fields[2:] if _is_num(f)]
    # 扁平序列前缀可能是 layer（7/11）与线宽，先剔除，
    # 剩余须为偶数个坐标值。
    if nums and int(nums[0]) in EPRU_BOARD_OUTLINE_LAYERS \
            and float(nums[0]).is_integer():
        nums = nums[1:]
        if len(nums) % 2 == 1 and nums:
            nums = nums[1:]  # 线宽
    elif nums and _layer_code(nums[0]) is not None \
            and len(nums) % 2 == 1:
        nums = nums[1:]
    if len(nums) >= 4 and len(nums) % 2 == 0:
        return list(zip(nums[0::2], nums[1::2]))
    return pts


def _layer_record_code(fields):
    """LAYER/LAYER_PHYS 数组记录的层代码与禁用标记。

    只认显式形态：dict 尾巴的 layerId/layer + use/used/enabled，
    或字段中第一个已知铜层代码。禁用只看 use/used/enabled
    为 False；visible/show 为 False 是隐藏，启用内层仍算。
    返回 (code|None, disabled)。
    """
    tail = _dict_tail(fields)
    disabled = any(tail.get(k) is False
                   for k in ("use", "used", "enabled"))
    code = _layer_code(tail.get("layerId", tail.get("layer")))
    if code is None:
        for val in fields[2:]:
            code = _layer_code(val)
            if code is not None and code in COPPER_LAYER_CODES_KNOWN:
                break
            code = None
    return code, disabled


def _extract_epru_bundle(docs, warnings):
    """从 .epru 文档提取 components/nets/traces/pads/vias/板框/层。

    v0.42 对象归属：PAD/LINE/VIA/POLY 板框/LAYER 只从实际
    PCB 文档（DOCTYPE 判定）提取，BLOB/符号/封装文档里的
    同名对象不冒充板上对象；未提取警告按所属文档分别报，
    不再误指第一份文档。板框按单份 PCB 文档计算，不把两块
    板的轮廓点合并成一个包围盒。
    """
    epru_docs = [d for d in docs if d.get("format") == "epru-array"]
    bundle = {"components": [], "nets": [], "traces": [], "pads": [],
              "vias": [], "pins": [], "mounting_holes": [],
              "npth_holes": [],
              "outline": None, "layer_codes_used": set(),
              "copper_layer_codes_used": set(), "unextracted": {},
              "unextracted_by_document": {}, "extraction": {},
              "has_pcb_doc": False, "pad_via_records": 0}
    if not epru_docs:
        return bundle

    def note_extraction(rtype, extracted):
        # v0.46 提取率：只统计目标记录（COMPONENT/NET/LINE/
        # PAD/VIA/板框 POLY/LAYER），DOCHEAD/CANVAS/ATTR/TEXT
        # 等辅助记录不进分母，避免稀释或虚高。
        entry = bundle["extraction"].setdefault(
            rtype, {"extracted": 0, "total": 0})
        entry["total"] += 1
        if extracted:
            entry["extracted"] += 1

    def note_unextracted(doc, rtype):
        bundle["unextracted"][rtype] = \
            bundle["unextracted"].get(rtype, 0) + 1
        per_doc = bundle["unextracted_by_document"].setdefault(
            doc["path"], {})
        per_doc[rtype] = per_doc.get(rtype, 0) + 1

    # 第一遍：NET 记录定已知网络名，供 PAD/LINE 候选匹配。
    # BLOB 文档的网络不进板级 nets。
    known_nets = set()
    net_map = {}
    def note_net(name, source, doc_path):
        if not name:
            return
        entry = net_map.setdefault(name, {
            "name": name, "sources": set(), "documents": set(),
            "pad_count": 0, "trace_count": 0, "pin_count": 0})
        entry["sources"].add(source)
        entry["documents"].add(doc_path)
    for doc in epru_docs:
        if doc["kind"] == "blob":
            continue
        for r in _epru_resolved(doc):
            if r["type"] == "NET":
                name = _net_record_name(r["fields"])
                note_extraction("NET", bool(name))
                if name:
                    known_nets.add(name)
                    note_net(name, "NET", doc["path"])
                else:
                    note_unextracted(doc, "NET")
    outlines = []  # [(doc_path, pts)]，逐 PCB 文档，不跨板合并
    for doc in epru_docs:
        is_pcb = doc["kind"] == "pcb"
        if is_pcb:
            bundle["has_pcb_doc"] = True
        if doc["kind"] != "blob":
            comps = _epru_components(doc)
            bundle["components"].extend(comps)
            comp_total = sum(1 for r in _epru_resolved(doc)
                             if r["type"] == "COMPONENT")
            if comp_total:
                entry = bundle["extraction"].setdefault(
                    "COMPONENT", {"extracted": 0, "total": 0})
                entry["total"] += comp_total
                entry["extracted"] += len(comps)
        if not is_pcb:
            continue
        outline_pts = []
        for r in _epru_resolved(doc):
            f = r["fields"]
            rid = f[1] if len(f) > 1 else None
            if r["type"] == "COMPONENT":
                layer = _layer_code(f[5]) if len(f) > 5 else None
                if layer is not None:
                    bundle["layer_codes_used"].add(layer)
            elif r["type"] in ("LAYER", "LAYER_PHYS"):
                code, disabled = _layer_record_code(f)
                note_extraction(r["type"], code is not None)
                # 禁用模板层不计；隐藏但启用（visible:false）
                # 的内层仍计入层数下界。
                if code is not None and not disabled:
                    bundle["layer_codes_used"].add(code)
            elif r["type"] == "LINE":
                parsed = _parse_line_record(f, known_nets)
                note_extraction("LINE", parsed is not None)
                if parsed is None:
                    note_unextracted(doc, "LINE")
                    continue
                if parsed["layer_code"] is not None:
                    bundle["layer_codes_used"].add(parsed["layer_code"])
                if parsed["layer_code"] == EPRU_BOARD_OUTLINE_LAYER:
                    outline_pts.extend(
                        tuple(p) for p in parsed["points_units"])
                    continue
                trace = {"id": rid, "document": doc["path"], **parsed}
                bundle["traces"].append(trace)
                if parsed["net"]:
                    note_net(parsed["net"], "LINE", doc["path"])
                    net_map[parsed["net"]]["trace_count"] += 1
            elif r["type"] == "POLY":
                layer = None
                # 真实 .epro：layer 在 index4（dot 定版，v0.45），
                # 旧候选布局在 index2/3；真实形态优先。
                if len(f) > 6 and _is_num(f[2]) \
                        and (isinstance(f[3], str) or f[3] is None) \
                        and isinstance(f[6], list):
                    layer = _known_layer_code(f[4])
                if layer is None:
                    for cand in f[2:4]:
                        layer = _layer_code(cand)
                        if layer is not None:
                            break
                tail = _dict_tail(f)
                if layer is None:
                    layer = _layer_code(tail.get("layer",
                                                 tail.get("layerId")))
                if layer is not None:
                    bundle["layer_codes_used"].add(layer)
                # 真实 .epro 板框 POLY layer=11；旧候选 layer=7
                # 保留兼容。只认 POLY，不把 VIA 的 MultiLayer
                # 11 误当板框。
                if layer in EPRU_BOARD_OUTLINE_LAYERS:
                    pts = _poly_points_units(f)
                    note_extraction("POLY", bool(pts))
                    if pts:
                        outline_pts.extend(pts)
                    else:
                        note_unextracted(doc, "POLY")
                elif layer is None:
                    # 图层都识别不了：无法判定是否为板框，
                    # 计入分母未提取，不虚高提取率。已识别的
                    # 非板框 POLY（铺铜等）非本版目标，不计。
                    note_extraction("POLY", False)
            elif r["type"] == "ARC":
                # ARC 布局未定版、本版不提取：按 0/n 进分母
                # 并记未提取，不静默漏计（v0.48）。
                note_extraction("ARC", False)
                note_unextracted(doc, "ARC")
            elif r["type"] in ("PAD", "VIA"):
                bundle["pad_via_records"] += 1
                parsed = _parse_point_record(f, known_nets)
                note_extraction(r["type"], parsed is not None)
                if parsed is None:
                    note_unextracted(doc, r["type"])
                    continue
                if parsed["layer_code"] is not None:
                    bundle["layer_codes_used"].add(parsed["layer_code"])
                entry = {"id": rid, "document": doc["path"], **parsed}
                bundle["pads" if r["type"] == "PAD" else "vias"].append(
                    entry)
                if parsed.get("mounting_hole"):
                    bundle["mounting_holes"].append(entry)
                if parsed.get("npth"):
                    bundle["npth_holes"].append(entry)
                if parsed["net"]:
                    note_net(parsed["net"], r["type"], doc["path"])
                    if r["type"] == "PAD":
                        net_map[parsed["net"]]["pad_count"] += 1
        # PAD_NET 引脚-网络映射（dot v0.45 定版 index1=元件 id、
        # index2=引脚号、index3=网络名；index4/5 含义未验证不猜）。
        # 只从 PCB 文档提取，避免与原理图同名记录重复计数。
        if is_pcb:
            designators = {
                str(c["id"]): c.get("designator")
                for c in bundle["components"]
                if c["document"] == doc["path"] and c.get("id") is not None}
            for r in _epru_resolved(doc):
                if r["type"] != "PAD_NET":
                    continue
                f = r["fields"]
                ok = len(f) >= 4 and f[1] is not None \
                    and isinstance(f[2], (str, int, float)) \
                    and not isinstance(f[2], bool) \
                    and (isinstance(f[3], str) or f[3] is None)
                note_extraction("PAD_NET", bool(ok))
                if not ok:
                    note_unextracted(doc, "PAD_NET")
                    continue
                net = f[3].strip() if isinstance(f[3], str) \
                    and f[3].strip() else None
                bundle["pins"].append({
                    "component_id": f[1],
                    "designator": designators.get(str(f[1])),
                    "pin": str(f[2]), "net": net,
                    "pad_id": f[4] if len(f) > 4 else None,
                    "document": doc["path"], "layout": "real-epro"})
                if net:
                    note_net(net, "PAD_NET", doc["path"])
                    net_map[net]["pin_count"] += 1
        if outline_pts:
            outlines.append((doc["path"], outline_pts))
    bundle["copper_layer_codes_used"] = {
        c for c in bundle["layer_codes_used"] if c in EPRU_COPPER_LAYERS}
    for outline_source, outline_pts in outlines:
        xs = [p[0] for p in outline_pts]
        ys = [p[1] for p in outline_pts]
        w_units, h_units = max(xs) - min(xs), max(ys) - min(ys)
        if w_units > 0 and h_units > 0:
            bundle["outline"] = {
                "width_mm": round(w_units * EPRU_UNIT_MM, 3),
                "height_mm": round(h_units * EPRU_UNIT_MM, 3),
                "width_units": w_units, "height_units": h_units,
                "source_document": outline_source,
                "method": "BoardOutline POLY(layer 11，兼容 7)/"
                          "LINE(layer 7) 包围盒，坐标 1 单位="
                          "1 mil=0.0254mm（dot 实测定版）"}
            break
    bundle["nets"] = [
        {**e, "sources": sorted(e["sources"]),
         "documents": sorted(e["documents"])}
        for e in sorted(net_map.values(), key=lambda e: e["name"])]
    for doc_path, per_doc in sorted(
            bundle["unextracted_by_document"].items()):
        for rtype, count in sorted(per_doc.items()):
            _warn(warnings, doc_path, 0,
                  f"{count} 条 {rtype} 数组记录字段布局未识别，未提取，"
                  "相关结论待确认（待 dot 复跑给字段布局）")
    return bundle


# ------------------------------------------------------------- .epro ZIP
def _zip_member_safe(name):
    """ZIP 成员名安全校验：拒绝绝对路径/盘符/.. 穿越/空名/NUL。"""
    if not name or "\x00" in name:
        return None
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        return None
    parts = PurePosixPath(normalized).parts
    if not parts or any(p in ("..", "") for p in parts):
        return None
    return normalized


def parse_epro_archive(path):
    """安全读取 .epro/.epro2 ZIP 工程包（只读成员，绝不落盘）。

    只解析 *.epru 与 project2.json；*.epsb 等二进制成员只计数。
    返回 (project_name, docs, warnings, index_files, project_meta,
    archive_info)。成员名穿越/超限/加密一律跳过并警告（灰灯）。
    """
    path = Path(path)
    warnings, docs, index_files = [], [], []
    project_meta = {}
    archive_info = {"members": 0, "parsed_members": [],
                    "skipped_members": 0, "member_extensions": {}}
    if path.exists() and not _is_regular_file(path):
        _warn(warnings, path, 0,
              ".epro 工程包不是普通文件（FIFO/设备等），已拒绝读取")
        return path.stem, docs, warnings, index_files, project_meta, \
            archive_info
    try:
        zf = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as e:
        _warn(warnings, path, 0, f".epro 工程包无法打开：{e}")
        return path.stem, docs, warnings, index_files, project_meta, \
            archive_info
    with zf:
        infos = zf.infolist()
        archive_info["members"] = len(infos)
        if len(infos) > MAX_ZIP_MEMBERS:
            _warn(warnings, path, 0,
                  f"工程包成员 {len(infos)} 个超过 {MAX_ZIP_MEMBERS} "
                  "上限，已截断，结论待确认")
            infos = infos[:MAX_ZIP_MEMBERS]
        total_uncompressed = sum(max(i.file_size, 0) for i in infos)
        archive_info["total_uncompressed_bytes"] = total_uncompressed
        if total_uncompressed > MAX_ZIP_TOTAL_BYTES:
            _warn(warnings, path, 0,
                  f"工程包解压总大小 {total_uncompressed} 字节超过 "
                  f"{MAX_ZIP_TOTAL_BYTES // 1024 // 1024}MB 上限，"
                  "已拒绝解析，结论待确认")
            return path.stem, docs, warnings, index_files, \
                project_meta, archive_info
        seen_names = {}
        for info in infos:
            ext = PurePosixPath(info.filename).suffix.lower() or "(无扩展名)"
            archive_info["member_extensions"][ext] = \
                archive_info["member_extensions"].get(ext, 0) + 1
            if info.is_dir():
                continue
            safe = _zip_member_safe(info.filename)
            if safe is None:
                archive_info["skipped_members"] += 1
                _warn(warnings, path, 0,
                      f"成员名不安全（疑似路径穿越），已拒绝："
                      f"{info.filename[:200]!r}")
                continue
            base = PurePosixPath(safe).name.lower()
            if base.endswith(".epsb"):
                archive_info["skipped_members"] += 1
                continue
            if info.flag_bits & 0x1:
                archive_info["skipped_members"] += 1
                _warn(warnings, path, 0,
                      f"成员已加密，无法解析，已跳过：{safe}")
                continue
            if info.file_size > MAX_ZIP_MEMBER_BYTES:
                archive_info["skipped_members"] += 1
                _warn(warnings, path, 0,
                      f"成员 {safe} 解压大小超过 "
                      f"{MAX_ZIP_MEMBER_BYTES // 1024 // 1024}MB 上限，"
                      "已跳过，结论待确认")
                continue
            try:
                with zf.open(info) as fh:
                    data = fh.read(MAX_ZIP_MEMBER_BYTES + 1)
            except (OSError, RuntimeError, zipfile.BadZipFile) as e:
                archive_info["skipped_members"] += 1
                _warn(warnings, path, 0, f"成员 {safe} 读取失败：{e}")
                continue
            if len(data) > MAX_ZIP_MEMBER_BYTES:
                archive_info["skipped_members"] += 1
                _warn(warnings, path, 0,
                      f"成员 {safe} 实际解压超过上限，已跳过，结论待确认")
                continue
            # v0.39 dot 回归：真实 .epro 成员可能无 .epru 后缀
            # （UUID 命名），按内容嗅探 DOCHEAD/数组记录再解析，
            # 不再只认扩展名导致 0 文档。
            if not base.endswith(EPRU_SUFFIX) and base != "project2.json":
                head = data[:4096].decode("utf-8-sig", "ignore").lstrip()
                first = head.splitlines()[0].strip() if head else ""
                sniff = False
                try:
                    obj = _loads(first)
                    sniff = (isinstance(obj, dict)
                             and obj.get("type") in ("DOCHEAD", "CANVAS")) \
                        or (isinstance(obj, list) and obj
                            and isinstance(obj[0], str))
                except (ValueError, TypeError, RecursionError):
                    sniff = False
                if not sniff:
                    archive_info["skipped_members"] += 1
                    continue
            archive_info["parsed_members"].append(safe)
            if base == "project2.json":
                index_files.append(safe)
                try:
                    meta = _loads(data.decode("utf-8-sig"))
                except (ValueError, TypeError, RecursionError,
                        UnicodeDecodeError):
                    _warn(warnings, safe, 0,
                          "project2.json 解析失败，工程元数据待确认")
                    continue
                if isinstance(meta, dict):
                    for key in ("name", "title", "projectName",
                                "project_name", "version"):
                        if isinstance(meta.get(key), (str, int, float)):
                            project_meta[key] = meta[key]
                continue
            seen_names[safe] = seen_names.get(safe, 0) + 1
            display = safe if seen_names[safe] == 1 \
                else f"{safe}#{seen_names[safe]}"
            if seen_names[safe] > 1:
                _warn(warnings, path, 0,
                      f"成员名重复：{safe}（第 {seen_names[safe]} 份）")
            docs.extend(parse_epru_bytes_multi(
                data, source=display,
                name=PurePosixPath(safe).stem, kind_hint=safe))
        if not docs:
            _warn(warnings, path, 0,
                  "工程包内没找到可解析的 .epru 文档，"
                  "无法提取板级参数，结论待确认")
    name = str(project_meta.get("name") or project_meta.get("title")
               or project_meta.get("projectName")
               or project_meta.get("project_name") or path.stem)
    return name, docs, warnings, index_files, project_meta, archive_info


def discover_documents(path):
    """定位工程文档。返回 (project_name, root, index_files, doc_paths, warnings)。

    v0.9 路径穿越防护：目录输入时，解析后落在工程根目录之外的
    文档（符号链接指向外部）一律跳过并警告——工程包不该读到
    包外文件。用户显式指定的单个文档文件除外（那是他点名的）。
    文档数超上限截断并警告。v0.11 目录内 .epru 一并发现。
    """
    path = Path(path)
    warnings = []
    if path.is_file() and (path.suffix.lower() in DOC_SUFFIX_KIND
                           or path.suffix.lower() == EPRU_SUFFIX):
        return path.stem, path.parent, [], [path], warnings
    root = path.parent if path.is_file() else path
    root_resolved = root.resolve() if root.exists() else root
    index = sorted(root.glob("*.eprj3")) if root.is_dir() else []
    if path.is_file() and path.suffix.lower() == ".eprj3":
        name = path.stem
    else:
        name = index[0].stem if index else root.name
    docs = []
    if root.is_dir():
        for suffix in list(DOC_SUFFIX_KIND) + [EPRU_SUFFIX]:
            docs.extend(sorted(root.rglob(f"*{suffix}")))
    docs = sorted(set(docs))
    contained = []
    for doc in docs:
        try:
            resolved = doc.resolve()
        except OSError:
            resolved = doc
        if resolved.is_relative_to(root_resolved) \
                and not _is_regular_file(doc):
            _warn(warnings, doc, 0,
                  "文档不是普通文件（FIFO/设备等），已跳过（防阻塞）")
        elif resolved.is_relative_to(root_resolved):
            contained.append(doc)
        else:
            _warn(warnings, doc, 0,
                  "文档符号链接指向工程目录之外，已跳过（防路径穿越）")
    docs = contained
    if len(docs) > MAX_DOCS:
        _warn(warnings, root, 0,
              f"工程文档超过 {MAX_DOCS} 个上限，已截断，结论待确认")
        docs = docs[:MAX_DOCS]
    if not docs:
        archives = []
        if root.is_dir():
            for suffix in ARCHIVE_SUFFIXES:
                archives.extend(sorted(root.glob(f"*{suffix}")))
        if archives:
            _warn(warnings, root, 0,
                  "工程目录下只有 .epro 工程包，请直接以工程包文件"
                  "为输入（目录模式不自动展开压缩包）")
        else:
            _warn(warnings, root, 0,
                  "工程目录下没找到 .esch2/.epcb2/.epan2/.epru 文档，"
                  "无法提取板级参数")
    if root.is_dir() and not index and not any(
            d.suffix.lower() == EPRU_SUFFIX for d in docs):
        _warn(warnings, root, 0, "根目录没有 .eprj3 索引文件，按散文档目录处理")
    return name, root, [str(p.relative_to(root)) for p in index], docs, warnings


def _extraction_stats(by_type):
    """汇总提取率：已提取/目标记录总数，分母 0 时 rate=None。

    分母只含目标记录（COMPONENT/NET/LINE/PAD/VIA/ARC/
    PAD_NET/板框 POLY/LAYER/LAYER_PHYS），辅助记录不进
    分母；尚未提取的目标类型按 0/n 计入分母（v0.48，
    dot v0.46 复验：native NET/LINE/PAD/VIA 曾漏计分母
    虚高到 99.5%）。口径随 stats 一并输出；这是记录计数
    口径，不等于字段完整性，更不等于 DRC/ERC 通过或
    免费资格。
    """
    extracted = sum(e["extracted"] for e in by_type.values())
    total = sum(e["total"] for e in by_type.values())
    return {
        "extraction_rate": round(extracted / total, 6) if total else None,
        "extraction_extracted_records": extracted,
        "extraction_total_records": total,
        "extraction_by_type": {
            rtype: {"extracted": e["extracted"], "total": e["total"],
                    "rate": round(e["extracted"] / e["total"], 6)
                    if e["total"] else None}
            for rtype, e in sorted(by_type.items())},
        "extraction_denominator":
            "目标记录（COMPONENT/NET/LINE/PAD/VIA/ARC/PAD_NET/"
            "板框POLY/LAYER/LAYER_PHYS；PAD_NET 只计 PCB 文档，"
            "未提取类型按 0/n 计），不含 DOCHEAD/CANVAS/ATTR/"
            "TEXT 等辅助记录；记录计数口径，不等于字段完整性/"
            "DRC/ERC/免费资格",
    }


def _legacy_extraction(docs):
    """旧日志格式文档的目标记录提取计数（口径同 .epru）。"""
    by_type = {}

    def note(rtype, extracted):
        entry = by_type.setdefault(rtype, {"extracted": 0, "total": 0})
        entry["total"] += 1
        if extracted:
            entry["extracted"] += 1

    for doc in docs:
        for r in doc.get("_records") or []:
            inner = r.get("inner") or {}
            if r["type"] == "COMPONENT":
                note("COMPONENT", True)
            elif doc["kind"] == "pcb" \
                    and r["type"] in ("LAYER", "LAYER_PHYS"):
                note(r["type"], isinstance(inner.get("layerId"), int)
                     and not isinstance(inner.get("layerId"), bool))
            elif doc["kind"] == "pcb" and r["type"] == "POLY" \
                    and (inner.get("polyType") == "BOARD_OUTLINE"
                         or inner.get("layerId")
                         == BOARD_OUTLINE_LAYER_ID):
                note("POLY", bool(_path_points(inner.get("path"))))
            elif doc["kind"] == "pcb" and r["type"] in (
                    "NET", "LINE", "PAD", "VIA", "ARC", "PAD_NET"):
                # v0.48：native 旧日志格式的几何/网络/引脚记录
                # 本版未提取进 IR，必须按 0/n 进分母（dot
                # v0.46 复验：漏计曾把官方 X86 虚高到 99.5%，
                # 合成对照 1/1 应为 1/5）。不提取 ≠ 不存在。
                note(r["type"], False)
    return by_type


def parse_project(path):
    """解析工程并返回 BoardIR dict。

    输入形态：.eprj3 工程目录 / .eprj3 索引 / 单个
    .esch2/.epcb2/.epan2（旧日志格式）；单个 .epru 或
    .epro/.epro2 ZIP 工程包（dot 真机证据格式，v0.11）；
    .eprj2（SQLite）明确不解析并警告灰灯，不假装读懂。
    """
    path = Path(path)
    suffix = path.suffix.lower()
    project_meta, archive_info = {}, None
    source_kind = "directory" if path.is_dir() else "file"
    if path.is_file() and suffix in ARCHIVE_SUFFIXES:
        name, docs, warnings, index_files, project_meta, archive_info = \
            parse_epro_archive(path)
        root = path.parent
        source_kind = "epro-archive"
    elif path.is_file() and suffix == ".eprj2":
        name, root, index_files, docs = path.stem, path.parent, [], []
        warnings = []
        _warn(warnings, path, 0,
              ".eprj2 为 SQLite 工程库，本版不解析；请在嘉立创 EDA "
              "桌面端导出 .epro 工程包或 .eprj3 工程后复检，"
              "结论待确认")
        source_kind = "eprj2-sqlite-unsupported"
    else:
        name, root, index_files, doc_paths, warnings = \
            discover_documents(path)
        docs = []
        for p in doc_paths:
            if p.suffix.lower() == EPRU_SUFFIX:
                docs.extend(parse_epru_file_multi(p, root=root))
            else:
                docs.append(parse_document(p, root=root))
        if path.is_file() and suffix == EPRU_SUFFIX:
            source_kind = "epru-file"
    for d in docs:
        warnings.extend(d["warnings"])
    legacy_docs = [d for d in docs if d.get("format") != "epru-array"]
    epru_docs = [d for d in docs if d.get("format") == "epru-array"]
    bundle = _extract_epru_bundle(docs, warnings)
    components = [c for d in legacy_docs for c in _extract_components(d)]
    components.extend(bundle["components"])
    outline = _extract_outline(legacy_docs, warnings) or bundle["outline"]
    layers_cand = _layer_candidates(legacy_docs)
    if epru_docs:
        layers_cand["epru_layer_codes_used"] = \
            sorted(bundle["layer_codes_used"]) or None
        layers_cand["epru_copper_layer_codes_used"] = \
            sorted(bundle["copper_layer_codes_used"]) or None
        layers_cand["copper_layer_count_lower_bound"] = \
            len(bundle["copper_layer_codes_used"]) or None

    unknowns = []
    if not outline:
        unknowns.append({"field": "board_size",
                         "reason": "未找到可识别的板框（BOARD_OUTLINE POLY "
                                   "或 BoardOutline POLY layer 11/7）"})
    else:
        unknowns.append({"field": "board_size_precision",
                         "reason": "板框为包围盒估算，未扣线宽，临界尺寸需复核"})
    unknowns.append({"field": "layers",
                     "reason": "层数只有候选值（LAYER_PHYS 铜层数/实际用到的"
                               "铜层代码），模板预定义层与平面层都可能让"
                               "计数失真，未当确定值"})
    unknowns.append({"field": "solder_mask",
                     "reason": "阻焊颜色是下单选项，不在工程文件里"})
    unknowns.append({"field": "surface_finish",
                     "reason": "表面处理是下单选项，不在工程文件里"})
    if epru_docs:
        # 坐标单位已定版 1 mil（dot 实测），不再报单位待确认；
        # 字段布局完整性仍如实灰灯。
        unknowns.append({
            "field": "epru_field_layout",
            "reason": "PAD/LINE/VIA/POLY/PAD_NET 真实数组布局已按 "
                      "dot 证据定版提取（v0.45/v0.47），但 ARC/VIA "
                      "层跨度等未定版，pins 完整性未确认"})
    bad_total = sum(d["bad_lines"] for d in docs)
    if bad_total or any(d.get("truncated") for d in docs) or warnings:
        unknowns.append({"field": "parse_completeness",
                         "reason": f"解析有 {bad_total} 行坏行/"
                                   f"{len(warnings)} 条警告，提取可能不完整"})
    unknowns.append({"field": "via_in_pad",
                     "reason": "盘中孔由 via_in_pad.py 按 pads/vias 坐标+半径几何判定；半径/字段布局未定版时灰灯"})

    ir = {
        "schema": "couponguard.board_ir/0.3-prototype",
        "project": {"name": name, "root": str(root),
                    "index_files": index_files,
                    "source_kind": source_kind,
                    "metadata": project_meta or None,
                    "archive": archive_info},
        "documents": [{k: v for k, v in d.items()
                       if k not in ("_records", "_array_records",
                                    "warnings")} for d in docs],
        "components": components,
        "board": {
            "width_mm": outline["width_mm"] if outline else None,
            "height_mm": outline["height_mm"] if outline else None,
            "outline": outline,
            "layers": None, "layers_candidate": layers_cand,
            "solder_mask": None, "surface_finish": None, "via_in_pad": None,
        },
        "unknowns": unknowns,
        "warnings": warnings,
        "stats": {
            "documents": len(docs), "components": len(components),
            "bad_lines": sum(d["bad_lines"] for d in docs),
            "truncated_documents": sum(1 for d in docs if d.get("truncated")),
            "records_resolved": sum(sum(d["resolved_counts"].values())
                                    for d in docs),
            "epru_documents": len(epru_docs),
            "nets": len(bundle["nets"]),
            "traces": len(bundle["traces"]),
            "pads": len(bundle["pads"]), "vias": len(bundle["vias"]),
            "pins": len(bundle["pins"]),
            "mounting_holes": len(bundle["mounting_holes"]),
            "npth_holes": len(bundle["npth_holes"]),
            "unextracted_records": bundle["unextracted"],
            "unextracted_by_document":
                bundle.get("unextracted_by_document", {}),
        },
    }
    _by_type = {k: dict(v)
                for k, v in bundle.get("extraction", {}).items()}
    for rtype, entry in _legacy_extraction(legacy_docs).items():
        merged = _by_type.setdefault(
            rtype, {"extracted": 0, "total": 0})
        merged["extracted"] += entry["extracted"]
        merged["total"] += entry["total"]
    ir["stats"].update(_extraction_stats(_by_type))
    # v0.49（dot v0.48 复验）：unextracted_records 与
    # extraction_by_type 同口径——全部格式目标记录的
    # total-extracted。native 旧日志格式曾大量 0/n 但摘要
    # 为 {}，{} 不得被读成零未提取。
    ir["stats"]["unextracted_records"] = {
        rtype: e["total"] - e["extracted"]
        for rtype, e in sorted(_by_type.items())
        if e["total"] > e["extracted"]}
    ir["stats"]["unextracted_records_scope"] = \
        "全部格式目标记录 total-extracted（与 extraction_by_type 同口径）"
    if epru_docs:
        # 只在真实提取过 .epru 时才带 nets/traces/pads/vias 键：
        # 旧工程缺键保持灰灯语义，空列表不得冒充「查过没问题」。
        # pads/vias 记录存在却一条没提取出来时不带键（灰灯），
        # 避免 stub/DFM 把空锚点当全悬空或不适用。
        ir["nets"] = bundle["nets"]
        ir["nets_complete"] = False
        ir["pins_complete"] = False
        if bundle["has_pcb_doc"]:
            ir["pins"] = bundle["pins"]
            ir["mounting_holes"] = bundle["mounting_holes"]
            ir["npth_holes"] = bundle["npth_holes"]
            ir["traces"] = bundle["traces"]
            ir["traces_complete"] = not any(
                bundle["unextracted"].get(t) for t in ("LINE", "ARC"))
            if bundle["pads"] or not bundle["pad_via_records"]:
                ir["pads"] = bundle["pads"]
            if bundle["vias"] or not bundle["pad_via_records"]:
                ir["vias"] = bundle["vias"]
            ir["geometry_complete"] = not any(
                bundle["unextracted"].get(t) for t in ("PAD", "VIA"))
        ir["extraction_completeness"] = {
            "nets": False, "pins": False,
            "traces": ir.get("traces_complete"),
            "geometry": ir.get("geometry_complete"),
            "unextracted": ir["stats"]["unextracted_records"],
        }
    return ir


def _pitch_from_attrs(attrs, keywords):
    for key, val in attrs.items():
        if any(k in key.lower() for k in keywords):
            if isinstance(val, (int, float)) and not isinstance(val, bool) \
                    and math.isfinite(val) and val > 0:
                return float(val)
            m = _PITCH_VALUE_RE.search(str(val or ""))
            if m:
                return float(m.group(1))
    return None


def board_to_check_input(ir):
    """把 BoardIR 转成 couponguard.check() 的输入 dict。

    元件按位号去重（原理图与 PCB 各一份时优先 PCB 那份）；封装从
    Footprint 属性里认已知封装 token；球距/引脚间距只认属性里显式
    写明的 pitch 值，不从封装名猜。拿不到的字段保持 None，
    check() 据此报灰灯。
    """
    by_key = {}
    for comp in ir["components"]:
        key = comp["designator"] or f"{comp['document']}:{comp['id']}"
        cur = by_key.get(key)
        if cur is None or (comp["doc_kind"] == "pcb" and cur["doc_kind"] != "pcb"):
            by_key[key] = comp
    components = []
    for comp in by_key.values():
        attrs = comp["attributes"]
        entry = {"name": comp["designator"] or comp["device_name"] or "未命名元件"}
        footprint = str(comp["footprint"] or "")
        m = _PACKAGE_TOKEN_RE.search(footprint)
        if m:
            entry["package"] = (m.group(1) or m.group(2)).upper()
        ball = _pitch_from_attrs(attrs, ["ball pitch", "bga pitch", "球距"])
        if ball is not None:
            entry["bga_pitch_mm"] = ball
        pin = _pitch_from_attrs(attrs, ["pin pitch", "lead pitch", "引脚间距"])
        if pin is not None:
            entry["pin_pitch_mm"] = pin
        components.append(entry)
    board = ir["board"]
    return {"name": ir["project"]["name"],
            "width_mm": board["width_mm"], "height_mm": board["height_mm"],
            "layers": board["layers"], "solder_mask": board["solder_mask"],
            "surface_finish": board["surface_finish"],
            "via_in_pad": board["via_in_pad"],
            "components": components}


def parse_warning_finding(ir):
    """IR 有坏行/截断/警告时返回一条灰灯 Finding，否则 None。

    坏行不能只躺在 warnings 里被报告洗白：只要解析不完整，
    总判定就不得全绿（CLI/MCP 聚合时并入 findings）。"""
    if not isinstance(ir, dict):
        return None
    stats = ir.get("stats") or {}
    bad = stats.get("bad_lines") or 0
    truncated = stats.get("truncated_documents") or 0
    warnings = ir.get("warnings") or []
    if not bad and not truncated and not warnings:
        return None
    return {"level": "unknown", "rule_id": "IR-PARSE-WARNINGS",
            "item": "工程解析完整性",
            "detail": f"解析有 {bad} 行坏行、{truncated} 个截断文档、"
                      f"{len(warnings)} 条警告，提取可能不完整，结论待确认",
            "advice": "查看 BoardIR warnings 定位坏行/截断原因后复检",
            "coupon_impact": "unknown"}
