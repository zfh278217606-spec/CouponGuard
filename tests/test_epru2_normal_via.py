"""Single-board TPcbVia extraction must not imply complete geometry."""
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser
import via_in_pad


def _row(kind, rid, body, ticket=1):
    head = json.dumps(dict(type=kind, id=rid, ticket=ticket))
    return head + "||" + (json.dumps(body) if body is not None else "") + "|\n"


def _head(uid="A", kind="PCB"):
    return _row("DOCHEAD", "head", dict(docType=kind, uuid=uid))


VIA = dict(groupId=0, locked=False, netName="GND", ruleName="", centerX=-440,
           centerY=-390, holeDiameter=12, viaDiameter=22, viaType="NORMAL",
           topSolderExpansion=None, bottomSolderExpansion=None, unusedInnerLayers=[])


def _parse(tmp_path, rows, extra=None):
    path = tmp_path / "test.epro2"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("a.epru", rows)
        if extra:
            z.writestr(*extra)
    return eprj3_parser.parse_project(path)


def test_native_via_real_simplefoc():
    path = next((ROOT / "benchmark/samples").rglob("SimpleFOCShield_v4.epro2"))
    ir = eprj3_parser.parse_project(path)
    assert ir["stats"]["vias"] == len(ir["vias"]) == 145
    assert ir["stats"]["extraction_by_type"]["VIA"] == dict(
        extracted=145, total=145, rate=1.0)
    assert "VIA" not in ir["stats"]["unextracted_records"]
    assert ir["stats"]["extraction_extracted_records"] == 1175
    assert ir["stats"]["extraction_total_records"] == 1716
    assert ir["geometry_complete"] is ir["extraction_completeness"]["geometry"] is False
    assert ir["via_in_pad_candidate"]["status"] == "unknown"
    for layers in (2, 6):
        findings = via_in_pad.check_via_in_pad(ir, layers=layers)
        assert findings and all(f["level"] == "unknown" for f in findings)


def test_native_via_scope_units_and_ticket(tmp_path):
    rows = (_head() + _row("VIA", "v", VIA, 2)
            + _row("VIA", "v", dict(VIA, centerX=99))
            + _row("VIA", "gone", VIA) + _row("VIA", "gone", None, 2)
            + _head("F", "FOOTPRINT") + _row("VIA", "v", VIA))
    ir = _parse(tmp_path, rows)
    v, = ir["vias"]
    assert (v["pcb_uuid"], v["id"], v["net"]) == ("A", "v", "GND")
    assert (v["x_mm"], v["y_mm"]) == (-11.176, -9.906)
    assert (v["hole_diameter_mm"], v["pad_diameter_mm"]) == (0.3048, 0.5588)
    assert v["via_span"]["declared"] == "through"
    assert ir["stats"]["extraction_by_type"]["VIA"]["total"] == 1
    assert ir["board"]["layers"] is ir["board"]["via_in_pad"] is None


def test_native_via_bad_or_unsupported_stays_in_denominator(tmp_path):
    bad = [dict(VIA, **{k: value}) for k in
           ("centerX", "centerY", "holeDiameter", "viaDiameter")
           for value in (None, "12", False, [], {}, 10**400, 1e308)]
    bad += [dict(VIA, **change) for change in (
        dict(holeDiameter=-1), dict(holeDiameter=0), dict(holeDiameter=22),
        dict(viaDiameter=9), dict(viaType="BLIND"), dict(viaType="SUTURE"),
        dict(ruleName="inner"), dict(unusedInnerLayers=[15]), dict(layerId=1),
        dict(unit="mm"), dict(locked=0), dict(netName=None), dict(groupId=False))]
    bad += [{k: v for k, v in VIA.items() if k != field}
            for field in VIA if field != "unusedInnerLayers"]
    rows = _head() + "".join(_row("VIA", str(i), v) for i, v in enumerate(bad))
    ir = _parse(tmp_path, rows)
    assert "vias" not in ir and ir["stats"]["unextracted_records"]["VIA"] == len(bad)
    ir = _parse(tmp_path, rows + _row("VIA", "ok", VIA))
    assert [v["id"] for v in ir["vias"]] == ["ok"]
    assert ir["stats"]["extraction_by_type"]["VIA"]["total"] == len(bad) + 1
    assert ir["geometry_complete"] is False


def test_native_via_no_implicit_pcb_selection(tmp_path):
    a, b = (_head(uid) + _row("VIA", "v", VIA) for uid in ("A", "B"))
    for left, right in ((a, b), (b, a)):
        for ir in (_parse(tmp_path, left + right),
                   _parse(tmp_path, left, ("b.epru", right))):
            assert "vias" not in ir
            assert ir["stats"]["unextracted_records"]["VIA"] == 2
    mixed = _parse(tmp_path, a, ("PCB/b.epcb", '["DOCTYPE","PCB","1.8"]\n'))
    assert not mixed.get("vias")
    assert mixed["stats"]["unextracted_records"]["VIA"] == 1


def test_native_via_bad_update_cannot_revive_old_position(tmp_path):
    rows = _head() + _row("VIA", "v", VIA)
    for tail in ('{"type":"VIA","id":"v","ticket":2}||{"centerX":|\n',
                 _row("VIA", "v", dict(VIA, centerY=False), 2)):
        ir = _parse(tmp_path, rows + tail)
        assert "vias" not in ir and ir["geometry_complete"] is False
        assert ir["stats"]["unextracted_records"]["VIA"] == 1
