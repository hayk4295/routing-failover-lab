import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parent


class FailoverCLI(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((BASE / "office.example.json").read_text())

    def invoke(self, data=None, *args):
        with tempfile.TemporaryDirectory() as location:
            path = Path(location) / "input.json"
            value = self.data if data is None else data
            path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")
            return subprocess.run(
                [sys.executable, "-B", str(BASE / "failover.py"), str(path), *args],
                capture_output=True, text=True, encoding="utf-8", timeout=5,
            )

    def read(self):
        result = self.invoke(None, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_demo_totals_and_routes(self):
        report = self.read()
        self.assertEqual(report["totals_seconds"], {"primary": 80, "fallback": 75, "unavailable": 25})
        self.assertEqual(report["intervals"][0]["route"]["cost"], 2)
        self.assertEqual(report["intervals"][1]["route"]["nodes"], ["office", "backup", "app"])
        self.assertIsNone(report["intervals"][2]["route"])

    def test_text_invocation(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0)
        self.assertIn("[75, 100)s unavailable", result.stdout)
        self.assertIn("Totals: primary=80s, fallback=75s, unavailable=25s", result.stdout)

    def test_simultaneous_events_are_atomic(self):
        self.data["events"] = [
            {"time": 40, "link": "radio", "state": "down"},
            {"time": 30, "link": "fiber", "state": "down"},
            {"time": 40, "link": "fiber", "state": "up"},
        ]
        report = self.read()
        self.assertEqual(report["totals_seconds"]["unavailable"], 0)
        self.assertEqual(report["intervals"][-1]["link_events"], {"fiber": "up", "radio": "down"})

    def test_equal_cost_selects_lexicographic_link_even_when_reversed(self):
        self.data["links"].extend([
            {"id": "aa", "a": "core", "b": "office", "cost": 1}
        ])
        self.data["links"].reverse()
        self.data["events"] = [{"time": 30, "link": "aa", "state": "down"}]
        rows = self.read()["intervals"]
        self.assertEqual(rows[0]["route"]["links"], ["aa", "core-app"])
        self.assertEqual(rows[1]["route"]["links"], ["fiber", "core-app"])
        self.assertEqual(rows[1]["status"], "fallback")

    def test_disconnected_baseline(self):
        self.data["links"] = []
        self.data["events"] = []
        self.assertEqual(self.read()["totals_seconds"]["unavailable"], 180)

    def test_duplicate_link_event_rejected(self):
        self.data["events"].append({"time": 30, "link": "fiber", "state": "up"})
        result = self.invoke()
        self.assertEqual(result.returncode, 2)
        self.assertIn("duplicate event", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_invalid_cost_and_horizon_rejected(self):
        self.data["links"][0]["cost"] = True
        self.assertIn("positive integer", self.invoke().stderr)
        self.data["links"][0]["cost"] = 1
        self.data["events"][0]["time"] = self.data["end"]
        self.assertIn("event time", self.invoke().stderr)

    def test_invalid_schema_and_duplicate_json_key_rejected(self):
        self.data["links"][0]["a"] = "missing"
        self.assertIn("known nodes", self.invoke().stderr)
        result = self.invoke('{"nodes": [], "nodes": []}')
        self.assertEqual(result.returncode, 2)
        self.assertIn("duplicate JSON key", result.stderr)


if __name__ == "__main__":
    unittest.main()
