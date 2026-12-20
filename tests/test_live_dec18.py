"""Live check against the real sites: the run for 18 Dec 2026 must find every
item the first hand-made digest had. Skipped unless LIVE=1, since it needs the
network and the pages change over time.

    LIVE=1 python3 -m unittest tests.test_live_dec18 -v
"""
import os
import re
import unittest
from datetime import date

from digest import collect

# (label, regex over "title | summary | url" of one item)
EXPECTED = [
    ("Claude Conjectures", r"claude conjectures"),
    ("Claude Quick Write", r"quick ?write"),
    ("Claude Code 2.1.349 (MCP event subscriptions)", r"2\.1\.349.*mcp|mcp.*2\.1\.349"),
    ("Anthropic $17B chip financing", r"\$17 ?(b\b|billion)"),
    ("HF Nemotron agent handoff tutorial", r"nemotron.*handoff|handoff.*nemotron"),
    ("Perplexity for Engineering", r"perplexity for engineering|perplexity\b.*\bengineering"),
    ("Mistral 5 Nano/Flash", r"mistral 5\.? (nano|flash)|mistral 5 flash|mistral-5"),
    ("AI Engineer: AI agents are just distributed systems now", r"hD9-V56FNRI"),
    ("Thinking Machines Inkling", r"inkling"),
    ("Google EmbeddingGemma for Biomedicine", r"embeddinggemma for biomedicine|embeddinggemma-biomed"),
    ("Anthropic Rattle repo (Rattle/AnTT)", r"github\.com/anthropics/rattle"),
]


def find_expected(result):
    rows = ["%s | %s | %s" % (i["title"], i.get("summary", ""), i["url"])
            for i in result["items"] + result["talk_picks"]]
    found = {}
    for label, pat in EXPECTED:
        rx = re.compile(pat, re.I)
        found[label] = [r for r in rows if rx.search(r)]
    return found


@unittest.skipUnless(os.environ.get("LIVE") == "1", "set LIVE=1 to run against the real sites")
class LiveDec18(unittest.TestCase):
    def test_all_expected_items_found(self):
        # 3-day window: the first digest covered news from 16-18 Dec.
        result = collect.collect(date(2026, 12, 18), days=3, seen={})
        found = find_expected(result)
        for label, rows in found.items():
            print("%-55s %s" % (label, rows[0][:110] if rows else "MISSING"))
        missing = [k for k, v in found.items() if not v]
        self.assertEqual(missing, [], "missing: %s; failed sources: %s" % (missing, result["errors"]))


if __name__ == "__main__":
    unittest.main()
