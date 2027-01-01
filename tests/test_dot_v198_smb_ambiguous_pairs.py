"""v1.98（dot 00:32 剩余）：SMB 冲突别名候选 ID 歧义剔除；同物理 pair 来源/唯一计数。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import dfm  # noqa: E402
import via_in_pad  # noqa: E402

T = {"DFM-SMB-01": {"threshold_mm": 0.10, "verified": True,
                    "source": "synthetic anonymous only"}}


def _rows(ir):
    return [r for r in dfm.check_dfm(ir, T) if r["rule_id"] == "DFM-SMB-01"]


def _op(id_, x=0.0, side="top", **extra):
    data = {"id": id_, "side": side, "x_mm": x, "y_mm": 0.0,
            "radius_mm": 0.3, "expansion_mm": 0.05}
    data.update(extra)
    return data


def test_conflicting_id_name_candidate_ambiguous_not_reliable_red():
    bad = {"id": "A", "name": "X", "side": "top", "x_mm": 0.0,
           "y_mm": 0.0, "radius_mm": 0.3, "expansion_mm": 0.05}
    rows = _rows({"mask_openings": [bad, _op("A", 0.0), _op("B", 0.75)]})
    assert rows and all(r["level"] == "unknown" for r in rows)
    assert not any(r["level"] == "red" for r in rows)

    # 独立 A/B 红 + 无关矛盾 C/X 只加灰，不吞独立红。
    cx = {"id": "C", "name": "X", "side": "top", "x_mm": 0.0,
          "y_mm": 5.0, "radius_mm": 0.3, "expansion_mm": 0.05}
    rows = _rows({"mask_openings": [_op("A", 0.0), _op("B", 0.75), cx]})
    levels = [r["level"] for r in rows]
    assert "red" in levels and "unknown" in levels


def test_identical_alias_physical_pair_count_distinguishes_source_records():
    ops = [_op("A", 0.0), _op("B", 0.75)]
    rows = _rows({"mask_openings": ops, "solder_mask_openings": ops})
    red = [r for r in rows if r["level"] == "red"]
    assert len(red) == 1
    assert "唯一物理配对" in red[0]["detail"]
    assert "来源记录对 2" in red[0]["detail"]
    assert "共 2 对同面配对" not in red[0]["detail"]


def test_vip_mixed_lookup_malformed_keeps_independent_red():
    via_ok = {"x_mm": 0, "y_mm": 0, "hole_diameter_mm": 0.2,
              "layer_code": 1,
              "via_span": {"declared": "through", "via_kind": "through",
                           "span_unknown": False}}
    via_bad = {"x_mm": 10, "y_mm": 0, "hole_diameter_mm": 0.2,
               "layer_code": 1,
               "via_span": {"declared": "through", "via_kind": "through",
                            "span_unknown": False,
                            "lookup_failed": "true"}}
    pad = {"x_mm": 0, "y_mm": 0, "radius_mm": 1.0, "layer_code": 1,
           "hole_type": "ROUND", "hole_present": False,
           "no_hole_sentinel": True, "geometry_valid": True,
           "hole_classification_unknown": False}
    pad2 = dict(pad, x_mm=10.0)
    rows = via_in_pad.check_via_in_pad(dict(
        pads=[pad, pad2], vias=[via_ok, via_bad],
        geometry_complete=True, layers=4))
    assert any(f["level"] == "red" for f in rows)
    assert any(f["level"] == "unknown" for f in rows)
