"""Exact, S7-scoped acceleration for repeated task-structure and policy work.

The frozen policy and S3 implementations are not edited. Install this adapter
only in an S7 worker after the reference graph and task have been fixed.
"""
from __future__ import annotations

from collections import OrderedDict, deque
from dataclasses import asdict, is_dataclass
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import time


class CallProfile:
    def __init__(self):
        self.rows = {}
        self.path = None
        self.stats = {}
        self.flush_interval = 5.0
        self.last_flush = 0.0

    def configure_durable(self, path, stats, flush_interval=5.0):
        self.path = Path(path)
        self.stats = stats
        self.flush_interval = float(flush_interval)
        self.flush(force=True)

    def flush(self, force=False):
        if self.path is None:
            return
        now = time.monotonic()
        if not force and now - self.last_flush < self.flush_interval:
            return
        payload = json.dumps({"schema": "S7_V6_PROFILE_HEARTBEAT_V1",
                              "calls": self.rows, "cache": self.stats,
                              "updated_monotonic_seconds": now},
                             sort_keys=True, indent=2, allow_nan=False).encode() + b"\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + f".{os.getpid()}.tmp")
        with tmp.open("wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, self.path)
        self.last_flush = now

    def wrap(self, name, fn):
        @wraps(fn)
        def timed(*args, **kwargs):
            row = self.rows.setdefault(name, {"calls": 0, "seconds": 0.0})
            row["calls"] += 1
            start = time.perf_counter()
            try:
                return fn(*args, **kwargs)
            finally:
                row["seconds"] += time.perf_counter() - start
                self.flush()
        return timed


def _config_key(config):
    return json.dumps(asdict(config) if is_dataclass(config) else config,
                      sort_keys=True, separators=(",", ":"), default=list)


def _edges(graph, unresolved="UNRES"):
    return frozenset(tuple(edge) for edge in graph.values() if edge != unresolved)


def _closure(starts, adjacency):
    seen = set(starts)
    todo = deque(starts)
    while todo:
        node = todo.popleft()
        for nxt in adjacency.get(node, ()):
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    return seen


def structural_sets_fast(s3, pe, truth, action, target, config):
    """Compute the frozen S3 sets with path pruning and without path listing.

    Causal-path edges use forward/reverse reachability. Open backdoor paths
    retain the original simple-path and collider rule; reverse state
    reachability prunes prefixes that cannot reach the target.
    """
    edge_set = _edges(truth, pe.UNRES)
    directed_edges = set(edge_set)
    nodes_all = {node for edge in edge_set for node in edge}
    children = {node: set() for node in nodes_all}
    parents = {node: set() for node in nodes_all}
    undirected = {node: set() for node in nodes_all}
    for u, v in edge_set:
        children[u].add(v)
        parents[v].add(u)
        undirected[u].add(v)
        undirected[v].add(u)

    # This is equivalent to the union of all directed action-to-target paths.
    from_action = _closure((action,), children)
    to_target = _closure((target,), parents)
    path_edges = {(u, v) for u, v in edge_set if u in from_action and v in to_target}

    # State (u,v) means the current path traversed u--v. A transition is
    # disallowed exactly when v would be a collider under the legacy rule.
    states = {(u, v) for u, v in edge_set} | {(v, u) for u, v in edge_set}
    previous = {state: set() for state in states}
    for u, v in states:
        if v == target:
            continue
        for w in undirected.get(v, ()):
            if (u, v) in directed_edges and (w, v) in directed_edges:
                continue
            previous[(v, w)].add((u, v))
    terminals = {(u, target) for u in undirected if target in undirected[u]}
    can_reach_target = _closure(terminals, previous)

    backdoor_edges = set()
    def visit(path, seen):
        u, v = path[-2], path[-1]
        if v == target:
            for a, b in zip(path, path[1:]):
                edge = (a, b) if (a, b) in directed_edges else (b, a)
                backdoor_edges.add(edge)
            return
        for w in sorted(undirected.get(v, set()) - seen):
            if (u, v) in directed_edges and (w, v) in directed_edges:
                continue
            if (v, w) not in can_reach_target:
                continue
            visit(path + [w], seen | {w})

    for parent in sorted(parents.get(action, ())):
        start = (action, parent)
        if start in can_reach_target:
            visit([action, parent], {action, parent})

    zone_pairs, _ = pe.task_zone(truth, action, target)
    zone_pairs = set(zone_pairs)
    zone_nodes = {node for pair in zone_pairs for node in pair} | {action, target}
    return sorted(zone_nodes), zone_pairs, path_edges, backdoor_edges


def install_acceleration(pe, s3, base):
    """Patch S7 worker module references; return counters and cache telemetry."""
    profile = CallProfile()
    stats = {"structural_cache_hits": 0, "structural_cache_misses": 0,
             "ancestor_cache_hits": 0, "ancestor_cache_misses": 0,
             "metrics_cache_hits": 0, "metrics_cache_misses": 0,
             "trajectory_cache_hits": 0, "trajectory_cache_misses": 0,
             "trajectory_runs_avoided": 0}
    structural_cache = {}
    ancestor_cache = OrderedDict()
    metrics_cache = OrderedDict()
    run_cache = {}
    greedy_cache = {}
    custom_cache = {}
    original_structural = s3.structural_sets
    original_ancestors = s3.ancestors
    original_metrics = pe.metrics
    original_classify = pe.classify
    original_run = pe.run
    original_greedy = s3.greedy
    original_custom = base.custom_m4
    original_dag = pe.dag
    original_graph_hash = pe.graph_hash
    original_candidates = pe.candidates
    original_burden = pe.burden
    original_q_metrics = s3.q_metrics
    original_path_edges = s3.path_edges
    original_direct_task_edit = s3.direct_task_edit
    original_m4_gain = s3.m4_gain
    original_selected_action = base.selected_action
    original_graph_free_action = base.graph_free_action
    original_make_g0 = base.make_g0
    original_write_or_verify = base.write_or_verify

    # Instrument the remaining hot-path primitives as well as the optimized
    # policy calls. Wrapping is local to this S7 worker process.
    pe.dag = profile.wrap("pe.dag", pe.dag)
    pe.graph_hash = profile.wrap("pe.graph_hash", pe.graph_hash)
    pe.candidates = profile.wrap("pe.candidates", pe.candidates)
    pe.burden = profile.wrap("pe.burden", pe.burden)
    pe.classify = profile.wrap("pe.classify", pe.classify)
    s3.q_metrics = profile.wrap("s3.q_metrics", s3.q_metrics)
    s3.path_edges = profile.wrap("s3.path_edges", s3.path_edges)
    s3.direct_task_edit = profile.wrap("s3.direct_task_edit", s3.direct_task_edit)
    s3.m4_gain = profile.wrap("s3.m4_gain", s3.m4_gain)
    base.selected_action = profile.wrap("Ridge action selection", base.selected_action)
    base.graph_free_action = profile.wrap("graph-free action selection", base.graph_free_action)
    timed_make_g0 = profile.wrap("G0 corruption", original_make_g0)
    def make_g0_at_boundary(*args, **kwargs):
        clear_trajectory_caches()
        return timed_make_g0(*args, **kwargs)
    base.make_g0 = make_g0_at_boundary
    base.write_or_verify = profile.wrap("checkpoint/manifest serialization", base.write_or_verify)

    def structural(truth, action, target, config):
        key = (pe.graph_hash(truth), action, target, _config_key(config))
        if key in structural_cache:
            stats["structural_cache_hits"] += 1
            return structural_cache[key]
        stats["structural_cache_misses"] += 1
        value = structural_sets_fast(s3, pe, truth, action, target, config)
        structural_cache[key] = value
        return value
    s3.structural_sets = profile.wrap("s3.structural_sets", structural)

    def ancestors(graph, nodes):
        edge_tuple = tuple(sorted(_edges(graph, pe.UNRES)))
        node_tuple = tuple(sorted(set(nodes) | {n for e in edge_tuple for n in e}))
        key = (pe.graph_hash(graph), node_tuple)
        if key in ancestor_cache:
            stats["ancestor_cache_hits"] += 1
            ancestor_cache.move_to_end(key)
            return ancestor_cache[key]
        stats["ancestor_cache_misses"] += 1
        result = {n: set() for n in node_tuple}
        children = {n: set() for n in node_tuple}
        for u, v in edge_tuple:
            children[u].add(v)
        for source in node_tuple:
            todo = list(children[source])
            while todo:
                nxt = todo.pop()
                if nxt not in result[source]:
                    result[source].add(nxt)
                    todo.extend(children[nxt] - result[source])
        ancestor_cache[key] = result
        if len(ancestor_cache) > 8192:
            ancestor_cache.popitem(last=False)
        return result
    s3.ancestors = profile.wrap("s3.ancestors", ancestors)

    def metrics(truth, estimate, action, target, config):
        key = (pe.graph_hash(truth), pe.graph_hash(estimate), action, target, _config_key(config))
        if key in metrics_cache:
            stats["metrics_cache_hits"] += 1
            metrics_cache.move_to_end(key)
            return metrics_cache[key]
        stats["metrics_cache_misses"] += 1
        value = original_metrics(truth, estimate, action, target, config)
        metrics_cache[key] = value
        if len(metrics_cache) > 32768:
            metrics_cache.popitem(last=False)
        return value
    pe.metrics = profile.wrap("pe.metrics", metrics)

    # G0-specific trajectories are disposable once one G0 checkpoint is durable.
    # Clear only those caches at each G0 boundary; fixed-reference, bounded
    # metrics/ancestor caches remain available.
    def clear_trajectory_caches():
        cleared = len(run_cache) + len(greedy_cache) + len(custom_cache)
        run_cache.clear()
        greedy_cache.clear()
        custom_cache.clear()
        stats["trajectory_cache_g0_boundary_clears"] = stats.get("trajectory_cache_g0_boundary_clears", 0) + 1
        stats["trajectory_cache_entries_cleared"] = stats.get("trajectory_cache_entries_cleared", 0) + cleared

    profile.clear_trajectory_caches = clear_trajectory_caches
    # Budget trajectory reuse is safe here because the locked v4/v5 costs for
    # all atomic edit operations are one, and selectors do not depend on B.
    def run(truth, estimate, action, target, budget, subset, config=pe.Config(), canonical=False):
        if not isinstance(budget, int) or not 0 <= budget <= 4:
            return original_run(truth, estimate, action, target, budget, subset, config, canonical)
        key = (pe.graph_hash(truth), pe.graph_hash(estimate), action, target,
               tuple(subset), _config_key(config), bool(canonical))
        if key not in run_cache:
            stats["trajectory_cache_misses"] += 1
            # A maximal trajectory contains each smaller-budget trajectory as
            # a prefix only under unit costs; assert this precondition.
            if any(float(cost) != 1.0 for _, cost in config.costs):
                return original_run(truth, estimate, action, target, budget, subset, config, canonical)
            run_cache[key] = original_run(truth, estimate, action, target, 4, subset, config, canonical)
        else:
            stats["trajectory_cache_hits"] += 1
            stats["trajectory_runs_avoided"] += 1
        full = run_cache[key]
        logs = []
        spent = 0.0
        for row in full["edits"][:budget]:
            copied = dict(row)
            spent += float(copied["cost"])
            copied["remaining_budget"] = budget - spent
            logs.append(copied)
        graph = dict(estimate)
        pool = {e.key: e for e in pe.candidates(truth, estimate, action, target, config)}
        for row in logs:
            edit = pool[(row["metric"], tuple(row["pair"]), row["operation"])]
            graph = pe.apply(graph, edit)
        final = pe.metrics(truth, graph, action, target, config)
        initial = pe.metrics(truth, estimate, action, target, config)
        stop_reason = ("budget_exhausted" if spent >= budget else full["stop_reason"])
        return {**full, "budget": budget, "final_hash": pe.graph_hash(graph),
                "final_edges": sorted(e for e in graph.values() if e != pe.UNRES),
                "final_unresolved": sorted(p for p, e in graph.items() if e == pe.UNRES),
                "edits": logs, "total_cost": spent, "unused_budget": budget - spent,
                "stop_reason": stop_reason,
                "final_metrics": final["report"], "final_counts": final["counts"],
                "P_S": pe.burden(final, initial, subset, config) if subset else None}
    pe.run = profile.wrap("pe.run", run)

    def greedy(truth, g0, action, target, config, metric_set, budget, initial=None):
        if not isinstance(budget, int) or not 0 <= budget <= 4:
            return original_greedy(truth, g0, action, target, config, metric_set, budget, initial)
        key = (pe.graph_hash(truth), pe.graph_hash(g0), action, target,
               _config_key(config), tuple(metric_set))
        if key not in greedy_cache:
            stats["trajectory_cache_misses"] += 1
            greedy_cache[key] = original_greedy(truth, g0, action, target, config,
                                                 metric_set, 4, initial)
        else:
            stats["trajectory_cache_hits"] += 1
            stats["trajectory_runs_avoided"] += 1
        full_graph, full_log = greedy_cache[key]
        graph = dict(g0)
        pool = {(e.kind, e.pair, e.operation): e
                for e in pe.candidates(truth, g0, action, target, config)}
        for row in full_log[:budget]:
            edit = pool[(row["kind"], tuple(row["pair"]), row["operation"])]
            graph = pe.apply(graph, edit)
        return graph, full_log[:budget]
    s3.greedy = profile.wrap("s3.greedy", greedy)

    def custom(pe_arg, truth, g0, x, y, cfg, budget, kind):
        if not isinstance(budget, int) or not 0 <= budget <= 4:
            return original_custom(pe_arg, truth, g0, x, y, cfg, budget, kind)
        key = (pe.graph_hash(truth), pe.graph_hash(g0), x, y, _config_key(cfg), kind)
        if key not in custom_cache:
            stats["trajectory_cache_misses"] += 1
            custom_cache[key] = original_custom(pe_arg, truth, g0, x, y, cfg, 4, kind)
        else:
            stats["trajectory_cache_hits"] += 1
            stats["trajectory_runs_avoided"] += 1
        full_graph, full_log = custom_cache[key]
        graph = dict(g0)
        for edit in full_log[:budget]:
            graph = pe.apply(graph, edit)
        return graph, full_log[:budget]
    base.custom_m4 = profile.wrap("custom_m4", custom)

    def restore():
        pe.dag = original_dag
        pe.graph_hash = original_graph_hash
        pe.candidates = original_candidates
        pe.burden = original_burden
        pe.classify = original_classify
        pe.metrics = original_metrics
        pe.run = original_run
        s3.structural_sets = original_structural
        s3.ancestors = original_ancestors
        s3.q_metrics = original_q_metrics
        s3.path_edges = original_path_edges
        s3.direct_task_edit = original_direct_task_edit
        s3.m4_gain = original_m4_gain
        s3.greedy = original_greedy
        base.selected_action = original_selected_action
        base.graph_free_action = original_graph_free_action
        base.make_g0 = original_make_g0
        base.write_or_verify = original_write_or_verify
        base.custom_m4 = original_custom
    return profile, stats, restore


def s3_burden(pe, stats, initial, subset, config):
    """Mirror the frozen burden calculation without importing S3 internals."""
    terms = []
    for metric in subset:
        if metric != "M4":
            kinds = {"M1": ("FN",), "M2": ("FP",), "M3": ("REV", "UNRES")}[metric]
            numerator = sum(stats["counts"][metric][kind] for kind in kinds)
            denom = (initial["support"][metric] if config.normalization == "fixed_opportunity"
                     else sum(initial["counts"][metric][kind] for kind in kinds))
            terms.append(numerator / denom if denom else 0.0)
        else:
            active = []
            for i, kind in enumerate(pe.KINDS):
                denom = (initial["support"][metric][kind] if config.normalization == "fixed_opportunity"
                         else initial["counts"][metric][kind])
                if initial["counts"][metric][kind] and denom:
                    active.append((config.beta[i], stats["counts"][metric][kind] / denom))
            mass = sum(weight for weight, _ in active)
            terms.append(sum(weight * value for weight, value in active) / mass if mass else 0.0)
    return sum(terms) / len(terms) if terms else 0.0
