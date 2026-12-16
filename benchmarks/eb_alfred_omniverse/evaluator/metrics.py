"""Goal predicates and episode-weighted EB-ALFRED aggregation."""


PROCESS = {
    "pick_heat_then_place_in_recep": "heated",
    "pick_cool_then_place_in_recep": "cooled",
    "pick_clean_then_place_in_recep": "cleaned",
}


def goal_conditions(task, state):
    category = task.object_target + ("Sliced" if task.sliced else "")
    objects = [obj for obj in state.objects.values()
               if obj.pickupable and category in obj.score_category]
    parents = {obj.object_id for obj in state.objects.values()
               if obj.receptacle and task.parent_target in obj.category}
    placed = [obj for obj in objects if obj.parent in parents]
    count = 2 if task.task_type == "pick_two_obj_and_place" else 1
    goals = {}
    if task.sliced:
        goals.update({f"sliced_{i}": len(objects) >= i for i in range(1, count + 1)})
    if task.task_type == "look_at_obj_in_light":
        goals["holding"] = any(obj.object_id == state.holding for obj in objects)
        goals["visible_light_on"] = any(
            task.toggle_target in obj.category and obj.toggleable and obj.toggled
            and state.visible(obj) for obj in state.objects.values()
        )
    elif task.task_type == "pick_and_place_with_movable_recep":
        movables = [obj for obj in state.objects.values()
                    if obj.pickupable and task.movable_target in obj.category]
        filled = {obj.parent for obj in objects}
        goals["object_in_movable"] = any(obj.object_id in filled for obj in movables)
        goals["movable_in_parent"] = any(obj.parent in parents for obj in movables)
        goals["stack_in_parent"] = any(
            obj.object_id in filled and any(parent.object_id in parents for parent in state.ancestors(obj))
            for obj in movables
        )
    else:
        max_placed = max((sum(obj.parent == parent for obj in placed) for parent in parents), default=0)
        goals.update({f"placed_{i}": max_placed >= i for i in range(1, count + 1)})
        if operation := PROCESS.get(task.task_type):
            goals[operation] = any(operation in obj.processes for obj in objects)
            goals[f"placed_and_{operation}"] = any(operation in obj.processes for obj in placed)
    return goals


def aggregate(records):
    groups = {"all": records}
    for record in records:
        groups.setdefault(record["split"], []).append(record)
    return {
        key: {
            "episodes": len(group),
            "sr": sum(record["sr"] for record in group) / len(group) if group else None,
            "gc": sum(record["gc"] for record in group) / len(group) if group else None,
            "mean_action_count": sum(record["action_count"] for record in group) / len(group) if group else None,
        }
        for key, group in groups.items()
    }
