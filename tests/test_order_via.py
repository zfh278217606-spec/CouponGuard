"""v0.13：下单参数输入 + 盘中孔几何判定。

下单参数：CLI > --order-config TOML > 输入文件，工程铜层计数只提示核对，
缺失灰灯退出码 3 不猜默认值，溯源进报告，层数冲突黄/灰。
盘中孔：pads/vias 圆心距判定完全落入（红）/部分重叠（黄），
填孔未知灰灯，数据不全灰灯，空间网格与暴力两两结果一致。
样本均为合成构造。
"""
import json
import math
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import order_params
import via_in_pad

NORMAL = {"name": "t", "width_mm": 100, "height_mm": 62, "layers": 2,
          "solder_mask": "black", "surface_finish": "OSP",
          "board_thickness_mm": 1.6,
          "components": [{"name": "R1", "package": "0402"}]}


def _cli(*args):
    return subprocess.run([sys.executable, str(ROOT / "couponguard.py"),
                           *args], capture_output=True, text=True)


def _write_json(tmp_path, board, name="board.json"):
    p = tmp_path / name
    p.write_text(json.dumps(board, ensure_ascii=False), encoding="utf-8")
    return str(p)


# ---------------------------------------------------------- 下单参数合并
def test_priority_cli_over_config_over_input():
    board, prov, findings = order_params.resolve_order_params(
        dict(NORMAL),
        cli={"solder_mask": "green"},
        config={"solder_mask": "red", "surface_finish": "ENIG",
                "layers": 4},
        config_path="order.toml")
    assert board["solder_mask"] == "green"
    assert prov["solder_mask"]["source"].startswith("CLI")
    assert board["surface_finish"] == "ENIG"
    assert "order.toml" in prov["surface_finish"]["source"]
    assert board["layers"] == 4
    assert prov["board_thickness_mm"]["source"] == "输入文件"
    assert findings[0]["level"] == "green"
    assert findings[0]["provenance"] is prov


def test_missing_params_grey_no_silent_default():
    board = {k: v for k, v in NORMAL.items()
             if k not in ("solder_mask", "board_thickness_mm")}
    effective, prov, findings = order_params.resolve_order_params(board)
    assert effective["solder_mask"] is None
    assert effective["board_thickness_mm"] is None
    assert prov["solder_mask"]["value"] is None
    assert findings[0]["level"] == "unknown"
    assert "阻焊颜色" in findings[0]["detail"]
    assert "板厚" in findings[0]["detail"]


def test_project_layer_count_without_confirmation_stays_unknown():
    ir = {"board": {"layers_candidate": {"layer_phys_copper_count": 4}}}
    board = {k: v for k, v in NORMAL.items() if k != "layers"}
    effective, prov, findings = order_params.resolve_order_params(
        board, ir=ir)
    assert effective["layers"] is None and prov["layers"]["value"] is None
    assert "LAYER_PHYS" in prov["layers"]["source"] and "未采用" in prov["layers"]["source"]
    assert findings[0]["level"] == "unknown"
    assert "layers" not in board


def test_lower_bound_not_used_as_exact_layers():
    ir = {"board": {"layers_candidate": {
        "epru_copper_layer_codes_used": [1, 2],
        "copper_layer_count_lower_bound": 2}}}
    board = {k: v for k, v in NORMAL.items() if k != "layers"}
    effective, prov, findings = order_params.resolve_order_params(
        board, ir=ir)
    assert effective["layers"] is None  # 下界不冒充确切层数
    assert findings[0]["level"] == "unknown"


def test_layers_conflict_yellow_and_below_lower_bound_grey():
    ir = {"board": {"layers_candidate": {"layer_phys_copper_count": 2,
                                         "copper_layer_count_lower_bound": 2}}}
    _, _, findings = order_params.resolve_order_params(
        dict(NORMAL), cli={"layers": 4}, ir=ir)
    conflict = [f for f in findings
                if f["rule_id"] == "ORDER-LAYERS-CONFLICT"]
    assert conflict and conflict[0]["level"] == "yellow"
    ir2 = {"board": {"layers_candidate": {
        "copper_layer_count_lower_bound": 4}}}
    _, _, findings2 = order_params.resolve_order_params(
        dict(NORMAL), cli={"layers": 2}, ir=ir2)
    conflict2 = [f for f in findings2
                 if f["rule_id"] == "ORDER-LAYERS-CONFLICT"]
    assert conflict2 and conflict2[0]["level"] == "unknown"


def test_order_config_toml_and_errors(tmp_path):
    cfg = tmp_path / "order.toml"
    cfg.write_text('[order]\nsolder_mask = "black"\nlayers = 2\n'
                   'board_thickness = 1.6\n', encoding="utf-8")
    loaded = order_params.load_order_config(cfg)
    assert loaded == {"solder_mask": "black", "layers": 2,
                      "board_thickness_mm": 1.6}
    bad = tmp_path / "bad.toml"
    bad.write_text('solder_mask = "black"\ncolour = "green"\n',
                   encoding="utf-8")
    try:
        order_params.load_order_config(bad)
        raise AssertionError("未知键应报错")
    except order_params.OrderConfigError:
        pass
    try:
        order_params.load_order_config(tmp_path / "nope.toml")
        raise AssertionError("缺文件应报错")
    except order_params.OrderConfigError:
        pass
    try:
        order_params.resolve_order_params(
            dict(NORMAL), cli={"layers": 0})
        raise AssertionError("非法层数应报错")
    except order_params.OrderConfigError:
        pass


def test_cli_missing_order_params_exit3_rest_runs(tmp_path):
    board = {k: v for k, v in NORMAL.items()
             if k not in ("solder_mask", "surface_finish",
                          "board_thickness_mm")}
    proc = _cli(_write_json(tmp_path, board))
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "ORDER-PARAMS" in proc.stdout
    assert "下单参数溯源" in proc.stdout
    assert "BRD-SIZE-100" in proc.stdout  # 其余检查照常


def test_cli_order_params_fill_and_provenance(tmp_path):
    board = {k: v for k, v in NORMAL.items()
             if k not in ("solder_mask", "surface_finish",
                          "board_thickness_mm")}
    proc = _cli(_write_json(tmp_path, board),
                "--solder-mask", "black", "--surface-finish", "OSP",
                "--board-thickness", "1.6")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "CLI --solder-mask" in proc.stdout
    assert "在免费范围内" in proc.stdout


def test_cli_order_config_and_bad_config_exit2(tmp_path):
    board = {k: v for k, v in NORMAL.items()
             if k not in ("solder_mask", "surface_finish",
                          "board_thickness_mm", "layers")}
    cfg = tmp_path / "order.toml"
    cfg.write_text('solder_mask = "black"\nsurface_finish = "OSP"\n'
                   'layers = 2\nboard_thickness_mm = 1.6\n',
                   encoding="utf-8")
    proc = _cli(_write_json(tmp_path, board), "--order-config", str(cfg))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "下单配置" in proc.stdout
    bad = tmp_path / "bad.toml"
    bad.write_text('layers = "two"\n', encoding="utf-8")
    proc2 = _cli(_write_json(tmp_path, board), "--order-config", str(bad))
    assert proc2.returncode == 2
    proc3 = _cli(_write_json(tmp_path, board), "--layers", "0",
                 "--solder-mask", "black", "--surface-finish", "OSP",
                 "--board-thickness", "1.6")
    assert proc3.returncode == 2


# ---------------------------------------------------------- 盘中孔几何
PAD = {"name": "U1.1", "x_mm": 10.0, "y_mm": 10.0, "pad_diameter_mm": 0.6}


def test_via_fully_in_pad_red_and_fill_unknown_grey():
    # v1.02：双面/四层盘中孔为收费服务项 → 红；补 layers 声明
    data = {"pads": [PAD], "layers": 2,
            "vias": [{"name": "V1", "x_mm": 10.05, "y_mm": 10.0,
                      "hole_diameter_mm": 0.2}]}
    out = via_in_pad.check_via_in_pad(data)
    reds = [f for f in out if f["level"] == "red"]
    assert reds and reds[0]["rule_id"] == "PCB-VIA-IN-PAD"
    assert reds[0]["coupon_impact"] == "voucher_void"
    assert reds[0]["via_in_pad_count"] == 1
    assert any(f["rule_id"] == "PCB-VIA-IN-PAD-FILL"
               and f["level"] == "unknown" for f in out)


def test_via_filled_known_no_fill_grey():
    data = {"pads": [PAD], "layers": 2,
            "vias": [{"x_mm": 10.0, "y_mm": 10.0,
                      "hole_diameter_mm": 0.2, "filled": True}]}
    out = via_in_pad.check_via_in_pad(data)
    assert any(f["level"] == "red" for f in out)  # 填孔仍是特殊工艺
    assert not any(f["level"] == "unknown" for f in out)


def test_via_partial_overlap_yellow_and_tangent_green():
    partial = {"pads": [PAD],
               "vias": [{"x_mm": 10.35, "y_mm": 10.0,
                         "hole_diameter_mm": 0.2}]}  # d=0.35, R+r=0.4
    out = via_in_pad.check_via_in_pad(partial)
    assert [f["level"] for f in out] == ["yellow"]
    assert out[0]["rule_id"] == "PCB-VIA-PAD-OVERLAP"
    tangent = {"pads": [PAD],
               "vias": [{"x_mm": 10.4, "y_mm": 10.0,
                         "hole_diameter_mm": 0.2}]}  # d == R+r 相切
    out2 = via_in_pad.check_via_in_pad(tangent)
    assert [f["level"] for f in out2] == ["green"]


def test_via_geometry_incomplete_grey_not_green():
    # 缺半径
    out = via_in_pad.check_via_in_pad(
        {"pads": [{"x_mm": 0, "y_mm": 0}], "vias": []})
    assert [f["level"] for f in out] == ["unknown"]
    # 只有 pads 键
    out = via_in_pad.check_via_in_pad({"pads": [PAD]})
    assert [f["level"] for f in out] == ["unknown"]
    # 提取不完整：即使无重叠也不绿
    out = via_in_pad.check_via_in_pad(
        {"pads": [PAD], "vias": [], "geometry_complete": False})
    assert [f["level"] for f in out] == ["unknown"]
    # 无几何键：不表态
    assert via_in_pad.check_via_in_pad({}) == []
    # 显式空列表 + 完整：绿
    out = via_in_pad.check_via_in_pad({"pads": [], "vias": []})
    assert [f["level"] for f in out] == ["green"]


def test_via_layer_mismatch_skipped_multilayer_pairs():
    pad_top = dict(PAD, layer_code=1)
    via_bottom = {"x_mm": 10.0, "y_mm": 10.0, "hole_diameter_mm": 0.2,
                  "layer_code": 2}
    out = via_in_pad.check_via_in_pad(
        {"pads": [pad_top], "vias": [via_bottom]})
    assert [f["level"] for f in out] == ["green"]
    via_multi = dict(via_bottom, layer_code=11)
    out = via_in_pad.check_via_in_pad(
        {"pads": [pad_top], "vias": [via_multi], "layers": 2})
    assert any(f["level"] == "red" for f in out)


def test_grid_matches_brute_force():
    rng = random.Random(20261229)
    pads = [{"name": f"P{i}", "x_mm": rng.uniform(0, 100),
             "y_mm": rng.uniform(0, 100),
             "pad_diameter_mm": rng.uniform(0.3, 1.2)}
            for i in range(300)]
    vias = [{"name": f"V{i}", "x_mm": rng.uniform(0, 100),
             "y_mm": rng.uniform(0, 100),
             "hole_diameter_mm": rng.uniform(0.15, 0.4), "filled": False}
            for i in range(300)]
    # 人为植入 5 处完全落入，保证非空
    for i in range(5):
        vias[i]["x_mm"], vias[i]["y_mm"] = pads[i]["x_mm"], pads[i]["y_mm"]
    brute_full = brute_partial = 0
    for v in vias:
        for p in pads:
            d = math.hypot(v["x_mm"] - p["x_mm"], v["y_mm"] - p["y_mm"])
            if d + v["hole_diameter_mm"] / 2 <= p["pad_diameter_mm"] / 2 \
                    + via_in_pad.EPS:
                brute_full += 1
            elif d < p["pad_diameter_mm"] / 2 + v["hole_diameter_mm"] / 2 \
                    - via_in_pad.EPS:
                brute_partial += 1
    out = via_in_pad.check_via_in_pad({"pads": pads, "vias": vias})
    full = next(f["via_in_pad_count"] for f in out
                if f.get("via_in_pad_count"))
    assert full == brute_full >= 5
    partial = [f["overlap_count"] for f in out if f.get("overlap_count")]
    assert (partial[0] if partial else 0) == brute_partial


def test_cli_geometry_red_replaces_placeholder_grey(tmp_path):
    board = dict(NORMAL, via_in_pad=None, pads=[PAD],
                 vias=[{"x_mm": 10.0, "y_mm": 10.0,
                        "hole_diameter_mm": 0.2}])
    proc = _cli(_write_json(tmp_path, board))
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "盘中孔（几何判定）" in proc.stdout
    assert "盘中孔状态无法确认" not in proc.stdout
    assert "填孔状态" in proc.stdout


def test_cli_geometry_green_clears_placeholder(tmp_path):
    board = dict(NORMAL, via_in_pad=None, pads=[PAD],
                 vias=[{"x_mm": 50.0, "y_mm": 50.0,
                        "hole_diameter_mm": 0.2}])
    proc = _cli(_write_json(tmp_path, board))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "无盘中孔" in proc.stdout
