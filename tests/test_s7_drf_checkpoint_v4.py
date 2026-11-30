from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd


MODULE_PATH = Path(__file__).parents[1] / "research/supplementary_validation/s7/v4/drf_checkpoint_v4.py"
SPEC = importlib.util.spec_from_file_location("s7_drf_checkpoint_v4", MODULE_PATH)
FIT = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(FIT)


class FakeR:
    fail_next_save = False
    def __init__(self):
        self.seed = [10403, 123]
        self.assignments = {}

    def __call__(self, expression):
        if expression == "RNGkind()":
            return ["Mersenne-Twister", "Inversion", "Rejection"]
        if expression.startswith("set.seed("):
            self.seed = [10403, int(expression[9:-1])]
            return None
        if expression == "as.integer(.Random.seed)":
            return self.seed
        if expression == ".Random.seed <- .s7_checkpoint_seed":
            self.seed = list(self.assignments[".s7_checkpoint_seed"])
            return None
        if expression == "invisible(gc())":
            return None
        raise AssertionError(expression)

    def assign(self, key, value):
        self.assignments[key] = list(value)

    def __getitem__(self, key):
        if key == "saveRDS":
            def save(obj, path):
                if self.fail_next_save:
                    self.fail_next_save = False
                    Path(path).write_bytes(b"partial rds")
                    raise RuntimeError("simulated interruption during RDS write")
                Path(path).write_bytes(json.dumps(obj, sort_keys=True).encode())
            return save
        if key == "readRDS":
            return lambda path: json.loads(Path(path).read_text())
        raise KeyError(key)


class FakeDRF:
    calls = 0

    def __init__(self, **fit_params):
        self.fit_params = fit_params

    def fit(self, X, Y):
        type(self).calls += 1
        fake_r.seed[-1] += 1
        self.X_train = X.copy()
        self.Y_train = Y.copy()
        self.r_fit_object = {"mean": float(Y.mean()), "seed_after_fit": list(fake_r.seed)}


class FakeKDE:
    def __init__(self, values):
        self.values = np.asarray(values).copy()


fake_r = FakeR()


class SimpleGraph:
    def __init__(self):
        self.graph = nx.DiGraph([("X", "Y")])
        self.nodes = list(self.graph.nodes)

    def parents(self, of_node):
        return list(self.graph.predecessors(of_node))


class SimpleChainGraph:
    def __init__(self):
        self.graph = nx.DiGraph([("X", "Y"), ("Y", "Z")])
        self.nodes = list(self.graph.nodes)

    def parents(self, of_node):
        return list(self.graph.predecessors(of_node))


class CheckpointFitterTests(unittest.TestCase):
    def setUp(self):
        FakeDRF.calls = 0
        fake_r.seed = [10403, 123]

    def frame(self):
        return pd.DataFrame({"X": np.linspace(-2, 2, 128), "Y": np.linspace(-1, 3, 128) ** 2})

    def run_fit(self, directory, resume=False, progress=None, frame=None, fit_seed=17):
        return FIT.fit_drf_checkpointed_v4(
            SimpleGraph(), frame if frame is not None else self.frame(), directory,
            source_identity={"commit": "fixture-source", "drf": "fixture"},
            fit_seed=fit_seed, environment_identity={"test": True},
            resume=resume, progress=progress, drf_class=FakeDRF,
            kde_factory=FakeKDE, r_backend=fake_r, int_vector_factory=list,
        )

    def test_interrupted_node_sequence_resumes_from_saved_rng_and_rds(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "resume"

            def interrupt_after_root(record):
                if record["index"] == 0:
                    raise RuntimeError("simulated interruption after durable root checkpoint")

            with self.assertRaisesRegex(RuntimeError, "simulated interruption"):
                self.run_fit(root, progress=interrupt_after_root)
            self.assertTrue((root / "000_X-4b68ab3847.pkl").exists())
            self.assertEqual(FakeDRF.calls, 0)
            resumed, manifest = self.run_fit(root, resume=True)
            self.assertEqual(manifest["completed_nodes"], ["X", "Y"])
            self.assertEqual(FakeDRF.calls, 1)
            self.assertEqual(resumed.materialize("Y").r_fit_object["seed_after_fit"], [10403, 18])
            self.assertTrue((root / "001_Y-18f5384d58.rds").exists())

    def test_complete_checkpoint_reloads_without_refitting_and_checks_training_hash(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "complete"
            first, _ = self.run_fit(root)
            self.assertEqual(FakeDRF.calls, 1)
            restored, manifest = self.run_fit(root, resume=True)
            self.assertEqual(FakeDRF.calls, 1)
            self.assertEqual(first.materialize("Y").r_fit_object, restored.materialize("Y").r_fit_object)
            self.assertEqual(manifest["status"], "COMPLETE")
            changed = self.frame()
            changed.loc[0, "Y"] += 0.01
            with self.assertRaisesRegex(ValueError, "identity mismatch"):
                self.run_fit(root, resume=True, frame=changed)
            with self.assertRaisesRegex(ValueError, "identity mismatch"):
                self.run_fit(root, resume=True, fit_seed=18)

    def test_checkpoint_records_preserve_original_node_and_parent_order(self):
        with tempfile.TemporaryDirectory() as td:
            _, manifest = self.run_fit(Path(td) / "fit")
            records = manifest["node_records"]
            self.assertEqual([r["node"] for r in records], ["X", "Y"])
            self.assertEqual(records[0]["model_type"], "kde")
            self.assertEqual(records[1]["parents"], ["X"])
            self.assertEqual(records[1]["fit_parameters"], FIT.FIT_PARAMS)
            self.assertIn("r_seed_after", records[1])
            self.assertTrue(all(r["artifact_sha256"] for r in records))

    def test_resume_after_conditional_fit_restores_stream_for_next_conditional_node(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "conditional-resume"
            frame = self.frame().assign(Z=np.linspace(3, 5, 128) ** 2)

            def interrupt_after_first_drf(record):
                if record["index"] == 1:
                    raise RuntimeError("interrupt after completed conditional mechanism")

            def run(resume=False, progress=None):
                return FIT.fit_drf_checkpointed_v4(
                    SimpleChainGraph(), frame, root,
                    source_identity={"commit": "fixture-source", "drf": "fixture"},
                    fit_seed=17, environment_identity={"test": True},
                    resume=resume, progress=progress, drf_class=FakeDRF,
                    kde_factory=FakeKDE, r_backend=fake_r, int_vector_factory=list,
                )

            with self.assertRaisesRegex(RuntimeError, "completed conditional"):
                run(progress=interrupt_after_first_drf)
            self.assertEqual(FakeDRF.calls, 1)
            self.assertEqual(fake_r.seed[-1], 18)
            resumed, manifest = run(resume=True)
            self.assertEqual(FakeDRF.calls, 2)
            self.assertEqual(resumed.materialize("Y").r_fit_object["seed_after_fit"], [10403, 18])
            self.assertEqual(resumed.materialize("Z").r_fit_object["seed_after_fit"], [10403, 19])
            self.assertEqual(manifest["completed_nodes"], ["X", "Y", "Z"])

    def test_interrupted_rds_write_is_quarantined_and_refit_from_last_verified_prefix(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "partial-rds"
            fake_r.fail_next_save = True
            with self.assertRaisesRegex(RuntimeError, "during RDS write"):
                self.run_fit(root)
            self.assertTrue((root / "000_X-4b68ab3847.pkl").exists())
            self.assertTrue((root / "active_node.json").exists())
            self.run_fit(root, resume=True)
            quarantine = root / "quarantine"
            self.assertTrue(quarantine.exists())
            self.assertTrue(any(".tmp" in p.name for p in quarantine.iterdir()))
            self.assertTrue((root / "001_Y-18f5384d58.rds").exists())

    def test_corrupt_completed_suffix_is_quarantined_then_refit(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "corrupt-rds"
            self.run_fit(root)
            artifact = root / "001_Y-18f5384d58.rds"
            artifact.write_bytes(b"corrupt")
            before_calls = FakeDRF.calls
            _, manifest = self.run_fit(root, resume=True)
            self.assertEqual(FakeDRF.calls, before_calls + 1)
            self.assertEqual(manifest["completed_nodes"], ["X", "Y"])
            self.assertTrue(any("001_Y" in p.name for p in (root / "quarantine").iterdir()))


if __name__ == "__main__":
    unittest.main()
