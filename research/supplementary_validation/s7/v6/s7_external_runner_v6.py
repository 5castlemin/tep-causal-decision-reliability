"""S7 v5 recommendation runner using the verified v4 model archive."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
V2 = ROOT / "research/supplementary_validation/s7/v2"
V4 = ROOT / "research/supplementary_validation/s7/v4"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(V2))
sys.path.insert(0, str(V4))

from research.supplementary_validation.s7.v2 import s7_external_runner_v2 as base
from research.supplementary_validation.s7.v4 import s7_external_runner_v4 as v4
from research.supplementary_validation.s7.v6.s7_policy_acceleration_v6 import install_acceleration


def run(argv=None):
    # The v4 runner validates the v5 execution lock, loads the pinned source,
    # and verifies/reuses the same sealed model archive and training frame.
    # Only the outcome-blind recommendation implementation is accelerated.
    original_stage = base.recommendation_stage
    state = {}

    def accelerated_stage(args, contract, lock):
        profile, stats, restore = install_acceleration(
            importlib.import_module("research.original_objective.policy_engine"),
            importlib.import_module("research.within_task_repair_prioritization.s3_analysis"),
            base,
        )
        profile_path = Path(args.private_root) / "v5_function_profile.json"
        profile.configure_durable(profile_path, stats)
        task_zone_module = importlib.import_module("task_zone_v2")
        task_zone_module.task_zone_v2 = profile.wrap("task_zone_v2", task_zone_module.task_zone_v2)
        state.update(profile=profile, stats=stats, restore=restore)
        try:
            result = original_stage(args, contract, lock)
            profile.flush(force=True)
            return result
        finally:
            restore()

    base.recommendation_stage = accelerated_stage
    try:
        v4.run(argv)
    finally:
        base.recommendation_stage = original_stage
        if state.get("profile"):
            state["profile"].flush(force=True)


if __name__ == "__main__":
    run()

