"""未选板时，同位号不能靠 PCB 文档顺序决定封装间距。"""
from itertools import permutations
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import couponguard
import eprj3_parser as parser
import package_pitch


def _part(doc, ref, name="U1", attrs=None, kind="pcb"):
    return dict(document=doc, doc_kind=kind, id="c1", designator=name,
                footprint=ref, footprint_ref=ref, footprint_name=None,
                attributes=attrs or {}, device_name=None)


def _board(*parts, fps=None):
    if fps is None:
        fps = _footprints()
    parser._join_footprints(parts, fps)
    return parser.board_to_check_input(dict(
        project={"name": "multi"}, components=parts, footprints=fps,
        board=dict.fromkeys(("width_mm", "height_mm", "layers", "solder_mask",
                             "surface_finish", "via_in_pad"))))


def _footprints():
    fps = []
    for ref, step in (("fp-a", 0.35), ("fp-b", 0.5)):
        candidate = package_pitch.estimate_package_pitch(
            [{"num": "1", "x": 0, "y": 0}, {"num": "2", "x": step, "y": 0}],
            coordinate_unit="mm", geometry_complete=True, package="QFN")
        fps.append(dict(id=ref, status="extracted", package_pitch_candidate=candidate))
    return fps


def test_ambiguous_pitch_never_selects_first_or_borrows_from_schematic():
    for other in (None, "fp-b", "missing"):
        parts = [_part("sch", "fp-b", attrs={"pin pitch": 0.3}, kind="sch"),
                 _part("p1", "fp-a"), _part("p2", other, "Ｕ０１")]
        for order in permutations(parts):
            board = _board(*order)
            comp, = board["components"]
            assert comp["name"] == "U1" and "pin_pitch_mm" not in comp
            cand = comp["package_pitch_candidate"]
            assert cand["status"] == "unknown" and cand["feeds_smt"] is False
            assert cand["min_center_spacing_mm"] is None and cand["pad_count"] is None
            assert cand["unknown_reasons"] == ["ambiguous_pcb_footprint"]
            f, = [f for f in couponguard.check(board) if f["rule_id"].startswith("SMT-")]
            assert f["rule_id"] == "SMT-PITCH-CANDIDATE" and f["level"] == "unknown"
            assert "未选板" in f["detail"] and "单个 PCB" in f["advice"]


def test_distinct_footprint_ids_even_with_equal_geometry_are_ambiguous():
    a, b = _part("p1", "fp-a"), _part("p2", "fp-b")
    # 两个封装都缺坐标单位时，候选字典可能完全一样。
    fp = package_pitch.estimate_package_pitch([])
    fps = [dict(id=ref, status="extracted", package_pitch_candidate=dict(fp))
           for ref in ("fp-a", "fp-b")]
    comp, = _board(a, b, fps=fps)["components"]
    assert comp["package_pitch_candidate"]["unknown_reasons"] == ["ambiguous_pcb_footprint"]


def test_shared_footprint_and_single_board_keep_one_candidate():
    one = _board(_part("a", "fp-a"))
    assert one["components"][0]["package_pitch_candidate"]["min_center_spacing_mm"] == 0.35
    for other in (_part("b", "fp-a"), _part("sch", "fp-b", kind="sch")):
        for order in permutations([_part("a", "fp-a"), other]):
            assert _board(*order) == one


def test_footprint_join_requires_one_extracted_source():
    fps = _footprints()
    fps[0]["name"], fps[1]["name"] = "QFN-A", "QFN-B"
    part = _part("p", "fp-a")
    part["footprint_name"] = "QFN-A"
    assert "package_pitch_candidate" in _board(part, fps=fps)["components"][0]
    part["footprint_name"] = "QFN-B"
    assert "package_pitch_candidate" not in _board(part, fps=fps)["components"][0]
    part["footprint_name"] = None
    assert "package_pitch_candidate" not in _board(part, fps=fps + [dict(fps[0])])["components"][0]
    fps[0]["status"] = "unknown"
    assert "package_pitch_candidate" not in _board(part, fps=fps)["components"][0]


def test_different_declared_pitches_stay_on_their_own_boards():
    parts = [_part("a", "fp-a", attrs={"pin pitch": 0.35}),
             _part("b", "fp-b", attrs={"pin pitch": 0.5})]
    for order in permutations(parts):
        board = _board(*order)
        assert len(board["components"]) == 2
        for c in board["components"]:
            assert c["pin_pitch_mm"] == c["package_pitch_candidate"]["min_center_spacing_mm"]
        f, = [f for f in couponguard.check(board) if f["rule_id"].startswith("SMT-")]
        assert f["rule_id"] == "SMT-PIN-04" and f["level"] == "red"
        assert "PCB" in f["item"] and "U1" in f["item"]


def test_real_projects_ambiguous_candidates_survive_reversed_components():
    cases = [
        ("easyeda-ra6e2-*/*.epro2", 25, {"LED1", "LED2", "H1"}),
        ("easyeda-full-objects-*/*.epro2", 4, {"U1"}),
        ("easyeda-viewer-fulltest-*/*.epro2", 4, {"U1"}),
    ]
    for pattern, count, expected in cases:
        path, = (ROOT / "benchmark/samples").glob(pattern)
        ir = parser.parse_project(path)
        snapshots = []
        for parts in (ir["components"], ir["components"][::-1]):
            board = parser.board_to_check_input(dict(ir, components=parts))
            rows = [(c["name"], c["package_pitch_candidate"]) for c in board["components"]
                    if "package_pitch_candidate" in c]
            assert len(rows) == len(dict(rows)) == count
            assert {name for name, q in rows if "ambiguous_pcb_footprint"
                    in q["unknown_reasons"]} == expected
            assert all(q["status"] == "unknown" and not q["feeds_smt"] for _, q in rows)
            snapshots.append(dict(rows))
        assert snapshots[0] == snapshots[1]


def test_schematic_ref_conflict_marks_origin_multi_pcb_ambiguous():
    """v1.74（dot 21:07 Origin）：双 PCB 同位号 PCB 侧无显式
    footprint，但同名位号在原理图侧显式 footprint 不同，不能缩成
    name-only；真实 Origin 样本应恰好 27 个 ambiguous 灰灯、无数值。
    """
    def part(doc, kind, ref=None):
        p = _part(doc, ref, kind=kind)
        if ref is None:
            p["footprint"] = None
            p["footprint_ref"] = None
        return p

    def board(parts):
        return parser.board_to_check_input(dict(
            project={"name": "multi"},
            components=parts, footprints=[],
            board=dict.fromkeys(("width_mm", "height_mm", "layers",
                                 "solder_mask", "surface_finish",
                                 "via_in_pad")),
            documents=[dict(path="p1", kind="pcb"),
                       dict(path="p2", kind="pcb")]))

    parts = [part("s1", "sch", "fp-a"), part("s2", "sch", "fp-b"),
             part("p1", "pcb"), part("p2", "pcb")]
    comp, = board(parts)["components"]
    assert comp["name"] == "U1"
    cand = comp["package_pitch_candidate"]
    assert cand["status"] == "unknown"
    assert cand["unknown_reasons"] == ["ambiguous_pcb_footprint"]
    assert cand["min_center_spacing_mm"] is None and comp.keys() == {
        "name", "package_pitch_candidate"}
    same = board([part("s1", "sch", "fp-a"), part("s2", "sch", "fp-a"),
                  part("p1", "pcb"), part("p2", "pcb")])
    assert same["components"] == [{"name": "U1"}]

    path = next((ROOT / "benchmark/samples").glob(
        "origin-my-user04-*/*.epro"))
    ir = parser.parse_project(path)
    out = parser.board_to_check_input(ir)
    rows = [(c["name"], c["package_pitch_candidate"])
            for c in out["components"] if "package_pitch_candidate" in c]
    # v1.99.63：库 HEAD title 读取后 166/171 PCB 组件唯一 join；
    # 27 显式不同封装仍 ambiguous；其余仅局部候选，绝不喂 SMT。
    amb = [(n, c) for n, c in rows
           if c["unknown_reasons"] == ["ambiguous_pcb_footprint"]]
    assert len(amb) == 27
    assert len(rows) == 110
    assert all(c["min_center_spacing_mm"] is None
               and c["feeds_smt"] is False
               and c["candidate_only"] is True
               and c["geometry_complete"] is False for _, c in rows)
    assert all(c["pad_count"] is None for _, c in amb)
    non_amb = [(n, c) for n, c in rows
               if c["unknown_reasons"] != ["ambiguous_pcb_footprint"]]
    assert len(non_amb) == 83
    assert all("missing_coordinate_unit" in c["unknown_reasons"]
               and isinstance(c.get("pad_count"), int)
               and c["pad_count"] >= 1 for _, c in non_amb)
