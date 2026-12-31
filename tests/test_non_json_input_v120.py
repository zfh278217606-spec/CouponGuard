"""v1.20：CG026 图片/PDF/非工程 ZIP 等二进制输入友好拒绝。

dot CG026：把 JPG/PNG/非工程 ZIP 当输入传给 CLI 时旧版按 UTF-8 读
JSON 直接抛 "'utf-8' codec can't decode byte ..."（exit 2），用户看
不出是「文件类型不对」。v1.20 在 CLI 与 MCP path 读取前按文件头
（PNG/JPEG/GIF/BMP/WebP/TIFF/PDF/ZIP/GZIP/7z/RAR/ELF/PE/ICO）
识别二进制类型并给中文说明：是什么、需要 JSON 或嘉立创 EDA 工程、
ZIP 请保留 .epro 扩展名；仍 exit 2 / MCP isError。
文本 JSON（{ 或 [ 开头，含 BOM）不受影响；真实工程解析路径不变。
"""
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import couponguard  # noqa: E402
import mcp_server  # noqa: E402

BOARD = {"width_mm": 60, "height_mm": 40, "layers": 2,
         "solder_mask": "green", "surface_finish": "OSP",
         "board_thickness_mm": 1.6, "quantity": 5, "is_panel": False,
         "eda_native": True, "components": [{"package": "0402"}]}
SAMPLES = {
    "shot.png": (b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, "PNG", "图片"),
    "shot.jpg": (b"\xff\xd8\xff\xe0" + b"\x00" * 64, "JPEG", "图片"),
    "doc.pdf": (b"%PDF-1.7\n" + b"\x00" * 64, "PDF", "PDF"),
    "blob.bin": (b"\x00\x01\x02\xff\xfe" * 20, "二进制", "二进制"),
}


def _cli(path):
    return subprocess.run(
        [sys.executable, str(ROOT / "couponguard.py"), str(path)],
        capture_output=True, text=True, encoding="utf-8", timeout=60)


def test_cli_rejects_images_pdf_and_generic_binary_friendly(tmp_path):
    for name, (data, kind, word) in SAMPLES.items():
        p = Path(tmp_path) / name
        p.write_bytes(data)
        proc = _cli(p)
        assert proc.returncode == 2, (name, proc.returncode)
        err = proc.stderr
        assert "codec can't decode" not in err and "UnicodeDecodeError" not in err
        assert kind in err and word in err, (name, err)
        assert "JSON" in err
        if "图片" in word:
            assert "工程" in err and "截图" in err


def test_cli_rejects_non_project_zip(tmp_path):
    p = Path(tmp_path) / "proj.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("hello.txt", "hi")
    proc = _cli(p)
    assert proc.returncode == 2
    err = proc.stderr
    assert "ZIP 压缩包" in err and ".epro" in err
    assert "codec can't decode" not in err


def test_cli_text_json_and_disguised_text_unchanged(tmp_path):
    ok = Path(tmp_path) / "board.json"
    ok.write_text(json.dumps(BOARD, ensure_ascii=False), encoding="utf-8")
    assert _cli(ok).returncode == 0
    # 文本 JSON 即使扩展名是 .png 也不误拒（按内容优先）
    txtpng = Path(tmp_path) / "weird.png"
    txtpng.write_text(json.dumps(BOARD, ensure_ascii=False),
                      encoding="utf-8")
    assert _cli(txtpng).returncode == 0


def test_mcp_path_friendly_and_normal_json(tmp_path):
    png = Path(tmp_path) / "shot.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
    zp = Path(tmp_path) / "proj.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("a.txt", "x")
    for p, word in ((png, "PNG 图片"), (zp, "ZIP 压缩包")):
        r = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "check_board",
                        "arguments": {"path": str(p)}}},
            allowed_roots=[str(tmp_path)])
        assert r["result"]["isError"] is True
        txt = r["result"]["content"][0]["text"]
        assert word in txt and "codec can't decode" not in txt
    ok = Path(tmp_path) / "b.json"
    ok.write_text(json.dumps(BOARD, ensure_ascii=False), encoding="utf-8")
    r2 = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {"path": str(ok)}}},
        allowed_roots=[str(tmp_path)])
    assert r2["result"]["isError"] is False
    # 重复键拒绝仍有效（hook 保留）
    dup = Path(tmp_path) / "dup.json"
    dup.write_text('{"width_mm": 60, "width_mm": 40}', encoding="utf-8")
    r3 = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "check_board",
                    "arguments": {"path": str(dup)}}},
        allowed_roots=[str(tmp_path)])
    assert r3["result"]["isError"] is True
    assert "重复键" in r3["result"]["content"][0]["text"]
    # helper 单测
    assert couponguard.detect_binary_input(
        b"\x89PNG\r\n\x1a\n", ".png") == "PNG 图片"
    assert couponguard.detect_binary_input(b"{", ".png") is None
