"""v1.30（dot 17:04 v1.26/v1.27 复验残余）。

1) 板厚别名「显式 null + 有效数值」并存（如 board_thickness_mm=null
   与 thickness_mm=1.6）旧版忽略 null 取数值判绿，语义不明假绿；
   现按别名语义冲突灰 ORDER-PARAMS、不采用并清残留键，券亦灰；
   两处都 null 仍按缺失灰；仅一个有效别名照常绿。
2) ENIG 沉金面积 >20% + 畸形板厚（如 "banana"）：旧版板厚无法识别
   灰先返回，券灰而总体红；现已知超面积硬拒红先于板厚/缺声明灰
   （10% + 畸形板厚仍灰）。
3) 外部宽高声明覆盖输入文件旧值且不一致（如原板宽 150 被声明 29
   覆盖）：旧版仅来源字符串标注、无黄灯；现新增 ORDER-GEOMETRY-
   CONFLICT 黄灯证据冲突（CLI/MCP 均输出），溯源仍保留旧值说明；
   声明与输入一致或输入无宽高不误报。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import coupons  # noqa: E402
import mcp_server  # noqa: E402
import order_params  # noqa: E402

BASE = {"width_mm": 60, "height_mm": 40, "layers": 2,
        "solder_mask": "green", "surface_finish": "OSP",
        "board_thickness_mm": 1.6, "quantity": 5, "is_panel": False,
        "eda_native": True, "components": [{"package": "0402"}]}


def _cli(path, *extra):
    return subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(path), *extra],
        capture_output=True, text=True, encoding="utf-8", timeout=90)


def _findings(stdout):
    i = stdout.find('{\n  "findings"')
    if i < 0:
        i = stdout.find('{"findings"')
    return json.loads(stdout[i:])["findings"]


def test_null_thickness_alias_ambiguous_grey_not_green():
    for board in (dict(BASE, board_thickness_mm=None, thickness_mm=1.6),
                  dict(BASE, board_thickness_mm=1.6, thickness_mm=None)):
        eff, prov, fs = order_params.resolve_order_params(board)
        op = fs[0]
        assert op["rule_id"] == "ORDER-PARAMS" and op["level"] == "unknown"
        assert "板厚别名语义冲突" in op["detail"]
        assert "null" in op["detail"]
        assert eff["board_thickness_mm"] is None
        assert eff.get("thickness_mm") is None
        assert prov["board_thickness_mm"]["value"] is None
        assert coupons.match_coupon(eff, "osp")["level"] == "unknown"
    # 两处都 null：仍按缺失灰（不误报别名冲突）
    eff, prov, fs = order_params.resolve_order_params(
        dict(BASE, board_thickness_mm=None, thickness_mm=None))
    assert fs[0]["level"] == "unknown" and "缺失" in fs[0]["detail"]
    # 仅一个有效别名：照常绿
    eff2, prov2, fs2 = order_params.resolve_order_params(
        dict(BASE, thickness_mm=1.6))
    assert fs2[0]["level"] == "green"
    assert prov2["board_thickness_mm"]["value"] == 1.6
    # CLI 实测冲突板 exit 3，券不绿
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "b.json"
        p.write_text(json.dumps(dict(BASE, board_thickness_mm=None,
                                     thickness_mm=1.6)), encoding="utf-8")
        r = _cli(p, "--coupon", "osp")
        assert r.returncode == 3, r.stdout[-300:]
        assert "板厚别名语义冲突" in r.stdout
        assert "🟢 [COUPON-OSP]" not in r.stdout


def test_enig_over_area_red_precedes_malformed_thickness():
    enig = {"layers": 2, "solder_mask": "green",
            "surface_finish": "ENIG", "board_thickness_mm": "banana",
            "quantity": 5, "is_panel": False, "eda_native": True,
            "enig_area_ratio": 21}
    f = coupons.match_coupon(enig, "enig")
    assert f["level"] == "red" and "沉金面积 21%" in f["detail"]
    # 越界板厚 -1 + 超面积也红
    f = coupons.match_coupon(dict(enig, board_thickness_mm=-1), "enig")
    assert f["level"] == "red"
    # 合规 10% + 畸形板厚仍按板厚无法识别灰（不被误判红）
    f = coupons.match_coupon(dict(enig, enig_area_ratio=10), "enig")
    assert f["level"] == "unknown" and "板厚声明无法识别" in f["detail"]


def test_width_height_override_conflict_yellow_and_provenance(tmp_path):
    p = tmp_path / "b.json"
    p.write_text(json.dumps(BASE), encoding="utf-8")
    r = _cli(p, "--width-mm", "29", "--height-mm", "45",
             "--coupon", "osp", "--json")
    assert r.returncode == 0, r.stdout[-300:]
    fs = _findings(r.stdout)
    by = {}
    for f in fs:
        by.setdefault(f["rule_id"], []).append(f)
    assert by["ORDER-CLAIMS"][0]["level"] == "green"
    assert "覆盖输入文件旧值 60" in by["ORDER-CLAIMS"][0]["detail"]
    conf = by["ORDER-GEOMETRY-CONFLICT"]
    assert len(conf) == 2 and all(f["level"] == "yellow" for f in conf)
    txt = "；".join(f["detail"] for f in conf)
    assert "板宽（mm）=29mm" in txt and "旧值 60" in txt
    assert "板高（mm）=45mm" in txt and "旧值 40" in txt
    assert "证据冲突" in txt
    # 声明与输入一致：不误报
    r2 = _cli(p, "--width-mm", "60", "--json")
    assert "ORDER-GEOMETRY-CONFLICT" not in r2.stdout
    # 输入无宽高：仅声明来源，不报冲突
    p2 = tmp_path / "b2.json"
    p2.write_text(json.dumps({k: v for k, v in BASE.items()
                              if k not in ("width_mm", "height_mm")}),
                  encoding="utf-8")
    r3 = _cli(p2, "--width-mm", "60", "--height-mm", "40", "--json")
    assert "ORDER-GEOMETRY-CONFLICT" not in r3.stdout
    assert "板宽（mm）=60mm" in r3.stdout
    # MCP 同样输出证据冲突
    res = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {"board": dict(BASE, width_mm=150),
                                  "width_mm": 29}}})["result"]
    assert res["isError"] is False
    assert "ORDER-GEOMETRY-CONFLICT" in res["content"][0]["text"]
    assert "旧值 150" in res["content"][0]["text"]
    # 直接函数断言仅冲突字段产生
    _eff, prov = order_params.resolve_claim_fields(
        dict(BASE, width_mm=150), cli={"width_mm": 29.0})
    cf = order_params.geometry_conflict_findings(prov)
    assert len(cf) == 1 and cf[0]["rule_id"] == "ORDER-GEOMETRY-CONFLICT"
    assert cf[0]["level"] == "yellow"


def test_real_project_wide_declaration_conflict_cli_py():
    # dot 场景：原板宽 150 被外声明 29 覆盖 → 黄灯；同输入无冲突
    b = dict(BASE, width_mm=150)
    _eff, prov = order_params.resolve_claim_fields(b, cli={"width_mm": 29.0})
    assert prov["width_mm"]["conflict"] is True
    assert prov["width_mm"]["superseded"] == 150
    cf = order_params.geometry_conflict_findings(prov)
    assert cf and "150" in cf[0]["detail"] and "29" in cf[0]["detail"]
    # 声明与候选比对仍由既有 BRD-OUTLINE-CANDIDATE 负责（不冒充）
    assert "ORDER-GEOMETRY-CONFLICT" not in json.dumps(
        order_params.geometry_conflict_findings(
            order_params.resolve_claim_fields(
                dict(BASE, width_mm=150),
                cli={"width_mm": 150.0})[1]))
