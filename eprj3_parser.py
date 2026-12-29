#!/usr/bin/env python3
"""CouponGuard .eprj3 离线解析器（v0.3 原型，纯标准库，零第三方依赖）。

格式依据（官方文档，2026-12 查阅）：
- .eprj3 是文件夹化工程：根目录 <工程名>.eprj3 索引，sch/<原理图>/<图页>.esch2、
  pcb/<PCB名>.epcb2、panel/<面板名>.epan2。
- 源码文件每行一条记录：{"type":...,"ticket":N,"id":...}||{内层字段}|，
  外层是最终一致性框架，内层是图元字段。
- 存储是追加日志：同 id 多行时 ticket 大者胜；删除一个图元是写一行空内层
  （{"type":...,"id":...,"ticket":N}||）；DOCHEAD 行没有 id。
- PCB 坐标/尺寸单位 mil，原理图坐标单位 0.01 inch（10 mil）。
  规范：https://prodocs.lceda.cn/en/format/index/

诚实边界：本解析器只提取能确定的字段。板框按 BOARD_OUTLINE POLY 的
中心线包围盒估算；层数只给候选值（模板可能预定义未用层、实际用层也可能
漏算平面层），不冒充确定值；阻焊色/表面处理是下单选项、不在工程文件里；
盘中孔需要几何分析，本版不判定。这些都进 BoardIR 的 unknowns，
上层检查据此报灰灯，绝不给假绿灯。真实工程验证待 Xing 电脑上的
真实 .eprj3 工程（本版只有合成 fixture 验证）。
"""
import json, math, re
from pathlib import Path

MIL_TO_MM = 0.0254
# v0.9 硬化上限：防大文件/超长行/海量文档吃内存。超限不崩溃，
# 截断并记 warning -> 上层灰灯（parse_warning_finding），不静默绿。
MAX_FILE_BYTES = 128 * 1024 * 1024
MAX_LINE_CHARS = 8 * 1024 * 1024
MAX_LINES_PER_DOC = 2_000_000
MAX_DOCS = 1000
MAX_PATH_POINTS = 200_000
DOC_SUFFIX_KIND = {".esch2": "sch", ".epcb2": "pcb", ".epan2": "panel"}
# ELayerCode: 1=顶层铜，11=板框层，15 起为内层（官方格式文档 ELayerCode 页）。
# 底层铜的代码未在已查页面中确认，故铜层候选只统计能确认的 1 与内层段，
# 并在 unknowns 里说明，不拿它当确定层数。
COPPER_LAYER_CODES_KNOWN = {1} | set(range(15, 47))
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
    try:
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
            if r["type"] == "LAYER_PHYS" \
                    and str(inner.get("material", "")).upper() == "COPPER":
                phys_copper += 1
            lid = inner.get("layerId")
            if isinstance(lid, int) and lid in COPPER_LAYER_CODES_KNOWN:
                used_codes.add(lid)
    return {"layer_phys_copper_count": phys_copper or None,
            "copper_layer_codes_used": sorted(used_codes) or None}


def discover_documents(path):
    """定位工程文档。返回 (project_name, root, index_files, doc_paths, warnings)。

    v0.9 路径穿越防护：目录输入时，解析后落在工程根目录之外的
    文档（符号链接指向外部）一律跳过并警告——工程包不该读到
    包外文件。用户显式指定的单个文档文件除外（那是他点名的）。
    文档数超上限截断并警告。
    """
    path = Path(path)
    warnings = []
    if path.is_file() and path.suffix.lower() in DOC_SUFFIX_KIND:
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
        for suffix in DOC_SUFFIX_KIND:
            docs.extend(sorted(root.rglob(f"*{suffix}")))
    docs = sorted(set(docs))
    contained = []
    for doc in docs:
        try:
            resolved = doc.resolve()
        except OSError:
            resolved = doc
        if resolved.is_relative_to(root_resolved):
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
        _warn(warnings, root, 0,
              "工程目录下没找到 .esch2/.epcb2/.epan2 文档，无法提取板级参数")
    if root.is_dir() and not index:
        _warn(warnings, root, 0, "根目录没有 .eprj3 索引文件，按散文档目录处理")
    return name, root, [str(p.relative_to(root)) for p in index], docs, warnings


def parse_project(path):
    """解析 .eprj3 工程目录 / .eprj3 索引文件 / 单个文档，返回 BoardIR dict。"""
    name, root, index_files, doc_paths, warnings = discover_documents(path)
    docs = [parse_document(p, root=root) for p in doc_paths]
    for d in docs:
        warnings.extend(d["warnings"])
    components = [c for d in docs for c in _extract_components(d)]
    outline = _extract_outline(docs, warnings)
    layers_cand = _layer_candidates(docs)

    unknowns = []
    if not outline:
        unknowns.append({"field": "board_size",
                         "reason": "未找到可识别的 BOARD_OUTLINE 板框 POLY"})
    else:
        unknowns.append({"field": "board_size_precision",
                         "reason": "板框为中心线包围盒估算，未扣线宽，临界尺寸需复核"})
    unknowns.append({"field": "layers",
                     "reason": "层数只有候选值（LAYER_PHYS 铜层数/实际用到的铜层代码），"
                               "模板预定义层与平面层都可能让计数失真，未当确定值"})
    unknowns.append({"field": "solder_mask",
                     "reason": "阻焊颜色是下单选项，不在工程文件里"})
    unknowns.append({"field": "surface_finish",
                     "reason": "表面处理是下单选项，不在工程文件里"})
    bad_total = sum(d["bad_lines"] for d in docs)
    if bad_total or any(d.get("truncated") for d in docs) or warnings:
        unknowns.append({"field": "parse_completeness",
                         "reason": f"解析有 {bad_total} 行坏行/"
                                   f"{len(warnings)} 条警告，提取可能不完整"})
    unknowns.append({"field": "via_in_pad",
                     "reason": "盘中孔需 VIA 与 PAD 几何分析，本版未判定"})

    ir = {
        "schema": "couponguard.board_ir/0.3-prototype",
        "project": {"name": name, "root": str(root),
                    "index_files": index_files,
                    "source_kind": "directory" if Path(path).is_dir() else "file"},
        "documents": [{k: v for k, v in d.items()
                       if k not in ("_records", "warnings")} for d in docs],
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
            "records_resolved": sum(sum(d["resolved_counts"].values()) for d in docs),
        },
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
