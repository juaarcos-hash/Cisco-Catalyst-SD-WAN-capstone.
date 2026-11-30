import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from lab_config import CFG, EXPECTED_SESSIONS, SLA, TRIAL

class TestConfig(unittest.TestCase):
    def test_reference_topology(self):
        self.assertEqual(len(CFG["sites"]), 4)
        self.assertEqual(EXPECTED_SESSIONS, 24)
    def test_thresholds(self):
        self.assertEqual(SLA, {"loss": 1, "latency": 150, "jitter": 30})
    def test_trial(self):
        self.assertEqual(TRIAL["source"], "10.0.0.1")
        self.assertEqual(TRIAL["destination"], "10.0.0.2")
        self.assertEqual(CFG["impairment"]["loss"], 5)
