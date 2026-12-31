import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from couponguard import check

EX = pathlib.Path(__file__).parent.parent / "examples"
def levels(name):
    board = json.loads((EX / name).read_text(encoding="utf-8"))
    return [r["level"] for r in check(board)]

def test_normal_all_green():
    assert set(levels("normal.json")) == {"green"}

def test_bga_trap_is_red():
    assert "red" in levels("bga-trap.json")

def test_oversize_black_is_red():
    # v0.96 官网核对：超尺寸红 + 四层非绿油废券级红（不再是黄灯）
    lv = levels("oversize-black.json")
    assert "red" in lv and "yellow" not in lv
