"""Read splits and trajectory annotations from local upstream checkouts."""

import json
from pathlib import Path

from ..tasks.spec import TaskSpec


EVAL_SETS = ("base", "common_sense", "complex_instruction", "spatial",
             "visual_appearance", "long_horizon")


def normalize(split, entry, trajectory):
    source_id = entry["task"]
    repeat = entry["repeat_idx"]
    if trajectory.get("repeat_idx", repeat) != repeat:
        raise ValueError(f"Annotation repeat index does not match {source_id}:{repeat}")
    scene = trajectory["scene"]
    params = trajectory["pddl_params"]
    plan = trajectory["plan"]
    return TaskSpec(
        task_id=f"{split}:{source_id}:{repeat}",
        source_task_id=source_id,
        trajectory_id=trajectory.get("task_id", source_id.rsplit("/", 1)[-1]),
        split=split,
        source_split=trajectory["split"],
        repeat_idx=repeat,
        instruction=entry["instruction"],
        task_type=trajectory["task_type"],
        object_target=params["object_target"],
        parent_target=params["parent_target"] or "",
        toggle_target=params["toggle_target"] or "",
        movable_target=params["mrecep_target"] or "",
        sliced=bool(params.get("object_sliced")),
        floor_plan=f'FloorPlan{scene["scene_num"]}',
        initial_conditions=scene,
        subgoals=tuple(item["planner_action"]["action"] for item in plan["high_pddl"]
                       if item["planner_action"]["action"] != "End"),
        expert_action_count=sum(item["api_action"]["action"] not in {"NoOp", "Stop", "End"}
                                for item in plan["low_actions"]),
    )


def load_split(splits_path, data_root, split, indexes=None):
    if split not in EVAL_SETS:
        raise ValueError(f"Unknown evaluation subset: {split}")
    entries = json.loads(Path(splits_path).read_text(encoding="utf-8"))[split]
    root = Path(data_root).resolve()
    indexes = range(len(entries)) if indexes is None else indexes
    for index in indexes:
        if not 0 <= index < len(entries):
            raise ValueError(f"Invalid index {index} for {split}")
        entry = entries[index]
        path = (root / entry["task"] / "pp" / f'ann_{entry["repeat_idx"]}.json').resolve()
        if not path.is_relative_to(root):
            raise ValueError(f"Trajectory path escapes dataset directory: {path}")
        yield normalize(split, entry, json.loads(path.read_text(encoding="utf-8")))
