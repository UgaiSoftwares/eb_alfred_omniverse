"""Compare reference placement outcomes and inspect the port's placement proxies."""

import argparse
from collections import Counter
import json
from pathlib import Path

from ..isaac_sim.scene import load_scene
from ..tasks.actions import parse
from .compare_replays import episode_key
from .evaluate import load_compatibility_suite


ENCLOSED_RECEPTACLES = {"Cabinet", "Drawer", "Fridge", "Microwave", "Safe"}
EPSILON = 1e-6


def placement_bounds(state, object_id):
    obj = state.objects[object_id]
    extent = obj.proxy_extent
    if obj.parent is None:
        return {"parent": None, "floor_gap_m": obj.position[2] - extent[2] / 2}

    target = state.objects[obj.parent]
    target_extent = target.proxy_extent
    margins = [
        (target_extent[i] - extent[i]) / 2 - abs(obj.position[i] - target.position[i])
        for i in range(3)
    ]
    surface = target.placement_z_offset
    if surface is None:
        surface = 0 if target.openable else target.size[2] / 2
    bottom = obj.position[2] - extent[2] / 2 - target.position[2]
    surfaces = set(target.placement_surfaces) or {surface}
    if target.placement_regions:
        surfaces = {region[4] for region in target.placement_regions}
    # Flat objects can share a stack in the same logical receptacle.
    for sibling in state.objects.values():
        if sibling is obj or sibling.parent!=obj.parent or sibling.category not in {
                "Newspaper","Book","CD","CreditCard","Cloth","HandTowel","Towel","Plate"}:
            continue
        if all(abs(obj.position[i]-sibling.position[i]) <= sibling.proxy_extent[i]/2
               for i in range(2)):
            top=sibling.position[2]+sibling.proxy_extent[2]/2-target.position[2]
            if abs(bottom-top)<.005:surfaces.add(top)
    support = min(surfaces, key=lambda height: abs(bottom-height))
    # A shelf divides the cavity, so the next measured level limits headroom.
    ceiling = min((height for height in surfaces if height > support+EPSILON),
                  default=target.size[2]/2)
    vertical_clearance = min(margins[2], ceiling-(bottom+extent[2]))
    overlap_ids = [
        other.object_id for other in state.objects.values()
        if other.parent == obj.parent and other.object_id != object_id
        and all(
            (extent[i] + other.proxy_extent[i]) / 2 - abs(obj.position[i] - other.position[i]) > EPSILON
            for i in range(3)
        )
    ]
    return {
        "parent": target.object_id,
        "horizontal_clearance_m": margins[:2],
        "vertical_clearance_m": vertical_clearance if target.category in ENCLOSED_RECEPTACLES else None,
        "support_gap_m": bottom - support,
        "selected_support_z_m": target.position[2] + support,
        "overlapping_sibling_proxies": overlap_ids,
    }


def audit_episode(task, episode, reference):
    state = load_scene(task)
    actions = episode["actions"]
    expected = reference["actions"]
    if len(actions) != len(expected):
        raise ValueError(f"{task.task_id}: action counts differ")

    for index, (actual, source) in enumerate(zip(actions, expected), 1):
        action = actual["action_description"]
        if action != source["action_description"]:
            raise ValueError(f"{task.task_id}: actions differ at step {index}")
        try:
            _, verb, target = parse(action, state.vocabulary())
        except ValueError:
            verb, target = "invalid", ""
        held = state.objects.get(state.holding)
        destination = state.objects.get(state.destination) if verb == "put" else None
        state, error = state.apply(verb, target)
        if verb not in {"put", "drop"}:
            continue
        if (not error) != actual["last_action_success"]:
            raise ValueError(f"{task.task_id}: placement replay differs at step {index}")
        result = {
            "task_id": task.task_id,
            "floor_plan": task.floor_plan,
            "split": task.split,
            "step": index,
            "action": action,
            "object": held.score_category if held else None,
            "destination": destination.category if destination else None,
            "reference_success": source["last_action_success"],
            "port_success": actual["last_action_success"],
            "reference_feedback": source["env_feedback"],
            "port_feedback": actual["env_feedback"],
            "proxy": placement_bounds(state, held.object_id) if held and state.holding is None else None,
        }
        if "placement" in source:
            result["reference_placement"] = source["placement"]
            result["reference_simulator_error"] = source.get("simulator_error")
        yield result


def summarize(rows):
    counts = Counter(placement_attempts=len(rows))
    for row in rows:
        counts["outcome_matches"] += row["reference_success"] == row["port_success"]
        counts["reference_rejections"] += not row["reference_success"]
        proxy = row["proxy"]
        if proxy and proxy["parent"]:
            counts["receptacle_placements"] += 1
            counts["overhangs"] += min(proxy["horizontal_clearance_m"]) < -EPSILON
            vertical = proxy["vertical_clearance_m"]
            counts["enclosed_proxy_exceeds_bounds"] += vertical is not None and vertical < -EPSILON
            counts["overlapping_sibling_placements"] += bool(proxy["overlapping_sibling_proxies"])
            counts["support_gap_exceeds_tolerance"] += abs(proxy["support_gap_m"]) > EPSILON
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--splits-file", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--episodes", type=Path, required=True)
    parser.add_argument("--reference-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    tasks, _ = load_compatibility_suite(args.splits_file, args.data_root)
    episodes = {}
    for line in args.episodes.read_text(encoding="utf-8").splitlines():
        episode = json.loads(line)
        episodes[episode_key(episode)] = episode
    references = {}
    for path in args.reference_dir.glob("*.json"):
        ref = json.loads(path.read_text(encoding="utf-8"))
        references[ref["split"], ref["task"]["task"], ref["task"]["repeat_idx"]] = ref
    rows = []
    for task in tasks:
        key = task.split, task.source_task_id, task.repeat_idx
        rows.extend(audit_episode(task, episodes[key], references[key]))
    result = {
        "summary": summarize(rows),
        "subsets": {
            split: summarize([row for row in rows if row["split"] == split])
            for split in sorted({task.split for task in tasks})
        },
        "placements": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))
    return int(result["summary"]["outcome_matches"] != len(rows))


if __name__ == "__main__":
    raise SystemExit(main())
