"""Durable S7 v4 supervisor with stage and non-resetting total limits."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil


def now():
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    with tmp.open("xb") as stream:
        stream.write(json.dumps(data, sort_keys=True, indent=2).encode() + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def tree(pid):
    try:
        root = psutil.Process(pid)
        procs = [root, *root.children(recursive=True)]
    except psutil.Error:
        return 0, []
    rss, pids = 0, []
    for proc in procs:
        try:
            rss += proc.memory_info().rss
            pids.append(proc.pid)
        except psutil.Error:
            pass
    return rss, pids


def stop_tree(pid):
    try:
        root = psutil.Process(pid)
        children = root.children(recursive=True)
        for proc in reversed(children):
            try:
                proc.terminate()
            except psutil.Error:
                pass
        try:
            root.terminate()
        except psutil.Error:
            pass
        _, alive = psutil.wait_procs(children + [root], timeout=5)
        for proc in alive:
            try:
                proc.kill()
            except psutil.Error:
                pass
    except psutil.Error:
        return


def disk_size(root: Path) -> int:
    total = 0
    if root.exists():
        for path in root.rglob("*"):
            if path.is_file():
                try:
                    total += path.stat().st_size
                except OSError:
                    pass
    return total


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--stage", choices=("INITIALIZATION", "FEASIBILITY_PILOT", "PRODUCTION_RECOMMENDATION", "INTERVENTION_EVALUATION"), required=True)
    p.add_argument("--python", type=Path, required=True)
    p.add_argument("--runner", type=Path, required=True)
    p.add_argument("--lock", type=Path, required=True)
    p.add_argument("--contract", type=Path, required=True)
    p.add_argument("--lock-sha256", required=True)
    p.add_argument("--source-root", type=Path, required=True)
    p.add_argument("--generator-root", type=Path, required=True)
    p.add_argument("--private-root", type=Path, required=True)
    p.add_argument("--public-output", type=Path, required=True)
    p.add_argument("--ledger", type=Path, required=True)
    p.add_argument("--stage-cap-seconds", type=int, required=True)
    p.add_argument("--total-cap-seconds", type=int, default=14400)
    p.add_argument("--rss-cap-bytes", type=int, default=4 * 1024**3)
    p.add_argument("--poll-seconds", type=float, default=2)
    a = p.parse_args()

    ledger = json.loads(a.ledger.read_text(encoding="utf-8")) if a.ledger.exists() else {
        "schema": "S7_V4_CUMULATIVE_RESOURCE_LEDGER_V1", "total_elapsed_seconds": 0.0,
        "stage_elapsed_seconds": {}, "stages": []
    }
    prior = float(ledger["total_elapsed_seconds"])
    prior_same_stage = float(ledger.get("stage_elapsed_seconds", {}).get(a.stage, 0.0))
    if prior >= a.total_cap_seconds:
        raise SystemExit("cumulative wall cap already exhausted; refusing new stage")
    if prior_same_stage >= a.stage_cap_seconds:
        raise SystemExit("cumulative stage cap already exhausted; refusing stage retry")
    if psutil.disk_usage(a.generator_root.parent if a.generator_root.parent.exists() else Path.cwd()).free <= 0:
        raise SystemExit("no free disk space")

    cmd_stage = {"INITIALIZATION": "initialization", "FEASIBILITY_PILOT": "recommendation",
                 "PRODUCTION_RECOMMENDATION": "recommendation", "INTERVENTION_EVALUATION": "evaluation"}[a.stage]
    cmd = [str(a.python), str(a.runner), "--stage", cmd_stage,
           "--lock", str(a.lock), "--contract", str(a.contract), "--lock-sha256", a.lock_sha256,
           "--source-root", str(a.source_root), "--generator-root", str(a.generator_root),
           "--private-root", str(a.private_root), "--public-output", str(a.public_output)]
    a.private_root.mkdir(parents=True, exist_ok=True)
    record = {"stage": a.stage, "stage_started_at_utc": now(), "prior_cumulative_seconds": prior,
             "prior_same_stage_elapsed_seconds": prior_same_stage,
             "stage_cap_seconds": a.stage_cap_seconds, "total_cap_seconds": a.total_cap_seconds,
             "rss_cap_bytes": a.rss_cap_bytes,
             "available_ram_bytes_at_start": psutil.virtual_memory().available,
             "disk_free_bytes_at_start": psutil.disk_usage(a.generator_root.parent if a.generator_root.parent.exists() else Path.cwd()).free}
    ledger["active_stage"] = {"stage": a.stage, "started_at_utc": record["stage_started_at_utc"],
                              "prior_cumulative_seconds": prior, "prior_same_stage_elapsed_seconds": prior_same_stage,
                              "elapsed_stage_seconds": 0.0}
    atomic_json(a.ledger, ledger)
    proc = subprocess.Popen(cmd, cwd=Path(__file__).resolve().parents[4])
    started = time.monotonic()
    peak = 0
    stop_reason = None
    heartbeat_path = a.private_root / "supervisor_heartbeat.json"
    fit_manifest_path = a.generator_root / "fitted_nodes/fit_manifest.json"
    while proc.poll() is None:
        stage_elapsed = time.monotonic() - started
        cumulative = prior + stage_elapsed
        rss, pids = tree(proc.pid)
        peak = max(peak, rss)
        fit_state = {}
        if fit_manifest_path.exists():
            try:
                fit_state = json.loads(fit_manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                fit_state = {"read_error": True}
        active = {}
        active_path = a.generator_root / "fitted_nodes/active_node.json"
        if active_path.exists():
            try:
                active = json.loads(active_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                active = {"read_error": True}
        state = {}
        state_path = a.private_root / "run_state.json"
        if state_path.exists():
            try:
                state = json.loads(state_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                state = {"read_error": True}
        hb = {"schema": "S7_V4_HEARTBEAT_V1", "stage": a.stage, "timestamp_utc": now(),
              "current_node": active.get("node"), "current_node_parent_count": active.get("parent_count"),
              "completed_nodes": len(fit_state.get("completed_nodes", [])), "total_nodes": len(fit_state.get("identity", {}).get("nodes", [])),
              "completed_g0": state.get("completed_g0", 0), "completed_recommendations": state.get("completed_recommendations", 0),
              "stage_elapsed_seconds": stage_elapsed, "cumulative_elapsed_seconds": cumulative,
              "process_tree_rss_bytes": rss, "peak_process_tree_rss_bytes": peak,
              "generator_archive_bytes": disk_size(a.generator_root),
              "private_run_bytes": disk_size(a.private_root),
              "total_run_disk_bytes": disk_size(a.generator_root) + disk_size(a.private_root),
              "process_tree_pids": pids,
              "run_status": state.get("status", fit_state.get("status"))}
        atomic_json(heartbeat_path, hb)
        ledger["total_elapsed_seconds"] = prior + stage_elapsed
        ledger.setdefault("stage_elapsed_seconds", {})[a.stage] = prior_same_stage + stage_elapsed
        ledger["active_stage"] = {"stage": a.stage, "started_at_utc": record["stage_started_at_utc"],
                                  "prior_cumulative_seconds": prior,
                                  "prior_same_stage_elapsed_seconds": prior_same_stage,
                                  "elapsed_stage_seconds": stage_elapsed,
                                  "heartbeat_timestamp_utc": hb["timestamp_utc"]}
        atomic_json(a.ledger, ledger)
        if prior_same_stage + stage_elapsed >= a.stage_cap_seconds:
            stop_reason = "STAGE_WALL_CAP"
            stop_tree(proc.pid)
            break
        if cumulative >= a.total_cap_seconds:
            stop_reason = "CUMULATIVE_WALL_CAP"
            stop_tree(proc.pid)
            break
        if rss >= a.rss_cap_bytes:
            stop_reason = "AGGREGATE_PROCESS_TREE_RSS_CAP"
            stop_tree(proc.pid)
            break
        time.sleep(a.poll_seconds)
    try:
        code = proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        stop_tree(proc.pid)
        code = proc.poll()
    elapsed = time.monotonic() - started
    rss, pids = tree(proc.pid)
    peak = max(peak, rss)
    record.update({"stage_ended_at_utc": now(), "elapsed_stage_seconds": elapsed,
                   "cumulative_elapsed_seconds": prior + elapsed, "peak_process_tree_rss_bytes": peak,
                   "generator_archive_bytes": disk_size(a.generator_root),
                   "private_run_bytes": disk_size(a.private_root),
                   "total_run_disk_bytes": disk_size(a.generator_root) + disk_size(a.private_root),
                   "exit_code": code,
                   "stop_reason": stop_reason, "process_tree_pids_at_exit": pids,
                   "completed_nodes": len(json.loads(fit_manifest_path.read_text()).get("completed_nodes", [])) if fit_manifest_path.exists() else 0})
    ledger["total_elapsed_seconds"] = prior + elapsed
    ledger.setdefault("stage_elapsed_seconds", {})[a.stage] = prior_same_stage + elapsed
    ledger["stages"].append(record)
    ledger.pop("active_stage", None)
    atomic_json(a.ledger, ledger)
    atomic_json(a.private_root / "resource_report.json", {"schema": "S7_V4_RESOURCE_REPORT_V1", **record,
                                                           "cumulative_total_cap_seconds": a.total_cap_seconds})
    print(json.dumps({"stage": a.stage, **record}, sort_keys=True))
    if stop_reason or code != 0:
        raise SystemExit(code or 124)


if __name__ == "__main__":
    main()
