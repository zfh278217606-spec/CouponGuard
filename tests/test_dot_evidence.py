"""dot 真机证据修复测试（v0.11）。

证据来源：dot 在嘉立创 EDA 专业版 V4.1.140 的实机回报——
官方 DRC 嵌套分类树、.epru 数组记录、.epro ZIP 包结构。
本文件样本均为按证据结构构造的**合成数据**（非真实导出），
PAD/LINE/VIA/NET 字段布局为候选布局，待 dot 复跑确认。
"""
import json
import pathlib
import subprocess
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import drc_bridge
import eprj3_parser
import erc
import trace

ROOT = pathlib.Path(__file__).parent.parent


# ---------------------------------------------------------- DRC 嵌套树
def _leaf(error_type, obj_type, info, idx, x=100, y=200, objs=None):
    return {"errorType": error_type, "errorObjType": obj_type,
            "errorInfo": info, "globalIndex": idx,
            "pos": {"x": x, "y": y}, "objs": objs if objs is not None else []}


def _tree_2cat_4leaf():
    """等价探针：2 分类 4 叶子（--require-flat 语义）。"""
    return {"passed": False, "details": [
        {"name": "Clearance Error", "count": 2, "list": [
            _leaf("Clearance", "Track", "track too close", 1,
                  objs=[{"net": "GND"}]),
            _leaf("Clearance", "Pad", "pad too close", 2, x=300, y=400)]},
        {"name": "Physical Error", "count": 2, "list": [
            _leaf("Physical", "Via", "via issue", 3, x=1, y=2),
            _leaf("Physical", "Track", "track issue", 4, x=3, y=4)]}]}


def test_nested_tree_2cat_4leaf_flattens_to_4():
    out = drc_bridge.normalize_official_findings(_tree_2cat_4leaf())
    assert len(out) == 4  # 扁平化后逐叶子一条，不丢叶子
    assert [f["rule_id"] for f in out] == [
        "OFFICIAL-CLEARANCE", "OFFICIAL-CLEARANCE",
        "OFFICIAL-PHYSICAL", "OFFICIAL-PHYSICAL"]
    assert all(f["level"] == "red" and f["source"] == "official"
               for f in out)
    assert "间距" in out[0]["item"] and "物理" in out[2]["item"]
    # 真机叶子字段原样保留
    assert out[0]["global_index"] == 1
    assert out[0]["error_obj_type"] == "Track"
    assert out[0]["error_info"] == "track too close"
    assert out[0]["pos"] == {"x": 100, "y": 200}
    assert out[0]["objs"] == [{"net": "GND"}]
    assert out[0]["category_path"] == ["Clearance Error"]
    assert out[0]["net"] == "GND"
    # pos 单位未经证据确认，不冒充 mm 坐标
    assert "x_mm" not in out[0]
    assert "原始单位" in out[0]["detail"]
    # 去重不得把不同叶子误合并
    assert len(drc_bridge.dedupe_findings(out)) == 4


def test_nested_tree_count_mismatch_grey():
    raw = _tree_2cat_4leaf()
    raw["details"][0]["count"] = 5  # 声明 5 实际 2
    out = drc_bridge.normalize_official_findings(raw)
    leaves = [f for f in out if f["level"] == "red"]
    grey = [f for f in out if f["level"] == "unknown"]
    assert len(leaves) == 4 and len(grey) == 1
    assert grey[0]["reason"] == "OFFICIAL_DRC_COUNT_MISMATCH"
    assert grey[0]["declared_count"] == 5
    assert grey[0]["actual_leaf_count"] == 2


def test_passed_details_consistency():
    green = drc_bridge.normalize_official_findings(
        {"passed": True, "details": []})
    assert len(green) == 1 and green[0]["level"] == "green"
    # passed=false 但无明细：灰灯，不假绿也不编造红灯
    out = drc_bridge.normalize_official_findings(
        {"passed": False, "details": []})
    assert len(out) == 1 and out[0]["level"] == "unknown"
    assert out[0]["reason"] == "OFFICIAL_DRC_PASSED_MISMATCH"
    # passed=true 却有叶子：叶子照报 + 矛盾灰灯
    raw = _tree_2cat_4leaf()
    raw["passed"] = True
    out = drc_bridge.normalize_official_findings(raw)
    assert sum(f["level"] == "red" for f in out) == 4
    assert any(f["reason"] == "OFFICIAL_DRC_PASSED_MISMATCH"
               for f in out)


def test_nested_subcategory_and_unknown_category():
    raw = {"passed": False, "details": [
        {"name": "Clearance Error", "count": 1, "list": [
            {"name": "Track to Pad", "count": 1, "list": [
                _leaf("Clearance", "Track", "nested", 9)]}]},
        {"name": "Weird Error", "count": 1, "list": [
            _leaf("Weird", "Via", "odd", 10)]}]}
    out = drc_bridge.normalize_official_findings(raw)
    assert len(out) == 2
    assert out[0]["category_path"] == ["Clearance Error", "Track to Pad"]
    assert out[1]["rule_id"] == "OFFICIAL-WEIRD-ERROR"
    assert "Weird Error" in out[1]["item"]


def test_flat_forms_still_compatible():
    out = drc_bridge.normalize_official_findings(
        [{"type": "clearance", "message": "x", "x": 1, "y": 2}])
    assert out[0]["rule_id"] == "OFFICIAL-CLEARANCE"
    assert out[0]["x_mm"] == 1.0
    # 旧容器里装新树也能展开
    out = drc_bridge.normalize_official_findings(
        {"errors": _tree_2cat_4leaf()["details"]})
    assert len(out) == 4
    assert drc_bridge.normalize_official_findings(
        {"nope": 1})[0]["level"] == "unknown"


# ------------------------------------------------------------- .epru 合成
def _synthetic_epru_lines():
    """按 dot 证据结构构造的合成 .epru（非真实导出）。

    COMPONENT/ATTR 位置为证据确认形态；PAD/LINE/VIA/NET 为
    候选布局 A（[type, id, net, ...]），待 dot 复跑确认。
    板框 0..3937.01 单位对应 100x100mm（证据范围）。
    """
    return [
        {"type": "DOCHEAD"},
        {"type": "CANVAS"},
        ["NET", "net1", "GND"], ["NET", "net2", "VCC"],
        ["NET", "net3", "SDA"], ["NET", "net4", "SCL"],
        ["COMPONENT", "e1", 1000, 1000, 0, 1, 0, None, 0, 0, 0],
        ["ATTR", "a1", "e1", "Designator", "R1"],
        ["ATTR", "a2", "e1", "Value", "10k"],
        ["ATTR", "a3", "e1", "Footprint", "R0805"],
        ["ATTR", "a4", "e1", "Supplier Part", "C17414"],
        ["ATTR", "a5", "e1", "Manufacturer Part", "RC0805FR-0710KL"],
        ["PAD", "p1", "GND", 900, 1000, 1],
        ["PAD", "p2", "VCC", 1100, 1000, 1],
        ["VIA", "v1", "GND", 500, 500, 11],
        ["LINE", "l1", "SDA", 1, 10, 100, 100, 900, 100],
        ["LINE", "l2", "SCL", 2, 10, 100, 300, 900, 300],
        ["LINE", "o1", None, 7, 10, 0, 0, 3937.007874015748, 0],
        ["LINE", "o2", None, 7, 10, 3937.007874015748, 0, 3937.007874015748, 3937.007874015748],
        ["LINE", "o3", None, 7, 10, 3937.007874015748, 3937.007874015748, 0, 3937.007874015748],
        ["LINE", "o4", None, 7, 10, 0, 3937.007874015748, 0, 0],
        ["TEXT", "t1", "hello"],
    ]


def _write_epru(path):
    path.write_text("\n".join(json.dumps(x) for x in
                              _synthetic_epru_lines()),
                    encoding="utf-8")
    return path


def test_unit_conversion_outline_range():
    # 证据：板框 0..3937.01 单位 = 100mm
    assert abs(3937.01 * eprj3_parser.EPRU_UNIT_MM - 100.0) < 0.01
    assert abs(eprj3_parser._epru_mm(3937.01) - 100.0) < 0.01


def test_epru_synthetic_extraction(tmp_path):
    ir = eprj3_parser.parse_project(_write_epru(tmp_path / "board.epru"))
    assert ir["project"]["source_kind"] == "epru-file"
    assert ir["stats"]["epru_documents"] == 1
    comp = ir["components"][0]
    assert comp["designator"] == "R1" and comp["value"] == "10k"
    assert comp["footprint"] == "R0805"
    assert comp["supplier_part"] == "C17414"
    assert comp["manufacturer_part"] == "RC0805FR-0710KL"
    assert comp["layer"] == "TopLayer"
    assert {n["name"] for n in ir["nets"]} == {"GND", "VCC", "SDA", "SCL"}
    assert len(ir["traces"]) == 2
    assert ir["traces"][0]["net"] == "SDA"
    assert ir["traces"][0]["width_mm"] == 0.254
    assert len(ir["pads"]) == 2 and len(ir["vias"]) == 1
    assert ir["vias"][0]["layer"] == "MultiLayer"
    # 板框 3937.01 单位 -> 100x100mm
    assert abs(ir["board"]["width_mm"] - 100.0) < 0.01
    assert abs(ir["board"]["height_mm"] - 100.0) < 0.01
    cand = ir["board"]["layers_candidate"]
    assert cand["epru_copper_layer_codes_used"] == [1, 2]
    assert cand["copper_layer_count_lower_bound"] == 2
    assert ir["board"]["layers"] is None  # 候选不冒充确定层数
    # 单位已定版 1 mil（v0.42 dot 实测），不再报单位待确认；
    # 布局完整性仍如实标注
    fields = {u["field"] for u in ir["unknowns"]}
    assert "epru_unit" not in fields
    assert {"epru_field_layout", "layers"} <= fields
    assert ir["pins_complete"] is False
    # 检查输入：R0805 封装可识别，板框绿灯
    board = eprj3_parser.board_to_check_input(ir)
    assert board["components"][0]["package"] == "0805"


def test_epru_unrecognized_line_layout_grey(tmp_path):
    lines = _synthetic_epru_lines() + [["LINE", "lx", "???"]]
    p = tmp_path / "board.epru"
    p.write_text("\n".join(json.dumps(x) for x in lines),
                 encoding="utf-8")
    ir = eprj3_parser.parse_project(p)
    assert ir["stats"]["unextracted_records"].get("LINE") == 1
    assert ir["traces_complete"] is False
    assert any("LINE" in w["message"] for w in ir["warnings"])
    assert eprj3_parser.parse_warning_finding(ir)["level"] == "unknown"
    findings = trace.check_traces(ir)
    assert any(f["level"] == "unknown"
               and "提取不完整" in f["detail"] for f in findings)


def test_epru_erc_pins_incomplete_not_false_red(tmp_path):
    ir = eprj3_parser.parse_project(_write_epru(tmp_path / "board.epru"))
    findings = erc.check_erc(ir)
    pullup = [f for f in findings if f["rule_id"] == "ERC-I2C-002"]
    assert pullup and all(f["level"] == "unknown" for f in pullup)
    short = [f for f in findings if f["rule_id"] == "ERC-PWR-001"]
    assert short and short[0]["level"] == "unknown"  # nets 不完整不假绿


# ------------------------------------------------------------- .epro 合成
def _write_epro(path, extra_members=()):
    text = "\n".join(json.dumps(x) for x in _synthetic_epru_lines())
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("project2.json", json.dumps({"name": "DemoProj"}))
        z.writestr("pcb/board.epru", text)
        z.writestr("lib/sym.epsb", b"\x00\x01\x02")
        for name, data in extra_members:
            z.writestr(name, data)
    return path


def test_epro_synthetic_archive(tmp_path):
    ir = eprj3_parser.parse_project(_write_epro(tmp_path / "proj.epro"))
    assert ir["project"]["name"] == "DemoProj"
    assert ir["project"]["source_kind"] == "epro-archive"
    assert ir["project"]["archive"]["parsed_members"] == [
        "project2.json", "pcb/board.epru"]
    assert ir["components"][0]["designator"] == "R1"
    assert abs(ir["board"]["width_mm"] - 100.0) < 0.01
    assert {n["name"] for n in ir["nets"]} >= {"GND", "SDA"}


def test_epro_zip_traversal_rejected(tmp_path):
    evil = tmp_path / "evil.epru"
    ir = eprj3_parser.parse_project(_write_epro(
        tmp_path / "proj.epro",
        extra_members=[("../evil.epru", "{}"),
                       ("/abs.epru", "{}"),
                       ("a/../../evil2.epru", "{}")]))
    assert not evil.exists()  # 只读不落盘，穿越成员未写出
    assert any("路径穿越" in w["message"] for w in ir["warnings"])
    assert ir["components"]  # 合法成员照常解析


def test_epro_size_limits(tmp_path):
    p = _write_epro(tmp_path / "proj.epro")
    old_total = eprj3_parser.MAX_ZIP_TOTAL_BYTES
    old_members = eprj3_parser.MAX_ZIP_MEMBERS
    try:
        eprj3_parser.MAX_ZIP_TOTAL_BYTES = 10
        ir = eprj3_parser.parse_project(p)
        assert ir["components"] == []
        assert any("上限" in w["message"] for w in ir["warnings"])
        eprj3_parser.MAX_ZIP_TOTAL_BYTES = old_total
        eprj3_parser.MAX_ZIP_MEMBERS = 1
        ir = eprj3_parser.parse_project(p)
        assert any("成员" in w["message"] for w in ir["warnings"])
    finally:
        eprj3_parser.MAX_ZIP_TOTAL_BYTES = old_total
        eprj3_parser.MAX_ZIP_MEMBERS = old_members


def test_eprj2_sqlite_unsupported_grey(tmp_path):
    p = tmp_path / "proj.eprj2"
    p.write_bytes(b"SQLite format 3\x00")
    ir = eprj3_parser.parse_project(p)
    assert ir["components"] == [] and ir["board"]["width_mm"] is None
    assert any("SQLite" in w["message"] for w in ir["warnings"])


# ------------------------------------------------------------------- CLI
def test_cli_epru_and_epro(tmp_path):
    for target in (_write_epru(tmp_path / "board.epru"),
                   _write_epro(tmp_path / "proj.epro")):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(target),
             "--checks", "erc,trace", "--dump-ir"],
            capture_output=True, text=True)
        # 板框绿、元件可识别；层数/下单选项/pins 待确认 -> 灰灯退出码 3
        assert proc.returncode == 3, proc.stdout + proc.stderr
        assert "BoardIR" in proc.stdout
        ir = json.loads(proc.stdout.split("--- BoardIR JSON ---", 1)[1])
        assert ir["board"]["width_mm"] == 100.0
        assert {n["name"] for n in ir["nets"]} >= {"GND", "SDA", "SCL"}


def test_cli_official_drc_nested_json(tmp_path):
    drc = tmp_path / "drc.json"
    drc.write_text(json.dumps(_tree_2cat_4leaf()), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"),
         str(ROOT / "examples" / "normal.json"),
         "--official-drc-json", str(drc), "--json"],
        capture_output=True, text=True)
    assert proc.returncode == 1  # 官方红灯
    assert proc.stdout.count("OFFICIAL-CLEARANCE") >= 2
    assert proc.stdout.count("OFFICIAL-PHYSICAL") >= 2
