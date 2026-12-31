"""v1.24：官方 DRC wrapper {ok,value:{board,result}} 解包 + 原厂坐标
单位不冒充 mm（dot 14:46 残余）。

dot 真机：官方 CLI reopen-drc raw wrapper {ok,value:{board,result}}
含 2 个 No Connection；旧版直接喂 wrapper 或只取 value 均报
OFFICIAL-UNKNOWN/exit3，只有显式取 value.result 才回放 2 红；原始位置
(8338.58, 2557.09) 被旧 _coords 把顶层 x/y 当 mm 误标（与 72×92 板
不符）。v1.24：
  - normalize_official_findings 自动解包 ok→value→result（wrapper、
    value、value.result 三者同结果）；ok=false → 灰灯
    OFFICIAL-DRC-WRAPPER-ERROR 不判绿；ok 非布尔 → 灰；
  - 真机形态（wrapper 上下文 / pos{x,y} / errorType 等真机叶子键）
    的原始 x/y 与 pos 不再写成 x_mm/y_mm，detail 标「原始单位未声明，
    未换算，不按毫米处理；禁止猜换算比例」，原值与 coordinate_raw
    保留；只有显式 x_mm/y_mm 或显式 unit=mm 才记 mm；
  - 旧扁平演示形态（无真机叶子键）的 x/y、position:[x,y] 仍按
    v0.8 兼容视为 mm。
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import drc_bridge  # noqa: E402


def _leaf(idx, x=8338.58, y=2557.09):
    return {"errorType": "No Connection", "errorObjType": "Pad",
            "errorInfo": "No Connection", "globalIndex": idx,
            "pos": {"x": x, "y": y}, "x": x, "y": y, "objs": []}


def _result(leaves=2):
    lst = [_leaf(i + 1) for i in range(leaves)]
    return {"passed": False, "details": [
        {"name": "Connectivity", "count": leaves, "list": lst}]}


def test_wrapper_value_result_all_replay_two_red():
    res = _result()
    wrap = {"ok": True, "value": {"board": {"width": 72,
                                            "height": 92},
                                  "result": res}}
    val = {"board": {"width": 72, "height": 92}, "result": res}
    for label, raw in (("wrapper", wrap), ("value", val),
                       ("value.result", res)):
        out = drc_bridge.normalize_official_findings(raw)
        reds = [f for f in out if f["level"] == "red"]
        assert len(reds) == 2, (label, [(f["level"], f["rule_id"])
                                        for f in out])
        assert all(f["rule_id"] == "OFFICIAL-CONNECTION" for f in reds)
        assert not [f for f in out if f["level"] == "unknown"], \
            (label, out)
    # 三种喂法等价
    a = drc_bridge.normalize_official_findings(wrap)
    b = drc_bridge.normalize_official_findings(res)
    assert [f["detail"] for f in a] == [f["detail"] for f in b]


def test_raw_coordinates_not_mislabelled_mm():
    wrap = {"ok": True, "value": {"board": {}, "result": _result(1)}}
    f = drc_bridge.normalize_official_findings(wrap)[0]
    assert "x_mm" not in f and "y_mm" not in f
    assert f["pos"] == {"x": 8338.58, "y": 2557.09}
    assert f["coordinate_raw"] == {"x": 8338.58, "y": 2557.09,
                                   "unit": "unknown"}
    assert "8338.58, 2557.09" in f["detail"]
    assert "原始单位未声明" in f["detail"]
    assert "禁止猜换算比例" in f["detail"]
    assert "(8338.58, 2557.09)mm" not in f["detail"]
    # 显式 x_mm/y_mm，或坐标对象自身单位（pos.unit=mm）/coord_unit=mm
    # → 才记 mm（v1.29：顶层泛化 unit=mm 未绑定坐标对象不再洗裸 x/y）
    explicit = {"passed": False, "details": [
        {"name": "Clearance Error", "count": 2, "list": [
            {"errorType": "Clearance", "pos": {"x": 1.5, "y": 2.5,
                                               "unit": "mm"}},
            {"errorType": "Clearance", "x_mm": 4, "y_mm": 5},
            {"errorType": "Clearance", "x": 6, "y": 7,
             "coord_unit": "mm"}]}]}
    out = drc_bridge.normalize_official_findings(explicit)
    assert (out[0]["x_mm"], out[0]["y_mm"]) == (1.5, 2.5)
    assert (out[1]["x_mm"], out[1]["y_mm"]) == (4, 5)
    assert (out[2]["x_mm"], out[2]["y_mm"]) == (6, 7)
    # 顶层 unit=mm 未绑定坐标对象：不污染裸 xy
    unbound = {"passed": False, "details": [
        {"name": "Clearance Error", "count": 1, "list": [
            {"errorType": "Clearance", "x": 1.5, "y": 2.5,
             "unit": "mm"}]}]}
    fu = drc_bridge.normalize_official_findings(unbound)[0]
    assert "x_mm" not in fu and fu["coordinate_raw"]["unit"] == "unknown"
    # 显式单位冲突（顶层 mm 与 pos.unit mil）不猜、不写 mm
    conflict = {"passed": False, "details": [
        {"name": "Clearance Error", "count": 1, "list": [
            {"errorType": "Clearance",
             "pos": {"x": 10, "y": 20, "unit": "mil"},
             "unit": "mm"}]}]}
    fc = drc_bridge.normalize_official_findings(conflict)[0]
    assert "x_mm" not in fc
    assert fc["coordinate_raw"]["unit"] == "conflict"
    assert "单位声明冲突" in fc["detail"]
    # 显式非 mm 单位：原样保留，不换算
    other = {"passed": False, "details": [
        {"name": "Clearance Error", "count": 1, "list": [
            {"errorType": "Clearance", "x": 100, "y": 200,
             "unit": "mil"}]}]}
    f2 = drc_bridge.normalize_official_findings(other)[0]
    assert "x_mm" not in f2
    assert f2["coordinate_raw"] == {"x": 100, "y": 200,
                                    "unit": "mil"}
    assert "原厂单位 mil" in f2["detail"]


def test_wrapper_ok_false_and_non_bool_grey():
    bad = {"ok": False, "error": "reopen failed", "value": {}}
    out = drc_bridge.normalize_official_findings(bad)
    assert len(out) == 1 and out[0]["level"] == "unknown"
    assert out[0]["rule_id"] == "OFFICIAL-DRC-WRAPPER-ERROR"
    assert "reopen failed" in out[0]["detail"]
    odd = {"ok": "yes", "value": {"board": {}, "result": _result()}}
    out2 = drc_bridge.normalize_official_findings(odd)
    assert len(out2) == 1 and out2[0]["level"] == "unknown"
    # ok=true 且无报错 → 绿灯
    green = {"ok": True, "value": {"board": {},
                                   "result": {"passed": True,
                                              "details": []}}}
    out3 = drc_bridge.normalize_official_findings(green)
    assert len(out3) == 1 and out3[0]["level"] == "green"


def test_legacy_flat_xy_still_mm_compat():
    legacy = {"findings": [{"type": "clearance", "layer": "Top",
                            "x": 1.0, "y": 2.0}]}
    f = drc_bridge.normalize_official_findings(legacy)[0]
    assert f["x_mm"] == 1.0 and f["y_mm"] == 2.0
    pos = {"findings": [{"type": "clearance", "position": [3, 4]}]}
    assert drc_bridge.normalize_official_findings(pos)[0]["x_mm"] == 3.0


def test_cli_raw_wrapper_end_to_end():
    import tempfile
    res = _result()
    wrap = {"ok": True, "value": {"board": {"width": 72, "height": 92},
                                  "result": res}}
    board = {"width_mm": 72, "height_mm": 92, "layers": 2,
             "solder_mask": "green", "surface_finish": "OSP",
             "board_thickness_mm": 1.6, "quantity": 5,
             "is_panel": False, "eda_native": True,
             "components": [{"package": "0402"}]}
    with tempfile.TemporaryDirectory() as td:
        wp = Path(td) / "wrapper.json"
        bp = Path(td) / "b.json"
        wp.write_text(json.dumps(wrap), encoding="utf-8")
        bp.write_text(json.dumps(board), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"), str(bp),
             "--official-drc-json", str(wp)],
            capture_output=True, text=True, encoding="utf-8",
            timeout=90)
        assert proc.returncode == 1, proc.stdout[-400:]
        assert proc.stdout.count("OFFICIAL-CONNECTION") >= 2
        assert "OFFICIAL-UNKNOWN" not in proc.stdout
        assert "8338.58, 2557.09" in proc.stdout
        assert "(8338.58, 2557.09)mm" not in proc.stdout
