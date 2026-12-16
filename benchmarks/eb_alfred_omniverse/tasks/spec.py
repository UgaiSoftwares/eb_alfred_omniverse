"""Simulator-independent episode data."""

from dataclasses import dataclass


TASK_TYPES = {
    "pick_and_place_simple",
    "pick_two_obj_and_place",
    "look_at_obj_in_light",
    "pick_heat_then_place_in_recep",
    "pick_cool_then_place_in_recep",
    "pick_clean_then_place_in_recep",
    "pick_and_place_with_movable_recep",
}


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    source_task_id: str
    trajectory_id: str
    split: str
    source_split: str
    repeat_idx: int
    instruction: str
    task_type: str
    object_target: str
    parent_target: str
    toggle_target: str
    movable_target: str
    sliced: bool
    floor_plan: str
    initial_conditions: dict
    subgoals: tuple[str, ...]
    expert_action_count: int

    def __post_init__(self):
        if self.task_type not in TASK_TYPES:
            raise ValueError(f"Unsupported task type: {self.task_type}")
        if not self.object_target or not self.instruction or self.repeat_idx < 0:
            raise ValueError(f"Invalid task metadata: {self.task_id}")
        if self.task_type == "look_at_obj_in_light":
            if not self.toggle_target:
                raise ValueError("Light task requires a toggle target")
        elif not self.parent_target:
            raise ValueError("Placement task requires a parent target")
        if self.task_type == "pick_and_place_with_movable_recep" and not self.movable_target:
            raise ValueError("Nested placement requires a movable receptacle target")
