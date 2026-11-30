"""S7 v4 integration layer: shared resumable DRF archive + frozen v2 policies."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
import shutil
import sys
import time
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
V2 = ROOT / "research/supplementary_validation/s7/v2"
sys.path.insert(0, str(V2))

from research.supplementary_validation.s7.v2 import s7_external_runner_v2 as base
from research.supplementary_validation.s7.v4.drf_checkpoint_v4 import (
    _atomic_bytes, _sha_file, prepare_shared_generator_v4, runtime_fingerprint,
)


@contextmanager
def _lossless_training_csv_reader(training_csv: Path):
    """Use pandas' round-trip parser only for the sealed numeric training frame."""
    original = base.pd.read_csv
    target = training_csv.resolve()

    def read_csv(path, *args, **kwargs):
        try:
            same_file = Path(path).resolve() == target
        except (TypeError, OSError):
            same_file = False
        if same_file:
            kwargs.setdefault("float_precision", "round_trip")
        return original(path, *args, **kwargs)

    base.pd.read_csv = read_csv
    try:
        yield
    finally:
        base.pd.read_csv = original


def _source_identity(model, source, source_root: Path, lock: dict, fit_seed: int) -> dict:
    source_root = source_root.resolve()
    data_path = source_root / "data/data_sets/n_500_synthdata/assembly_line_500.csv"
    graph = model.graph
    graph_record = {"nodes": list(model.nodes), "edges": list(graph.edges)}
    graph_sha = hashlib.sha256(json.dumps(graph_record, separators=(",", ":")).encode()).hexdigest()
    return {
        "source_commit": base.SOURCE_COMMIT,
        "source_data_sha256": base.sha(data_path),
        "source_code_sha256": lock["source_sha256"],
        "graph_sha256": graph_sha,
        "fit_seed": int(fit_seed),
        "source_observation_rows": int(len(source)),
    }


def _write_json(path: Path, value: dict) -> None:
    payload = json.dumps(value, sort_keys=True, indent=2, allow_nan=False).encode() + b"\n"
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError(f"refusing to overwrite a different completed result: {path}")
        return
    _atomic_bytes(path, payload)


def _validate_runtime(lock: dict) -> dict:
    from rpy2.robjects import r
    import networkx
    import psutil
    actual = runtime_fingerprint(r)
    checks = {"python": actual["python"], "numpy": actual["numpy"], "pandas": actual["pandas"],
              "rpy2": actual["rpy2"], "R": actual["R"], "drf": actual["DRF"],
              "networkx": networkx.__version__, "psutil": psutil.__version__,
              "causalAssembly": version("causalAssembly")}
    expected = lock["runtime"]
    mismatch = {key: (expected.get(key), value) for key, value in checks.items()
                if str(expected.get(key)) != str(value)}
    if mismatch:
        raise ValueError(f"runtime fingerprint differs from execution lock: {mismatch}")
    return {**checks, "platform": expected.get("platform"),
            "causalAssembly_source_commit": expected.get("causalAssembly_source_commit")}


def _bind_run_training(generator_root: Path, private_root: Path, contract: dict, lock: dict,
                       lock_path: Path, contract_path: Path) -> None:
    """Copy only the hash-verified, shared 512-row frame into a run ledger root."""
    private_root.mkdir(parents=True, exist_ok=True)
    training_source = generator_root / "training.csv"
    generation = json.loads((generator_root / "generation_manifest.json").read_text(encoding="utf-8"))
    fit_manifest = generator_root / "fitted_nodes/fit_manifest.json"
    if generation.get("fit_manifest_sha256") != base.sha(fit_manifest):
        raise ValueError("shared generator fit manifest seal mismatch")
    if generation.get("training_csv_sha256") != base.sha(training_source):
        raise ValueError("shared generator training CSV seal mismatch")
    destination = private_root / "training.csv"
    state_path = private_root / "run_state.json"
    expected = {
        "schema": "S7_V4_PRIVATE_RUN_STATE_V1", "run_id": contract["run_id"],
        "attempt_id": contract["attempt_id"], "contract_sha256": base.sha(contract_path),
        "lock_sha256": base.sha(lock_path), "execution_code_commit": lock["execution_code_commit"],
        "status": "TRAINING_COMPLETE", "training_sha256": generation["training_csv_sha256"],
        "training_numeric_sha256": generation["training_numeric_sha256"],
        "fit_manifest_sha256": generation["fit_manifest_sha256"],
        "model_archive_sha256": generation["model_archive_sha256"],
        "fit_seconds": sum(r["elapsed_seconds"] for r in json.loads(fit_manifest.read_text())['node_records']),
        "training_rows": generation["training_rows"], "node_count": len(generation["node_order"]),
    }
    if state_path.exists():
        existing = json.loads(state_path.read_text(encoding="utf-8"))
        for key, value in expected.items():
            if key != "status" and existing.get(key) != value:
                raise ValueError(f"existing run state does not bind to the shared generator: {key}")
        if not destination.exists():
            raise ValueError("run training CSV is missing for an existing run state")
        if base.sha(destination) != expected["training_sha256"]:
            raise ValueError("run training CSV differs from sealed shared generator")
    else:
        if destination.exists():
            raise ValueError("orphan run training CSV exists without run state")
        temp = destination.with_name(destination.name + f".{os.getpid()}.tmp")
        with training_source.open("rb") as src, temp.open("xb") as dst:
            shutil.copyfileobj(src, dst)
            dst.flush()
            os.fsync(dst.fileno())
        if base.sha(temp) != expected["training_sha256"]:
            raise ValueError("copied run training frame failed hash verification")
        os.replace(temp, destination)
        _write_json(state_path, expected)


def run(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("initialization", "recommendation", "evaluation"), required=True)
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--lock-sha256", required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--generator-root", type=Path, required=True)
    parser.add_argument("--private-root", type=Path, required=True)
    parser.add_argument("--public-output", type=Path, required=True)
    args = parser.parse_args(argv)

    lock_path, contract_path = args.lock.resolve(), args.contract.resolve()
    if base.sha(lock_path) != args.lock_sha256:
        raise ValueError("v4 execution lock SHA-256 mismatch")
    contract, lock, commit = base.verify_lock(lock_path, args.lock_sha256, contract_path, args.source_root)
    runtime = _validate_runtime(lock)
    contract = base.runtime_config(contract)
    base.LOCK, base.CONTRACT = lock_path, contract_path

    model, source = base.load_source(args.source_root)
    nodes = list(model.nodes)
    if len(nodes) != 98 or model.graph.number_of_edges() != 485:
        raise ValueError("pinned full-line graph dimensions differ from locked 98/485")
    source_identity = _source_identity(model, source, args.source_root, lock, contract["fit_seed"])
    env_identity = runtime
    started = time.perf_counter()
    if args.stage == "initialization":
        model, training, generation = prepare_shared_generator_v4(
            model, source.loc[:, nodes], args.generator_root,
            fit_seed=contract["fit_seed"], training_seed=contract["training_seed"],
            training_rows=contract["training_rows"], source_identity=source_identity,
            environment_identity=env_identity, resume=True,
        )
        fit_manifest = json.loads((args.generator_root / "fitted_nodes/fit_manifest.json").read_text())
        if (fit_manifest.get("status") != "COMPLETE" or len(fit_manifest.get("completed_nodes", [])) != 98
                or len(training) != contract["training_rows"] or generation.get("node_order") != nodes):
            raise ValueError("initialized DRF archive or fixed training frame is incomplete")
        summary = {
            "schema": "S7_V4_INITIALIZATION_RESULT_V1", "status": "COMPLETE",
            "execution_code_commit": commit, "contract_sha256": base.sha(contract_path),
            "lock_sha256": base.sha(lock_path), "fit_manifest_sha256": generation["fit_manifest_sha256"],
            "model_archive_sha256": generation["model_archive_sha256"],
            "training_csv_sha256": generation["training_csv_sha256"],
            "training_numeric_sha256": generation["training_numeric_sha256"],
            "training_rows": len(training), "node_count": len(nodes),
            "edge_count": model.graph.number_of_edges(),
            "elapsed_stage_seconds": time.perf_counter() - started,
        }
        _write_json(args.generator_root / "initialization_result.json", summary)
        print(json.dumps(summary, sort_keys=True))
        return

    _bind_run_training(args.generator_root, args.private_root, contract, lock, lock_path, contract_path)

    # The v2 recommendation/evaluator implementation is preserved byte-for-byte.
    # Its sole model fitting call is replaced with a hash-locked v4 archive load.
    def load_locked_generator(source_root, seed):
        if int(seed) != int(contract["fit_seed"]):
            raise ValueError("runner requested a fit seed different from v4 contract")
        fitted, observed = base.load_source(source_root)
        ident = _source_identity(fitted, observed, source_root, lock, contract["fit_seed"])
        fitted, _, generation = prepare_shared_generator_v4(
            fitted, observed.loc[:, list(fitted.nodes)], args.generator_root,
            fit_seed=contract["fit_seed"], training_seed=contract["training_seed"],
            training_rows=contract["training_rows"], source_identity=ident,
            environment_identity=env_identity, resume=True,
        )
        manifest = json.loads((args.generator_root / "fitted_nodes/fit_manifest.json").read_text())
        elapsed = sum(row["elapsed_seconds"] for row in manifest["node_records"])
        return fitted, observed, elapsed

    base.fit_model = load_locked_generator
    class Args:
        pass
    run_args = Args()
    run_args.source_root = args.source_root
    run_args.private_root = args.private_root
    run_args.public_output = args.public_output
    run_args.lock_sha256 = args.lock_sha256
    if args.stage == "recommendation":
        with _lossless_training_csv_reader(args.private_root / "training.csv"):
            base.recommendation_stage(run_args, contract, lock)
    else:
        with _lossless_training_csv_reader(args.private_root / "training.csv"):
            base.evaluation_stage(run_args, contract, lock)


if __name__ == "__main__":
    run()
