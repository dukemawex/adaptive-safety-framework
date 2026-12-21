import os
import subprocess
import sys
import tempfile
import unittest

from adaptive_safety import (
    Policy, PolicyError, SafetyMonitor, risk_signal,
)


def make_policy():
    return Policy(levels=[
        {"name": "normal", "max_risk": 0.3, "actions": ["log"]},
        {"name": "elevated", "max_risk": 0.6, "actions": ["review"]},
        {"name": "high", "max_risk": 1.0, "actions": ["pause"]},
    ], hysteresis=0.1)


class TestPolicy(unittest.TestCase):
    def test_valid_policy(self):
        p = make_policy()
        self.assertEqual(p.level_for(0.1)["name"], "normal")
        self.assertEqual(p.level_for(0.5)["name"], "elevated")
        self.assertEqual(p.level_for(0.9)["name"], "high")

    def test_unsorted_levels_rejected(self):
        with self.assertRaises(PolicyError):
            Policy(levels=[{"name": "a", "max_risk": 0.9},
                           {"name": "b", "max_risk": 0.3}])

    def test_missing_fields_rejected(self):
        with self.assertRaises(PolicyError):
            Policy(levels=[{"name": "a"}])

    def test_bad_hysteresis_rejected(self):
        with self.assertRaises(PolicyError):
            Policy(levels=[{"name": "a", "max_risk": 1.0}], hysteresis=0.7)


class TestRiskSignal(unittest.TestCase):
    def test_empty_is_zero(self):
        self.assertEqual(risk_signal([]), 0.0)

    def test_recent_severe_beats_old_mild(self):
        severe_recent = risk_signal([{"t": 0, "severity": 5}])
        old_mild = risk_signal([{"t": 90, "severity": 1}])
        self.assertGreater(severe_recent, old_mild)

    def test_recency_decay(self):
        now = risk_signal([{"t": 0, "severity": 3}])
        old = risk_signal([{"t": 60, "severity": 3}])
        self.assertGreater(now, old)

    def test_severity_superlinear(self):
        one_sev5 = risk_signal([{"t": 0, "severity": 5}])
        five_sev1 = risk_signal([{"t": 0, "severity": 1}] * 5)
        self.assertGreater(one_sev5, five_sev1)

    def test_bounds(self):
        self.assertLessEqual(risk_signal([{"t": 0, "severity": 5}] * 50), 1.0)
        self.assertGreaterEqual(risk_signal([{"t": 0, "severity": 5}]), 0.0)


class TestMonitor(unittest.TestCase):
    def test_escalates_immediately(self):
        m = SafetyMonitor(make_policy())
        out = m.observe(0.9)
        self.assertEqual(out["level"], "high")
        self.assertIn("pause", out["actions"])

    def test_hysteresis_prevents_flapping(self):
        m = SafetyMonitor(make_policy())
        m.observe(0.9)                      # high
        # de-escalation needs risk <= elevated boundary (0.6) - hysteresis (0.1)
        self.assertEqual(m.observe(0.55)["level"], "high")
        self.assertEqual(m.observe(0.45)["level"], "elevated")

    def test_no_deescalation_without_clear_margin(self):
        m = SafetyMonitor(make_policy())
        m.observe(0.9)
        self.assertEqual(m.observe(0.58)["level"], "high")

    def test_stays_normal_when_quiet(self):
        m = SafetyMonitor(make_policy())
        out = m.observe(0.0)
        self.assertEqual(out["level"], "normal")

    def test_feed_from_incidents(self):
        m = SafetyMonitor(make_policy())
        out = m.feed([{"t": 0, "severity": 5}, {"t": 1, "severity": 4},
                      {"t": 2, "severity": 5}])
        self.assertEqual(out["level"], "high")


class TestEndToEnd(unittest.TestCase):
    def test_cli_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            inc = os.path.join(tmp, "incidents.jsonl")
            with open(inc, "w") as fh:
                fh.write('{"t": 0, "severity": 5}\n{"t": 2, "severity": 3}\n')
            r = subprocess.run(
                [sys.executable, "adaptive_safety.py", inc],
                capture_output=True, text=True,
                cwd=os.path.dirname(os.path.abspath(__file__)))
            self.assertEqual(r.returncode, 0)
            self.assertIn('"level"', r.stdout)


if __name__ == "__main__":
    unittest.main()
