"""v1.99.78：公开 .epro 即使有 epru LAYER 使用/下界，layer_count_candidate
仍 strict unknown、不产铜层数、不喂券；physical_stack_confirmed=false。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as parser  # noqa: E402


def test_public_epro_layer_candidates_stay_unknown_without_stack():
    registry = json.loads((ROOT / "benchmark" / "real_samples.json")
                          .read_text(encoding="utf-8"))["samples"]
    checked = 0
    with_layer_use = 0
    for sample in registry:
        path = ROOT / sample["file"]
        if path.suffix != ".epro":
            continue
        ir = parser.parse_project(path)
        lc = ir.get("layer_count_candidate") or {}
        assert lc.get("kind") == "layer_count_candidate"
        assert lc.get("status") == "unknown"
        assert lc.get("copper_layer_count") is None
        assert lc.get("copper_layer_codes") is None
        assert lc.get("candidate_only") is True
        assert lc.get("feeds_coupon") is False
        assert lc.get("layout_unverified") is True
        assert "stack_completeness_unconfirmed" in \
            lc.get("unknown_reasons", [])
        board = ir.get("board") or {}
        assert board.get("layers") is None
        cand = board.get("layers_candidate") or {}
        assert cand.get("physical_stack_confirmed") is False
        assert cand.get("layer_phys_copper_count") is None
        assert cand.get("layer_phys_copper_codes") is None
        assert cand.get("copper_layer_codes_used") is None
        used = cand.get("epru_copper_layer_codes_used") or []
        if used:
            with_layer_use += 1
            assert cand.get("copper_layer_count_lower_bound") == len(used)
            assert lc.get("status") == "unknown"
        checked += 1
    assert checked == 15
    assert with_layer_use >= 1
