"""circuit_significance with an optional margin: are both samples large enough?"""

import asyncio
import json
import unittest
from pathlib import Path

from quantum_mcp import circuit_api as api
from test_circuit_compare_histograms import _call, _have_client

ROOT = Path(__file__).resolve().parents[1]
SMALL = {"00": 50, "11": 50}      # 100 shots
LARGE = {"00": 200, "11": 200}    # 400 shots


class SignificanceMarginTests(unittest.TestCase):
    def test_hand_oracle_negatives_and_regression(self):
        # margin 0.1 -> 97 shots (hand: 1.96^2*0.25/0.01 = 96.04); 100 and 400 both suffice
        ok = api.circuit_significance(SMALL, LARGE, "0.95", 0.1)["sample_size_check"]
        self.assertEqual((ok["shots_needed_each"], ok["first_sufficient"], ok["second_sufficient"]),
                         (97, True, True))
        # margin 0.05 -> 385: only the 400-shot sample suffices
        c = api.circuit_significance(SMALL, LARGE, "0.95", 0.05)["sample_size_check"]
        self.assertEqual((c["shots_needed_each"], c["first_sufficient"], c["second_sufficient"]),
                         (385, False, True))
        # without margin the output is exactly as before: no new key
        self.assertNotIn("sample_size_check", api.circuit_significance(SMALL, LARGE))
        self.assertEqual(api.circuit_significance(SMALL, LARGE)["totals"], {"first": 100, "second": 400})
        for bad in (0, -0.1, 0.6, True, "0.1", float("nan")):
            with self.subTest(margin=bad), self.assertRaises(ValueError):
                api.circuit_significance(SMALL, LARGE, "0.95", bad)


@unittest.skipUnless(_have_client(), "falta mcp o su cliente stdio en este interprete")
class SignificanceMarginMcpTests(unittest.TestCase):
    def test_por_mcp_uso_significance_margin(self):
        args = {"first": SMALL, "second": LARGE, "margin": 0.05}
        _, err, text = asyncio.run(_call("circuit_significance", args))
        self.assertFalse(err, text)
        check = json.loads(text)["sample_size_check"]
        self.assertEqual((check["shots_needed_each"], check["first_sufficient"],
                          check["second_sufficient"]), (385, False, True))
        _, err, text = asyncio.run(_call("circuit_significance", {**args, "margin": 0}))
        self.assertTrue(err)
        self.assertNotIn(str(ROOT), text)


if __name__ == "__main__":
    unittest.main()
