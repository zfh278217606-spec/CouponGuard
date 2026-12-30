"""官方 CAM 导出语义辅助（v0.54，dot 2026-12-30 02:30 证据）。

dot 用历史公开 400x100 双层样本的官方 Gerber ZIP 实测
（tests/evidence/handoff-v049-public-cam-drill-20261230.md，
realboard 分支 b52d297）：

- Drill_PTH_Through.DRL 219 孔（201 元件孔 + 18 via），
  Drill_PTH_Through_Via.DRL 的 18 条完整是前者的子集，
  Drill_NPTH_Through.DRL 6 条；独立钻孔位置 225，不是
  243。把各 CAM 文件条数直接相加会重复计 via。
- FlyingProbeTesting.json 402 行只有 201 个唯一脚：每脚
  恰好 2 行，除 PIN_NO 外字段完全相同；402 行不等于
  402 个物理焊盘，也不能据此判定双面接触。27 个空网脚
  在飞针格式里被命名为 NET_1..NET_27（均不在 PCB 声明
  NET 中），直接字符串比对会误报 27 脚网络差异；但用户
  也可能真把网络命名为 NET_n，不能正则一律删除。

本模块只固化这两条已实测的导出语义，供后续 CAM 对照
使用；它不是通用 Gerber/Excellon 解析器，不解析文件
格式，不改变真实设计网表。语义不明的输入一律标
complete=False（灰），不猜、不假绿：

- 钻孔只在「同位置 + 同孔径 + 种类兼容（pth_via 是 pth
  的子集声明）+ 层跨度不冲突」时合并；同 XY 不同孔径、
  镀孔/非镀孔同位置、未知种类文件都不粗暴去重。
- 飞针 NET_n 别名只在「该名不在声明 NET 中 + 原生脚
  空网 + 坐标吻合」三条件同时成立时认定；任一不成立
  按真实差异报。
"""

import math
import re

# dot 实测容差：钻孔位置/孔径双重匹配容差 0.002mm，
# 最大位置误差 0.00025146mm。合并判据取同一容差。
DRILL_TOL_MM = 0.002
# 飞针坐标与原生坐标最大浮点误差 1.83e-12 mil；
# 坐标吻合判据取 0.01mil（样本原生偏移上限量级）。
PROBE_COORD_TOL_MIL = 0.01

_DRILL_KINDS = ("pth", "pth_via", "npth")
_NET_ALIAS_RE = re.compile(r"^NET_\d+$")


def _finite_number(value):
    return (isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value))


def _hole_key(hole):
    """校验单孔字段，返回 (x, y, dia, span) 或 None。"""
    if not isinstance(hole, dict):
        return None
    x, y, dia = hole.get("x_mm"), hole.get("y_mm"), \
        hole.get("diameter_mm")
    if not (_finite_number(x) and _finite_number(y)
            and _finite_number(dia) and dia > 0):
        return None
    span = hole.get("span")
    if span is not None:
        if not (isinstance(span, (list, tuple)) and len(span) == 2
                and all(isinstance(s, int)
                        and not isinstance(s, bool) for s in span)):
            return None
        span = tuple(span)
    return (float(x), float(y), float(dia), span)


def _kinds_compatible(a, b):
    """pth_via 是 pth 的子集声明（dot 实测），可合并；
    npth 与镀孔种类不兼容，同位置须报冲突不合并。"""
    if a == b:
        return True
    return {a, b} == {"pth", "pth_via"}


def summarize_drill_files(files, expected_unique_holes=None):
    """汇总多个钻孔文件的独立孔数（子集文件不重复计）。

    files: [{"name": str, "kind": "pth"|"pth_via"|"npth",
             "holes": [{"x_mm", "y_mm", "diameter_mm",
                        "span"?(可选 [起层, 止层])}]}]

    返回 dict：unique_holes（合并后独立孔数）、
    total_rows（各文件条数之和）、subset_duplicates
    （被子集语义合并掉的条数）、conflicts（同位置不同
    孔径/种类冲突数）、invalid_rows、unknown_kind_files、
    complete（有冲突/无效/未知种类时 False，灰灯）。
    冲突孔仍各计一条并标 complete=False，不替用户裁决
    哪个是对的。

    v0.60（dot 2026-12-30 09:30 P0）：complete 只是
    模块内部归并语义，不是 CAM 全覆盖通过。另给
    coverage_complete（须传 expected_unique_holes 独立
    预期孔数且与 unique_holes 相等才 True；未传预期
    一律 False，未覆盖不假绿）与 geometry_complete
    （complete 且 coverage_complete）。同 XY/孔径先
    span=null 再两个不同已知 span 时，累计已知 span
    判冲突，不被空跨度吞掉。
    """
    result = {
        "unique_holes": 0,
        "total_rows": 0,
        "subset_duplicates": 0,
        "conflicts": 0,
        "invalid_rows": 0,
        "unknown_kind_files": 0,
        "complete": True,
        "coverage_complete": False,
        "geometry_complete": False,
    }
    if not isinstance(files, (list, tuple)):
        result["complete"] = False
        return result
    accepted = []  # [kind, x, y, dia, {已知 span 集合}]
    for entry in files:
        if not isinstance(entry, dict):
            result["complete"] = False
            continue
        kind = entry.get("kind")
        holes = entry.get("holes")
        if kind not in _DRILL_KINDS or not isinstance(holes, list):
            # 种类不明的文件不参与合并：其覆盖语义未声明，
            # 不能默认与其它文件互补或重叠。
            result["unknown_kind_files"] += 1
            result["complete"] = False
            continue
        for hole in holes:
            result["total_rows"] += 1
            parsed = _hole_key(hole)
            if parsed is None:
                result["invalid_rows"] += 1
                result["complete"] = False
                continue
            x, y, dia, span = parsed
            merged = False
            conflict = False
            for acc in accepted:
                akind, ax, ay, adia, aspans = acc
                if abs(ax - x) > DRILL_TOL_MM or \
                        abs(ay - y) > DRILL_TOL_MM:
                    continue
                same_dia = abs(adia - dia) <= DRILL_TOL_MM
                span_ok = span is None or not aspans \
                    or span in aspans
                if same_dia and span_ok and \
                        _kinds_compatible(akind, kind):
                    merged = True
                    if span is not None:
                        acc[4].add(span)
                    break
                # 同位置但孔径/种类/跨度不一致：不粗暴去重，
                # 也不裁决，计冲突并灰灯。
                conflict = True
            if merged:
                result["subset_duplicates"] += 1
                continue
            if conflict:
                result["conflicts"] += 1
                result["complete"] = False
            accepted.append([kind, x, y, dia,
                             {span} if span is not None
                             else set()])
    result["unique_holes"] = len(accepted)
    result["coverage_complete"] = bool(
        isinstance(expected_unique_holes, int)
        and not isinstance(expected_unique_holes, bool)
        and expected_unique_holes >= 0
        and expected_unique_holes == result["unique_holes"])
    result["geometry_complete"] = bool(
        result["complete"] and result["coverage_complete"])
    return result


def classify_flying_probe(rows, declared_nets, native_pins):
    """归并飞针导出行并分类网络差异。

    rows: [{"pin_name", "pin_no", "net", "x_mil", "y_mil"}]
    declared_nets: PCB 声明的 NET 名集合
    native_pins: {pin_name: {"net", "x_mil", "y_mil"}}

    返回 dict：unique_pins（除 PIN_NO 外完全相同的重复
    行合并后）、duplicate_rows、net_aliases（满足三条件
    的 NET_n 空网别名脚数）、net_mismatches（真实网络
    差异脚名列表）、conflicting_rows（同脚多行除 PIN_NO
    外还有字段不同）、complete（有冲突/字段缺失时
    False）。

    v0.60（dot 2026-12-30 09:30 P0）：同网脚也必须
    坐标吻合（旧版同网直接 continue，错位/缺坐标仍
    complete）；原生脚在飞针里整脚缺失计 missing_pins
    并 complete=False；另给 coverage_complete（飞针脚
    集合与原生脚集合双向相等）与 geometry_complete
    （complete 且 coverage_complete）。complete 只是
    内部归并语义，未覆盖不假绿。
    """
    result = {
        "unique_pins": 0,
        "duplicate_rows": 0,
        "net_aliases": 0,
        "net_mismatches": [],
        "conflicting_rows": 0,
        "missing_pins": [],
        "coord_mismatches": [],
        "complete": True,
        "coverage_complete": False,
        "geometry_complete": False,
    }
    if not isinstance(rows, (list, tuple)) \
            or not isinstance(native_pins, dict):
        result["complete"] = False
        return result
    declared = set(declared_nets or [])
    by_pin = {}
    for row in rows:
        if not isinstance(row, dict) \
                or not isinstance(row.get("pin_name"), str) \
                or not row["pin_name"]:
            result["complete"] = False
            continue
        # PIN_NO 只是顺序编号，不参与物理脚身份（dot 实测
        # 每脚 2 行仅 PIN_NO 不同）。
        identity = {k: v for k, v in row.items() if k != "pin_no"}
        name = row["pin_name"]
        if name in by_pin:
            if by_pin[name] == identity:
                result["duplicate_rows"] += 1
            else:
                result["conflicting_rows"] += 1
                result["complete"] = False
            continue
        by_pin[name] = identity
    result["unique_pins"] = len(by_pin)
    for name, row in by_pin.items():
        native = native_pins.get(name)
        if not isinstance(native, dict):
            result["net_mismatches"].append(name)
            result["complete"] = False
            continue
        probe_net = row.get("net") or ""
        native_net = native.get("net") or ""
        coords_match = all(
            _finite_number(row.get(k))
            and _finite_number(native.get(k))
            and abs(row[k] - native[k]) <= PROBE_COORD_TOL_MIL
            for k in ("x_mil", "y_mil"))
        if probe_net == native_net:
            if not coords_match:
                result["coord_mismatches"].append(name)
                result["complete"] = False
            continue
        if _NET_ALIAS_RE.match(probe_net) \
                and probe_net not in declared \
                and native_net == "" \
                and coords_match:
            # 导出器给空网脚起的飞针测试名，不是真实接线
            # 差异；三条件缺一都不认定（用户可真命名 NET_n）。
            result["net_aliases"] += 1
        else:
            result["net_mismatches"].append(name)
    result["net_mismatches"].sort()
    result["coord_mismatches"].sort()
    result["missing_pins"] = sorted(
        set(native_pins) - set(by_pin))
    if result["missing_pins"]:
        result["complete"] = False
    result["coverage_complete"] = bool(
        set(by_pin) == set(native_pins))
    result["geometry_complete"] = bool(
        result["complete"] and result["coverage_complete"])
    return result
