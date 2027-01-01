"""v1.42：epro2 板框 R 矩形与分段/ARC 并集修复 + 第 17/18 块样本。

- `_path_points` 支持 ["R", x, y, w, h, rotation?, radius?]：
  旧版把 x/y/w/h 当普通点，ESP32 4500→4720 mil、fullobjects
  3910→4195 mil，fullobjects 宽被算成 106.553mm 触发假红。
- `_path_points` 支持 `'ARC'` 端点（不展开弧高）；`_extract_outline`
  聚合首个含板框 PCB 文档内全部 layer 7/11/BOARD_OUTLINE POLY 的
  并集，任一段不可解析则返回 None 记灰灯不返回部分包围盒。
  SimpleFOC 18 段板框旧版 47.744x0.041mm 假红 → v1.42 并集 55.419x53.255mm；v1.44 按 dot 18:32 对含 ARC/不闭合轮廓改为 BRD-SIZE-ERR 灰灯（33 灰+1 绿），不编造尺寸。
- 新增第 17 块 easyeda/easyeda-viewer full-objects.epro2（Apache-2.0）
  与第 18 块 simplefoc/Arduino-SimpleFOCShield v4（MIT）；18 块来自
  12 个上游仓库，findings 204 条（灰 191/204=0.936，绿 13），解析
  18/18，worst 18/18，Recall/Precision 仍无样本。
"""
import hashlib
import json
import math
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import couponguard  # noqa: E402
import eprj3_parser  # noqa: E402
from benchmark import real_samples  # noqa: E402

S_FULL = "third-party-easyeda-full-objects-epro2-f7d44877"
S_SF = "third-party-simplefoc-shield-v4-epro2-2a5743bc"


def _bbox(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return max(xs) - min(xs), max(ys) - min(ys)


def test_rect_arguments_and_radius_bounds():
    # dot 19:03 的 R 反例。半径按短边校验，横竖方向和小数边界都要覆盖。
    for w, h in ((3000, 2000), (2000, 3000), (1000.5, 1234)):
        base = ["R", -220, 50, w, h]
        limit = min(w, h) / 2
        for tail in ([], [0], [0, 0], [0, limit]):
            assert _bbox(eprj3_parser._path_points(base + tail)) == (w, h)
        for tail in ([0, 0, 1], [0, -1], [0, 3000],
                     [0, math.nextafter(limit, math.inf)], [0, True],
                     [0, "0"], [False], [0, None], [0, math.inf]):
            assert eprj3_parser._path_points(base + tail) is None, tail
    assert eprj3_parser._path_points(["R", 0, 0, 3000]) is None


def test_rect_unrepresentable_coordinates_and_radius():
    for path in (["R", 0, 0, 3000, 2000, 0, 10**400],
                 ["R", 1e308, 0, 1e308, 2000],
                 ["R", 0, 1e30, 3000, 2000]):
        assert eprj3_parser._path_points(path) is None


def test_rect_rounded_rotation_needs_known_extrema():
    # 300 mil 正方形半径 150 mil 时，按尖角旋转 45° 会误报 10.776 mm。
    assert eprj3_parser._path_points(["R", 0, 0, 300, 300, 45, 150]) is None
    for rot in (90, -90, 270):
        pts = eprj3_parser._path_points(["R", 0, 0, 3000, 2000, rot, 1000])
        w, h = _bbox(pts)
        assert math.isclose(w, 2000) and math.isclose(h, 3000)


def _parse_outline(tmp_path, paths):
    file = tmp_path / "outline.epru"
    rows = ['{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|']
    for i, path in enumerate(paths, 2):
        header = {"type": "POLY", "ticket": i, "id": str(i)}
        inner = {"layerId": 11, "path": path}
        rows.append(json.dumps(header) + "||" + json.dumps(inner) + "|")
    file.write_text("\n".join(rows) + "\n", encoding="utf-8")
    ir = eprj3_parser.parse_project(file)
    sizes = [(f["rule_id"], f["level"]) for f in couponguard.check(ir["board"])
             if f["rule_id"].startswith("BRD-SIZE")]
    return ir, sizes


def _assert_bad_outline(tmp_path, good, bad):
    for paths in ([bad], [good, bad], [bad, good]):
        ir, sizes = _parse_outline(tmp_path, paths)
        assert ir["board"]["outline"] is None
        poly = ir["stats"]["extraction_by_type"]["POLY"]
        assert (poly["extracted"], poly["total"]) == (len(paths) - 1, len(paths))
        assert sizes == [("BRD-SIZE-ERR", "unknown")], (paths, sizes)


def test_rect_bad_record_prevents_partial_green(tmp_path):
    good = ["R", 0, 0, 3000, 2000, 0, 0]
    for bad in (good + [1], good[:-1] + [-1], good[:-1] + [3000]):
        _assert_bad_outline(tmp_path, good, bad)


def test_point_array_requires_exactly_two_coordinates():
    for point in ([0], [0, 0, 1], (0, 0, None), [0, 0, 0, 0], [False, 0]):
        assert eprj3_parser._path_points([[0, 2000], point, [3000, 0]]) is None


def test_point_object_rejects_unverified_attributes():
    pts = [{"x": 0, "y": 0}, {"x": 3000, "y": 0}, {"x": 0, "y": 2000}]
    for extra in ({"arc": True}, {"arc": False}, {"bulge": 0.5},
                  {"z": 0}, {"radius": None}, {"command": "L"}):
        assert eprj3_parser._path_points([dict(pts[0], **extra), *pts[1:]]) is None


def test_point_record_prevents_partial_green(tmp_path):
    # dot 19:03 的两个反例，单条及混排都不允许只读 x/y 给出尺寸。
    pairs = [[0, 0], [3000, 0], [3000, 2000], [0, 2000]]
    objects = [dict(x=x, y=y) for x, y in pairs]
    _assert_bad_outline(tmp_path, pairs, [*pairs[:-1], [0, 2000, 1]])
    _assert_bad_outline(tmp_path, objects, [dict(objects[0], arc=True), *objects[1:]])


def test_plain_points_keep_size_verdicts(tmp_path):
    for width, level in ((3000, "green"), (5000, "red")):
        pairs = [[0, 0], [width, 0], [width, 2000], [0, 2000]]
        for path in (pairs, [dict(y=y, x=x) for x, y in pairs]):
            ir, sizes = _parse_outline(tmp_path, [path])
            assert ir["board"]["width_mm"] == round(width * 0.0254, 3)
            assert ir["board"]["height_mm"] == 50.8
            assert dict(sizes) == {"BRD-SIZE-100": level, "BRD-SIZE-MIN": "green"}


def _assert_retraced_outline(tmp_path, paths):
    ir, sizes = _parse_outline(tmp_path, paths)
    assert ir["board"]["outline"] is None, paths
    assert sizes == [("BRD-SIZE-ERR", "unknown")], (paths, sizes)
    assert any("重复直线边" in w["message"] for w in ir["warnings"])


def test_outline_retraced_diagonal(tmp_path):
    # dot 19:03：一条对角线往返也能配平端点，但不能据此给出长宽。
    for path in ([0, 0, "L", 3000, 2000, 0, 0],
                 [3000, 2000, 0, 0, 3000, 2000],
                 [0, 0, "L", 3000, 2000, 0.01, 0.01],
                 [[0, 0], [3000, 2000], [0, 0]],
                 [{"x": 0, "y": 0}, {"x": 3000, "y": 2000}, {"x": 0, "y": 0}]):
        _assert_retraced_outline(tmp_path, [path])


def test_outline_repeated_edge_across_records(tmp_path):
    forward = [0, 0, "L", 3000, 2000]
    good = ["R", 0, 0, 3000, 2000]
    for other in (forward, [3000, 2000, "L", 0, 0],
                  [3000.01, 2000, "L", 0, 0.01]):
        for paths in ([forward, other], [good, forward, other],
                      [other, forward, good]):
            _assert_retraced_outline(tmp_path, paths)


def test_outline_repeated_edge_in_nonzero_area_loop(tmp_path):
    # 外伸后沿原路折返，另有合法面积也不能采用包围盒。
    _assert_retraced_outline(tmp_path, [
        [0, 0, "L", 3000, 0, 3000, 2000, 5000, 2500, 3000, 2000, 0, 2000, 0, 0]])
    # 三角形的隐式闭合边与另一段路径的第一条边重合。
    _assert_retraced_outline(tmp_path, [
        [[0, 0], [3000, 0], [3000, 2000]],
        [0, 0, "L", 3000, 2000, 0, 2000, 0, 0]])


def test_outline_distinct_edges_keep_original_bounds(tmp_path):
    # 共享端点、首尾点相同、分段倒序或容差内接合均不算重边。
    for paths in ([[0, 0, "L", 3000, 0, 3000, 2000, 0, 2000, 0, 0]],
                  [[[0, 0], [3000, 0], [3000, 2000], [0, 2000], [0, 0]]],
                  [[0, 0, "L", 3000, 0, 3000, 2000],
                   [0, 0, "L", 0, 2000, 3000.04, 2000]]):
        ir, sizes = _parse_outline(tmp_path, paths)
        assert ir["board"]["outline"]["width_mil"] == (
            3000.04 if len(paths) == 2 else 3000)
        assert ir["board"]["height_mm"] == 50.8
        assert dict(sizes) == {"BRD-SIZE-100": "green", "BRD-SIZE-MIN": "green"}


def test_path_points_rect_arc_and_outline_union():
    # R 矩形：宽高取 w/h，不再把 x/y/w/h 当坐标点
    w, h = _bbox(eprj3_parser._path_points(
        ["R", -220, 3730, 4500, 3750, 0, 0]))
    assert (w, h) == (4500.0, 3750.0)
    w2, h2 = _bbox(eprj3_parser._path_points(
        ["R", 95, 1005, 2225, 1065, 0, 0]))
    assert (w2, h2) == (2225.0, 1065.0)
    # 旋转 90° 宽高互换
    w3, h3 = _bbox(eprj3_parser._path_points(
        ["R", 0, 0, 4500, 3750, 90, 0]))
    assert abs(w3 - 3750.0) < 1e-6 and abs(h3 - 4500.0) < 1e-6
    assert eprj3_parser._path_points(
        ["R", 0, 0, -10, 20, 0, 0]) is None
    # ARC 段只取端点
    pts = eprj3_parser._path_points(
        [1520.983, -711.276, "ARC", 45.2731, 1524.546, -709.7902])
    assert len(pts) == 2 and abs(pts[-1][0] - 1524.546) < 1e-6
    # 分段板框：两段 L 合并并集；不可解析段则不返回部分并集
    def poly(path, layer=11):
        return {"type": "POLY", "line_no": 1,
                "inner": {"layerId": layer, "path": path}}
    doc = {"kind": "pcb", "path": "p", "_records": [
        poly([0, 0, "L", 100, 0]),
        poly([100, 0, "L", 100, 50, 0, 50, 0, 0]),
    ]}
    out = eprj3_parser._extract_outline([doc], [])
    assert out is not None
    assert abs(out["width_mm"] - 2.54) < 1e-9
    assert abs(out["height_mm"] - 1.27) < 1e-9
    warns = []
    bad_doc = {"kind": "pcb", "path": "p", "_records": [
        poly([0, 0, "L", 100, 0]),
        poly([0, 0, "WEIRD", 100]),
    ]}
    assert eprj3_parser._extract_outline([bad_doc], warns) is None
    assert any("无法识别" in w["message"] for w in warns)


def test_epro2_fullobjects_and_simplefoc_samples():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    assert len(reg) >= 18
    by = {s["sample_id"]: s for s in reg}
    f = by[S_FULL]
    assert f["sha256"] == \
        "b4436365f23a8cace6bd234b1582004766b69759daeeb746d456698b0cdde1b2"
    assert f["size_bytes"] == 1133264
    assert (f["extraction"]["extracted_records"],
            f["extraction"]["total_records"]) == (645, 714)
    assert Counter(x["level"] for x in f["findings"]) == Counter(
        {"unknown": 12, "green": 1})
    s = by[S_SF]
    assert s["sha256"] == \
        "41992c66e85a8c9cbfba2a75412eff8baac606cf55697e1851e1ba77ac98c9b1"
    assert s["size_bytes"] == 581259
    assert (s["extraction"]["extracted_records"],
            s["extraction"]["total_records"]) == (1023, 1716)
    assert Counter(x["level"] for x in s["findings"]) == Counter(
        {"unknown": 33, "green": 1})
    for sid, lic_word in ((S_FULL, "Apache License"),
                          (S_SF, "MIT License")):
        d = (ROOT / by[sid]["file"]).parent
        t = (d / "LICENSE").read_text(encoding="utf-8")
        assert lic_word in t or (sid == S_SF and "MIT" in t)
        md = (d / "LICENSE_AND_SOURCE.md").read_text(encoding="utf-8")
        assert by[sid]["sha256"] in md
    # SimpleFOC 真实 CLI 重跑：ARC/不闭合轮廓尺寸灰灯，无红黄
    proc = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"),
         str(ROOT / s["file"]), "--json"], capture_output=True, text=True,
        encoding="utf-8", timeout=240)
    assert proc.returncode == 3, proc.stdout[-200:]
    i = proc.stdout.find('{\n  "findings"')
    pl = json.loads(proc.stdout[i:])
    assert Counter(x["level"] for x in pl["findings"]) == Counter({"unknown": 34})
    assert Counter(x["rule_id"] for x in pl["findings"]) == Counter(
        x["rule_id"] for x in s["findings"])
    brd = [x for x in pl["findings"]
           if x["rule_id"].startswith("BRD-SIZE")]
    assert len(brd) == 1 and brd[0]["rule_id"] == "BRD-SIZE-ERR"
    assert brd[0]["level"] == "unknown"
    assert not any(x["level"] in ("red", "yellow")
                   for x in pl["findings"])
    # fullobjects CLI 重跑：不再有 106.553mm 假红
    proc2 = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"),
         str(ROOT / f["file"]), "--json"], capture_output=True, text=True,
        encoding="utf-8", timeout=240)
    assert proc2.returncode == 3, proc2.stdout[-200:]
    j = proc2.stdout.find('{\n  "findings"')
    pl2 = json.loads(proc2.stdout[j:])
    assert Counter(x["level"] for x in pl2["findings"]) == Counter({"unknown": 13})
    assert Counter(x["rule_id"] for x in pl2["findings"]) == Counter(
        x["rule_id"] for x in f["findings"])
    brd2 = [x for x in pl2["findings"]
            if x["rule_id"].startswith("BRD-SIZE")]
    assert len(brd2) == 1 and brd2[0]["rule_id"] == "BRD-SIZE-ERR"
    assert brd2[0]["level"] == "unknown"
    assert not any(x["level"] in ("red", "yellow")
                   for x in pl2["findings"])


def test_18_sample_metrics_and_docs():
    reg = real_samples.load_registry(ROOT / "benchmark" / "real_samples.json")
    m = real_samples.compute_real_metrics(reg)
    assert m["sample_count"] == m["scored_count"] == len(reg)
    assert m["gray_share"]["k"] >= 191 and m["gray_share"]["n"] >= 204
    assert abs(m["gray_share"]["value"]
               - m["gray_share"]["k"] / m["gray_share"]["n"]) < 1e-9
    assert m["parse_success_rate"]["value"] == 1.0
    assert m["parse_success_rate"]["n"] == len(reg)
    assert m["worst_level_match"]["value"] == 1.0
    assert m["worst_level_match"]["n"] == len(reg)
    md = (ROOT / "benchmark" / "RESULTS_REAL.md").read_text(encoding="utf-8")
    assert md == real_samples.render_markdown(reg, m)
    assert f"登记合格样本：{len(reg)} 块" in md
    assert f"{m['gray_share']['k']}/{m['gray_share']['n']}" in md
