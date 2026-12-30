"""v0.73 封装几何间距防御提取（合成样本）。

FOOTPRINT 焊盘坐标算最小中心距候选：仅显式完整几何 +
明确坐标单位才给数值，单位/完整性不明恒 unknown 灰灯；
候选只作旁证永不喂 SMT 判定，与声明 pitch 冲突报黄
不取较小者冒充。字段形态未定版，待 dot 真机样本；
以下均为合成构造，非真实工程证据。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import couponguard
import eprj3_parser
import package_pitch


def _bga_pads(pitch_mil=16, side=4):
    return [{"num": f"{chr(65 + row)}{col + 1}",
             "centerX": col * pitch_mil,
             "centerY": row * pitch_mil}
            for row in range(side) for col in range(side)]


def _board(comp):
    return {"name": "合成板", "width_mm": 50, "height_mm": 40,
            "layers": 2, "solder_mask": "green",
            "surface_finish": "OSP", "via_in_pad": False,
            "components": [comp]}


def _candidate_findings(board):
    return [f for f in couponguard.check(board)
            if f["rule_id"] == "SMT-PITCH-CANDIDATE"]


def test_bga_grid_mil_candidate_consistent():
    cand = package_pitch.estimate_package_pitch(
        _bga_pads(), coordinate_unit="mil",
        geometry_complete=True, declared_pitch_mm=0.4,
        package="BGA-16")
    assert cand["status"] == "candidate"
    assert cand["kind"] == "ball_pitch_candidate"
    # 16mil=0.4064mm，与声明 0.4 的 mil 量化偏差不误报
    assert cand["min_center_spacing_mm"] == 0.4064
    assert cand["comparison_status"] == "consistent"
    assert cand["pitch_conflict"] is False
    assert cand["candidate_only"] is True
    assert cand["feeds_smt"] is False
    assert package_pitch.candidate_finding(cand, 0.4, "U1") \
        is None


def test_unit_or_completeness_unverified_unknown():
    pads = _bga_pads()
    for kwargs, reason in (
            ({"geometry_complete": True},
             "missing_coordinate_unit"),
            ({"coordinate_unit": "mil"},
             "geometry_completeness_unverified"),
            ({"coordinate_unit": "mil",
              "geometry_complete": False},
             "geometry_completeness_unverified"),
            ({"coordinate_unit": "mil",
              "geometry_complete": "true"},
             "malformed_geometry_complete"),
            ({"coordinate_unit": "furlong",
              "geometry_complete": True},
             "unknown_coordinate_unit")):
        cand = package_pitch.estimate_package_pitch(
            pads, **kwargs)
        assert cand["status"] == "unknown", kwargs
        assert cand["min_center_spacing_mm"] is None
        assert reason in cand["unknown_reasons"]
        finding = package_pitch.candidate_finding(
            cand, 0.4, "U1")
        assert finding["level"] == "unknown"


def test_mm_pin_candidate():
    pads = [{"number": str(i + 1), "x": i * 0.5, "y": 0}
            for i in range(4)] + \
        [{"number": str(i + 5), "x": i * 0.5, "y": 3}
         for i in range(4)]
    cand = package_pitch.estimate_package_pitch(
        pads, coordinate_unit="mm", geometry_complete=True,
        declared_pitch_mm=0.5, package="QFN-8")
    assert cand["status"] == "candidate"
    assert cand["kind"] == "pin_pitch_candidate"
    assert cand["min_center_spacing_mm"] == 0.5
    assert cand["comparison_status"] == "consistent"


def test_malformed_pads_unknown_no_subset():
    base = {"coordinate_unit": "mm", "geometry_complete": True}
    cases = (
        ([{"num": "1", "x": 0, "y": 0},
          {"num": " 1 ", "x": 0.5, "y": 0}],
         "duplicate_pad_number"),
        ([{"num": "1", "x": 0, "y": 0},
          {"num": "2", "y": 0}],
         "missing_pad_x"),
        ([{"num": "1", "x": 0, "centerX": 0.1, "y": 0},
          {"num": "2", "x": 0.5, "y": 0}],
         "conflicting_pad_x"),
        ([{"num": "1", "x": 0, "y": 0},
          {"num": "2", "x": 0, "y": 0}],
         "duplicate_pad_center"),
        ([{"num": "1", "x": "0", "y": 0},
          {"num": "2", "x": 0.5, "y": 0}],
         "malformed_pad_x"),
        ([{"num": "1", "x": 0, "y": 0}, "junk"],
         "malformed_pad_entry"),
        ([{"num": "1", "x": 0, "y": 0}],
         "insufficient_pads"),
    )
    for pads, reason in cases:
        cand = package_pitch.estimate_package_pitch(
            pads, **base)
        assert cand["status"] == "unknown", reason
        assert cand["min_center_spacing_mm"] is None
        assert reason in cand["unknown_reasons"]


def test_conflict_yellow_and_no_declared_gray():
    cand = package_pitch.estimate_package_pitch(
        _bga_pads(), coordinate_unit="mil",
        geometry_complete=True, declared_pitch_mm=0.5,
        package="BGA-16")
    assert cand["comparison_status"] == "conflict"
    assert cand["pitch_conflict"] is True
    finding = package_pitch.candidate_finding(cand, 0.5, "U1")
    assert finding["level"] == "yellow"
    assert "不取较小者" in finding["detail"]
    finding = package_pitch.candidate_finding(cand, None, "U1")
    assert finding["level"] == "unknown"
    assert "不喂" in finding["detail"]
    finding = package_pitch.candidate_finding(cand, "0.5", "U1")
    assert finding["level"] == "unknown"


def test_candidate_finding_rejects_forged_candidate():
    good = package_pitch.estimate_package_pitch(
        _bga_pads(), coordinate_unit="mil",
        geometry_complete=True, package="BGA-16")
    for forged in (
            {**good, "feeds_smt": True},
            {**good, "candidate_only": False},
            {**good, "geometry_complete": False},
            {**good, "coordinate_unit": None},
            {**good, "min_center_spacing_mm": "0.4064"},
            {**good, "status": "extracted"},
            "junk", None):
        finding = package_pitch.candidate_finding(
            forged, 0.4, "U1")
        assert finding["level"] == "unknown", forged


def _line(rtype, rid, body):
    return json.dumps({"type": rtype, "id": rid, "ticket": 1}) \
        + "||" + json.dumps(body) + "|"


def _attr(rid, parent, key, value):
    return _line("ATTR", rid, {"parentId": parent, "key": key,
                               "value": value})


def _native_project(tmp_path, declaration, name="v073.epcb2"):
    lines = [
        _line("DOCHEAD", "head-pcb",
              {"docType": "PCB", "uuid": "pcb-1"}),
        _line("COMPONENT", "c1",
              {"x": 1000, "y": 2000, "angle": 0, "layerId": 1}),
        _attr("a-des", "c1", "Designator", "U1"),
        _attr("a-fp", "c1", "Footprint", "fp1"),
        _line("DOCHEAD", "head-fp1",
              {"docType": "FOOTPRINT", "uuid": "fp1"}),
        _line("META", "meta-fp1",
              {"title": "BGA-16",
               "attributes": {"Name": "BGA-16", **declaration}}),
    ]
    for i, pad in enumerate(_bga_pads()):
        lines.append(_line("PAD", f"fp1-pad{i}", pad))
    path = tmp_path / name
    path.write_text("\n".join(lines), encoding="utf-8")
    return eprj3_parser.parse_project(path)


def test_parser_segment_explicit_declaration_candidate(tmp_path):
    ir = _native_project(tmp_path, {
        "geometryComplete": True, "coordinateUnit": "mil",
        "declaredPitchMm": 0.4})
    fp = ir["footprints"][0]
    cand = fp["package_pitch_candidate"]
    assert cand["status"] == "candidate"
    assert cand["min_center_spacing_mm"] == 0.4064
    assert cand["comparison_status"] == "consistent"
    assert ir["stats"]["footprint_pitch_candidates"] == 1
    assert ir["stats"]["footprint_pitch_unknown"] == 0
    assert any(u["field"] == "package_pitch_candidate"
               for u in ir["unknowns"])
    board = eprj3_parser.board_to_check_input(ir)
    comp = board["components"][0]
    # 候选透传作旁证，绝不写进声明 pitch 喂 SMT
    assert comp["package_pitch_candidate"]["status"] == \
        "candidate"
    assert "bga_pitch_mm" not in comp
    assert "pin_pitch_mm" not in comp
    findings = _candidate_findings(board)
    assert len(findings) == 1
    assert findings[0]["level"] == "unknown"  # 无声明 pitch


def test_parser_segment_without_declaration_unknown(tmp_path):
    ir = _native_project(tmp_path, {}, name="nodecl.epcb2")
    cand = ir["footprints"][0]["package_pitch_candidate"]
    assert cand["status"] == "unknown"
    assert cand["min_center_spacing_mm"] is None
    assert "missing_coordinate_unit" in cand["unknown_reasons"]
    assert "geometry_completeness_unverified" in \
        cand["unknown_reasons"]
    assert ir["stats"]["footprint_pitch_unknown"] == 1


def test_parser_record_conflicting_unit_unknown(tmp_path):
    lines = [
        _line("DOCHEAD", "head-pcb",
              {"docType": "PCB", "uuid": "pcb-1"}),
        _line("FOOTPRINT", "fp-a", {
            "name": "QFN-8", "geometryComplete": True,
            "coordinateUnit": "mm",
            "pads": [{"num": "1", "x": 0, "y": 0},
                     {"num": "2", "x": 0.5, "y": 0}]}),
        _attr("a-unit", "fp-a", "coordinateUnit", "mil"),
    ]
    path = tmp_path / "conflict.epcb2"
    path.write_text("\n".join(lines), encoding="utf-8")
    ir = eprj3_parser.parse_project(path)
    cand = ir["footprints"][0]["package_pitch_candidate"]
    assert cand["status"] == "unknown"
    assert cand["min_center_spacing_mm"] is None
    assert "conflicting_coordinate_unit" in \
        cand["unknown_reasons"]


def test_epru_footprint_doc_candidate(tmp_path):
    records = [
        {"type": "DOCHEAD", "docType": "FOOTPRINT",
         "title": "QFN-8"},
        ["ATTR", "a1", "FOOTPRINT", "geometryComplete", True],
        ["ATTR", "a2", "FOOTPRINT", "coordinateUnit", "mm"],
    ]
    for i in range(4):
        records.append(["PAD", f"p{i}", 0, 1, 0, str(i + 1),
                        i * 0.5, 0])
    path = tmp_path / "fp.epru"
    path.write_text("\n".join(json.dumps(r) for r in records),
                    encoding="utf-8")
    ir = eprj3_parser.parse_project(path)
    cand = ir["footprints"][0]["package_pitch_candidate"]
    assert cand["status"] == "candidate"
    assert cand["min_center_spacing_mm"] == 0.5
    assert cand["kind"] == "pin_pitch_candidate"


def test_check_conflict_yellow_declared_stands():
    cand = package_pitch.estimate_package_pitch(
        [{"num": "1", "x": 0, "y": 0},
         {"num": "2", "x": 0.35, "y": 0}],
        coordinate_unit="mm", geometry_complete=True,
        package="QFN-8")
    board = _board({"name": "U1", "package": "QFN",
                    "pin_pitch_mm": 0.5,
                    "package_pitch_candidate": cand})
    findings = couponguard.check(board)
    cand_findings = [f for f in findings
                     if f["rule_id"] == "SMT-PITCH-CANDIDATE"]
    assert len(cand_findings) == 1
    assert cand_findings[0]["level"] == "yellow"
    # 不取候选较小者冒充：声明 0.5 不触发 SMT-PIN 红灯
    assert not any(f["rule_id"] == "SMT-PIN-04"
                   and f["level"] == "red" for f in findings)


def test_check_candidate_never_feeds_smt():
    cand = package_pitch.estimate_package_pitch(
        [{"num": "1", "x": 0, "y": 0},
         {"num": "2", "x": 0.35, "y": 0}],
        coordinate_unit="mm", geometry_complete=True,
        package="QFN-8")
    # 无声明 pitch：候选再小也不判红、更不放行，灰灯
    board = _board({"name": "U1", "package": "QFN",
                    "package_pitch_candidate": cand})
    findings = couponguard.check(board)
    assert _candidate_findings(board)[0]["level"] == "unknown"
    assert not any(f["level"] == "red" for f in findings)
    # 声明 pitch 本身违规：按声明判红，候选一致不另报
    board = _board({"name": "U1", "package": "QFN",
                    "pin_pitch_mm": 0.35,
                    "package_pitch_candidate": cand})
    findings = couponguard.check(board)
    assert any(f["rule_id"] == "SMT-PIN-04"
               and f["level"] == "red" for f in findings)
    assert _candidate_findings(board) == []


def test_large_grid_closest_pair():
    pads = [{"num": f"{row}-{col}", "x": col * 0.4,
             "y": row * 0.4}
            for row in range(100) for col in range(100)]
    cand = package_pitch.estimate_package_pitch(
        pads, coordinate_unit="mm", geometry_complete=True,
        declared_pitch_mm=0.4, package="BGA-10000")
    assert cand["status"] == "candidate"
    assert cand["pad_count"] == 10000
    assert cand["min_center_spacing_mm"] == 0.4
    assert cand["comparison_status"] == "consistent"
