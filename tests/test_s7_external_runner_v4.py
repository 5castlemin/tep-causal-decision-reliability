from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from research.supplementary_validation.s7.v4.s7_external_runner_v4 import (
    _bind_run_training,
    _lossless_training_csv_reader,
)
from research.supplementary_validation.s7.v2.s7_external_runner_v2 import sha
from research.supplementary_validation.s7.v4 import s7_v4_resource_supervisor


class SharedGeneratorBindingTests(unittest.TestCase):
    def test_pilot_and_production_roots_receive_same_sealed_training_frame(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            generator = root / "generator"
            (generator / "fitted_nodes").mkdir(parents=True)
            training = generator / "training.csv"
            training.write_bytes(b"X,Y\n1.0,2.0\n")
            fit_manifest = generator / "fitted_nodes/fit_manifest.json"
            fit_manifest.write_text(json.dumps({"node_records": [{"elapsed_seconds": 3.0}], "status": "COMPLETE"}))
            generation = {
                "fit_manifest_sha256": sha(fit_manifest),
                "training_csv_sha256": sha(training),
                "training_numeric_sha256": "a" * 64,
                "model_archive_sha256": "b" * 64,
                "node_order": ["X", "Y"], "training_rows": 1,
            }
            (generator / "generation_manifest.json").write_text(json.dumps(generation))
            lock_path = root / "lock.json"
            contract_path = root / "contract.json"
            lock = {"execution_code_commit": "code-sha"}
            lock_path.write_text(json.dumps(lock))
            contract_path.write_text("{}")
            contract = {"run_id": "pilot", "attempt_id": "pilot-01"}

            pilot_root = root / "pilot"
            _bind_run_training(generator, pilot_root, contract, lock, lock_path, contract_path)
            self.assertEqual(sha(pilot_root / "training.csv"), sha(training))

            production_contract = {"run_id": "production", "attempt_id": "production-01"}
            production_root = root / "production"
            _bind_run_training(generator, production_root, production_contract, lock, lock_path, contract_path)
            self.assertEqual(sha(production_root / "training.csv"), sha(training))
            self.assertEqual(sha(pilot_root / "training.csv"), sha(production_root / "training.csv"))
            self.assertEqual(json.loads((pilot_root / "run_state.json").read_text())["model_archive_sha256"],
                             generation["model_archive_sha256"])

    def test_existing_run_training_corruption_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            generator = root / "generator"
            (generator / "fitted_nodes").mkdir(parents=True)
            training = generator / "training.csv"
            training.write_bytes(b"X,Y\n1.0,2.0\n")
            fit_manifest = generator / "fitted_nodes/fit_manifest.json"
            fit_manifest.write_text(json.dumps({"node_records": [], "status": "COMPLETE"}))
            generation = {"fit_manifest_sha256": sha(fit_manifest), "training_csv_sha256": sha(training),
                          "training_numeric_sha256": "a" * 64, "model_archive_sha256": "b" * 64,
                          "node_order": ["X", "Y"], "training_rows": 1}
            (generator / "generation_manifest.json").write_text(json.dumps(generation))
            lock_path, contract_path = root / "lock.json", root / "contract.json"
            lock_path.write_text("{}")
            contract_path.write_text("{}")
            run_root = root / "run"
            contract = {"run_id": "run", "attempt_id": "attempt"}
            _bind_run_training(generator, run_root, contract, {"execution_code_commit": "code-sha"}, lock_path, contract_path)
            (run_root / "training.csv").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "differs from sealed"):
                _bind_run_training(generator, run_root, contract, {"execution_code_commit": "code-sha"}, lock_path, contract_path)


class WindowsSupervisorPathTests(unittest.TestCase):
    def test_disk_usage_receives_string_paths(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            runner = root / "noop.py"
            runner.write_text("pass\n", encoding="utf-8")
            observed = []
            import psutil
            disk_usage = psutil.disk_usage

            def checked_disk_usage(path):
                self.assertIsInstance(path, str)
                observed.append(path)
                return disk_usage(path)

            args = [
                "supervisor", "--stage", "INITIALIZATION", "--python", sys.executable,
                "--runner", str(runner), "--lock", str(root / "lock.json"),
                "--contract", str(root / "contract.json"), "--lock-sha256", "0" * 64,
                "--source-root", str(root), "--generator-root", str(root / "generator"),
                "--private-root", str(root / "telemetry"), "--public-output", str(root / "output"),
                "--ledger", str(root / "ledger.json"), "--stage-cap-seconds", "10",
                "--total-cap-seconds", "20", "--rss-cap-bytes", str(4 * 1024**3),
            ]
            with patch.object(sys, "argv", args), patch.object(psutil, "disk_usage", side_effect=checked_disk_usage):
                s7_v4_resource_supervisor.main()
            self.assertEqual(len(observed), 2)


class TrainingCsvPrecisionTests(unittest.TestCase):
    def test_sealed_training_csv_round_trips_float64_exactly(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            train_path = root / "training.csv"
            original = np.array([[0.00018245039143167474, 55682.339999999997],
                                 [0.0036618326225535311, -0.0011107220010115485]], dtype=np.float64)
            pd.DataFrame(original, columns=["X", "Y"]).to_csv(
                train_path, index=False, lineterminator="\n", float_format="%.17g")
            with _lossless_training_csv_reader(train_path):
                restored = pd.read_csv(train_path).to_numpy(dtype=np.float64)
            self.assertTrue(np.array_equal(original, restored))
            self.assertEqual(original.tobytes(order="C"), restored.tobytes(order="C"))


if __name__ == "__main__":
    unittest.main()
