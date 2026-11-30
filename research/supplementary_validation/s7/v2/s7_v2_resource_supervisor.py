"""Durable cumulative-time/RSS supervisor for corrected S7 v2 stages."""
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


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    with tmp.open("xb") as stream:
        stream.write(json.dumps(value, sort_keys=True, indent=2).encode() + b"\n")
    os.replace(tmp, path)


def tree_rss(root_pid: int) -> tuple[int, list[int]]:
    try:
        root = psutil.Process(root_pid)
        procs = [root, *root.children(recursive=True)]
    except psutil.Error:
        return 0, []
    rss = pids = 0
    live = []
    for proc in procs:
        try:
            rss += proc.memory_info().rss
            live.append(proc.pid)
        except psutil.Error:
            pass
    return rss, live


def stop_tree(root_pid: int):
    try:
        root = psutil.Process(root_pid)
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("recommendation", "evaluation"), required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--runner", type=Path, required=True)
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--lock-sha256", required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--private-root", type=Path, required=True)
    parser.add_argument("--public-output", type=Path, required=True)
    parser.add_argument("--wall-cap-seconds", type=int, required=True)
    parser.add_argument("--rss-cap-bytes", type=int, required=True)
    parser.add_argument("--prior-elapsed-seconds", type=float, default=0.0)
    parser.add_argument("--poll-seconds", type=float, default=2.0)
    args = parser.parse_args()

    priv = args.private_root
    if args.stage == "evaluation":
        state_file = priv / "run_state.json"
        seal_file = priv / "recommendations.json"
        if not state_file.exists() or not seal_file.exists():
            raise SystemExit("evaluation blocked: recommendation completion/seal missing")
        state = json.loads(state_file.read_text(encoding="utf-8"))
        seal = json.loads(seal_file.read_text(encoding="utf-8"))
        if state.get("status") != "RECOMMENDATION_COMPLETE" or seal.get("outcomes_read") is not False:
            raise SystemExit("evaluation blocked: recommendation stage is not sealed")

    report_path = priv / "resource_report.json"
    if report_path.exists():
        prior = json.loads(report_path.read_text(encoding="utf-8"))
        args.prior_elapsed_seconds += float(prior.get("cumulative_elapsed_seconds", 0.0))
    started = time.monotonic()
    stage_started_at = utc_now()
    cmd = [str(args.python), str(args.runner), "--stage", args.stage,
           "--lock-sha256", args.lock_sha256, "--lock", str(args.lock),
           "--contract", str(args.contract), "--source-root", str(args.source_root),
           "--private-root", str(priv), "--public-output", str(args.public_output)]
    proc = subprocess.Popen(cmd, cwd=Path(__file__).resolve().parents[4])
    peak = 0
    stop_reason = None
    heartbeat_path = priv / "supervisor_heartbeat.json"
    while proc.poll() is None:
        elapsed = time.monotonic() - started
        cumulative = args.prior_elapsed_seconds + elapsed
        rss, pids = tree_rss(proc.pid)
        peak = max(peak, rss)
        state = {}
        state_file = priv / "run_state.json"
        if state_file.exists():
            try:
                state = json.loads(state_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                state = {"state_read_error": True}
        hb = {"stage": args.stage, "timestamp_utc": utc_now(), "pid": proc.pid,
              "current_g0": state.get("completed_g0"),
              "completed_g0": state.get("completed_g0", 0),
              "completed_recommendations": state.get("completed_recommendations", 0),
              "run_status": state.get("status"), "elapsed_stage_seconds": elapsed,
              "cumulative_elapsed_seconds": cumulative, "process_tree_rss_bytes": rss,
              "peak_process_tree_rss_bytes": peak, "process_tree_pids": pids}
        # Let a new runner initialize its private root. Writing the first
        # heartbeat here would make an empty directory look like an unknown
        # prior attempt to the runner's fail-closed resume check.
        if priv.exists():
            atomic_json(heartbeat_path, hb)
        if cumulative >= args.wall_cap_seconds:
            stop_reason = "CUMULATIVE_WALL_CAP"
            stop_tree(proc.pid)
            break
        if rss >= args.rss_cap_bytes:
            stop_reason = "AGGREGATE_PROCESS_TREE_RSS_CAP"
            stop_tree(proc.pid)
            break
        time.sleep(args.poll_seconds)
    try:
        return_code = proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        stop_tree(proc.pid)
        return_code = proc.poll()
    elapsed = time.monotonic() - started
    rss, pids = tree_rss(proc.pid)
    peak = max(peak, rss)
    cumulative = args.prior_elapsed_seconds + elapsed
    final_state = {}
    state_file = priv / "run_state.json"
    if state_file.exists():
        try:
            final_state = json.loads(state_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            final_state = {"state_read_error": True}
    report = {"schema": "S7_V2_RESOURCE_REPORT_V1", "stage": args.stage,
              "stage_started_at_utc": stage_started_at, "stage_ended_at_utc": utc_now(),
              "elapsed_stage_seconds": elapsed, "prior_elapsed_seconds": args.prior_elapsed_seconds,
              "cumulative_elapsed_seconds": cumulative, "configured_wall_cap_seconds": args.wall_cap_seconds,
              "configured_aggregate_process_tree_rss_cap_bytes": args.rss_cap_bytes,
              "peak_observed_process_tree_rss_bytes": peak, "exit_code": return_code,
              "stop_reason": stop_reason, "run_status": final_state.get("status"),
              "completed_g0": final_state.get("completed_g0", 0),
              "completed_recommendations": final_state.get("completed_recommendations", 0),
              "last_heartbeat": str(heartbeat_path), "process_tree_pids_at_exit": pids}
    atomic_json(report_path, report)
    print(json.dumps(report, sort_keys=True))
    if stop_reason or return_code != 0:
        raise SystemExit(return_code or 124)


if __name__ == "__main__":
    main()
