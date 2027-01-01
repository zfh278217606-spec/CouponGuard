"""Only synthetic reports. KiCad DRC is not a supported official adapter."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import drc_bridge
import mcp_server


def native_report():
    return {
        "$schema": "https://schemas.kicad.org/drc.v1.json",
        "kicad_version": "9.0.1",
        "violations": [],
        "unconnected_items": [{"severity": "error", "type": "unconnected_items",
                               "description": "synthetic open", "items": []}],
        "schematic_parity": [],
    }


class DrcProviderTests(unittest.TestCase):
    def assert_unsupported(self, raw):
        findings = drc_bridge.normalize_official_findings(raw, strict_json=True)
        self.assertEqual([(f["rule_id"], f["level"]) for f in findings],
                         [("OFFICIAL-DRC-UNSUPPORTED", "unknown")])
        self.assertIn("KiCad", findings[0]["detail"])
        self.assertEqual(findings[0]["reason"], "OFFICIAL_DRC_UNSUPPORTED_FORMAT")

    def test_unconnected_parity_warning_and_empty(self):
        report = native_report()
        self.assert_unsupported(report)
        report["schematic_parity"] = report.pop("unconnected_items")
        self.assert_unsupported(report)
        report["schematic_parity"] = []
        self.assert_unsupported(report)
        warning = {"type": "track_dangling", "severity": "warning",
                   "description": "synthetic warning", "items": [
                       {"description": "synthetic item", "pos": {"x": 8, "y": 6}}]}
        report["violations"] = [warning]
        self.assert_unsupported(report)
        self.assert_unsupported({"violations": [warning]})

    def test_each_marker_blocks_legacy_empty_success(self):
        for key, value in (("provider", "KiCad"), ("provider", "other"),
                           ("$schema", "https://schemas.kicad.org/drc.v99.json"),
                           ("schema", "other"), ("schema_version", 7),
                           ("kicad_version", None), ("version", "unknown"),
                           ("source", "test.kicad_pcb"), ("unconnected_items", []),
                           ("unconnected_items", None), ("schematic_parity", {}),
                           ("ignored_checks", []), ("included_severities", ["warning"])):
            with self.subTest(key=key, value=value):
                self.assert_unsupported({key: value, "violations": []})

    def test_wrapper_cannot_hide_markers(self):
        clean = {"passed": True, "details": []}
        for raw in ({"ok": True, "value": {"board": "x", "result": native_report()}},
                    {"value": {"board": "x", "result": clean, "kicad_version": "9"}},
                    {"ok": True, "value": {"result": [], "provider": "KiCad"}},
                    {"ok": True, "value": {"result": [], "version": "unknown"}},
                    {"board": "x", "result": [], "unconnected_items": []},
                    {"provider": "KiCad", "ok": True, "value": {"result": []}},
                    {"passed": True, "details": [native_report()]},
                    {"results": [native_report()]}):
            with self.subTest(raw=raw):
                self.assert_unsupported(raw)

    def test_independent_red_survives_rejection_in_both_orders(self):
        red = {"errorType": "Clearance Error", "globalIndex": 17}
        for raw in ([native_report(), red], [red, native_report()],
                    {"ok": True, "errors": [red], "value": {
                        "provider": "KiCad", "board": "x", "result": []}},
                    {"errors": [red], "value": {
                        "kicad_version": "9", "board": "x", "result": []}},
                    {"ok": True, "value": {"board": "x", "result": native_report(),
                                           "errors": [red]}}):
            rows = drc_bridge.normalize_official_findings(raw)
            pairs = {(r["rule_id"], r["level"]) for r in rows}
            self.assertIn(("OFFICIAL-CLEARANCE", "red"), pairs)
            self.assertIn(("OFFICIAL-DRC-UNSUPPORTED", "unknown"), pairs)
            self.assertFalse(any(r["level"] == "green" for r in rows))

    def test_supported_legacy_and_desktop_results_unchanged(self):
        for raw in ([], {"violations": []}, {"ok": True, "value": {
                "board": "x", "result": {"passed": True, "details": []}}}):
            row, = drc_bridge.normalize_official_findings(raw)
            self.assertEqual((row["rule_id"], row["level"]), ("OFFICIAL-DRC", "green"))
        row, = drc_bridge.normalize_official_findings({"violations": [
            {"type": "short", "severity": "warning"}]})
        self.assertEqual((row["rule_id"], row["level"]), ("OFFICIAL-SHORT", "yellow"))


    def test_known_red_inside_unsupported_report_preserved(self):
        raw = {"kicad_version": "10.0.8", "violations": [
            {"severity": "error", "type": "clearance",
             "description": "synthetic clearance error"}],
            "unconnected_items": [], "schematic_parity": []}
        rows = drc_bridge.normalize_official_findings(raw)
        pairs = {(r["rule_id"], r["level"]) for r in rows}
        self.assertIn(("OFFICIAL-CLEARANCE", "red"), pairs)
        self.assertIn(("OFFICIAL-DRC-UNSUPPORTED", "unknown"), pairs)
        self.assertFalse(any(r["level"] == "green" for r in rows))
        self.assertTrue(any("已保留报告内显式已知红 1 条" in r["detail"]
                            for r in rows))
        # warning-only remains a single rejection, not a red/yellow claim.
        warning = {"kicad_version": "10.0.8", "violations": [
            {"severity": "warning", "type": "track_dangling",
             "description": "synthetic warning"}],
            "unconnected_items": [], "schematic_parity": []}
        rows = drc_bridge.normalize_official_findings(warning)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["rule_id"], rows[0]["level"]),
                         ("OFFICIAL-DRC-UNSUPPORTED", "unknown"))

    def test_nested_known_red_under_unsupported_wrapper_preserved(self):
        # dot 21:06 exploratory residuals: outer marker must not hide a
        # nested unambiguous red (value.result.violations or details/list).
        red = {"severity": "error", "type": "clearance",
               "description": "synthetic nested clearance"}
        cases = (
            {"provider": "KiCad", "value": {"result": {
                "violations": [red]}}},
            {"provider": "other", "details": [red], "count": 1,
             "list": [red]},
            {"kicad_version": "10.0.8", "result": {
                "errors": [red], "schematic_parity": []}},
        )
        for raw in cases:
            rows = drc_bridge.normalize_official_findings(raw)
            pairs = {(r["rule_id"], r["level"]) for r in rows}
            self.assertIn(("OFFICIAL-CLEARANCE", "red"), pairs, raw)
            self.assertIn(("OFFICIAL-DRC-UNSUPPORTED", "unknown"), pairs, raw)
            self.assertFalse(any(r["level"] == "green" for r in rows))
        # nested warning does not become red; still a single rejection
        raw = {"provider": "KiCad", "details": [
            {"severity": "warning", "type": "track_dangling",
             "description": "synthetic nested warning"}], "list": []}
        rows = drc_bridge.normalize_official_findings(raw)
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual((rows[0]["rule_id"], rows[0]["level"]),
                         ("OFFICIAL-DRC-UNSUPPORTED", "unknown"))

    def test_report_items_and_leaf_details_items_not_treated_as_wrapper(self):
        # dot 21:33: report-level items must be scanned, while a KiCad
        # violation leaf's own items/details are affected objects or
        # descriptive metadata, not a wrapper hiding the red.
        cases = (
            {"provider": "KiCad", "items": [
                {"severity": "error", "type": "clearance",
                 "description": "synthetic top-level items red",
                 "items": [{"uuid": "affected"}]}]},
            {"kicad_version": "10.0.8", "violations": [
                {"severity": "error", "type": "clearance",
                 "description": "synthetic details metadata red",
                 "details": {"uuid": "meta", "note": "descriptive"},
                 "items": [{"uuid": "affected"}]}],
             "unconnected_items": [], "schematic_parity": []},
        )
        for raw in cases:
            rows = drc_bridge.normalize_official_findings(raw)
            pairs = {(r["rule_id"], r["level"]) for r in rows}
            self.assertIn(("OFFICIAL-CLEARANCE", "red"), pairs, raw)
            self.assertIn(("OFFICIAL-DRC-UNSUPPORTED", "unknown"), pairs, raw)
            self.assertFalse(any(r["level"] == "green" for r in rows))
        raw = {"provider": "KiCad", "items": [
            {"severity": "warning", "type": "track_dangling",
             "details": {"uuid": "meta"}, "items": []}]}
        rows = drc_bridge.normalize_official_findings(raw)
        self.assertEqual([(r["rule_id"], r["level"]) for r in rows],
                         [("OFFICIAL-DRC-UNSUPPORTED", "unknown")])

    def test_explicit_severity_is_authority_not_rule_type(self):
        # dot 20:54: starved_thermal is severity=error in native JSON;
        # never downgrade by rule-name bucket, and never upgrade warning.
        for typ, sev, expect in (("starved_thermal", "error", True),
                                 ("starved_thermal", "warning", False),
                                 ("track_dangling", "error", True),
                                 ("track_dangling", "warning", False)):
            raw = {"kicad_version": "10.0.8", "violations": [
                {"severity": sev, "type": typ,
                 "description": "synthetic severity control"}],
                "unconnected_items": [], "schematic_parity": []}
            rows = drc_bridge.normalize_official_findings(raw)
            reds = [r for r in rows if r["level"] == "red"]
            uns = [r for r in rows if r["rule_id"] == "OFFICIAL-DRC-UNSUPPORTED"]
            self.assertEqual(bool(reds), expect, (typ, sev, rows))
            self.assertEqual(len(uns), 1, (typ, sev, rows))
            self.assertFalse(any(r["level"] == "green" for r in rows))

    def test_cli_and_mcp_do_not_pass_a_green_board_with_unsupported_report(self):
        board = ROOT / "demo/green-normal.json"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"
            path.write_text(json.dumps(native_report()), encoding="utf8")
            proc = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "couponguard.py"),
                                   str(board), "--json", "--official-drc-json", str(path)],
                                  capture_output=True, encoding="utf8", timeout=20)
            self.assertEqual(proc.returncode, 3, proc.stderr)
            cli = json.loads(proc.stdout[proc.stdout.index('{\n  "findings":'):])
            for drc in (str(path), native_report()):
                args = {"board": json.loads(board.read_bytes()), "official_drc_json": drc}
                reply = mcp_server.handle_request(
                    {"jsonrpc": "2.0", "method": "tools/call", "id": 1,
                     "params": {"name": "check_board", "arguments": args}},
                    allowed_roots=[tmp])["result"]
                self.assertFalse(reply["isError"])
                mcp = json.loads(reply["content"][0]["text"])
                self.assertEqual(mcp["verdict"], "unknown")
                self.assertIsNone(mcp["cost_breakdown"]["free_possible"])
                self.assertEqual(mcp["findings"], cli["findings"])
                self.assertEqual([f["rule_id"] for f in mcp["findings"]
                                  if f["rule_id"].startswith("OFFICIAL-")],
                                 ["OFFICIAL-DRC-UNSUPPORTED"])
