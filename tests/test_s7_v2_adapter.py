import itertools
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "research" / "supplementary_validation" / "s7" / "v2"
sys.path.insert(0, str(V2))

from research.original_objective import policy_engine as pe
from research.supplementary_validation.s7.v2.task_zone_v2 import (
    directed_edges_from_state,
    task_zone_v2,
)
from s7_external_runner_v2 import POLICIES, TASKS, canon, evaluation_stage, selected_action, sha, sha_value, validate_sealed_recommendations
import s7_external_runner_v2 as runner
from s7_v2_resource_supervisor import main as supervisor_main


class S7V2AdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        runner.CONTRACT = ROOT / "research" / "supplementary_validation" / "s7" / "RESEARCH_S7_CONTRACT.json"

    def _sealed_recommendations(self):
        c = {"g0_count": 1, "run_id": "fixture", "attempt_id": "fixture-attempt"}
        rows = [
            {"station": station, "g0_id": sid, "budget": budget, "policy_id": policy}
            for station, sid in (("Station2", 1), ("Station3", 2))
            for budget in range(5)
            for policy in POLICIES
        ]
        obj = {
            "run_id": "fixture",
            "attempt_id": "fixture-attempt",
            "contract_sha256": sha(runner.CONTRACT),
            "recommendations": rows,
            "recommendation_count": len(rows),
            "g0_graph_hashes": {"Station2:1": "a", "Station3:2": "b"},
            "outcomes_read": False,
        }
        obj["content_sha256"] = sha_value(obj)
        return c, obj

    def test_evaluator_requires_complete_durable_recommendation_seal(self):
        c, sealed = self._sealed_recommendations()
        partial = {"status": "RECOMMENDATION_PARTIAL", "completed_g0": 1, "completed_recommendations": 60}
        with self.assertRaisesRegex(ValueError, "blocked"):
            validate_sealed_recommendations(sealed, partial, c)
        complete = {"status": "RECOMMENDATION_COMPLETE", "completed_g0": 2, "completed_recommendations": 120}
        self.assertEqual(validate_sealed_recommendations(sealed, complete, c), (2, 120))

    def test_evaluator_rejects_duplicate_or_tampered_grid(self):
        c, sealed = self._sealed_recommendations()
        complete = {"status": "RECOMMENDATION_COMPLETE", "completed_g0": 2, "completed_recommendations": 120}
        sealed["recommendations"][-1] = dict(sealed["recommendations"][0])
        sealed["content_sha256"] = sha_value(sealed)
        with self.assertRaisesRegex(ValueError, "duplicates"):
            validate_sealed_recommendations(sealed, complete, c)

    def test_small_recommendation_to_seal_to_evaluation_pipeline(self):
        class Graph:
            number_of_edges = 1
        class Model:
            nodes = ["Station2_mp_13", "Station2_mp_33", "Station3_mp_43", "Station3_mp_45"]
            graph = Graph()

        with tempfile.TemporaryDirectory() as td:
            root = Path(td); private = root / "private"; public = root / "public"
            private.mkdir(); public.mkdir()
            contract = root / "contract.json"; contract.write_text('{"fixture":true}\n', encoding="utf-8")
            runner.CONTRACT = contract
            train = pd.DataFrame({name: np.arange(8, dtype=float) for name in Model.nodes})
            train_path = private / "training.csv"; train.to_csv(train_path, index=False, float_format="%.17g", lineterminator="\n")
            numeric_hash = hashlib.sha256(train.to_numpy(float).tobytes(order="C")).hexdigest()
            actions = [0., 1., 2., 3., 4.]
            settings = {
                "Station2": {"x": TASKS["Station2"][0], "y": TASKS["Station2"][1], "target": 2., "scale": 1., "actions": actions},
                "Station3": {"x": TASKS["Station3"][0], "y": TASKS["Station3"][1], "target": 2., "scale": 1., "actions": actions},
            }
            rows = []
            hashes = {}
            for station, cfg in settings.items():
                sid = 1 if station == "Station2" else 2
                hashes[f"{station}:{sid}"] = f"g{sid}"
                for budget in range(5):
                    for policy in POLICIES:
                        rows.append({"station": station, "g0_id": sid, "budget": budget, "policy_id": policy, "action": 2., "edit_count": 0, "unused_budget": budget})
            c = {"g0_count": 1, "run_id": "fixture", "attempt_id": "fixture-attempt", "classification": "CONDITIONAL_EXTERNAL_FIXTURE", "fit_seed": 1, "training_rows": 8, "response_rows_per_action": 8, "bootstrap_replicates": 12, "bootstrap_seed": 7, "resource_limits": {}}
            rec = {"run_id": c["run_id"], "attempt_id": c["attempt_id"], "classification": c["classification"], "contract_sha256": sha(contract), "training_sha256": sha(train_path), "training_numeric_sha256": numeric_hash, "training_rows": len(train), "node_count": len(Model.nodes), "task_settings": settings, "g0_graph_hashes": hashes, "recommendations": rows, "recommendation_count": len(rows), "outcomes_read": False}
            rec["content_sha256"] = sha_value(rec)
            rec_path = private / "recommendations.json"; rec_path.write_text(json.dumps(rec, sort_keys=True, indent=2) + "\n", encoding="utf-8")
            (private / "run_state.json").write_text(json.dumps({"status": "RECOMMENDATION_COMPLETE", "completed_g0": 2, "completed_recommendations": 120}), encoding="utf-8")
            (private / "generation_manifest.json").write_text(json.dumps({"g0_records": [{"station": s, "g0_id": 1 if s == "Station2" else 2, "initial_task_error_count": 1, "initial_legal_m4_candidate_count": 1} for s in settings]}), encoding="utf-8")
            c.update({"seed_namespace": "fixture", "response_rows_per_action": 8, "bootstrap_replicates": 12})
            lock = {"execution_code_commit": "fixture"}
            def fake_fit(*_args): return Model(), None, 0.01
            def fake_sample(_model, x, value, size, rng, smoothed):
                result = pd.DataFrame({name: np.zeros(size) for name in Model.nodes})
                result[x] = np.repeat(value, size)
                for y_name in (TASKS["Station2"][1], TASKS["Station3"][1]): result[y_name] = rng.normal(2., .5, size)
                return result
            args = SimpleNamespace(private_root=private, public_output=public, source_root=root)
            with patch.object(runner, "fit_model", side_effect=fake_fit), patch("research.external_validation.semisynthetic_adapter.float_hard_do_adapter.sample_hard_do", side_effect=fake_sample):
                evaluation_stage(args, c, lock)
            self.assertEqual(len(list((private / "response_vectors").glob("*_action_*.npy"))), 10)
            self.assertEqual(len(pd.read_csv(public / "environment_policy_budget_aggregates.csv")), 2 * 5 * len(POLICIES))
            self.assertIn("mean_difference", pd.read_csv(public / "environment_paired_contrasts.csv").columns)

    def test_task_zone_matches_frozen_engine_for_all_four_node_dags(self):
        nodes = ("A", "B", "C", "D")
        pairs = list(itertools.combinations(nodes, 2))
        checked = 0
        for states in itertools.product((0, 1, 2), repeat=len(pairs)):
            edges = []
            for (u, v), state in zip(pairs, states):
                if state == 1:
                    edges.append((u, v))
                elif state == 2:
                    edges.append((v, u))
            try:
                truth = pe.state(edges)
            except ValueError:
                continue
            for action, target in itertools.permutations(nodes, 2):
                self.assertEqual(task_zone_v2(truth, action, target), pe.task_zone(truth, action, target))
                checked += 1
        self.assertGreater(checked, 4000)

    def test_unresolved_pairs_are_not_sent_to_learner(self):
        state = pe.state([("Z", "A"), ("A", "Y")], unresolved=[("Q", "Z")])
        self.assertEqual(directed_edges_from_state(state), [("A", "Y"), ("Z", "A")])

    def test_direct_script_import_adds_repository_root_outside_checkout_cwd(self):
        script = V2 / "s7_external_runner_v2.py"
        command = [sys.executable, "-c", "import runpy,sys; runpy.run_path(sys.argv[1],run_name='s7_import_check'); print(sys.path[0])", str(script)]
        with tempfile.TemporaryDirectory() as td:
            result = subprocess.run(command, cwd=td, check=True, capture_output=True, text=True)
        self.assertEqual(Path(result.stdout.strip()).resolve(), ROOT.resolve())

    def test_supervisor_does_not_precreate_new_private_root(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            private = base / "new-private-run"
            runner_script = base / "runner.py"
            runner_script.write_text(
                "import pathlib,sys; p=pathlib.Path(sys.argv[sys.argv.index('--private-root')+1]); "
                "assert not p.exists(); p.mkdir(parents=True); (p/'started').write_text('ok')\n",
                encoding="utf-8",
            )
            lock = base / "lock.json"; lock.write_text("{}\n", encoding="utf-8")
            contract = base / "contract.json"; contract.write_text("{}\n", encoding="utf-8")
            source = base / "source"; source.mkdir()
            public = base / "public"
            argv = [
                "s7_v2_resource_supervisor.py", "--stage", "recommendation",
                "--python", sys.executable, "--runner", str(runner_script),
                "--lock", str(lock), "--contract", str(contract), "--lock-sha256", "fixture",
                "--source-root", str(source), "--private-root", str(private),
                "--public-output", str(public), "--wall-cap-seconds", "30",
                "--rss-cap-bytes", str(4 * 1024**3), "--poll-seconds", "0.1",
            ]
            with patch("sys.argv", argv):
                supervisor_main()
            self.assertEqual((private / "started").read_text(encoding="utf-8"), "ok")
            self.assertTrue((private / "resource_report.json").exists())

    def test_actual_ridge_recommendation_uses_oriented_edges(self):
        rng = np.random.default_rng(19)
        z = rng.normal(size=256)
        a = 0.85 * z + rng.normal(scale=0.2, size=256)
        y = 0.75 * a + rng.normal(scale=0.2, size=256)
        train = pd.DataFrame({"A": a, "Y": y, "Z": z})
        state = pe.state([("Z", "A"), ("A", "Y")])
        actual = selected_action(train, ["A", "Y", "Z"], state, "Z", "Y", [-1.0, 0.0, 1.0], 1.0, 1.0)

        sys.path[:0] = [str(ROOT), str(ROOT / "src")]
        from integrated_pilot import fit_model
        from decision_mvp import static_mean_response

        direct = fit_model(train[["A", "Y", "Z"]].to_numpy(float), ["A", "Y", "Z"], {("Z", "A"), ("A", "Y")}, 1.0)
        manual = min(
            [-1.0, 0.0, 1.0],
            key=lambda action: (((static_mean_response(direct, "Z", action)["Y"] - 1.0) / 1.0) ** 2, abs(action), action),
        )
        self.assertEqual(actual, manual)
        equations = {row["target"]: row for row in direct["equations"]}
        self.assertEqual([p["source"] for p in equations["A"]["parents"]], ["Z"])
        self.assertEqual([p["source"] for p in equations["Y"]["parents"]], ["A"])


if __name__ == "__main__":
    unittest.main()
