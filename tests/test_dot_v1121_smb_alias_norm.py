"""v1.99.23（dot 01:33 SMB）：同记录等义 alias 首尾空白规范化全等，单 alias 空白/真冲突仍灰。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import dfm  # noqa: E402


def test_smb_equivalent_alias_whitespace_clears_conflict():
    assert dfm._mask_opening_id({"id": "C", "name": " C "}) == ("C", None)
    assert dfm._mask_opening_id({"id": " C "})[0] is None
    assert dfm._mask_opening_id({"id": "C", "name": "D"})[0] is None
