"""Bounded three-node DRF/RDS checkpoint round-trip; creates no S7 study unit."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd


class ThreeNodeChainGraph:
    def __init__(self):
        self.graph = nx.DiGraph([("X", "Y"), ("Y", "Z")])
        self.nodes = list(self.graph.nodes)

    def parents(self, of_node):
        return list(self.graph.predecessors(of_node))


def run(source_root: Path, data_csv: Path, result_path: Path) -> dict:
    sys.path.insert(0, str(source_root))
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
    from causalAssembly.models_dag import ProductionLineGraph
    from causalAssembly.drf_fitting import fit_drf
    from research.external_validation.semisynthetic_adapter.float_hard_do_adapter import sample_hard_do
    from rpy2.robjects import r
    from research.supplementary_validation.s7.v4.drf_checkpoint_v4 import (
        fit_drf_checkpointed_v4, prepare_shared_generator_v4,
    )

    raw = nx.DiGraph([("X", "Y"), ("Y", "Z")])
    model_cont = ProductionLineGraph.from_nx(raw, cell_mapper={"Dev": ["X", "Y", "Z"]})
    model_resume = ProductionLineGraph.from_nx(raw, cell_mapper={"Dev": ["X", "Y", "Z"]})
    src = pd.read_csv(data_csv).iloc[:128, :3].copy()
    src.columns = ["Dev_X", "Dev_Y", "Dev_Z"]
    identity = {"source_commit": "8da3729e6383f0e1cbe7740bb6ab7ac4977ac7f9",
                "data_sha256": __import__("hashlib").sha256(data_csv.read_bytes()).hexdigest(),
                "fixture_rows": len(src), "fixture_only": True}

    with tempfile.TemporaryDirectory(prefix="s7-drf-checkpoint-v3-") as tmp:
        root = Path(tmp)
        r("set.seed(271828)")
        continuous, _ = fit_drf_checkpointed_v4(model_cont, src, root / "continuous",
                                              source_identity=identity, fit_seed=271828)

        r("set.seed(271828)")

        def stop_after_root(record):
            if record["index"] == 1:
                raise RuntimeError("intentional fixture interruption after conditional checkpoint")

        try:
            fit_drf_checkpointed_v4(model_resume, src, root / "resumed",
                                 source_identity=identity, fit_seed=271828, progress=stop_after_root)
        except RuntimeError as exc:
            if str(exc) != "intentional fixture interruption after conditional checkpoint":
                raise
        else:
            raise AssertionError("fixture interruption did not occur")
        restored, manifest = fit_drf_checkpointed_v4(model_resume, src, root / "resumed",
                                                  source_identity=identity, fit_seed=271828, resume=True)

        model_cont.drf = continuous
        model_resume.drf = restored
        model_cont.random_state = np.random.default_rng(98765)
        model_resume.random_state = np.random.default_rng(98765)
        sampled_cont = model_cont.sample_from_drf(size=32, smoothed=True)
        sampled_resume = model_resume.sample_from_drf(size=32, smoothed=True)
        if not np.array_equal(sampled_cont.to_numpy(float), sampled_resume.to_numpy(float)):
            raise AssertionError("same-seed training sample differs after checkpoint restore")
        if not isinstance(model_cont.drf, dict):
            raise AssertionError("disk-backed mechanisms do not satisfy hard-do adapter dict interface")
        intervention = sample_hard_do(model_cont, "Dev_X", float(src["Dev_X"].median()),
                                      size=8, rng=np.random.default_rng(555), smoothed=True)
        if len(intervention) != 8 or not np.all(intervention["Dev_X"].to_numpy(float) == src["Dev_X"].median()):
            raise AssertionError("hard-do adapter compatibility fixture failed")

        model_original = ProductionLineGraph.from_nx(raw, cell_mapper={"Dev": ["X", "Y", "Z"]})
        r("set.seed(271828)")
        model_original.drf = fit_drf(model_original, data=src.loc[:, list(model_original.nodes)])
        model_original.random_state = np.random.default_rng(98765)
        model_cont.random_state = np.random.default_rng(98765)
        original_sample = model_original.sample_from_drf(size=32, smoothed=True)
        checkpoint_sample = model_cont.sample_from_drf(size=32, smoothed=True)
        original_fit_exact = np.array_equal(original_sample.to_numpy(float), checkpoint_sample.to_numpy(float))
        if not original_fit_exact:
            raise AssertionError("pinned causalAssembly fit_drf and v4 checkpoint sample differ")

        for node in ("Dev_Y", "Dev_Z"):
            parents = ["Dev_X"] if node == "Dev_Y" else ["Dev_Y"]
            node_test = src.loc[:, parents].iloc[:8].copy()
            pred_cont = continuous[node].produce_sample(node_test, np.random.default_rng(1234), n=1)
            pred_resume = restored[node].produce_sample(node_test, np.random.default_rng(1234), n=1)
            if not np.array_equal(pred_cont, pred_resume):
                raise AssertionError(f"DRF produce_sample differs after RDS restore for {node}")

        # Model the separate recommendation/evaluation stage boundary: both
        # stages reload the same node archive and hash-locked training frame.
        shared_a = ProductionLineGraph.from_nx(raw, cell_mapper={"Dev": ["X", "Y", "Z"]})
        shared_b = ProductionLineGraph.from_nx(raw, cell_mapper={"Dev": ["X", "Y", "Z"]})
        shared_root = root / "shared"
        r("set.seed(271828)")
        shared_a, shared_train, shared_manifest = prepare_shared_generator_v4(
            shared_a, src, shared_root, fit_seed=271828, training_seed=98765,
            training_rows=32, source_identity=identity, environment_identity={"fixture": "R 4.5.3 / DRF 1.3.1"},
        )
        shared_b, shared_train_reloaded, second_manifest = prepare_shared_generator_v4(
            shared_b, src, shared_root, fit_seed=271828, training_seed=98765,
            training_rows=32, source_identity=identity, environment_identity={"fixture": "R 4.5.3 / DRF 1.3.1"}, resume=True,
        )
        if not np.array_equal(shared_train.to_numpy(float), shared_train_reloaded.to_numpy(float)):
            raise AssertionError("shared-stage training CSV changed across reload")
        if shared_manifest["training_csv_sha256"] != second_manifest["training_csv_sha256"]:
            raise AssertionError("shared-stage training CSV digest changed")
        shared_a.random_state = np.random.default_rng(98765)
        parent_sample = shared_a.sample_from_drf(size=32, smoothed=True).to_numpy(float)
        expected_path = root / "separate_process_expected.npy"
        np.save(expected_path, parent_sample, allow_pickle=False)
        child_output = root / "separate_process_sample.npy"
        child_meta = root / "separate_process_result.json"
        child_cmd = [sys.executable, str(Path(__file__).resolve()), "--restore-child",
                     "--source-root", str(source_root), "--data-csv", str(data_csv),
                     "--cache-root", str(shared_root), "--expected-sample", str(expected_path),
                     "--output-sample", str(child_output), "--result", str(child_meta)]
        subprocess.run(child_cmd, check=True, capture_output=True, text=True)
        child_result = json.loads(child_meta.read_text())
        if not np.array_equal(np.load(child_output, allow_pickle=False), parent_sample):
            raise AssertionError("separate-process RDS restore changed generated sample")

        tampered_root = root / "tampered_generation"
        shutil.copytree(shared_root, tampered_root)
        generation_path = tampered_root / "generation_manifest.json"
        generation = json.loads(generation_path.read_text())
        generation["fit_manifest_sha256"] = "0" * 64
        generation_path.write_text(json.dumps(generation, indent=2, sort_keys=True) + "\n")
        tampered_model = ProductionLineGraph.from_nx(raw, cell_mapper={"Dev": ["X", "Y", "Z"]})
        manifest_rejected = False
        try:
            prepare_shared_generator_v4(
                tampered_model, src, tampered_root, fit_seed=271828, training_seed=98765,
                training_rows=32, source_identity=identity,
                environment_identity={"fixture": "R 4.5.3 / DRF 1.3.1"}, resume=True,
            )
        except ValueError as exc:
            manifest_rejected = "fit manifest hash mismatch" in str(exc)
        if not manifest_rejected:
            raise AssertionError("tampered generation manifest was not rejected")
        fit_manifest = json.loads((shared_root / "fitted_nodes" / "fit_manifest.json").read_text())
        conditional_records = [r for r in fit_manifest["node_records"] if r["model_type"] == "drf"]

        result = {
            "schema": "S7_DRF_CHECKPOINT_RUNTIME_V4",
            "status": "PASS",
            "classification": "technical three-node fixture; not a study cohort or S7 pilot",
            "source_commit": identity["source_commit"],
            "fixture_rows_reused_from_existing_public_source": len(src),
            "nodes": 3,
            "interrupted_after_node": "Dev_Y (conditional DRF fitted)",
            "conditional_drf_fit_parameters": {"num_trees": 2000, "min_node_size": 15,
                                                  "splitting_rule": "FourierMMD"},
            "interrupted_after_root_then_resumed": True,
            "node_order": manifest["completed_nodes"],
            "conditional_nodes_tested": [r["node"] for r in conditional_records],
            "training_sample_exact_match": True,
            "hard_do_adapter_compatible": True,
            "pinned_fit_drf_sample_exact_match": original_fit_exact,
            "rds_loaded_conditional_sampling_exact_match": True,
            "shared_training_frame_reload_hash_match": True,
            "shared_stage_drf_refits_on_reload": False,
            "separate_process_rds_restore_exact_match": child_result["sample_exact_match"],
            "separate_process_fit_manifest_unchanged": child_result["fit_manifest_unchanged"],
            "tampered_fit_manifest_rejected": manifest_rejected,
            "fixture_conditional_node_fit_seconds": [r["elapsed_seconds"] for r in conditional_records],
            "fixture_conditional_node_rss_after_fit_bytes": [
                r["process_tree_rss_bytes_after_fit"] for r in conditional_records
            ],
            "recommendations_or_intervention_evaluator": "NOT_RUN",
        }
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result


def restore_child(source_root: Path, data_csv: Path, cache_root: Path,
                  expected_sample: Path, output_sample: Path, result_path: Path) -> dict:
    sys.path.insert(0, str(source_root))
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
    from causalAssembly.models_dag import ProductionLineGraph
    from research.supplementary_validation.s7.v4.drf_checkpoint_v4 import prepare_shared_generator_v4
    raw = nx.DiGraph([("X", "Y"), ("Y", "Z")])
    model = ProductionLineGraph.from_nx(raw, cell_mapper={"Dev": ["X", "Y", "Z"]})
    src = pd.read_csv(data_csv).iloc[:128, :3].copy()
    src.columns = ["Dev_X", "Dev_Y", "Dev_Z"]
    identity = {"source_commit": "8da3729e6383f0e1cbe7740bb6ab7ac4977ac7f9",
                "data_sha256": hashlib.sha256(data_csv.read_bytes()).hexdigest(),
                "fixture_rows": len(src), "fixture_only": True}
    env = {"fixture": "R 4.5.3 / DRF 1.3.1"}
    fit_manifest = cache_root / "fitted_nodes/fit_manifest.json"
    before = hashlib.sha256(fit_manifest.read_bytes()).hexdigest()
    model, _, generation = prepare_shared_generator_v4(
        model, src, cache_root, fit_seed=271828, training_seed=98765,
        training_rows=32, source_identity=identity, environment_identity=env, resume=True,
    )
    model.random_state = np.random.default_rng(98765)
    sampled = model.sample_from_drf(size=32, smoothed=True).to_numpy(float)
    after = hashlib.sha256(fit_manifest.read_bytes()).hexdigest()
    matches = np.array_equal(sampled, np.load(expected_sample, allow_pickle=False))
    if not matches or before != after:
        raise AssertionError("separate-process checkpoint restore failed exactness or refit guard")
    np.save(output_sample, sampled, allow_pickle=False)
    result = {"status": "PASS", "sample_exact_match": matches,
              "fit_manifest_unchanged": before == after,
              "fit_manifest_sha256": after,
              "training_csv_sha256": generation["training_csv_sha256"],
              "conditional_rds_count": sum(r["model_type"] == "drf" for r in
                                           json.loads(fit_manifest.read_text())["node_records"])}
    result_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--restore-child", action="store_true")
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--data-csv", required=True, type=Path)
    parser.add_argument("--result", required=True, type=Path)
    parser.add_argument("--cache-root", type=Path)
    parser.add_argument("--expected-sample", type=Path)
    parser.add_argument("--output-sample", type=Path)
    args = parser.parse_args()
    if args.restore_child:
        print(json.dumps(restore_child(args.source_root, args.data_csv, args.cache_root,
                                       args.expected_sample, args.output_sample, args.result), indent=2))
    else:
        print(json.dumps(run(args.source_root, args.data_csv, args.result), indent=2))
