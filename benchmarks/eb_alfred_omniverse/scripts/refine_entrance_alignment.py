"""Further align the measured entrances after the inventory and storage corrections."""

import argparse
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path

from ..isaac_sim.scene import SCENE_DIRECTORY, load_scene
from .augment_reference_scenes import mapping
from .evaluate import load_compatibility_suite
from .finish_reference_layouts import distance, entrance_geometry, intersects, proxy
from .repair_entrance_positions import move_conflicts, reassociate_doors

LIMIT = 0.8


def solve(state, doors, windows, axes, transform, protected, max_shift=None):
    reassociate_doors(state, doors, axes, LIMIT)
    for i, door in enumerate(doors):
        if door["projection_gap_m"] > LIMIT:
            move_conflicts(
                state,
                door,
                doors,
                windows,
                axes[i],
                transform,
                protected,
                LIMIT,
                max_shift,
                20 if max_shift is not None else 180,
            )


def furniture_displacement(state, positions):
    return max(
        distance(o.position, positions[k][0])
        for k, o in state.objects.items()
        if o.category != "Doorway"
    )


def camera_intersections(state):
    return {
        o.object_id
        for o in state.objects.values()
        if not o.component_of and intersects(state.eye, (0, 0, 0), proxy(o))
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("splits-file", "data-root", "snapshots", "audit"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument(
        "--output", type=Path, default=SCENE_DIRECTORY / "reference_entrance_alignment.json"
    )
    parser.add_argument(
        "--initial-plan", type=Path, help="Reuse a previously solved unrestricted alignment"
    )
    args = parser.parse_args()
    initial_plan = json.loads(args.initial_plan.read_text()) if args.initial_plan else {}
    tasks, _ = load_compatibility_suite(args.splits_file, args.data_root)
    unique = {t.trajectory_id: t for t in tasks}
    output = {}
    report = {}
    for key, task in sorted(unique.items()):
        state = load_scene(task, include_reference_entrance_alignment=False)
        doors = [deepcopy(o) for o in state.openings if o.get("is_entrance")]
        if not any(d["projection_gap_m"] > LIMIT for d in doors):
            continue
        windows = [deepcopy(o) for o in state.openings if not o.get("is_entrance")]
        before = [d["projection_gap_m"] for d in doors]
        positions = {k: (o.position, o.yaw, o.approach_yaw) for k, o in state.objects.items()}
        snapshot = json.loads((args.snapshots / f"{key}.json").read_text())
        base = load_scene(
            task,
            include_reference_additions=False,
            include_reference_refinements=False,
            include_reference_completion=False,
            include_reference_finished=False,
            include_reference_entrance_refinement=False,
        )
        transform, _, _ = mapping(snapshot["objects"], base.objects, snapshot["reachable"])
        axes = []
        for d in doors:
            x, _, z = d["source"]["center"]
            p = transform((x, z))
            normal = d["source"]["normal_axis"]
            q = transform((x + (normal == 0), z + (normal == 2)))
            axes.append(0 if abs(p[0] - q[0]) > abs(p[1] - q[1]) else 1)
        protected = {
            task.object_target,
            task.parent_target,
            task.movable_target,
            task.toggle_target,
        }
        initial = deepcopy(state)
        initial_doors = deepcopy(doors)
        if cached := initial_plan.get(key):
            for object_id, placement in cached["updates"].items():
                state.objects[object_id] = replace(state.objects[object_id], **placement)
            doors = [deepcopy(d) for d in cached["openings"] if d.get("is_entrance")]
        else:
            solve(state, doors, windows, axes, transform, protected)
        # With the required positional tolerance met, avoid moving an entire
        # furniture assembly farther than necessary just to reduce a door's
        # residual by a few centimetres.
        largest_move = furniture_displacement(state, positions)
        if largest_move > 1.5:
            for max_shift in (1.0, 1.4):
                if largest_move <= max_shift:
                    break
                alternative = deepcopy(initial)
                alternative_doors = deepcopy(initial_doors)
                solve(
                    alternative, alternative_doors, windows, axes, transform, protected, max_shift
                )
                displacement = furniture_displacement(alternative, positions)
                if (
                    all(d["projection_gap_m"] <= LIMIT for d in alternative_doors)
                    and displacement < largest_move
                    and not camera_intersections(alternative) - camera_intersections(initial)
                ):
                    state, doors, largest_move = alternative, alternative_doors, displacement
                    break
        updates = {}
        for k, o in state.objects.items():
            old = positions[k]
            new = (o.position, o.yaw, o.approach_yaw)
            if old != new:
                updates[k] = {
                    field: v
                    for field, v, a in zip(("position", "yaw", "approach_yaw"), new, old)
                    if v != a
                }
        occupied = [
            proxy(o)
            for o in state.objects.values()
            if o.category != "Doorway" and not o.component_of
        ]
        clearances = []
        for d in doors:
            approach, aperture = entrance_geometry([d], state.room_bounds)
            clearances.append(
                {
                    "projection_gap_m": d["projection_gap_m"],
                    "approach_blockers": [o[2] for o in occupied if intersects(*approach[:2], o)],
                    "aperture_blockers": [o[2] for o in occupied if intersects(*aperture[:2], o)],
                }
            )
        output[key] = {
            "floor_plan": task.floor_plan,
            "updates": updates,
            "openings": windows + doors,
        }
        report[key] = {
            "floor_plan": task.floor_plan,
            "before": before,
            "after": clearances,
            "moved_objects": list(updates),
            "max_furniture_displacement_m": largest_move,
        }
        print(
            task.floor_plan,
            key,
            "before",
            ",".join(f"{v:.2f}" for v in before),
            "after",
            ",".join(f'{d["projection_gap_m"]:.2f}' for d in doors),
            "moved",
            len(updates),
            flush=True,
        )
    args.output.write_text(json.dumps(output, indent=2) + "\n")
    args.audit.parent.mkdir(parents=True, exist_ok=True)
    args.audit.write_text(json.dumps(report, indent=2) + "\n")
    print(
        "remaining",
        sum(d["projection_gap_m"] > LIMIT for r in report.values() for d in r["after"]),
        flush=True,
    )


if __name__ == "__main__":
    main()
