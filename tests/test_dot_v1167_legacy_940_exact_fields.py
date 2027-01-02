"""v1.99.67（dot 02:37 940 行真实遗留 PCB 普查）：当前解析器对公开 15 个
.epro 的 940 条 PCB COMPONENT 原始行 position_units/layer_code/rotation_deg
940/940 一致，0 假 extracted；explicit Device 940/940、Footprint 812/812。
"""
import json
import math
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def test_public_940_legacy_pcb_components_exact_fields_and_identity():
    registry = json.loads((ROOT / "benchmark" / "real_samples.json")
                          .read_text(encoding="utf-8"))["samples"]
    total = good = dev = fp = status_extracted = status_unknown = 0
    for sample in registry:
        path = ROOT / sample["file"]
        if path.suffix != ".epro":
            continue
        raw = zipfile.ZipFile(path)
        ir = parser.parse_project(path)
        for name in raw.namelist():
            if not name.endswith(".epcb"):
                continue
            rows = [json.loads(line) for line in
                    raw.read(name).decode("utf-8").splitlines()
                    if line.startswith("[")]
            doctype = None
            records = []
            for rec in rows:
                if rec[0] == "DOCTYPE":
                    doctype = rec
                if rec[0] == "COMPONENT" and doctype \
                        and doctype[:2] == ["DOCTYPE", "PCB"]:
                    records.append((doctype[2], rec))
            for version, rec in records:
                if len(rec) < 7:
                    continue
                total += 1
                actual = [c for c in ir["components"]
                          if c.get("document") == name
                          and c.get("id") == rec[1]
                          and c.get("doc_kind") == "pcb"]
                assert len(actual) == 1, (sample["sample_id"], rec[1])
                comp = actual[0]
                angle = comp.get("rotation_deg")
                assert isinstance(angle, (int, float)) and \
                    not isinstance(angle, bool), (sample["sample_id"],
                                                  rec[1], angle)
                assert math.isclose((angle - rec[6]) % 360, 0,
                                    abs_tol=1e-7), (sample["sample_id"],
                                                    rec[1], rec[6], angle)
                assert comp.get("position_units") == rec[4:6], \
                    (sample["sample_id"], rec[1])
                assert comp.get("layer_code") == rec[3], \
                    (sample["sample_id"], rec[1])
                good += 1
                if comp.get("component_fields_status") == "extracted":
                    status_extracted += 1
                elif comp.get("component_fields_status") == "unknown":
                    status_unknown += 1
                attrs = {}
                for a in rows:
                    if a[0] == "ATTR" and len(a) > 8 and a[3] == rec[1] \
                            and a[7] in ("Footprint", "Device"):
                        attrs.setdefault(a[7], set()).add(a[8])
                for key, vals in attrs.items():
                    assert len(vals) == 1, (sample["sample_id"], rec[1], key)
                    assert comp.get("attributes", {}).get(key) == \
                        next(iter(vals)), (sample["sample_id"], rec[1], key)
                    if key == "Device":
                        dev += 1
                    if key == "Footprint":
                        fp += 1
    assert total == 940
    assert good == 940
    assert dev == 940
    assert fp == 812
    assert status_extracted + status_unknown == 940
    assert status_extracted == 811
    assert status_unknown == 129
