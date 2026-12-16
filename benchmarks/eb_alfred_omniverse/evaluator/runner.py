"""Replay or evaluate observation-driven agents and write episode logs."""

import json
from pathlib import Path
from time import perf_counter

from .metrics import aggregate
from ..env.environment import CONFIG


def evaluate(env, agent_factory, output, seed=0, agent_settings=None, subsets=None, resolution=None):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    records = []
    metadata = {
        **CONFIG,
        "isaac_sim": env.backend.version,
        "agent_settings": agent_settings or {},
        "observation": {"resolution": resolution, "detection_boxes": False},
    }
    with (output / "episodes.jsonl").open("w", encoding="utf-8") as stream:
        for task in env.tasks.values():
            start = perf_counter()
            actions = []
            exception = None
            score = {"sr": 0, "gc": 0, "goal_conditions": {}}
            initial_gc = None
            visual_assets = {}
            stage = "reset"
            try:
                observation = env.reset(task.task_id, seed)
                initial_gc = env.score()["gc"]
                visual_assets = dict(getattr(env.backend, "visual_assets", {}))
                stage = "agent"
                agent = agent_factory(task.task_id)
                while not env.termination_reason:
                    stage = "agent"
                    action = agent(observation, env.language_skill_set)
                    if action is None:
                        env.termination_reason = "agent_stopped"
                        break
                    stage = "step"
                    try:
                        observation, reward, _, info = env.step(action)
                    except Exception:
                        actions.append({"action_description": str(action), "last_action_success": False})
                        raise
                    actions.append({**info, "reward": reward, **env.score()})
                score = env.score()
                reason = env.termination_reason
            except Exception as exc:
                reason = ({"reset": "reset_error", "agent": "agent_error",
                           "step": "simulator_error"}[stage])
                exception = {"type": type(exc).__name__, "message": str(exc)}
            record = {
                **metadata,
                **score,
                "task_id": task.task_id,
                "source_task_id": task.source_task_id,
                "trajectory_id": task.trajectory_id,
                "source_split": task.source_split,
                "repeat_idx": task.repeat_idx,
                "floor_plan": task.floor_plan,
                "scene_version": env.scene_version,
                "visual_assets": visual_assets,
                "split": task.split,
                "instruction": task.instruction,
                "seed": seed,
                "initial_gc": initial_gc,
                "action_count": len(actions),
                "expert_action_count": task.expert_action_count,
                "actions": actions,
                "termination_reason": reason,
                "exception": exception,
                "elapsed_seconds": perf_counter() - start,
            }
            records.append(record)
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            stream.flush()
    summary = aggregate(records)
    for subset in subsets or ():
        summary.setdefault(subset, {"episodes": 0, "sr": None, "gc": None, "mean_action_count": None})
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary
