"""v1.99.88：公开仓库已跟踪文本文件不得含私有 Drive 链接或私钥/令牌；
只做只读扫描，不联网、不改文件。"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = [
    re.compile(r"https?://drive\.google\.com", re.I),
    re.compile(r"https?://docs\.google\.com", re.I),
    re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile("1Vaf" + "WYjOgMbivS9YHAfJxfNu76zIiBHss"),
]


def test_tracked_public_text_has_no_private_drive_links_or_secrets():
    p = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"],
                       capture_output=True, check=True)
    names = [n for n in p.stdout.decode("utf-8").split("\0") if n]
    assert names
    hits = []
    for name in names:
        path = ROOT / name
        if not path.is_file():
            continue
        raw = path.read_bytes()
        if b"\x00" in raw[:4096]:
            continue
        text = raw.decode("utf-8", "replace")
        for pat in PATTERNS:
            if pat.search(text):
                hits.append((name, pat.pattern))
    assert hits == []
