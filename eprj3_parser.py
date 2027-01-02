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
ARC 数组布局、VIA ruleName+RULE blindVia 跨度、LAYER 旧数组
启用状态（3=启用/0=禁用）已按 dot 2026-12-30 01:00 独立试件
证据定版（v0.51）；具名 VIA 提取单 PCB epru2 普通通孔，
以及严格匹配形态的缝合孔名义几何（起止层/镀孔仍待定），
板级具名 PAD 仅提取单 PCB 完整快照中已核对的镀孔形态，
圆角换算待核对。具名 ARC 和其余 VIA 仍计未提取，
LAYER_PHYS 零厚度占位不定版物理叠层，逻辑启用层与物理层数
分开报告。pins 完整性等未定版部分不编造，布局不识别的记录
计数告警进灰灯。层数只给候选（实际用到的铜层代码），不冒充
确定值；阻焊色/表面处理是下单选项、不在工程文件里。
完整真实工程提取率仍待 dot 复跑验证。
"""
import io, json, math, re, stat, unicodedata, zipfile
import legacy_outline_evidence
import native_copper_evidence
import native_line_evidence
import native_modern_pcb_source_evidence
from itertools import pairwise
from pathlib import Path, PurePosixPath

try:
    import package_pitch
except ImportError:  # 单文件拷贝缺模块时候选恒 unknown，不崩
    package_pitch = None

MIL_TO_MM = 0.0254

def _canonical_id_text(val):
    """标识查重键（v0.74）：NFKC 全角归一、去零宽/BOM、
    大小写折叠、数字段去前导零。Ｕ１/U01 与 U1、
    ０１/A01 与 1/A1 规范形相同——碰撞标 unknown
    灰灯，不双双 extracted 冒充两个不同标识。"""
    text = unicodedata.normalize("NFKC", str(val))
    text = "".join(ch for ch in text
                   if ch not in "\u200b\u200c\u200d\ufeff")
    text = text.strip().upper()
    if text.startswith("+"):
        text = text[1:]
    if re.fullmatch(r"\d+\.0+", text):
        text = text.split(".", 1)[0]
    return re.sub(r"\d+", lambda m: m.group(0).lstrip("0")
                  or "0", text)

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
                    # 12 为 dot 2026-12-30 03:00 真机定版
                    # EPCB_LayerId.MULTI（多层），不等于 NPTH：
                    # 镀孔/非镀孔看 PAD 下标 15 plated 位。
                    12: "MULTI(多层,dot实测)"}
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


def _finite_float(val):
    num = float(val)
    if not math.isfinite(num):
        # v0.62：1e999 这类溢出字面量 json 默认解析为 inf，
        # parse_constant 拦不住；与 NaN/Infinity 同等拒绝，
        # 防 inf ticket 永久胜出/inf 坐标混进 BoardIR。
        raise ValueError(f"非有限数值 {val}")
    return num


def _reject_dup_pairs(pairs):
    """v1.47（dot 22:33 Q70）：递归严格 JSON，同一对象重复键拒绝，
    不拿后写覆盖的 malformed docType/META.Footprint 做肯定绑定。"""
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"JSON 重复键：{k}")
        out[k] = v
    return out


def _loads(text):
    """严格 JSON：拒绝 NaN/Infinity 字面量与重复键（Python 默认接受，
    会让 NaN 球距/后写覆盖脏数据混进 BoardIR）。深嵌套 RecursionError
    由调用方捕获降级坏行。"""
    return json.loads(text, parse_constant=_reject_constant,
                      parse_float=_finite_float,
                      object_pairs_hook=_reject_dup_pairs)


def _warn(warnings, source, line, message):
    warnings.append({"source": str(source), "line": line, "message": message})


def _line_binding_hint(line, warn=None):
    """v1.56（dot 01:04）：坏行是否属于库/绑定关键记录
    （PAD/META/DOCHEAD/ATTR），用于保守阻断旧坐标绑定。"""
    if isinstance(warn, dict) and warn.get("rec_type"):
        rt = str(warn.get("rec_type")).strip().upper()
        if rt in ("PAD", "META", "DOCHEAD", "DOCTYPE", "ATTR"):
            return True
    try:
        raw = re.sub(r"\\u([0-9a-fA-F]{4})",
                     lambda m: chr(int(m.group(1), 16)), str(line))
    except (ValueError, TypeError):
        raw = str(line)
    low = raw.lower()
    if re.search(r'"type"\s*:\s*"(?:pad|meta|dochead|doctype|attr)"',
                 low):
        return True
    if re.search(r'\[\s*"(?:pad|meta|dochead|doctype|attr)"\s*,', low):
        return True
    return False


def _top_level_scan(raw):
    """v1.61：仅扫描 JSON 顶层（depth==1）字符串键值，忽略嵌套
    元数据里的 type/layerId，避免 META/SECTION 嵌套 type=POLY 误灰。"""
    vals = {}
    depth = 0
    i, n = 0, len(raw)
    while i < n:
        ch = raw[i]
        if ch == '"':
            j = i + 1
            esc = False
            while j < n:
                cj = raw[j]
                if esc:
                    esc = False
                elif cj == "\\":
                    esc = True
                elif cj == '"':
                    break
                j += 1
            if j >= n:
                break
            if depth == 1:
                key = raw[i + 1:j]
                if key not in ("type", "layerId", "layerid", "polytype"):
                    i = j + 1
                    continue
                k = j + 1
                while k < n and raw[k] in " \t\r\n":
                    k += 1
                if k < n and raw[k] == ":":
                    k += 1
                    while k < n and raw[k] in " \t\r\n":
                        k += 1
                    if k < n and raw[k] == '"':
                        m = k + 1
                        esc2 = False
                        while m < n:
                            cm = raw[m]
                            if esc2:
                                esc2 = False
                            elif cm == "\\":
                                esc2 = True
                            elif cm == '"':
                                break
                            m += 1
                        if m < n:
                            vals.setdefault(key, raw[k + 1:m])
                            i = m + 1
                            continue
                    else:
                        m = k
                        while m < n and raw[m] not in ",}]":
                            m += 1
                        vals.setdefault(key, raw[k:m].strip())
                        i = m
                        continue
            i = j + 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        i += 1
    return vals


def _line_outline_hint(line, warn=None):
    """v1.50/v1.61：判断坏行是否与板框相关，用解码后的 header/type 与
    去 \\uXXXX 转义的原文；只看记录顶层字段（head 或顶层 JSON），
    不把 META 标题 POLY、嵌套元数据 type/layerId 等误判。"""
    if isinstance(warn, dict) and warn.get("rec_type"):
        if str(warn.get("rec_type")).strip().upper() == "POLY":
            return True
    try:
        raw = re.sub(r"\\u([0-9a-fA-F]{4})",
                     lambda m: chr(int(m.group(1), 16)), str(line))
    except (ValueError, TypeError):
        raw = str(line)
    low = raw.lower()
    # log 行只看 head；纯 JSON 行看自身顶层（_top_level_scan 忽略嵌套）
    scope = raw.split("||", 1)[0] if "||" in raw else raw
    fields = _top_level_scan(scope)
    f_type = str(fields.get("type", "")).strip().lower()
    f_layer = str(fields.get("layerId", fields.get("layerid", ""))).strip()
    if f_type in ("poly", "board_outline"):
        return True
    if f_layer == "11":
        return True
    if f_type == "board_outline" and (
            "polytype" in fields or "layerId" in fields):
        return True
    # v1.55（dot 01:04）：旧 array literal 坏行以数组命令开头，无
    # dict type 字段；仅 anchored 首元素，避免嵌套数组文本误伤。
    if re.search(r'^\s*\[\s*"poly"\s*,', low):
        return True
    if re.search(r'^\s*\[\s*"(?:arc|line)"\s*,', low) and re.search(
            r'(?:,\s*|:\s*)"?(?:7|11)"?\s*(?:,|\])', low):
        return True
    return False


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
        except (ValueError, TypeError, RecursionError) as e:
            w = {"source": str(source), "line": line_no,
                 "message": "外层 JSON 解析失败，已跳过该行"}
            if "重复键" in str(e):
                w["dup_key"] = True
            return None, w
        if not isinstance(head, dict) or not isinstance(head.get("type"), str):
            return None, {"source": str(source), "line": line_no,
                          "message": "外层缺少 type 字段，已跳过该行"}
        if body_s == "":
            return ({"type": head["type"], "id": head.get("id"),
                     "ticket": head.get("ticket"), "inner": None,
                     "deleted": True, "line_no": line_no}, None)
        try:
            inner = _loads(body_s)
        except (ValueError, TypeError, RecursionError) as e:
            w = {"source": str(source), "line": line_no,
                 "message": "内层 JSON 解析失败，已跳过该行",
                 "rec_type": head["type"], "rec_id": head.get("id")}
            if "重复键" in str(e):
                w["dup_key"] = True
            return None, w
        if not isinstance(inner, dict):
            return None, {"source": str(source), "line": line_no,
                          "message": "内层不是 JSON 对象，已跳过该行",
                          "rec_type": head["type"], "rec_id": head.get("id")}
        return ({"type": head["type"], "id": head.get("id"),
                 "ticket": head.get("ticket"), "inner": inner,
                 "deleted": False, "line_no": line_no}, None)
    # 纯 JSON 行（容错兼容，非官方格式）
    try:
        obj = _loads(s[:-1] if s.endswith("|") else s)
    except (ValueError, TypeError, RecursionError) as e:
        w = {"source": str(source), "line": line_no,
             "message": "无法解析的记录行，已跳过"}
        if "重复键" in str(e):
            w["dup_key"] = True
        return None, w
    if not isinstance(obj, dict) or not isinstance(obj.get("type"), str):
        return None, {"source": str(source), "line": line_no,
                      "message": "纯 JSON 行缺少 type 字段，已跳过"}
    inner = {k: v for k, v in obj.items() if k not in ("type", "id", "ticket")}
    return ({"type": obj["type"], "id": obj.get("id"),
             "ticket": obj.get("ticket"), "inner": inner,
             "deleted": False, "line_no": line_no}, None)


def _ticket_key(rec):
    t = rec.get("ticket")
    return t if isinstance(t, (int, float)) and not isinstance(t, bool) \
        and math.isfinite(t) else -1


def resolve_records(records):
    """最终一致性归约：同 id 按 ticket 大者胜，删除行移除该 id。

    判优键是「文档段 + 归一化 id」，type 不参与（官方规范）。
    v0.53（dot 02:00）：同一文件可嵌入多个 DOCHEAD 文档段
    （PCB/FOOTPRINT/DEVICE），FOOTPRINT 局部 PAD id 跨封装
    复用（72×92 实测 110 个（封装,id）只有 59 个裸 id），
    归约必须按 DOCHEAD 段隔离，否则局部 PAD 互相覆盖。
    DOCHEAD 等无 id 记录各自保留。ticket 相同官方按
    DOCHEAD client 字典序判优，同一文件内 client 相同，
    这里退化为后写行胜。
    返回 (resolved_list, superseded_count, deleted_count)。
    """
    by_id, no_id = {}, []
    superseded = deleted = 0
    segment = 0
    for rec in records:
        if rec.get("type") == "DOCHEAD":
            segment += 1
        rid = rec.get("id")
        if rid is None:
            if not rec["deleted"]:
                no_id.append(rec)
            continue
        key = (segment, json.dumps(rid, ensure_ascii=False,
                                    sort_keys=True))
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
    strict_json_errors = 0
    binding_parse_errors = 0
    outline_parse_error = False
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
                    if warn.get("dup_key"):
                        strict_json_errors += 1
                    if _line_binding_hint(line, warn):
                        binding_parse_errors += 1
                    if _line_outline_hint(line, warn):
                        outline_parse_error = True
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

    doc_type = title = doc_uuid = None
    for r in resolved:
        if r["type"] == "DOCHEAD" and r["inner"]:
            doc_type = r["inner"].get("docType") or doc_type
            doc_uuid = r["inner"].get("uuid") or doc_uuid
        if r["type"] == "META" and r["inner"]:
            title = r["inner"].get("title") or title
    rel = str(path.relative_to(root)) if root and path.is_relative_to(root) else str(path)
    return {
        "path": rel, "kind": DOC_SUFFIX_KIND.get(path.suffix.lower(), "other"),
        "name": path.stem, "doc_type": doc_type, "title": title,
        "uuid": doc_uuid,
        "record_counts": counts(records), "resolved_counts": counts(resolved),
        "bad_lines": bad, "deleted_records": deleted,
        "superseded_records": superseded, "truncated": truncated,
        "warnings": warnings, "strict_json_errors": strict_json_errors,
        "binding_parse_errors": binding_parse_errors,
        "outline_parse_error": outline_parse_error,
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


def _attr_multi_map(records):
    """ATTR 按 parentId 分组但保留每条 {key: value} 来源。

    _attr_map 同 key 后写胜会吞掉冲突声明；v0.71 组件字段
    防御提取需要看见同 key 多值/多键冲突，故单独保留来源
    列表，冲突一律 unknown 不按行序认定权威。"""
    out = {}
    for r in records:
        if r["type"] != "ATTR" or not r.get("inner"):
            continue
        pid, key = r["inner"].get("parentId"), r["inner"].get("key")
        if pid is None or not isinstance(key, str):
            continue
        out.setdefault(str(pid), []).append(
            {key: r["inner"].get("value")})
    return out


# --------------------------------- COMPONENT/FOOTPRINT（v0.71）
# native COMPONENT/FOOTPRINT 字段名/引用形态未逐字段定版
# （待 dot 真机样本）：位号/封装/符号引用/坐标/角度/层多
# 形态兼容（ATTR 关联 + 记录内层/dict 尾巴 + .epru 位置
# 布局），多来源冲突、形态畸形、重名/重号一律 unknown
# 灰灯不猜。COMPONENT 提取率仍只计记录识别（记录计数
# 口径，见 _extraction_stats），字段完整性单列
# component_fields_status；FOOTPRINT 段/记录新进分母，
# id+名称+焊盘齐全无冲突才算已提取。本版提取不升级
# geometry_complete，未知组件/封装反而将其降为 false。
_CF_TEXT_KEYS = {
    "designator": ("designator", "refdes", "reference", "位号"),
    "footprint_ref": ("footprint", "footprintid", "footprint_id",
                      "footprintuuid", "footprint_uuid"),
    "footprint_name": ("footprintname", "footprint_name",
                       "package", "packagename", "package_name"),
    "symbol_ref": ("symbol", "symbolid", "symbol_id",
                   "symboluuid", "symbol_uuid"),
    "symbol_name": ("symbolname", "symbol_name"),
}
_CF_NUM_KEYS = {
    "x": ("x", "positionx", "posx", "centerx"),
    "y": ("y", "positiony", "posy", "centery"),
    "angle": ("angle", "rotation", "rotate", "angledeg",
              "rotationdeg"),
}
_CF_LAYER_KEYS = ("layerid", "layer_id", "layer")
_CF_LAYER_NAMES = {"toplayer": 1, "top": 1, "bottomlayer": 2,
                   "bottom": 2}


def _cf_safe_num(val):
    """安全数值判定：bool/字符串/容器/超大数一律 None，
    防 math.isfinite(10**400) OverflowError 崩溃。v0.72：
    浮点与整数同上限（1e308 坐标曾判 extracted，荒谬
    几何不冒充已提取）。"""
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    if isinstance(val, int):
        return float(val) if abs(val) < 10 ** 15 else None
    return float(val) if math.isfinite(val) \
        and abs(val) < 10 ** 15 else None


def _cf_layer_value(val):
    """层值归一化为铜层代码：整数/数字字符串/Top/Bottom
    名称；非铜层（丝印 3、Multi 11、99 等）返回 None。"""
    if isinstance(val, str):
        s = val.strip()
        code = _CF_LAYER_NAMES.get(s.lower().replace(" ", ""))
        if code is not None:
            return code
        # v0.72：超长数字串 int() 触发 4300 位转换上限崩溃；
        # 层码至多两位数，长串直接畸形不转换
        if s.isdigit() and len(s) <= 6:
            val = int(s)
        else:
            return None
    num = _cf_safe_num(val)
    if num is None or num != int(num):
        return None
    code = int(num)
    return code if code in EPRU_COPPER_LAYERS else None


def _cf_prepare(sources):
    """多来源 dict 扁平化为 [(小写键, 原值)]（v0.72 性能：
    每组件 9 个字段各扫一遍来源并逐键 lower，万级组件
    是解析热点；预扁平化后每字段只做集合查表）。"""
    prepared = []
    for src in sources:
        if not isinstance(src, dict):
            continue
        for key, raw in src.items():
            if isinstance(key, str):
                prepared.append((key.lower(), raw))
    return prepared


def _cf_normalize(raw, kind):
    """单值归一化：返回 (值, 畸形bool)；空/null 调用方先滤。"""
    if kind == "text":
        if isinstance(raw, bool) or isinstance(raw, (dict, list)):
            return None, True
        # v0.72：超大整数 str() 触发 4300 位转换上限崩溃；
        # 数值型文本与 _cf_safe_num 同上限
        if isinstance(raw, str):
            val = raw.strip()
        elif isinstance(raw, int) and abs(raw) < 10 ** 15:
            val = str(raw)
        elif isinstance(raw, float) and math.isfinite(raw) \
                and abs(raw) < 10 ** 15 and raw == int(raw):
            val = str(int(raw))
        else:
            val = None
        return (val, False) if val else (None, True)
    if kind == "layer":
        val = _cf_layer_value(raw)
        return (val, False) if val is not None else (None, True)
    val = _cf_safe_num(raw)
    if val is None:
        return None, True
    if kind == "angle":
        val = round(val % 360.0, 6) + 0.0
    return val, False


def _cf_field(sources, keys, kind="text", prepared=None):
    """从多来源按候选键（大小写不敏感）收集字段值。

    返回 (值|None, 状态)：状态 None=无冲突、"conflicting"=
    多来源/多键给出不同值、"malformed"=字段在场但形态
    不符（bool/容器/非数值/非铜层）。空字符串/null 视为
    未声明，不冒充值也不算畸形。"""
    wanted = {k.lower() for k in keys}
    values, malformed = set(), False
    items = prepared if prepared is not None \
        else _cf_prepare(sources)
    for key, raw in items:
        if key not in wanted:
            continue
        if raw is None or (isinstance(raw, str)
                           and not raw.strip()):
            continue
        val, bad = _cf_normalize(raw, kind)
        if bad:
            malformed = True
        else:
            values.add(val)
    if malformed:
        return None, "malformed"
    if len(values) > 1:
        return None, "conflicting"
    return (values.pop() if values else None), None


def _cf_collect(sources, key_map, field_names):
    """多字段单趟收集（v0.72 性能）：key_map={小写键:
    (字段, kind)}，来源只扫一遍。返回 {字段:(值,状态)}，
    语义同逐字段 _cf_field。"""
    values = {f: set() for f in field_names}
    malformed = set()
    for key, raw in _cf_prepare(sources):
        target = key_map.get(key)
        if target is None:
            continue
        if raw is None or (isinstance(raw, str)
                           and not raw.strip()):
            continue
        field, kind = target
        val, bad = _cf_normalize(raw, kind)
        if bad:
            malformed.add(field)
        else:
            values[field].add(val)
    out = {}
    for field in field_names:
        if field in malformed:
            out[field] = (None, "malformed")
        elif len(values[field]) > 1:
            out[field] = (None, "conflicting")
        else:
            out[field] = (values[field].pop()
                          if values[field] else None, None)
    return out


def _cf_key_map(spec):
    """spec=[(字段, 候选键, kind)] -> {小写键:(字段,kind)}。
    候选键跨字段不重叠（组件/封装两套已核）。"""
    return {key.lower(): (field, kind)
            for field, keys, kind in spec for key in keys}


_CF_COMPONENT_SPEC = (
    [(f, keys, "text") for f, keys in _CF_TEXT_KEYS.items()]
    + [(f, keys, "angle" if f == "angle" else "num")
       for f, keys in _CF_NUM_KEYS.items()]
    + [("layer_code", _CF_LAYER_KEYS, "layer")])
_CF_COMPONENT_KEY_MAP = _cf_key_map(_CF_COMPONENT_SPEC)
_CF_COMPONENT_FIELDS = [f for f, _k, _kind in _CF_COMPONENT_SPEC]


def _component_fields(sources, doc_kind):
    """组件字段防御提取：位号/封装/符号/坐标/角度/层。

    extracted 判据：位号、封装（引用或名称）、坐标、角度
    齐全无冲突（PCB 文档另须铜层），且无畸形字段。符号
    引用缺失不判 unknown（PCB 实例未必携带，待 dot
    定版），但冲突/畸形判 unknown。重名/重号由
    _finalize_component_fields 跨组件收尾。"""
    fields, reasons = {}, []
    collected = _cf_collect(sources, _CF_COMPONENT_KEY_MAP,
                            _CF_COMPONENT_FIELDS)
    for field in _CF_COMPONENT_FIELDS:
        value, state = collected[field]
        fields[field] = value
        if state:
            reason_field = "layer" if field == "layer_code" \
                else field
            reasons.append(f"{state}_{reason_field}")
    layer = fields["layer_code"]
    state = collected["layer_code"][1]
    if fields["designator"] is None \
            and not any(r.endswith("_designator") for r in reasons):
        reasons.append("missing_designator")
    if fields["footprint_ref"] is None \
            and fields["footprint_name"] is None \
            and not any("footprint" in r for r in reasons):
        reasons.append("missing_footprint")
    if (fields["x"] is None or fields["y"] is None) \
            and not any(r.endswith(("_x", "_y")) for r in reasons):
        reasons.append("missing_position")
    if fields["angle"] is None \
            and not any(r.endswith("_angle") for r in reasons):
        reasons.append("missing_angle")
    if doc_kind == "pcb" and layer is None and not state:
        reasons.append("missing_layer")
    fields["component_unknown_reasons"] = reasons
    fields["component_fields_status"] = \
        "unknown" if reasons else "extracted"
    return fields


def _finalize_component_fields(components):
    """同文档内重位号/重 id 收尾标 unknown（原理图与 PCB
    同位号是同一器件的跨文档对应，不在此列）。"""
    by_designator, by_id = {}, {}
    for comp in components:
        scope = (comp.get("document"), comp.get("doc_kind"))
        des = comp.get("designator")
        if isinstance(des, str) and des.strip():
            by_designator.setdefault(
                scope + (_canonical_id_text(des),), []).append(comp)
        cid = comp.get("id")
        # v0.72：id 形态归一化后查重——1.0/1/"1"/" 1 "
        # 是同一 id，浮点 id 曾漏查重判 extracted
        cid_key = None
        if isinstance(cid, bool):
            cid_key = None
        elif isinstance(cid, int) and abs(cid) < 10 ** 15:
            cid_key = str(cid)
        elif isinstance(cid, float) and math.isfinite(cid) \
                and abs(cid) < 10 ** 15 and cid == int(cid):
            cid_key = str(int(cid))
        elif isinstance(cid, str) and cid.strip():
            cid_key = _canonical_id_text(cid)
        if cid_key is not None:
            by_id.setdefault(scope + (cid_key,), []).append(comp)
    for group, reason in (
            *[(g, "duplicate_designator")
              for g in by_designator.values() if len(g) > 1],
            *[(g, "duplicate_component_id")
              for g in by_id.values() if len(g) > 1]):
        for comp in group:
            reasons = comp.setdefault(
                "component_unknown_reasons", [])
            if reason not in reasons:
                reasons.append(reason)
            comp["component_fields_status"] = "unknown"
    return {
        "extracted": sum(
            1 for c in components
            if c.get("component_fields_status") == "extracted"),
        "unknown": sum(
            1 for c in components
            if c.get("component_fields_status") != "extracted"),
    }


def _extract_components(doc):
    attrs_by_parent = _attr_map(doc)
    multi_by_parent = _attr_multi_map(doc["_records"])
    comps = []
    for r in doc["_records"]:
        if r["type"] != "COMPONENT":
            continue
        inner = r["inner"] or {}
        attrs = attrs_by_parent.get(str(r.get("id")), {})
        cf = _component_fields(
            multi_by_parent.get(str(r.get("id")), []) + [inner],
            doc["kind"])
        footprint_bad = any(
            "footprint" in reason
            for reason in cf["component_unknown_reasons"])
        comps.append({
            "id": r.get("id"), "document": doc["path"],
            "doc_kind": doc["kind"],
            "designator": cf["designator"],
            "footprint": None if footprint_bad else (
                cf["footprint_name"] or cf["footprint_ref"]),
            "footprint_ref": cf["footprint_ref"],
            "footprint_name": cf["footprint_name"],
            "symbol_ref": cf["symbol_ref"],
            "symbol_name": cf["symbol_name"],
            "device_name": _first_attr(attrs, ["DeviceName", "Name"]),
            "value": _first_attr(attrs, ["Value"]),
            "part_id": inner.get("partId"),
            "position": ([cf["x"], cf["y"]]
                         if cf["x"] is not None
                         and cf["y"] is not None else None),
            "position_units": ([cf["x"], cf["y"]]
                               if cf["x"] is not None
                               and cf["y"] is not None else None),
            "rotation": cf["angle"], "rotation_deg": cf["angle"],
            "layer_code": cf["layer_code"],
            "layer": _layer_name(cf["layer_code"]),
            "component_fields_status":
                cf["component_fields_status"],
            "component_unknown_reasons":
                cf["component_unknown_reasons"],
            "attributes": attrs,
        })
    return comps


def _is_finite_num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:  # JSON 整数可能超出浮点坐标的表示范围
        return False


def _rect_path_points(path):
    """解析 ["R", x, y, w, h, rotation?, radius?]，无法确定极值时返回 None。"""
    if not 5 <= len(path) <= 7 or not all(_is_finite_num(v) for v in path[1:]):
        return None
    x, y, w, h = map(float, path[1:5])
    rot = path[5] % 360 if len(path) >= 6 else 0
    radius = path[6] if len(path) == 7 else 0
    if w <= 0 or h <= 0 or radius < 0 or 2 * radius > min(w, h):
        return None
    # 圆角矩形斜转后，尖角四顶点不再是实际边界的极值点。
    if radius and rot % 90:
        return None
    x2, y2 = x + w, y + h
    if not (x < x2 < math.inf and y < y2 < math.inf):
        return None
    # v1.46（dot 23:34）：大偏置相消会丢有效位（如 x=1e17,w=3937.1mil
    # 得 3936mil 假 99.974mm）；差值无法保持输入宽高精度即转灰。
    if abs((x2 - x) - w) > 1e-9 * max(1.0, w) \
            or abs((y2 - y) - h) > 1e-9 * max(1.0, h):
        return None
    corners = [(x, y), (x2, y), (x2, y2), (x, y2)]
    if rot == 0:
        return corners
    cx, cy = x + w / 2.0, y + h / 2.0
    rad = math.radians(rot)
    c, s = math.cos(rad), math.sin(rad)
    out = []
    for px, py in corners:
        dx, dy = px - cx, py - cy
        out.append((cx + dx * c - dy * s, cy + dx * s + dy * c))
    return out if all(math.isfinite(v) for pt in out for v in pt) else None


def _path_points(path):
    """从 POLY path 提取坐标点 [(x,y),...]（mil），形状不认识返回 None。

    v1.42 支持：
    - ["R", x, y, w, h, rotation?, radius?] 矩形路径（见
      _rect_path_points，修复 x/y/w/h 误当点导致板框宽度偏大）；
    - 扁平数组混命令字母 [x,y,'L',x,y,...] / [x,y,'ARC',r,x2,y2,...]
      （ARC 只取端点 x2,y2，弧高不展开，估算性质）；
    - [[x,y],...] 与 [{'x':..,'y':..},...]，仅接受纯二维点。
    未知命令/畸形返回 None，不把非坐标数字硬凑点。
    """
    if not isinstance(path, list) or not path or len(path) > MAX_PATH_POINTS:
        return None
    if all(isinstance(p, (list, tuple)) for p in path):
        pts = []
        for p in path:
            if len(p) != 2 or not (_is_finite_num(p[0]) and _is_finite_num(p[1])):
                return None
            pts.append((float(p[0]), float(p[1])))
        return pts or None
    if all(isinstance(p, dict) for p in path):
        pts = []
        for p in path:
            # arc 等附加字段可能改变曲线极值，不能只取端点估算尺寸。
            if p.keys() != {"x", "y"}:
                return None
            x, y = p["x"], p["y"]
            if not (_is_finite_num(x) and _is_finite_num(y)):
                return None
            pts.append((float(x), float(y)))
        return pts or None
    # 首元素为矩形命令 R（大小写不敏感）
    if isinstance(path[0], str) and path[0].strip().upper() == "R":
        return _rect_path_points(path)
    pts = []
    i, n = 0, len(path)
    if n >= 2 and _is_finite_num(path[0]) and _is_finite_num(path[1]):
        pts.append((float(path[0]), float(path[1])))
        i = 2
    else:
        return None
    while i < n:
        tok = path[i]
        if isinstance(tok, str):
            cmd = tok.strip().upper()
            i += 1
            if cmd == "L":
                start_i = i
                while i < n and not isinstance(path[i], str):
                    if i + 1 >= n or not _is_finite_num(path[i]) \
                            or not _is_finite_num(path[i + 1]):
                        return None
                    pts.append((float(path[i]), float(path[i + 1])))
                    i += 2
                if i == start_i:
                    return None  # 空 L（尾随/重复）不接受
            elif cmd == "ARC":
                # epro2 ARC 段：start, "ARC", radius?, x2, y2
                # （真实样本 3 个数字；只收端点，弧高不展开）
                nums = []
                while i < n and not isinstance(path[i], str):
                    if not _is_finite_num(path[i]):
                        return None
                    nums.append(float(path[i]))
                    i += 1
                if len(nums) < 2 or len(nums) % 2 == 0:
                    return None
                pts.append((nums[-2], nums[-1]))
            else:
                return None
        else:
            if i + 1 >= n or not _is_finite_num(path[i]) \
                    or not _is_finite_num(path[i + 1]):
                return None
            pts.append((float(path[i]), float(path[i + 1])))
            i += 2
    return pts or None


def _outline_path_arc_free(raw):
    if isinstance(raw, list):
        return not any(isinstance(x, str)
                       and x.strip().upper() == "ARC" for x in raw)
    return True


def _outline_segment_relation(a, b, c, d, eps=1e-9):
    """线段 ab 与 cd 关系：0 不相交、1 端点接触、2 交叉/重叠/内部相交。"""
    def cross(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - \
            (q[1] - p[1]) * (r[0] - p[0])

    scale = max(1.0, abs(b[0] - a[0]), abs(b[1] - a[1]),
                abs(d[0] - c[0]), abs(d[1] - c[1]))
    tol = eps * scale * scale
    c1, c2 = cross(a, b, c), cross(a, b, d)
    c3, c4 = cross(c, d, a), cross(c, d, b)
    if ((c1 > tol and c2 < -tol) or (c1 < -tol and c2 > tol)) and \
            ((c3 > tol and c4 < -tol) or (c3 < -tol and c4 > tol)):
        return 2
    if abs(c1) <= tol and abs(c2) <= tol and \
            abs(c3) <= tol and abs(c4) <= tol:
        # 共线：投影区间重叠（含反向重叠/同线折返）
        def on(p, q, r):
            return min(p[0], q[0]) - tol <= r[0] <= max(p[0], q[0]) + tol \
                and min(p[1], q[1]) - tol <= r[1] <= max(p[1], q[1]) + tol
        if on(a, b, c) or on(a, b, d) or on(c, d, a) or on(c, d, b):
            return 2
        return 0
    def touches(p, q, r):
        return abs(cross(p, q, r)) <= tol and \
            min(p[0], q[0]) - tol <= r[0] <= max(p[0], q[0]) + tol and \
            min(p[1], q[1]) - tol <= r[1] <= max(p[1], q[1]) + tol
    if touches(a, b, c) or touches(a, b, d) or \
            touches(c, d, a) or touches(c, d, b):
        return 1
    return 0


def _outline_chain_error(path_pts_list, tol=0.05):
    """直线板框须配平端点、无重边/零边、无自交或零面积。"""
    open_chain = "板框为开放/不闭合轮廓"
    # v1.58/v1.63（dot 01:04）：两块轴对齐矩形无面积重叠且沿共线边
    # 相邻（可同高/同宽，也可异高/异宽形成 L/T 形）时，其并集是单个
    # 简单多边形；共享内部边对消，外边界拼接后继续既有闭合/重边/
    # 自交/4度/零面积校验。相同叠放、半偏移面积重叠、仅点接触或
    # 分离仍拒绝（不整并、走原有重复/自交/开放链检查）。
    if len(path_pts_list) == 2:
        def _axis_rect(pts):
            if len(pts) < 4:
                return None
            q = list(pts)
            if abs(q[0][0] - q[-1][0]) <= tol and \
                    abs(q[0][1] - q[-1][1]) <= tol:
                q = q[:-1]
            if len(q) != 4:
                return None
            xs = sorted({round(v[0], 9) for v in q})
            ys = sorted({round(v[1], 9) for v in q})
            if len(xs) != 2 or len(ys) != 2:
                return None
            if any(min(abs(v[0] - xs[0]), abs(v[0] - xs[1])) > tol or
                   min(abs(v[1] - ys[0]), abs(v[1] - ys[1])) > tol
                   for v in q):
                return None
            return (min(v[0] for v in q), min(v[1] for v in q),
                    max(v[0] for v in q), max(v[1] for v in q))
        ra, rb = _axis_rect(path_pts_list[0]), _axis_rect(path_pts_list[1])
        if ra is not None and rb is not None:
            ax0, ay0, ax1, ay1 = ra
            bx0, by0, bx1, by1 = rb
            ovx = min(ax1, bx1) - max(ax0, bx0)
            ovy = min(ay1, by1) - max(ay0, by0)
            if not (ovx > tol and ovy > tol):
                xs = sorted({ax0, ax1, bx0, bx1})
                ys = sorted({ay0, ay1, by0, by1})
                segs = []

                def _k(pt):
                    return (round(pt[0], 9), round(pt[1], 9))

                def _add_h(y, xa, xb, fwd=True):
                    cuts = [x for x in xs if min(xa, xb) + tol < x < max(xa, xb) - tol]
                    pts = sorted([xa, xb] + cuts)
                    if not fwd:
                        pts = pts[::-1]
                    for i in range(len(pts) - 1):
                        p0, p1 = (pts[i], y), (pts[i + 1], y)
                        if abs(p0[0] - p1[0]) > tol:
                            segs.append((_k(p0), _k(p1)))

                def _add_v(x, ya, yb, fwd=True):
                    cuts = [y for y in ys if min(ya, yb) + tol < y < max(ya, yb) - tol]
                    pts = sorted([ya, yb] + cuts)
                    if not fwd:
                        pts = pts[::-1]
                    for i in range(len(pts) - 1):
                        p0, p1 = (x, pts[i]), (x, pts[i + 1])
                        if abs(p0[1] - p1[1]) > tol:
                            segs.append((_k(p0), _k(p1)))

                for x0, y0, x1, y1 in (ra, rb):
                    _add_h(y0, x0, x1, True)
                    _add_v(x1, y0, y1, True)
                    _add_h(y1, x1, x0, False)
                    _add_v(x0, y1, y0, False)
                cnt = {}
                for seg in segs:
                    cnt[seg] = cnt.get(seg, 0) + 1
                keep = []
                for (p0, p1), n in list(cnt.items()):
                    rev = cnt.get((p1, p0), 0)
                    m = n - min(n, rev) if (p1, p0) in cnt else n
                    if m > 0:
                        keep.extend([(p0, p1)] * m)
                if keep:
                    out = {}
                    indeg = {}
                    ok = True
                    for p0, p1 in keep:
                        if p0 in out or p0 == p1:
                            ok = False
                            break
                        out[p0] = p1
                        indeg[p1] = indeg.get(p1, 0) + 1
                    if ok and len(out) == len(keep) and \
                            all(indeg.get(v, 0) == 1 for v in out):
                        start = min(out)
                        loop = [start]
                        cur = out.get(start)
                        seen = {start}
                        while cur is not None and cur not in seen:
                            loop.append(cur)
                            seen.add(cur)
                            cur = out.get(cur)
                        if cur == start and len(loop) == len(out) and \
                                loop[0] != loop[-1]:
                            loop.append(start)
                            # 合并共线中间顶点（并集外边界只保留角点），
                            # 避免相邻共线边被既有自交检查误判为重叠。
                            simp = [loop[0]]
                            for i in range(1, len(loop) - 1):
                                prev, curp, nxt = simp[-1], loop[i], loop[i + 1]
                                c1 = (curp[0] - prev[0]) * (nxt[1] - curp[1]) - \
                                    (curp[1] - prev[1]) * (nxt[0] - curp[0])
                                sc = max(1.0, abs(curp[0] - prev[0]) +
                                         abs(curp[1] - prev[1])) * \
                                    max(1.0, abs(nxt[0] - curp[0]) +
                                        abs(nxt[1] - curp[1]))
                                dot = (curp[0] - prev[0]) * (nxt[0] - curp[0]) + \
                                    (curp[1] - prev[1]) * (nxt[1] - curp[1])
                                if abs(c1) <= 1e-12 * sc and dot > 0:
                                    continue
                                simp.append(curp)
                            simp.append(simp[0])
                            if len(simp) >= 4:
                                path_pts_list = [simp]
    joined = {}

    def join(a, b):
        if abs(a[0] - b[0]) > tol or abs(a[1] - b[1]) > tol:
            return False
        if a != b:
            joined[max(a, b)] = min(a, b)
        return True

    ends = []
    for pts in path_pts_list:
        if len(pts) < 2:
            return open_chain
        a, b = pts[0], pts[-1]
        if join(a, b):
            if len(pts) < 3:
                return open_chain
            continue
        ends.extend((a, b))
    used = [False] * len(ends)
    for i in range(len(ends)):
        if used[i]:
            continue
        for j in range(i + 1, len(ends)):
            if not used[j] and join(ends[i], ends[j]):
                used[j] = True
                break
        else:
            return open_chain

    # 端点配平也可能只是 A→B→A。跨 POLY 按无向边检查，不能只看首尾。
    seen = set()
    edges = []  # (a, b, path_idx, edge_idx)
    for pi, pts in enumerate(path_pts_list):
        for ei, (a, b) in enumerate(pairwise(pts)):
            a, b = joined.get(a, a), joined.get(b, b)
            if abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol:
                return "板框含重复顶点/零长度直线边"
            edge = (a, b) if a < b else (b, a)
            if edge in seen:
                return "板框含重复直线边（同向重复或往返重合）"
            seen.add(edge)
            edges.append((a, b, pi, ei))
    # v1.48（dot 23:34 旧4拓扑）：自交/蝴蝶结/4度触点在边长证据
    # 上不能作为制造轮廓；保守灰灯。
    for i in range(len(edges)):
        a, b, pi, ei = edges[i]
        for j in range(i + 1, len(edges)):
            c, d, pj, ej = edges[j]
            # 同一闭合路径的相邻边共享端点合法（仅此情况）
            adjacent = (pi == pj and (abs(ei - ej) == 1 or
                        {ei, ej} == {0, len(path_pts_list[pi]) - 2}))
            rel = _outline_segment_relation(a, b, c, d)
            if rel == 2:
                return "板框轮廓自交/边重叠"
            if rel == 1 and not adjacent:
                # 不同 POLY 段共用链端点允许；其余端点接触（4度等）拒绝
                shared = ({a, b} & {c, d})
                if len(shared) != 1 or pi == pj:
                    return "板框轮廓自交/重复顶点接触（4度）"
    if not edges:
        return None  # 仅 R 矩形：由 _rect_path_points 保证闭合
    # 顶点度 >2（两三角形共顶点 4 条不同方向边）拒绝
    deg = {}
    for a, b, _pi, _ei in edges:
        deg[a] = deg.get(a, 0) + 1
        deg[b] = deg.get(b, 0) + 1
    if any(v > 2 for v in deg.values()):
        return "板框轮廓存在 4 度接触/顶点度 >2"
    # 零面积（共线/退化）拒绝：用点集最大三角形面积判断，
    # 不依赖分段方向，避免多段合法矩形有向面积相消误拒。
    all_pts = []
    for a, b, _pi, _ei in edges:
        if a not in all_pts:
            all_pts.append(a)
        if b not in all_pts:
            all_pts.append(b)
    p0 = all_pts[0]
    p1 = max(all_pts, key=lambda q: (q[0] - p0[0]) ** 2 +
             (q[1] - p0[1]) ** 2)
    max_tri = max(abs((p1[0] - p0[0]) * (q[1] - p0[1]) -
                      (p1[1] - p0[1]) * (q[0] - p0[0]))
                  for q in all_pts)
    if max_tri <= 1e-6:
        return "板框轮廓面积为 0（共线/退化）"
    return None


def _extract_outline(docs, warnings):
    """v1.44（dot 18:32 P1）：尺寸/券资格须闭合轮廓与完整弧极值。
    - R 矩形为解析封闭矩形，可接受；
    - 开放单线、不闭合多段或有重复直线边 → 灰灯 None；
    - 含 ARC 段未完整展开弧极值 → 灰灯 None；
    - epro2 (format=epru2-log) 的 layer 7 实际为 TOP_PASTE_MASK，
      只认 layer 11 或 polyType=BOARD_OUTLINE，不再把 7 当板框；
    - 多段闭合链并集包围盒（legacy 兼容 layer 7）。"""
    pcb_docs = [d for d in docs if d["kind"] == "pcb"]
    # v1.53（dot 00:43）：同文件多个显式 PCB DOCHEAD 段也要按多板灰灯；
    # 板框只读 PCB 段的记录，不读同文件内嵌 FOOTPRINT/DEVICE 库段。
    pcb_seg_total = 0
    doc_pcb_records = {}
    for d in pcb_docs:
        segs = [s for s in _doc_segments(d) if _segment_is_pcb(s)]
        if not segs:
            segs = [{"records": d.get("_records") or []}]
        doc_pcb_records[id(d)] = [r for s in segs for r in s["records"]]
        pcb_seg_total += len(segs)
    # v1.45（dot 18:38）：多 PCB 文档（epro2 多板/测试变体）未明确选板时
    # 不允许先到先得/混合包围盒决定券资格与灯色；统一灰灯待选板。
    if len(pcb_docs) > 1:
        _warn(warnings, pcb_docs[0]["path"], 0,
              f"工程含 {len(pcb_docs)} 个 PCB 文档，未明确选板；板框尺寸"
              "与券资格待确认（不按先到先得/混合包围盒判定）")
        return None
    if pcb_seg_total > 1:
        _warn(warnings, pcb_docs[0]["path"], 0,
              f"工程含 {pcb_seg_total} 个 PCB 文档段，未明确选板；板框尺寸"
              "与券资格待确认（不按先到先得/混合包围盒判定）")
        return None
    for doc in docs:
        if doc["kind"] != "pcb":
            continue
        if doc.get("outline_parse_error"):
            _warn(warnings, doc["path"], 0,
                  "板框相关 POLY 记录存在解析失败（语法/非有限数），"
                  "不能忽略坏行后用局部尺寸判绿，板框尺寸待确认")
            return None
        is_epru2 = doc.get("format") == "epru2-log"
        doc_pts = []
        path_pts_list = []
        saw_outline = False
        bad = False
        outline_geom_count = 0
        single_r_dims = None
        single_r_errors = None
        for r in doc_pcb_records.get(id(doc), doc["_records"]):
            inn = r["inner"] or {}
            if not inn:
                continue
            # v1.53：LAYER/LAYER_PHYS 等定义类记录的 layerId 是层号，
            # 不是板框对象；PAD/VIA/ATTR 等也不参与板框非 POLY 冲突。
            if r["type"] in ("LAYER", "LAYER_PHYS", "DOCHEAD", "CANVAS",
                             "COMPONENT", "ATTR", "TEXT", "NET",
                             "PAD_NET", "META", "PAD", "VIA", "PIN",
                             "WIRE", "NETLABEL", "RULE_SELECTOR",
                             "DIFFER_ENTAIL"):
                continue
            layer = inn.get("layerId")
            ptype = str(inn.get("polyType") or "").strip().upper()
            if is_epru2:
                match = ptype == "BOARD_OUTLINE" or \
                    layer in (BOARD_OUTLINE_LAYER_ID, "11")
            else:
                match = ptype == "BOARD_OUTLINE" or \
                    layer in (7, 11, "7", "11")
            if not match:
                continue
            saw_outline = True
            if r["type"] != "POLY":
                # v1.46：板框层上的 ARC/LINE 等非 POLY 记录不能静默
                # 忽略；极值未展开，统一灰灯待确认。
                _warn(warnings, doc["path"], r["line_no"],
                      f"板框层/类型为 {r['type']} 非 POLY（ARC/LINE 等"
                      "极值未展开），板框尺寸待确认")
                bad = True
                continue
            raw = inn.get("path")
            if not _outline_path_arc_free(raw):
                _warn(warnings, doc["path"], r["line_no"],
                      "板框含 ARC 圆弧未完整展开极值，板框尺寸待确认")
                bad = True
                continue
            is_rect = isinstance(raw, list) and bool(raw) \
                and isinstance(raw[0], str) \
                and raw[0].strip().upper() == "R"
            is_point_poly = (isinstance(raw, list) and bool(raw)
                             and isinstance(raw[0], (list, tuple, dict)))
            pts = _path_points(raw)
            if not pts:
                if is_rect:
                    reason = "板框 R 矩形参数无效或圆角极值待核对"
                elif is_point_poly:
                    reason = "板框点列无法识别，仅支持两个有限坐标的 [x,y] 或仅含 x、y 的对象"
                else:
                    reason = "找到板框 POLY 但 path 形状无法识别"
                _warn(warnings, doc["path"], r["line_no"],
                      reason + "，板框尺寸待确认")
                bad = True
                continue
            # 点列表 [[x,y],...]/[{x,y},...] 按多边形闭合约定（>=3 点）；
            # 扁平 L 命令路径须显式闭合/成链，单线 open 不接受。
            if is_point_poly:
                if len(raw) < 3:
                    _warn(warnings, doc["path"], r["line_no"],
                          "板框点列不足 3 点，不能构成闭合轮廓，板框尺寸待确认")
                    bad = True
                    continue
                if pts[-1] != pts[0]:
                    pts.append(pts[0])  # 点列隐式闭合边也要查重
            # v1.52（dot 00:43）：R 矩形也纳入统一拓扑检查（闭合
            # 边集），R+R/R+L 重复、R 与 POLY 相交/重叠均保守灰。
            # 非 R 的开放多段轮廓不在此补首点（由端点配平验链）。
            if is_rect:
                topo_pts = list(pts)
                if len(topo_pts) >= 3 and topo_pts[0] != topo_pts[-1]:
                    topo_pts.append(topo_pts[0])
                path_pts_list.append(topo_pts)
            else:
                path_pts_list.append(pts)
            outline_geom_count += 1
            if is_rect and outline_geom_count == 1:
                try:
                    rw, rh = float(raw[3]), float(raw[4])
                    rrot = float(raw[5]) % 360 if len(raw) >= 6 else 0.0
                except (TypeError, ValueError, IndexError):
                    rw = rh = rrot = None
                if rw is not None and math.isfinite(rw) and \
                        math.isfinite(rh) and math.isfinite(rrot):
                    rmod = rrot % 360
                    if rmod in (0.0, 180.0):
                        single_r_dims = (rw, rh)
                        single_r_errors = (0.0, 0.0)
                    elif rmod in (90.0, 270.0):
                        single_r_dims = (rh, rw)
                        single_r_errors = (0.0, 0.0)
                    else:
                        rad = math.radians(rrot)
                        c, s = abs(math.cos(rad)), abs(math.sin(rad))
                        # v1.54：旋转矩形解析极值，避免大偏置坐标相消；
                        # 90/270 用精确边长互换；v1.59 非正交角给误差界，
                        # 临界阈值附近由规则/券保守转灰。
                        single_r_dims = (rw * c + rh * s,
                                         rw * s + rh * c)
                        single_r_errors = (
                            1e-6 * max(1.0, single_r_dims[0] * MIL_TO_MM),
                            1e-6 * max(1.0, single_r_dims[1] * MIL_TO_MM))
            doc_pts.extend(pts)
        if bad:
            return None
        if not saw_outline:
            continue
        if not doc_pts:
            return None
        problem = _outline_chain_error(path_pts_list)
        if problem:
            _warn(warnings, doc["path"], 0,
                  problem + "，不能作为制造尺寸或券资格依据，"
                  "板框尺寸待确认")
            return None
        xs, ys = [p[0] for p in doc_pts], [p[1] for p in doc_pts]
        if outline_geom_count == 1 and single_r_dims is not None:
            w_mil, h_mil = single_r_dims
        else:
            w_mil, h_mil = max(xs) - min(xs), max(ys) - min(ys)
        if not (math.isfinite(w_mil) and math.isfinite(h_mil)):
            _warn(warnings, doc["path"], 0,
                  "板框坐标跨度溢出/非有限，不能存为尺寸，板框尺寸待确认")
            return None
        if w_mil <= 0 or h_mil <= 0:
            _warn(warnings, doc["path"], 0,
                  "板框宽或高为 0（共线/退化轮廓），板框尺寸待确认")
            return None
        max_abs = max(max(abs(v) for v in xs), max(abs(v) for v in ys))
        if max_abs > 1e10 * max(1.0, w_mil, h_mil):
            _warn(warnings, doc["path"], 0,
                  "板框坐标偏置过大导致有效位不足，板框尺寸待确认")
            return None
        w_exact, h_exact = w_mil * MIL_TO_MM, h_mil * MIL_TO_MM
        if not (math.isfinite(w_exact) and math.isfinite(h_exact)):
            _warn(warnings, doc["path"], 0,
                  "板框尺寸换算溢出，板框尺寸待确认")
            return None
        err_w, err_h = (single_r_errors
                        if outline_geom_count == 1 and
                        single_r_errors is not None else (0.0, 0.0))
        return {"width_mm": round(w_exact, 3),
                "height_mm": round(h_exact, 3),
                "width_mm_exact": w_exact, "height_mm_exact": h_exact,
                "width_error_mm": err_w, "height_error_mm": err_h,
                "width_mil": w_mil, "height_mil": h_mil,
                "source_document": doc["path"],
                "method": "闭合 BOARD_OUTLINE POLY/R 矩形中心线包围盒"
                          "（mil→mm），未扣线宽"}
    return None


def _native_keyed_id(rec):
    """native 复合 id：header id 是 JSON 数组字符串（dot 01:30
    定版），如 ["PAD_NET",元件id,引脚号,局部padId]、
    ["NET",网络名]、["LAYER_PHYS",层号]。形态不符返回 None，
    不把复合 id 当普通 id 猜。"""
    rid = rec.get("id")
    if not isinstance(rid, str) or not rid.startswith("["):
        return None
    try:
        key = _loads(rid)
    except (ValueError, TypeError, RecursionError):
        return None
    if isinstance(key, list) and key and key[0] == rec.get("type"):
        return key
    return None


def _native_layer_code(rec, inner):
    key = _native_keyed_id(rec)
    if key and len(key) >= 2 and isinstance(key[1], int) \
            and not isinstance(key[1], bool):
        return key[1]
    lid = inner.get("layerId")
    return lid if isinstance(lid, int) \
        and not isinstance(lid, bool) else None


def _layer_candidates(docs):
    phys_codes, phys_anon, used_codes = set(), 0, set()
    for doc in docs:
        if doc["kind"] != "pcb":
            continue
        for r in doc["_records"]:
            inner = r["inner"] or {}
            disabled = any(inner.get(k) is False
                           for k in ("use", "used", "enabled"))
            if r["type"] == "LAYER_PHYS" and not disabled:
                # v0.52 dot 01:30：material 不是判据（X86 外层
                # "Outer layer thickness 1oz"、内层空字符串）；
                # 铜层代码 + 正厚度（或旧 material=COPPER 兼容）
                # 才计物理铜层候选，零厚度占位不计。禁用模板层
                # use:false 不计（v0.39）。
                code = _native_layer_code(r, inner)
                thick = inner.get("thickness")
                mat = str(inner.get("material", "")).upper()
                if mat == "COPPER" or (_is_num(thick) and thick > 0
                        and code in COPPER_LAYER_CODES_KNOWN
                        and "FR4" not in mat.replace("-", "")):
                    if code is not None:
                        phys_codes.add(code)
                    else:
                        phys_anon += 1
            lid = _native_layer_code(r, inner) \
                if r["type"] in ("LAYER", "LAYER_PHYS") \
                else inner.get("layerId")
            # v0.42 dot 复跑：LAYER 模板 use:false 同样不计入
            # used_codes（v0.39 只过滤了 LAYER_PHYS）；隐藏但
            # 启用的内层（visible/show:false、use 未禁用）仍算，
            # 故只看 use/used/enabled，不看可见性字段。
            if r["type"] in ("LAYER", "LAYER_PHYS") and disabled:
                continue
            if isinstance(lid, int) and not isinstance(lid, bool) \
                    and lid in COPPER_LAYER_CODES_KNOWN:
                used_codes.add(lid)
    return {"layer_phys_copper_count":
            (len(phys_codes) + phys_anon) or None,
            "layer_phys_copper_codes": sorted(phys_codes) or None,
            "copper_layer_codes_used": sorted(used_codes) or None}


def _doc_segments(doc):
    """按 DOCHEAD 把 legacy 文档拆段（v0.53，dot 02:00）。

    每段 {uuid, doc_type, path, records}；首个 DOCHEAD 之前
    的记录自成一段（uuid/doc_type 为 None）。FOOTPRINT/
    DEVICE 段靠 DOCHEAD.uuid 被 ATTR Footprint/Device 值
    引用，局部 PAD 只在所属封装段内按 id 查，禁止裸 id
    跨封装查找/去重（实测 26 个裸 id 跨封装复用）。
    """
    segments = []
    current = {"uuid": None, "doc_type": None,
               "path": doc["path"], "records": []}
    segments.append(current)
    for r in doc.get("_records") or []:
        if r["type"] == "DOCHEAD":
            inner = r.get("inner") or {}
            current = {"uuid": inner.get("uuid"),
                       "doc_type": inner.get("docType"),
                       "path": doc["path"], "records": []}
            segments.append(current)
        current["records"].append(r)
    return [s for s in segments if s["records"]]


def _segment_is_pcb(segment):
    """段是否按 PCB 处理：docType 缺失按旧行为处理（单文档
    工程无 DOCHEAD 时不丢记录），明确非 PCB（FOOTPRINT/
    DEVICE 等）不进 PCB 的 NET/PAD_NET/LAYER 计数。"""
    dt = segment.get("doc_type")
    return dt is None or str(dt).upper() == "PCB"


def _native_pad_geometry(comp_inner, local):
    """FOOTPRINT 局部 PAD -> 板上全局几何（dot 02:00 定版）。

    底层（layer 2）：先镜像 Y 再 CCW 旋转，
    (dx,dy)=R_CCW(angle)·(u,-v)，pad 角=(angle-β) mod 360，
    72×92 真板 184/184 中心误差 ≤0.1mil（不镜像仅
    124/184、最大 700mil）。顶层（layer 1）无镜像
    (dx,dy)=R_CCW(angle)·(u,v)，pad 角=(angle+β) mod 360，
    旧 400×100 顶层 40/40（全 0°）验证；顶层非零角、
    底层非 0/90/270°、specialPad、非 ROUND 孔、大
    padOffset 均未实证，标 unverified 标记不假绿。
    字段缺失/层不是 1/2 返回 (None, 原因)，不猜默认值。
    坐标/尺寸单位 mil（1mil=0.0254mm，dot 定版）。
    """
    def num(*vals):
        for v in vals:
            if _is_num(v):
                return float(v)
        return None

    x = num(comp_inner.get("x"), comp_inner.get("positionX"))
    y = num(comp_inner.get("y"), comp_inner.get("positionY"))
    angle = num(comp_inner.get("angle"),
                comp_inner.get("rotation"))
    layer = comp_inner.get("layerId", comp_inner.get("layer"))
    if not (isinstance(layer, int) and not isinstance(layer, bool)):
        layer = int(layer) if _is_num(layer) \
            and float(layer) == int(layer) else None
    u, v = num(local.get("centerX")), num(local.get("centerY"))
    beta = num(local.get("padAngle"))
    if None in (x, y, angle, u, v, beta) or layer not in (1, 2):
        return None, "component/pad 几何字段缺失或层不是 1/2"
    flags = []
    if layer == 2:
        uu, vv = u, -v
        pad_angle = (angle - beta) % 360
        if angle % 360 not in (0.0, 90.0, 270.0):
            flags.append("bottom_angle_unverified")
    else:
        uu, vv = u, v
        pad_angle = (angle + beta) % 360
        if angle % 360 != 0.0:
            flags.append("top_nonzero_angle_unverified")
    rad = math.radians(angle)
    dx = uu * math.cos(rad) - vv * math.sin(rad)
    dy = uu * math.sin(rad) + vv * math.cos(rad)
    # 0/90/270° 时浮点残差归零，避免 -0.0/1e-13 进报告
    dx = round(dx, 6) + 0.0
    dy = round(dy, 6) + 0.0
    default = local.get("defaultPad") \
        if isinstance(local.get("defaultPad"), dict) else {}
    hole = local.get("hole") \
        if isinstance(local.get("hole"), dict) else {}
    shape = default.get("padType")
    hole_type = hole.get("holeType")
    if local.get("specialPad"):
        flags.append("special_pad_unverified")
    if hole_type is not None \
            and str(hole_type).upper() != "ROUND":
        flags.append("hole_type_unverified")
    offsets = [abs(float(local[k])) for k in
               ("padOffsetX", "padOffsetY") if _is_num(local.get(k))]
    if offsets and max(offsets) > 0.01:
        # 实测最大 offset 0.01mil，变换公式未定版
        flags.append("pad_offset_unverified")
    # v1.73/v1.75（dot 21:07/21:35）：元件所在侧、本地层与有效物理层
    # 分开记录。本地 layerId=12 为 MULTI 贯穿；本地 layerId=1 是封装
    # 本地顶面，装在底层时随装配镜像映射到 Board Bottom（2），不能
    # 仍记 Top；本地 layerId=2 映射待证，保留元件侧并打 unverified；
    # 缺失/非法本地层也打 flag，不让下游误当确定铜层。
    local_layer = local.get("layerId")
    raw_layer = local_layer if (
        isinstance(local_layer, int) and not isinstance(local_layer, bool)
        and local_layer in (1, 2, 12)) else None
    if raw_layer == 12:
        effective_layer, layer_source = 12, "local_layerId"
    elif raw_layer == 1:
        if layer == 2:
            effective_layer, layer_source = 2, "local_layerId_mirrored"
        else:
            effective_layer, layer_source = 1, "local_layerId"
    elif raw_layer == 2:
        effective_layer, layer_source = layer, "local_layer2_unverified"
        flags.append("pad_local_layer2_unverified")
    else:
        effective_layer, layer_source = layer, "component_layer_fallback"
        flags.append("pad_layer_from_component")
    out = {
        "x_mil": round(x + dx, 6), "y_mil": round(y + dy, 6),
        "x_mm": round((x + dx) * MIL_TO_MM, 6),
        "y_mm": round((y + dy) * MIL_TO_MM, 6),
        "angle": pad_angle, "layer_code": effective_layer,
        "layer": _layer_name(effective_layer),
        "component_layer_code": layer,
        "component_layer": _layer_name(layer),
        "pad_layer_code": raw_layer,
        "pad_layer_source": layer_source,
        "shape": shape if isinstance(shape, str) else None,
        "hole_type": hole_type if isinstance(hole_type, str)
        else None,
        "plated": local.get("plated")
        if isinstance(local.get("plated"), bool) else None,
        "layout": "native-footprint-instance",
        "geometry_unverified": flags,
    }
    for src, dst in (("width", "pad_width_mm"),
                     ("height", "pad_height_mm")):
        if _is_num(default.get(src)) and default[src] > 0:
            out[dst] = round(float(default[src]) * MIL_TO_MM, 6)
    if str(hole_type).upper() == "ROUND" \
            and _is_num(hole.get("width")) \
            and _is_num(hole.get("height")) \
            and hole["width"] > 0 \
            and hole["width"] == hole["height"]:
        out["hole_diameter_mm"] = round(
            float(hole["width"]) * MIL_TO_MM, 6)
    return out, None


def _device_pad_geometry(component, pad):
    """仅接受已对照过的顶层零度矩形贴片或圆钻通孔焊盘。"""
    shape, hole = pad.get("defaultPad"), pad.get("hole")
    if (pad.get("padType") != "NORMAL" or pad.get("specialPad") != []
            or "unit" in pad or "hole" not in pad or type(pad.get("layerId")) is not int
            or _cf_safe_num(pad.get("padAngle")) != 0
            or any(_cf_safe_num(pad.get(k)) is None for k in
                   ("centerX", "centerY", "padOffsetX", "padOffsetY"))
            or not isinstance(shape, dict)
            or shape.get("padType") not in ("RECT", "ELLIPSE")
            or any((_cf_safe_num(shape.get(k)) or 0) <= 0 for k in ("width", "height"))):
        return None
    if hole is None:
        if pad["layerId"] != 1 or shape["padType"] != "RECT":
            return None
    elif (pad["layerId"] != 12 or pad.get("plated") is not True
          or not isinstance(hole, dict) or hole.get("holeType") != "ROUND"
          or pad["padOffsetX"] or pad["padOffsetY"]
          or not 0 < (_cf_safe_num(hole.get("width")) or 0) == _cf_safe_num(hole.get("height"))
          or hole["width"] >= min(shape["width"], shape["height"])):
        return None
    geometry, _ = _native_pad_geometry(component, pad)
    if (geometry and not geometry["geometry_unverified"]
            and geometry.get("pad_width_mm") and geometry.get("pad_height_mm")
            and (hole is None or geometry.get("hole_diameter_mm"))):
        return geometry
    return None


def _device_pad_instances(records, library_segment):
    """单板 epru2 的缺省封装旁证，仅补实例焊盘，不改组件声明。

    TMDevice.attributes 是自由属性表。只有实例没有显式封装、唯一
    Device → META.Footprint → FOOTPRINT 且四段 PAD_NET 和库 PAD
    全量一一相符时才使用。限 SimpleFOC v4 飞针及铜层核过的形态。
    """
    def identifier(value):
        return isinstance(value, str) and value and value == value.strip()

    def field_key(key):
        return re.sub(r"[\s_-]+", "", _canonical_id_text(key)).lower()

    ref_keys = {field_key(k) for k in (*_CF_TEXT_KEYS["footprint_ref"],
                *_CF_TEXT_KEYS["footprint_name"], "footprints", "device",
                "devices", "deviceid", "deviceuuid")}
    override_keys = ref_keys | {"unit"} | {
        field_key(k) for keys in (*_CF_NUM_KEYS.values(), _CF_LAYER_KEYS) for k in keys}

    def has_override(body):
        # 替代位置字段或嵌入属性与标准声明并存时，不替调用方选择。
        for key, value in body.items():
            if key in ("layerId", "x", "y", "angle"):
                continue
            k = field_key(key)
            if k in override_keys:
                return True
            if k in ("attrs", "attributes", "attrsmap") and (
                    not isinstance(value, dict) or any(
                        field_key(a) in override_keys for a in value)):
                return True
        return False

    components, devices, bindings, blocked = {}, {}, {}, set()
    for r in records:
        body = r.get("inner") or {}
        if r["type"] == "COMPONENT":
            cid = r.get("id")
            if not identifier(cid):
                return {}
            if (has_override(body)
                    or type(body.get("layerId")) is not int or body["layerId"] != 1
                    or _cf_safe_num(body.get("angle")) != 0
                    or any(_cf_safe_num(body.get(k)) is None for k in ("x", "y"))):
                blocked.add(cid)
            components[cid] = body
        elif r["type"] == "ATTR":
            cid, key = body.get("parentId"), body.get("key")
            if not isinstance(key, str) or not identifier(cid):
                return {}
            if key == "Device" and cid not in devices and identifier(r.get("id")):
                devices[cid] = body.get("value")
            elif field_key(key) in override_keys:
                # 包括空值、坏引用、大小写变体及多个活跃 Device。
                blocked.add(cid)
        elif r["type"] == "PAD_NET":
            key = _native_keyed_id(r)
            if not key or len(key) < 2 or not identifier(key[1]):
                return {}
            cid = key[1]
            keys = bindings.setdefault(cid, set())
            if (len(key) != 4 or not all(map(identifier, key[2:]))
                    or any(k in body for k in ("componentId", "padNum", "padId"))
                    or not isinstance(body.get("padNet"), str)
                    or (key[2], key[3]) in keys):
                blocked.add(cid)
            else:
                keys.add((key[2], key[3]))

    # 同一器件/封装可被很多实例引用，每段只索引一次。
    defaults, libraries, result = {}, {}, {}
    for cid, keys in bindings.items():
        device = devices.get(cid)
        if cid in blocked or cid not in components or not identifier(device):
            continue
        if device not in defaults:
            seg, _ = library_segment(device, "DEVICE")
            meta = [r for r in seg["records"] if r["type"] == "META"] if seg else []
            attrs = (meta[0]["inner"] or {}).get("attributes") if (
                len(meta) == 1 and meta[0].get("id") == "META") else None
            defaults[device] = None
            if isinstance(attrs, dict) and not any(
                    k != "Footprint" and field_key(k) in ref_keys for k in attrs):
                defaults[device] = attrs.get("Footprint")
        fp = defaults[device]
        if not identifier(fp):
            continue
        if fp not in libraries:
            seg, _ = library_segment(fp, "FOOTPRINT")
            pads = {}
            for r in seg["records"] if seg else ():
                if r["type"] != "PAD":
                    continue
                p, pid = r.get("inner") or {}, r.get("id")
                num = p.get("num")
                if not identifier(num) or not identifier(pid) or (num, pid) in pads:
                    pads.clear()
                    break
                pads[num, pid] = p
            libraries[fp] = pads
        pads = libraries[fp]
        if not keys or keys != pads.keys():
            continue
        instance = {}
        for (num, pid), p in pads.items():
            geometry = _device_pad_geometry(components[cid], p)
            if geometry is None:
                break
            instance[cid, num, pid] = dict(geometry, footprint_source="device_meta",
                                            device_uuid=device, footprint_uuid=fp)
        else:
            result.update(instance)
    return result


# 只接受核对过的板级形态，额外的单位、坐标或镜像字段可能改变几何。
_BOARD_PAD_FIELDS = frozenset({
    "partitionId", "groupId", "netName", "layerId", "num", "centerX", "centerY",
    "padAngle", "hole", "defaultPad", "specialPad", "padOffsetX", "padOffsetY",
    "relativeAngle", "plated", "padType", "topSolderExpansion", "bottomSolderExpansion",
    "topPasteExpansion", "bottomPasteExpansion", "locked", "zIndex", "connectMode",
    "spokeSpace", "spokeWidth", "spokeAngle", "unusedInnerLayers", "padLen",
})


def _native_board_pad(record, doc):
    """单 PCB 的独立 TPcbPad，限 SimpleFOC v4 钻孔及铜层核对过的形态。

    TPcbPad / THoleDef 的长度单位为 mil。铜中心与钻孔中心分记，
    铜盘宽高保留局部方向。RECT.radius 的换算待核对，不提供圆形等效半径。
    """
    p, rid = record.get("inner"), record.get("id")
    if not isinstance(p, dict) or not isinstance(rid, str) or not rid.strip():
        return None
    shape, hole = p.get("defaultPad"), p.get("hole")
    if (not p.keys() <= _BOARD_PAD_FIELDS or _cf_safe_num(p.get("padLen", 0)) != 0
            or p.get("padType") != "NORMAL" or p.get("plated") is not True
            or type(p.get("layerId")) is not int or p["layerId"] != 12
            or p.get("specialPad") != [] or p.get("unusedInnerLayers", []) != []
            or type(p.get("groupId")) is not int or p["groupId"] != 0
            or p.get("partitionId", "") != "" or not isinstance(p.get("locked"), bool)
            or not isinstance(p.get("num"), str) or not p["num"].strip()
            or not isinstance(p.get("netName"), str)
            or _cf_safe_num(p.get("relativeAngle")) != 0
            or not isinstance(shape, dict) or not isinstance(hole, dict)
            or set(hole) != {"holeType", "width", "height"}):
        return None
    x, y, dx, dy, angle = (_cf_safe_num(p.get(k)) for k in
                           ("centerX", "centerY", "padOffsetX", "padOffsetY", "padAngle"))
    w, h, length, dia = (_cf_safe_num(obj.get(k)) for obj in (shape, hole)
                         for k in ("width", "height"))
    if (None in (x, y, dx, dy, angle, w, h, length, dia)
            or not 0 < dia <= length or _epru_mm(dia) <= 0
            or length + 2 * abs(dx) >= w or dia + 2 * abs(dy) >= h
            or _epru_mm(length) >= _epru_mm(w) or _epru_mm(dia) >= _epru_mm(h)):
        return None
    kind = hole["holeType"]
    if kind == "ROUND":
        if (angle != 90 or length != dia or shape.get("padType") != "RECT"
                or set(shape) != {"padType", "width", "height", "radius"}
                or (_cf_safe_num(shape["radius"]) or 0) <= 0):
            return None
        # 逆时针 90°，局部孔偏移 (dx, dy) 变为 (-dy, dx)。
        hx, hy = x - dy, y + dx
        extra = {"hole_diameter_mm": _epru_mm(dia),
                 "geometry_unverified": ["corner_radius_unverified"]}
    elif kind == "SLOT":
        if (angle != 0 or dx or dy or shape.get("padType") != "ELLIPSE"
                or set(shape) != {"padType", "width", "height"} or w != h
                or _epru_mm(length) <= _epru_mm(dia)):
            return None
        hx, hy = x, y
        half = (length - dia) / 2
        extra = {"slot_length_mm": _epru_mm(length), "slot_width_mm": _epru_mm(dia),
                 "slot_endpoints_mm": [[_epru_mm(x + delta), _epru_mm(y)]
                                       for delta in (-half, half)],
                 "geometry_unverified": []}
    else:
        return None
    return {"id": rid, "document": doc["path"], "pcb_uuid": doc["uuid"],
            "line_no": record["line_no"], "layout": "epru2-board-pad",
            "number": p["num"], "net": p["netName"].strip() or None,
            "layer_code": 12, "layer": _layer_name(12), "angle": angle,
            "x_mil": x, "y_mil": y, "x_mm": _epru_mm(x), "y_mm": _epru_mm(y),
            "shape": shape["padType"], "pad_width_mm": _epru_mm(w),
            "pad_height_mm": _epru_mm(h), "plated": True, "hole_type": kind,
            "hole_x_mm": _epru_mm(hx), "hole_y_mm": _epru_mm(hy),
            "hole_offset_units": [dx, dy], "hole_relative_angle": 0, **extra}


def _native_normal_via(record, doc):
    """TPcbVia（prodocs.lceda.cn/cn/format/primitives/pcb/via/）。

    仅接受 SimpleFOC v4 钻孔表核对过的 NORMAL 空规则形态。
    孔径与铜盘外径分开，保留原始 mil；不推断层数、填孔或盘中孔。
    """
    row = record.get("inner") or {}
    rid = record.get("id")
    group = row.get("groupId")
    if not isinstance(rid, str) or not rid.strip() \
            or row.get("viaType") != "NORMAL" or row.get("ruleName") != "" \
            or not isinstance(row.get("netName"), str) \
            or not isinstance(row.get("locked"), bool) \
            or not ((type(group) is int and group == 0)
                    or (isinstance(group, str) and group.strip())) \
            or any(k not in row or (row[k] is not None and _cf_safe_num(row[k]) is None)
                   for k in ("topSolderExpansion", "bottomSolderExpansion")) \
            or row.get("unusedInnerLayers", []) != [] \
            or any(k in row for k in ("layerId", "startLayer", "endLayer",
                                      "startLayerId", "endLayerId", "unit")):
        return None
    x, y, hole, pad = (_cf_safe_num(row.get(k)) for k in
                       ("centerX", "centerY", "holeDiameter", "viaDiameter"))
    if None in (x, y, hole, pad) or not 0 < hole < pad:
        return None
    hole_mm, pad_mm = _epru_mm(hole), _epru_mm(pad)
    if not 0 < hole_mm < pad_mm:
        return None
    return {"id": rid, "document": doc["path"], "pcb_uuid": doc["uuid"],
            "line_no": record["line_no"], "layout": "epru2-normal-via",
            "net": row["netName"].strip() or None,
            "x_mil": x, "y_mil": y, "x_mm": _epru_mm(x), "y_mm": _epru_mm(y),
            "hole_diameter_mil": hole, "pad_diameter_mil": pad,
            "hole_diameter_mm": hole_mm, "diameter_mm": hole_mm,
            "pad_diameter_mm": pad_mm, "layer_code": None, "layer": None,
            "rule_name": None, "via_span": {
                "declared": "through", "via_kind": "through", "rule_name": None,
                "start_layer_code": None, "end_layer_code": None,
                "span_unknown": False, "source": "native_normal_empty_rule"}}


_NATIVE_SUTURE_FIELDS = {
    "partitionId", "groupId", "netName", "ruleName", "centerX", "centerY",
    "holeDiameter", "viaDiameter", "viaType", "topSolderExpansion",
    "bottomSolderExpansion", "locked", "unusedInnerLayers",
}


def _native_suture_via(record, doc, exact_net_counts, center_counts):
    """Nominal board-local stitching-via geometry only.

    TPcbVia documents mil, distinct drill/pad diameters, and SUTURE as a
    purpose/type; its ruleName selects the layer span. Empty ruleName and
    unusedInnerLayers=[] cannot prove a manufactured through/plated hole
    in an arbitrary project. Do not reuse NORMAL's span authority.
    """
    row = record.get("inner") or {}
    rid = record.get("id")
    net = row.get("netName")
    if (set(row) != _NATIVE_SUTURE_FIELDS or row.get("viaType") != "SUTURE"
            or not isinstance(rid, str) or not re.fullmatch(r"[0-9a-f]{16}", rid)
            or type(row.get("groupId")) is not int or row["groupId"] != 0
            or row.get("partitionId") != "" or row.get("ruleName") != ""
            or not isinstance(net, str) or not net or net != net.strip()
            or exact_net_counts.get(net) != 1
            or row.get("locked") is not False
            or row.get("unusedInnerLayers") != []
            or row.get("topSolderExpansion") is not None
            or row.get("bottomSolderExpansion") is not None):
        return None
    x, y, hole, pad = (_cf_safe_num(row.get(k)) for k in
                       ("centerX", "centerY", "holeDiameter", "viaDiameter"))
    if None in (x, y, hole, pad) or not 0 < hole < pad:
        return None
    x_mm, y_mm, hole_mm, pad_mm = map(_epru_mm, (x, y, hole, pad))
    if (not 0 < hole_mm < pad_mm
            or center_counts.get((x_mm, y_mm)) != 1):
        return None
    return {"id": rid, "document": doc["path"], "pcb_uuid": doc["uuid"],
            "line_no": record["line_no"], "layout": "epru2-suture-via",
            "via_type": "SUTURE", "evidence_grade": "source_nominal_geometry_only",
            "source_unit": "mil", "net": net, "plated": None,
            "x_mil": x, "y_mil": y, "x_mm": x_mm, "y_mm": y_mm,
            "hole_diameter_mil": hole, "pad_diameter_mil": pad,
            "hole_diameter_mm": hole_mm, "diameter_mm": hole_mm,
            "pad_diameter_mm": pad_mm, "layer_code": None, "layer": None,
            "rule_name": None, "via_span": {
                "declared": "unknown", "via_kind": "unknown", "rule_name": None,
                "start_layer_code": None, "end_layer_code": None,
                "span_unknown": True, "source": "native_suture_empty_rule"}}


def _extract_native_bundle(docs, uuid_docs=None, *, clean_input=True):
    """native 旧日志格式 PCB 文档的 keyed 记录真提取（v0.52，
    dot 2026-12-30 01:30 / 9cc46ee 实板证据）：

    - NET header id ["NET",网络名]（名可数字开头/空/含 +$，
      不靠字母正则猜；body 不是 netName）；
    - PAD_NET 四段 id ["PAD_NET",元件id,引脚号,局部padId]
      或三段 id + body.padId，网络在 body.padNet（72×92
      真板 184/184 与官方网表零差；X86 混格式 6618 三段 +
      6527 四段）。同物理键同网合并保留行计数；同键不同网
      是迁移冲突（X86 428 键），不按 ticket/行序擅自认定
      权威——pin net 置 None + conflict 标记灰灯；父组件
      找不到（X86 4832 行）与 net 未声明（45 行）计数标记，
      不给出虚假完整网表，pins_complete 恒 false；
    - LAYER use=true 的铜层为逻辑启用；LAYER_PHYS 层号在
      header id[1]，material 不作判据（见 _layer_candidates）；
    - FOOTPRINT 局部 PAD 实例几何（v0.53，dot 02:00 /
      b190714）：ATTR Footprint 值指向 FOOTPRINT
      DOCHEAD.uuid、Device 值指向 DEVICE 段（META
      attributes.Footprint 独立核对，不一致不提取）；
      局部 PAD 只在指定封装段内按 id 查并核对 body.num，
      变换见 _native_pad_geometry（底层镜像 Y 后旋转，
      184/184 ≤0.1mil；顶层无镜像 40/40 全 0°）。找不到
      封装段/局部 PAD、num 对不上、几何字段缺失一律
      unresolved 计数灰灯，物理焊盘按（实例,局部 pad）
      识别，不用裸 id 去重。
    - PCB 段的独立 PAD 直接使用板坐标，既不加入封装母版，
      也不生成元件引脚。未支持的板级 PAD 仍计入分母。
    非 keyed 形态的 NET/PAD_NET/LAYER 仍按未提取 0/n 进
    分母（v0.48 口径不变）。"""
    bundle = {"pins": [], "pads": [], "vias": [], "nets": [], "extraction": {},
              "has_pcb_doc": False, "conflicts": 0,
              "orphan_rows": 0, "undeclared_rows": 0,
              "duplicate_rows": 0, "empty_net_pins": 0,
              "pad_geometry_unresolved": 0,
              "pad_geometry_unverified": 0,
              "device_footprint_mismatch": 0,
              "logical_enabled_copper_layers": set(),
              "physical_copper_codes": set(),
              "layer_phys_placeholder_count": 0,
              # v0.61 dot X86 native NET body / 规则记录
              "diff_tolerances": [], "net_classes": [],
              "rule_record_count": 0,
              "diff_tolerance_unassociated": 0,
              "diff_tolerance_malformed": 0,
              "net_body_field_unknown": 0}
    _rule_records = []

    def note(rtype, extracted):
        entry = bundle["extraction"].setdefault(
            rtype, {"extracted": 0, "total": 0})
        entry["total"] += 1
        if extracted:
            entry["extracted"] += 1

    net_map = {}

    def note_net(name, source, doc_path):
        if not name:
            return None
        entry = net_map.setdefault(name, {
            "name": name, "sources": set(), "documents": set(),
            "pad_count": 0, "trace_count": 0, "pin_count": 0})
        entry["sources"].add(source)
        entry["documents"].add(doc_path)
        return entry

    def note_net_body(entry, inner):
        """v0.61：native NET body 显式字段（dot X86 1393 NET
        实测含 netType/differentialName/isPositiveNet/
        equalLengthGroupName；234 成员=117 差分组正负极性，
        equalLengthGroupName 全 null）。防御性解析：类型不符
        记 net_body_fields_unknown 灰灯，不崩不猜；同网多条
        记录值冲突同样置 unknown，不按行序认定权威。"""
        if entry is None or not isinstance(inner, dict):
            return
        spec = (("differentialName", "differential_name", (str,)),
                ("equalLengthGroupName", "equal_length_group_name",
                 (str,)),
                ("netType", "net_type", (str, int)),
                ("isPositiveNet", "is_positive_net", (bool,)))
        unknown = entry.setdefault("net_body_fields_unknown", [])
        for src, dst, types in spec:
            if src not in inner:
                continue
            val = inner[src]
            if val is None:
                val = None
            elif isinstance(val, bool) and bool not in types:
                val = "unknown"
            elif isinstance(val, str):
                val = val.strip() or None
                if str not in types and val is not None:
                    val = "unknown"
            elif not isinstance(val, types):
                val = "unknown"
            if val == "unknown":
                if src not in unknown:
                    unknown.append(src)
                    bundle["net_body_field_unknown"] += 1
                entry.pop(dst, None)
                continue
            if dst in entry and entry[dst] != val:
                if src not in unknown:
                    unknown.append(src)
                    bundle["net_body_field_unknown"] += 1
                entry.pop(dst, None)
            elif src not in unknown:
                entry[dst] = val
        if not unknown:
            entry.pop("net_body_fields_unknown", None)

    # 全部 legacy 文档的 DOCHEAD 段索引（FOOTPRINT/DEVICE
    # 段可能与 PCB 同文件嵌入，也可能独立文档）；同 uuid
    # 多段视为冲突，引用它的 pin 几何不提取（灰灯）。
    segment_by_uuid = {}
    duplicate_uuids = set()
    for any_doc in (uuid_docs if uuid_docs is not None else docs):
        if any_doc.get("format") == "epru-array":
            # 旧 array DOCHEAD uuid 纳入全格式冲突索引，但不混入
            # 旧/新日志的封装段查找表（其记录字段形态不同）。
            segs = []
            for ar in any_doc.get("_array_records") or []:
                if ar.get("type") != "DOCHEAD":
                    continue
                obj = ar.get("dict") or {}
                u = obj.get("uuid") or obj.get("UUID")
                if isinstance(u, str) and u.strip():
                    segs.append({"uuid": u, "doc_type":
                                 obj.get("docType") or obj.get("doc_type"),
                                 "records": []})
            if not segs and isinstance(any_doc.get("uuid"), str) \
                    and any_doc["uuid"].strip():
                segs.append({"uuid": any_doc["uuid"],
                             "doc_type": any_doc.get("doc_type"),
                             "records": []})
            for segment in segs:
                segment["strict_json_errors"] = int(
                    any_doc.get("strict_json_errors") or 0)
                segment["binding_parse_errors"] = int(
                    any_doc.get("binding_parse_errors") or 0)
                uuid = segment["uuid"]
                if uuid in segment_by_uuid:
                    duplicate_uuids.add(uuid)
                else:
                    segment_by_uuid[uuid] = segment
            continue
        for segment in _doc_segments(any_doc):
            segment["strict_json_errors"] = int(
                any_doc.get("strict_json_errors") or 0)
            segment["binding_parse_errors"] = int(
                any_doc.get("binding_parse_errors") or 0)
            uuid = segment.get("uuid")
            if not isinstance(uuid, str) or not uuid:
                continue
            if uuid in segment_by_uuid:
                duplicate_uuids.add(uuid)
            else:
                segment_by_uuid[uuid] = segment

    def library_segment(uuid, role):
        # UUID 必须在全部文档中唯一，且 DOCHEAD 类型与引用角色相符。
        # 先查冲突再查类型，避免从同 UUID 的多个段中挑一个匹配的。
        if not isinstance(uuid, str) or not uuid.strip():
            return None, f"ATTR {role.title()} 引用缺失"
        if uuid in duplicate_uuids:
            return None, f"{role} uuid 多段冲突"
        segment = segment_by_uuid.get(uuid)
        if segment is None:
            return None, f"{role} 段找不到"
        if segment["doc_type"] != role:
            return None, f"{role} 段 DOCHEAD.docType 缺失或不匹配"
        return segment, None

    # 板级 PAD/VIA 会参与几何配对。跨成员、跨格式或多段未选板时
    # 不得把不同 PCB 的局部坐标放进同一个平面。
    all_docs = uuid_docs if uuid_docs is not None else docs
    single_pcb = sum(d["kind"] == "pcb" for d in all_docs) == 1
    for doc in docs:
        if doc["kind"] != "pcb":
            continue
        records = [r for segment in _doc_segments(doc)
                   if _segment_is_pcb(segment)
                   for r in segment["records"]]
        if not records:
            continue
        bundle["has_pcb_doc"] = True
        single_epru2 = (single_pcb and doc.get("format") == "epru2-log"
                        and doc.get("doc_type") == "PCB"
                        and isinstance(doc.get("uuid"), str) and doc["uuid"].strip()
                        and doc["uuid"] not in duplicate_uuids
                        and not doc.get("bad_lines") and not doc.get("truncated")
                        and doc["resolved_counts"].get("DOCHEAD") == 1)
        # 板级 PAD 与缺省封装只在完整快照中提取，避免坏行、混合
        # 格式或修改/删除历史掩盖几何和显式引用。
        device_pads = {}
        clean_snapshot = clean_input and single_epru2 and all(
                d.get("format") == "epru2-log" and not d.get("warnings")
                and not d.get("truncated") and not d.get("superseded_records")
                and not d.get("deleted_records") for d in all_docs)
        if clean_snapshot:
            device_pads = _device_pad_instances(records, library_segment)
        comp_inner = {str(r.get("id")): (r.get("inner") or {})
                      for r in records
                      if r["type"] == "COMPONENT"
                      and r.get("id") is not None}
        comp_ids = set(comp_inner)
        attrs_by_parent = _attr_map({"_records": records})
        # v1.47（dot Q70）：同实例同 key 多个不同活跃 ATTR ID
        # 不能后写胜；保留值集合并阻断冲突绑定（同 ID 高 ticket
        # 已由 resolve_records 归约，不误拦合法更新）。
        attr_values = {}
        for r in records:
            if r["type"] != "ATTR" or not r.get("inner"):
                continue
            inner = r["inner"]
            pid_a, key_a = inner.get("parentId"), inner.get("key")
            if pid_a is None or not isinstance(key_a, str):
                continue
            attr_values.setdefault((str(pid_a), key_a.lower()), set()).add(
                repr(inner.get("value")))
        attr_conflicts = {k for k, vals in attr_values.items()
                          if len(vals) > 1}
        doc_strict_error = bool(doc.get("strict_json_errors")) or \
            bool(doc.get("binding_parse_errors"))
        designators = {}
        for pid, attrs in attrs_by_parent.items():
            if (str(pid), "designator") in attr_conflicts:
                continue
            des = _first_attr(attrs, ["Designator"])
            if des:
                designators[pid] = des
        declared = set()
        for r in records:
            if r["type"] != "NET":
                continue
            key = _native_keyed_id(r)
            ok = bool(key) and len(key) >= 2 \
                and isinstance(key[1], str)
            note("NET", ok)
            if ok:
                declared.add(key[1].strip())
                entry = note_net(key[1].strip(), "NET", doc["path"])
                note_net_body(entry, r.get("inner") or {})
        for r in records:
            if r["type"] in ("RULE_SELECTOR", "DIFFER_ENTAIL"):
                bundle["rule_record_count"] += 1
                if len(_rule_records) < 10000:
                    _rule_records.append(
                        (r["type"], r.get("inner") or {}))
        # SUTURE is only supported for the corroborated snapshot shape.
        # Unrelated deleted PCB records are allowed, but changed/deleted VIA
        # records, any superseded identities, or ambiguous centers are not
        # used to invent additional physical vias. Existing NORMAL logic is
        # untouched.
        suture_scope = (clean_input and single_epru2
                        and not doc.get("superseded_records")
                        and doc["record_counts"].get("VIA")
                        == doc["resolved_counts"].get("VIA"))
        suture_nets, suture_centers = {}, {}
        if suture_scope:
            for r in records:
                if r["type"] == "NET":
                    key = _native_keyed_id(r)
                    if (key and len(key) == 2 and isinstance(key[1], str)
                            and key[1] and key[1] == key[1].strip()):
                        suture_nets[key[1]] = suture_nets.get(key[1], 0) + 1
                elif r["type"] == "VIA":
                    inner = r.get("inner") or {}
                    x, y = (_cf_safe_num(inner.get(k)) for k in ("centerX", "centerY"))
                    if x is not None and y is not None:
                        center = (_epru_mm(x), _epru_mm(y))
                        suture_centers[center] = suture_centers.get(center, 0) + 1
        groups = {}
        for r in records:
            inner = r["inner"] or {}
            if r["type"] == "PAD":
                pad = _native_board_pad(r, doc) if clean_snapshot else None
                note("PAD", pad is not None)
                if pad is not None:
                    bundle["pads"].append(pad)
                    net = note_net(pad["net"], "PAD", doc["path"])
                    if net is not None:
                        net["pad_count"] += 1
                continue
            if r["type"] == "VIA":
                via = _native_normal_via(r, doc) if single_epru2 else None
                if via is None and suture_scope and inner.get("viaType") == "SUTURE":
                    via = _native_suture_via(r, doc, suture_nets, suture_centers)
                note("VIA", via is not None)
                if via is not None:
                    bundle["vias"].append(via)
                continue
            if r["type"] in ("LAYER", "LAYER_PHYS"):
                code = _native_layer_code(r, inner)
                note(r["type"], code is not None)
                if code is None or code not in COPPER_LAYER_CODES_KNOWN:
                    continue
                disabled = any(inner.get(k) is False
                               for k in ("use", "used", "enabled"))
                if r["type"] == "LAYER":
                    if inner.get("use") is True and not disabled:
                        bundle["logical_enabled_copper_layers"].add(code)
                elif not disabled:
                    thick = inner.get("thickness")
                    mat = str(inner.get("material", "")).upper()
                    if mat == "COPPER" or (_is_num(thick)
                            and thick > 0
                            and "FR4" not in mat.replace("-", "")):
                        bundle["physical_copper_codes"].add(code)
                    elif "thickness" in inner:
                        bundle["layer_phys_placeholder_count"] += 1
                continue
            if r["type"] != "PAD_NET":
                continue
            key = _native_keyed_id(r)
            pad_id = None
            if key and len(key) >= 4:
                pad_id = key[3]
            elif key and len(key) == 3:
                pad_id = inner.get("padId")
            ok = bool(key) and len(key) in (3, 4) \
                and key[1] is not None and pad_id is not None \
                and "padNet" in inner \
                and (isinstance(inner["padNet"], str)
                     or inner["padNet"] is None)
            note("PAD_NET", ok)
            if not ok:
                continue
            comp_id, pin = str(key[1]), str(key[2])
            raw_net = inner["padNet"]
            net = raw_net.strip() if isinstance(raw_net, str) \
                and raw_net.strip() else None
            if comp_id not in comp_ids:
                bundle["orphan_rows"] += 1
            if net and declared and net not in declared:
                bundle["undeclared_rows"] += 1
            groups.setdefault((comp_id, pin, str(pad_id)), []).append(
                {"net": net, "pad_id": pad_id})
        for (comp_id, pin, _pad_key), rows in sorted(groups.items()):
            nets = {row["net"] for row in rows}
            bundle["duplicate_rows"] += len(rows) - 1
            entry = {
                "component_id": comp_id,
                "designator": designators.get(comp_id),
                "pin": pin, "pad_id": rows[0]["pad_id"],
                "document": doc["path"], "layout": "native-keyed",
                "source_rows": len(rows),
                "orphan_component": comp_id not in comp_ids}
            if len(nets) > 1:
                # 迁移冲突：不认定任一行为权威，灰灯待官方
                # 网表对照（dot：四段 ticket 较新也不擅自放行）
                bundle["conflicts"] += 1
                entry.update({"net": None, "conflict": True,
                              "conflict_nets": sorted(
                                  n for n in nets if n)})
            else:
                net = rows[0]["net"]
                entry["net"] = net
                if net is None:
                    bundle["empty_net_pins"] += 1
                else:
                    note_net(net, "PAD_NET", doc["path"])
                    net_map[net]["pin_count"] += 1
            bundle["pins"].append(entry)
            # v0.53 封装实例焊盘几何 join（dot 02:00）
            attrs = attrs_by_parent.get(comp_id, {})
            footprint_uuid = attrs.get("Footprint")
            geometry, device_seg = None, None
            if doc_strict_error:
                reason = ("文档含重复 JSON 键/严格解析失败，"
                          "焊盘几何待确认")
            elif (comp_id, "footprint") in attr_conflicts:
                reason = "同实例多个活跃 ATTR Footprint 引用冲突"
            elif (comp_id, pin, _pad_key) in device_pads:
                geometry = device_pads[comp_id, pin, _pad_key]
                footprint_uuid = geometry["footprint_uuid"]
                entry["footprint_source"] = geometry["footprint_source"]
                reason = None
            else:
                segment, reason = library_segment(footprint_uuid, "FOOTPRINT")
                if comp_id not in comp_inner:
                    reason = "父组件找不到"
                elif reason is None and (comp_id, "device") in attr_conflicts:
                    reason = "同实例多个活跃 ATTR Device 引用冲突"
                elif reason is None and segment is not None \
                        and (segment.get("strict_json_errors") or
                             segment.get("binding_parse_errors")):
                    reason = ("FOOTPRINT 文档含重复 JSON 键/严格解析失败，"
                              "焊盘几何待确认")
                elif reason is None and "Device" in attrs:
                    # 显式 Device 引用必须可核对，不能跳过坏引用继续算坐标。
                    device_seg, reason = library_segment(
                        attrs["Device"], "DEVICE")
                    if reason is None and device_seg is not None \
                            and (device_seg.get("strict_json_errors") or
                                 device_seg.get("binding_parse_errors")):
                        reason = ("DEVICE 文档含重复 JSON 键/严格解析失败，"
                                  "焊盘几何待确认")
            if reason is None and geometry is None:
                local = next(
                    (r.get("inner") or {}
                     for r in segment["records"]
                     if r["type"] == "PAD"
                     and str(r.get("id")) == str(entry["pad_id"])), None)
                if local is None:
                    reason = "封装段内局部 PAD 找不到"
                elif str(local.get("num")) != pin:
                    reason = "局部 PAD num 与引脚号不一致"
                elif device_seg is not None:
                    # 一条矛盾声明就足以阻断绑定，不能让后来的 META 覆盖。
                    for r in device_seg["records"]:
                        if r["type"] != "META":
                            continue
                        meta_attrs = (r.get("inner") or {}).get("attributes")
                        if isinstance(meta_attrs, dict) \
                                and "Footprint" in meta_attrs \
                                and meta_attrs["Footprint"] != footprint_uuid:
                            bundle["device_footprint_mismatch"] += 1
                            reason = "DEVICE META Footprint 不一致"
                            break
                if reason is None:
                    geometry, reason = _native_pad_geometry(
                        comp_inner[comp_id], local)
            if geometry is None:
                bundle["pad_geometry_unresolved"] += 1
                entry["pad_geometry"] = "unresolved"
                entry["pad_geometry_reason"] = reason
            else:
                entry["pad_geometry"] = "extracted"
                entry["x_mm"] = geometry["x_mm"]
                entry["y_mm"] = geometry["y_mm"]
                if geometry["geometry_unverified"]:
                    bundle["pad_geometry_unverified"] += 1
                bundle["pads"].append({
                    **geometry,
                    "net": entry.get("net"),
                    "number": pin,
                    "designator": entry.get("designator"),
                    "component_id": comp_id,
                    "pad_id": entry["pad_id"],
                    "footprint_uuid": footprint_uuid,
                    "document": doc["path"],
                    "conflict": bool(entry.get("conflict")),
                })
                if entry.get("net") in net_map:
                    net_map[entry["net"]]["pad_count"] += 1
    bundle["nets"] = [
        {**e, "sources": sorted(e["sources"]),
         "documents": sorted(e["documents"])}
        for e in sorted(net_map.values(), key=lambda e: e["name"])]
    # v0.61：equalLengthGroupName 非空才合成等长类（X86 实测
    # 全 null，不合成、不冒充已提取网络类）。
    _eq_groups = {}
    for e in bundle["nets"]:
        grp = e.get("equal_length_group_name")
        if grp:
            _eq_groups.setdefault(grp, []).append(e["name"])
    bundle["net_classes"] = [
        {"name": grp, "nets": sorted(members),
         "source": "equalLengthGroupName"}
        for grp, members in sorted(_eq_groups.items())]
    # v0.61：RULE_SELECTOR/DIFFER_ENTAIL 差分公差防御提取。
    # dot 实测：117 组关联 RULE_SELECTOR（真实
    # NET_CLASS/DIFF_PAIR/NET），12 组非空 DIFFER_ENTAIL
    # （context.unit=mil、differPairLenTolerMax）。记录内部
    # 形态未逐字段定版，故只做防御性深搜：找
    # differPairLenTolerMax 数值 + 同记录 context.unit +
    # 能与已知 differentialName/网络名对上的字符串关联；
    # 对不上关联的只计数 unassociated、不套用到任何差分对，
    # 单位不明/数值非法计 malformed 灰灯，不猜。
    _known_names = {e["name"] for e in bundle["nets"]} | {
        e["differential_name"] for e in bundle["nets"]
        if e.get("differential_name")}

    def _deep_find(obj, key, depth=0):
        if depth > 8:
            return []
        if isinstance(obj, dict):
            out = [obj[key]] if key in obj else []
            for v in obj.values():
                out += _deep_find(v, key, depth + 1)
            return out
        if isinstance(obj, list):
            out = []
            for v in obj:
                out += _deep_find(v, key, depth + 1)
            return out
        return []

    def _deep_strings(obj, depth=0):
        if depth > 8:
            return set()
        if isinstance(obj, str):
            return {obj.strip()} if obj.strip() in _known_names \
                else set()
        if isinstance(obj, dict):
            out = set()
            for v in obj.values():
                out |= _deep_strings(v, depth + 1)
            return out
        if isinstance(obj, list):
            out = set()
            for v in obj:
                out |= _deep_strings(v, depth + 1)
            return out
        return set()

    for rtype, inner in _rule_records:
        tols = _deep_find(inner, "differPairLenTolerMax")
        if not tols:
            continue
        units = [u for u in _deep_find(inner, "unit")
                 if isinstance(u, str)]
        names = sorted(_deep_strings(inner))
        for tol in tols:
            if not _is_num(tol) or tol < 0 or len(set(units)) != 1:
                bundle["diff_tolerance_malformed"] += 1
                continue
            unit = units[0].strip().lower()
            if unit == "mil":
                tol_mm = round(float(tol) * MIL_TO_MM, 6)
            elif unit == "mm":
                tol_mm = float(tol)
            else:
                bundle["diff_tolerance_malformed"] += 1
                continue
            if not names:
                bundle["diff_tolerance_unassociated"] += 1
                continue
            bundle["diff_tolerances"].append({
                "tolerance_mm": tol_mm,
                "tolerance_raw": float(tol), "unit": unit,
                "names": names, "source_record": rtype,
                "note": "differPairLenTolerMax 按 context.unit "
                        "换算（mil×0.0254）；记录形态防御深搜，"
                        "关联名对不上不套用"})
    return bundle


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
    doc_uuid = None
    canvas = None
    _head_titles, _head_uuids = set(), set()
    _head_pairs = set()
    _head_count = 0
    _head_conflict = False
    saw_replacement = False
    strict_json_errors = 0
    binding_parse_errors = 0
    outline_parse_error = False
    empty_arrays = 0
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
        except (ValueError, TypeError, RecursionError) as e:
            bad += 1
            if "重复键" in str(e):
                strict_json_errors += 1
            if _line_binding_hint(line):
                binding_parse_errors += 1
            if _line_outline_hint(line):
                outline_parse_error = True
            _warn(warnings, source, i, "JSON 解析失败，已跳过该行")
            continue
        if isinstance(obj, dict) and isinstance(obj.get("type"), str):
            rtype = obj["type"].upper()
            records.append({"type": rtype, "fields": [rtype],
                            "dict": obj, "line_no": i})
            if rtype in ("DOCHEAD", "DOCTYPE"):
                # v1.47：旧 array DOCHEAD uuid 也要进跨格式段索引。
                for key in ("uuid", "UUID", "id"):
                    if isinstance(obj.get(key), str) and obj[key].strip():
                        doc_uuid = obj[key]
                        break
                # v0.42：DOCTYPE 是对象归属的第一依据，键名
                # 大小写/下划线形态都认，不靠文件名猜。
                for key in ("docType", "doc_type", "doctype",
                            "DOCTYPE", "documentType", "kind",
                            "value", "name"):
                    if isinstance(obj.get(key), str) and obj[key]:
                        doc_type = obj[key]
                        break
                title = obj.get("title") or title
            elif rtype in ("HEAD", "HEADER"):
                # v1.99.16（dot 02:38 Origin）：真实 .efoo 库 HEAD
                # dict 的 title/name 未读取导致 85 库 name=null/join 0；
                # 只采显式非空字符串，不猜字段布局。
                _ht = obj.get("title")
                _ht_explicit = None
                if isinstance(_ht, str) and _ht.strip():
                    title = _ht.strip()
                    _ht_explicit = _ht.strip()
                elif isinstance(obj.get("name"), str) \
                        and obj["name"].strip():
                    title = obj["name"].strip()
                    _ht_explicit = obj["name"].strip()
                if doc_uuid is None and isinstance(obj.get("uuid"), str) \
                        and obj["uuid"].strip():
                    doc_uuid = obj["uuid"].strip()
                if title:
                    _head_titles.add(title)
                _hu = None
                if isinstance(obj.get("uuid"), str) \
                        and obj["uuid"].strip():
                    _head_uuids.add(obj["uuid"].strip())
                    _hu = obj["uuid"].strip()
                if len(_head_titles) > 1 or len(_head_uuids) > 1:
                    _head_conflict = True
                _head_count += 1
                _head_pairs.add((_ht_explicit, _hu))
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
            elif obj[0].upper() in ("HEAD", "HEADER") and len(obj) > 1 \
                    and isinstance(obj[1], dict):
                # v1.99.63（dot 02:38 Origin）：真实 .efoo 库 HEAD 是数组
                # 记录 ["HEAD", {uuid,title,...}]，此前只读 dict 形态导致
                # 85 库 name=null、join 0/171；仅采显式非空字符串。
                _hj = obj[1]
                _ht = _hj.get("title")
                _ht_explicit = None
                if isinstance(_ht, str) and _ht.strip():
                    title = _ht.strip()
                    _ht_explicit = _ht.strip()
                elif isinstance(_hj.get("name"), str) \
                        and _hj["name"].strip():
                    title = _hj["name"].strip()
                    _ht_explicit = _hj["name"].strip()
                if doc_uuid is None and isinstance(_hj.get("uuid"), str) \
                        and _hj["uuid"].strip():
                    doc_uuid = _hj["uuid"].strip()
                if title:
                    _head_titles.add(title)
                _hu = None
                if isinstance(_hj.get("uuid"), str) and _hj["uuid"].strip():
                    _head_uuids.add(_hj["uuid"].strip())
                    _hu = _hj["uuid"].strip()
                if len(_head_titles) > 1 or len(_head_uuids) > 1:
                    _head_conflict = True
                _head_count += 1
                _head_pairs.add((_ht_explicit, _hu))
            continue
        bad += 1
        if obj == []:  # 旧库的空数组仍保留坏行告警，不能与截断或损坏的 VIA 混同。
            empty_arrays += 1
        _warn(warnings, source, i,
              "记录既非 DOCHEAD/CANVAS dict 行也非数组记录，已跳过")
    if _head_count > 1:
        _head_conflict = True
    if _head_conflict:
        title = None
        doc_uuid = None
        _warn(warnings, source, 0,
              "HEAD 元数据冲突（多条 HEAD title/uuid 不一致），已拒绝")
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
        "warnings": warnings, "strict_json_errors": strict_json_errors,
        "binding_parse_errors": binding_parse_errors,
        "outline_parse_error": outline_parse_error,
        "uuid": doc_uuid, "_records": [], "_array_records": records,
        "_empty_arrays": empty_arrays,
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


def _array_attr_fields(f):
    """Decode the same ATTR layout for component metadata and provenance.

    The second return value distinguishes the recognized 22-field/legacy
    array footprint attribute (including a pair of hidden null coordinates)
    from the older five-field attribute layout.  A malformed modern ATTR
    must not be used as a valid twenty-two-field footprint reference.
    """
    null_pair = len(f) >= 22 and f[5] is None and f[6] is None
    if len(f) >= 9 and _cf_safe_num(f[2]) is not None \
            and _cf_safe_num(f[4]) is not None \
            and (null_pair or (_cf_safe_num(f[5]) is not None
                               and _cf_safe_num(f[6]) is not None)) \
            and isinstance(f[7], str):
        return (f[3], f[7], f[8]), True
    return (f[2], f[3], f[4]), False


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
        (pid, key, value), _ = _array_attr_fields(f)
        if pid is None or not isinstance(key, str):
            continue
        out.setdefault(str(pid), {})[key] = value
    return out


def _epru_attr_multi_map(doc):
    """_epru_attr_map 的多来源版（v0.71）：保留每条 ATTR
    来源供冲突检测，不让同 key 后写胜吞掉冲突声明。"""
    out = {}
    # v1.99.18/v1.99.33（dot 02:38 Origin）：按 raw 记录遍历，相同
    # ATTR ID 后写胜不得吞掉另一真库 reference/冲突；同一 ATTR ID
    # 若跨不同 parent 重复且字段不同，所有涉及 parent 都接收各变体，
    # 由 _component_fields 多值冲突判 unknown（不按 parent 各取一份）。
    _raw_records = doc.get("_array_records")
    _iter = _raw_records if isinstance(_raw_records, list) \
        else _epru_resolved(doc)
    _parsed = []
    for r in _iter:
        f = r["fields"]
        if r["type"] != "ATTR" or len(f) < 5:
            continue
        (pid, key, value), _ = _array_attr_fields(f)
        if pid is None or not isinstance(key, str):
            continue
        aid = r.get("id")
        if aid is None and len(f) > 1 and f[1] is not None:
            aid = f[1]
        _parsed.append((str(aid) if aid is not None else None,
                        str(pid), key, value))
    _by_id = {}
    for aid, pid, key, value in _parsed:
        if aid is not None:
            _by_id.setdefault(aid, []).append((pid, key, value))
    _dup = {}
    for aid, items in _by_id.items():
        if len({repr((k, v)) for _p, k, v in items}) > 1:
            _dup[aid] = items
    for aid, pid, key, value in _parsed:
        out.setdefault(pid, []).append({key: value})
        if aid in _dup:
            for _p2, k2, v2 in _dup[aid]:
                if (k2, v2) != (key, value):
                    out[pid].append({k2: v2})
    return out


def _legacy_layout_is_18(doc):
    """v1.99.68（dot 02:37）：DOCTYPE 声明 PCB 1.7/1.8 时固定
    COMPONENT 字段语义；畸形行直接 unknown，不退回旧 7 字段索引。"""
    for r in doc.get("_array_records") or []:
        if r.get("type") != "DOCTYPE":
            continue
        f = r.get("fields") or []
        if len(f) >= 2 and any(
                str(v) in ("1.7", "1.8") for v in f[1:]
                if isinstance(v, (str, int, float))
                and not isinstance(v, bool)):
            return True
    return False


def _epru_components(doc):
    """COMPONENT：["COMPONENT", id, x, y, rotation, layer, ...]。

    v0.71：位置布局与 ATTR/dict 尾巴多形态字段一并防御
    提取，冲突/畸形/缺失标 component_fields_status=
    unknown（见 _component_fields），不按来源顺序猜。"""
    attrs_by_parent = _epru_attr_map(doc)
    multi_by_parent = _epru_attr_multi_map(doc)
    _layout18 = _legacy_layout_is_18(doc)
    # v1.99.86：_epru_resolved 同 type+id 后写胜会压掉重复 COMPONENT 行；
    # 先在原始数组记录检出重复 id，所有涉及组件标 unknown。
    _raw_ids = {}
    _doctype_pcb = 0
    _doctype_other = set()
    for _rr in doc.get("_array_records") or []:
        if _rr.get("type") == "DOCTYPE":
            _df = _rr.get("fields") or []
            _dk = str(_df[1]) if len(_df) > 1 else ""
            _dv = str(_df[2]) if len(_df) > 2 else ""
            if _dk == "PCB":
                _doctype_pcb += 1
            else:
                _doctype_other.add((_dk, _dv))
        if _rr.get("type") != "COMPONENT":
            continue
        _rf = _rr.get("fields") or []
        if len(_rf) > 1 and _rf[1] is not None:
            _k = str(_rf[1])
            _raw_ids[_k] = _raw_ids.get(_k, 0) + 1
    _dup_comp_ids = {k for k, v in _raw_ids.items() if v > 1}
    _doctype_conflict = _doctype_pcb > 1 or any(
        _dk != "FOOTPRINT" for _dk, _ in _doctype_other)
    comps = []
    for r in _epru_resolved(doc):
        if r["type"] != "COMPONENT":
            continue
        f = r["fields"]
        cid = f[1] if len(f) > 1 else None
        attrs = attrs_by_parent.get(str(cid), {})
        positional = {}
        # v1.99.52（dot 02:38 真实 940 件）：真实 1.8 COMPONENT 为
        # 9/10 字段 [id, partition, layer, x, y, angle, meta_dict, ...]；
        # 先按结构定类，再逐字段校验（不因非整数 partition/非 90° 角
        # 或非法 layer 回退旧索引把 x/y 读错）。旧 7 字段最小合成形
        # 保留 0/1、1/2、cardinal 的兼容判定。
        _f18_struct = (len(f) >= 8 and isinstance(f[7], dict)
                       and not isinstance(f[2], bool)
                       and isinstance(f[2], (int, str))
                       and not isinstance(f[3], bool)
                       and isinstance(f[3], (int, str))
                       and _cf_safe_num(f[4]) is not None
                       and _cf_safe_num(f[5]) is not None
                       and _cf_safe_num(f[6]) is not None)
        _f18_min = (len(f) >= 7
                    and ((type(f[2]) is int and f[2] in (0, 1)) or
                         (type(f[2]) is str and f[2] in ("0", "1")))
                    and type(f[3]) is int and f[3] in (1, 2)
                    and _cf_safe_num(f[4]) is not None
                    and _cf_safe_num(f[5]) is not None
                    and type(f[6]) is int
                    and f[6] in (0, 90, 180, 270))
        _new18 = _f18_struct or _f18_min
        if _new18 or _layout18:
            def _fld(_i):
                return f[_i] if len(f) > _i else None
            positional = {"layerId": _fld(3), "x": _fld(4),
                          "y": _fld(5), "angle": _fld(6)}
            if len(f) > 2 and _fld(2) != 0:
                positional["partition"] = _fld(2)
        else:
            for idx, key in ((2, "x"), (3, "y"), (4, "angle"),
                             (5, "layerId")):
                if len(f) > idx and f[idx] is not None:
                    positional[key] = f[idx]
        if _doctype_conflict:
            positional = {}
        cf = _component_fields(
            multi_by_parent.get(str(cid), [])
            + [_dict_tail(f), positional], doc["kind"])
        # v1.99.79（dot 02:37）：DOCTYPE PCB 1.7/1.8 真实 COMPONENT
        # 第 8 字段必须是 meta dict；显式非 dict 不得 extracted。
        if _layout18 and len(f) > 7 and not isinstance(f[7], dict):
            if "malformed_component_meta" not in \
                    cf["component_unknown_reasons"]:
                cf["component_unknown_reasons"].append(
                    "malformed_component_meta")
            cf["component_fields_status"] = "unknown"
        # v1.99.80：真实 1.8 第 9 字段仅 0/1 整数（公开 940 条 932×0、
        # 8×1）；显式 bool/字符串/None 等形态不得 extracted。
        if _layout18 and len(f) > 8 and (
                type(f[8]) is not int or f[8] not in (0, 1)):
            if "malformed_component_tail" not in \
                    cf["component_unknown_reasons"]:
                cf["component_unknown_reasons"].append(
                    "malformed_component_tail")
            cf["component_fields_status"] = "unknown"
        # v1.99.85：真实 1.7/1.8 COMPONENT 为 9/10 字段；DOCTYPE 1.7/1.8
        # 下少于 9 字段的行按截断形态保守 unknown。
        if _layout18 and len(f) < 9:
            if "malformed_component_truncated" not in \
                    cf["component_unknown_reasons"]:
                cf["component_unknown_reasons"].append(
                    "malformed_component_truncated")
                cf["component_fields_status"] = "unknown"
        # v1.99.81：真实 1.8 partition 为 int 0 或数字字符串 "1".."7"；
        # bool/非数字字符串/其他整数保守 unknown。
        if _layout18 and len(f) > 2:
            _pt = f[2]
            _pt_ok = ((type(_pt) is int and _pt == 0)
                      or (isinstance(_pt, str)
                          and _pt.isascii() and _pt.isdigit()
                          and len(_pt) <= 4))
            if not _pt_ok and "malformed_component_partition" not in \
                    cf["component_unknown_reasons"]:
                cf["component_unknown_reasons"].append(
                    "malformed_component_partition")
                cf["component_fields_status"] = "unknown"
        # v1.99.82：公开 11 条 len10 真实 1.8 组件第 10 字段均为 None；
        # 显式非 None 的额外尾字段保守 unknown。
        if _layout18 and len(f) > 9 and f[9] is not None:
            if "malformed_component_tail10" not in \
                    cf["component_unknown_reasons"]:
                cf["component_unknown_reasons"].append(
                    "malformed_component_tail10")
                cf["component_fields_status"] = "unknown"
        # v1.99.84：公开 940 条真实 1.8 COMPONENT 最长 len10；多余字段
        # 无论值形态均保守 unknown。
        if _layout18 and len(f) > 10:
            if "malformed_component_extra_fields" not in \
                    cf["component_unknown_reasons"]:
                cf["component_unknown_reasons"].append(
                    "malformed_component_extra_fields")
                cf["component_fields_status"] = "unknown"
        if cid is not None and str(cid) in _dup_comp_ids:
            if "duplicate_component_id" not in \
                    cf["component_unknown_reasons"]:
                cf["component_unknown_reasons"].append(
                    "duplicate_component_id")
            cf["component_fields_status"] = "unknown"
        if _doctype_conflict:
            if "conflicting_doctype" not in \
                    cf["component_unknown_reasons"]:
                cf["component_unknown_reasons"].append(
                    "conflicting_doctype")
            cf["component_fields_status"] = "unknown"
            cf["x"] = None
            cf["y"] = None
        footprint_bad = any(
            "footprint" in reason
            for reason in cf["component_unknown_reasons"])
        x, y = cf["x"], cf["y"]
        comps.append({
            "id": cid, "document": doc["path"],
            "doc_kind": doc["kind"],
            "designator": cf["designator"],
            "footprint": None if footprint_bad else (
                cf["footprint_ref"] or cf["footprint_name"]),
            "footprint_ref": cf["footprint_ref"],
            "footprint_name": cf["footprint_name"],
            "symbol_ref": cf["symbol_ref"],
            "symbol_name": cf["symbol_name"],
            "device_name": _first_attr(
                attrs, ["DeviceName", "Name", "Manufacturer Part"]),
            "value": _first_attr(attrs, ["Value"]),
            "supplier_part": _first_attr(attrs, ["Supplier Part"]),
            "manufacturer_part": _first_attr(
                attrs, ["Manufacturer Part"]),
            "part_id": None,
            "position": ([_epru_mm(x), _epru_mm(y)]
                         if x is not None and y is not None
                         else None),
            "position_units": ([x, y] if x is not None
                               and y is not None else None),
            "rotation": cf["angle"], "rotation_deg": cf["angle"],
            "layer_code": cf["layer_code"],
            "layer": _layer_name(cf["layer_code"]),
            "component_fields_status":
                cf["component_fields_status"],
            "component_unknown_reasons":
                cf["component_unknown_reasons"],
            "attributes": attrs,
        })
    # v1.99.86：同文档重复 COMPONENT id 的归属分不清；全部标记
    # duplicate_component_id -> unknown（公开 940 条无重复）。
    _id_counts = {}
    for c in comps:
        if c.get("id") is not None:
            key = str(c["id"])
            _id_counts[key] = _id_counts.get(key, 0) + 1
    for c in comps:
        if c.get("id") is not None and \
                _id_counts.get(str(c["id"]), 0) > 1:
            if "duplicate_component_id" not in \
                    c["component_unknown_reasons"]:
                c["component_unknown_reasons"].append(
                    "duplicate_component_id")
            c["component_fields_status"] = "unknown"
    return comps


# ------------------------------------------------- SYMBOL PIN（v0.67）
# dot 2026-12-30 10:04 X86 实测：SYMBOL 库 4138 条 PIN，
# 关联属性含 Pin Name/Pin Number、NAME/NUMBER、Pin Type，
# 但 PIN 记录本体布局、属性挂载方式、符号→实例引用字段
# 均未逐字段定版。本版只做防御性提取骨架：属性键多形态
# 兼容、冲突/重名/多单元/隐藏脚一律 unknown 灰灯不猜，
# join 到实例 pins 只标 candidate_unverified，pins_complete
# 恒 false。待 dot 真机定版后再收紧。
_SYMBOL_PIN_KEYS = {
    "pin_name": ("Pin Name", "NAME", "pinName", "pin_name", "Name"),
    "pin_number": ("Pin Number", "NUMBER", "pinNumber",
                   "pin_number", "Number", "num"),
    "pin_type": ("Pin Type", "pinType", "pin_type", "TYPE", "Type"),
    "unit": ("Unit", "unit", "Part", "part", "Gate", "gate"),
}
_SYMBOL_POWER_NAMES = {"VCC", "VDD", "VSS", "GND", "AGND", "DGND",
                       "VBUS", "VIN", "VOUT", "AVCC", "DVCC"}


def _symbol_value(raw):
    """PIN 属性值归一化：字符串去空白、整数转字符串；
    bool/容器/空值一律 None（形态不符不猜）。"""
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int):
        return str(raw)
    if isinstance(raw, float) and math.isfinite(raw) \
            and raw == int(raw):
        return str(int(raw))
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def _symbol_pin_field(sources, keys):
    """从多个来源 dict 按候选键收集值：多来源/多键给出
    不同值即冲突，返回 (值|None, 是否冲突)。"""
    values = set()
    for src in sources:
        if not isinstance(src, dict):
            continue
        for key in keys:
            if key in src:
                val = _symbol_value(src[key])
                if val is not None:
                    values.add(val)
                elif src[key] not in (None, ""):
                    values.add("__malformed__")
    if "__malformed__" in values or len(values) > 1:
        return None, True
    return (values.pop() if values else None), False


def _symbol_hidden(sources):
    """隐藏判定：Hidden/hidden=true 或 visible/show/display
    =false。字段缺失返回 None（未确认，不当可见）。

    v0.70：多来源/多键互相矛盾（Hidden=false 但
    visible=false）、或字段在场但形态畸形（"true" 字符串）
    曾按先到先得/忽略处理判 extracted；现返回 "unknown"
    由收尾标 unknown 灰灯不猜。
    """
    indications, malformed = set(), False
    for src in sources:
        if not isinstance(src, dict):
            continue
        for key in ("Hidden", "hidden"):
            if key in src and src[key] is not None:
                if isinstance(src[key], bool):
                    indications.add(src[key])
                else:
                    malformed = True
        for key in ("visible", "show", "display", "Visible"):
            if key in src and src[key] is not None:
                if isinstance(src[key], bool):
                    indications.add(not src[key])
                else:
                    malformed = True
    if malformed or len(indications) > 1:
        return "unknown"
    return indications.pop() if indications else None


def _finalize_symbol_pins(pins):
    """同符号内冲突收尾：重号/重名/多单元/隐藏脚标
    unknown。extracted 只认 name+number 齐全且无任何
    unknown 原因者（提取率分母口径，见 _extraction_stats）。"""
    by_symbol = {}
    for pin in pins:
        sid = pin.get("symbol_id")
        key = sid if isinstance(sid, (str, int)) \
            and not isinstance(sid, bool) else None
        by_symbol.setdefault(key, []).append(pin)
    for group in by_symbol.values():
        units = {p["unit"] for p in group if p["unit"] is not None}
        multi_unit = len(units) > 1
        seen_number, seen_name, seen_id = {}, {}, {}
        for pin in group:
            if pin.get("id") is not None:
                seen_id.setdefault(str(pin["id"]), []).append(pin)
            if pin["pin_number"] is not None:
                seen_number.setdefault(
                    _canonical_id_text(pin["pin_number"]),
                    []).append(pin)
            if pin["pin_name"] is not None:
                seen_name.setdefault(
                    _canonical_id_text(pin["pin_name"]),
                    []).append(pin)
        for pin in group:
            reasons = pin["unknown_reasons"]
            if pin["pin_name"] is None \
                    and "conflicting_pin_name" not in reasons:
                reasons.append("missing_pin_name")
            if pin["pin_number"] is None \
                    and "conflicting_pin_number" not in reasons:
                reasons.append("missing_pin_number")
            if pin["pin_number"] is not None and len(
                    seen_number[_canonical_id_text(
                        pin["pin_number"])]) > 1:
                reasons.append("duplicate_pin_number")
            if pin["pin_name"] is not None and len(
                    seen_name[_canonical_id_text(
                        pin["pin_name"])]) > 1:
                # 重名（含同名不同号/同名同号重复行）：
                # 功能归属分不清，不猜哪条是权威
                reasons.append("duplicate_pin_name")
            if multi_unit:
                reasons.append("multi_unit_unverified")
            if pin.get("id") is not None and len(
                    seen_id[str(pin["id"])]) > 1:
                # v0.70：同符号内 PIN id 重复但名/号不同曾
                # 双双 extracted，身份分不清不猜
                reasons.append("duplicate_pin_id")
            if pin["hidden"] == "unknown":
                reasons.append("hidden_state_unverified")
            elif pin["hidden"]:
                power = (pin["pin_type"] or "").lower() == "power" \
                    or (pin["pin_name"] or "").upper() \
                    in _SYMBOL_POWER_NAMES
                reasons.append("hidden_power_pin" if power
                               else "hidden_pin_unverified")
            pin["status"] = "unknown" if reasons else "extracted"
    return pins


def _extract_symbol_pins(docs):
    """防御性提取 SYMBOL 文档/段的 PIN 记录（v0.67 骨架）。

    只认 docType 含 SYMBOL 的 legacy 段与 .epru blob 文档；
    原理图实例 PIN、封装 PAD 不在此列，避免重复计数。
    属性来源：ATTR 关联（parentId=PIN id）+ PIN 记录内层/
    dict 尾巴显式键，两路冲突即 unknown。返回
    {symbol_pins, extraction}，PIN 进提取率分母。
    """
    pins = []

    def add_pin(pin_id, symbol_id, symbol_name, document, sources):
        # v0.70：uuid/title 形态畸形（list/dict）曾让分组
        # setdefault 崩溃；非字符串/整数标识按未知处理
        if isinstance(symbol_id, bool) or not isinstance(
                symbol_id, (str, int)):
            symbol_id = None
        symbol_name = _symbol_value(symbol_name)
        entry = {"id": pin_id, "symbol_id": symbol_id,
                 "symbol_name": symbol_name, "document": document,
                 "unknown_reasons": []}
        for field, keys in _SYMBOL_PIN_KEYS.items():
            value, conflict = _symbol_pin_field(sources, keys)
            entry[field] = value
            if conflict:
                entry["unknown_reasons"].append(
                    f"conflicting_{field}")
        entry["hidden"] = _symbol_hidden(sources)
        pins.append(entry)

    for doc in docs:
        if doc.get("format") == "epru-array":
            dtype = re.sub(r"[^A-Z0-9]", "",
                           str(doc.get("doc_type") or "").upper())
            if doc["kind"] != "blob" or "SYMBOL" not in dtype:
                continue
            attrs_by_parent = _epru_attr_map(doc)
            for r in _epru_resolved(doc):
                if r["type"] != "PIN":
                    continue
                f = r["fields"]
                pin_id = f[1] if len(f) > 1 else None
                add_pin(pin_id, doc["path"], doc.get("title"),
                        doc["path"],
                        [attrs_by_parent.get(str(pin_id), {}),
                         _dict_tail(f)])
            continue
        for segment in _doc_segments(doc):
            dtype = re.sub(r"[^A-Z0-9]", "",
                           str(segment.get("doc_type") or "").upper())
            if "SYMBOL" not in dtype:
                continue
            symbol_id = segment.get("uuid") or doc["path"]
            symbol_name = None
            for r in segment["records"]:
                if r["type"] != "META":
                    continue
                inner = r.get("inner") or {}
                meta_attrs = inner.get("attributes") \
                    if isinstance(inner.get("attributes"), dict) \
                    else {}
                symbol_name = _symbol_value(
                    inner.get("title")) or _symbol_value(
                    meta_attrs.get("Name")) or symbol_name
            attrs_by_parent = _attr_map(
                {"_records": segment["records"]})
            for r in segment["records"]:
                if r["type"] != "PIN":
                    continue
                add_pin(r.get("id"), symbol_id, symbol_name,
                        doc["path"],
                        [attrs_by_parent.get(str(r.get("id")), {}),
                         r.get("inner") or {}])
    _finalize_symbol_pins(pins)
    extraction = {}
    if pins:
        extraction["PIN"] = {
            "extracted": sum(1 for p in pins
                             if p["status"] == "extracted"),
            "total": len(pins)}
    return {"symbol_pins": pins, "extraction": extraction}


def _join_symbol_pins(components, pins, symbol_pins):
    """把 SYMBOL PIN 防御性 join 到实例 components/pins。

    实例引用字段未定版：只认组件属性 Symbol/SymbolId/
    SymbolName 与 symbol_id/symbol_name 唯一对上者；对不上
    /多义一律 unknown 计数，不按位号/器件名猜。join 成功
    只标 candidate_unverified（布局未定版），不升级任何
    完整性标记。返回统计 dict。
    """
    stats = {"joined": 0, "join_unknown": 0,
             "unmatched_symbol_refs": 0}
    if not symbol_pins:
        return stats
    symbols = {}
    for pin in symbol_pins:
        symbols.setdefault(pin["symbol_id"], []).append(pin)
    by_ref = {}
    for symbol_id, group in symbols.items():
        if symbol_id is None:
            continue
        by_ref.setdefault(
            _canonical_id_text(symbol_id), set()).add(symbol_id)
        name = group[0].get("symbol_name")
        if name:
            by_ref.setdefault(
                _canonical_id_text(name), set()).add(symbol_id)
    pins_by_comp = {}
    for pin in pins or []:
        if not isinstance(pin, dict):
            stats["join_unknown"] += 1
            continue
        pins_by_comp.setdefault(
            str(pin.get("component_id")), []).append(pin)
    for comp in components or []:
        if not isinstance(comp, dict):
            stats["join_unknown"] += 1
            continue
        attrs = comp.get("attributes")
        attrs = attrs if isinstance(attrs, dict) else {}
        # v0.70：Symbol/SymbolId/SymbolName 多处声明冲突
        # 曾先到先得 join；不一致按多义 unknown 不猜
        refs = {_canonical_id_text(v) for v in
                (_symbol_value(attrs.get(key)) for key in
                 ("Symbol", "SymbolId", "SymbolName"))
                if v is not None}
        if not refs:
            continue
        if len(refs) > 1:
            comp["symbol_join_status"] = "unknown"
            stats["unmatched_symbol_refs"] += 1
            continue
        ref = refs.pop()
        matched = by_ref.get(ref) or set()
        if len(matched) != 1:
            comp["symbol_join_status"] = "unknown"
            stats["unmatched_symbol_refs"] += 1
            continue
        group = symbols[next(iter(matched))]
        comp["symbol_join_status"] = "candidate_unverified"
        comp["symbol_pin_count"] = len(group)
        by_number = {_canonical_id_text(p["pin_number"]): p
                     for p in group
                     if p["pin_number"] is not None}
        for pin in pins_by_comp.get(str(comp.get("id")), []):
            cand = by_number.get(_canonical_id_text(pin.get("pin")))
            if cand is not None \
                    and cand["status"] == "extracted":
                pin["pin_name"] = cand["pin_name"]
                pin["pin_type"] = cand["pin_type"]
                pin["symbol_join_status"] = \
                    "candidate_unverified"
                stats["joined"] += 1
            else:
                pin["symbol_join_status"] = "unknown"
                stats["join_unknown"] += 1
    return stats


# ------------------------------------------- FOOTPRINT（v0.71）
# FOOTPRINT 段（docType=FOOTPRINT，局部 PAD 母版）与显式
# FOOTPRINT 记录防御性提取：id/名称/符号引用/坐标/角度/层
# 多形态兼容，冲突/畸形/重名/重号 unknown 不猜。段形态
# 须 id+名称+焊盘齐全才算已提取；记录形态须 id+名称。
# FOOTPRINT 进提取率分母；提取只标 candidate 语义
# （layout_unverified），不升级 geometry_complete。
_FP_NAME_KEYS = ("name", "footprintname", "footprint_name",
                 "package", "packagename", "title")
_FP_SPEC = (
    [("name", _FP_NAME_KEYS, "text"),
     ("symbol_ref", _CF_TEXT_KEYS["symbol_ref"], "text"),
     ("symbol_name", _CF_TEXT_KEYS["symbol_name"], "text")]
    + [(f, keys, "angle" if f == "angle" else "num")
       for f, keys in _CF_NUM_KEYS.items()]
    + [("layer_code", _CF_LAYER_KEYS, "layer")])
_FP_KEY_MAP = _cf_key_map(_FP_SPEC)
_FP_FIELDS = [f for f, _k, _kind in _FP_SPEC]


def _pad_number_str(num):
    """焊盘号归一化（v0.72）：字符串去空白、整数转字符串；
    bool/浮点/超大整数（str() 触发 4300 位上限崩溃）/
    空值一律 None 记 missing_pad_number。"""
    if isinstance(num, bool):
        return None
    if isinstance(num, int):
        return str(num) if abs(num) < 10 ** 15 else None
    if isinstance(num, str) and num.strip():
        return num.strip()
    return None


# v0.73：封装几何间距候选的显式声明键。FOOTPRINT 字段
# 形态未定版，只有来源显式声明几何完整 + 坐标单位时
# 才计算最小中心距候选；真实工程段里有焊盘坐标也不
# 自动当完整几何（焊盘语义/母版完整性未定版）。
_PITCH_GEOMETRY_KEYS = {
    "geometrycomplete", "geometry_complete",
    "padgeometrycomplete", "footprintgeometrycomplete",
    "completegeometry"}
_PITCH_UNIT_KEYS = {
    "coordinateunit", "coordinate_unit", "padcoordinateunit",
    "unit", "units"}
_PITCH_DECLARED_KEYS = {
    "declaredpitchmm", "declared_pitch_mm", "pitchmm",
    "ballpitchmm", "pinpitchmm", "pitch", "ballpitch",
    "pinpitch"}
_PITCH_PADS_KEYS = {
    "pads", "padgeometry", "pad_geometry", "footprintpads",
    "footprint_pads"}


def _pitch_declaration(sources):
    """从多来源收集间距候选声明（完整性/单位/声明 pitch/
    显式焊盘表）。多来源冲突/形态畸形记 reason 并置空，
    不按来源顺序认定权威。"""
    raw = {"geometry": [], "unit": [], "declared": [],
           "pads": []}
    for src in sources or []:
        if not isinstance(src, dict):
            continue
        for key, val in src.items():
            if not isinstance(key, str) or val is None or (
                    isinstance(val, str) and not val.strip()):
                continue
            norm = key.lower()
            if norm in _PITCH_GEOMETRY_KEYS:
                raw["geometry"].append(val)
            elif norm in _PITCH_UNIT_KEYS:
                raw["unit"].append(val)
            elif norm in _PITCH_DECLARED_KEYS:
                raw["declared"].append(val)
            elif norm in _PITCH_PADS_KEYS:
                raw["pads"].append(val)
    reasons = []
    geometry_values = set()
    for val in raw["geometry"]:
        if isinstance(val, bool):
            geometry_values.add(val)
        elif isinstance(val, str) and val.strip().lower() in (
                "true", "yes", "1"):
            geometry_values.add(True)
        elif isinstance(val, str) and val.strip().lower() in (
                "false", "no", "0"):
            geometry_values.add(False)
        elif isinstance(val, int) and val in (0, 1):
            geometry_values.add(bool(val))
        else:
            reasons.append("malformed_geometry_complete")
    if len(geometry_values) > 1:
        reasons.append("conflicting_geometry_complete")
    geometry_complete = geometry_values.pop() \
        if len(geometry_values) == 1 else None
    unit_values = set()
    for val in raw["unit"]:
        if isinstance(val, str) and val.strip():
            unit_values.add(val.strip())
        else:
            reasons.append("malformed_coordinate_unit")
    if len(unit_values) > 1:
        reasons.append("conflicting_coordinate_unit")
    coordinate_unit = unit_values.pop() \
        if len(unit_values) == 1 else None
    declared_values = set()
    for val in raw["declared"]:
        num = None
        if isinstance(val, (int, float)) \
                and not isinstance(val, bool):
            num = _cf_safe_num(val)
        elif isinstance(val, str):
            match = _PITCH_VALUE_RE.search(val)
            if match:
                num = float(match.group(1))
            else:
                try:
                    num = float(val.strip())
                except ValueError:
                    num = None
                if num is not None and not math.isfinite(num):
                    num = None
        if num is None or num <= 0 or num > 10:
            reasons.append("malformed_declared_pitch")
        else:
            declared_values.add(round(num, 9))
    if len(declared_values) > 1:
        reasons.append("conflicting_declared_pitch")
    declared = declared_values.pop() \
        if len(declared_values) == 1 else None
    pads = None
    for val in raw["pads"]:
        if not isinstance(val, list):
            reasons.append("malformed_pad_geometry")
        elif pads is None:
            pads = val
        elif val != pads:
            reasons.append("conflicting_pad_geometry")
    return {"geometry_complete": geometry_complete,
            "coordinate_unit": coordinate_unit,
            "declared_pitch_mm": declared, "pads": pads,
            "reasons": sorted(set(reasons))}


def _footprint_pitch_candidate(sources, name, pads_geometry=None):
    """FOOTPRINT 条目的间距候选（v0.73）：显式完整几何 +
    明确单位才计算，候选恒不喂 SMT，待 dot 定版。"""
    declaration = _pitch_declaration(sources)
    pads = pads_geometry
    reasons = list(declaration["reasons"])
    if pads is not None and declaration["pads"] is not None \
            and declaration["pads"] != pads:
        reasons.append("conflicting_pad_geometry")
    if pads is None:
        pads = declaration["pads"]
    if package_pitch is None:
        return {"status": "unknown",
                "kind": "pad_spacing_candidate",
                "min_center_spacing_mm": None,
                "coordinate_unit": None,
                "geometry_complete": False,
                "pad_count": len(pads) if isinstance(pads, list)
                else 0,
                "nearest_pair": None,
                "declared_pitch_mm":
                    declaration["declared_pitch_mm"],
                "pitch_conflict": None,
                "comparison_status": "unknown",
                "unknown_reasons":
                    sorted(set(reasons
                               + ["package_pitch_module_missing"])),
                "comparison_reasons": [],
                "candidate_only": True, "feeds_smt": False,
                "layout_unverified": True}
    candidate = package_pitch.estimate_package_pitch(
        pads, coordinate_unit=declaration["coordinate_unit"],
        geometry_complete=declaration["geometry_complete"],
        declared_pitch_mm=declaration["declared_pitch_mm"],
        package=name)
    if reasons:
        # 声明本身冲突/畸形：候选降 unknown 不给数值，
        # 不拿一份声明冒充另一份
        candidate["status"] = "unknown"
        candidate["min_center_spacing_mm"] = None
        candidate["nearest_pair"] = None
        candidate["pitch_conflict"] = None
        candidate["comparison_status"] = "unknown"
        candidate["unknown_reasons"] = sorted(
            set(candidate["unknown_reasons"]) | set(reasons))
    return candidate


def _footprint_entry(fid, document, source, sources,
                     pad_numbers=None, require_pads=False,
                     pads_geometry=None):
    reasons = []
    if isinstance(fid, bool) \
            or not isinstance(fid, (str, int)) \
            or (isinstance(fid, str) and not fid.strip()) \
            or (isinstance(fid, int) and abs(fid) >= 10 ** 15):
        fid = None
        reasons.append("missing_footprint_id")
    elif isinstance(fid, str):
        fid = fid.strip()  # v0.72：id 带空白曾 extracted 却 join 不上
    collected = _cf_collect(sources, _FP_KEY_MAP, _FP_FIELDS)
    name, state = collected["name"]
    if state:
        reasons.append(f"{state}_footprint_name")
    elif name is None:
        reasons.append("missing_footprint_name")
    entry = {"id": fid, "name": name, "document": document,
             "source": source, "layout_unverified": True,
             "unknown_reasons": reasons}
    for field in _FP_FIELDS[1:]:
        value, state = collected[field]
        entry[field] = value
        if state:
            reason_field = "layer" if field == "layer_code" \
                else field
            reasons.append(f"{state}_{reason_field}")
    entry["layer"] = _layer_name(entry["layer_code"])
    if pad_numbers is not None:
        # v0.72："1" 与 " 1 " 是同一焊盘号，曾不判重复
        # 判 extracted；归一化去空白、查重大小写不敏感
        pad_numbers = [_pad_number_str(n) for n in pad_numbers]
        entry["pad_count"] = len(pad_numbers)
        entry["pad_numbers"] = pad_numbers
        if require_pads and not pad_numbers:
            reasons.append("missing_pads")
        seen = {}
        for num in pad_numbers:
            if num is not None:
                seen.setdefault(_canonical_id_text(num), []).append(num)
        if any(len(g) > 1 for g in seen.values()):
            reasons.append("duplicate_pad_number")
        if any(num is None for num in pad_numbers):
            reasons.append("missing_pad_number")
    entry["status"] = "unknown" if reasons else "extracted"
    # v0.73：间距候选与封装提取状态分开——条目 extracted
    # 不等于候选可用，候选 unknown 也不回滚提取计数
    entry["package_pitch_candidate"] = \
        _footprint_pitch_candidate(sources, name, pads_geometry)
    return entry


def _extract_footprints(docs):
    """防御性提取 FOOTPRINT 段/文档/记录（v0.71 骨架）。

    返回 {footprints, extraction}，FOOTPRINT 进提取率
    分母。组件 footprint_ref/name 与条目唯一对上只标
    candidate_unverified（见 parse_project），对不上/
    多义不猜；无封装条目时不带 footprints 键。"""
    entries = []
    for doc in docs:
        if doc.get("format") == "epru-array":
            dtype = re.sub(r"[^A-Z0-9]", "",
                           str(doc.get("doc_type") or "").upper())
            attrs_multi = _epru_attr_multi_map(doc)
            if doc["kind"] == "blob" and "FOOTPRINT" in dtype:
                pad_numbers, pads_geometry = [], []
                # v1.99.20（dot 02:38 Origin）：重复 PAD ID 冲突先按 raw
                # 记录检查，不能被 _epru_resolved 后写胜吞掉。
                _raw_pad_groups = {}
                for _rr in (doc.get("_array_records") or []):
                    if _rr.get("type") != "PAD":
                        continue
                    _rf = _rr.get("fields") or []
                    _rid = _rf[1] if len(_rf) > 1 else None
                    if _rid is not None:
                        try:
                            _fk = json.dumps(_rf, sort_keys=True,
                                             ensure_ascii=False,
                                             default=str)
                        except Exception:
                            _fk = repr(_rf)
                        _raw_pad_groups.setdefault(str(_rid), set()).add(_fk)
                _pad_id_conflict = any(
                    len(v) > 1 for v in _raw_pad_groups.values())
                for r in _epru_resolved(doc):
                    if r["type"] != "PAD":
                        continue
                    f = r["fields"]
                    num = f[5] if len(f) > 5 else None
                    pad_numbers.append(_pad_number_str(num))
                    # v0.73：PAD 数组坐标下标 6/7（v0.45
                    # 定版布局）；完整性/单位仍须显式声明
                    pads_geometry.append({
                        "num": num,
                        "x": f[6] if len(f) > 6 else None,
                        "y": f[7] if len(f) > 7 else None})
                _fp_bare = str(doc["path"]).rsplit("/", 1)[-1]
                if _fp_bare.endswith(".efoo"):
                    _fp_bare = _fp_bare[:-5]
                sources = [{"title": doc.get("title")}] \
                    + attrs_multi.get(str(doc["path"]), []) \
                    + attrs_multi.get(_fp_bare, []) \
                    + attrs_multi.get("FOOTPRINT", [])
                _fpe = _footprint_entry(
                    _fp_bare, doc["path"], "epru-doc",
                    sources, pad_numbers=pad_numbers,
                    require_pads=True,
                    pads_geometry=pads_geometry)
                if _pad_id_conflict:
                    _fpe["unknown_reasons"].append(
                        "duplicate_pad_id_conflict")
                    _fpe["status"] = "unknown"
                # v1.99.64（dot 02:38 Origin）：HEAD.uuid 与库文件名必须
                # 一致；真实 85 库均一致，显式冲突时保守 unknown 不 join。
                _hu = doc.get("uuid")
                if isinstance(_hu, str) and _hu.strip() and \
                        _canonical_id_text(_hu.strip()) != \
                        _canonical_id_text(_fp_bare):
                    if "head_uuid_filename_mismatch" not in \
                            _fpe["unknown_reasons"]:
                        _fpe["unknown_reasons"].append(
                            "head_uuid_filename_mismatch")
                    _fpe["status"] = "unknown"
                entries.append(_fpe)
                continue
            for r in _epru_resolved(doc):
                if r["type"] != "FOOTPRINT":
                    continue
                f = r["fields"]
                fid = f[1] if len(f) > 1 else None
                entries.append(_footprint_entry(
                    fid, doc["path"], "record",
                    attrs_multi.get(str(fid), [])
                    + [_dict_tail(f)]))
            continue
        for segment in _doc_segments(doc):
            dtype = re.sub(
                r"[^A-Z0-9]", "",
                str(segment.get("doc_type") or "").upper())
            records = segment["records"]
            attrs_multi = _attr_multi_map(records)
            if "FOOTPRINT" in dtype:
                sources, pad_numbers, pads_geometry = [], [], []
                meta_ids = set()
                for r in records:
                    inner = r.get("inner") or {}
                    if r["type"] == "META":
                        meta_ids.add(str(r.get("id")))
                        sources.append(inner)
                        meta_attrs = inner.get("attributes")
                        if isinstance(meta_attrs, dict):
                            sources.append(meta_attrs)
                    elif r["type"] == "PAD":
                        num = None
                        for key in ("num", "number", "padNumber",
                                    "pinNumber", "Num", "Number",
                                    "PadNumber", "PinNumber"):
                            if inner.get(key) is not None:
                                num = inner[key]
                                break
                        pad_numbers.append(
                            _pad_number_str(num))
                        # v0.73：局部 PAD 中心坐标（centerX/
                        # centerY 为 dot 定版字段，x/y 等
                        # 别名一并保留供冲突检测）
                        geometry = {"num": num}
                        for key in ("centerX", "centerY", "x",
                                    "y", "positionX",
                                    "positionY", "CenterX",
                                    "CenterY", "X", "Y",
                                    "PositionX", "PositionY"):
                            if key in inner:
                                geometry[key] = inner[key]
                        pads_geometry.append(geometry)
                for parent in meta_ids | {str(segment.get("uuid"))}:
                    sources.extend(attrs_multi.get(parent, []))
                entries.append(_footprint_entry(
                    segment.get("uuid"), doc["path"], "segment",
                    sources, pad_numbers=pad_numbers,
                    require_pads=True,
                    pads_geometry=pads_geometry))
                continue
            for r in records:
                if r["type"] != "FOOTPRINT":
                    continue
                entries.append(_footprint_entry(
                    r.get("id"), doc["path"], "record",
                    attrs_multi.get(str(r.get("id")), [])
                    + [r.get("inner") or {}]))
    # 跨条目重 id/重名：引用归属分不清，全部 unknown
    for key, reason in (("id", "duplicate_footprint_id"),
                        ("name", "duplicate_footprint_name")):
        groups = {}
        for entry in entries:
            val = entry.get(key)
            if val is not None:
                # v0.72：封装名大小写变体（SOT-23/sot-23）
                # 是同一封装名，曾双双 extracted
                # v0.74：全角封装名/01 型 id 规范形查重
                norm = _canonical_id_text(val)
                groups.setdefault(norm, []).append(entry)
        for group in groups.values():
            if len(group) < 2:
                continue
            for entry in group:
                if reason not in entry["unknown_reasons"]:
                    entry["unknown_reasons"].append(reason)
                entry["status"] = "unknown"
    extraction = {}
    if entries:
        extraction["FOOTPRINT"] = {
            "extracted": sum(1 for e in entries
                             if e["status"] == "extracted"),
            "total": len(entries)}
    return {"footprints": entries, "extraction": extraction}


def _footprint_index(footprints):
    by_id, by_name = {}, {}
    for entry in footprints:
        if not isinstance(entry, dict):
            continue
        if entry.get("id") is not None:
            by_id.setdefault(
                _canonical_id_text(entry["id"]), []).append(entry)
        if entry.get("name"):
            by_name.setdefault(
                _canonical_id_text(entry["name"]), []).append(entry)
    return by_id, by_name


def _unique_footprint(comp, index):
    """解析和生成检查输入使用同一份匹配逻辑，返回原封装对象。"""
    by_id, by_name = index
    ref, name = comp.get("footprint_ref"), comp.get("footprint_name")
    ids = by_id.get(_canonical_id_text(ref), ()) if ref else ()
    names = by_name.get(_canonical_id_text(name), ()) if name else ()
    if len(ids) > 1 or len(names) > 1 or (ids and names and ids[0] is not names[0]):
        return None
    matches = ids or names
    if matches and matches[0].get("status") == "extracted":
        return matches[0]
    return None


def _join_footprints(components, footprints):
    """组件封装引用防御 join：ref 对 id、name 对 name
    唯一对上且条目已提取才标 candidate_unverified；
    有封装条目却对不上/多义/条目 unknown 标 unknown。
    无封装条目不标（外部库引用未定版，不冒充查过）。"""
    stats = {"joined": 0, "join_unknown": 0}
    if not footprints:
        return stats
    index = _footprint_index(footprints)
    for comp in components or []:
        if not isinstance(comp, dict):
            continue
        ref, name = comp.get("footprint_ref"), \
            comp.get("footprint_name")
        if not ref and not name:
            continue
        if _unique_footprint(comp, index) is not None:
            comp["footprint_join_status"] = \
                "candidate_unverified"
            stats["joined"] += 1
        else:
            comp["footprint_join_status"] = "unknown"
            stats["join_unknown"] += 1
    return stats


# ------------------------------------------- POUR/FILL/REGION（v0.68）
# 铺铜孤岛是小红书真实问题队列 P0-5，但 POUR/FILL/REGION
# 记录字段布局尚未逐字段定版（待 dot 真机样本）。本版只做
# 防御性提取骨架：网络/层/多边形点列多形态兼容（dict 显式
# 键、ATTR 关联、类 LINE/POLY 的数组候选布局），冲突/缺失/
# 畸形一律 unknown 灰灯；提取到的几何只标 candidate，
# geometry_complete 恒 false，孤岛判定不对真实工程启用
# （见 pour.py ERC-POUR-001）。POUR/FILL/REGION 纳入提取率
# 分母（只计 PCB 文档/段，网络+层+点列齐全才算已提取，
# REGION 网络可缺）。
_POUR_TYPES = ("POUR", "FILL", "REGION")
_POUR_NET_KEYS = ("net", "netName", "net_name", "network",
                  "Net", "NetName", "NET")
_POUR_LAYER_KEYS = ("layerId", "layer_id", "layer",
                    "LayerId", "Layer")
_POUR_PATH_KEYS = ("path", "points", "polygon", "outline",
                   "vertices", "Path", "Points")
_POUR_HOLE_KEYS = ("holes", "cutouts", "voids", "Holes")


def _pour_points_units(raw):
    """多边形点列（工程单位 mil）多形态归一化。

    认 [[x,y],...]、[{'x':..,'y':..},...]、扁平
    [x,y,x,y,...]、命令式 [0,0,'L',x,y,...]（只认
    M/L 直线命令，含弧线等未定版命令返回 None 不拿
    控制点冒充轮廓）。形态不符/点数不足返回 None。
    """
    if not isinstance(raw, (list, tuple)) or not raw \
            or len(raw) > MAX_PATH_POINTS:
        return None
    if all(isinstance(p, (list, tuple)) for p in raw):
        pts = []
        for p in raw:
            if len(p) < 2 or not _is_num(p[0]) or not _is_num(p[1]):
                return None
            pts.append((float(p[0]), float(p[1])))
        return pts if len(pts) >= 3 else None
    if all(isinstance(p, dict) for p in raw):
        pts = []
        for p in raw:
            if not _is_num(p.get("x")) or not _is_num(p.get("y")):
                return None
            pts.append((float(p["x"]), float(p["y"])))
        return pts if len(pts) >= 3 else None
    cmds = [t for t in raw if isinstance(t, str)]
    if cmds and not all(c.strip().upper() in ("M", "L")
                        for c in cmds):
        return None  # 弧线等命令未定版，不猜轮廓
    if any(isinstance(t, (list, dict)) or isinstance(t, bool)
           for t in raw):
        return None
    nums = [float(t) for t in raw if _is_num(t)]
    if len(nums) < 6 or len(nums) % 2:
        return None
    return list(zip(nums[0::2], nums[1::2]))


def _pour_area_units(pts):
    total = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def _pour_field(sources, keys):
    """多来源显式键收集：不同值即冲突（同 SYMBOL 口径）。"""
    values = set()
    for src in sources:
        if not isinstance(src, dict):
            continue
        for key in keys:
            if key in src and src[key] not in (None, ""):
                val = src[key]
                if isinstance(val, (str, int, float)) \
                        and not isinstance(val, bool):
                    values.add(str(val).strip())
                else:
                    values.add("__malformed__")
    if "__malformed__" in values or len(values) > 1:
        return None, True
    return (values.pop() if values else None), False


def _finalize_pour(entry):
    reasons = entry["unknown_reasons"]
    if entry["record_type"] in ("POUR", "FILL") \
            and not entry["net"] \
            and "conflicting_net" not in reasons:
        reasons.append("missing_net")
    if entry["layer_code"] is None \
            and "conflicting_layer" not in reasons:
        reasons.append("missing_layer")
    pts = entry["_points_units"] or []
    if len(pts) < 3 or _pour_area_units(pts) <= 0:
        if "malformed_points" not in reasons:
            reasons.append("missing_points")
    entry["status"] = "unknown" if reasons else "extracted"
    entry["points_mm"] = [[_epru_mm(x), _epru_mm(y)]
                          for x, y in pts] if pts else None
    entry["points_units"] = [[x, y] for x, y in pts] or None
    entry["area_mm2"] = round(
        _pour_area_units(pts) * EPRU_UNIT_MM ** 2, 6) if pts else None
    entry["holes_mm"] = [
        [[_epru_mm(x), _epru_mm(y)] for x, y in hole]
        for hole in entry.pop("_holes_units")]
    del entry["_points_units"]
    # 字段布局未定版：提取到也只是候选几何，完整性恒
    # false，孤岛判定不启用（pour.py ERC-POUR-001）
    entry["geometry_complete"] = False
    entry["layout_unverified"] = True
    return entry


def _pour_from_sources(rtype, rid, document, sources,
                       positional=None):
    """从显式键来源 + 数组位置候选组装一条铺铜记录。"""
    entry = {"id": rid, "record_type": rtype,
             "document": document, "unknown_reasons": [],
             "_points_units": None, "_holes_units": []}
    net, net_conflict = _pour_field(sources, _POUR_NET_KEYS)
    layer_raw, layer_conflict = _pour_field(
        sources, _POUR_LAYER_KEYS)
    layer = None
    if layer_raw is not None:
        try:
            layer = _layer_code(float(layer_raw))
        except ValueError:
            layer = None
        if layer is None:
            layer_conflict = True
    if positional:
        pos_net, pos_layer, pos_points = positional
        if pos_net and net and pos_net != net:
            net_conflict = True
        net = net or pos_net
        if pos_layer is not None and layer is not None \
                and pos_layer != layer:
            layer_conflict = True
        layer = layer if layer is not None else pos_layer
        entry["_points_units"] = pos_points
    if net_conflict:
        entry["unknown_reasons"].append("conflicting_net")
        net = None
    if layer_conflict:
        entry["unknown_reasons"].append("conflicting_layer")
        layer = None
    entry["net"] = net
    entry["layer_code"] = layer
    entry["layer"] = _layer_name(layer)
    for src in sources:
        if not isinstance(src, dict):
            continue
        for key in _POUR_PATH_KEYS:
            if key in src and entry["_points_units"] is None:
                pts = _pour_points_units(src[key])
                if pts is None:
                    if "malformed_points" \
                            not in entry["unknown_reasons"]:
                        entry["unknown_reasons"].append(
                            "malformed_points")
                else:
                    entry["_points_units"] = pts
        for key in _POUR_HOLE_KEYS:
            raw_holes = src.get(key)
            if raw_holes is None:
                continue
            if not isinstance(raw_holes, (list, tuple)):
                entry["unknown_reasons"].append("malformed_holes")
                continue
            for raw in raw_holes:
                hole = _pour_points_units(raw)
                if hole is None or _pour_area_units(hole) <= 0:
                    entry["unknown_reasons"].append(
                        "malformed_holes")
                else:
                    entry["_holes_units"].append(hole)
    return _finalize_pour(entry)


def _pour_positional(fields):
    """数组记录位置候选（未定版，只作防御兼容）。

    A 类 LINE/POLY 形态：[TYPE, id, 0, net, layer, ..., path]
    B：[TYPE, id, net, layer, path...]
    C：[TYPE, id, layer, net, path...]
    点列取记录内第一个可解析为多边形的 list 字段。
    返回 (net|None, layer|None, points|None)。
    """
    f = fields
    net = layer = None
    if len(f) >= 5 and _is_num(f[2]) \
            and (isinstance(f[3], str) or f[3] is None) \
            and _known_layer_code(f[4]) is not None:
        net = f[3].strip() if isinstance(f[3], str) \
            and f[3].strip() else None
        layer = _known_layer_code(f[4])
    elif len(f) >= 4 and isinstance(f[2], str) \
            and _known_layer_code(f[3]) is not None:
        net = _net_candidate(f[2])
        layer = _known_layer_code(f[3])
    elif len(f) >= 4 and _known_layer_code(f[2]) is not None \
            and isinstance(f[3], str):
        layer = _known_layer_code(f[2])
        net = _net_candidate(f[3])
    points = None
    for val in f[2:]:
        if isinstance(val, list):
            points = _pour_points_units(val)
            if points:
                break
    return net, layer, points


def _extract_pours(docs):
    """防御性提取 POUR/FILL/REGION（v0.68 骨架）。

    只认 PCB 文档（.epru）与 PCB 段（legacy native）；
    BLOB/封装/原理图里的同名记录不冒充板上铺铜。
    返回 {pours, extraction}，三类进提取率分母。
    """
    pours = []
    for doc in docs:
        if doc.get("format") == "epru-array":
            if doc["kind"] != "pcb":
                continue
            attrs_by_parent = _epru_attr_map(doc)
            for r in _epru_resolved(doc):
                if r["type"] not in _POUR_TYPES:
                    continue
                f = r["fields"]
                rid = f[1] if len(f) > 1 else None
                pours.append(_pour_from_sources(
                    r["type"], rid, doc["path"],
                    [attrs_by_parent.get(str(rid), {}),
                     _dict_tail(f)],
                    positional=_pour_positional(f)))
            continue
        if doc.get("kind") != "pcb":
            continue
        for segment in _doc_segments(doc):
            if not _segment_is_pcb(segment):
                continue
            attrs_by_parent = _attr_map(
                {"_records": segment["records"]})
            for r in segment["records"]:
                if r["type"] not in _POUR_TYPES:
                    continue
                pours.append(_pour_from_sources(
                    r["type"], r.get("id"), doc["path"],
                    [attrs_by_parent.get(str(r.get("id")), {}),
                     r.get("inner") or {}]))
    extraction = {}
    for pour in pours:
        entry = extraction.setdefault(
            pour["record_type"], {"extracted": 0, "total": 0})
        entry["total"] += 1
        if pour["status"] == "extracted":
            entry["extracted"] += 1
    return {"pours": pours, "extraction": extraction}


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


def _real_line_layer(f):
    """只读旧 .epro LINE 头，不以坐标或线宽有效为前提。"""
    if len(f) >= 5 and _is_num(f[2]) and (f[2] == 0 or len(f) >= 10) \
            and (isinstance(f[3], str) or f[3] is None):
        return _known_layer_code(f[4])
    return None


def _unparsed_line_layer(f):
    """提取失败仍保留层归属。按解析器布局读层槽，不能搜索任意 7/11。"""
    layer = _real_line_layer(f)
    if layer is not None:
        return layer
    tail = _dict_tail(f)
    if "layer" in tail or "layerId" in tail:
        return _layer_code(tail.get("layer", tail.get("layerId")))
    if len(f) < 4:
        return None
    if isinstance(f[2], str) or f[2] is None:
        layer = _layer_code(f[3])  # A: net, layer, width, ...
        if layer is None and len(f) >= 9:
            layer = _known_layer_code(f[8])  # E: parent, x1, ..., width, layer
        if layer is not None:
            return layer
    elif isinstance(f[3], str) or f[3] is None:
        layer = _layer_code(f[2])  # C: layer, net, width, ...
        if layer is not None:
            return layer
    # B 的起点损坏也可能表现为字符串；不能把它直接认成网络名。
    if len(f) >= 8 and _is_num(f[6]) and (len(f) == 8 or
            isinstance(f[8], str) or f[8] is None):
        return _layer_code(f[7])  # B: x1, y1, x2, y2, width, layer
    return None


def _parse_line_record(fields, known_nets=()):
    """LINE 候选布局解析；识别不了返回 None（计数告警，不编造）。

    A: ["LINE", id, net, layer, width, x1, y1, x2, y2, ...]
    B: ["LINE", id, x1, y1, x2, y2, width, layer, net?, ...]
    C: ["LINE", id, layer, net, width, x1, y1, x2, y2, ...]
    D: dict 尾巴含 net/layer/width/start/end 等显式键。
    坐标/线宽按 EPRU_UNIT_MM 换算（1 单位=1 mil，dot 实测定版）。
    """
    # 位置已定版时，坏坐标里的对象不能改写记录的层或端点。
    real_layer = _real_line_layer(fields)
    tail = {} if real_layer is not None and fields[2] == 0 else _dict_tail(fields)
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
    if real_layer is not None and nums((5, 6, 7, 8, 9)):
        layer, width = real_layer, f[9]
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


def _parse_arc_record(fields):
    """ARC 数组记录 -> trace dict（kind="arc"）或 None。

    dot 2026-12-30 01:00 独立试件定版（嘉立创 EDA 4.1.140）：
    ["ARC", id, 0, net, layer, x1, y1, x2, y2, angle_deg,
     width_mil, locked]，下标 3=net（可空，空 net 保留几何）、
    4=铜层 ID、5/6 起点、7/8 终点、9=有符号角（度，正为
    逆时针）、10=线宽 mil、11=锁定 0/1；坐标/线宽
    1 mil=0.0254mm。样本含 +90/-90/空网内层 45/锁定 120。

    只认这一定版形态：非铜层、线宽非正、角为 0 或 |角|>360、
    起终点重合但非整圆、锁定非 0/1 等退化/未确认形态返回
    None（上层计未提取灰灯），不把端点弦长冒充弧长——本结构
    不提供 length 字段，下游 trace 检查对弧段另行报灰。
    角度浮点容差：整圆判 |角| 与 360 差 <1e-6。
    """
    f = fields
    if len(f) < 12 or not _is_num(f[2]) \
            or not (isinstance(f[3], str) or f[3] is None) \
            or not all(_is_num(f[i]) for i in range(5, 11)):
        return None
    layer = _known_layer_code(f[4])
    if layer is None or layer not in EPRU_COPPER_LAYERS:
        return None
    angle, width = float(f[9]), f[10]
    if width <= 0 or angle == 0 or abs(angle) > 360.0 + 1e-6:
        return None
    locked_raw = f[11]
    if isinstance(locked_raw, bool):
        locked = locked_raw
    elif _is_num(locked_raw) and locked_raw in (0, 1):
        locked = bool(locked_raw)
    else:
        return None
    if (f[5], f[6]) == (f[7], f[8]) \
            and abs(abs(angle) - 360.0) > 1e-6:
        return None  # 起终重合又非整圆：几何退化，未确认
    net = f[3].strip() if isinstance(f[3], str) \
        and f[3].strip() else None
    return {"kind": "arc", "net": net,
            "layer_code": layer, "layer": _layer_name(layer),
            "width_mm": _epru_mm(width), "width_units": width,
            "points": [[_epru_mm(f[5]), _epru_mm(f[6])],
                       [_epru_mm(f[7]), _epru_mm(f[8])]],
            "points_units": [[f[5], f[6]], [f[7], f[8]]],
            "angle_deg": angle, "locked": locked,
            "layout": "real-epro"}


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
    # VIA ["VIA", id, 0, net, ruleName, x, y, hole_d, via_d, ...]
    # （v0.51 dot 定版：index4=ruleName，普通通孔为空串；
    # 跨度靠同文档 RULE blindVia 按 name 关联，见 bundle
    # 预扫描 _blind_via_rules/_resolve_via_span。index9 普通/
    # 盲/埋均为 0，不能据此判通孔。layer_code 如实 None）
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
        # v0.55（dot 2026-12-30 03:00 P0 真机反例）：layer12
        # 是 MULTI 多层，不等于 NPTH——空网镀孔曾被误判
        # NPTH（6 PAD 中 4 个镀孔全错、NPTH 5 而真值 1）。
        # 定版字段：下标 9 孔数组、12/13 孔相对铜中心偏移
        # (mil)、14 相对孔角、15 plated（1 镀/0 非镀）、
        # 16 padType。旧数组 SLOT=[总长,槽宽]（与 API
        # [槽宽,总长] 相反，CAM 刀径=槽宽）；SMD 无孔旧数组
        # 为 ROUND 0.03937mil 哨兵（外层+非镀才认无孔，
        # 不推断所有极小孔径无孔）。plated 缺失/非法、非镀
        # 带网、未知孔型、几何无效一律分类未知灰灯，
        # 不按 layer/空网猜 NPTH。
        hole = f[9] if len(f) > 9 else None
        hole_type = str(hole[0]).upper() if isinstance(
            hole, list) and hole else None
        plated_raw = f[15] if len(f) > 15 else None
        if isinstance(plated_raw, bool):
            plated = plated_raw
        elif _is_num(plated_raw) and plated_raw in (0, 1):
            plated = bool(plated_raw)
        else:
            plated = None
        offset_known = len(f) > 14 and nums((12, 13, 14)) \
            and _is_num(f[8])
        # v0.60（dot 2026-12-30 09:30 P0）：哨兵必须
        # plated is False 才认无孔。旧 `plated is not True`
        # 把 plated=None/2（缺失/非法）也吞成 SMD 无孔，
        # geometry_complete 假完整；plated=true+null 孔
        # 同样是声明矛盾。字段未知一律保灰，不假绿。
        sentinel_shape = (hole_type == "ROUND" and layer in (1, 2)
                    and isinstance(hole, list) and len(hole) >= 3
                    and _is_num(hole[1]) and _is_num(hole[2])
                    and abs(hole[1] - 0.03937) < 1e-5
                    and abs(hole[2] - 0.03937) < 1e-5)
        sentinel = sentinel_shape and plated is False
        hole_present = hole_type in ("ROUND", "SLOT") \
            and not sentinel
        geometry_valid, geometry_issue = True, None
        if sentinel:
            hole_present = False
        elif sentinel_shape:
            geometry_valid = False
            geometry_issue = ("SMD 哨兵尺寸但 plated 非 0"
                              "（缺失/非法/镀孔声明矛盾），"
                              "无孔未确认")
            hole_present = False
        elif hole is None:
            geometry_valid = False
            geometry_issue = ("孔数组为 null/缺失，与 plated "
                              "声明无法互证，无孔未确认")
            hole_present = False
        elif hole_type == "ROUND":
            if isinstance(hole, list) and len(hole) >= 3 \
                    and _is_num(hole[1]) and _is_num(hole[2]) \
                    and hole[1] > 0 and hole[2] > 0 \
                    and hole[1] == hole[2]:
                out["hole_diameter_mm"] = _epru_mm(hole[1])
            else:
                geometry_valid = False
                geometry_issue = "ROUND 孔径缺失/非正/两尺寸不一致"
        elif hole_type == "SLOT":
            # 旧数组 [SLOT, 总长, 槽宽]（dot CAM 定版）
            if isinstance(hole, list) and len(hole) >= 3 \
                    and _is_num(hole[1]) and _is_num(hole[2]) \
                    and hole[1] >= hole[2] > 0:
                out["slot_length_mm"] = _epru_mm(hole[1])
                out["slot_width_mm"] = _epru_mm(hole[2])
            else:
                geometry_valid = False
                geometry_issue = "SLOT 总长/槽宽缺失/非正/总长小于槽宽"
        else:
            geometry_valid = False
            geometry_issue = "孔型缺失/未识别（方孔等未实证）"
            hole_present = hole_type is not None
        if hole_present and not offset_known:
            geometry_valid = False
            geometry_issue = (geometry_issue or
                              "孔偏移/相对角字段缺失，孔中心未确认")
        conflict = bool(plated is False and out["net"]
                        and hole_present)
        is_npth = bool(plated is False and hole_present
                       and hole_type in ("ROUND", "SLOT")
                       and not conflict)
        out["npth"] = is_npth
        out["pth"] = bool(plated is True and hole_present
                          and hole_type in ("ROUND", "SLOT"))
        out["plated"] = plated
        out["hole_type"] = hole_type
        out["hole_present"] = bool(hole_present)
        if sentinel:
            out["no_hole_sentinel"] = True
        classification_unknown = bool(
            conflict or not geometry_valid
            or (hole_present and plated is None))
        out["hole_classification_unknown"] = classification_unknown
        if conflict:
            out["hole_issue"] = "plated=0 非镀却带网络名，矛盾不归类"
        elif hole_present and plated is None:
            out["hole_issue"] = "plated 位缺失/非法，镀孔非镀孔未确认"
        elif classification_unknown and geometry_issue:
            out["hole_issue"] = geometry_issue
        out["geometry_valid"] = geometry_valid
        if geometry_issue:
            out["geometry_issue"] = geometry_issue
        if hole_present and offset_known:
            # 孔中心=铜中心+R_CCW(padAngle)·offset（mil）
            rad = math.radians(float(f[8]))
            hx = f[6] + math.cos(rad) * f[12] \
                - math.sin(rad) * f[13]
            hy = f[7] + math.sin(rad) * f[12] \
                + math.cos(rad) * f[13]
            out["hole_x_mm"] = _epru_mm(hx)
            out["hole_y_mm"] = _epru_mm(hy)
            out["hole_offset_units"] = [f[12], f[13]]
            out["hole_relative_angle"] = f[14]
            if hole_type == "SLOT" and geometry_valid:
                # G85 刀具中心线端点：孔中心 ± (总长-槽宽)/2
                # 沿 padAngle+relativeAngle 方向
                theta = math.radians(float(f[8]) + float(f[14]))
                half = (hole[1] - hole[2]) / 2.0
                out["slot_endpoints_mm"] = [
                    [_epru_mm(hx - half * math.cos(theta)),
                     _epru_mm(hy - half * math.sin(theta))],
                    [_epru_mm(hx + half * math.cos(theta)),
                     _epru_mm(hy + half * math.sin(theta))]]
        number = str(f[5]).strip().upper()
        out["mounting_hole"] = bool(
            is_npth and geometry_valid
            and re.fullmatch(r"MH\d+", number))
        out["hole_purpose"] = (
            "mounting" if out["mounting_hole"] else "unknown")
        return out
    if rtype == "VIA" and len(f) >= 9 and _is_num(f[2]) \
            and (isinstance(f[3], str) or f[3] is None) \
            and (isinstance(f[4], str) or f[4] is None) \
            and nums((5, 6, 7, 8)) and f[7] > 0 and f[8] > 0:
        # v0.51：ruleName 空串=普通通孔声明；非空须同文档
        # RULE blindVia 关联才有跨度，此处先占位 unknown，
        # 由 bundle 预扫描结果在 _resolve_via_span 定版，
        # 关联不到绝不按 index9/孔径猜（灰灯）。
        rule_name = f[4].strip() if isinstance(f[4], str) \
            and f[4].strip() else None
        if rule_name is None:
            via_span = {"declared": "through", "via_kind": "through",
                        "rule_name": None,
                        "start_layer_code": None,
                        "end_layer_code": None,
                        "span_unknown": False,
                        "source": "rule_name_empty"}
        else:
            via_span = {"declared": "blind_via_rule",
                        "via_kind": "unknown",
                        "rule_name": rule_name,
                        "start_layer_code": None,
                        "end_layer_code": None,
                        "span_unknown": True,
                        "source": "pending_rule_lookup"}
        return {"net": f[3].strip() if isinstance(f[3], str)
                and f[3].strip() else None,
                "x_mm": _epru_mm(f[5]), "y_mm": _epru_mm(f[6]),
                "x_units": f[5], "y_units": f[6],
                "layer_code": None, "layer": None,
                "hole_diameter_mm": _epru_mm(f[7]),
                "diameter_mm": _epru_mm(f[7]),
                "diameter_units": f[7],
                "pad_diameter_mm": _epru_mm(f[8]),
                "rule_name": rule_name, "via_span": via_span,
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
    返回 (code|None, disabled)。旧数组形态见
    _parse_layer_record（v0.51 dot 定版）。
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


def _parse_layer_record(fields):
    """LAYER/LAYER_PHYS 记录 -> dict 或 None（v0.51 dot 定版）。

    旧数组形态（嘉立创 EDA 4.1.140 独立试件）：
    - LAYER ["LAYER", 1, "TOP", "Top Layer", 3, ...]：
      下标 1=层 ID、2=类型、3=名称、4=启用状态，
      3=启用确认、0=禁用（真机确认 0 vs 3）；其它非零
      值未覆盖，标 status="unconfirmed" 不计入确认候选，
      不一刀切当启用。
    - LAYER_PHYS ["LAYER_PHYS", 15, "", 0, 0, 0, 0]：
      下标 1=层 ID，其后为零厚度占位——不是物理叠层
      定版，placeholder=True，绝不计物理层数。
    dict 尾巴形态（旧候选）沿用 _layer_record_code 口径：
    use/used/enabled 为 False 才禁用，其余视为启用确认
    （v0.42 已定版口径，不回退）。
    返回 {code, status: enabled|disabled|unconfirmed,
    placeholder, layout}；识别不了返回 None。
    """
    f = fields
    rtype = str(f[0]).upper() if f else ""
    if rtype == "LAYER" and len(f) >= 5 and _is_num(f[1]) \
            and isinstance(f[2], str) and isinstance(f[3], str) \
            and _is_num(f[4]):
        code = _layer_code(f[1])
        if code is None:
            return None
        status = ("enabled" if f[4] == 3 else
                  "disabled" if f[4] == 0 else "unconfirmed")
        return {"code": code, "status": status,
                "placeholder": False, "layout": "real-epro",
                "layer_type": f[2], "name": f[3],
                "status_raw": f[4]}
    if rtype == "LAYER_PHYS" and len(f) >= 3 and _is_num(f[1]) \
            and isinstance(f[2], str):
        code = _layer_code(f[1])
        if code is None:
            return None
        rest = [v for v in f[3:] if _is_num(v)]
        placeholder = bool(rest) and all(v == 0 for v in rest)
        # 旧数组 LAYER_PHYS 物理语义未定版：零厚度是占位，
        # 非零数值含义同样未确认，一律 unconfirmed 不计层。
        return {"code": code, "status": "unconfirmed",
                "placeholder": placeholder, "layout": "real-epro"}
    code, disabled = _layer_record_code(f)
    if code is None:
        return None
    return {"code": code,
            "status": "disabled" if disabled else "enabled",
            "placeholder": False, "layout": "candidate"}


def _blind_via_rules(doc):
    """同文档 RULE blindVia 规则：{name: {(sta, end), ...}}。

    dot 定版形态：["RULE", "4", "blindVia", 1,
    {"blinds": {"content": [{"name": "CG_TOP_INNER1",
    "staLayerId": 1, "endLayerId": 15}, ...]}}]。
    同名多条不同起止层原样保留集合，上层判冲突灰灯，
    不擅自取一。形态不符的 RULE 记录忽略（不猜）。
    """
    rules = {}
    for r in _epru_resolved(doc):
        f = r["fields"]
        if r["type"] != "RULE" or len(f) < 5 \
                or f[2] != "blindVia" or not isinstance(f[4], dict):
            continue
        blinds = f[4].get("blinds")
        content = blinds.get("content") \
            if isinstance(blinds, dict) else None
        if not isinstance(content, list):
            continue
        for item in content:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            sta = _layer_code(item.get("staLayerId"))
            end = _layer_code(item.get("endLayerId"))
            if isinstance(name, str) and name.strip() \
                    and sta is not None and end is not None:
                rules.setdefault(name.strip(), set()).add((sta, end))
    return rules


def _resolve_via_span(via, rules, enabled_copper, known_copper):
    """按同文档 RULE 关联定版 VIA 跨度（原地改 via_span）。

    ruleName 非空但规则缺名/同名冲突（多组起止层）/起止层
    非铜层/起止相同/起止层在同文档 LAYER 中禁用、状态
    未确认或无记录 -> span_unknown=True 灰灯，绝不按
    index9 或孔径猜。定版后 via_kind 依外层（1/2）与
    内层（15+）之分标 declared blind/buried：1->15 盲、
    15->16 埋；1->2 等拿不准形态只报 span 不猜类型。
    返回 span 是否 unknown。
    """
    span = via.get("via_span")
    if not isinstance(span, dict) or not span.get("span_unknown"):
        return False
    name = span.get("rule_name")
    pairs = rules.get(name) if name else None
    issue = None
    if not pairs:
        issue = "同文档 RULE blindVia 无此规则名"
    elif len(pairs) > 1:
        issue = "同名 blindVia 规则起止层冲突"
    else:
        (sta, end), = pairs
        if sta == end or sta not in EPRU_COPPER_LAYERS \
                or end not in EPRU_COPPER_LAYERS:
            issue = "规则起止层非铜层或起止相同"
        elif sta not in enabled_copper or end not in enabled_copper:
            missing = [c for c in (sta, end)
                       if c not in enabled_copper]
            issue = ("规则起止层 " + "/".join(map(str, missing))
                     + (" 在同文档 LAYER 中禁用/状态未确认"
                        if any(c in known_copper for c in missing)
                        else " 在同文档无 LAYER 记录"))
        else:
            outer = {1, 2}
            if (sta in outer) != (end in outer):
                kind = "blind"
            elif sta not in outer and end not in outer:
                kind = "buried"
            else:
                kind = "unknown"  # 1->2 形态不猜类型
            span.update({"via_kind": kind,
                         "start_layer_code": sta,
                         "end_layer_code": end,
                         "span_unknown": False,
                         "source": "rule_blind_via"})
            return False
    span.update({"via_kind": "unknown", "span_unknown": True,
                 "source": "rule_lookup_failed",
                 "span_issue": issue})
    return True


def _array_center_rect(pads, version):
    """只认两种已对照顶铜和钢网的旧库中心矩形，孔属性仍未核实。"""
    center = [r for r in pads if r["fields"][6:8] == [0, 0]]
    if len(center) != 1:
        return None
    f = center[0]["fields"]
    if len(f) != 22 or f[2:5] != [0, "", 1] or f[8:10] != [0, None] \
            or f[11:17] != [[], 0, 0, 0, 1, 0] or f[21] != 0 \
            or any(type(f[i]) is not int for i in (2, 4, 6, 7, 8, 12, 13, 14, 15, 16, 21)) \
            or not re.fullmatch(r"[1-9][0-9]*", f[5]) \
            or sum(r["fields"][5] == f[5] for r in pads) != 1:
        return None
    shape = f[10]
    if not isinstance(shape, list) or shape[:1] != ["RECT"] or len(shape) < 3 \
            or any(_cf_safe_num(n) is None or _epru_mm(n) <= 0 for n in shape[1:3]):
        return None
    # 1.3 方形不带圆角项，1.8 矩形须明确为 0。不猜其他尾项与圆角。
    if version == "1.3":
        if len(shape) != 3 or shape[1] != shape[2] or f[17:21] != [2, 2, 0, 0] \
                or any(type(n) is not int for n in f[17:21]):
            return None
    elif version != "1.8" or shape[3:] != [0] or type(shape[3]) is not int \
            or f[17:21] != [None] * 4:
        return None
    return center[0]


def _array_footprint_template(doc):
    """局部过孔、可选中心矩形和应与 PAD_NET 对齐的全部标识。"""
    vias, pads, expected = [], [], {}
    for record in doc["_array_records"]:
        kind, f = record["type"], record["fields"]
        if kind not in ("PAD", "VIA"):
            continue
        if len(f) < 6 or not isinstance(f[1], str) or not re.fullmatch(
                r"e[0-9A-Fa-f]+", f[1]) or f[1] in expected:
            return None
        if kind == "PAD":
            if not isinstance(f[5], str) or not f[5]:
                return None
            expected[f[1]] = f[5]
            pads.append(record)
            continue
        # 只认空规则、无额外参数的库内通孔。拒绝 bool 冒充 0。
        if len(f) != 13 or f[3:5] != ["", ""] or f[10:12] != [None, None] \
                or any(type(f[i]) is not int or f[i] != 0 for i in (2, 9, 12)) \
                or any(_cf_safe_num(v) is None for v in f[5:9]) \
                or not 0 < _epru_mm(f[7]) < _epru_mm(f[8]):
            return None
        expected[f[1]] = f[1]
        vias.append(record)
    if not vias and not pads:
        return None
    version = doc["_array_records"][0]["fields"][2]
    return vias, expected, _array_center_rect(pads, version), pads


def _array_instance_footprint_refs(raw_refs, comp):
    """Strict provenance gate using the same footprint-value collector as metadata.

    Only a single exact, well-formed Footprint ATTR is a calibrated explicit
    authority.  Other recognized reference aliases can corroborate it but
    cannot silently disagree, or enable fallback when malformed.  Retain the
    original strict raw UUID and single-authority gate. No reference present
    is distinguished from a reference present but invalid.
    """
    sources = []
    primary = []
    for f in raw_refs:
        (parent, key, value), modern = _array_attr_fields(f)
        if not modern or parent != comp[1]:
            return None, False
        if key.lower() not in _CF_TEXT_KEYS["footprint_ref"] \
                or not isinstance(value, str) or not value \
                or value.strip() != value:
            return None, False
        sources.append({key: value})
        if key == "Footprint":
            primary.append(value)
    tail = _dict_tail(comp)
    sources.append(tail)
    # Same normalization and conflict logic as _component_fields.
    value, state = _cf_field(sources, _CF_TEXT_KEYS["footprint_ref"])
    tail_ref_present = any(k in _CF_TEXT_KEYS["footprint_ref"]
                           for k, _v in _cf_prepare([tail]))
    if not raw_refs and not tail_ref_present:
        return None, True
    if state is not None or len(primary) != 1 or value != primary[0]:
        return None, False
    return primary[0], False


def _array_source_hole_candidate(p, comp, version, net, declared_nets,
                                 provenance_ok):
    """Only calibrated legacy footprint PAD declarations, never physical IR.

    This narrow source-only result neither validates CAM nor proves PTH/NPTH,
    layer span, annular rings, whole-board geometry or fabrication eligibility.
    Retain the parent binding's hole_classification_unknown and physical pads,
    vias, VIP/rules untouched.  Known exact forms: 1.8 explicit round,
    1.8 legacy round with extended tail, and 1.6 slot.
    """
    base = {"status": "unknown", "candidate_only": True,
            "feeds_coupon": False, "geometry_complete": False,
            "physical_validation": "unverified"}
    def unknown(reason):
        return {**base, "reason": reason}

    if not provenance_ok:
        return unknown("instance_or_library_provenance_conflict")
    if not isinstance(net, str) or not net or net.strip() != net \
            or declared_nets.get(net, 0) != 1:
        return unknown("net_not_uniquely_declared")
    if len(p) not in (22, 27) or type(p[2]) is not int or p[2] != 0 \
            or p[3] != "" or type(p[4]) is not int or p[4] != 12 \
            or p[11] != [] or type(p[16]) is not int or p[16] != 0:
        return unknown("unsupported_pad_record_or_layer")
    if type(p[15]) is not int or p[15] != 1:
        return unknown("plated_bit_not_unambiguously_one")
    if any(_cf_safe_num(p[i]) is None for i in (6, 7, 8, 12, 13, 14)) \
            or p[8] not in (0, 90, 180, 270) \
            or p[14] not in (0, 90, 180, 270):
        return unknown("unverified_pad_transform")
    # Restrict to the calibrated numerical region; do not invent a transform
    # for non-negligible offsets or extreme coordinates/dimensions.
    if any(abs(p[i]) > 100000 for i in (6, 7)) \
            or any(abs(p[i]) > 0.01 for i in (12, 13)):
        return unknown("unverified_local_center_or_offset")

    h, sh = p[9], p[10]
    if not isinstance(h, list) or len(h) != 3 \
            or not all(_cf_safe_num(v) is not None for v in h[1:]) \
            or not 0.1 <= h[2] * EPRU_UNIT_MM <= h[1] * EPRU_UNIT_MM <= 10:
        return unknown("missing_or_invalid_hole_dimensions")
    if not isinstance(sh, list) or len(sh) < 3 \
            or any(_cf_safe_num(v) is None or v <= 0 for v in sh[1:3]):
        return unknown("missing_or_invalid_copper_shape")
    is_int_zero = lambda v: type(v) is int and v == 0
    explicit_tail = (len(p) == 22 and p[17:21] == [None] * 4
                     and is_int_zero(p[21]))
    legacy_slot_tail = (len(p) == 22 and p[17:22] == [2, 2, 0, 0, 0]
                        and all(type(v) is int for v in p[17:22]))
    legacy_round_tail = (len(p) == 27
                         and p[17:22] == [4, 4, 0, 0, 0]
                         and all(type(v) is int for v in p[17:22])
                         and p[22:26] == [None] * 4 and p[26] == [])
    if h[0] == "ROUND":
        if version != "1.8" or not (explicit_tail or legacy_round_tail) \
                or h[1] != h[2] or p[8] != 0 or p[14] != 0:
            return unknown("unverified_round_layout")
        ellipse = sh[0] == "ELLIPSE" and len(sh) == 3 and sh[1] == sh[2]
        rectangle = (sh[0] == "RECT" and len(sh) == 4
                     and is_int_zero(sh[3]))
        if not (ellipse or rectangle) or min(sh[1:3]) < h[1]:
            return unknown("round_copper_hole_mismatch")
        if explicit_tail and (min(sh[1:3]) <= h[1]):
            return unknown("unverified_round_zero_ring_shape")
        if legacy_round_tail and (
                not ellipse or min(sh[1:3]) != h[1] or p[12:14] != [0, 0]):
            return unknown("unverified_legacy_round_shape")
        shape_layout = ("legacy-round-extended" if legacy_round_tail
                        else "explicit-round")
    elif h[0] == "SLOT":
        if version != "1.6" or not legacy_slot_tail or h[1] <= h[2] \
                or p[12:14] != [0, 0] or sh[0] != "OVAL" or len(sh) != 3:
            return unknown("unverified_slot_layout")
        axial, transverse = ((sh[2], sh[1]) if p[14] % 180 == 90
                             else (sh[1], sh[2]))
        if axial <= h[1] or transverse <= h[2]:
            return unknown("slot_copper_hole_mismatch")
        shape_layout = "legacy-slot"
    else:
        return unknown("unsupported_hole_shape")

    # Only the parent geometry gate's accepted top-side rigid 0/90 transform
    # can reach here.  Never claim a physical layer span or copper annulus.
    dx, dy = p[6:8]
    if comp[6] == 90:
        dx, dy = -dy, dx
    center = [round((comp[4] + dx) * EPRU_UNIT_MM, 9),
              round((comp[5] + dy) * EPRU_UNIT_MM, 9)]
    out = {**base, "status": "source_candidate",
           "layout": shape_layout,
           "declared_hole_type": h[0], "declared_plated": True,
           "declared_pad_layer_code": p[4],
           "declared_hole_length_mm": round(h[1] * EPRU_UNIT_MM, 9),
           "declared_hole_width_mm": round(h[2] * EPRU_UNIT_MM, 9),
           "source_pad_center_mm": center,
           "raw_hole_offset_mil": p[12:14],
           "local_pad_angle_deg": p[8], "local_hole_angle_deg": p[14],
           "declared_copper_shape": sh[0],
           "declared_copper_wh_mm": [
               round(x * EPRU_UNIT_MM, 9) for x in sh[1:3]],
           "hole_center_status": ("source_zero_offset"
                                  if p[12:14] == [0, 0]
                                  else "unresolved_small_nonzero_offset")}
    # Nonzero offsets in real Kraken are below recorded CAM drill rounding:
    # retain the raw offset, do not claim validated transformed hole centers.
    if p[12:14] == [0, 0]:
        out["source_hole_center_mm"] = center
        if h[0] == "SLOT":
            axis = (comp[6] + p[8] + p[14]) % 180
            half = (h[1] - h[2]) * EPRU_UNIT_MM / 2
            ux, uy = (1, 0) if axis == 0 else (0, 1)
            out["source_slot_axis_deg"] = axis
            out["source_slot_endpoints_mm"] = [
                [round(center[0] + sign * half * ux, 9),
                 round(center[1] + sign * half * uy, 9)]
                for sign in (-1, 1)]
    return out


def _array_source_hole_provenance(lib, ref, comp, attrs, bad_uuid,
                                 project_footprints):
    if ref in (bad_uuid or set()):
        return False
    # Library HEAD UUID is optional in calibrated legacy templates, but an
    # explicitly present UUID must match the selected exact archive library.
    heads = [r["fields"] for r in lib["_array_records"] if r["type"] == "HEAD"]
    if len(heads) > 1:
        return False
    if heads:
        if len(heads[0]) != 2 or not isinstance(heads[0][1], dict):
            return False
        if "uuid" in heads[0][1] and heads[0][1]["uuid"] != ref:
            return False
        title = (project_footprints or {}).get(ref)
        if title and "title" in heads[0][1] and (
                not isinstance(heads[0][1]["title"], str)
                or heads[0][1]["title"].strip() != title):
            return False
    positional = {"x": comp[4], "y": comp[5], "angle": comp[6],
                  "layerId": comp[3]}
    fields = _cf_collect(attrs + [_dict_tail(comp), positional],
                         _CF_COMPONENT_KEY_MAP, _CF_COMPONENT_FIELDS)
    return all(fields[key][1] is None and fields[key][0] == val
               for key, val in (("x", comp[4]), ("y", comp[5]),
                                ("angle", comp[6]), ("layer_code", comp[3])))


def _array_rotated_identity_source_ok(comp, ref, lib, attrs, raw_attrs,
                                      designators, label_counts, id_counts,
                                      channel_counts, strict_footprints):
    """Narrow, IOX-calibrated source identity gate; never placement geometry.

    Only observed signed/cardinal/diagonal values from actual 1.8 top-side
    RECT SMD instances.  The legacy 0/90° geometry gate remains separate.
    Component/pad identity is taken from unique raw source records, *not*
    inferred from symmetry, pad positions, a nearest CAM flash, or net names.
    """
    cid = comp[1]
    if (type(comp[6]) is not int or comp[6] not in (-135, -90, -45, 135, 180)
            or not re.fullmatch(r"e[0-9]{1,12}", cid)
            or comp[2:4] != [0, 1] or comp[8] != 0
            or any(type(comp[i]) is not int for i in (2, 3, 8))
            or any(_cf_safe_num(comp[i]) is None or abs(comp[i]) > 100000
                   for i in (4, 5))
            or not isinstance(comp[7], dict)
            or not re.fullmatch(r"[0-9a-f]{32}", ref)
            or ref not in (strict_footprints or {})):
        return False
    meta = comp[7]
    required = {"Unique ID", "Channel ID", "Reuse Block", "Group ID"}
    if (not required <= set(meta) or set(meta) - required - {"Description", "Value"}
            or meta["Reuse Block"] != "" or meta["Group ID"] != ""
            or not all(isinstance(meta[k], str) and len(meta[k]) <= 4096
                       for k in meta)
            or any(any(ord(ch) < 32 or ord(ch) == 127 for ch in meta[k])
                   for k in meta)
            or not meta["Unique ID"] or meta["Unique ID"].strip() != meta["Unique ID"]
            or not meta["Channel ID"] or meta["Channel ID"].strip() != meta["Channel ID"]
            or id_counts.get(meta["Unique ID"]) != 1
            or channel_counts.get(meta["Channel ID"]) != 1):
        return False
    heads = [r["fields"] for r in lib["_array_records"] if r["type"] == "HEAD"]
    if (len(heads) != 1 or len(heads[0]) != 2 or not isinstance(heads[0][1], dict)
            or heads[0][1].get("uuid") != ref
            or heads[0][1].get("title") != strict_footprints[ref]):
        return False
    # Validate every attached raw ATTR, including hidden coords; malformed
    # modern rows must not disappear in the legacy attribute collector.
    raw_by_name = {}
    for a in raw_attrs:
        (parent, key, value), modern = _array_attr_fields(a)
        if (not modern or parent != cid or type(a[2]) is not int or a[2] != 0
                or type(a[4]) is not int or a[4] != 3
                or (a[5] is not None and abs(a[5]) > 100000)
                or (a[6] is not None and abs(a[6]) > 100000)):
            return False
        raw_by_name.setdefault(key.lower(), []).append(value)
    label = designators.get(cid, "")
    if (not re.fullmatch(r"[A-Za-z]+[0-9]+", label)
            or raw_by_name.get("designator") != [label]
            or label_counts.get(_canonical_id_text(label)) != 1
            or raw_by_name.get("footprint") != [ref]):
        return False
    expected = {"x": comp[4], "y": comp[5], "angle": comp[6] % 360,
                "layer_code": comp[3]}
    for key, values in raw_by_name.items():
        target = _CF_COMPONENT_KEY_MAP.get(key)
        if target is None or target[0] not in expected:
            continue
        if len(values) != 1:
            return False
        value, malformed = _cf_normalize(values[0], target[1])
        if malformed or value != expected[target[0]]:
            return False
    positional = {"x": comp[4], "y": comp[5], "angle": comp[6],
                  "layerId": comp[3]}
    fields = _cf_collect(attrs + [meta, positional], _CF_COMPONENT_KEY_MAP,
                         _CF_COMPONENT_FIELDS)
    return (all(fields[k][1] is None and fields[k][0] == val
                for k, val in expected.items())
            and fields["footprint_ref"] == (ref, None))


def _array_rotated_smt_pad_source_ok(p):
    """Only actual calibrated 1.8 extended RECT SMD raw record forms.

    These fields only qualify the *identity join*; shape/angle/size are not
    emitted as physical copper, and no raw hole bit is promoted.
    """
    if (len(p) != 27 or type(p[2]) is not int or p[2] != 0 or p[3] != ""
            or type(p[4]) is not int or p[4] != 1
            or not isinstance(p[5], str) or not re.fullmatch(r"[1-9][0-9]{0,5}", p[5])
            or any(_cf_safe_num(p[i]) is None or abs(p[i]) > 100000
                   for i in (6, 7))
            or type(p[8]) is not int or p[8] not in (0, 180)
            or p[9] is not None or p[11] != [] or p[14] is not None
            or any(type(p[i]) is not int for i in (12, 13, 15, 16, 21))
            or p[12:14] != [0, 0] or p[15:17] != [1, 0]
            or p[21] != 0 or p[22:26] != [None] * 4 or p[26] != []):
        return False
    shape = p[10]
    if (not isinstance(shape, list) or len(shape) != 4 or shape[0] != "RECT"
            or any(_cf_safe_num(v) is None or not 0 < v <= 100000
                   for v in shape[1:3]) or type(shape[3]) is not int
            or shape[3] != 0):
        return False
    tail = p[17:21]
    return (tail == [None] * 4 or (
            tail in ([2, 2, -3937.008, -3937.008], [1.969, 1.969, 0, 0])
            and all(_cf_safe_num(v) is not None for v in tail)))


def _array_instance_geometry(docs, archive, project_devices=None,
                             project_footprint_uuid_conflicts=None,
                             project_footprints=None,
                             strict_rotated_footprints=None):
    """BrewHA U11/U41、STM32 课程板 U2 同提交钻孔表和双面铜图核对。

    v1.99.41（dot 02:38 Origin 多板）：原单板门控扩展到同 archive 的
    多块 PCB（每块严格独立索引；共享库只扫描一次）；仍只展开顶层
    0/90°、显式唯一引用且 PAD_NET 全集吻合的实例。中心矩形仅限已
    核对的 90° 放置；派生几何不重复记入板级记录提取率。任一板/
    记录/库不合法则整批不输出，保持保守。
    """
    boards = [d for d in docs if d["kind"] == "pcb"]
    if not boards or not archive or any(
            d["format"] != "epru-array" or d["truncated"]
            or len(d["warnings"]) != d["_empty_arrays"] for d in docs):
        return [], [], []
    exts = archive["member_extensions"]
    if exts.get(".epcb") != len(boards):
        return [], [], []
    _board_paths = [b["path"] for b in boards]
    if len(set(_board_paths)) != len(_board_paths) or any(
            not re.fullmatch(r"PCB/[0-9a-f]{32}\.epcb", x)
            for x in _board_paths):
        return [], [], []

    def header(d, kind, versions):
        rows = d["_array_records"]
        return (rows and d["record_counts"].get("DOCTYPE") == 1
                and not d["record_counts"].get("DOCHEAD")
                and rows[0]["fields"] in [["DOCTYPE", kind, v] for v in versions])

    if any(not header(b, "PCB", ("1.7", "1.8")) or b["bad_lines"]
           for b in boards):
        return [], [], []
    libraries = {}
    for doc in docs:
        if not doc["path"].lower().endswith(".efoo"):
            continue
        key = doc["name"].lower()
        if key in libraries or not re.fullmatch(
                r"(?:[0-9a-f]{16}|[0-9a-f]{32})", key) \
                or doc["path"] != f"FOOTPRINT/{key}.efoo":
            return [], [], []
        libraries[key] = doc
    if len(libraries) != exts.get(".efoo"):
        return [], [], []

    templates, result, pads, pth_pads = {}, [], [], []
    _multi = len(boards) > 1

    def _id(board, cid, local):
        if _multi:
            return f"{board['path']}/{cid}/{local}"
        return f"{cid}/{local}"

    for board in boards:
        # 按原始行检查重复绑定，不能让后写胜消除冲突。先建索引，库只扫描一次。
        components, refs, pins, attr_ids = {}, {}, {}, set()
        device_vals = {}
        declared_nets = {}
        board_attrs = _epru_attr_multi_map(board)
        designators, label_counts = {}, {}
        raw_attrs, id_counts, channel_counts, strict_named_nets = {}, {}, {}, set()
        for record in board["_array_records"]:
            kind, f = record["type"], record["fields"]
            if kind == "COMPONENT":
                if len(f) != 9 or not isinstance(f[1], str) or f[1] in components:
                    return [], [], []
                components[f[1]] = f
                if isinstance(f[7], dict):
                    for field, index in (("Unique ID", id_counts), ("Channel ID", channel_counts)):
                        val = f[7].get(field)
                        if isinstance(val, str):
                            index[val] = index.get(val, 0) + 1
            elif kind == "ATTR":
                if len(f) != 22 or not all(isinstance(f[i], str) for i in (1, 3, 7)) \
                        or f[1] in attr_ids:
                    return [], [], []
                attr_ids.add(f[1])
                raw_attrs.setdefault(f[3], []).append(f)
                attr = _canonical_id_text(f[7])
                # Same reference alias set as metadata, plus old unsupported
                # aliases that must never unlock a Device fallback.
                if f[7].lower() in _CF_TEXT_KEYS["footprint_ref"] \
                        or attr in ("FOOTPRINT", "FOOTPRINTID", "FOOTPRINT_REF", "封装"):
                    refs.setdefault(f[3], []).append(f)
                elif attr == "DEVICE":
                    _, modern = _array_attr_fields(f)
                    device_vals.setdefault(f[3], []).append(
                        f[8] if modern and isinstance(f[8], str)
                        and f[8] and f[8].strip() == f[8] else None)
                elif attr == "DESIGNATOR":
                    # 位号只用于展示，冲突时保留实例 ID，不按位号选封装。
                    label = f[8] if isinstance(f[8], str) and len(f[8]) <= 80 else ""
                    designators[f[3]] = label if f[3] not in designators else ""
                    key = _canonical_id_text(label)
                    label_counts[key] = label_counts.get(key, 0) + 1
            elif kind == "NET":
                if len(f) > 1 and isinstance(f[1], str):
                    # A malformed duplicate cannot be ignored to leave a
                    # misleading uniquely declared net.
                    declared_nets[f[1]] = declared_nets.get(f[1], 0) + (
                        1 if len(f) == 8 else 2)
                    if (len(f) == 8 and re.fullmatch(r"[A-Za-z0-9_.$+/-]{1,256}", f[1])
                            and f[2:] == [None, None, 1, None, 0, None]
                            and type(f[4]) is int and type(f[6]) is int):
                        strict_named_nets.add(f[1])
            elif kind == "PAD_NET":
                _pn6 = (len(f) == 6 and type(f[5]) is int and f[5] == 0
                        and all(isinstance(v, str) for v in f[1:5]))
                if not _pn6 and (len(f) != 5
                                 or not all(isinstance(v, str) for v in f[1:])):
                    return [], [], []
                pins.setdefault(f[1], []).append(f)

        for cid, comp in components.items():
            selected, fallback_allowed = _array_instance_footprint_refs(
                refs.get(cid, []), comp)
            keys = [selected] if selected is not None else []
            from_device = False
            # v1.99.55（dot 02:41 STM legacy）：无显式 Footprint 引用时，
            # 仅允许 project.json Device→Footprint 唯一映射回退到库；
            # 显式引用存在（含冲突/畸形）或 Device 重复一律不回退。
            if not keys and fallback_allowed and project_devices:
                _dvals = device_vals.get(cid) or []
                if len(_dvals) == 1 and _dvals[0]:
                    _fp = project_devices.get(_dvals[0])
                    if isinstance(_fp, str) and _fp in libraries:
                        keys = [_fp]
                        from_device = True
            if len(keys) != 1 or not isinstance(keys[0], str) or keys[0] not in libraries:
                continue
            lib = libraries[keys[0]]
            _lib_has_via = bool(lib["record_counts"].get("VIA"))
            _lib_has_pad = bool(lib["record_counts"].get("PAD"))
            if not _lib_has_via and not _lib_has_pad:
                continue
            identity_only = False
            if not re.fullmatch(r"e[0-9]+", cid) or comp[2:4] != [0, 1] \
                    or not (comp[8] == 0 or (from_device and comp[8] == 1)) \
                    or any(type(comp[i]) is not int for i in (2, 3, 8)) \
                    or any(_cf_safe_num(v) is None for v in comp[4:7]) or comp[6] not in (0, 90) \
                    or not isinstance(comp[7], dict) or comp[7].get("Reuse Block") != "" \
                    or comp[7].get("Group ID") != "" or set(comp[7]) - {
                        "Unique ID", "Reuse Block", "Group ID", "Channel ID", "Standardization Check"}:
                # Separate source-only extension. Never pass these instances to
                # the old placement geometry path below (including nested VIA,
                # center RECT, and source hole center/slot transformations).
                if (_multi or from_device or _lib_has_via
                        or not header(board, "PCB", ("1.8",))
                        or not header(lib, "FOOTPRINT", ("1.8",))
                        or not _array_rotated_identity_source_ok(
                            comp, keys[0], lib, board_attrs.get(cid, []),
                            raw_attrs.get(cid, []), designators, label_counts,
                            id_counts, channel_counts, strict_rotated_footprints)):
                    continue
                identity_only = True
            if keys[0] not in templates:
                templates[keys[0]] = _array_footprint_template(lib)
            _vers = ("1.3", "1.6", "1.8") if from_device else ("1.3", "1.8")
            template = (templates[keys[0]]
                        if templates[keys[0]] is not None
                        and header(lib, "FOOTPRINT", _vers) else None)
            if not template:
                continue
            vias, expected, rect, _pad_records = template
            links = pins.get(cid, [])
            raw_link_count = len(links)
            if len({f[4] for f in links}) != len(links):
                continue
            # v1.99.17（dot 02:41 Kraken）：真实 1.8 PAD_NET 含 55 条
            # 空号+空网+local_id 不在真实库 PAD 的占位；仅当同时满足
            # 三条才过滤，任何非空/歧义/重复仍保并走后续拒绝。
            links = [f for f in links if not (
                not str(f[2] if len(f) > 2 else "").strip()
                and not str(f[3] if len(f) > 3 else "").strip()
                and (f[4] if len(f) > 4 else None) not in expected)]
            nets = {f[4]: f[3] for f in links}
            if len(links) != len(nets) or len(links) != len(expected) or any(
                    expected.get(f[4]) != f[2] for f in links):
                continue
            if identity_only:
                # Require the complete raw PAD_NET bijection with uniquely
                # declared nonempty NET names, no normalized/wrong IDs, duplicate
                # pin numbers, local-coordinate ambiguity, unsupported shapes or
                # physical-hole records. The calibrated IOX extended records use
                # exactly the five-field PAD_NET form. No geometry transformation.
                if (rect is not None or vias or not _pad_records
                        or raw_link_count != len(links)
                        or len({r["fields"][5] for r in _pad_records}) != len(_pad_records)
                        or any(not _array_rotated_smt_pad_source_ok(r["fields"])
                               for r in _pad_records)
                        or len({tuple(r["fields"][6:8]) for r in _pad_records}) != len(_pad_records)
                        or any(len(f) != 5 or f[3] not in strict_named_nets
                               or declared_nets.get(f[3]) != 1 for f in links)):
                    continue
                for rec in _pad_records:
                    p = rec["fields"]
                    pth_pads.append({
                        "id": _id(board, cid, p[1]), "layout": "epro-footprint-pad-binding",
                        "document": board["path"], "component_id": cid,
                        "footprint_document": lib["path"], "local_id": p[1],
                        "line_no": rec["line_no"], "number": p[5], "net": nets[p[1]],
                        "source_only_candidate": True, "source_identity_only": True,
                        "geometry_complete": False, "hole_classification_unknown": True,
                        "local_x_units": p[6], "local_y_units": p[7],
                        "source_identity_evidence": {
                            "candidate_only": True, "feeds_coupon": False,
                            "physical_validation": "unverified",
                            "transform_status": "source_declared_only",
                            "raw_component_xy_units": comp[4:6],
                            "raw_component_angle_deg": comp[6],
                            "raw_component_layer_code": comp[3],
                            "raw_pad_layer_code": p[4], "raw_pad_angle_deg": p[8],
                            "raw_designator": designators[cid],
                            "authority": "unique_source_component_footprint_pad_net",
                        },
                        "source_hole_candidate": {
                            "status": "unknown", "candidate_only": True,
                            "feeds_coupon": False, "geometry_complete": False,
                            "physical_validation": "unverified",
                            "reason": "identity_only_transform_unverified",
                        },
                    })
                continue
            if rect is not None and comp[6] == 90:
                p = rect["fields"]
                # 宽高按焊盘局部轴保存，板面方向由 angle 指定，不能用短边冒充直径。
                pad = {
                    "id": _id(board, cid, p[1]), "layout": "epro-footprint-rect",
                    "document": board["path"], "component_id": cid,
                    "footprint_document": lib["path"], "local_id": p[1],
                    "line_no": rect["line_no"], "number": p[5],
                    "net": nets[p[1]].strip() or None, "layer_code": 1, "layer": _layer_name(1),
                    "x_units": comp[4], "y_units": comp[5],
                    "x_mm": _epru_mm(comp[4]), "y_mm": _epru_mm(comp[5]),
                    "angle": 90, "shape": "RECT", "hole_classification_unknown": True,
                    "pad_width_mm": _epru_mm(p[10][1]), "pad_height_mm": _epru_mm(p[10][2]),
                }
                label = designators.get(cid, "")
                if re.fullmatch(r"[A-Za-z]+[0-9]+", label) and label_counts[_canonical_id_text(label)] == 1:
                    pad["name"] = f"{label}.{p[5]}"
                pads.append(pad)
            # v1.99.15（dot 02:04 Kraken）：纯 PTH 库（无嵌套 VIA）且
            # 显式 Ref + 唯一 PAD_NET 双射时，保留 source-only 通孔候选；
            # 不冒充铜环/整板几何/制造订单；position 未逐字段定版不编造。
            # v1.99.27（dot 02:41 STM）：混合库（含嵌套 VIA 亦有 PAD）也
            # 单独输出 generic source-only pad binding；不冒充孔/铜环，
            # VIA 仍走原 via 提取，PAD_NET 全集双射门槛不变。
            if rect is None:
                _version = lib["_array_records"][0]["fields"][2]
                _hole_provenance = _array_source_hole_provenance(
                    lib, keys[0], comp, board_attrs.get(cid, []),
                    project_footprint_uuid_conflicts, project_footprints)
                for _prec in _pad_records:
                    _p = _prec["fields"]
                    _pnet = nets.get(_p[1])
                    if _pnet is None:
                        continue
                    _b = {
                        "id": _id(board, cid, _p[1]),
                        "layout": "epro-footprint-pad-binding",
                        "document": board["path"],
                        "component_id": cid,
                        "footprint_document": lib["path"],
                        "local_id": _p[1], "line_no": _prec["line_no"],
                        "number": _p[5],
                        "net": _pnet.strip() or None,
                        "source_only_candidate": True,
                        "geometry_complete": False,
                        "hole_classification_unknown": True,
                    }
                    # v1.99.34（dot 02:38 Origin）：仅原样保留库内局部中心
                    # 单位（PAD f[6],f[7]）供跨板同引用分歧识别，不换算/mm、
                    # 不声明整板几何或孔属性。
                    if len(_p) >= 8 and type(_p[6]) is not bool \
                            and type(_p[7]) is not bool \
                            and _cf_safe_num(_p[6]) is not None \
                            and _cf_safe_num(_p[7]) is not None:
                        _b["local_x_units"] = _p[6]
                        _b["local_y_units"] = _p[7]
                    # Additional statement about the raw declaration only.
                    # Do not use it for physical pads/vias/VIP or rule values.
                    _b["source_hole_candidate"] = _array_source_hole_candidate(
                        _p, comp, _version, _pnet, declared_nets,
                        _hole_provenance)
                    pth_pads.append(_b)
            for rec in vias:
                v = rec["fields"]
                dx, dy = v[5:7]
                if comp[6] == 90:
                    dx, dy = -dy, dx
                placed = v.copy()
                placed[3] = nets[v[1]]
                placed[5:7] = [comp[4] + dx, comp[5] + dy]
                parsed = _parse_point_record(placed)
                result.append({**parsed, "layout": "epro-footprint-via",
                               "id": _id(board, cid, v[1]), "document": board["path"],
                               "component_id": cid, "footprint_document": lib["path"],
                               "local_id": v[1], "line_no": rec["line_no"]})
    return result, pads, pth_pads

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
              "npth_holes": [], "npth_declared_holes": [],
              "outline": None, "layer_codes_used": set(),
              "copper_layer_codes_used": set(), "unextracted": {},
              "unextracted_by_document": {}, "extraction": {},
              "has_pcb_doc": False, "pad_via_records": 0,
              # v0.51：逻辑启用铜层（LAYER 状态确认）与物理
              # 叠层分开；占位/状态未确认/span 未知均灰灯计数
              "logical_enabled_copper_layers": set(),
              "layer_phys_placeholder_count": 0,
              "layer_status_unconfirmed": 0,
              "via_span_unknown": 0, "arc_traces": 0,
              "pad_hole_unknown": 0}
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
        # v0.51 预扫描：VIA 跨度靠同文档 RULE blindVia 关联，
        # 且起止层须同文档 LAYER 启用确认；记录顺序不定，
        # 先扫一遍再进主循环定版 span。
        blind_rules = _blind_via_rules(doc)
        doc_enabled_copper, doc_known_copper = set(), set()
        for r in _epru_resolved(doc):
            if r["type"] != "LAYER":
                continue
            parsed_layer = _parse_layer_record(r["fields"])
            if parsed_layer and parsed_layer["code"] \
                    in EPRU_COPPER_LAYERS:
                doc_known_copper.add(parsed_layer["code"])
                if parsed_layer["status"] == "enabled":
                    doc_enabled_copper.add(parsed_layer["code"])
                else:
                    doc_enabled_copper.discard(parsed_layer["code"])
        outline_pts = []
        outline_paths = []
        outline_bad = bool(doc.get("outline_parse_error"))
        if outline_bad:
            _warn(warnings, doc["path"], 0,
                  "板框相关记录存在 JSON 解析失败，不能忽略坏行后用"
                  "局部尺寸判绿，板框尺寸待确认")
        for r in _epru_resolved(doc):
            f = r["fields"]
            rid = f[1] if len(f) > 1 else None
            if r["type"] == "COMPONENT":
                layer = _layer_code(f[5]) if len(f) > 5 else None
                if layer is not None:
                    bundle["layer_codes_used"].add(layer)
            elif r["type"] in ("LAYER", "LAYER_PHYS"):
                parsed_layer = _parse_layer_record(f)
                note_extraction(r["type"], parsed_layer is not None)
                if parsed_layer is None:
                    note_unextracted(doc, r["type"])
                    continue
                code = parsed_layer["code"]
                if parsed_layer["placeholder"]:
                    # LAYER_PHYS 零厚度占位：识别但不定版
                    # 物理层，不进 layer_codes_used/物理计数
                    bundle["layer_phys_placeholder_count"] += 1
                    continue
                if parsed_layer["status"] == "unconfirmed":
                    # 状态非 3/0（或 LAYER_PHYS 旧数组）：
                    # 未确认不计入候选，灰灯计数（v0.51）
                    bundle["layer_status_unconfirmed"] += 1
                    continue
                # 禁用模板层不计；隐藏但启用（visible:false）
                # 的内层仍计入层数下界。逻辑启用铜层单列，
                # 与物理叠层分开报告（v0.51）。
                if parsed_layer["status"] == "enabled":
                    bundle["layer_codes_used"].add(code)
                    if r["type"] == "LAYER" \
                            and code in EPRU_COPPER_LAYERS:
                        bundle["logical_enabled_copper_layers"].add(
                            code)
            elif r["type"] == "LINE":
                parsed = _parse_line_record(f, known_nets)
                note_extraction("LINE", parsed is not None)
                if parsed is None:
                    note_unextracted(doc, "LINE")
                    if _unparsed_line_layer(f) in EPRU_BOARD_OUTLINE_LAYERS:
                        outline_bad = True
                        _warn(warnings, doc["path"], r["line_no"],
                              "旧数组板框层 LINE 字段无效，不能仅按剩余"
                              "轮廓计算尺寸，板框尺寸待确认")
                    continue
                if parsed["layer_code"] is not None:
                    bundle["layer_codes_used"].add(parsed["layer_code"])
                if parsed["layer_code"] in EPRU_BOARD_OUTLINE_LAYERS:
                    # v1.50/v1.55：旧数组板框层 LINE（7/11）须构成闭合链并由
                    # _outline_chain_error 统一验拓扑；开放/混排 ARC
                    # 等保守灰灯（保持旧闭合 4 LINE 样本兼容）。
                    pts_line = [tuple(p) for p in parsed["points_units"]]
                    if len(pts_line) >= 2:
                        outline_paths.append(pts_line)
                        outline_pts.extend(pts_line)
                    else:
                        outline_bad = True
                        _warn(warnings, doc["path"], r["line_no"],
                              "旧数组板框层 LINE 坐标无效，板框尺寸"
                              "待确认")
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
                    # 旧数组点列多边形按闭合约定补首点；扁平 L 路径
                    # 不补，开放链仍由 _outline_chain_error 判灰。
                    tail_path = f[-1] if f and isinstance(
                        f[-1], (list, tuple)) else None
                    if pts and tail_path and isinstance(
                            tail_path[0], (list, tuple)) and len(pts) >= 3 \
                            and tuple(pts[0]) != tuple(pts[-1]):
                        pts = list(pts) + [tuple(pts[0])]
                    note_extraction("POLY", bool(pts))
                    if pts:
                        outline_pts.extend(pts)
                        outline_paths.append([tuple(p) for p in pts])
                    else:
                        note_unextracted(doc, "POLY")
                        outline_bad = True
                        _warn(warnings, doc["path"], r["line_no"],
                              "旧数组板框 POLY 无法提取坐标，板框尺寸"
                              "待确认")
                elif layer is None:
                    # 图层都识别不了：无法判定是否为板框，
                    # 计入分母未提取，不虚高提取率。已识别的
                    # 非板框 POLY（铺铜等）非本版目标，不计。
                    note_extraction("POLY", False)
            elif r["type"] == "ARC":
                # v1.55（dot 01:04）：先辨记录归属——_parse_arc_record
                # 只收铜层，板框层 7/11 的 ARC 会先被拒而漏掉板框灰；
                # 在解析前直接按 ARC 的 layer 字段（f[4]）判板框层。
                arc_layer = None
                if len(f) > 4:
                    arc_layer = _known_layer_code(f[4])
                if arc_layer in EPRU_BOARD_OUTLINE_LAYERS:
                    note_extraction("ARC", False)
                    note_unextracted(doc, "ARC")
                    outline_bad = True
                    _warn(warnings, doc["path"], r["line_no"],
                          "旧数组板框层含 ARC 记录（极值未展开），"
                          "板框尺寸待确认")
                    continue
                # v0.51 dot 定版布局真提取进 traces（kind=arc）；
                # 退化/非定版形态仍按未提取进分母灰灯（v0.48
                # 口径不变），traces_complete 随之联动。
                parsed = _parse_arc_record(f)
                note_extraction("ARC", parsed is not None)
                if parsed is None:
                    note_unextracted(doc, "ARC")
                    continue
                if parsed["layer_code"] in EPRU_BOARD_OUTLINE_LAYERS:
                    outline_bad = True
                    _warn(warnings, doc["path"], r["line_no"],
                          "旧数组板框层含 ARC 记录（极值未展开），"
                          "板框尺寸待确认")
                bundle["layer_codes_used"].add(parsed["layer_code"])
                bundle["traces"].append(
                    {"id": rid, "document": doc["path"], **parsed})
                bundle["arc_traces"] += 1
                if parsed["net"]:
                    note_net(parsed["net"], "ARC", doc["path"])
                    net_map[parsed["net"]]["trace_count"] += 1
            elif r["type"] in ("PAD", "VIA"):
                bundle["pad_via_records"] += 1
                parsed = _parse_point_record(f, known_nets)
                note_extraction(r["type"], parsed is not None)
                if parsed is None:
                    note_unextracted(doc, r["type"])
                    continue
                if parsed["layer_code"] is not None:
                    bundle["layer_codes_used"].add(parsed["layer_code"])
                if r["type"] == "VIA" and _resolve_via_span(
                        parsed, blind_rules, doc_enabled_copper,
                        doc_known_copper):
                    # 跨度关联不到：几何已提取但完整性降级，
                    # geometry_complete=false + unknowns 灰项
                    bundle["via_span_unknown"] += 1
                entry = {"id": rid, "document": doc["path"], **parsed}
                bundle["pads" if r["type"] == "PAD" else "vias"].append(
                    entry)
                if parsed.get("mounting_hole"):
                    bundle["mounting_holes"].append(entry)
                if parsed.get("npth"):
                    # v0.60（dot 09:30 P0）：声明非镀与确认
                    # 物理钻孔分开。npth_declared_holes 是
                    # 全部 plated=0 声明（含几何无效候选），
                    # npth_holes 只收 geometry_valid 的确认
                    # 孔，可与 CAM 钻表对等比较；无效孔不
                    # 混进确认计数。
                    bundle["npth_declared_holes"].append(entry)
                    if parsed.get("geometry_valid"):
                        bundle["npth_holes"].append(entry)
                if r["type"] == "PAD" and parsed.get(
                        "hole_classification_unknown"):
                    bundle["pad_hole_unknown"] += 1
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
        if outline_paths and not outline_bad:
            problem = _outline_chain_error(outline_paths)
            if problem:
                outline_bad = True
                _warn(warnings, doc["path"], 0,
                      problem + "，板框尺寸待确认")
        if outline_pts:
            outlines.append((doc["path"], outline_pts, outline_bad))
    bundle["copper_layer_codes_used"] = {
        c for c in bundle["layer_codes_used"] if c in EPRU_COPPER_LAYERS}
    for outline_source, outline_pts, outline_bad in outlines:
        if outline_bad:
            continue
        xs = [p[0] for p in outline_pts]
        ys = [p[1] for p in outline_pts]
        w_units, h_units = max(xs) - min(xs), max(ys) - min(ys)
        if math.isfinite(w_units) and math.isfinite(h_units) \
                and w_units > 0 and h_units > 0:
            w_exact, h_exact = w_units * EPRU_UNIT_MM, h_units * EPRU_UNIT_MM
            if not (math.isfinite(w_exact) and math.isfinite(h_exact)):
                continue
            bundle["outline"] = {
                "width_mm": round(w_exact, 3),
                "height_mm": round(h_exact, 3),
                "width_mm_exact": w_exact, "height_mm_exact": h_exact,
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


def _looks_like_epru2(data):
    """v1.40：epro2 新格式 .epru 为 `{meta}||{data}|` 行；旧 .epro
    为单行 JSON 数组。只看首个非空行头部是否含 || 与 JSON type。"""
    head = data[:4096].decode("utf-8-sig", "ignore")
    for line in head.splitlines():
        s = line.strip()
        if not s:
            continue
        if "||" not in s or not s.startswith("{"):
            return False
        try:
            obj = _loads(s.split("||", 1)[0])
        except (ValueError, TypeError, RecursionError):
            return False
        return isinstance(obj, dict) and isinstance(obj.get("type"), str)
    return False


def _split_epru2_sections(lines):
    """按 epru2 行头 `{...DOCHEAD...}||...` 拆多文档段。"""
    sections, current = [], []
    for line in lines:
        s = line.strip() if isinstance(line, str) else ""
        is_head = False
        if "||" in s and s.startswith("{"):
            try:
                h = _loads(s.split("||", 1)[0])
                is_head = isinstance(h, dict) and str(
                    h.get("type", "")).upper() == "DOCHEAD"
            except (ValueError, TypeError, RecursionError):
                is_head = False
        if is_head and any(str(x).strip() for x in current):
            sections.append(current)
            current = []
        current.append(line)
    if current or not sections:
        sections.append(current)
    return sections


def parse_epru2_lines(lines, source="", name="", kind_hint=None):
    """v1.40：解析 epro2 .epru 日志行 `{meta}||{inner}|`（同旧 eprj3
    记录格式），按 DOCHEAD 段隔离归约，输出兼容 legacy_docs 的文档，
    复用既有 native 防御提取（COMPONENT/FOOTPRINT/PAD/NET/outline 等）。
    坏行/截断计告警，kind 按 DOCHEAD docType 分类，不猜。"""
    warnings, records, bad = [], [], 0
    truncated = False
    total_chars = 0
    saw_replacement = False
    outline_parse_error = False
    strict_json_errors = 0
    binding_parse_errors = 0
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
        if len(line) > MAX_LINE_CHARS:
            bad += 1
            _warn(warnings, source, i,
                  f"单行超过 {MAX_LINE_CHARS // 1024 // 1024}MB 上限，"
                  "已跳过该行")
            continue
        if "\ufffd" in line:
            saw_replacement = True
        rec, warn = parse_record_line(line, source=source, line_no=i)
        if warn:
            bad += 1
            if warn.get("dup_key"):
                strict_json_errors += 1
            if _line_binding_hint(line, warn):
                binding_parse_errors += 1
            warnings.append(warn)
            # v1.50：解码后的 rec_type/去转义原文判断板框相关坏行，
            # 不把 META 标题 POLY 等普通文本误判为板框失败。
            if _line_outline_hint(line, warn):
                outline_parse_error = True
        if rec:
            records.append(rec)
    if saw_replacement:
        _warn(warnings, source, 0, "文件含无法按 UTF-8 解码的字节，已替换处理")
    resolved, superseded, deleted = resolve_records(records)
    # Private, bounded exact deleted-ID ledger for optional source-only
    # review. It does NOT relax historic record resolution or extraction.
    # A reviewer must separately check type scope and normalized semantic IDs.
    _deleted_key_evidence = None
    if superseded == 0 and 0 < deleted <= 10_000:
        dead = [r for r in records if r["deleted"] is True]
        if len(dead) == deleted and all(
                type(r.get("id")) is str and 0 < len(r["id"]) <= 512
                and type(r.get("type")) is str and 0 < len(r["type"]) <= 128
                for r in dead):
            _deleted_key_evidence = [{"type":r["type"],"id":r["id"]} for r in dead]

    def counts(recs):
        out = {}
        for r in recs:
            out[r["type"]] = out.get(r["type"], 0) + 1
        return dict(sorted(out.items()))

    doc_type = title = doc_uuid = None
    for r in resolved:
        if r["type"] == "DOCHEAD" and r.get("inner"):
            doc_type = r["inner"].get("docType") or doc_type
            doc_uuid = r["inner"].get("uuid") or doc_uuid
        if r["type"] == "META" and r.get("inner"):
            title = r["inner"].get("title") or title
    dtype = re.sub(r"[^A-Z0-9]", "", str(doc_type or "").upper())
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
        kind = "other"
    return {
        "path": str(source), "kind": kind,
        "name": name or Path(str(source)).stem,
        "doc_type": doc_type, "title": title, "uuid": doc_uuid,
        "format": "epru2-log",
        "record_counts": counts(records),
        "resolved_counts": counts(resolved),
        "bad_lines": bad, "deleted_records": deleted,
        "superseded_records": superseded, "truncated": truncated,
        "warnings": warnings, "_records": resolved,
        "_deleted_key_evidence": _deleted_key_evidence,
        "outline_parse_error": outline_parse_error,
        "strict_json_errors": strict_json_errors,
        "binding_parse_errors": binding_parse_errors,
    }


def parse_epru2_bytes_multi(data, source="", name="", kind_hint=None):
    if len(data) > MAX_FILE_BYTES:
        doc = parse_epru2_lines([], source=source, name=name,
                                kind_hint=kind_hint)
        doc["truncated"] = True
        _warn(doc["warnings"], source, 0,
              f".epru 超过 {MAX_FILE_BYTES // 1024 // 1024}MB 上限，"
              "已拒绝解析，结论待确认")
        return [doc]
    text = data.decode("utf-8-sig", errors="replace")
    sections = _split_epru2_sections(text.splitlines())
    if len(sections) == 1:
        return [parse_epru2_lines(sections[0], source=source, name=name,
                                  kind_hint=kind_hint)]
    return [parse_epru2_lines(
        sec, source=f"{source}#doc{i + 1}", name=name,
        kind_hint=kind_hint) for i, sec in enumerate(sections)]


def _parse_epru_file_any(p, root=None):
    """v1.44：单个 .epru 文件按首行识别旧数组 vs 新 epru2 日志，
    两条解析路径都保留大小/坏行/截断告警，不把 documents=0 当支持。"""
    src = str(p)
    try:
        rel = p.relative_to(root) if root else None
        if rel is not None:
            src = str(rel)
    except (ValueError, OSError):
        pass
    head = b""
    try:
        if p.stat().st_size <= MAX_FILE_BYTES:
            with open(p, "rb") as fb:
                head = fb.read(4096)
        if head and _looks_like_epru2(head):
            if p.stat().st_size > MAX_FILE_BYTES:
                doc = parse_epru2_lines([], source=src, name=p.stem,
                                        kind_hint=str(p))
                doc["truncated"] = True
                _warn(doc["warnings"], src, 0,
                      f".epru 超过 {MAX_FILE_BYTES // 1024 // 1024}MB 上限，"
                      "已拒绝解析，结论待确认")
                return [doc]
            with open(p, "rb") as fb:
                data = fb.read()
            return parse_epru2_bytes_multi(data, source=src, name=p.stem,
                                           kind_hint=str(p))
    except OSError:
        pass
    return parse_epru_file_multi(p, root=root)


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
            if not base.endswith(EPRU_SUFFIX) and base not in (
                    "project2.json", "project.json"):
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
                if not sniff and _looks_like_epru2(data):
                    sniff = True  # v1.45：包内 UUID 无后缀 epru2 成员
                if not sniff:
                    archive_info["skipped_members"] += 1
                    continue
            archive_info["parsed_members"].append(safe)
            if base == "project.json":
                # v1.99.55（dot 02:41 STM legacy）：仅提取实例项目 Device→
                # Footprint 唯一映射，供无显式封装引用的 source-only 候选；
                # 不改变工程元数据输出、不升级物理几何。
                # v1.99.62：重复 project.json 成员拒绝后写覆盖，保灰。
                seen_names[safe] = seen_names.get(safe, 0) + 1
                if seen_names[safe] > 1:
                    _warn(warnings, path, 0,
                          f"成员名重复：{safe}（第 {seen_names[safe]} 份）")
                    continue
                try:
                    meta = _loads(data.decode("utf-8-sig"))
                except (ValueError, TypeError, RecursionError,
                        UnicodeDecodeError):
                    meta = None
                dev_map = {}
                if isinstance(meta, dict) and isinstance(
                        meta.get("devices"), dict):
                    for _did, _dev in meta["devices"].items():
                        if not isinstance(_did, str) or not isinstance(
                                _dev, dict):
                            continue
                        _attrs = _dev.get("attributes")
                        _fp = _attrs.get("Footprint") if isinstance(
                            _attrs, dict) else None
                        if isinstance(_fp, str) and _fp and _fp.strip() == _fp:
                            _v, _state = _cf_field(
                                [_attrs], _CF_TEXT_KEYS["footprint_ref"])
                            if _state is None and _v == _fp:
                                dev_map[_did] = _fp
                if dev_map:
                    archive_info["_project_devices"] = dev_map
                # v1.99.65（dot 02:38 Origin）：project.json footprints
                # 的显式 title 供库 HEAD title 一致性检查；不用于补名。
                fp_map = {}
                fp_uuid_bad = set()
                strict_rotated_fp = {}
                if isinstance(meta, dict) and isinstance(
                        meta.get("footprints"), dict):
                    for _fid, _fdev in meta["footprints"].items():
                        if not isinstance(_fid, str) or not isinstance(
                                _fdev, dict):
                            continue
                        _fu = _fdev.get("uuid")
                        _strict_title = _fdev.get("title")
                        if (safe == "project.json" and re.fullmatch(r"[0-9a-f]{32}", _fid)
                                and ("uuid" not in _fdev or _fu == _fid)
                                and isinstance(_strict_title, str) and _strict_title
                                and _strict_title.strip() == _strict_title):
                            strict_rotated_fp[_fid] = _strict_title
                        if isinstance(_fu, str) and _fu.strip() and \
                                _canonical_id_text(_fu.strip()) != \
                                _canonical_id_text(_fid):
                            fp_uuid_bad.add(_fid)
                        _ft = _fdev.get("title")
                        if not isinstance(_ft, str) or not _ft.strip():
                            _ft = _fdev.get("display_title")
                        if isinstance(_ft, str) and _ft.strip():
                            fp_map[_fid] = _ft.strip()
                if strict_rotated_fp:
                    archive_info["_strict_rotated_footprints"] = strict_rotated_fp
                if fp_map:
                    archive_info["_project_footprints"] = fp_map
                if fp_uuid_bad:
                    archive_info["_project_footprint_uuid_conflicts"] = \
                        fp_uuid_bad
                continue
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
            if _looks_like_epru2(data):
                docs.extend(parse_epru2_bytes_multi(
                    data, source=display,
                    name=PurePosixPath(safe).stem, kind_hint=safe))
            else:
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
    PAD_NET/板框 POLY/LAYER/LAYER_PHYS/PIN/POUR/FILL/
    REGION/FOOTPRINT），辅助记录不进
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
            "板框POLY/LAYER/LAYER_PHYS/PIN/POUR/FILL/REGION/"
            "FOOTPRINT；COMPONENT 只计记录识别、字段完整性"
            "另见 component_fields_status，PAD_NET 只计 PCB "
            "文档，PIN 只计 SYMBOL 文档/段且 name+number "
            "齐全无冲突才算已提取，POUR/FILL/REGION 只计 "
            "PCB 文档/段且网络（REGION 可缺）+层+点列齐全"
            "才算已提取，FOOTPRINT 段须 id+名称+焊盘齐全、"
            "记录须 id+名称且无冲突才算已提取，未提取类型"
            "按 0/n 计），"
            "不含 "
            "DOCHEAD/CANVAS/ATTR/TEXT 等辅助记录；记录计数"
            "口径，不等于字段完整性/DRC/ERC/免费资格",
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
        # v0.53：PCB 文件内嵌的 FOOTPRINT/DEVICE 段是封装
        # 母版，局部 PAD 不是板上物理焊盘，不进 PAD 分母
        # （物理焊盘由实例 join 提取，见 native bundle）；
        # docType 缺失的段按旧口径计数，不静默缩小分母。
        doc_records = [
            r for segment in _doc_segments(doc)
            if doc["kind"] != "pcb" or _segment_is_pcb(segment)
            for r in segment["records"]]
        for r in doc_records:
            inner = r.get("inner") or {}
            if r["type"] == "COMPONENT":
                note("COMPONENT", True)
            elif doc["kind"] == "pcb" and r["type"] == "POLY" \
                    and (inner.get("polyType") == "BOARD_OUTLINE"
                         or inner.get("layerId")
                         == BOARD_OUTLINE_LAYER_ID):
                note("POLY", bool(_path_points(inner.get("path"))))
            elif doc["kind"] == "pcb" and r["type"] in (
                    "LINE", "ARC"):
                # v0.48：native 几何记录本版未提取进 IR，必须
                # 按 0/n 进分母（dot v0.46 复验：漏计曾把官方
                # X86 虚高到 99.5%）。不提取 ≠ 不存在。
                # 板级 PAD/VIA 及 NET/PAD_NET/LAYER/LAYER_PHYS
                # 由 _extract_native_bundle 计数，未支持形态仍计分母。
                note(r["type"], False)
    return by_type


class ProjectInputError(ValueError):
    """v1.28（dot 16:34 残余）：输入类型错误（如普通 ZIP 改名 .epro，
    包内没有任何嘉立创 EDA 工程文档）；调用方友好拒绝 exit 2 /
    MCP isError，不再产出误导性「解析完整性」灰灯。"""


def _legacy_device_footprint_default_differences(docs, components,
                                                 project_devices):
    """Detect explicit legacy PCB refs differing from project device defaults.

    A device default is not the instantiated PCB footprint. Differences may
    be intentional substitutions, so record independent review evidence only.
    Require unique, explicit ATTR sources scoped by document/component id;
    never fall back to schematic designators, names, partial ids or defaults.
    """
    if not project_devices:
        return []
    ids = re.compile(r"(?:[0-9a-fA-F]{16}|[0-9a-fA-F]{32})")
    by_doc = {}
    pcb_paths = {}
    for doc in docs:
        if doc.get("kind") == "pcb":
            path = doc.get("path")
            pcb_paths[path] = pcb_paths.get(path, 0) + 1
            if (doc.get("format") == "epru-array"
                    and not doc.get("warnings")
                    and _legacy_layout_is_18(doc)):
                by_doc[path] = _epru_attr_multi_map(doc)
    out = []
    for comp in components:
        if comp.get("doc_kind") != "pcb":
            continue
        path = comp.get("document")
        if pcb_paths.get(path) != 1 or path not in by_doc:
            continue
        reasons = comp.get("component_unknown_reasons") or []
        if ("duplicate_component_id" in reasons
                or "conflicting_doctype" in reasons):
            continue
        sources = by_doc[path].get(str(comp.get("id")), [])
        def explicit(key):
            vals = [src[key] for src in sources if key in src]
            if (len(vals) == 1 and isinstance(vals[0], str)
                    and ids.fullmatch(vals[0])):
                return vals[0]
            return None
        device = explicit("Device")
        footprint = explicit("Footprint")
        if (not device or not footprint
                or comp.get("footprint_ref") != footprint):
            continue
        # Exact map key: no name/UUID suffix, NFKC, or partial-key guess.
        default = project_devices.get(device)
        if (not isinstance(default, str) or not ids.fullmatch(default)
                or default.lower() == footprint.lower()):
            continue
        out.append({"document": path, "component_id": comp.get("id"),
                    "designator": comp.get("designator"), "device_ref": device,
                    "explicit_pcb_footprint_ref": footprint,
                    "project_device_default_footprint_ref": default,
                    "metadata_source": "project.json",
                    "status": "unknown",
                    "reason": "explicit_pcb_vs_project_device_default",
                    "candidate_only": True})
    return sorted(out, key=lambda x: (x["document"], str(x["component_id"])))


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
        # v1.28：普通 ZIP 改名 .epro（包内无任何可解析工程文档且无
        # 索引）拒绝为输入类型错误，不冒充工程解析灰灯（旧版输出
        # 「解析有 0 行坏行、0 截断、1 条警告，提取可能不完整」，
        # 类型提示与实际不符）。
        if not docs and not index_files and len(warnings) == 1 \
                and "工程包内没找到可解析的 .epru 文档" in str(
                    warnings[0].get("message", "")):
            exts = archive_info.get("member_extensions") or {}
            shown = "、".join(
                f"{k}×{v}" for k, v in sorted(
                    exts.items(), key=lambda kv: (-kv[1], kv[0]))[:6]
            ) or "空压缩包"
            raise ProjectInputError(
                f"输入是普通 ZIP 压缩包（成员扩展名：{shown}），即使扩展名"
                "为 .epro 包内也没有任何嘉立创 EDA 工程文档"
                "（.epru/.eprj3/.epcb2/.esch2/.epan2，或 DOCHEAD/CANVAS "
                "内容的 UUID 成员）；不是有效 .epro 工程包，本工具不会"
                "把普通 ZIP 当工程解析。请传真实 .epro 工程包、解压后的"
                "工程目录，或板子参数 JSON")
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
                docs.extend(_parse_epru_file_any(p, root=root))
            else:
                docs.append(parse_document(p, root=root))
        if path.is_file() and suffix == EPRU_SUFFIX:
            source_kind = "epru-file"
    archive_clean = archive_info is not None and not warnings
    for d in docs:
        warnings.extend(d["warnings"])
    legacy_docs = [d for d in docs if d.get("format") != "epru-array"]
    epru_docs = [d for d in docs if d.get("format") == "epru-array"]
    epru2_docs = [d for d in docs if d.get("format") == "epru2-log"]
    clean_input = not warnings
    # Source-only R / internal FILL candidates; capture input health before
    # expected extraction warnings. This must never feed coupon authority.
    legacy_r_fill_evidence = legacy_outline_evidence.source_evidence(docs, clean_input)
    # Source-only layer roles/declarations; never feed order parameters.
    native_copper_layer_evidence = native_copper_evidence.source_evidence(docs, clean_input)
    native_line_geometry_evidence = native_line_evidence.source_evidence(docs, clean_input)
    native_legacy_via_geometry_evidence = native_line_evidence.legacy_via_source_evidence(
        docs, native_line_geometry_evidence)
    native_modern_pcb_evidence = native_modern_pcb_source_evidence.source_evidence(docs, clean_input)
    bundle = _extract_epru_bundle(docs, warnings)
    _devmap = (archive_info or {}).get("_project_devices")
    _projfp = (archive_info or {}).get("_project_footprints")
    _projfp_uuid_bad = (archive_info or {}).get(
        "_project_footprint_uuid_conflicts")
    # New signed-angle identity candidates require one unique root
    # project.json; nested backup/conflicting metadata members cannot silently
    # supply or coexist with the source identity authority. Existing paths
    # continue to use their original metadata handling.
    _strict_rotated_fp = ((archive_info or {}).get("_strict_rotated_footprints")
                          if [n for n in (archive_info or {}).get("parsed_members", [])
                              if PurePosixPath(n).name.lower() == "project.json"]
                          == ["project.json"] else None)
    nested_vias, nested_pads, nested_pth = _array_instance_geometry(
        docs, archive_info, _devmap, _projfp_uuid_bad,
        _projfp, _strict_rotated_fp) \
        if archive_clean else ([], [], [])
    if archive_info is not None:
        archive_info.pop("_project_devices", None)
        archive_info.pop("_project_footprints", None)
        archive_info.pop("_project_footprint_uuid_conflicts", None)
        archive_info.pop("_strict_rotated_footprints", None)
    bundle["vias"].extend(nested_vias)
    bundle["pads"].extend(nested_pads)
    bundle["footprint_instance_pad_bindings"] = nested_pth
    native = _extract_native_bundle(legacy_docs, uuid_docs=docs, clean_input=clean_input)
    native_migrated_suture_evidence = native_line_evidence.migrated_suture_source_evidence(
        docs, native_line_geometry_evidence, native["vias"])
    # v0.67：SYMBOL PIN 防御性提取（形态未逐字段定版，
    # 冲突/重名/多单元/隐藏脚 unknown，见 _extract_symbol_pins）
    symbol = _extract_symbol_pins(docs)
    # v0.68：POUR/FILL/REGION 防御性提取（字段布局未
    # 定版，几何恒 candidate，见 _extract_pours）
    pour = _extract_pours(docs)
    # v0.71：FOOTPRINT 段/记录防御性提取（字段形态未
    # 定版，冲突/畸形/重名 unknown，见 _extract_footprints）
    footprint = _extract_footprints(docs)
    if _projfp:
        _projfp_norm = {_canonical_id_text(k): v for k, v in _projfp.items()}
        for _fe in footprint.get("footprints", []):
            _fid = _fe.get("id")
            _fname = _fe.get("name")
            if not isinstance(_fid, str) or not isinstance(_fname, str):
                continue
            _pt = _projfp_norm.get(_canonical_id_text(_fid))
            if _pt is not None and _canonical_id_text(_pt) != \
                    _canonical_id_text(_fname):
                if "project_footprint_title_mismatch" not in \
                        _fe["unknown_reasons"]:
                    _fe["unknown_reasons"].append(
                        "project_footprint_title_mismatch")
                _fe["status"] = "unknown"
    if _projfp_uuid_bad:
        _bad_norm = {_canonical_id_text(k) for k in _projfp_uuid_bad}
        for _fe in footprint.get("footprints", []):
            _fid = _fe.get("id")
            if isinstance(_fid, str) and \
                    _canonical_id_text(_fid) in _bad_norm:
                if "project_footprint_uuid_mismatch" not in \
                        _fe["unknown_reasons"]:
                    _fe["unknown_reasons"].append(
                        "project_footprint_uuid_mismatch")
                _fe["status"] = "unknown"
    components = [c for d in legacy_docs for c in _extract_components(d)]
    components.extend(bundle["components"])
    _comp_field_stats = _finalize_component_fields(components)
    # Keep the existing device-default fallback untouched. Only a unique,
    # unambiguous root project.json is trustworthy for this new diagnostic.
    _metadata_diff = []
    if (archive_clean and archive_info is not None and
            [n for n in archive_info.get("parsed_members", [])
             if PurePosixPath(n).name.lower() == "project.json"]
            == ["project.json"]):
        _metadata_diff = _legacy_device_footprint_default_differences(
            docs, components, _devmap)
    # v1.46（dot 23:34）：全格式共用 PCB 选板/失败门；多 PCB 文档
    # （native/epru2/array 跨格式）未明确选板统一灰，且 legacy 失败
    # 不再回退到 array 局部绿。
    all_pcb_docs = [d for d in docs if d["kind"] == "pcb"]
    if len(all_pcb_docs) > 1:
        _warn(warnings, all_pcb_docs[0]["path"], 0,
              f"工程含 {len(all_pcb_docs)} 个 PCB 文档（跨格式合计），"
              "未明确选板；板框尺寸与券资格待确认（不按先到先得/混合"
              "包围盒判定）")
        outline = None
    elif any(d["kind"] == "pcb" for d in legacy_docs):
        outline = _extract_outline(legacy_docs, warnings)
    else:
        outline = bundle["outline"]
    layers_cand = _layer_candidates(legacy_docs)
    if native["has_pcb_doc"]:
        # v0.52：native 逻辑启用/物理铜层候选分开报告，
        # material 不作判据；物理叠层仍未定版（厚度原始值
        # 单位待校准，dot 01:30），layers 仍 null/灰。
        layers_cand["native_logical_enabled_copper_layers"] = \
            sorted(native["logical_enabled_copper_layers"]) or None
        layers_cand["native_physical_copper_codes"] = \
            sorted(native["physical_copper_codes"]) or None
        layers_cand["native_layer_phys_placeholder_count"] = \
            native["layer_phys_placeholder_count"]
        layers_cand["physical_stack_confirmed"] = False
    if epru_docs:
        layers_cand["epru_layer_codes_used"] = \
            sorted(bundle["layer_codes_used"]) or None
        layers_cand["epru_copper_layer_codes_used"] = \
            sorted(bundle["copper_layer_codes_used"]) or None
        layers_cand["copper_layer_count_lower_bound"] = \
            len(bundle["copper_layer_codes_used"]) or None
        # v0.51：逻辑启用铜层（LAYER 状态=3 确认）与物理
        # 叠层分开；LAYER_PHYS 零厚度占位不定版物理层，
        # 逻辑 4 层不得宣称为物理 4 层生产验证。
        layers_cand["epru_logical_enabled_copper_layers"] = \
            sorted(bundle["logical_enabled_copper_layers"]) or None
        layers_cand["epru_layer_phys_placeholder_count"] = \
            bundle["layer_phys_placeholder_count"]
        layers_cand["physical_stack_confirmed"] = False

    unknowns = []
    if not outline:
        unknowns.append({"field": "board_size",
                         "reason": "未找到可识别的板框（BOARD_OUTLINE POLY "
                                   "或 BoardOutline POLY layer 11/7）"})
    else:
        unknowns.append({"field": "board_size_precision",
                         "reason": "板框为包围盒估算，未扣线宽，临界尺寸需复核"})
    unknowns.append({"field": "layers",
                     "reason": "层数只有候选值（逻辑启用铜层/实际用到的"
                               "铜层代码），物理叠层未定版（LAYER_PHYS "
                               "零厚度占位不计），模板预定义层与平面层"
                               "都可能让计数失真，未当确定值"})
    unknowns.append({"field": "solder_mask",
                     "reason": "阻焊颜色是下单选项，不在工程文件里"})
    unknowns.append({"field": "surface_finish",
                     "reason": "表面处理是下单选项，不在工程文件里"})
    if epru2_docs:
        unknowns.append({
            "field": "epru2_field_layout",
            "reason": "epro2 .epru 新格式（{meta}||{data}| 行）已按旧 "
                      "eprj3 日志记录管线解析并复用 native 防御提取，"
                      "COMPONENT/FOOTPRINT/PAD/NET/outline 等为初步"
                      "提取；字段形态/几何变换/单位仍待 dot 独立复验，"
                      "不得当完整生产几何或安全放行绿灯"})
    if epru_docs:
        # 坐标单位已定版 1 mil（dot 实测），不再报单位待确认；
        # 字段布局完整性仍如实灰灯。
        unknowns.append({
            "field": "epru_field_layout",
            "reason": "PAD/LINE/VIA/POLY/PAD_NET/ARC 数组布局、"
                      "VIA ruleName+RULE 跨度、LAYER 启用状态已按 "
                      "dot 证据定版提取（v0.45/v0.47/v0.51），但 "
                      "具名 ARC 及未确认的 VIA 仍未提取、物理叠层未"
                      "定版、pins 完整性未确认"})
        if bundle["via_span_unknown"]:
            unknowns.append({
                "field": "via_span",
                "reason": f"{bundle['via_span_unknown']} 个 VIA "
                          "ruleName 非空但跨度关联不到（规则缺名/"
                          "冲突/起止层禁用或无 LAYER 记录），"
                          "span unknown，geometry_complete=false，"
                          "盲埋孔工艺待确认"})
        if bundle["layer_status_unconfirmed"] \
                or bundle["layer_phys_placeholder_count"]:
            unknowns.append({
                "field": "layer_stack",
                "reason": "逻辑启用铜层已按 LAYER 状态确认，"
                          "但 LAYER_PHYS 为零厚度占位/状态未确认"
                          f"（占位 {bundle['layer_phys_placeholder_count']} 条、"
                          f"状态未确认 {bundle['layer_status_unconfirmed']} 条），"
                          "物理叠层未定版，逻辑层数不等于物理层数"})
    if native["conflicts"] or native["orphan_rows"] \
            or native["undeclared_rows"]:
        unknowns.append({
            "field": "native_pad_net",
            "reason": "native PAD_NET 迁移冲突键 "
                      f"{native['conflicts']} 个（同物理键不同网，"
                      "未认定权威行）、父组件找不到 "
                      f"{native['orphan_rows']} 行、net 未声明 "
                      f"{native['undeclared_rows']} 行；pins 不完整，"
                      "不得当完整网表绿灯，待官方网表对照"})
    if native["pad_geometry_unresolved"] \
            or native["pad_geometry_unverified"] \
            or native["device_footprint_mismatch"]:
        unknowns.append({
            "field": "native_pad_geometry",
            "reason": "native 封装实例焊盘几何未解析 "
                      f"{native['pad_geometry_unresolved']} 个"
                      "（库段缺失、类型不符、UUID 冲突、"
                      "局部 PAD 缺失、num 不一致或"
                      "几何字段缺失）、变换未实证 "
                      f"{native['pad_geometry_unverified']} 个"
                      "（顶层非零角/底层任意角/specialPad/"
                      "非 ROUND 孔/大 offset）、DEVICE 与 "
                      "Footprint 引用不一致 "
                      f"{native['device_footprint_mismatch']} 个；"
                      "相关焊盘坐标待确认，不当完整几何绿灯"})
    if any("corner_radius_unverified" in pad["geometry_unverified"]
           for pad in native["pads"]):
        unknowns.append({"field": "board_pad_corner_radius",
                         "reason": "板级矩形焊盘圆角字段换算待核对，不能据此判定盘中孔"})
    bad_total = sum(d["bad_lines"] for d in docs)
    if bad_total or any(d.get("truncated") for d in docs) or warnings:
        unknowns.append({"field": "parse_completeness",
                         "reason": f"解析有 {bad_total} 行坏行/"
                                   f"{len(warnings)} 条警告，提取可能不完整"})
    if bundle["pad_hole_unknown"]:
        unknowns.append({
            "field": "pad_hole",
            "reason": f"{bundle['pad_hole_unknown']} 个 PAD 孔"
                      "分类未知/矛盾/几何无效（plated 位缺失"
                      "或非法、非镀带网、未知孔型、尺寸/偏移"
                      "无效），geometry_complete=false，"
                      "镀孔非镀孔待确认，不按 layer12 猜 NPTH"})
    _invalid_holes = [h for h in bundle["npth_declared_holes"]
                      if not h.get("geometry_valid")]
    if _invalid_holes:
        unknowns.append({
            "field": "npth_geometry",
            "reason": f"{len(_invalid_holes)} 个 NPTH 孔几何无效/"
                      "未验证（缺尺寸/非正/SLOT 参数未定版），"
                      "已标 geometry_valid=false 且不计入 "
                      "mounting_holes，孔位/装配待确认"})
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
                       if k not in ("_records", "_array_records", "_empty_arrays",
                                    "_deleted_key_evidence", "warnings")} for d in docs],
        "components": components,
        "board": {
            "width_mm": outline["width_mm"] if outline else None,
            "height_mm": outline["height_mm"] if outline else None,
            "width_mm_exact": (outline.get("width_mm_exact")
                               if outline else None),
            "height_mm_exact": (outline.get("height_mm_exact")
                                if outline else None),
            "width_error_mm": (outline.get("width_error_mm", 0.0)
                               if outline else 0.0),
            "height_error_mm": (outline.get("height_error_mm", 0.0)
                                if outline else 0.0),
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
            "epru2_documents": len(epru2_docs),
            "nets": len({n["name"] for n in bundle["nets"]}
                        | {n["name"] for n in native["nets"]}),
            "traces": len(bundle["traces"]),
            "pads": len(bundle["pads"]) + len(native["pads"]),
            "native_pads": len(native["pads"]),
            "native_pad_geometry_unresolved":
                native["pad_geometry_unresolved"],
            "native_pad_geometry_unverified":
                native["pad_geometry_unverified"],
            "device_footprint_mismatch":
                native["device_footprint_mismatch"],
            "vias": len(bundle["vias"]) + len(native["vias"]),
            "pins": len(bundle["pins"]) + len(native["pins"]),
            "native_pins": len(native["pins"]),
            "pad_net_conflicts": native["conflicts"],
            "pad_net_orphan_rows": native["orphan_rows"],
            "pad_net_undeclared_net_rows": native["undeclared_rows"],
            "pad_net_duplicate_rows": native["duplicate_rows"],
            "mounting_holes": len(bundle["mounting_holes"]),
            "npth_holes": len(bundle["npth_holes"]),
            "npth_declared": len(bundle["npth_declared_holes"]),
            "npth_valid": len(bundle["npth_holes"]),
            "npth_invalid_geometry": sum(
                1 for h in bundle["npth_declared_holes"]
                if not h.get("geometry_valid")),
            "arc_traces": bundle["arc_traces"],
            "via_span_unknown": bundle["via_span_unknown"],
            "pad_hole_unknown": bundle["pad_hole_unknown"],
            "layer_phys_placeholder_count":
                bundle["layer_phys_placeholder_count"],
            "layer_status_unconfirmed":
                bundle["layer_status_unconfirmed"],
            "unextracted_records": bundle["unextracted"],
            "unextracted_by_document":
                bundle.get("unextracted_by_document", {}),
        },
    }
    if _metadata_diff:
        ir["legacy_device_footprint_default_differences"] = _metadata_diff
        ir["stats"]["legacy_device_footprint_default_differences"] = len(
            _metadata_diff)
        ir["unknowns"].append({
            "field": "legacy_device_footprint_default_differences",
            "reason": f"{len(_metadata_diff)} 个旧数组 PCB 实例的显式封装 "
                      "与 project.json Device 默认封装不同；"
                      "实例可能有意替换或元数据陈旧。显式封装不被默认值覆盖，"
                      "不据此升级几何、绑定或工艺结论"})
    _by_type = {k: dict(v)
                for k, v in bundle.get("extraction", {}).items()}
    for rtype, entry in _legacy_extraction(legacy_docs).items():
        merged = _by_type.setdefault(
            rtype, {"extracted": 0, "total": 0})
        merged["extracted"] += entry["extracted"]
        merged["total"] += entry["total"]
    for rtype, entry in native["extraction"].items():
        merged = _by_type.setdefault(
            rtype, {"extracted": 0, "total": 0})
        merged["extracted"] += entry["extracted"]
        merged["total"] += entry["total"]
    for rtype, entry in symbol["extraction"].items():
        merged = _by_type.setdefault(
            rtype, {"extracted": 0, "total": 0})
        merged["extracted"] += entry["extracted"]
        merged["total"] += entry["total"]
    for rtype, entry in pour["extraction"].items():
        merged = _by_type.setdefault(
            rtype, {"extracted": 0, "total": 0})
        merged["extracted"] += entry["extracted"]
        merged["total"] += entry["total"]
    for rtype, entry in footprint["extraction"].items():
        merged = _by_type.setdefault(
            rtype, {"extracted": 0, "total": 0})
        merged["extracted"] += entry["extracted"]
        merged["total"] += entry["total"]
    ir["stats"].update(_extraction_stats(_by_type))
    # v0.71：组件字段完整性与封装条目统计（字段状态与
    # COMPONENT 记录提取计数分开，不互相冒充）
    ir["stats"]["components_fields_extracted"] = \
        _comp_field_stats["extracted"]
    ir["stats"]["components_fields_unknown"] = \
        _comp_field_stats["unknown"]
    _footprints = footprint["footprints"]
    ir["stats"]["footprints"] = len(_footprints)
    ir["stats"]["footprints_extracted"] = sum(
        1 for e in _footprints if e["status"] == "extracted")
    ir["stats"]["footprints_unknown"] = sum(
        1 for e in _footprints if e["status"] != "extracted")
    _fp_join = _join_footprints(ir["components"], _footprints)
    ir["stats"]["footprint_join_joined"] = _fp_join["joined"]
    ir["stats"]["footprint_join_unknown"] = \
        _fp_join["join_unknown"]
    # v0.73：封装几何间距候选统计（候选可用数与封装
    # 提取数分开，不互相冒充；候选永不喂 SMT 判定）
    ir["stats"]["footprint_pitch_candidates"] = sum(
        1 for e in _footprints
        if (e.get("package_pitch_candidate") or {}).get(
            "status") == "candidate")
    ir["stats"]["footprint_pitch_unknown"] = \
        len(_footprints) - ir["stats"][
            "footprint_pitch_candidates"]
    if _footprints:
        ir["footprints"] = _footprints
        ir["unknowns"].append({
            "field": "package_pitch_candidate",
            "reason": "FOOTPRINT 焊盘最小中心距候选 "
                      f"{ir['stats']['footprint_pitch_candidates']}"
                      " 个可用、unknown "
                      f"{ir['stats']['footprint_pitch_unknown']}"
                      " 个；仅显式声明几何完整+坐标单位"
                      "明确时计算，单位/完整性不明恒灰灯"
                      "不给数值，候选只作旁证永不喂经济型 "
                      "SMT 判定，字段形态待 dot 真机定版"})
    if components or _footprints:
        ir["unknowns"].append({
            "field": "component_footprint_fields",
            "reason": "COMPONENT/FOOTPRINT 位号/封装/符号"
                      "引用/坐标/角度/层防御性提取：组件字段"
                      f"已提取 {_comp_field_stats['extracted']}、"
                      "unknown "
                      f"{_comp_field_stats['unknown']}，封装条目 "
                      f"{len(_footprints)}（已提取 "
                      f"{ir['stats']['footprints_extracted']}、"
                      "unknown "
                      f"{ir['stats']['footprints_unknown']}）；"
                      "冲突/畸形/重名/重号一律灰灯不猜，字段"
                      "形态未逐字段定版，join 只标 "
                      "candidate_unverified，不升级 "
                      "geometry_complete，待 dot 真机定版"})
    _pours = pour["pours"]
    ir["stats"]["pours"] = len(_pours)
    ir["stats"]["pours_extracted"] = sum(
        1 for p in _pours if p["status"] == "extracted")
    ir["stats"]["pours_unknown"] = sum(
        1 for p in _pours if p["status"] != "extracted")
    if _pours:
        ir["pours"] = _pours
        # 字段布局未定版：完整性恒 false，孤岛判定不
        # 对真实工程启用（pour.py ERC-POUR-001 灰灯）
        ir["pours_complete"] = False
        ir["unknowns"].append({
            "field": "pour_geometry",
            "reason": "POUR/FILL/REGION 防御性提取 "
                      f"{len(_pours)} 块（已提取 "
                      f"{ir['stats']['pours_extracted']}、"
                      "unknown "
                      f"{ir['stats']['pours_unknown']}："
                      "缺网络/缺层/点列畸形/多来源冲突一律"
                      "灰灯不猜）；记录字段布局未逐字段定版，"
                      "几何只标 candidate、pours_complete "
                      "恒 false，孤岛判定尚未对真实工程实现，"
                      "待 dot 真机样本定版"})
    _symbol_pins = symbol["symbol_pins"]
    ir["stats"]["symbol_pins"] = len(_symbol_pins)
    ir["stats"]["symbol_pins_extracted"] = sum(
        1 for p in _symbol_pins if p["status"] == "extracted")
    ir["stats"]["symbol_pins_unknown"] = sum(
        1 for p in _symbol_pins if p["status"] != "extracted")
    if _symbol_pins:
        ir["symbol_pins"] = _symbol_pins
        ir["unknowns"].append({
            "field": "symbol_pin_join",
            "reason": "SYMBOL PIN 关联属性（Pin Name/Pin "
                      "Number/NAME/NUMBER/Pin Type）防御性"
                      f"提取 {len(_symbol_pins)} 条（已提取 "
                      f"{ir['stats']['symbol_pins_extracted']}、"
                      "unknown "
                      f"{ir['stats']['symbol_pins_unknown']}："
                      "缺名/缺号/冲突/重名/重号/多单元/隐藏脚"
                      "一律灰灯不猜）；PIN 记录布局与符号→"
                      "实例引用字段未逐字段定版，join 只标 "
                      "candidate_unverified，pins_complete "
                      "恒 false，待 dot 真机定版"})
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
    # v0.61 native NET body / 规则公差统计与灰灯标注
    ir["stats"]["native_diff_nets"] = sum(
        1 for n in native["nets"] if n.get("differential_name"))
    ir["stats"]["native_rule_records"] = native["rule_record_count"]
    ir["stats"]["diff_tolerances"] = len(native["diff_tolerances"])
    ir["stats"]["diff_tolerance_unassociated"] = \
        native["diff_tolerance_unassociated"]
    ir["stats"]["diff_tolerance_malformed"] = \
        native["diff_tolerance_malformed"]
    ir["stats"]["net_body_field_unknown"] = \
        native["net_body_field_unknown"]
    if native["net_body_field_unknown"] \
            or native["diff_tolerance_unassociated"] \
            or native["diff_tolerance_malformed"]:
        ir["unknowns"].append({
            "field": "native_net_body_fields",
            "reason": "native NET body 字段形态不符/冲突 "
                      f"{native['net_body_field_unknown']} 处、"
                      "差分公差无关联名未套用 "
                      f"{native['diff_tolerance_unassociated']} 条、"
                      "公差数值/单位非法 "
                      f"{native['diff_tolerance_malformed']} 条；"
                      "相关差分/等长判定灰灯，不猜字段形态"})
    if native["diff_tolerances"]:
        ir["diff_tolerances"] = native["diff_tolerances"]
    if native["net_classes"]:
        ir["net_classes"] = native["net_classes"]
    if epru_docs:
        # 只在真实提取过 .epru 时才带 nets/traces/pads/vias 键：
        # 旧工程缺键保持灰灯语义，空列表不得冒充「查过没问题」。
        # pads/vias 记录存在却一条没提取出来时不带键（灰灯），
        # 避免 stub/DFM 把空锚点当全悬空或不适用。
        ir["nets"] = bundle["nets"]
        # v0.61：native NET body 显式字段按网名并入 .epru nets，
        # 不因格式并存丢失差分/等长/类型证据。
        _native_by_name = {n["name"]: n for n in native["nets"]}
        _epru_names = {n["name"] for n in ir["nets"]}
        for _net in ir["nets"]:
            _src = _native_by_name.get(_net.get("name"))
            if _src:
                for _k in ("differential_name", "is_positive_net",
                           "equal_length_group_name", "net_type",
                           "net_body_fields_unknown"):
                    if _k in _src and _k not in _net:
                        _net[_k] = _src[_k]
        # v1.47：混合工程保留 native 独有逻辑网，不因格式并存丢失。
        for _n in native["nets"]:
            if _n.get("name") not in _epru_names:
                ir["nets"].append({
                    k: (_n.get(k) if k not in
                        ("sources", "documents") else list(_n.get(k) or []))
                    for k in ("name", "sources", "documents",
                              "pad_count", "trace_count", "pin_count",
                              "differential_name", "is_positive_net",
                              "equal_length_group_name", "net_type",
                              "net_body_fields_unknown")
                    if k in _n})
                _epru_names.add(_n.get("name"))
        ir["nets"].sort(key=lambda x: x.get("name", ""))
        ir["nets_complete"] = False
        ir["pins_complete"] = False
        if bundle["has_pcb_doc"]:
            ir["pins"] = bundle["pins"]
            ir["mounting_holes"] = bundle["mounting_holes"]
            ir["npth_holes"] = bundle["npth_holes"]
            ir["npth_declared_holes"] = \
                bundle["npth_declared_holes"]
            ir["traces"] = bundle["traces"]
            ir["traces_complete"] = not any(
                bundle["unextracted"].get(t) for t in ("LINE", "ARC"))
            if bundle["pads"] or not bundle["pad_via_records"]:
                ir["pads"] = bundle["pads"]
            if bundle.get("footprint_instance_pad_bindings"):
                ir["footprint_instance_pad_bindings"] = \
                    bundle["footprint_instance_pad_bindings"]
            if bundle["vias"] or not bundle["pad_via_records"]:
                ir["vias"] = bundle["vias"]
            ir["geometry_complete"] = not any(
                bundle["unextracted"].get(t) for t in ("PAD", "VIA")) \
                and not bundle["via_span_unknown"] \
                and not bundle["pad_hole_unknown"]
        ir["extraction_completeness"] = {
            "nets": False, "pins": False,
            "traces": ir.get("traces_complete"),
            "geometry": ir.get("geometry_complete"),
            "unextracted": ir["stats"]["unextracted_records"],
        }
        if native["pins"]:
            ir["pins"] = list(ir.get("pins") or []) + native["pins"]
        if native["pads"]:
            ir["pads"] = list(ir.get("pads") or []) + native["pads"]
        if native["has_pcb_doc"]:
            # 混合工程 native 仍有 LINE/ARC 等未提取；geometry_complete
            # 不能缺席或冒充 true。
            ir["geometry_complete"] = False
            ir["extraction_completeness"]["geometry"] = False
        if native["pad_geometry_unresolved"]:
            ir["geometry_complete"] = False
            ir["extraction_completeness"]["geometry"] = False
            if not ir.get("pads"):
                ir.pop("pads", None)  # 混合工程中空数组不能冒充已核对
    elif native["has_pcb_doc"]:
        # v0.52：native keyed NET/PAD_NET 真提取后带键，
        # 但完整性恒 false（冲突/孤儿/未声明可能存在，
        # 且 native 几何仍未提取），不假绿。
        ir["nets"] = native["nets"]
        ir["nets_complete"] = False
        ir["pins"] = native["pins"]
        ir["pins_complete"] = False
        # 封装实例或独立板级焊盘几何提取到才带 pads 键；
        # 一个都没解析出来不带键（灰灯），不拿空列表
        # 冒充查过。geometry_complete 恒 false：native
        # LINE/ARC 仍未提取、未解析焊盘或过孔可能存在。
        if native["pads"]:
            ir["pads"] = native["pads"]
        ir["geometry_complete"] = False
        ir["extraction_completeness"] = {
            "nets": False, "pins": False,
            "traces": None, "geometry": False,
            "unextracted": ir["stats"]["unextracted_records"],
        }
    if native["vias"]:
        ir["vias"] = native["vias"]
        suture_count = sum(v.get("layout") == "epru2-suture-via" for v in native["vias"])
        if suture_count:
            ir["unknowns"].append({
                "field": "native_suture_via_span",
                "reason": f"{suture_count} 个 SUTURE 仅提取源声明名义位置/孔径/"
                          "铜盘直径及网络名；起止层、镀孔、实际铜连通未核实，"
                          "不确定盘中孔或制造工艺，不升级 geometry_complete"})
    if nested_pads:
        ir["stats"]["footprint_instance_pads"] = len(nested_pads)
    if nested_vias or nested_pads:
        ir["stats"]["footprint_instance_vias"] = len(nested_vias)
        ir["geometry_complete"] = False
        ir["extraction_completeness"]["geometry"] = False
    # v0.67：SYMBOL PIN join（只标 candidate_unverified/
    # unknown，不升级 pins_complete；无 pins 键时只统计
    # 组件引用对不上，不拿空 pins 冒充 join 过）
    _join = _join_symbol_pins(ir["components"], ir.get("pins"),
                              _symbol_pins)
    ir["stats"]["symbol_join_joined"] = _join["joined"]
    ir["stats"]["symbol_join_unknown"] = _join["join_unknown"]
    ir["stats"]["symbol_join_unmatched_refs"] = \
        _join["unmatched_symbol_refs"]
    # v0.71：组件/封装字段 unknown 时 geometry_complete
    # 恒不升级且降为 false（字段形态未定版，不拿焊盘
    # 提取完整冒充整板几何完整）
    if (_comp_field_stats["unknown"]
            or ir["stats"]["footprints_unknown"]) \
            and "geometry_complete" in ir:
        ir["geometry_complete"] = False
        if isinstance(ir.get("extraction_completeness"), dict):
            ir["extraction_completeness"]["geometry"] = False
    # A default-reference discrepancy does not change a known explicit
    # geometry record, but cannot be used as proof of complete geometry.
    if _metadata_diff and "geometry_complete" in ir:
        ir["geometry_complete"] = False
        if isinstance(ir.get("extraction_completeness"), dict):
            ir["extraction_completeness"]["geometry"] = False
    # v0.75：盘中孔几何候选旁证（IR pads/vias 坐标已换算
    # mm；完整性取 geometry_complete，未显式完整/半径
    # 字段未定版时恒 unknown）。候选只挂 IR 供核对，
    # 不进 board_to_check_input、不喂券判定，待 dot 定版。
    if "pads" in ir or "vias" in ir:
        try:
            import via_in_pad as _via_mod
            ir["via_in_pad_candidate"] = \
                _via_mod.candidate_from_geometry({
                    "pads": ir.get("pads"),
                    "vias": ir.get("vias"),
                    "geometry_complete":
                        ir.get("geometry_complete"),
                    "coordinate_unit": "mm"})
        except Exception:
            ir["via_in_pad_candidate"] = {
                "kind": "via_in_pad_candidate",
                "status": "unknown", "via_in_pad": None,
                "full_count": None, "partial_count": None,
                "pairs": [], "candidate_only": True,
                "feeds_coupon": False, "layout_unverified": True,
                "unknown_reasons": ["candidate_module_error"]}
        ir["stats"]["via_in_pad_candidate_status"] = \
            ir["via_in_pad_candidate"]["status"]
    # v0.77：板框尺寸几何候选旁证（板框点列/弧线段编码
    # 未逐字段定版、IR 未保留原始点列，完整性未显式
    # 确认时恒 unknown）。候选只挂 IR 供核对，不进
    # board_to_check_input、不喂券判定，待 dot 定版。
    if ir["board"].get("outline"):
        try:
            import board_outline as _outline_mod
            ir["board_outline_candidate"] = \
                _outline_mod.candidate_from_geometry({
                    "points": ir["board"]["outline"].get("points"),
                    "geometry_complete": False,
                    "coordinate_unit": "mm"})
        except Exception:
            ir["board_outline_candidate"] = {
                "kind": "board_outline_candidate",
                "status": "unknown", "width_mm": None,
                "height_mm": None, "candidate_only": True,
                "feeds_coupon": False, "layout_unverified": True,
                "unknown_reasons": ["candidate_module_error"]}
        ir["stats"]["board_outline_candidate_status"] = \
            ir["board_outline_candidate"]["status"]
    # v0.79：铜层计数几何候选旁证（LAYER_PHYS 厚度单位/
    # 模板层语义未逐字段定版、IR 未保留原始层记录，
    # 层叠完整性未显式确认时恒 unknown）。候选只挂 IR
    # 供核对，不进 board_to_check_input、不喂券判定，
    # 待 dot 定版。
    if any(v for v in (ir["board"].get("layers_candidate")
                       or {}).values()):
        try:
            import layer_count as _layer_mod
            ir["layer_count_candidate"] = \
                _layer_mod.candidate_from_geometry({
                    "layers": [],
                    "stack_complete": False})
        except Exception:
            ir["layer_count_candidate"] = {
                "kind": "layer_count_candidate",
                "status": "unknown",
                "copper_layer_count": None,
                "copper_layer_codes": None,
                "candidate_only": True,
                "feeds_coupon": False,
                "layout_unverified": True,
                "unknown_reasons": ["candidate_module_error"]}
        ir["stats"]["layer_count_candidate_status"] = \
            ir["layer_count_candidate"]["status"]
    # v0.81：阻焊颜色候选旁证（阻焊层代码/颜色属性键
    # 未逐字段定版、IR 未保留原始层记录颜色，来源完整性
    # 未显式确认时恒 unknown）。候选只挂 IR 供核对，
    # 不进 board_to_check_input、不喂券判定，待 dot 定版。
    try:
        import solder_mask as _mask_mod
        ir["solder_mask_candidate"] = \
            _mask_mod.candidate_from_geometry({
                "records": [],
                "source_complete": False})
    except Exception:
        ir["solder_mask_candidate"] = {
            "kind": "solder_mask_candidate",
            "status": "unknown", "color": None,
            "source_count": None, "candidate_only": True,
            "feeds_coupon": False, "layout_unverified": True,
            "unknown_reasons": ["candidate_module_error"]}
    ir["stats"]["solder_mask_candidate_status"] = \
        ir["solder_mask_candidate"]["status"]
    # v0.83：表面处理候选旁证（表面处理属性键未逐字段
    # 定版、IR 未保留原始属性处理值，来源完整性未显式
    # 确认时恒 unknown）。候选只挂 IR 供核对，不进
    # board_to_check_input、不喂券判定，待 dot 定版。
    try:
        import surface_finish as _finish_mod
        ir["surface_finish_candidate"] = \
            _finish_mod.candidate_from_geometry({
                "records": [],
                "source_complete": False})
    except Exception:
        ir["surface_finish_candidate"] = {
            "kind": "surface_finish_candidate",
            "status": "unknown", "finish": None,
            "source_count": None, "candidate_only": True,
            "feeds_coupon": False, "layout_unverified": True,
            "unknown_reasons": ["candidate_module_error"]}
    ir["stats"]["surface_finish_candidate_status"] = \
        ir["surface_finish_candidate"]["status"]
    # v0.85：板厚候选旁证（板厚/层叠属性键未逐字段
    # 定版、IR 未保留原始层叠厚度，来源完整性未显式
    # 确认时恒 unknown）。候选只挂 IR 供核对，不进
    # board_to_check_input、不喂券判定，待 dot 定版。
    try:
        import board_thickness as _thick_mod
        ir["board_thickness_candidate"] = \
            _thick_mod.candidate_from_geometry({
                "records": [],
                "source_complete": False})
    except Exception:
        ir["board_thickness_candidate"] = {
            "kind": "board_thickness_candidate",
            "status": "unknown", "thickness_mm": None,
            "source_count": None, "candidate_only": True,
            "feeds_coupon": False, "layout_unverified": True,
            "unknown_reasons": ["candidate_module_error"]}
    ir["stats"]["board_thickness_candidate_status"] = \
        ir["board_thickness_candidate"]["status"]
    # v0.87：下单数量候选旁证（下单数量属性键未逐字段
    # 定版、IR 未保留原始订单记录，来源完整性未显式
    # 确认时恒 unknown）。候选只挂 IR 供核对，不进
    # board_to_check_input、不喂券判定，待 dot 定版。
    try:
        import quantity as _qty_mod
        ir["quantity_candidate"] = \
            _qty_mod.candidate_from_geometry({
                "records": [],
                "source_complete": False})
    except Exception:
        ir["quantity_candidate"] = {
            "kind": "quantity_candidate",
            "status": "unknown", "quantity": None,
            "source_count": None, "candidate_only": True,
            "feeds_coupon": False, "layout_unverified": True,
            "unknown_reasons": ["candidate_module_error"]}
    ir["stats"]["quantity_candidate_status"] = \
        ir["quantity_candidate"]["status"]
    # v0.89：拼板候选旁证（拼板属性键未逐字段定版、
    # IR 未保留原始订单记录，来源完整性未显式确认时
    # 恒 unknown）。候选只挂 IR 供核对，不进
    # board_to_check_input、不喂券判定，待 dot 定版。
    try:
        import panelization as _panel_mod
        ir["panelization_candidate"] = \
            _panel_mod.candidate_from_geometry({
                "records": [],
                "source_complete": False})
    except Exception:
        ir["panelization_candidate"] = {
            "kind": "panelization_candidate",
            "status": "unknown", "is_panel": None,
            "rows": None, "cols": None, "designs": None,
            "source_count": None, "candidate_only": True,
            "feeds_coupon": False, "layout_unverified": True,
            "unknown_reasons": ["candidate_module_error"]}
    ir["stats"]["panelization_candidate_status"] = \
        ir["panelization_candidate"]["status"]
    if legacy_r_fill_evidence is not None:
        ir[legacy_outline_evidence.FIELD] = legacy_r_fill_evidence
    if native_copper_layer_evidence is not None:
        ir[native_copper_evidence.FIELD] = native_copper_layer_evidence
    if native_line_geometry_evidence is not None:
        ir[native_line_evidence.FIELD] = native_line_geometry_evidence
    if native_legacy_via_geometry_evidence is not None:
        ir[native_line_evidence.LEGACY_VIA_FIELD] = native_legacy_via_geometry_evidence
    if native_migrated_suture_evidence is not None:
        ir[native_line_evidence.MIGRATED_SUTURE_FIELD] = native_migrated_suture_evidence
    if native_modern_pcb_evidence is not None:
        ir[native_modern_pcb_source_evidence.FIELD] = native_modern_pcb_evidence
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


def _component_for_check(comp, index):
    attrs = comp["attributes"]
    entry = {"name": comp["designator"] or comp["device_name"] or "未命名元件"}
    m = _PACKAGE_TOKEN_RE.search(str(comp["footprint"] or ""))
    if m:
        entry["package"] = (m.group(1) or m.group(2)).upper()
    ball = _pitch_from_attrs(attrs, ["ball pitch", "bga pitch", "球距"])
    if ball is not None:
        entry["bga_pitch_mm"] = ball
    pin = _pitch_from_attrs(attrs, ["pin pitch", "lead pitch", "引脚间距"])
    if pin is not None:
        entry["pin_pitch_mm"] = pin
    fp = None
    if comp.get("footprint_join_status") == "candidate_unverified":
        fp = _unique_footprint(comp, index)
        if fp is not None and isinstance(fp.get("package_pitch_candidate"), dict):
            entry["package_pitch_candidate"] = dict(fp["package_pitch_candidate"])
    return entry, fp


def _pcb_group_for_check(group, index, pcb_numbers,
                         schematic_ref_conflict=False,
                         instance_signatures=None):
    """多 PCB 同位号先逐文档取证，不能用首个实例替其他板作答。

    v1.74（dot 21:07 Origin）：若各板 PCB COMPONENT 本身没有
    显式 footprint 引用，但同名位号在原理图侧出现不同显式
    footprint 引用，不能缩成 name-only；保留 unknown 的
    ambiguous_pcb_footprint 旁证（无数值、不喂 SMT）。
    """
    rows = [_component_for_check(c, index) for c in group]
    first, fp = rows[0]
    if len(rows) == 1:
        return [first]
    name = min(entry["name"] for entry, _ in rows)
    for entry, _ in rows:
        entry["name"] = name
    # v1.99.19（dot 02:38 Origin）：PCB-only 不同显式 Footprint ID
    # 不能因 fp=None 被折叠成 name-only；先比较板域显式引用集合。
    _pcb_ref_ids = set()
    for _c in group:
        _r = _c.get("footprint_ref") or _c.get("footprint") \
            or _c.get("footprint_name")
        if isinstance(_r, str) and re.fullmatch(
                r"[0-9a-fA-F]{16,}", _r.strip()):
            _pcb_ref_ids.add(_canonical_id_text(_r))
    _pcb_ref_conflict = len(_pcb_ref_ids) > 1
    # v1.99.34（dot 02:38 Origin）：同显式 hex 引用但各板实际
    # source-only PAD 绑定签名（local id/编号/网/局部中心）不同，
    # 也不能缩成一条 name-only；按同引用几何分歧归 unknown。
    _pcb_geom_conflict = False
    if instance_signatures:
        _sigs = []
        for _c in group:
            _sig = instance_signatures.get(
                (_c.get("document"),
                 _canonical_id_text(_c.get("designator") or "")))
            if _sig:
                _sigs.append(_sig)
        if len(set(_sigs)) > 1:
            _pcb_geom_conflict = True
    _ref_conflict = (schematic_ref_conflict or _pcb_ref_conflict
                     or _pcb_geom_conflict)
    # 即使焊盘数、间距都一样，不同封装也不能视为同一个来源。
    if not _ref_conflict and all(other is fp and entry == first
                                 for entry, other in rows):
        return [first]
    if all(entry.keys() <= {"name", "package_pitch_candidate"} for entry, _ in rows):
        if not any("package_pitch_candidate" in entry for entry, _ in rows):
            if _ref_conflict:
                candidate = _footprint_pitch_candidate([], None)
                candidate.update(pad_count=None, comparison_status="unknown",
                                 unknown_reasons=["ambiguous_pcb_footprint"])
                return [{"name": name,
                         "package_pitch_candidate": candidate}]
            return [{"name": name}]
        # 仅有候选时按位号保留一条灰灯，原始逐板证据仍在 BoardIR。
        candidate = _footprint_pitch_candidate([], None)
        candidate.update(pad_count=None, comparison_status="unknown",
                         unknown_reasons=["ambiguous_pcb_footprint"])
        return [{"name": name, "package_pitch_candidate": candidate}]
    # 有显式封装或间距时逐板检查，不跨板配对，也不吞掉已知红灯。
    result = []
    for comp, (entry, _) in zip(group, rows):
        entry["name"] = f"PCB {pcb_numbers[comp['document']]} · {comp['designator']}"
        result.append(entry)
    return result


def board_to_check_input(ir):
    """把 BoardIR 转成 couponguard.check() 的输入 dict。

    元件按文档和位号去重（同位号优先 PCB，跨 PCB 不默认选板）；封装从
    Footprint 属性里认已知封装 token；球距/引脚间距只认属性里显式
    写明的 pitch 值，不从封装名猜。拿不到的字段保持 None，
    check() 据此报灰灯。v0.73：唯一 join 上的 FOOTPRINT
    间距候选以 package_pitch_candidate 透传作旁证，
    绝不写进 bga_pitch_mm/pin_pitch_mm 喂 SMT 判定。
    """
    by_key = {}
    pcb_numbers = {d["path"]: i for i, d in enumerate(
        (d for d in ir.get("documents", []) if d["kind"] == "pcb"), 1)}
    # v1.74：先收集同位号在非 PCB 文档上的显式 footprint 引用，
    # 供多 PCB 同名位号判定来源冲突（Origin 双 PCB 27 例）。
    sch_refs = {}
    for comp in ir["components"]:
        if comp.get("doc_kind") == "pcb" or not comp.get("designator"):
            continue
        ref = comp.get("footprint_ref") or comp.get("footprint")
        if isinstance(ref, str) and ref.strip():
            key = ("designator", _canonical_id_text(comp["designator"]))
            sch_refs.setdefault(key, set()).add((
                _canonical_id_text(ref),
                _canonical_id_text(comp.get("footprint_name") or "")))
    for comp in ir["components"]:
        key = (("designator", _canonical_id_text(comp["designator"]))
               if comp["designator"] else ("id", comp["document"], str(comp["id"])))
        group = by_key.setdefault(key, {})
        if comp["doc_kind"] == "pcb":
            doc = comp["document"]
            pcb_numbers.setdefault(doc, len(pcb_numbers) + 1)
            group.pop(None, None)  # 有 PCB 后不再用原理图兜底
            group.setdefault(doc, comp)
        elif not group:
            group[None] = comp
    index = _footprint_index(ir.get("footprints") or [])
    # v1.99.34：按 (document, 位号) 汇总 source-only PAD 绑定签名，
    # 仅用于识别跨板同引用局部几何分歧；不喂 SMT 数值。
    _comp_desig = {}
    for _c in ir["components"]:
        if _c.get("doc_kind") == "pcb" and _c.get("designator"):
            _comp_desig[(_c.get("document"), str(_c.get("id")))] = \
                _canonical_id_text(_c["designator"])
    _inst_sig = {}
    for _b in ir.get("footprint_instance_pad_bindings") or []:
        # New rotated candidates are an identity receipt only; never affect
        # existing cross-board signatures, SMT findings or coupon confidence.
        if _b.get("source_identity_only") is True:
            continue
        _k = (_b.get("document"), str(_b.get("component_id")))
        _dsg = _comp_desig.get(_k)
        if not _dsg:
            continue
        # v1.99.57：签名只描述局部封装几何/源身份，不含板级网络名；
        # 同封装跨板仅网络名不同（如 Origin C25）不是封装歧义。
        _sig = (_b.get("local_id"), _b.get("number"),
                _b.get("local_x_units"), _b.get("local_y_units"))
        _inst_sig.setdefault((_b.get("document"), _dsg), []).append(_sig)
    _inst_sig = {k: tuple(sorted(v, key=repr))
                 for k, v in _inst_sig.items()}
    components = []
    for key, group in by_key.items():
        components.extend(_pcb_group_for_check(
            list(group.values()), index, pcb_numbers,
            schematic_ref_conflict=len(sch_refs.get(key, ())) > 1,
            instance_signatures=_inst_sig))
    board = ir["board"]
    out = {"name": ir["project"]["name"],
           # v1.49：解析器内部精确尺寸直接作为权威 width_mm 透传；
           # 不暴露 width_mm_exact 供外部 JSON 同名键洗绿。
           "width_mm": (board["width_mm_exact"]
                        if board.get("width_mm_exact") is not None
                        else board["width_mm"]),
           "height_mm": (board["height_mm_exact"]
                         if board.get("height_mm_exact") is not None
                         else board["height_mm"]),
           "width_error_mm": board.get("width_error_mm", 0.0),
           "height_error_mm": board.get("height_error_mm", 0.0),
           "layers": board["layers"], "solder_mask": board["solder_mask"],
            "surface_finish": board["surface_finish"],
           "via_in_pad": board["via_in_pad"],
           "components": components}
    return out


def legacy_device_footprint_default_finding(ir):
    """Independent review finding, not a claim of an invalid PCB."""
    differences = ir.get("legacy_device_footprint_default_differences") or []
    if not differences:
        return None
    return {"level": "unknown",
            "rule_id": "IR-DEVICE-FOOTPRINT-DEFAULT-DIFFERS",
            "item": "PCB 实例封装与项目 Device 默认封装",
            "detail": f"{len(differences)} 个旧数组 PCB 实例明示封装与"
                      "项目默认封装不同（可能有意替换/默认信息陈旧）；"
                      "保持 PCB 显式引用，不能仅据默认值确认几何",
            "advice": "查看 BoardIR legacy_device_footprint_default_differences，"
                      "按文档/实例 ID 核查元数据与实际封装，不自动替换",
            "coupon_impact": "unknown"}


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
