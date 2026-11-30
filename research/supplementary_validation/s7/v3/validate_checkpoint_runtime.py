"""Bounded three-node DRF/RDS checkpoint round-trip; creates no S7 study unit."""
from __future__ import annotations

import argparse
import json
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
    import sys
    sys.path.insert(0, str(source_root))
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
    from causalAssembly.models_dag import ProductionLineGraph
    from rpy2.robjects import r
    from research.supplementary_validation.s7.v3.drf_checkpoint_v3 import (
        fit_drf_checkpointed, prepare_shared_generator,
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
        continuous, _ = fit_drf_checkpointed(model_cont, src, root / "continuous",
                                              source_identity=identity)

        r("set.seed(271828)")

        def stop_after_root(record):
            if record["index"] == 1:
                raise RuntimeError("intentional fixture interruption after conditional checkpoint")

        try:
            fit_drf_checkpointed(model_resume, src, root / "resumed",
                                 source_identity=identity, progress=stop_after_root)
        except RuntimeError as exc:
            if str(exc) != "intentional fixture interruption after conditional checkpoint":
                raise
        else:
            raise AssertionError("fixture interruption did not occur")
        restored, manifest = fit_drf_checkpointed(model_resume, src, root / "resumed",
                                                  source_identity=identity, resume=True)

        model_cont.drf = continuous
        model_resume.drf = restored
        model_cont.random_state = np.random.default_rng(98765)
        model_resume.random_state = np.random.default_rng(98765)
        sampled_cont = model_cont.sample_from_drf(size=32, smoothed=True)
        sampled_resume = model_resume.sample_from_drf(size=32, smoothed=True)
        if not np.array_equal(sampled_cont.to_numpy(float), sampled_resume.to_numpy(float)):
            raise AssertionError("same-seed training sample differs after checkpoint restore")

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
        shared_a, shared_train, shared_manifest = prepare_shared_generator(
            shared_a, src, shared_root, fit_seed=271828, training_seed=98765,
            training_rows=32, source_identity=identity,
        )
        shared_b, shared_train_reloaded, second_manifest = prepare_shared_generator(
            shared_b, src, shared_root, fit_seed=271828, training_seed=98765,
            training_rows=32, source_identity=identity, resume=True,
        )
        if not np.array_equal(shared_train.to_numpy(float), shared_train_reloaded.to_numpy(float)):
            raise AssertionError("shared-stage training CSV changed across reload")
        if shared_manifest["training_csv_sha256"] != second_manifest["training_csv_sha256"]:
            raise AssertionError("shared-stage training CSV digest changed")
        fit_manifest = json.loads((shared_root / "fitted_nodes" / "fit_manifest.json").read_text())
        conditional_records = [r for r in fit_manifest["node_records"] if r["model_type"] == "drf"]

        result = {
            "schema": "S7_DRF_CHECKPOINT_RUNTIME_SMOKE_V1",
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
            "rds_loaded_conditional_sampling_exact_match": True,
            "shared_training_frame_reload_hash_match": True,
            "shared_stage_drf_refits_on_reload": False,
            "fixture_conditional_node_fit_seconds": [r["elapsed_seconds"] for r in conditional_records],
            "fixture_conditional_node_rss_after_fit_bytes": [
                r["process_tree_rss_bytes_after_fit"] for r in conditional_records
            ],
            "recommendations_or_intervention_evaluator": "NOT_RUN",
        }
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--data-csv", required=True, type=Path)
    parser.add_argument("--result", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.source_root, args.data_csv, args.result), indent=2))
