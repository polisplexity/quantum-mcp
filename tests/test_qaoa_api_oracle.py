"""Independent-oracle checks for the QAOA API helpers (pure Python, no worker process)."""

import unittest

from quantum_mcp import qaoa_api as api


class IndependentOracleTests(unittest.TestCase):
    def test_distribution_matches_kron_matrix_for_nontrivial_angles(self):
        # Oracle: build exp(-i*beta*X) per qubit as an explicit Kronecker matrix and
        # apply it to the cost-phased uniform state (no Hamming-distance shortcut).
        import numpy as np
        from quantum_mcp import coverage
        problem = api.as_case(api.qaoa_example()).problem
        model = coverage.qubo(problem)
        n = len(problem.sites)
        values = [model.value(i) for i in range(2**n)]
        self.assertGreater(len(set(values)), 1)  # the phases are not trivial
        gamma, beta = 0.7, 0.3
        x = np.array([[0, 1], [1, 0]], dtype=complex)
        single = np.cos(beta) * np.eye(2) - 1j * np.sin(beta) * x
        mixer = np.array([[1]], dtype=complex)
        for _ in range(n):
            mixer = np.kron(mixer, single)
        state = np.exp(-1j * gamma * np.array(values)) / np.sqrt(2**n)
        expected = np.abs(mixer @ state)**2
        got = api._distribution(problem, gamma, beta)
        self.assertAlmostEqual(sum(got), 1.0)
        self.assertLess(max(abs(a - b) for a, b in zip(got, expected)), 1e-12)
        # A different angle must give a different distribution (not a constant).
        self.assertGreater(max(abs(a - b) for a, b in zip(got, api._distribution(problem, 0.1, beta))), 1e-6)

    def test_check_times_accepts_consistent_and_rejects_corrupt(self):
        classical = {"exact": 0.1, "greedy": 0.2, "uniform_references": 0.3}
        rows = [{"sampling_s": 0.5}, {"sampling_s": 0.25}]
        sim = {"preparation_s": 1.0, "compilation_s": 2.0, "sampling_s": 0.75, "total_s": 3.75,
               "samples": rows}
        api._check_times(sim, classical)  # valid
        bad = [
            ({**sim, "total_s": 3.0}, classical),                      # parts exceed total
            ({**sim, "sampling_s": 0.7}, classical),                    # rows do not add up
            ({**sim, "preparation_s": True}, classical),                # bool is not a time
            ({**sim, "compilation_s": float("nan")}, classical),
            ({**sim, "total_s": -1}, classical),
            ({**sim, "samples": [{"sampling_s": 0.5}, {"sampling_s": "x"}]}, classical),
            (sim, {**classical, "extra": 0.0}),
            (sim, {"exact": 0.1, "greedy": 0.2}),
            (sim, {**classical, "greedy": 1e9}),
            (sim, []),
        ]
        for i, (s, c) in enumerate(bad):
            with self.subTest(case=i), self.assertRaises(RuntimeError):
                api._check_times(s, c)


if __name__ == "__main__":
    unittest.main()
