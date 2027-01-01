"""v1.99.54（dot 02:38 实板审计）：公开实际样本上的 1.8 元数据/多板歧义回归。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402

SAMPLES = ROOT / "benchmark" / "samples"


def test_public_kraken_18_metadata_all_extracted_and_string_partitions():
    path = (SAMPLES / "kraken-kit-bitpirate-main-38f81bbf"
            / "BitPirate_Main_PCB.epro")
    ir = parser.parse_project(path)
    comps = [c for c in ir["components"] if c.get("doc_kind") == "pcb"]
    assert len(comps) == 9
    assert all(c["component_fields_status"] == "extracted" for c in comps)
    byid = {c["id"]: c for c in comps}
    for cid, pos, rot in (
        ("e269", [23.622, 14.351], 90.0),
        ("e273", [22.987, -8.636], 90.0),
        ("e277", [-22.479, -8.382], 270.0),
    ):
        c = byid[cid]
        assert c["layer_code"] == 1 and c["rotation"] == rot
        assert all(abs(c["position"][i] - pos[i]) < 1e-6 for i in (0, 1))
    bindings = ir.get("footprint_instance_pad_bindings", [])
    assert len([b for b in bindings if b.get("component_id") == "e265"]) == 44
    assert ir["geometry_complete"] is False


def test_public_stm_signed_angles_105_components_100_extracted():
    path = (SAMPLES / "stm32-course-board-87f2af34"
            / "ProPrj_stm32_board.epro")
    ir = parser.parse_project(path)
    comps = [c for c in ir["components"] if c.get("doc_kind") == "pcb"]
    assert len(comps) == 105
    assert sum(c["component_fields_status"] == "extracted"
               for c in comps) == 100
    unknown = [c for c in comps
               if c["component_fields_status"] != "extracted"]
    assert len(unknown) == 5
    assert all(c["component_unknown_reasons"] == ["missing_footprint"]
               for c in unknown)
    byid = {c["id"]: c for c in comps}
    c1 = byid["e1"]
    assert c1["component_fields_status"] == "extracted"
    assert c1["layer_code"] == 1 and c1["rotation"] == 270.0
    assert abs(c1["position"][0] - 41.5160714) < 5e-6
    assert abs(c1["position"][1] - (-21.3106)) < 5e-6
    dc1 = byid["e31"]
    assert dc1["component_unknown_reasons"] == ["missing_footprint"]
    assert dc1["layer_code"] == 1 and dc1["rotation"] == 90.0


def test_public_origin_multi_board_27_ambiguous_and_no_fake_pitch():
    path = (SAMPLES / "origin-my-user04-dc35d5a8"
            / "ProPrj_Origin.epro")
    ir = parser.parse_project(path)
    board = parser.board_to_check_input(ir)
    comps = board["components"]
    ambiguous = [
        c for c in comps
        if "ambiguous_pcb_footprint" in (
            (c.get("package_pitch_candidate") or {}).get(
                "unknown_reasons", []))]
    assert len(ambiguous) == 27
    assert not any(c.get("pin_pitch_mm") is not None
                   or c.get("bga_pitch_mm") is not None for c in comps)
