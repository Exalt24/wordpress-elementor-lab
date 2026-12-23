#!/usr/bin/env python
"""Offline tests of the A/B verdict in scripts/report.py."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from report import verdict  # noqa: E402


class Verdict(unittest.TestCase):
    def test_too_few_visitors_names_no_winner(self):
        _, p, text = verdict({"a": 99, "b": 500}, {"a": 40, "b": 10})
        self.assertIsNone(p)
        self.assertIn("No winner yet", text)

    def test_a_clear_difference_names_the_better_version(self):
        self.assertIn("Version A won", verdict({"a": 1000, "b": 1000}, {"a": 90, "b": 50})[2])
        self.assertIn("Version B won", verdict({"a": 1000, "b": 1000}, {"a": 50, "b": 90})[2])

    def test_a_small_difference_is_called_chance(self):
        _, p, text = verdict({"a": 200, "b": 200}, {"a": 12, "b": 10})
        self.assertGreater(p, 0.05)
        self.assertIn("could be chance", text)

    def test_no_leads_and_impossible_counts(self):
        self.assertIn("converted the same", verdict({"a": 200, "b": 200}, {"a": 0, "b": 0})[2])
        self.assertIn("check the data", verdict({"a": 200, "b": 200}, {"a": 201, "b": 0})[2])


if __name__ == "__main__":
    unittest.main()
