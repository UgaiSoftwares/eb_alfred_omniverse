"""Replay actions against the pinned upstream AI2-THOR environment."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys


def placement_snapshot(metadata, object_id):
    objects = {obj["objectId"]: obj for obj in metadata["objects"]}
    placed = objects.get(object_id)
    if placed is None:
        return None
    ids = [object_id, *(placed.get("parentReceptacles") or [])]
    return {
        key: {field: objects[key].get(field) for field in (
            "objectType", "parentReceptacles", "position", "rotation",
            "axisAlignedBoundingBox", "objectOrientedBoundingBox",
        )}
        for key in ids if key in objects
    }


def replay(env, task, split, actions_path, output, placement_metadata=False):
    actions = json.loads(actions_path.read_text(encoding="utf-8"))
    env.reset()
    met, total = env.env.get_goal_conditions_met()
    objects = env.env.last_event.metadata["objects"]
    target = env.env.task.get_targets()["object"]
    target_types = {target, target.removesuffix("Sliced")}
    initial_placements = [
        {"object": obj["objectId"], "parents": obj["parentReceptacles"]}
        for obj in objects if obj["objectType"] in target_types
    ]
    result = {
        "task": task,
        "split": split,
        "initial_gc": float(met / total),
        "initial_placements": initial_placements,
        "actions": [],
        "termination_reason": "agent_stopped",
    }
    for action in actions:
        held = []
        if placement_metadata:
            held = env.env.last_event.metadata.get("inventoryObjects", [])
        _, _, done, info = env.step(action)
        result["actions"].append({
            "action_description": info["action_description"],
            "last_action_success": bool(info["last_action_success"]),
            "env_feedback": info["env_feedback"],
            "sr": info["task_success"],
            "gc": info["task_progress"],
        })
        if placement_metadata and held and info["action_description"].startswith(("put down ", "drop ")):
            metadata = env.env.last_event.metadata
            result["actions"][-1]["placement"] = placement_snapshot(metadata, held[0]["objectId"])
            result["actions"][-1]["simulator_error"] = metadata.get("errorMessage")
        if done:
            if info["task_success"]:
                result["termination_reason"] = "success"
            elif info["env_step"] >= env._max_episode_steps:
                result["termination_reason"] = "step_limit"
            elif env._cur_invalid_actions >= env._max_invalid_actions:
                result["termination_reason"] = "invalid_action_limit"
            else:
                result["termination_reason"] = "upstream_done"
            break
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def capture_inventory(env, output, resolution):
    from PIL import Image

    env.reset()
    metadata = env.env.last_event.metadata
    fields = ("objectId", "name", "objectType", "position", "rotation",
              "axisAlignedBoundingBox", "objectOrientedBoundingBox", "parentReceptacles",
              "receptacleObjectIds", "pickupable", "receptacle", "openable",
              "toggleable", "visible", "isOpen", "isToggled", "distance", "sliceable")
    snapshot = {
        "task": env.dataset[0], "resolution": resolution,
        "objects": [{key: obj.get(key) for key in fields} for obj in metadata["objects"]],
        "agent": metadata.get("agent"), "scene_bounds": metadata.get("sceneBounds"),
        "camera_position": metadata.get("cameraPosition"), "fov": metadata.get("fov"),
        "reachable": env.env.reachable_positions, "name_to_id": env.name_to_id_dict,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    pending = output.with_suffix(".tmp")
    pending.write_text(json.dumps(snapshot, default=lambda value: value.tolist()) + "\n",
                       encoding="utf-8")
    pending.replace(output)
    Image.fromarray(env.env.last_event.frame).save(output.with_suffix(".png"))


def replay_suite(output, resolution, jobs, placement_metadata=False, inventory=False):
    script = Path(__file__).resolve()
    configs = script.parents[1] / "configs"
    manifest = json.loads((configs / "compatibility_suite.json").read_text(encoding="utf-8"))

    if inventory:
        manifest = list({entry["task"]: entry for entry in reversed(manifest)}.values())

    def run(entry):
        split, index = entry["split"], entry["index"]
        trajectory = entry["task"].rsplit("/", 1)[-1]
        destination = output / (f"{trajectory}.json" if inventory else f"{split}-{index}.json")
        if inventory and destination.is_file():
            return
        print(f"Replaying {split}[{index}]", flush=True)
        # Each process starts a fresh Unity instance so prior episodes cannot affect the replay.
        subprocess.run([
            *(["xvfb-run", "--auto-servernum", "-s", "-screen 0 1280x1024x24"] if inventory else []),
            sys.executable, str(script), "--split", split, "--index", str(index),
            *(["--inventory"] if inventory else ["--actions", str(configs / entry["replay"])]),
            "--output", str(destination),
            "--resolution", str(resolution),
            *(["--placement-metadata"] if placement_metadata else []),
        ], check=True)
        task = json.loads(destination.read_text(encoding="utf-8"))["task"]
        if (task["task"], task["repeat_idx"]) != (entry["task"], entry["repeat_idx"]):
            raise ValueError(f"Unexpected task at {split}[{index}]. Use the pinned upstream splits.")

    with ThreadPoolExecutor(max_workers=jobs) as executor:
        list(executor.map(run, manifest))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split")
    parser.add_argument("--index", type=int)
    parser.add_argument("--actions", type=Path)
    parser.add_argument("--compatibility-suite", action="store_true",
                        help="Write one reference JSON per bundled compatibility replay")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resolution", type=int, default=500)
    parser.add_argument("--jobs", type=int, default=1, help="Concurrent reference replays in suite mode")
    parser.add_argument("--placement-metadata", action="store_true",
                        help="Record AI2-THOR poses and bounds after placement attempts")
    parser.add_argument("--inventory", action="store_true",
                        help="Capture initial metadata and RGB once per trajectory instead of replaying actions")
    args = parser.parse_args()
    if args.jobs < 1 or (args.jobs != 1 and not args.compatibility_suite):
        parser.error("--jobs must be positive and values above one require --compatibility-suite")
    if args.compatibility_suite:
        if any(item is not None for item in (args.split, args.index, args.actions)):
            parser.error("--compatibility-suite supplies split, index, and actions")
        replay_suite(args.output, args.resolution, args.jobs, args.placement_metadata, args.inventory)
        return
    elif args.actions is None and not args.inventory:
        parser.error("--actions is required for a single replay")

    from embodiedbench.envs.eb_alfred import EBAlfEnv as reference

    reference.X_DISPLAY = os.environ["DISPLAY"].lstrip(":").split(".", 1)[0]
    split = args.split or "base"
    index = args.index if args.index is not None else 0
    with closing(reference.EBAlfEnv(eval_set=split, selected_indexes=[index],
                                   resolution=args.resolution)) as env:
        if args.inventory:
            capture_inventory(env, args.output, args.resolution)
        else:
            replay(env, env.dataset[0], split, args.actions, args.output, args.placement_metadata)


if __name__ == "__main__":
    main()
