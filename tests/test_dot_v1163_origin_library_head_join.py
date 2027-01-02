"""v1.99.63（dot 02:38 Origin）：数组 HEAD 记录读取 85 库 uuid/title，
库名不再 null；4 个重复焊盘号库保守 unknown，PCB 171 组件 join 166/5。"""
import itertools
import json
import math
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def test_public_origin_library_head_title_and_component_join():
    path = next((ROOT / "benchmark" / "samples").glob(
        "origin-my-user04-*/*.epro"))
    ir = parser.parse_project(path)
    fps = ir.get("footprints", [])
    assert len(fps) == 85
    assert all(f.get("name") and isinstance(f.get("name"), str)
               for f in fps)
    assert all(len(f.get("id", "")) == 16 for f in fps)
    status = {}
    for f in fps:
        status[f["status"]] = status.get(f["status"], 0) + 1
    assert status == {"extracted": 81, "unknown": 4}
    unknown = [f for f in fps if f["status"] == "unknown"]
    assert all(f["unknown_reasons"] == ["duplicate_pad_number"]
               for f in unknown)
    comps = [c for c in ir["components"] if c.get("doc_kind") == "pcb"]
    joins = {}
    for c in comps:
        joins[c["footprint_join_status"]] = \
            joins.get(c["footprint_join_status"], 0) + 1
    assert joins == {"candidate_unverified": 166, "unknown": 5}
    c2 = next(c for c in comps if c.get("designator") == "C2")
    assert c2["footprint_ref"] == "76a663a7bd50c949"
    assert c2["footprint_join_status"] == "candidate_unverified"
    assert c2["footprint_name"] is None
    assert ir["geometry_complete"] is False
    assert not ir.get("pads")
    # dot 02:38：27 个显式不同封装 ID 的歧义必须在 PCB-only 投影下
    # 独立成立（不依赖原理图组件集合）；丢失原理图仍 27 歧义/0 数值。
    pcb_only = dict(ir)
    pcb_only["components"] = [c for c in ir["components"]
                              if c.get("doc_kind") == "pcb"]
    out = parser.board_to_check_input(pcb_only)
    rows = [(c["name"], c["package_pitch_candidate"])
            for c in out["components"]
            if "package_pitch_candidate" in c]
    amb = [n for n, c in rows
           if c["unknown_reasons"] == ["ambiguous_pcb_footprint"]]
    assert len(rows) == 110
    assert len(amb) == 27
    assert set(amb) == {"C1", "C2", "C4", "C5", "C6", "C7", "C13", "C14",
                        "C18", "C19", "C20", "C22", "CN1", "H5", "H6",
                        "Q1", "R6", "R7", "R9", "R18", "R19", "R20",
                        "U2", "U5", "U6", "U8", "U12"}
    assert all(c["min_center_spacing_mm"] is None
               and c["feeds_smt"] is False for _, c in rows)
    # 85 个库条目的局部 pitch 候选同样 0 数值、不喂 SMT；几何未完整。
    fpc = [f.get("package_pitch_candidate") or {} for f in fps]
    assert len(fpc) == 85
    assert all(c.get("min_center_spacing_mm") is None
               and c.get("feeds_smt") is False
               and c.get("geometry_complete") is False
               and c.get("kind") == "pin_pitch_candidate" for c in fpc)
    # dot 02:38：独立原始库 PAD 局部中心距对比：27 个显式不同封装 ID，
    # 13 个真实局部最小中心距不同（U8 2.499868→.499872；U6 1.27→.499872），
    # 产品仍 0 数值 pitch；此处只锁原始源差异计数，不把局部距当成品 pitch。
    z = zipfile.ZipFile(path)

    def _rows(name):
        return [json.loads(line) for line in
                z.read(name).decode("utf-8").splitlines()
                if line.startswith("[")]

    def _raw_min_pitch(fid):
        ps = [(x[5], float(x[6]) * 0.0254, float(x[7]) * 0.0254)
              for x in _rows(f"FOOTPRINT/{fid}.efoo")
              if x[0] == "PAD" and isinstance(x[5], str) and x[5]]
        vals = [math.dist(a[1:3], b[1:3])
                for a, b in itertools.combinations(ps, 2)
                if a[0] != b[0] and math.dist(a[1:3], b[1:3]) > 1e-9]
        return min(vals, default=None)

    refs = {}
    for name in z.namelist():
        if not (name.startswith("PCB/") and name.endswith(".epcb")):
            continue
        rows = _rows(name)
        attrs = {}
        for x in rows:
            if x[0] == "ATTR" and len(x) > 8 and x[7] in (
                    "Designator", "Footprint"):
                attrs.setdefault(x[3], {})[x[7]] = x[8]
        for x in rows:
            if x[0] != "COMPONENT":
                continue
            a = attrs.get(x[1], {})
            ref, f = a.get("Designator"), a.get("Footprint")
            if ref and f:
                refs.setdefault(ref, []).append(
                    (name, f, _raw_min_pitch(f)))
    multi = {k: v for k, v in refs.items()
             if len({x[0] for x in v}) > 1}
    different = {k: v for k, v in multi.items()
                 if len({x[1] for x in v}) > 1}
    assert len(different) == 27
    dist_diff = [k for k, v in different.items()
                 if len({round(x[2], 6) for x in v
                         if x[2] is not None}) > 1]
    assert len(dist_diff) == 13
    assert "U8" in dist_diff and "U6" in dist_diff
