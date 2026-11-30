from __future__ import annotations

from itertools import combinations
import unittest

from research.original_objective import policy_engine as pe
from research.supplementary_validation.s7.v2 import s7_external_runner_v2 as base
from research.supplementary_validation.s7.v6 import s7_external_runner_v6 as runner
from research.supplementary_validation.s7.v6.s7_policy_acceleration_v6 import (
    install_acceleration,
    structural_sets_fast,
)
from research.within_task_repair_prioritization import s3_analysis as s3


class S7PolicyAccelerationV6Tests(unittest.TestCase):
    def test_v6_runner_imports_accelerator_from_v6_package(self):
        self.assertTrue(callable(runner.run))

    def test_structural_sets_match_legacy_on_all_four_node_ordered_dags(self):
        nodes = ("A", "B", "C", "D")
        possible = tuple(combinations(nodes, 2))
        cfg = pe.Config(fp_rule="A", normalization="fixed_opportunity")
        for mask in range(1 << len(possible)):
            edges = [edge for i, edge in enumerate(possible) if mask & (1 << i)]
            truth = pe.state(edges)
            legacy = s3.structural_sets(truth, "A", "D", cfg)
            fast = structural_sets_fast(s3, pe, truth, "A", "D", cfg)
            self.assertEqual(legacy, fast, (edges, legacy, fast))

    def test_g0_boundary_clears_only_trajectory_caches(self):
        truth = pe.state([("A", "B"), ("B", "C"), ("Z", "A"), ("Z", "C")])
        g0 = pe.state([("B", "A"), ("Z", "A")])
        cfg = pe.Config(fp_rule="A", normalization="fixed_opportunity")
        profile, stats, restore = install_acceleration(pe, s3, base)
        try:
            pe.run(truth, g0, "A", "C", 2, ("M4",), cfg)
            self.assertGreater(stats["trajectory_cache_misses"], 0)
            before_metrics = dict(stats)
            profile.clear_trajectory_caches()
            self.assertEqual(stats["trajectory_cache_g0_boundary_clears"], 1)
            self.assertGreater(stats["trajectory_cache_entries_cleared"], 0)
            # Re-evaluation after eviction must reproduce the frozen result.
            actual = pe.run(truth, g0, "A", "C", 2, ("M4",), cfg)
            expected = pe.run(truth, g0, "A", "C", 2, ("M4",), cfg)
            self.assertEqual(actual["final_hash"], expected["final_hash"])
            self.assertEqual(actual["edits"], expected["edits"])
            self.assertGreater(stats["metrics_cache_hits"], before_metrics["metrics_cache_hits"])
        finally:
            restore()

    def test_structural_sets_keep_intermediate_nodes_outside_task_zone(self):
        cfg = pe.Config(fp_rule="A", normalization="fixed_opportunity")
        truth = pe.state([("X", "H1"), ("H1", "H2"), ("H2", "Y"),
                          ("Z", "X"), ("Z", "Y")])
        self.assertEqual(
            s3.structural_sets(truth, "X", "Y", cfg),
            structural_sets_fast(s3, pe, truth, "X", "Y", cfg),
        )

    def test_budget_trajectories_match_legacy_selectors(self):
        truth = pe.state([("A", "B"), ("B", "C"), ("Z", "A"), ("Z", "C")])
        g0 = pe.state([("B", "A"), ("Z", "A")])
        cfg = pe.Config(fp_rule="A", normalization="fixed_opportunity")
        expected_run = {
            (subset, canonical, budget): pe.run(
                truth, g0, "A", "C", budget, subset, cfg, canonical=canonical
            )
            for subset, canonical in (((), False), (("M4",), False), (pe.METRICS, False),
                                      (pe.METRICS, True))
            for budget in range(5)
        }
        expected_greedy = {
            (metric_set, budget): s3.greedy(truth, g0, "A", "C", cfg, metric_set, budget)
            for metric_set in (("T5",), s3.T)
            for budget in range(5)
        }
        expected_custom = {
            (kind, budget): base.custom_m4(pe, truth, g0, "A", "C", cfg, budget, kind)
            for kind in ("random", "type")
            for budget in range(5)
        }

        profile, stats, restore = install_acceleration(pe, s3, base)
        try:
            for key, expected in expected_run.items():
                subset, canonical, budget = key
                actual = pe.run(truth, g0, "A", "C", budget, subset, cfg, canonical=canonical)
                self.assertEqual(actual["final_hash"], expected["final_hash"], key)
                self.assertEqual(actual["edits"], expected["edits"], key)
                self.assertEqual(actual["total_cost"], expected["total_cost"], key)
                self.assertEqual(actual["unused_budget"], expected["unused_budget"], key)
            for key, expected in expected_greedy.items():
                actual = s3.greedy(truth, g0, "A", "C", cfg, key[0], key[1])
                self.assertEqual(pe.graph_hash(actual[0]), pe.graph_hash(expected[0]), key)
                self.assertEqual(actual[1], expected[1], key)
            for key, expected in expected_custom.items():
                actual = base.custom_m4(pe, truth, g0, "A", "C", cfg, key[1], key[0])
                self.assertEqual(pe.graph_hash(actual[0]), pe.graph_hash(expected[0]), key)
                self.assertEqual(actual[1], expected[1], key)
            self.assertGreater(stats["trajectory_runs_avoided"], 0)
        finally:
            restore()


if __name__ == "__main__":
    unittest.main()


