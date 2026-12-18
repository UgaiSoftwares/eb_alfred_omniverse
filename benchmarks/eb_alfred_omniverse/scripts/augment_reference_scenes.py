"""Generate supplementary scene objects from official reset metadata.

The input contains one snapshot per trajectory, captured after restoring the
official initial conditions. The authored task objects remain the anchors for
position mapping. No goal or replay action data is used to select additions.
"""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import json
from math import atan2, degrees, hypot, radians, sin, cos
from pathlib import Path
from statistics import median

from ..isaac_sim.backend import FALLBACK_PROPS, ROOM_PROPS, REFERENCE_PROPS, BUNDLED_CENTRAL_MODELS
from ..isaac_sim.scene import SCENE_DIRECTORY, load_scene
from .evaluate import load_compatibility_suite

# Dimensions in metres for source categories absent from the authored layouts.
DIMENSIONS = {
    "AlarmClock": (0.14, 0.08, 0.14),
    "BasketBall": (0.24, 0.24, 0.24),
    "Boots": (0.28, 0.23, 0.25),
    "Chair": (0.42, 0.43, 0.88),
    "Kettle": (0.21, 0.18, 0.23),
    "Laptop": (0.24, 0.32, 0.22),
    "LaundryHamper": (0.42, 0.42, 0.56),
    "TeddyBear": (0.20, 0.24, 0.32),
    "Television": (0.15, 0.62, 0.44),
    "Toaster": (0.20, 0.29, 0.19),
    "HousePlant": (0.30, 0.30, 0.55),
    "Mirror": (0.055, 0.55, 0.72),
    "LightSwitch": (0.025, 0.075, 0.115),
    "Blinds": (0.07, 0.78, 0.88),
    "Window": (0.09, 0.88, 0.92),
    "Curtains": (0.09, 0.94, 1.25),
    "ShowerCurtain": (0.08, 1.30, 1.60),
    "ShowerHead": (0.16, 0.12, 0.35),
    "Glassbottle": (0.07, 0.07, 0.23),
    "WineBottle": (0.08, 0.08, 0.30),
    "PaperTowelRoll": (0.13, 0.13, 0.27),
    "SaltShaker": (0.05, 0.05, 0.09),
    "PepperShaker": (0.05, 0.05, 0.09),
    "ScrubBrush": (0.16, 0.07, 0.06),
    "Towel": (0.28, 0.38, 0.045),
    "TowelHolder": (0.10, 0.45, 0.07),
}
FOOD = {"Apple", "Bread", "Egg", "Lettuce", "Potato", "Tomato"}
WALL = {
    "Blinds",
    "Curtains",
    "LightSwitch",
    "Mirror",
    "ShowerCurtain",
    "ShowerHead",
    "TowelHolder",
    "Window",
}
VISUAL_ALIASES = {
    "Towel": "props/fallback/folded_towel.usdc",
    "TowelHolder": "props/hand_towel_holder_katorlegaz.usda",
}
CATEGORY_ALIASES = {"Sink": "SinkBasin", "Bathtub": "BathtubBasin"}


def xy(obj):
    p = obj["position"]
    return p["x"], p["z"]


def mapping(reference, authored, reachable):
    """Estimate a scaled horizontal alignment from unambiguous static anchors."""
    source = defaultdict(list)
    target = defaultdict(list)
    for obj in reference:
        if not obj["pickupable"]:
            source[obj["objectType"]].append(obj)
    for obj in authored.values():
        if not obj.pickupable:
            target[obj.category].append(obj)
    pairs = [
        (xy(items[0]), target[cat][0].position[:2])
        for cat, items in source.items()
        if len(items) == len(target[cat]) == 1
    ]
    if len(pairs) < 2:
        cx = median([p[0] for p in reachable] or [0])
        cy = median([p[2] for p in reachable] or [0])
        return lambda p: (p[0] - cx, p[1] - cy), 1.0, 0
    a = tuple(sum(p[0][i] for p in pairs) / len(pairs) for i in range(2))
    b = tuple(sum(p[1][i] for p in pairs) / len(pairs) for i in range(2))
    rotations = [(1, 0), (0, 1), (-1, 0), (0, -1)]
    best = None
    for index, (c, s) in enumerate(rotations):
        rotate = lambda p: (c * p[0] - s * p[1], s * p[0] + c * p[1])
        deltas = [
            (rotate((p[0] - a[0], p[1] - a[1])), (q[0] - b[0], q[1] - b[1])) for p, q in pairs
        ]
        denominator = sum(x * x + y * y for (x, y), _ in deltas)
        scale = max(
            0.35,
            min(1.4, sum(x * u + y * v for (x, y), (u, v) in deltas) / max(denominator, 0.001)),
        )
        error = sum((scale * x - u) ** 2 + (scale * y - v) ** 2 for (x, y), (u, v) in deltas)
        if best is None or error < best[0]:
            best = error, scale, index
    _, scale, index = best
    c, s = rotations[index]
    return (
        lambda p: (
            b[0] + scale * (c * (p[0] - a[0]) - s * (p[1] - a[1])),
            b[1] + scale * (s * (p[0] - a[0]) + c * (p[1] - a[1])),
        ),
        scale,
        index * 90,
    )


def collides(position, size, occupied, parent):
    return any(
        item["object_id"] != parent
        and all(
            abs(position[i] - item["position"][i]) < (size[i] + item["size"][i]) * 0.48
            for i in range(3)
        )
        for item in occupied
    )


def candidate_position(item, size, parent, source_parent, transform, occupied):
    x, y = transform(xy(item))
    if parent:
        px, py, pz = parent["position"]
        sx, sy, sz = parent["size"]
        ax, ay = transform(xy(source_parent))
        dx, dy = x - ax, y - ay
        limits = (max(0, (sx - size[0]) / 2), max(0, (sy - size[1]) / 2))
        if size[0] > sx * 1.15 or size[1] > sy * 1.15:
            return None
        x, y = px + max(-limits[0], min(limits[0], dx)), py + max(-limits[1], min(limits[1], dy))
        surface = parent.get("placement_z_offset")
        if surface is None:
            surface = 0 if parent.get("openable") else sz / 2
        z = pz + surface + size[2] / 2
        candidates = [(x, y, z)] + [
            (px + i * limits[0], py + j * limits[1], z) for i in (-1, 0, 1) for j in (-1, 0, 1)
        ]
    elif item["objectType"] in WALL:
        x, y, z = 1.278 - size[0] / 2, max(-2.1, min(2.1, y)), item["position"]["y"]
        if item["objectType"] == "LightSwitch":
            z = 1.15
        z = max(size[2] / 2, min(2.45 - size[2] / 2, z))
        candidates = [(x, y, z), (x, y - 0.45, z), (x, y + 0.45, z)]
    else:
        x = max(-2.1, min(1.27 - size[0] / 2, x))
        y = max(-2.1, min(2.30 - size[1] / 2, y))
        z = size[2] / 2
        candidates = [
            (x + i * 0.25, y + j * 0.25, z) for i in (0, -1, 1, -2, 2) for j in (0, -1, 1, -2, 2)
        ]
        candidates = [
            p
            for p in candidates
            if -2.35 + size[0] / 2 <= p[0] <= 1.27 - size[0] / 2
            and -2.35 + size[1] / 2 <= p[1] <= 2.30 - size[1] / 2
        ]
    for position in sorted(candidates, key=lambda p: hypot(p[0] - x, p[1] - y)):
        if not collides(position, size, occupied, parent["object_id"] if parent else None):
            return [round(v, 4) for v in position]
    return None


def generate(task, snapshot, state, dimensions):
    reference = snapshot["objects"]
    refs = {o["objectId"]: o for o in reference}
    before = Counter(o.category for o in state.objects.values())
    after = before.copy()
    source_counts = Counter(o["objectType"] for o in reference)
    transform, scale, angle = mapping(reference, state.objects, snapshot["reachable"])
    occupied = [asdict(o) for o in state.objects.values()]
    mapped = {}
    existing = defaultdict(list)
    for obj in occupied:
        existing[obj["category"]].append(obj)
    for cat, objects in existing.items():
        remaining = [
            o for o in reference if CATEGORY_ALIASES.get(o["objectType"], o["objectType"]) == cat
        ]
        for obj in objects:
            if not remaining:
                break
            ref = min(
                remaining,
                key=lambda r: hypot(*(a - b for a, b in zip(transform(xy(r)), obj["position"]))),
            )
            mapped[ref["objectId"]] = obj
            remaining.remove(ref)
    aliases = {v: k for k, v in snapshot["name_to_id"].items()}
    additions, skipped, source_mapping = [], Counter(), []
    # Static supporting furniture first, then movable containers and other items.
    for item in sorted(
        reference,
        key=lambda o: (
            bool(o["parentReceptacles"]),
            o["pickupable"],
            not o["receptacle"],
            o["objectId"],
        ),
    ):
        cat, ref_id = item["objectType"], item["objectId"]
        if cat in FOOD or cat in before or cat in CATEGORY_ALIASES:
            continue
        size = dimensions.get(cat)
        if size is None:
            skipped[cat + ":asset_or_size"] += 1
            continue
        parents = item["parentReceptacles"] or []
        parent_id = next((p for p in parents if p in mapped), None)
        parent = mapped.get(parent_id)
        if not parents and cat in {"Drawer", "Safe"}:
            # Older THOR omits some furniture parent links. A detached drawer or
            # safe cannot establish a credible support relationship by itself.
            skipped[cat + ":missing_furniture"] += 1
            continue
        if parents and parent is None:
            skipped[cat + ":parent"] += 1
            continue
        if not parents and cat not in WALL and item["position"]["y"] > size[2] + 0.45:
            skipped[cat + ":unsupported_height"] += 1
            continue
        position = candidate_position(item, size, parent, refs.get(parent_id), transform, occupied)
        if position is None:
            skipped[cat + ":fit"] += 1
            continue
        obj = dict(
            object_id=f"reference_{len(additions)+1:03d}_{cat.lower()}",
            category=cat,
            position=position,
            size=list(size),
            color=[0.5, 0.5, 0.5],
            pickupable=item["pickupable"],
            receptacle=item["receptacle"],
            openable=item["openable"],
            toggleable=item["toggleable"],
            opened=item["isOpen"],
            toggled=item["isToggled"],
        )
        if parent:
            obj["parent"] = parent["object_id"]
        if cat in VISUAL_ALIASES:
            obj["visual_asset"] = VISUAL_ALIASES[cat]
        alias = aliases.get(ref_id, "")
        if alias:
            suffix = alias.rsplit("_", 1)[-1]
            obj["reference_index"] = int(suffix) if suffix.isdigit() else 1
        if (
            item["pickupable"]
            and cat not in WALL
            and cat not in {"Television", "Laptop", "Toaster"}
        ):
            obj["yaw"] = round((angle - item["rotation"]["y"]) % 360, 2)
        additions.append(obj)
        source_mapping.append(
            {
                "source_id": ref_id,
                "port_id": obj["object_id"],
                "source_parent_id": parent_id,
                "port_parent_id": obj.get("parent"),
                "source_position": item["position"],
                "source_rotation": item["rotation"],
            }
        )
        occupied.append(obj)
        mapped[ref_id] = obj
        after[cat] += 1
    reachable = snapshot["reachable"]
    bounds = (
        [[min(p[i] for p in reachable), max(p[i] for p in reachable)] for i in (0, 2)]
        if reachable
        else None
    )
    projected = [transform((p[0], p[2])) for p in reachable]
    # The authored rear wall fixes the location of wall-mounted fixtures.
    # Use the measured navigable extent for the other dimensions, retaining
    # space for the existing furniture and the camera approach.
    xmin = min(
        [p[0] - 0.35 for p in projected]
        + [o["position"][0] - o["size"][0] / 2 - 0.65 for o in occupied]
        + [state.eye[0] - 0.25]
    )
    ymin = min(
        [p[1] - 0.35 for p in projected]
        + [o["position"][1] - o["size"][1] / 2 - 0.12 for o in occupied]
    )
    ymax = max(
        [p[1] + 0.35 for p in projected]
        + [o["position"][1] + o["size"][1] / 2 + 0.12 for o in occupied]
    )
    room_bounds = [
        round(max(-5, min(-1.8, xmin)), 3),
        1.278,
        round(max(-5, min(-1.5, ymin)), 3),
        round(min(5, max(1.5, ymax)), 3),
    ]
    source_agent = snapshot["agent"]
    source_position = xy(source_agent)
    source_yaw = radians(source_agent["rotation"]["y"])
    mapped_position = transform(source_position)
    mapped_forward = transform(
        (source_position[0] + sin(source_yaw), source_position[1] + cos(source_yaw))
    )
    mapped_yaw = degrees(
        atan2(mapped_forward[1] - mapped_position[1], mapped_forward[0] - mapped_position[0])
    )
    authored_yaw = degrees(atan2(state.look[1] - state.eye[1], state.look[0] - state.eye[0]))
    audit = dict(
        floor_plan=task.floor_plan,
        reference=dict(source_counts),
        before=dict(before),
        after=dict(after),
        added=len(additions),
        skipped=dict(skipped),
        reference_reachable_bounds=bounds,
        reference_agent=snapshot["agent"]["position"],
        reference_agent_rotation=snapshot["agent"]["rotation"],
        reference_camera_horizon=snapshot["agent"]["cameraHorizon"],
        mapped_reference_camera_xy=mapped_position,
        mapped_reference_camera_yaw=mapped_yaw,
        port_camera_eye=state.eye,
        port_camera_look=state.look,
        camera_horizontal_gap_m=hypot(
            state.eye[0] - mapped_position[0], state.eye[1] - mapped_position[1]
        ),
        camera_yaw_gap_degrees=abs((authored_yaw - mapped_yaw + 180) % 360 - 180),
        source_mapping=source_mapping,
        alignment_scale=scale,
        alignment_yaw=angle,
        room_bounds=room_bounds,
    )
    return additions, audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--splits-file", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--snapshots", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=SCENE_DIRECTORY / "reference_additions.json")
    args = parser.parse_args()
    tasks, _ = load_compatibility_suite(args.splits_file, args.data_root)
    unique = {task.trajectory_id: task for task in tasks}
    states = {
        key: load_scene(task, include_reference_additions=False) for key, task in unique.items()
    }
    sizes = defaultdict(list)
    supported = (
        set(FALLBACK_PROPS)
        | set(ROOM_PROPS)
        | REFERENCE_PROPS
        | BUNDLED_CENTRAL_MODELS
        | {"Bed", "CounterTop", "Cabinet", "Toilet", "CD", "ToiletPaper"}
        | set(VISUAL_ALIASES)
    )
    for state in states.values():
        for obj in state.objects.values():
            if obj.category in supported:
                sizes[obj.category].append(obj.size)
    dimensions = {
        cat: tuple(median(s[i] for s in values) for i in range(3)) for cat, values in sizes.items()
    }
    dimensions.update({cat: size for cat, size in DIMENSIONS.items() if cat in supported})
    additions, audit = {}, {}
    for key, task in sorted(unique.items()):
        path = args.snapshots / f"{key}.json"
        if not path.exists():
            continue
        snapshot = json.loads(path.read_text())
        if snapshot["task"]["task"] != task.source_task_id:
            raise ValueError(f"Snapshot task mismatch: {path}")
        additions[key], audit[key] = generate(task, snapshot, states[key], dimensions)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(additions, indent=2) + "\n")
    floor_bounds = defaultdict(list)
    for row in audit.values():
        floor_bounds[row["floor_plan"]].append(row["room_bounds"])
    rooms = {
        floor: [
            min(b[0] for b in bounds),
            1.278,
            min(b[2] for b in bounds),
            max(b[3] for b in bounds),
        ]
        for floor, bounds in sorted(floor_bounds.items())
    }
    (args.output.parent / "reference_room_bounds.json").write_text(
        json.dumps(rooms, indent=2) + "\n"
    )
    args.audit.parent.mkdir(parents=True, exist_ok=True)
    args.audit.write_text(json.dumps(audit, indent=2) + "\n")
    print(f"Snapshots: {len(audit)}/{len(unique)}; added: {sum(map(len,additions.values()))}")


if __name__ == "__main__":
    main()
