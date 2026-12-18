"""Correct outlying entrance positions while preserving the restored inventory.

The existing source-to-port transform is retained. Search perimeter and measured
partition planes, then move interfering furniture with its attached contents as
needed. Other openings and objects remain in place wherever possible.
"""

import argparse
from collections import defaultdict
from copy import deepcopy
from itertools import permutations
import json
from math import hypot
from pathlib import Path

from ..isaac_sim.scene import SCENE_DIRECTORY, load_scene
from .augment_reference_scenes import mapping
from .evaluate import load_compatibility_suite
from .finish_reference_layouts import (
    WALLS,
    WALL_OBJECTS,
    axis_extent,
    axis_position,
    clear,
    distance,
    entrance_geometry,
    grid,
    intersects,
    proxy,
)

LIMIT = 1.5
PANEL_WIDTH = 0.12


def partition_panels(door):
    if not (part := door.get("partition")):
        return []
    axis, fixed = part["axis"], part["fixed"]
    along, half = door["along"], door["width"] / 2
    return [
        (
            axis_position(axis, fixed, (low + high) / 2, 1.25),
            axis_extent(axis, 0.08, high - low, 2.5),
            "partition wall",
        )
        for low, high in ((part["low"], along - half), (along + half, part["high"]))
        if high > low + 0.001
    ]


def geometry(door, bounds):
    return [*entrance_geometry([door], bounds), *partition_panels(door)]


def update_door(state, door, placement):
    for field in ("side", "along", "mapped_xy", "projection_gap_m"):
        door[field] = placement[field]
    if placement.get("partition"):
        door["partition"] = dict(placement["partition"])
        yaw = 0 if door["partition"]["axis"] == 0 else 90
    else:
        door.pop("partition", None)
        yaw = WALLS[door["side"]][2]
    if obj := state.objects.get(door.get("object_id")):
        obj.position = (*door["mapped_xy"], door["center_z"])
        obj.yaw = yaw
        obj.approach_yaw = yaw


def reassociate_doors(state, doors, axes, limit=LIMIT):
    """Correct a crossed source assignment when identical doors share a wall."""
    groups = defaultdict(list)
    for i, door in enumerate(doors):
        groups[
            (
                axes[i],
                round(door["width"], 3),
                round(door["height"], 3),
                door["source"]["closed_leaf"],
                bool(door.get("object_id")),
            )
        ].append(i)
    for ids in groups.values():
        if len(ids) < 2 or not any(doors[i]["projection_gap_m"] > limit for i in ids):
            continue
        original = [deepcopy(doors[i]) for i in ids]

        def score(order):
            gaps = [
                distance(original[j]["mapped_xy"], original[i]["source_mapped_xy"])
                for i, j in enumerate(order)
            ]
            return sum(g > limit for g in gaps), sum(gaps)

        order = min(permutations(range(len(ids))), key=score)
        if score(order) >= score(range(len(ids))):
            continue
        for i, j in enumerate(order):
            placement = deepcopy(original[j])
            placement["projection_gap_m"] = distance(
                placement["mapped_xy"], original[i]["source_mapped_xy"]
            )
            update_door(state, doors[ids[i]], placement)


def object_groups(state):
    """Keep children, logical components, and separated appliance pieces together."""
    objects = state.objects
    parent = {key: key for key, o in objects.items() if o.category != "Doorway"}

    def root(key):
        while parent[key] != key:
            key = parent[key]
        return key

    def join(a, b):
        if a in parent and b in parent:
            parent[root(a)] = root(b)

    for obj in objects.values():
        for link in (obj.parent, obj.component_of):
            if link:
                join(obj.object_id, link)
    # The referenced shower body and its independently rendered panels are one assembly.
    for panel in objects.values():
        if panel.category in {"ShowerDoor", "ShowerGlass"}:
            bodies = [
                o
                for o in objects.values()
                if o.category == "ShowerCabin" and distance(o.position, panel.position) < 0.7
            ]
            if bodies:
                join(
                    panel.object_id,
                    min(bodies, key=lambda o: distance(o.position, panel.position)).object_id,
                )
        elif panel.category == "Faucet":
            sinks = [
                o
                for o in objects.values()
                if o.category in {"SinkBasin", "BathtubBasin"}
                and distance(o.position, panel.position) < 0.55
            ]
            if sinks:
                join(
                    panel.object_id,
                    min(sinks, key=lambda o: distance(o.position, panel.position)).object_id,
                )
        elif panel.category == "ShowerCurtain":
            tubs = [
                o
                for o in objects.values()
                if o.category == "BathtubBasin" and distance(o.position, panel.position) < 1.0
            ]
            if tubs:
                join(
                    panel.object_id,
                    min(tubs, key=lambda o: distance(o.position, panel.position)).object_id,
                )
    # Counters and basins positioned on an underlying furniture body must move together.
    for surface in objects.values():
        if surface.category not in {"CounterTop", "SinkBasin"} or surface.parent:
            continue
        x, y, z = surface.position
        sx, sy, sz = surface.proxy_extent
        supports = [
            o
            for o in objects.values()
            if o is not surface
            and o.category in {"Cabinet", "Dresser", "CounterTop"}
            and abs(o.position[0] - x) < o.proxy_extent[0] / 2 + 0.02
            and abs(o.position[1] - y) < o.proxy_extent[1] / 2 + 0.02
            and abs(o.position[2] + o.proxy_extent[2] / 2 - (z + sz / 2)) < 0.15
        ]
        if supports:
            join(
                surface.object_id,
                min(supports, key=lambda o: distance(o.position, surface.position)).object_id,
            )
    groups = defaultdict(list)
    for key in parent:
        groups[root(key)].append(objects[key])
    lookup = {o.object_id: key for key, group in groups.items() for o in group}
    return dict(groups), lookup


def group_extent(group):
    return tuple(
        (
            min(o.position[a] - o.proxy_extent[a] / 2 for o in group),
            max(o.position[a] + o.proxy_extent[a] / 2 for o in group),
        )
        for a in range(3)
    )


def group_penalty(group, protected):
    if any(o.category == "Window" for o in group):
        return float("inf")
    # Prefer moving supplementary furniture, keep authored task targets where possible.
    n = sum(o.category in protected for o in group)
    return 0.35 + 0.12 * min(len(group), 8) + 0.6 * n


def move_group(group, bounds, obstacles, max_shift=None):
    """Translate a complete furniture assembly to the nearest available slot."""
    extent = group_extent(group)
    # A wall-mounted piece should retain its attachment plane and height.
    roots = [o for o in group if not o.parent and not o.component_of]
    mounted = [
        o
        for o in roots
        if o.position[2] - o.proxy_extent[2] / 2 > 0.65
        and o.category in WALL_OBJECTS | {"Cabinet", "Shelf"}
    ]
    locks = set()
    for o in mounted:
        axis = 0 if o.proxy_extent[0] <= o.proxy_extent[1] else 1
        if (
            min(
                abs(o.position[axis] - bounds[axis * 2]),
                abs(o.position[axis] - bounds[axis * 2 + 1]),
            )
            < o.proxy_extent[axis] / 2 + 0.18
        ):
            locks.add(axis)
    axes = []
    for axis in (0, 1):
        low = bounds[axis * 2] + 0.015 - extent[axis][0]
        hi = bounds[axis * 2 + 1] - 0.015 - extent[axis][1]
        if axis in locks:
            axes.append([0.0])
            continue
        if low > hi:
            return None
        coords = grid(low, hi, 0, 0.12)
        for center, size, _ in obstacles:
            for v in (
                center[axis] - size[axis] / 2 - extent[axis][1] - 0.01,
                center[axis] + size[axis] / 2 - extent[axis][0] + 0.01,
            ):
                if low <= v <= hi:
                    coords.append(v)
        if max_shift is not None:
            coords = [v for v in coords if abs(v) <= max_shift]
        axes.append(sorted(set(coords), key=lambda v: (abs(v), v)))
    # A coarse bounding box test makes this fast for assemblies with many contents.
    center = tuple((a + b) / 2 for a, b in extent)
    size = tuple(b - a for a, b in extent)
    for dx, dy in sorted(((x, y) for x in axes[0] for y in axes[1]), key=lambda p: (hypot(*p), p)):
        if max_shift is not None and hypot(dx, dy) > max_shift:
            break
        pos = (center[0] + dx, center[1] + dy, center[2])
        nearby = [o for o in obstacles if intersects(pos, size, o)]
        if all(
            clear((o.position[0] + dx, o.position[1] + dy, o.position[2]), o.proxy_extent, nearby)
            for o in group
        ):
            return dx, dy
    return None


def measured_span(door, transform, axis):
    source = door["source"]
    span = source.get("source_wall_span")
    if span:
        x, _, z = source["center"]
        points = [transform((x, v) if source["normal_axis"] == 0 else (v, z)) for v in span]
        low, high = sorted(p[1 - axis] for p in points)
        center = door["source_mapped_xy"][1 - axis]
        half = door["width"] / 2
        return max(PANEL_WIDTH, center - low - half), max(PANEL_WIDTH, high - center - half)
    # The measured frame itself supplies the minimum jamb support even when
    # the surrounding wall mesh was not recoverable in the legacy build.
    return PANEL_WIDTH, PANEL_WIDTH


def candidates(door, axis, bounds, limit=LIMIT):
    p = door["source_mapped_xy"]
    half = door["width"] / 2
    j = (1 - axis) * 2
    i = axis * 2
    for side, (index, _, _) in WALLS.items():
        if index // 2 != axis:
            continue
        fixed = bounds[index]
        for along in grid(bounds[j] + half + 0.06, bounds[j + 1] - half - 0.06, p[1 - axis], 0.05):
            mapped = axis_position(axis, fixed, along, 0)[:2]
            gap = distance(mapped, p)
            if gap <= limit:
                candidate = dict(
                    door, side=side, along=along, mapped_xy=list(mapped), projection_gap_m=gap
                )
                candidate.pop("partition", None)
                yield candidate
    for fixed in grid(bounds[i] + 0.52, bounds[i + 1] - 0.52, p[axis], 0.075):
        for along in grid(
            bounds[j] + half + PANEL_WIDTH, bounds[j + 1] - half - PANEL_WIDTH, p[1 - axis], 0.075
        ):
            mapped = axis_position(axis, fixed, along, 0)[:2]
            gap = distance(mapped, p)
            if gap > limit:
                continue
            # Start with minimum adjoining panels and extend toward the measured wall edges after packing.
            part = {
                "axis": axis,
                "fixed": fixed,
                "low": along - half - PANEL_WIDTH,
                "high": along + half + PANEL_WIDTH,
            }
            yield dict(
                door,
                side="partition",
                along=along,
                mapped_xy=list(mapped),
                projection_gap_m=gap,
                partition=part,
            )


def trim_partition(candidate, obstacles, bounds, transform):
    part = candidate.get("partition")
    if not part:
        return
    axis = part["axis"]
    fixed = part["fixed"]
    along = candidate["along"]
    half = candidate["width"] / 2
    j = (1 - axis) * 2
    left, right = measured_span(candidate, transform, axis)
    low = max(bounds[j], along - half - left)
    high = min(bounds[j + 1], along + half + right)
    for center, size, _ in obstacles:
        if abs(center[axis] - fixed) >= size[axis] / 2 + 0.04:
            continue
        a = center[1 - axis] - size[1 - axis] / 2 - 0.005
        b = center[1 - axis] + size[1 - axis] / 2 + 0.005
        if b <= along - half:
            low = max(low, b)
        elif a >= along + half:
            high = min(high, a)
    part["low"] = min(low, along - half - PANEL_WIDTH)
    part["high"] = max(high, along + half + PANEL_WIDTH)


def move_conflicts(
    state,
    door,
    doors,
    windows,
    axis,
    transform,
    protected,
    limit=LIMIT,
    max_shift=None,
    max_attempts=180,
):
    bounds = state.room_bounds
    groups, lookup = object_groups(state)
    penalties = {k: group_penalty(v, protected) for k, v in groups.items()}
    occupied = [
        proxy(o) for o in state.objects.values() if o.category != "Doorway" and not o.component_of
    ]
    fixed = [r for d in doors if d is not door for r in geometry(d, bounds)]
    ranked = []
    for candidate in candidates(door, axis, bounds, limit):
        volumes = geometry(candidate, bounds)
        if any(not clear(*r[:2], fixed) for r in volumes):
            continue
        if any(intersects(state.eye, (0.16, 0.16, 0.16), r) for r in partition_panels(candidate)):
            continue
        if not candidate.get("partition") and any(
            w["side"] == candidate["side"]
            and abs(w["along"] - candidate["along"]) < (w["width"] + candidate["width"]) / 2 + 0.05
            and w["center_z"] - w["height"] / 2 < candidate["height"]
            for w in windows
        ):
            continue
        blockers = {lookup[o[2]] for o in occupied if any(intersects(*r[:2], o) for r in volumes)}
        if any(penalties[k] == float("inf") for k in blockers):
            continue
        score = candidate["projection_gap_m"] + sum(penalties[k] for k in blockers)
        ranked.append((score, candidate["projection_gap_m"], candidate, blockers))
    ranked.sort(key=lambda v: (v[0], v[1]))
    for _, _, candidate, blockers in ranked[:max_attempts]:
        volumes = geometry(candidate, bounds)
        untouched = [p for p in occupied if lookup[p[2]] not in blockers]
        obstacles = untouched + fixed + volumes
        moves = {}
        for key in sorted(
            blockers, key=lambda k: (-sum(b - a for a, b in group_extent(groups[k])[:2]), k)
        ):
            group = groups[key]
            shift = move_group(group, bounds, obstacles, max_shift)
            if shift is None:
                break
            dx, dy = shift
            moves[key] = shift
            obstacles.extend(
                (
                    (o.position[0] + dx, o.position[1] + dy, o.position[2]),
                    o.proxy_extent,
                    o.object_id,
                )
                for o in group
                if not o.component_of
            )
        else:
            for key, (dx, dy) in moves.items():
                for obj in groups[key]:
                    obj.position = (obj.position[0] + dx, obj.position[1] + dy, obj.position[2])
            trim_partition(
                candidate,
                [
                    proxy(o)
                    for o in state.objects.values()
                    if o.category != "Doorway" and not o.component_of
                ]
                + fixed,
                bounds,
                transform,
            )
            update_door(state, door, candidate)
            return True
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("splits-file", "data-root", "snapshots", "audit"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument(
        "--output", type=Path, default=SCENE_DIRECTORY / "reference_entrance_refinement.json"
    )
    args = parser.parse_args()
    tasks, _ = load_compatibility_suite(args.splits_file, args.data_root)
    unique = {t.trajectory_id: t for t in tasks}
    output = {}
    report = {}
    for key, task in sorted(unique.items()):
        state = load_scene(task, include_reference_entrance_refinement=False)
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
        reassociate_doors(state, doors, axes)
        protected = {
            task.object_target,
            task.parent_target,
            task.movable_target,
            task.toggle_target,
        }
        for i, door in enumerate(doors):
            if door["projection_gap_m"] > LIMIT:
                move_conflicts(state, door, doors, windows, axes[i], transform, protected)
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
