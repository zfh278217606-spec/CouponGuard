"""Strict synthetic controls for native SUTURE nominal geometry only.

All inputs authored for this test; no source project identities or artwork.
"""
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser
import via_in_pad


def row(kind, rid, body, ticket=1):
    return json.dumps(dict(type=kind, id=rid, ticket=ticket)) + "||" + (
        json.dumps(body) if body is not None else "") + "|\n"


def head(uid="synthetic-board", kind="PCB"):
    return row("DOCHEAD", "header", dict(docType=kind, uuid=uid))


def net(name="SYNTH_NET"):
    return row("NET", json.dumps(["NET", name]), {})


def parse(tmp_path, rows, extra=None):
    p = tmp_path / "synthetic.epro2"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("synthetic.epru", rows)
        if extra:
            z.writestr(*extra)
    return parser.parse_project(p)


ID = "1234567890abcdef"
ID2 = "fedcba9876543210"
SUTURE = dict(partitionId="", groupId=0, netName="SYNTH_NET", ruleName="",
              centerX=-221.5, centerY=334.25, holeDiameter=10, viaDiameter=20,
              viaType="SUTURE", topSolderExpansion=None,
              bottomSolderExpansion=None, locked=False, unusedInnerLayers=[])


def test_native_suture_nominal_geometry_without_span_or_coupon_authority(tmp_path):
    normal = dict(SUTURE, viaType="NORMAL", centerX=500)
    # Non-VIA tombstones alone do not establish or defeat live VIA identity.
    ir = parse(tmp_path, head() + net() + row("NET", json.dumps(["NET", "gone"]), None)
               + row("VIA", ID, SUTURE) + row("VIA", ID2, normal))
    s, n = ir["vias"]
    assert s["id"] == ID and s["pcb_uuid"] == "synthetic-board"
    assert (s["x_mm"], s["y_mm"]) == (-5.6261, 8.48995)
    assert (s["hole_diameter_mm"], s["pad_diameter_mm"]) == (0.254, 0.508)
    assert (s["hole_diameter_mil"], s["pad_diameter_mil"]) == (10, 20)
    assert s["net"] == "SYNTH_NET" and s["source_unit"] == "mil"
    assert s["via_type"] == "SUTURE"
    assert s["evidence_grade"] == "source_nominal_geometry_only"
    assert s["via_span"]["span_unknown"] is True
    assert s["via_span"]["declared"] == s["via_span"]["via_kind"] == "unknown"
    assert s["layer_code"] is s["layer"] is s["plated"] is None
    assert s["via_span"]["start_layer_code"] is s["via_span"]["end_layer_code"] is None
    assert n["via_span"]["declared"] == "through"
    assert n["via_span"]["span_unknown"] is False
    assert n["layout"] == "epru2-normal-via"
    assert ir["stats"]["extraction_by_type"]["VIA"] == dict(extracted=2, total=2, rate=1.0)
    assert ir["geometry_complete"] is ir["extraction_completeness"]["geometry"] is False
    assert ir["board"]["layers"] is ir["board"]["via_in_pad"] is None
    assert ir["via_in_pad_candidate"]["status"] == "unknown"
    assert not ir["via_in_pad_candidate"]["feeds_coupon"]
    assert "via_span_unknown" in via_in_pad.candidate_from_geometry({
        "coordinate_unit": "mm", "geometry_complete": True, "vias": [s],
        "pads": [{"x_mm": s["x_mm"], "y_mm": s["y_mm"], "pad_width_mm": 1,
                  "pad_height_mm": 1, "shape": "RECT", "angle": 0,
                  "layer_code": 1, "net": "SYNTH_NET"}]})["unknown_reasons"]
    assert any(u["field"] == "native_suture_via_span" for u in ir["unknowns"])


SUTURE_BAD_CHANGES = [
    {"viaType": "suture"}, {"viaType": "SUTURE "}, {"viaType": 1}, {"viaType": 2},
    {"viaType": ["SUTURE"]}, {"viaType": "BLIND"},
    {"holeDiameter": 0}, {"holeDiameter": -1}, {"holeDiameter": 20},
    {"holeDiameter": True}, {"holeDiameter": "10"}, {"holeDiameter": 10**400},
    {"viaDiameter": 5}, {"viaDiameter": 1e308}, {"viaDiameter": 1e-10},
    {"centerX": False}, {"centerY": "-10"}, {"centerY": None},
    {"centerX": 1e308}, {"centerX": {}}, {"centerY": []},
    {"unit": "mm"}, {"layerId": 1}, {"startLayerId": 1}, {"endLayer": 2},
    {"hole_diameter_mm": 0.5}, {"plated": True}, {"diameter": 10},
    {"unusedInnerLayers": [15]}, {"unusedInnerLayers": None},
    {"ruleName": "through"}, {"ruleName": "blind"}, {"ruleName": None},
    {"topSolderExpansion": 1}, {"bottomSolderExpansion": False},
    {"netName": "missing"}, {"netName": " SYNTH_NET"}, {"netName": None},
    {"groupId": False}, {"groupId": "0"}, {"partitionId": None},
    {"locked": 0}, {"locked": True}, {"partitionId": "other-region"},
]


def test_unsupported_or_conflicting_suture_stays_unknown(tmp_path):
    for change in SUTURE_BAD_CHANGES:
        ir = parse(tmp_path, head() + net() + row("VIA", ID, dict(SUTURE, **change)))
        assert not ir.get("vias")
        assert ir["stats"]["unextracted_records"]["VIA"] == 1
        assert ir["geometry_complete"] is False


def test_missing_suture_field_is_not_guessed(tmp_path):
    for field in list(SUTURE):
        ir = parse(tmp_path, head() + net() + row("VIA", ID, {k:v for k,v in SUTURE.items() if k != field}))
        assert not ir.get("vias")
        assert ir["stats"]["unextracted_records"]["VIA"] == 1


def test_suture_duplicate_identity_and_center_controls(tmp_path):
    original = head() + net() + row("VIA", ID, SUTURE)
    for extra in (
        row("VIA", ID, dict(SUTURE, centerX=91)),
        row("VIA", ID, dict(SUTURE, centerX=91), ticket=2),
        row("VIA", ID2, SUTURE),
        row("VIA", ID2, dict(SUTURE, centerX=SUTURE["centerX"]+1e-7)),
        row("NET", '["NET","SYNTH_NET"]', {}),
        '{"type":"VIA","id":"fedcba9876543210","ticket":2}||{"centerX":|\n',
    ):
        assert not parse(tmp_path, original + extra).get("vias")
    # If duplicate center is a supported NORMAL, do not change preexisting
    # NORMAL results; only new ambiguous SUTURE is withheld.
    ir = parse(tmp_path, original + row("VIA", ID2, dict(SUTURE, viaType="NORMAL")))
    assert [(v["id"],v["layout"]) for v in ir["vias"]] == [(ID2,"epru2-normal-via")]
    assert ir["stats"]["unextracted_records"]["VIA"] == 1
    assert not parse(tmp_path, original + row("VIA", ID, None, ticket=2)).get("vias")
    assert not parse(tmp_path, original + row("VIA", ID2, None)).get("vias")
    assert not parse(tmp_path, head() + row("VIA", ID, SUTURE)).get("vias")
    assert not parse(tmp_path, head() + net() + row("VIA", "bad-id", SUTURE)).get("vias")


def test_suture_board_scope_controls(tmp_path):
    a = head() + net() + row("VIA", ID, SUTURE)
    b = head("other") + net() + row("VIA", ID2, SUTURE)
    for x,y in ((a,b),(b,a)):
        assert not parse(tmp_path, x+y).get("vias")
        assert not parse(tmp_path, x, ("other.epru",y)).get("vias")
    assert not parse(tmp_path, head(kind="FOOTPRINT") + net() + row("VIA", ID, SUTURE)).get("vias")
    assert not parse(tmp_path, a, ("PCB/b.epcb", '["DOCTYPE","PCB","1.8"]\n')).get("vias")
    # A distinct footprint's identically named local via must not interfere
    # with the single board's identity.
    ir = parse(tmp_path, a + head("footprint", "FOOTPRINT") + net() + row("VIA", ID, SUTURE))
    assert [(v["id"],v["pcb_uuid"]) for v in ir["vias"]] == [(ID,"synthetic-board")]


def test_source_only_suture_is_not_vip_even_with_verified_threshold(tmp_path):
    import dfm
    parsed = parse(tmp_path, head() + net() + row("VIA", ID, SUTURE))
    s, = parsed["vias"]
    # A synthetic verified numeric threshold does not establish identity
    # or origin; it is not a supplier price or accepted manufacturing rule.
    threshold = {"DFM-VIP-01": {"threshold_mm": 0.3, "verified": True}}
    ir = {"width_mm": 80, "height_mm": 80, "vias": [s], "geometry_complete": False}
    results = dfm._check_vip(ir, threshold)
    assert len(results) == 1
    assert results[0]["level"] == "unknown" and results[0].get("measured_mm") is None
    # Separate explicit VIP measurements must not be swallowed by the
    # candidate, including a verified red and an otherwise green receipt.
    for x,expected in ((0.2,"red"),(20,"green")):
        known = dict(id="explicit-VIP",x_mm=x,y_mm=20,hole_diameter_mm=0.2,in_pad=True)
        baseline = dfm._check_vip(dict(ir,vias=[known]),threshold)
        assert baseline[0]["level"] == expected
        combined = dfm._check_vip(dict(ir,vias=[known,s]),threshold)
        reverse = dfm._check_vip(dict(ir,vias=[s,known]),threshold)
        assert combined == reverse and combined[0] == baseline[0]
        if expected == "green":
            assert len(combined) == 2 and combined[1]["level"] == "unknown"
        else:
            assert len(combined) == 1
    not_vip = dict(id="explicit-non-VIP",x_mm=20,y_mm=20,hole_diameter_mm=0.2,in_pad=False)
    result = dfm._check_vip(dict(ir,vias=[not_vip,s]),threshold)
    assert len(result) == 1 and result[0]["level"] == "unknown"
