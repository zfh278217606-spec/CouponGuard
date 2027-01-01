"""Device defaults may supply instance geometry only with a complete pad map."""
from collections import Counter
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser


def row(kind, key, body):
    return json.dumps(dict(type=kind, id=key, ticket=1)) + "||" + json.dumps(body) + "|\n"


def head(kind, uid):
    return row("DOCHEAD", "head", dict(docType=kind, uuid=uid))


def attr(key, value, ident="a"):
    return row("ATTR", ident, dict(parentId="c", key=key, value=value))


def mapping(num, pid, net="GND", **extra):
    key = json.dumps(["PAD_NET", "c", num, pid])
    return row("PAD_NET", key, dict(padNet=net, **extra))


def pad(num, pid, x, **changes):
    body = dict(layerId=1, centerX=x, centerY=0, padAngle=0, num=num,
                padType="NORMAL", specialPad=[], hole=None, padOffsetX=0,
                padOffsetY=0, defaultPad=dict(padType="RECT", width=30, height=20))
    return row("PAD", pid, {**body, **changes})


COMP = dict(layerId=1, x=100, y=-20, angle=0)
PINS = mapping("1", "p") + mapping("2", "q", "")
META = row("META", "META", dict(attributes={"Footprint": "f"}))
DEVICE = head("DEVICE", "d") + META
PADS = pad("1", "p", 25) + pad("2", "q", -25)
LIB = head("FOOTPRINT", "f") + PADS


def parse(tmp_path, attrs="", comp=COMP, pins=PINS, device=DEVICE, lib=LIB, tail=""):
    path = tmp_path / "case.epro2"
    pcb = (head("PCB", "pcb") + row("COMPONENT", "c", comp)
           + attr("Device", "d", "dev") + attrs + pins)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("a.epru", pcb + device + lib + tail)
    return eprj3_parser.parse_project(path)


def unresolved(ir):
    assert not ir.get("pads") and ir["geometry_complete"] is False
    assert ir["pins"] and all(p["pad_geometry"] == "unresolved" and "x_mm" not in p
                              for p in ir["pins"])


def test_single_board_device_pads_match_simplefoc():
    path = next((ROOT / "benchmark/samples").rglob("SimpleFOCShield_v4.epro2"))
    ir = eprj3_parser.parse_project(path)
    extra = [p for p in ir["pads"] if p.get("footprint_source") == "device_meta"]
    assert Counter(p["designator"] for p in extra) == {"L1": 3, "P1": 8, "P2": 10, "P4": 8}
    instances = [p for p in ir["pads"] if p["layout"] == "native-footprint-instance"]
    assert len(instances) == len(ir["pins"]) == 208
    assert ir["stats"]["native_pad_geometry_unresolved"] == 0
    assert sum("hole_diameter_mm" in p for p in extra) == 26
    assert sum(p["net"] is None for p in extra) == 6
    assert len({(p["component_id"], p["pad_id"]) for p in extra}) == 29
    assert ir["geometry_complete"] is ir["pins_complete"] is False
    assert ir["via_in_pad_candidate"]["status"] == "unknown"
    assert ir["stats"]["extraction_extracted_records"] == 1175
    assert ir["stats"]["extraction_total_records"] == 1716


def test_device_pad_mapping_preserves_origin_and_explicit_path(tmp_path):
    for lib in (LIB, head("FOOTPRINT", "f") + pad("2", "q", -25) + pad("1", "p", 25)):
        ir = parse(tmp_path, lib=lib)
        assert [(p["number"], p["x_mm"], p["net"]) for p in ir["pads"]] == [
            ("1", 3.175, "GND"), ("2", 1.905, None)]
        assert all(p["device_uuid"] == "d" and p["footprint_uuid"] == "f"
                   and p["footprint_source"] == "device_meta" for p in ir["pads"])
        assert ir["geometry_complete"] is False
    explicit = parse(tmp_path, attrs=attr("Footprint", "f"))
    assert len(explicit["pads"]) == 2
    assert all("footprint_source" not in p for p in explicit["pads"])


def test_bad_or_alternate_explicit_refs_never_use_device_default(tmp_path):
    for value in (None, "", False, [], "gone", "d"):
        unresolved(parse(tmp_path, attrs=attr("Footprint", value)))
    for key in ("footprint", "FootprintId", " Footprint ", "Footprints", "Device"):
        unresolved(parse(tmp_path, attrs=attr(key, "bad")))
    for update in (dict(footprint="gone"), dict(attrs={"Footprints": "gone"}),
                   dict(attrs={"Device": "other"}), dict(attrs="bad"),
                   dict(attrsMap={"Footprint": "gone"}), dict(attrs={"Footprint ID": "gone"}),
                   dict(layer=2), dict(positionX=3), dict(rotation=180)):
        unresolved(parse(tmp_path, comp={**COMP, **update}))
    unresolved(parse(tmp_path, attrs=attr("Footprint", "other"),
                     tail=head("FOOTPRINT", "other") + PADS))


def test_incomplete_or_conflicting_pad_sets_block_whole_instance(tmp_path):
    for pins in (mapping("1", "p"), PINS + mapping("3", "r"), PINS + mapping("1", "p", "VCC"),
                 mapping("1", "q") + mapping("2", "p"), mapping("1", "p") + mapping(2, "q"),
                 mapping("1", "p") + mapping("2", "q", padId="other"),
                 PINS + row("PAD_NET", '["PAD_NET","c","2"]', dict(padId="q", padNet="X")),
                 PINS + row("PAD_NET", '["PAD_NET","c","3","r"]', {})):
        unresolved(parse(tmp_path, pins=pins))
    for pads in (PADS + pad("3", "r", 99), pad("1", "p", 25),
                 pad("1", "p", 25) + pad("2", "q", False),
                 pad("1", "p", 25) + pad("2", "q", 25, specialPad=[{}])):
        unresolved(parse(tmp_path, lib=head("FOOTPRINT", "f") + pads))


def test_device_default_needs_clean_singleton_documents(tmp_path):
    for extra in (DEVICE, LIB, head("PCB", "second"), head("SYMBOL", "f")):
        unresolved(parse(tmp_path, tail=extra))
    for bad in ("", head("DEVICE", "d"), head("SYMBOL", "d") + META,
                DEVICE + row("META", "m", dict(attributes={"Footprint": "f"})),
                head("DEVICE", "d") + row("META", "META", dict(attributes=[])),
                DEVICE + '{"type":"META","id":"META"}||{"attributes":|\n'):
        unresolved(parse(tmp_path, device=bad))
    unresolved(parse(tmp_path, attrs='{"type":"ATTR","id":"a"}||{"key":"Footprint",|\n'))
    unresolved(parse(tmp_path, lib=head("SYMBOL", "f") + PADS))


def test_device_default_rejects_unsupported_geometry_and_history(tmp_path):
    for change in (dict(layerId=2), dict(angle=90), dict(x=True), dict(unit="mm")):
        unresolved(parse(tmp_path, comp={**COMP, **change}))
    for change in (dict(layerId=12), dict(unit="mm"), dict(padAngle=90),
                   dict(defaultPad=dict(padType="RECT", width=10**400, height=20)),
                   dict(layerId=12, plated=True, hole=dict(holeType="ROUND", width=12, height=13)),
                   dict(layerId=12, plated=False, hole=dict(holeType="ROUND", width=12, height=12))):
        lib = head("FOOTPRINT", "f") + pad("1", "p", 25) + pad("2", "q", -25, **change)
        unresolved(parse(tmp_path, lib=lib))
    # A removed override cannot prove the instance was created with the default.
    deleted = attr("Footprint", "bad") + '{"type":"ATTR","id":"a","ticket":2}|||\n'
    unresolved(parse(tmp_path, attrs=deleted))
