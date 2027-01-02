"""v0.74 对抗硬化第五轮（package_pitch/组合券/Unicode）。

只修真实复现（合成探针实证，非真实工程证据）：
1. 焊盘号 01/１/A01 与 1/A1 不判重复，候选/封装
   extracted；位号 Ｕ１/U01 与 U1 双双 extracted
2. 全角封装 ＢＧＡ/ＷＬＣＳＰ/０２０１ 绕过 SMT
   识别全绿；候选 kind 全角判 pin 选错声明字段
3. --mode pcb_only + --coupon smt 时 SMT 检查被跳过，
   0.35mm BGA 仍报 SMT 券绿；直接 API 同样假绿
4. 券种/检查组/模式/工艺全角写法解析不到或误判；
   亚微米间距四舍五入 0.0 仍报 candidate；伪造
   候选 pad_count=1 带 unknown_reasons 被静默放行
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import billing
import couponguard
import coupons
import eprj3_parser
import mcp_server
import package_pitch

_ROOT = Path(__file__).resolve().parent.parent


def _board(comp=None, **kw):
    board = {"name": "合成板", "width_mm": 50, "height_mm": 40,
             "layers": 2, "solder_mask": "green",
             "surface_finish": "OSP", "via_in_pad": False,
             "board_thickness_mm": 1.6,
             "eda_native": True, "quantity": 5, "is_panel": False,
             "components": [comp or {
                 "name": "U1", "package": "QFN",
                 "pin_pitch_mm": 0.5}]}
    board.update(kw)
    return board


def _levels(findings, rule_id):
    return [f["level"] for f in findings
            if f["rule_id"] == rule_id]


def test_pad_number_canonical_duplicates_unknown():
    for first, second in (("01", "1"), ("１", "1"),
                          ("Ａ１", "A1"), ("A01", "a1"),
                          ("+1", "1"), ("1.0", "1"),
                          ("1\u200b", "1"), ("①", "1")):
        cand = package_pitch.estimate_package_pitch(
            [{"num": first, "x": 0, "y": 0},
             {"num": second, "x": 0.5, "y": 0}],
            coordinate_unit="mm", geometry_complete=True)
        assert cand["status"] == "unknown", (first, second)
        assert "duplicate_pad_number" in cand["unknown_reasons"]
        assert cand["min_center_spacing_mm"] is None
    # 同一焊盘别名两写法规范形相同，不误报冲突
    cand = package_pitch.estimate_package_pitch(
        [{"num": "01", "number": "１", "x": 0, "y": 0},
         {"num": "2", "x": 0.5, "y": 0}],
        coordinate_unit="mm", geometry_complete=True)
    assert cand["status"] == "candidate"
    assert cand["min_center_spacing_mm"] == 0.5


def test_footprint_and_designator_canonical_duplicates():
    for nums in (["01", "1"], ["１", "1"], ["Ａ１", "A1"]):
        entry = eprj3_parser._footprint_entry(
            "fp", "doc", "test", [{"name": "QFN"}],
            pad_numbers=nums, require_pads=True)
        assert entry["status"] == "unknown", nums
        assert "duplicate_pad_number" in entry["unknown_reasons"]
    for first, second in (("U1", "Ｕ１"), ("U1", "U01"),
                          ("R1", "Ｒ１"), ("U1", "U1\u200b")):
        comps = [
            {"document": "d", "doc_kind": "pcb",
             "designator": des, "id": str(i),
             "component_unknown_reasons": [],
             "component_fields_status": "extracted"}
            for i, des in enumerate((first, second))]
        stats = eprj3_parser._finalize_component_fields(comps)
        assert stats == {"extracted": 0, "unknown": 2}
        assert all("duplicate_designator" in
                   c["component_unknown_reasons"] for c in comps)


def test_fullwidth_package_smt_not_false_green():
    for pkg in ("ＢＧＡ", "ＢＧＡ－１６", "ＷＬＣＳＰ"):
        findings = couponguard.check(
            _board({"name": "U1", "package": pkg}))
        assert _levels(findings, "SMT-BGA-04") == ["unknown"], pkg
    for pkg in ("０２０１", "Ｃ０２０１"):
        findings = couponguard.check(
            _board({"name": "U1", "package": pkg}))
        assert _levels(findings, "SMT-PKG-MICRO") == ["red"], pkg
    # billing 兜底同口径：全角微型红、BGA 无球距灰
    bill = billing.assess_smt(
        _board({"name": "U1", "package": "０２０１"}))
    assert bill["admission"] == "standard"
    bill = billing.assess_smt(
        _board({"name": "U1", "package": "ＢＧＡ"}))
    assert bill["admission"] == "unknown"


def test_fullwidth_candidate_kind_and_unit():
    cand = package_pitch.estimate_package_pitch(
        [{"num": "1", "x": 0, "y": 0},
         {"num": "2", "x": 0.35, "y": 0}],
        coordinate_unit="ｍｍ", geometry_complete=True,
        package="ＢＧＡ")
    assert cand["status"] == "candidate"
    assert cand["kind"] == "ball_pitch_candidate"
    assert cand["coordinate_unit"] == "mm"
    for unit, spacing in (("ＭＩＬ", 0.0127), ("㎜", 0.5),
                          ("㏕", 0.0127)):
        cand = package_pitch.estimate_package_pitch(
            [{"num": "1", "x": 0, "y": 0},
             {"num": "2", "x": 0.5, "y": 0}],
            coordinate_unit=unit, geometry_complete=True)
        assert cand["status"] == "candidate", unit
        assert cand["min_center_spacing_mm"] == spacing
    # 声明比对选 bga 字段：候选 0.35 vs 声明球距 0.5 黄
    findings = couponguard.check(_board({
        "name": "U1", "package": "ＢＧＡ",
        "bga_pitch_mm": 0.5, "pin_pitch_mm": 0.35,
        "package_pitch_candidate": cand}))
    assert _levels(findings, "SMT-PITCH-CANDIDATE") == ["yellow"]


def test_tiny_spacing_and_forged_candidate_unknown():
    cand = package_pitch.estimate_package_pitch(
        [{"num": "1", "x": 0, "y": 0},
         {"num": "2", "x": 1e-9, "y": 0}],
        coordinate_unit="mm", geometry_complete=True,
        declared_pitch_mm=0.4)
    assert cand["status"] == "unknown"
    assert cand["min_center_spacing_mm"] is None
    assert "spacing_out_of_range" in cand["unknown_reasons"]
    good = package_pitch.estimate_package_pitch(
        [{"num": "1", "x": 0, "y": 0},
         {"num": "2", "x": 0.5, "y": 0}],
        coordinate_unit="mm", geometry_complete=True,
        package="QFN")
    for forged in ({**good, "pad_count": 1},
                   {**good, "pad_count": True},
                   {**good, "nearest_pair": ["01", "1"]},
                   {**good, "nearest_pair": None},
                   {**good, "unknown_reasons": ["x"]},
                   {**good, "layout_unverified": False},
                   {**good, "kind": "pitch"}):
        finding = package_pitch.candidate_finding(
            forged, 0.5, "U1")
        assert finding["level"] == "unknown", forged


def test_smt_coupon_self_scan_no_findings():
    bad = _board({"name": "U1", "package": "ＢＧＡ",
                  "bga_pitch_mm": 0.35})
    for findings in (None, []):
        finding = coupons.match_coupon(
            bad, "smt", findings=findings)
        assert finding["level"] == finding["coupon_impact"] == "unknown"
        assert "SMT-BGA-04" in finding["detail"]
    for comp in ({"name": "U1"},
                 {"name": "U1", "package": "ＢＧＡ"},
                 {"name": "U1", "bga_pitch_mm": "bad"}):
        finding = coupons.match_coupon(
            _board(comp), "smt", findings=[])
        assert finding["level"] == "unknown", comp
    finding = coupons.match_coupon(_board(), "smt", findings=[])
    assert finding["level"] == "unknown"  # 盲盒实际券面仍无证


def test_pcb_only_plus_smt_coupon_cli_mcp(tmp_path):
    board = _board({"name": "U1", "package": "BGA",
                    "bga_pitch_mm": 0.35},
                   board_thickness_mm=1.6)
    path = tmp_path / "board.json"
    path.write_text(json.dumps(board), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "couponguard.py", str(path),
         "--mode", "pcb_only", "--coupon", "smt",
         "--checks", "erc,pour", "--json"],
        cwd=_ROOT, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    payload = json.loads(proc.stdout[proc.stdout.rfind("\n{") + 1:])
    assert _levels(payload["findings"], "COUPON-SMT") == ["unknown"]
    assert _levels(payload["findings"], "SMT-BGA-04") == ["red"]
    req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
           "params": {"name": "check_board", "arguments": {
               "board": board, "mode": "ｐｃｂ＿ｏｎｌｙ",
               "coupon": "ＳＭＴ", "checks": ["ｅｒｃ", "ＥＲＣ"]}}}
    resp = mcp_server.handle_request(req)
    assert not resp["result"].get("isError"), resp
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert _levels(payload["findings"], "COUPON-SMT") == ["unknown"]
    assert _levels(payload["findings"], "SMT-BGA-04") == ["red"]
    # 重复全角检查组归一去重，ERC 不整组重复
    erc_ids = [f["rule_id"] for f in payload["findings"]
               if f["rule_id"].startswith("ERC-")]
    assert len(erc_ids) == len(set(erc_ids))


def test_fullwidth_coupon_checks_finish_mask(tmp_path):
    assert coupons.resolve_coupon_type("ＯＳＰ") == "osp"
    assert coupons.resolve_coupon_type("捷配２４０") == "jiepei240"
    assert coupons.resolve_coupon_type("osp\u200b") == "osp"
    findings = couponguard.check(_board(
        surface_finish="ＥＮＩＧ", solder_mask="ｂｌａｃｋ",
        layers=4))
    assert _levels(findings, "PCB-ENIG-FEE") == ["yellow"]
    # v0.96 官网核对：单/四/六层仅支持绿油，4 层黑色为废券级红
    assert _levels(findings, "PCB-BLK-2L") == ["red"]
    finding = coupons.match_coupon(
        _board(surface_finish="ＥＮＩＧ", enig_area_ratio=10), "enig")
    assert finding["level"] == "green"  # v1.12：沉金券政策适用；费用待核另列
    assert "不适用" not in finding["detail"]
    board = _board(board_thickness_mm=1.6)
    path = tmp_path / "board.json"
    path.write_text(json.dumps(board), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "couponguard.py", str(path),
         "--coupon", "ＯＳＰ", "--checks", "ｅｒｃ，ｐｏｕｒ",
         "--mode", "ｐｃｂ＿ｏｎｌｙ"],
        cwd=_ROOT, capture_output=True, text=True, timeout=60)
    assert proc.returncode in (0, 3), proc.stdout + proc.stderr
    assert "COUPON-OSP" in proc.stdout
    assert "ERC-" in proc.stdout and "ERC-POUR" in proc.stdout


def test_filter_for_coupon_canonical():
    findings = [{"level": "red", "rule_id": "SMT-BGA-04"},
                {"level": "red", "rule_id": "BRD-SIZE-100"},
                {"level": "unknown", "rule_id": "ERC-PIN-001"}]
    for coupon_type in ("jiepei240", "JIEPEI240",
                        " jiepei２４０ "):
        kept = couponguard.filter_for_coupon(
            findings, coupon_type)
        assert [f["rule_id"] for f in kept] == ["ERC-PIN-001"]


def test_mcp_fullwidth_order_params():
    req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
           "params": {"name": "check_board", "arguments": {
               "board": _board(), "solder_mask": "ｂｌａｃｋ",
               "surface_finish": "ＥＮＩＧ", "layers": 4,
               "board_thickness_mm": 1.6}}}
    resp = mcp_server.handle_request(req)
    assert not resp["result"].get("isError"), resp
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert _levels(payload["findings"], "PCB-BLK-2L") == ["red"]
    assert _levels(payload["findings"], "PCB-ENIG-FEE") == ["yellow"]
