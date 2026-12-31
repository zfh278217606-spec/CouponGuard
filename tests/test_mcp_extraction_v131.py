"""v1.31：MCP check_board 工程输入补同结构 extraction 统计。

dot 14:46 指出真实工程经 CLI --json 有 extraction（rate /
extracted_records / total_records / by_type / denominator），MCP
响应缺同结构字段，调用方无法核对提取完整度。v1.31 抽出
couponguard.extraction_summary(ir) 供 CLI 与 MCP 共用：工程输入透传
与 CLI 完全同结构的 extraction（真实 RP2350 995/1089 = 0.913682），
JSON 输入为 None 不冒充已提取。该数字是提取完整度不是识别准确率。
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import couponguard  # noqa: E402
import mcp_server  # noqa: E402

SAMPLE = ROOT / "benchmark" / "samples" / "rp2350-test-4df05174" / "RP2350.epro"


class TestMcpExtractionV131(unittest.TestCase):
    def test_extraction_summary_helper(self):
        self.assertIsNone(couponguard.extraction_summary(None))
        ir = {"stats": {"extraction_rate": 0.5,
                        "extraction_extracted_records": 5,
                        "extraction_total_records": 10,
                        "extraction_by_type": {"NET": {"extracted": 1,
                                                       "total": 2,
                                                       "rate": 0.5}},
                        "extraction_denominator": "NET/PAD/etc"}}
        out = couponguard.extraction_summary(ir)
        self.assertEqual(set(out), {"rate", "extracted_records",
                                    "total_records", "by_type",
                                    "denominator"})
        self.assertEqual(out["rate"], 0.5)
        self.assertEqual(out["by_type"]["NET"]["total"], 2)

    def test_mcp_extraction_matches_cli_on_real_project(self):
        if not SAMPLE.exists():
            self.skipTest("真实公开样本不存在")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "couponguard.py"),
             str(SAMPLE), "--json"],
            capture_output=True, text=True, encoding="utf-8", timeout=180)
        raw = proc.stdout
        i = raw.find('{\n  "findings"')
        self.assertGreaterEqual(i, 0, raw[-300:])
        cli_ext = json.loads(raw[i:])["extraction"]
        self.assertEqual(cli_ext["extracted_records"], 995)
        self.assertEqual(cli_ext["total_records"], 1089)
        self.assertAlmostEqual(cli_ext["rate"], 0.913682, places=6)
        self.assertIn("FOOTPRINT", cli_ext["by_type"])
        self.assertEqual(cli_ext["by_type"]["FOOTPRINT"]["extracted"], 0)
        res = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "check_board",
                        "arguments": {"path": str(SAMPLE)}}})["result"]
        self.assertFalse(res["isError"])
        text = res["content"][0]["text"]
        payload = json.loads(text[text.find("{"):])
        self.assertIn("extraction", payload)
        self.assertEqual(payload["extraction"], cli_ext)
        # 只是提取完整度，不冒称准确率；券/总体结论仍灰 exit3
        self.assertNotIn("accuracy", payload["extraction"])
        self.assertEqual(payload["verdict"], "unknown")
        self.assertEqual(proc.returncode, 3)

    def test_json_input_extraction_none_both_entries(self):
        board = {"width_mm": 60, "height_mm": 40, "layers": 2,
                 "solder_mask": "green", "surface_finish": "OSP",
                 "board_thickness_mm": 1.6, "quantity": 5,
                 "is_panel": False, "eda_native": True,
                 "components": [{"package": "0402"}]}
        res = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "check_board",
                        "arguments": {"board": board}}})["result"]
        payload = json.loads(res["content"][0]["text"])
        self.assertIsNone(payload["extraction"])
        # 直接 CLI --json JSON 输入同样为 None
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "b.json"
            p.write_text(json.dumps(board), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "couponguard.py"),
                 str(p), "--json"],
                capture_output=True, text=True, encoding="utf-8",
                timeout=120)
        raw = proc.stdout
        i = raw.find('{\n  "findings"')
        self.assertIsNone(json.loads(raw[i:])["extraction"])
        # 不存在的工程路径仍 isError（不伪造 extraction）
        bad = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
             "params": {"name": "check_board",
                        "arguments": {"path": str(ROOT / "no-such.epro")}}}
        )["result"]
        self.assertTrue(bad["isError"])
        self.assertIn("读取输入失败", bad["content"][0]["text"])
