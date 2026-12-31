import unittest
from pair_model import oracle, decode, decision_summary, SHOTS
from ibm_open import select_open


class Contracts(unittest.TestCase):
    def test_decision_summary(self):
        pairs = [dict(score=i, sites=[0, 1]) for i in range(28)]
        for counts, raw, modes, gaps in [
            ({"10011": 512, "11011": 512}, [19, 27], [19, 27], [8, 0]),
            ({"11111": 900, "10011": 100, "11011": 24}, [31], [19], [8]),
            ({"11111": 1024}, [31], [], []),
        ]:
            sample = decode(counts, pairs, [1/32]*32)
            summary = decision_summary(sample, pairs)
            self.assertEqual(summary["raw_mode_indices"], raw)
            self.assertEqual([m["index"] for m in summary["valid_modes"]], modes)
            self.assertEqual([m["gap"] for m in summary["valid_modes"]], gaps)
            self.assertEqual(summary["best_gap"], 0 if modes else None)
            for m in summary["valid_modes"]:
                self.assertEqual(m["rate"], m["count"]/SHOTS)
            self.assertEqual(summary["invalid"], counts.get("11111", 0))
            self.assertEqual(sample, decode(counts, pairs, [1/32]*32))

    def test_overlap_threshold_null_ties(self):
        data = dict(threshold_m=1200, sites=[dict(id=i) for i in range(8)],
                    schools=[dict(id="A", distances_m=[1200, 100, 1200.001] + [None]*5),
                             dict(id="B", distances_m=[None, None, 200]+[None]*5),
                             dict(id="C", distances_m=[None]*8)])
        pairs = oracle(data)
        self.assertEqual(len(pairs), 28)
        self.assertEqual(pairs[0]["covered"], ["A"])
        self.assertEqual([p["sites"] for p in pairs if p["score"] == 2], [[0, 2], [1, 2]])
        data["schools"][0]["distances_m"][0] = -1
        with self.assertRaises(ValueError):
            oracle(data)

    def test_invalid_states_not_discarded(self):
        pairs = [dict(score=i, sites=[0, 1]) for i in range(28)]
        result = decode({"11111": SHOTS - 1, "11011": 1}, pairs, [1/32]*32)
        self.assertEqual((result["optimal"], result["valid"], result["gap"]), (1, 1, 0))
        self.assertIsNone(result["mode_sites"])
        self.assertFalse(result["passes"])
        with self.assertRaises(ValueError):
            decode({"0": SHOTS}, pairs, [1/32]*32)

    def test_paid_wrong_region_missing_and_ambiguous_denied(self):
        ok = dict(crn="test:us-east:example", plan="open", name="open-instance")
        self.assertEqual(select_open([ok]), ok["crn"])
        for cases in ([], [ok, ok], [dict(ok, plan="pay-as-you-go")],
                      [dict(ok, crn="test:eu-de:example")], [dict(ok, name="other")]):
            with self.assertRaises(RuntimeError):
                select_open(cases)
