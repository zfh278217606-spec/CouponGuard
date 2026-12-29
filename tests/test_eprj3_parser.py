import json, pathlib, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from eprj3_parser import (parse_record_line, resolve_records, parse_project,
                          board_to_check_input)
from couponguard import check

ROOT = pathlib.Path(__file__).parent.parent
FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "synthetic-demo"


def test_parse_standard_record_line():
    rec, warn = parse_record_line(
        '{"type":"COMPONENT","ticket":2,"id":"e1"}||{"locked":false,"partId":"p1"}|')
    assert warn is None
    assert rec["type"] == "COMPONENT" and rec["id"] == "e1"
    assert rec["ticket"] == 2 and rec["inner"]["partId"] == "p1"
    assert rec["deleted"] is False


def test_parse_delete_and_pure_json_and_blank():
    rec, warn = parse_record_line('{"type":"COMPONENT","ticket":9,"id":"e1"}||')
    assert warn is None and rec["deleted"] is True and rec["inner"] is None
    rec, warn = parse_record_line('{"type":"META","ticket":1,"id":"META","title":"T"}')
    assert warn is None and rec["inner"] == {"title": "T"}
    assert parse_record_line("   ") == (None, None)


def test_bad_lines_warn_not_crash():
    for line in ["not json at all", '{"nope":1}||{}|',
                 '{"type":"X","ticket":1}||{broken|', "[1,2,3]"]:
        rec, warn = parse_record_line(line, source="f", line_no=7)
        assert rec is None and warn is not None and warn["line"] == 7


def test_resolve_ticket_wins_and_delete():
    lines = [
        '{"type":"COMPONENT","ticket":2,"id":"e1"}||{"positionX":1}|',
        '{"type":"COMPONENT","ticket":5,"id":"e1"}||{"positionX":2}|',
        '{"type":"COMPONENT","ticket":3,"id":"e1"}||{"positionX":3}|',
        '{"type":"COMPONENT","ticket":2,"id":"e2"}||{"positionX":9}|',
        '{"type":"COMPONENT","ticket":6,"id":"e2"}||',
        '{"type":"DOCHEAD","ticket":1}||{"docType":"PCB"}|',
    ]
    records = [parse_record_line(l)[0] for l in lines]
    resolved, superseded, deleted = resolve_records(records)
    by_id = {r["id"]: r for r in resolved if r["id"]}
    assert by_id["e1"]["inner"]["positionX"] == 2  # ticket 最大者胜
    assert "e2" not in by_id and deleted == 1
    assert superseded == 3
    assert any(r["type"] == "DOCHEAD" for r in resolved)


def test_fixture_board_ir():
    ir = parse_project(FIXTURE)
    assert ir["project"]["name"] == "SyntheticDemo"
    assert ir["stats"]["documents"] == 2
    assert ir["stats"]["bad_lines"] == 0
    kinds = {d["kind"] for d in ir["documents"]}
    assert kinds == {"sch", "pcb"}
    designators = {c["designator"] for c in ir["components"]}
    assert designators == {"U1", "R1"}  # 已删除的 U_DELETED 不出现
    # 板框 3937x2441 mil ≈ 100.0x62.0 mm
    assert abs(ir["board"]["width_mm"] - 100.0) < 0.1
    assert abs(ir["board"]["height_mm"] - 62.0) < 0.1
    # 层数只给候选，不冒充确定值
    assert ir["board"]["layers"] is None
    assert ir["board"]["layers_candidate"]["layer_phys_copper_count"] == 2
    unknown_fields = {u["field"] for u in ir["unknowns"]}
    assert {"layers", "solder_mask", "surface_finish", "via_in_pad"} <= unknown_fields


def test_fixture_check_input_bga_red_and_grey():
    board = board_to_check_input(parse_project(FIXTURE))
    # U1 在原理图+PCB 各一份，按位号去重后只剩一份
    assert [c["name"] for c in board["components"]] == ["U1", "R1"]
    u1 = board["components"][0]
    assert u1["package"] == "BGA" and u1["bga_pitch_mm"] == 0.4
    results = check(board)
    levels = {(r["rule_id"], r["level"]) for r in results}
    assert ("SMT-BGA-04", "red") in levels
    assert ("BRD-SIZE-100", "green") in levels
    # 提取不到的下单选项报灰灯，不给假绿灯
    assert ("PCB-BLK-2L", "unknown") in levels
    assert ("PCB-ENIG-FEE", "unknown") in levels
    assert ("PCB-VIA-IN-PAD", "unknown") in levels


def test_single_pcb_file_input():
    ir = parse_project(FIXTURE / "pcb" / "PCB1.epcb2")
    assert ir["stats"]["documents"] == 1
    assert ir["board"]["width_mm"] is not None


def test_cli_on_fixture_and_dump_ir():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(FIXTURE), "--dump-ir"],
        capture_output=True, text=True)
    assert proc.returncode == 1  # BGA 红灯
    assert "BoardIR" in proc.stdout and "SMT-BGA-04" in proc.stdout
    ir = json.loads(proc.stdout.split("--- BoardIR JSON ---", 1)[1])
    assert ir["schema"].startswith("couponguard.board_ir/")
    assert ir["project"]["name"] == "SyntheticDemo"


def test_cli_json_input_still_works():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"),
         str(ROOT / "examples" / "normal.json")],
        capture_output=True, text=True)
    assert proc.returncode == 0
    assert "全绿" not in proc.stdout  # 报告用语以结论行为准
    assert "在免费范围内" in proc.stdout
