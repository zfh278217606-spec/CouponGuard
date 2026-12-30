"""v0.54 dot 02:30 CAM 钻孔/飞针导出语义修复。

证据：dot 2026-12-30 02:30（b52d297，realboard 分支）
handoff-v049-public-cam-drill-20261230.md。历史公开
400x100 样本官方 CAM：PTH 219（201 元件+18 via）、
PTH_Through_Via 18 为其子集、NPTH 6，独立孔 225
不是 243；飞针 402 行=201 脚x2（仅 PIN_NO 不同），
27 空网脚被命名 NET_1..27 且不在声明 NET 中。
"""

import cam_semantics


def _hole(x, y, dia, span=None):
    hole = {"x_mm": x, "y_mm": y, "diameter_mm": dia}
    if span is not None:
        hole["span"] = span
    return hole


def test_drill_via_subset_not_double_counted():
    # 缩小版 dot 计数：PTH 3（2 元件+1 via），via 专项
    # 文件重复那 1 个 via，NPTH 1，独立孔 4 不是 5。
    via = _hole(10.0, 10.0, 0.3048)
    out = cam_semantics.summarize_drill_files([
        {"name": "Drill_PTH_Through.DRL", "kind": "pth",
         "holes": [_hole(0.0, 0.0, 0.8), _hole(5.0, 0.0, 0.8),
                   dict(via)]},
        {"name": "Drill_PTH_Through_Via.DRL", "kind": "pth_via",
         "holes": [dict(via)]},
        {"name": "Drill_NPTH_Through.DRL", "kind": "npth",
         "holes": [_hole(20.0, 0.0, 3.2)]},
    ])
    assert out["total_rows"] == 5
    assert out["unique_holes"] == 4
    assert out["subset_duplicates"] == 1
    assert out["complete"] is True


def test_drill_same_xy_different_diameter_not_merged():
    # 同 XY 不同孔径不能按坐标粗暴去重（dot 警告跨层
    # 同坐标未验证）：两孔都保留并标冲突灰灯。
    out = cam_semantics.summarize_drill_files([
        {"name": "a", "kind": "pth",
         "holes": [_hole(1.0, 1.0, 0.3)]},
        {"name": "b", "kind": "pth",
         "holes": [_hole(1.0, 1.0, 0.6)]},
    ])
    assert out["unique_holes"] == 2
    assert out["conflicts"] == 1
    assert out["complete"] is False


def test_drill_unknown_kind_and_invalid_rows_gray():
    out = cam_semantics.summarize_drill_files([
        {"name": "mystery.DRL", "kind": "unknown",
         "holes": [_hole(0.0, 0.0, 0.3)]},
        {"name": "pth", "kind": "pth",
         "holes": [_hole(0.0, 0.0, -0.3),
                   {"x_mm": "1", "y_mm": 0.0,
                    "diameter_mm": 0.3}]},
    ])
    assert out["unknown_kind_files"] == 1
    assert out["invalid_rows"] == 2
    assert out["unique_holes"] == 0
    assert out["complete"] is False


def test_drill_span_conflict_not_merged():
    # 同位置同孔径但层跨度不同（盲/埋孔对照未实测）：
    # 不合并、标冲突，不猜哪条为准。
    out = cam_semantics.summarize_drill_files([
        {"name": "blind", "kind": "pth_via",
         "holes": [_hole(2.0, 2.0, 0.2, span=[1, 15])]},
        {"name": "buried", "kind": "pth_via",
         "holes": [_hole(2.0, 2.0, 0.2, span=[15, 16])]},
    ])
    assert out["unique_holes"] == 2
    assert out["conflicts"] == 1
    assert out["complete"] is False


def _probe_rows():
    rows = []
    pins = [("U1.1", "GND", 100.0, 200.0),
            ("U1.2", "NET_1", 200.0, 200.0),
            ("U1.3", "NET_2", 300.0, 200.0)]
    no = 1
    for name, net, x, y in pins:
        for _ in range(2):
            rows.append({"pin_name": name, "pin_no": no,
                         "net": net, "x_mil": x, "y_mil": y,
                         "layer": "T"})
            no += 1
    return rows


def test_flying_probe_duplicates_and_nc_alias():
    # 6 行=3 脚；NET_1/NET_2 未声明+原生空网+坐标吻合
    # 判导出器别名，不报网络差异。
    native = {"U1.1": {"net": "GND", "x_mil": 100.0,
                       "y_mil": 200.0},
              "U1.2": {"net": "", "x_mil": 200.0,
                       "y_mil": 200.0},
              "U1.3": {"net": None, "x_mil": 300.0,
                       "y_mil": 200.0}}
    out = cam_semantics.classify_flying_probe(
        _probe_rows(), {"GND", "VCC"}, native)
    assert out["unique_pins"] == 3
    assert out["duplicate_rows"] == 3
    assert out["net_aliases"] == 2
    assert out["net_mismatches"] == []
    assert out["complete"] is True


def test_flying_probe_declared_net_n_is_real_net():
    # 用户真把网络命名为 NET_1（在声明 NET 中）时不能
    # 当空网别名删掉：原生空网即真实差异。
    native = {"U1.1": {"net": "GND", "x_mil": 100.0,
                       "y_mil": 200.0},
              "U1.2": {"net": "", "x_mil": 200.0,
                       "y_mil": 200.0},
              "U1.3": {"net": "", "x_mil": 999.0,
                       "y_mil": 200.0}}
    out = cam_semantics.classify_flying_probe(
        _probe_rows(), {"GND", "NET_1"}, native)
    # U1.2: NET_1 已声明 -> 真实差异；U1.3: 坐标不吻合
    # -> 不认定别名，同样报差异。
    assert out["net_aliases"] == 0
    assert out["net_mismatches"] == ["U1.2", "U1.3"]


def test_flying_probe_conflicting_duplicate_rows_gray():
    rows = _probe_rows()
    rows[1] = dict(rows[1], net="VCC")  # 同脚第二行网络不同
    native = {"U1.1": {"net": "GND", "x_mil": 100.0,
                       "y_mil": 200.0},
              "U1.2": {"net": "", "x_mil": 200.0,
                       "y_mil": 200.0},
              "U1.3": {"net": "", "x_mil": 300.0,
                       "y_mil": 200.0}}
    out = cam_semantics.classify_flying_probe(
        rows, {"GND"}, native)
    assert out["conflicting_rows"] == 1
    assert out["complete"] is False
