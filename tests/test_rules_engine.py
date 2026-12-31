import pathlib, subprocess, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from couponguard import check, load_rules

ROOT = pathlib.Path(__file__).parent.parent
DEFAULT_RULES = (ROOT / "rules.toml").read_text(encoding="utf-8")

NORMAL = {"name": "正常板", "width_mm": 100, "height_mm": 62, "layers": 2,
          "solder_mask": "black", "surface_finish": "OSP",
          "components": [{"name": "U1", "package": "QFN", "pin_pitch_mm": 0.5}]}


def _write_rules(text):
    f = tempfile.NamedTemporaryFile(
        "w", suffix=".toml", encoding="utf-8", delete=False)
    f.write(text)
    f.close()
    return f.name


def _levels(results, rule_id):
    return [r["level"] for r in results if r["rule_id"] == rule_id]


def test_default_rules_load():
    ruleset = load_rules()
    assert ruleset["error"] is None
    assert ruleset["conflicts"] == {}
    for rule_id in ("BRD-SIZE-100", "PCB-BLK-2L", "PCB-ENIG-FEE",
                    "PCB-VIA-IN-PAD", "SMT-BGA-04", "SMT-PIN-04",
                    "SMT-PKG-MICRO"):
        rule = ruleset["rules"][rule_id]
        assert rule["source"]
        # v0.95/v0.96 官网核对后新增/改写的规则生效日为 2026-12-31
        assert rule["effective_from"] in ("2026-12-29", "2026-12-31")
        assert rule["voucher_impact"] in (
            "voucher_void", "surcharge", "unknown", "none")


def test_threshold_change_takes_effect():
    # 板框上限 100 -> 50 后，原本全绿的 100x62 板应变红
    path = _write_rules(DEFAULT_RULES.replace("threshold = 100.0",
                                              "threshold = 50.0"))
    assert _levels(check(NORMAL), "BRD-SIZE-100") == ["green"]
    results = check(NORMAL, rules=path)
    assert _levels(results, "BRD-SIZE-100") == ["red"]
    assert [r["coupon_impact"] for r in results
            if r["rule_id"] == "BRD-SIZE-100"] == ["voucher_void"]


def test_broken_rules_degrade_to_grey():
    path = _write_rules("这不是合法 TOML [[[\n")
    results = check(NORMAL, rules=path)
    assert len(results) == 1
    assert results[0]["level"] == "unknown"
    assert results[0]["rule_id"] == "RULES-LOAD-ERR"
    assert "green" not in [r["level"] for r in results]  # 绝不假绿


def test_missing_rules_file_degrades_to_grey():
    results = check(NORMAL, rules=str(ROOT / "no-such-rules.toml"))
    assert [r["level"] for r in results] == ["unknown"]
    assert results[0]["rule_id"] == "RULES-LOAD-ERR"


def test_incomplete_rules_degrade_to_grey():
    # 只剩一条规则、缺必需规则时拒绝给结论
    path = _write_rules('[meta]\nversion = "x"\n')
    assert check(NORMAL, rules=path)[0]["level"] == "unknown"


def test_cli_broken_rules_exit_2_and_grey():
    path = _write_rules("broken = [")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"),
         str(ROOT / "examples" / "normal.json"), "--rules", path],
        capture_output=True, text=True)
    assert proc.returncode == 2
    assert "RULES-LOAD-ERR" in proc.stdout
    assert "规则文件错误" in proc.stderr
    assert "在免费范围内，可放心下单" not in proc.stdout


def _duplicate_board_rule(threshold, priority, effective_from="2026-12-29",
                          impact="voucher_void"):
    return DEFAULT_RULES + f'''
[[rules]]
rule_id = "BRD-SIZE-100"
title = "板框尺寸"
version = "2"
effective_from = "{effective_from}"
effective_to = ""
source = "测试用冲突条目"
severity = "red"
voucher_impact = "{impact}"
condition = {{ field = "board.max_dimension_mm", operator = ">", threshold = {threshold}, unit = "mm" }}
message_zh = "{{w:g}}x{{h:g}}mm 超过 {{threshold:.0f}}mm 上限"
message_zh_ok = "{{w:g}}x{{h:g}}mm 在免费券范围内"
fix_hint = "缩小板框"
priority = {priority}
applies_to = ["pcb", "smt_econ"]
'''


def test_conflict_priority_wins():
    # 同 rule_id 高 priority 条目（上限 50）胜出，100mm 板变红
    path = _write_rules(_duplicate_board_rule(50.0, priority=200))
    ruleset = load_rules(path)
    assert ruleset["error"] is None and ruleset["conflicts"] == {}
    assert _levels(check(NORMAL, rules=path), "BRD-SIZE-100") == ["red"]


def test_conflict_newer_effective_from_wins():
    # priority 相同、生效日期更新的条目（上限 50）胜出
    path = _write_rules(_duplicate_board_rule(
        50.0, priority=100, effective_from="2027-01-01"))
    assert _levels(check(NORMAL, rules=path), "BRD-SIZE-100") == ["red"]


def test_unresolved_conflict_degrades_to_grey():
    # priority / 生效日期 / 券影响全相同但阈值不同：未决冲突降灰灯
    path = _write_rules(_duplicate_board_rule(50.0, priority=100))
    ruleset = load_rules(path)
    assert "BRD-SIZE-100" in ruleset["conflicts"]
    results = check(NORMAL, rules=path)
    assert _levels(results, "BRD-SIZE-100") == ["unknown"]
    # 其他规则不受影响，仍正常判定
    assert _levels(results, "PCB-ENIG-FEE") == ["green"]


def test_pitch_boundary_0_4():
    def board_with(comp):
        return dict(NORMAL, components=[comp])
    # BGA 球距 0.4mm：经济型不支持（官网核对 <0.5mm 不支持），红灯
    r = check(board_with({"name": "U1", "package": "BGA", "bga_pitch_mm": 0.4}))
    assert _levels(r, "SMT-BGA-04") == ["red"]
    # 恰 0.5mm 支持（官网下限 0.5mm）；0.49mm 报红
    r = check(board_with({"name": "U1", "package": "BGA", "bga_pitch_mm": 0.5}))
    assert _levels(r, "SMT-BGA-04") == []
    r = check(board_with({"name": "U1", "package": "BGA", "bga_pitch_mm": 0.49}))
    assert _levels(r, "SMT-BGA-04") == ["red"]
    # 引脚间距恰好 0.4mm：支持，不报红；0.399mm 报红
    r = check(board_with({"name": "U1", "package": "QFN", "pin_pitch_mm": 0.4}))
    assert _levels(r, "SMT-PIN-04") == []
    r = check(board_with({"name": "U1", "package": "QFN", "pin_pitch_mm": 0.399}))
    assert _levels(r, "SMT-PIN-04") == ["red"]
    # 浮点表示误差（0.5 - 5e-10）仍按 0.5 判定，不误判
    r = check(board_with({"name": "U1", "package": "BGA",
                          "bga_pitch_mm": 0.5 - 5e-10}))
    assert _levels(r, "SMT-BGA-04") == []
    r = check(board_with({"name": "U1", "package": "BGA",
                          "bga_pitch_mm": 0.5 + 5e-10}))
    assert _levels(r, "SMT-BGA-04") == []
    r = check(board_with({"name": "U1", "package": "QFN",
                          "pin_pitch_mm": 0.4 - 5e-10}))
    assert _levels(r, "SMT-PIN-04") == []


def test_board_size_boundary_100():
    assert _levels(check(dict(NORMAL, width_mm=100)), "BRD-SIZE-100") == ["green"]
    assert _levels(check(dict(NORMAL, width_mm=100.1)), "BRD-SIZE-100") == ["red"]
