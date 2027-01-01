"""Keep standalone plated pads separate from footprint instances and pins."""
from collections import Counter
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser
import via_in_pad


ROUND = dict(groupId=0, locked=False, layerId=12, netName="GND", num="1",
             centerX=-100, centerY=200, padAngle=90, padOffsetX=3, padOffsetY=-2,
             padType="NORMAL", specialPad=[], plated=True, relativeAngle=0,
             defaultPad=dict(padType="RECT", width=90, height=60, radius=30),
             hole=dict(holeType="ROUND", width=40, height=40))
SLOT = dict(ROUND, padAngle=0, padOffsetX=0, padOffsetY=0, num="T2", netName="",
            defaultPad=dict(padType="ELLIPSE", width=100, height=100),
            hole=dict(holeType="SLOT", width=80, height=60))


def row(rid, pad, kind="PAD", ticket=1):
    head = json.dumps(dict(type=kind, id=rid, ticket=ticket))
    return head + "||" + (json.dumps(pad) if pad is not None else "") + "|\n"


def head(uid="A", kind="PCB"):
    return row("head", dict(docType=kind, uuid=uid), "DOCHEAD")


def parse(tmp_path, text, extra=None):
    path = tmp_path / "test.epro2"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("a.epru", text)
        if extra:
            z.writestr(*extra)
    return eprj3_parser.parse_project(path)


def test_simplefoc_board_pads_preserve_gray_and_instance_counts():
    path = next((ROOT / "benchmark/samples").rglob("SimpleFOCShield_v4.epro2"))
    ir = eprj3_parser.parse_project(path)
    pads = {p["id"]: p for p in ir["pads"] if p["layout"] == "epru2-board-pad"}
    assert len(ir["pads"]) == ir["stats"]["native_pads"] == 215
    assert len(ir["pins"]) == 208 and len(ir["vias"]) == 145
    assert Counter(p["hole_type"] for p in pads.values()) == {"ROUND": 5, "SLOT": 2}
    assert ir["stats"]["extraction_by_type"]["PAD"] == dict(extracted=7, total=7, rate=1)
    assert "PAD" not in ir["stats"]["unextracted_records"]
    assert (pads["e4006"]["hole_x_mm"], pads["e4006"]["hole_y_mm"]) == (-8.342732, -13.969873)
    assert pads["ie1089"]["slot_endpoints_mm"] == [[40.130552, 17.061002], [40.135632, 17.061002]]
    assert ir["geometry_complete"] is ir["extraction_completeness"]["geometry"] is False
    assert ir["via_in_pad_candidate"]["status"] == "unknown"
    assert ir["board"]["via_in_pad"] is None
    for layers in (2, 6):
        findings = via_in_pad.check_via_in_pad(ir, layers=layers)
        assert findings and all(f["level"] == "unknown" for f in findings)


def test_board_pad_rotates_hole_only_and_never_guesses_radius(tmp_path):
    ir = parse(tmp_path, head() + row("r", ROUND) + head("F", "FOOTPRINT") + row("r", SLOT))
    pad, = ir["pads"]
    assert (pad["pcb_uuid"], pad["id"], pad["number"]) == ("A", "r", "1")
    assert (pad["x_mm"], pad["y_mm"]) == (-2.54, 5.08)
    assert (pad["hole_x_mm"], pad["hole_y_mm"]) == (-2.4892, 5.1562)
    assert (pad["pad_width_mm"], pad["pad_height_mm"], pad["angle"]) == (2.286, 1.524, 90)
    assert pad["hole_diameter_mm"] == 1.016 and pad["plated"] is True
    assert pad["geometry_unverified"] == ["corner_radius_unverified"]
    assert any(u["field"] == "board_pad_corner_radius" for u in ir["unknowns"])
    assert not {"radius_mm", "pad_radius_mm", "diameter_mm", "pad_diameter_mm"} & pad.keys()
    assert ir["stats"]["extraction_by_type"]["PAD"]["total"] == 1
    assert not ir["pins"] and "component_id" not in pad
    net, = ir["nets"]
    assert (net["name"], net["pad_count"], net["pin_count"]) == ("GND", 1, 0)


def test_board_slot_tool_travel_is_shorter_than_finished_slot(tmp_path):
    ir = parse(tmp_path, head() + row("s", SLOT))
    pad, = ir["pads"]
    assert pad["net"] is None and not ir["nets"] and not ir["pins"]
    assert (pad["slot_length_mm"], pad["slot_width_mm"]) == (2.032, 1.524)
    assert pad["slot_endpoints_mm"] == [[-2.794, 5.08], [-2.286, 5.08]]
    assert "hole_diameter_mm" not in pad and "pad_diameter_mm" not in pad
    assert ir["geometry_complete"] is False


def test_board_pads_invalid_fields_stay_in_denominator(tmp_path):
    bad = [dict(ROUND, **{k: v}) for k in ("centerX", "centerY", "padOffsetX", "padOffsetY",
           "relativeAngle", "padAngle") for v in (True, None, "0", {}, [], 10**400, 1e308)]
    bad += [{k: v for k, v in ROUND.items() if k != field} for field in ROUND]
    bad += [dict(ROUND, **change) for change in (
        dict(layerId=1), dict(groupId=False), dict(locked=0), dict(plated=1), dict(plated=False),
        dict(padType="TEST"), dict(padAngle=0), dict(relativeAngle=10), dict(unit="mm"),
        dict(positionX=900), dict(coordinateUnit="mm"), dict(holeDiameter=55),
        dict(mirror=True), dict(padLen=50),
        dict(specialPad=[{}]), dict(unusedInnerLayers=[15]), dict(parentId="c"), dict(padOffsetX=25),
        dict(hole=None), dict(hole=dict(ROUND["hole"], width=39)),
        dict(hole=dict(ROUND["hole"], width=1e-10, height=1e-10)),
        dict(defaultPad=dict(ROUND["defaultPad"], width=10**400)),
        dict(defaultPad=dict(ROUND["defaultPad"], radius=False)))]
    bad += [dict(SLOT, padAngle=90), dict(SLOT, padOffsetX=1),
            dict(SLOT, defaultPad=dict(SLOT["defaultPad"], width=110))]
    bad += [dict(SLOT, hole=dict(SLOT["hole"], width=w)) for w in (0, 50, 60, 60.000001, 100)]
    rows = "".join(row(str(i), p) for i, p in enumerate(bad))
    ir = parse(tmp_path, head() + rows + row("ok", SLOT))
    assert [p["id"] for p in ir["pads"]] == ["ok"]
    assert ir["stats"]["unextracted_records"]["PAD"] == len(bad)
    assert ir["stats"]["extraction_by_type"]["PAD"]["total"] == len(bad) + 1
    assert ir["geometry_complete"] is False


def test_board_pads_reject_multi_board_and_ambiguous_uuid(tmp_path):
    a, b = head() + row("r", ROUND), head("B") + row("s", SLOT)
    for left, right in ((a, b), (b, a)):
        for ir in (parse(tmp_path, left + right), parse(tmp_path, left, ("b.epru", right))):
            assert not ir.get("pads") and ir["stats"]["unextracted_records"]["PAD"] == 2
    for ir in (parse(tmp_path, a + head("A", "FOOTPRINT")),
               parse(tmp_path, a, ("PCB/b.epcb", '["DOCTYPE","PCB","1.8"]\n'))):
        assert not ir.get("pads") and ir["stats"]["unextracted_records"]["PAD"] == 1


def test_board_pads_cannot_revive_bad_or_deleted_updates(tmp_path):
    rows = head() + row("a", ROUND)
    for tail in (row("a", SLOT, ticket=2), '{"type":"PAD","id":"a","ticket":2}||{"hole":|\n',
                 row("b", SLOT) + row("b", None, ticket=2)):
        ir = parse(tmp_path, rows + tail)
        assert not ir.get("pads") and ir["stats"]["unextracted_records"]["PAD"] == 1
        assert ir["geometry_complete"] is False
    deleted = parse(tmp_path, rows + row("a", None, ticket=2))
    assert not deleted.get("pads") and "PAD" not in deleted["stats"]["extraction_by_type"]
