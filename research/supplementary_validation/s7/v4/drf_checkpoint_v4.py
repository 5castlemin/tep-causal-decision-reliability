"""Sequential, resumable causalAssembly DRF fitting without changing fit order.

Each fitted node is made durable before the next node starts. Conditional R
objects use RDS; root KDE objects use pickle. Checkpoints bind the complete
training matrix, graph and node/parent order, pinned fit parameters, source
identity supplied by the caller, and the post-node R RNG state.
"""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import platform
import re
import time
from pathlib import Path
from collections.abc import Iterator
from typing import Callable

import numpy as np
import pandas as pd


FIT_PARAMS = {"min_node_size": 15, "num_trees": 2000, "splitting_rule": "FourierMMD"}
SCHEMA = "S7_DRF_NODE_CHECKPOINT_V4"


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _canonical(obj: object) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def training_identity(frame: pd.DataFrame, nodes: list[str]) -> str:
    selected = frame.loc[:, nodes]
    payload = _canonical({"columns": nodes, "shape": list(selected.shape), "dtype": "float64"})
    return _sha_bytes(payload + np.asarray(selected.to_numpy(dtype=np.float64), order="C").tobytes())


def _rss_bytes() -> int | None:
    try:
        import psutil

        root = psutil.Process(os.getpid())
        return sum(p.memory_info().rss for p in [root, *root.children(recursive=True)] if p.is_running())
    except (ImportError, OSError):
        return None


def _safe_name(node: str) -> str:
    label = re.sub(r"[^A-Za-z0-9_.-]+", "_", node)[:64]
    return f"{label}-{hashlib.sha256(node.encode()).hexdigest()[:10]}"


def _atomic_bytes(path: Path, payload: bytes) -> None:
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    with tmp.open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def _r_seed(r) -> list[int]:
    return [int(x) for x in r("as.integer(.Random.seed)")]


def _set_r_seed(r, seed: list[int], int_vector_factory=None) -> None:
    if int_vector_factory is None:
        from rpy2.robjects.vectors import IntVector as int_vector_factory
    r.assign(".s7_checkpoint_seed", int_vector_factory(seed))
    r(".Random.seed <- .s7_checkpoint_seed")


def _rng_kind(r) -> list[str]:
    return [str(x) for x in r("RNGkind()")]


def runtime_fingerprint(r_backend) -> dict:
    from importlib.metadata import version
    import scipy

    def r_string(expr):
        return str(r_backend(expr)[0])

    return {
        "python": platform.python_version(), "numpy": np.__version__,
        "pandas": pd.__version__, "scipy": scipy.__version__, "rpy2": version("rpy2"),
        "R": r_string("as.character(getRversion())"),
        "DRF": r_string('as.character(utils::packageVersion("drf"))'),
    }


def _quarantine(root: Path, paths: list[Path], reason: str) -> list[dict]:
    found = [p for p in paths if p.exists()]
    if not found:
        return []
    qroot = root / "quarantine"
    qroot.mkdir(exist_ok=True)
    stamp = f"{time.time_ns()}-{os.getpid()}"
    moved = []
    for path in found:
        target = qroot / f"{stamp}-{path.name}"
        os.replace(path, target)
        moved.append({"original": path.name, "quarantined": str(target.relative_to(root))})
    record = {"schema": "S7_V4_QUARANTINE_EVENT", "reason": reason,
              "timestamp_unix_ns": time.time_ns(), "files": moved}
    event = qroot / f"{stamp}-event.json"
    _atomic_bytes(event, json.dumps(record, sort_keys=True, indent=2).encode() + b"\n")
    return moved


def _archive_digest(fit_root: Path, manifest: dict) -> str:
    members = []
    for record in manifest["node_records"]:
        stem = f"{int(record['index']):03d}_{_safe_name(str(record['node']))}"
        artifact = fit_root / record["artifact_file"]
        metadata = fit_root / f"{stem}.json"
        members.append({"node": record["node"], "artifact": artifact.name,
                        "artifact_sha256": _sha_file(artifact), "artifact_size_bytes": artifact.stat().st_size,
                        "metadata": metadata.name, "metadata_sha256": _sha_file(metadata)})
    return _sha_bytes(_canonical({"identity_sha256": manifest["identity_sha256"], "members": members}))


class DiskBackedDRF:
    """Lightweight handle that loads an RDS only for the sample call."""

    def __init__(self, loader, node: str, parents: list[str], frame: pd.DataFrame):
        self._loader, self.node = loader, node
        self.X_train = frame.loc[:, parents]
        self.Y_train = frame[node]
        self.fit_params = dict(FIT_PARAMS)

    def materialize(self):
        return self._loader(self.node)

    def produce_sample(self, newdata: pd.DataFrame, random_state: np.random.Generator, n: int = 1):
        mechanism = self.materialize()
        return mechanism.produce_sample(newdata=newdata, random_state=random_state, n=n)


class DiskBackedMechanismMap(dict):
    """Lazy mechanism mapping compatible with causalAssembly's sampler."""

    def __init__(self, root: Path, identity: dict, frame: pd.DataFrame, drf_class,
                 kde_factory, r_backend, localconverter, converter):
        dict.__init__(self, {node: None for node in identity["identity"]["nodes"]})
        self.root, self.identity, self.frame = root, identity, frame
        self.drf_class, self.kde_factory, self.r_backend = drf_class, kde_factory, r_backend
        self.localconverter, self.converter = localconverter, converter
        self._nodes = list(identity["identity"]["nodes"])
        self._records = {record["node"]: record for record in identity["node_records"]}
        self._cached_node, self._cached_value = None, None

    def __len__(self):
        return len(self._nodes)

    def __iter__(self) -> Iterator[str]:
        return iter(self._nodes)

    def __getitem__(self, node):
        if node not in self._records:
            raise KeyError(node)
        if node == self._cached_node:
            return self._cached_value
        self._cached_node, self._cached_value = None, None
        record = self._records[node]
        if record["model_type"] == "kde":
            path = self.root / record["artifact_file"]
            with path.open("rb") as stream:
                value = pickle.load(stream)
        else:
            value = DiskBackedDRF(self.materialize, node, record["parents"], self.frame)
        self._cached_node, self._cached_value = node, value
        return value

    def materialize(self, node):
        record = self._records[node]
        path = self.root / record["artifact_file"]
        if record["model_type"] == "kde":
            with path.open("rb") as stream:
                return pickle.load(stream)
        if self.localconverter is None:
            fitted = self.r_backend["readRDS"](str(path))
        else:
            with self.localconverter(self.converter):
                fitted = self.r_backend["readRDS"](str(path))
        value = self.drf_class(**FIT_PARAMS)
        value.X_train = self.frame.loc[:, record["parents"]]
        value.Y_train = self.frame[node]
        value.r_fit_object = fitted
        return value


def fit_drf_checkpointed_v4(
    graph,
    data: pd.DataFrame,
    checkpoint_dir: str | Path,
    *,
    source_identity: dict,
    fit_seed: int,
    environment_identity: dict | None = None,
    resume: bool = False,
    progress: Callable[[dict], None] | None = None,
    drf_class=None,
    kde_factory=None,
    r_backend=None,
    int_vector_factory=None,
):
    """Fit pinned causalAssembly mechanisms in original node order, resumably.

    Caller must set the locked R seed before the initial call. On resume the
    checkpointed R RNG state after the last completed node is restored. The
    function refuses identity mismatches, gaps, or partial model artifacts.
    It does not assign a per-node seed.
    """
    import networkx as nx
    if drf_class is None:
        from causalAssembly.drf_fitting import DRF as drf_class, R_CONVERTER
        from rpy2.robjects.conversion import localconverter
    else:
        R_CONVERTER = None
        localconverter = None
    if kde_factory is None:
        from scipy.stats import gaussian_kde as kde_factory
    if r_backend is None:
        from rpy2.robjects import r as r_backend

    nodes = list(graph.nodes)
    if not nodes or not set(nodes).issubset(data.columns):
        raise ValueError("training columns do not cover graph nodes")
    if not nx.is_directed_acyclic_graph(graph.graph if hasattr(graph, "graph") else graph):
        raise ValueError("checkpoint fitter requires the pinned DAG")
    frame = data.loc[:, nodes]
    if not np.isfinite(frame.to_numpy(dtype=float)).all():
        raise ValueError("training frame contains non-finite values")
    train_hash = training_identity(frame, nodes)
    root = Path(checkpoint_dir)
    root.mkdir(parents=True, exist_ok=True)
    manifest_path = root / "fit_manifest.json"
    _quarantine(root, list(root.glob("fit_manifest.json.*.tmp")), "orphan temporary fit manifest")
    identity = {
        "schema": SCHEMA,
        "nodes": nodes,
        "parents": {node: list(graph.parents(of_node=node)) for node in nodes},
        "training_numeric_sha256": train_hash,
        "training_rows": len(frame),
        "fit_params": FIT_PARAMS,
        "fit_seed": int(fit_seed),
        "r_rng_kind": _rng_kind(r_backend),
        "environment": environment_identity if environment_identity is not None else runtime_fingerprint(r_backend),
        "source_identity": source_identity,
    }
    identity_hash = _sha_bytes(_canonical(identity))

    existing = manifest_path.exists()
    if existing and not resume:
        raise FileExistsError("fit manifest exists; explicit resume is required")
    if existing:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("identity") != identity or manifest.get("identity_sha256") != identity_hash:
            raise ValueError("DRF checkpoint identity mismatch")
        initial_seed = manifest["initial_r_seed"]
    else:
        r_backend(f"set.seed({int(fit_seed)})")
        initial_seed = _r_seed(r_backend)
        manifest = {"identity": identity, "identity_sha256": identity_hash,
                    "initial_r_seed": initial_seed, "completed_nodes": [], "node_records": []}
        _atomic_bytes(manifest_path, json.dumps(manifest, sort_keys=True, indent=2).encode() + b"\n")

    if existing and (root / "active_node.json").exists():
        _quarantine(root, [root / "active_node.json"], "process stopped while a node fit was active")

    completed = manifest["completed_nodes"]
    if completed != nodes[:len(completed)]:
        raise ValueError("checkpoint node sequence is not a prefix of graph order")
    # Validate the durable prefix. If a completed artifact is damaged, preserve
    # it in quarantine and discard only that node and its suffix so the last
    # verified RNG state remains the resume point.
    first_invalid = len(completed)
    for idx, node in enumerate(nodes[:len(completed)]):
        stem = f"{idx:03d}_{_safe_name(str(node))}"
        meta_path = root / f"{stem}.json"
        record = manifest["node_records"][idx]
        artifact_path = root / record.get("artifact_file", "")
        try:
            if (record.get("node") != node or not artifact_path.is_file()
                    or record.get("artifact_sha256") != _sha_file(artifact_path)
                    or record.get("artifact_size_bytes") != artifact_path.stat().st_size):
                raise ValueError("artifact hash or path mismatch")
            detail = json.loads(meta_path.read_text(encoding="utf-8"))
            if detail.get("identity_sha256") != identity_hash or detail.get("record") != record:
                raise ValueError("metadata mismatch")
            if record.get("model_type") == "kde":
                with artifact_path.open("rb") as stream:
                    pickle.load(stream)
            else:
                if localconverter is None:
                    r_backend["readRDS"](str(artifact_path))
                else:
                    with localconverter(R_CONVERTER):
                        r_backend["readRDS"](str(artifact_path))
        except Exception:
            first_invalid = idx
            break
    if first_invalid < len(completed):
        suffix = nodes[first_invalid:]
        bad_paths = []
        for idx, node in enumerate(suffix, start=first_invalid):
            stem = f"{idx:03d}_{_safe_name(str(node))}"
            bad_paths.extend([root / f"{stem}.json", root / f"{stem}.pkl", root / f"{stem}.rds",
                              *root.glob(f"{stem}.*.tmp")])
        _quarantine(root, bad_paths, f"invalid completed node suffix beginning at {nodes[first_invalid]}")
        manifest["completed_nodes"] = nodes[:first_invalid]
        manifest["node_records"] = manifest["node_records"][:first_invalid]
        manifest.pop("status", None)
        manifest.pop("final_r_seed", None)
        _atomic_bytes(manifest_path, json.dumps(manifest, sort_keys=True, indent=2).encode() + b"\n")
        completed = manifest["completed_nodes"]
    # Orphan files after a verified prefix are never adopted. Quarantine them,
    # then refit from the last recorded post-node R RNG state.
    orphan_paths = []
    for idx, node in enumerate(nodes[len(completed):], start=len(completed)):
        stem = f"{idx:03d}_{_safe_name(str(node))}"
        orphan_paths.extend([root / f"{stem}.json", root / f"{stem}.pkl", root / f"{stem}.rds",
                             *root.glob(f"{stem}.*.tmp")])
    _quarantine(root, orphan_paths, "orphan or partial artifact after verified checkpoint prefix")
    if not existing:
        # The seed is explicitly bound to identity and applied exactly once on
        # a new archive. A resume restores the last verified post-node state.
        pass
    if existing and manifest.get("identity", {}).get("fit_seed") != int(fit_seed):
        raise ValueError("DRF checkpoint fit seed mismatch")
    if manifest.get("identity", {}).get("r_rng_kind") != _rng_kind(r_backend):
        raise ValueError("DRF checkpoint R RNG kind mismatch")
    for idx, node in enumerate(nodes):
        stem = f"{idx:03d}_{_safe_name(str(node))}"
        meta_path = root / f"{stem}.json"
        expected_kind = "kde" if not graph.parents(of_node=node) else "drf"
        artifact_path = root / f"{stem}.pkl" if expected_kind == "kde" else root / f"{stem}.rds"
        if idx < len(completed):
            record = manifest["node_records"][idx]
            _set_r_seed(r_backend, record["r_seed_after"], int_vector_factory)
            import gc
            gc.collect()
            r_backend("invisible(gc())")
            continue

        if meta_path.exists() or artifact_path.exists():
            raise ValueError(f"orphan or partial checkpoint for node {node}; refusing implicit adoption")
        if idx == 0 and existing:
            _set_r_seed(r_backend, initial_seed, int_vector_factory)
        started = time.perf_counter()
        started_at = time.time()
        parents = list(graph.parents(of_node=node))
        kind = "kde" if not parents else "drf"
        active = {
            "identity_sha256": identity_hash, "index": idx, "node": node,
            "total_nodes": len(nodes), "completed_nodes": idx,
            "parents": parents, "parent_count": len(parents), "model_type": kind,
            "fit_parameters": FIT_PARAMS if kind == "drf" else {},
            "started_unix": started_at, "r_seed_before": _r_seed(r_backend),
        }
        _atomic_bytes(root / "active_node.json", json.dumps(active, sort_keys=True, indent=2).encode() + b"\n")
        if not parents:
            mechanism = kde_factory(frame[node].to_numpy())
            payload = pickle.dumps(mechanism, protocol=pickle.HIGHEST_PROTOCOL)
            _atomic_bytes(artifact_path, payload)
            kind = "kde"
        else:
            mechanism = drf_class(**FIT_PARAMS)
            mechanism.fit(frame.loc[:, parents], frame[node])
            tmp = artifact_path.with_name(artifact_path.name + f".{os.getpid()}.tmp")
            if tmp.exists():
                raise FileExistsError(tmp)
            if localconverter is None:
                r_backend["saveRDS"](mechanism.r_fit_object, str(tmp))
            else:
                with localconverter(R_CONVERTER):
                    r_backend["saveRDS"](mechanism.r_fit_object, str(tmp))
            if not tmp.is_file():
                raise IOError(f"R saveRDS did not create {tmp}")
            # saveRDS owns/closes the write handle; verify readability before
            # atomically publishing the completed artifact.
            with tmp.open("rb") as stream:
                stream.read(1)
            os.replace(tmp, artifact_path)
            kind = "drf"
            mechanism.X_train = frame.loc[:, parents]
            mechanism.Y_train = frame[node]
        seed_after = _r_seed(r_backend)
        record = {
            "index": idx, "node": node, "model_type": kind, "parents": parents,
            "parent_count": len(parents),
            "fit_parameters": FIT_PARAMS if kind == "drf" else {},
            "started_unix": started_at, "ended_unix": time.time(),
            "elapsed_seconds": time.perf_counter() - started,
            "cumulative_elapsed_seconds": sum(x["elapsed_seconds"] for x in manifest["node_records"]) + time.perf_counter() - started,
            "process_tree_rss_bytes_after_fit": _rss_bytes(),
            "artifact_file": artifact_path.name, "artifact_size_bytes": artifact_path.stat().st_size,
            "artifact_sha256": _sha_file(artifact_path),
            "r_seed_after": seed_after,
        }
        detail = {"identity_sha256": identity_hash, "record": record}
        _atomic_bytes(meta_path, json.dumps(detail, sort_keys=True, indent=2).encode() + b"\n")
        manifest["completed_nodes"].append(node)
        manifest["node_records"].append(record)
        _atomic_bytes(manifest_path, json.dumps(manifest, sort_keys=True, indent=2).encode() + b"\n")
        (root / "active_node.json").unlink(missing_ok=True)
        del mechanism
        import gc
        gc.collect()
        r_backend("invisible(gc())")
        if progress:
            progress(record.copy())

    manifest["status"] = "COMPLETE"
    manifest["final_r_seed"] = _r_seed(r_backend)
    _atomic_bytes(manifest_path, json.dumps(manifest, sort_keys=True, indent=2).encode() + b"\n")
    mechanism_map = DiskBackedMechanismMap(root, manifest, frame, drf_class,
                                           kde_factory, r_backend, localconverter, R_CONVERTER)
    return mechanism_map, manifest


def prepare_shared_generator_v4(model, source_frame: pd.DataFrame, private_root: str | Path, *,
                             fit_seed: int, training_seed: int, training_rows: int,
                             source_identity: dict, environment_identity: dict | None = None,
                             resume: bool = False,
                             progress: Callable[[dict], None] | None = None):
    """Fit/load one full-graph DGP and its deterministic learner frame.

    Reuse the same private root across recommendation and post-seal evaluation.
    Complete node objects are read lazily one-at-a-time, so this avoids keeping
    the full set of native R fits resident alongside the current fit.
    """
    root = Path(private_root)
    root.mkdir(parents=True, exist_ok=True)
    _quarantine(root, list(root.glob("generation_manifest.json.*.tmp")), "orphan temporary generation manifest")
    fit_root = root / "fitted_nodes"
    fit_manifest = fit_root / "fit_manifest.json"
    mechanisms, fit_record = fit_drf_checkpointed_v4(
        model, source_frame, fit_root, source_identity=source_identity, fit_seed=fit_seed,
        environment_identity=environment_identity,
        resume=resume or fit_manifest.exists(), progress=progress,
    )
    model.drf = mechanisms

    nodes = list(model.nodes)
    training_path = root / "training.csv"
    generation_path = root / "generation_manifest.json"
    if training_path.exists() != generation_path.exists():
        orphan = training_path if training_path.exists() else generation_path
        _quarantine(root, [orphan], "training artifact written without matching generation manifest")
    _quarantine(root, list(root.glob("training.csv.*.tmp")), "orphan temporary training CSV")
    expected_fit_identity = fit_record["identity_sha256"]
    if training_path.exists():
        generation = json.loads(generation_path.read_text(encoding="utf-8"))
        if generation.get("fit_manifest_sha256") != _sha_file(fit_manifest):
            raise ValueError("sealed fit manifest hash mismatch")
        if generation.get("model_archive_sha256") != _archive_digest(fit_root, fit_record):
            raise ValueError("sealed model archive hash mismatch")
        if generation.get("fit_seed") != int(fit_seed):
            raise ValueError("sealed fit seed mismatch")
        if generation.get("fit_identity_sha256") != expected_fit_identity:
            raise ValueError("training frame belongs to a different fitted generator")
        if generation.get("training_seed") != int(training_seed) or generation.get("training_rows") != int(training_rows):
            raise ValueError("locked training generation settings differ from saved frame")
        train = pd.read_csv(training_path, float_precision="round_trip")
        values = train.loc[:, nodes].to_numpy(dtype=np.float64)
        numeric_hash = _sha_bytes(values.tobytes(order="C"))
        if (list(train.columns) != nodes or train.shape != (training_rows, len(nodes))
                or not np.isfinite(values).all()
                or _sha_file(training_path) != generation.get("training_csv_sha256")
                or numeric_hash != generation.get("training_numeric_sha256")):
            raise ValueError("saved training frame failed exact hash/shape validation")
        if generation.get("node_order") != nodes:
            raise ValueError("sealed training frame node order mismatch")
        return model, train, generation

    model.random_state = np.random.default_rng(int(training_seed))
    train = model.sample_from_drf(size=int(training_rows), smoothed=True).loc[:, nodes]
    values = train.to_numpy(dtype=np.float64)
    if train.shape != (training_rows, len(nodes)) or not np.isfinite(values).all():
        raise ValueError("generated training frame is invalid")
    tmp = training_path.with_name(training_path.name + f".{os.getpid()}.tmp")
    if tmp.exists():
        raise FileExistsError(f"orphan training temporary requires inspection: {tmp}")
    with tmp.open("xb") as stream:
        train.to_csv(stream, index=False, lineterminator="\n", float_format="%.17g")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, training_path)
    persisted_train = pd.read_csv(training_path, float_precision="round_trip")
    persisted_values = persisted_train.loc[:, nodes].to_numpy(dtype=np.float64)
    if list(persisted_train.columns) != nodes or not np.array_equal(values, persisted_values):
        raise ValueError("17-digit training CSV failed exact float round-trip")
    train = persisted_train
    values = persisted_values
    generation = {
        "schema": "S7_SHARED_DGP_GENERATION_V4",
        "source_identity": source_identity,
        "fit_identity_sha256": expected_fit_identity,
        "fit_manifest_sha256": _sha_file(fit_manifest),
        "model_archive_sha256": _archive_digest(fit_root, fit_record),
        "fit_seed": int(fit_seed),
        "training_seed": int(training_seed), "training_rows": int(training_rows),
        "node_order": nodes, "training_csv_sha256": _sha_file(training_path),
        "training_numeric_sha256": _sha_bytes(values.tobytes(order="C")),
        "status": "COMPLETE",
    }
    _atomic_bytes(generation_path, json.dumps(generation, sort_keys=True, indent=2).encode() + b"\n")
    return model, train, generation
