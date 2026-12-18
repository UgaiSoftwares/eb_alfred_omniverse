"""Refine the supplementary scenes using the official individual-object metadata.

The original authored and supplementary objects are spatial anchors. Source IDs
are matched once, new objects are placed only on available supports, and room
openings and cameras use the same coordinate alignment.
"""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import json
from math import atan2, cos, degrees, hypot, radians, sin, tan
from pathlib import Path
from statistics import median

from .augment_reference_scenes import DIMENSIONS, mapping, xy
from .evaluate import load_compatibility_suite
from ..isaac_sim.scene import load_scene, SCENE_DIRECTORY
from ..isaac_sim.backend import IsaacBackend

ASSETS = {
    "Painting": "props/reference_inventory/Painting.usdc",
    "Poster": "props/reference_inventory/Poster.usdc",
    "ShowerDoor": "props/reference_inventory/ShowerDoor.usdc",
    "ShowerGlass": "props/reference_inventory/ShowerGlass.usdc",
    "DrawerUnit": "props/reference_inventory/DrawerUnitClean.usdc",
    "Towel": "props/fallback/folded_towel.usdc",
}
SIZES = {
    **DIMENSIONS,
    "Egg": (0.045, 0.045, 0.06),
    "Painting": (0.05, 0.45, 0.42),
    "Poster": (0.025, 0.36, 0.48),
    "ShowerDoor": (0.07, 0.66, 1.75),
    "ShowerGlass": (0.025, 0.70, 1.75),
    "Cabinet": (0.36, 0.42, 0.60),
    "Drawer": (0.34, 0.36, 0.17),
    "DrawerUnit": (0.40, 0.44, 0.64),
    "Window": (0.11, 0.76, 0.84),
}
WALL_FIXTURES = {
    "Window",
    "Painting",
    "Poster",
    "Mirror",
    "Blinds",
    "Curtains",
    "LightSwitch",
    "HandTowelHolder",
    "TowelHolder",
    "ShowerHead",
    "ToiletPaperHanger",
}
COMPOSITE = {"Sink": "SinkBasin", "Bathtub": "BathtubBasin", "Lamp": "DeskLamp"}
FOODS = {"Apple", "Bread", "Lettuce", "Potato", "Tomato"}


def distance(a, b):
    return hypot(a[0] - b[0], a[1] - b[1])


def overlaps(position, size, occupied, excluded=()):
    return any(
        obj["object_id"] not in excluded
        and all(
            abs(position[i] - obj["position"][i]) < (size[i] + obj["size"][i]) * 0.48
            for i in range(3)
        )
        for obj in occupied
    )


def wall_candidates(position, size, bounds, z, preferred=None):
    """Candidate wall positions, including width-aware slots on adjacent walls."""
    xmin, xmax, ymin, ymax = bounds
    x, y = position
    # Width and depth in the local frame; rotate the horizontal footprint for Y walls.
    walls = [
        ("back", abs(x - xmax), xmax - size[0] / 2, ymin, ymax, y, 0),
        ("front", abs(x - xmin), xmin + size[0] / 2, ymin, ymax, y, 180),
        ("right", abs(y - ymax), ymax - size[0] / 2, xmin, xmax, x, 90),
        ("left", abs(y - ymin), ymin + size[0] / 2, xmin, xmax, x, -90),
    ]
    for side, _, fixed, low, high, along, yaw in sorted(
        walls, key=lambda w: (w[0] != preferred if preferred else False, w[1])
    ):
        lower, upper = low + size[1] / 2 + 0.04, high - size[1] / 2 - 0.04
        if lower > upper:
            continue
        offsets = [0] + [a * i * 0.16 for i in range(1, 31) for a in (-1, 1)]
        tried = set()
        for offset in offsets:
            value = round(max(lower, min(upper, along + offset)), 4)
            if value in tried:
                continue
            tried.add(value)
            if side in {"back", "front"}:
                yield side, (fixed, value, z), size, yaw
            else:
                yield side, (value, fixed, z), (size[1], size[0], size[2]), yaw


def surface_position(item, size, parent, source_parent, transform, occupied):
    center = parent["position"]
    extent = parent["size"]
    px, py = transform(xy(source_parent))
    x, y = transform(xy(item))
    limits = [(extent[i] - size[i]) / 2 for i in range(2)]
    if min(limits) < -0.015:
        return None
    limits = [max(0, v) for v in limits]
    offset = parent.get("placement_z_offset")
    if offset is None:
        offset = 0 if parent.get("openable") else extent[2] / 2
    z = center[2] + offset + size[2] / 2
    if parent.get("openable") and size[2] > extent[2] / 2 - offset + 0.01:
        return None
    preferred = (center[0] + x - px, center[1] + y - py)
    coordinates = []
    for i in range(2):
        low, high = center[i] - limits[i], center[i] + limits[i]
        vals = [preferred[i], center[i], low, high]
        for other in occupied:
            if other.get("parent") == parent["object_id"]:
                gap = (other["size"][i] + size[i]) / 2 + 0.004
                vals.extend([other["position"][i] - gap, other["position"][i] + gap])
        coordinates.append(sorted({max(low, min(high, v)) for v in vals}))
    # Ancestor furniture contains the actual compartment, so exclude its body.
    excluded = {parent["object_id"]}
    lookup = {o["object_id"]: o for o in occupied}
    ancestor = parent.get("parent") or parent.get("component_of")
    while ancestor and ancestor in lookup and ancestor not in excluded:
        excluded.add(ancestor)
        ancestor = lookup[ancestor].get("parent") or lookup[ancestor].get("component_of")
    for p in sorted(
        ((a, b, z) for a in coordinates[0] for b in coordinates[1]),
        key=lambda p: distance(p, preferred),
    ):
        if not overlaps(p, size, occupied, excluded):
            return p
    return None


def floor_position(preferred, size, bounds, occupied):
    xmin, xmax, ymin, ymax = bounds
    x, y = preferred
    candidates = [
        (x + i * 0.2, y + j * 0.2, size[2] / 2) for i in range(-5, 6) for j in range(-5, 6)
    ]
    for p in sorted(candidates, key=lambda p: distance(p, preferred)):
        if (
            xmin + size[0] / 2 + 0.04 <= p[0] <= xmax - size[0] / 2 - 0.04
            and ymin + size[1] / 2 + 0.04 <= p[1] <= ymax - size[1] / 2 - 0.04
            and not overlaps(p, size, occupied)
        ):
            return p
    return None


def camera_pose(snapshot, transform, bounds, occupied):
    source = snapshot["agent"]
    camera = snapshot.get("camera_position") or source["position"]
    expected = transform((camera["x"], camera["z"]))
    yaw = radians(source["rotation"]["y"])
    direction = transform((camera["x"] + sin(yaw), camera["z"] + cos(yaw)))
    angle = atan2(direction[1] - expected[1], direction[0] - expected[0])
    horizon = radians(source["cameraHorizon"])
    height = camera["y"] if snapshot.get("camera_position") else source["position"]["y"] + 0.675
    xmin, xmax, ymin, ymax = bounds

    def valid(p):
        return (
            xmin + 0.18 <= p[0] <= xmax - 0.18
            and ymin + 0.18 <= p[1] <= ymax - 0.18
            and not overlaps((p[0], p[1], height), (0.22, 0.22, 0.22), occupied)
        )

    candidates = [expected, *[transform((p[0], p[2])) for p in snapshot["reachable"]]]
    candidates.extend(
        (xmin + 0.2 + i * 0.25, ymin + 0.2 + j * 0.25)
        for i in range(max(1, int((xmax - xmin - 0.4) / 0.25) + 1))
        for j in range(max(1, int((ymax - ymin - 0.4) / 0.25) + 1))
    )
    found = [p for p in candidates if valid(p)]
    p = (
        min(found, key=lambda p: distance(p, expected))
        if found
        else (
            max(xmin + 0.18, min(xmax - 0.18, expected[0])),
            max(ymin + 0.18, min(ymax - 0.18, expected[1])),
        )
    )
    return (
        [round(p[0], 5), round(p[1], 5), round(height, 5)],
        [round(p[0] + cos(angle), 5), round(p[1] + sin(angle), 5), round(height - tan(horizon), 5)],
        distance(p, expected),
        degrees(angle),
    )


def refine(task, snapshot, state, base, prior, sizes):
    reference = snapshot["objects"]
    refs = {o["objectId"]: o for o in reference}
    transform, scale, angle = mapping(reference, base.objects, snapshot["reachable"])
    bounds = state.room_bounds or (-2.5, 1.278, -2.5, 2.348)
    occupied = [asdict(o) for o in state.objects.values()]
    lookup = {o["object_id"]: o for o in occupied}
    mapped = {
        r["source_id"]: lookup[r["port_id"]]
        for r in prior["source_mapping"]
        if r["source_id"] in refs and r["port_id"] in lookup
    }
    ids = set(o["object_id"] for o in mapped.values())
    aliases = {v: k for k, v in snapshot["name_to_id"].items()}
    used = defaultdict(set)
    for obj in state.objects.values():
        if obj.receptacle or obj.pickupable:
            used[obj.category].add(obj.reference_index or 1)
    for key, obj in state.aliases().items():
        used[obj.category].add(int(key.rsplit("_", 1)[-1]))
    for obj in occupied:
        if obj["object_id"] in ids:
            continue
        options = [
            o
            for o in reference
            if o["objectType"] == obj["category"] and o["objectId"] not in mapped
        ]
        if not options:
            continue

        def rank(item):
            alias = aliases.get(item["objectId"], "")
            index = obj.get("reference_index")
            match = index and alias.casefold() == f'{obj["category"]}_{index}'.casefold()
            source_parent_categories = {
                refs[p]["objectType"] for p in item["parentReceptacles"] or [] if p in refs
            }
            own_parent = lookup.get(obj.get("parent"), {}).get("category")
            return (
                not match if index else False,
                bool(own_parent) and own_parent not in source_parent_categories,
                distance(transform(xy(item)), obj["position"]),
            )

        item = min(options, key=rank)
        mapped[item["objectId"]] = obj
    additions = []
    updates = {}
    openings = []
    skipped = Counter()
    source_mapping = []
    before = Counter(o.category for o in state.objects.values())
    source_counts = Counter(o["objectType"] for o in reference)
    after = before.copy()

    def add(item, category, position, size, parent=None, yaw=0, asset=None, **extra):
        obj = dict(
            object_id=f"refined_{len(additions)+1:03d}_{category.lower()}",
            category=category,
            position=[round(v, 4) for v in position],
            size=list(size),
            color=[0.5, 0.5, 0.5],
            pickupable=item.get("pickupable", False),
            receptacle=item.get("receptacle", False),
            openable=item.get("openable", False),
            toggleable=item.get("toggleable", False),
            opened=item.get("isOpen", False),
            toggled=item.get("isToggled", False),
            yaw=yaw,
            **extra,
        )
        if parent:
            obj["parent"] = parent["object_id"]
        if asset:
            obj["visual_asset"] = asset
        alias = aliases.get(item.get("objectId"), "")
        if alias and (obj["receptacle"] or obj["pickupable"]):
            suffix = alias.rsplit("_", 1)[-1]
            index = int(suffix) if suffix.isdigit() else 1
            if index in used[category]:
                index = max(used[category], default=1) + 1
            obj["reference_index"] = index
            used[category].add(index)
        additions.append(obj)
        occupied.append(obj)
        lookup[obj["object_id"]] = obj
        after[category] += 1
        if item.get("objectId"):
            mapped[item["objectId"]] = obj
            source_mapping.append({"source_id": item["objectId"], "port_id": obj["object_id"]})
        return obj

    # First fit every reference window on a room wall; remove previous window placements
    # from the occupancy calculation while fitting the new locations.
    old_windows = [o for o in occupied if o["category"] == "Window"]
    occupied[:] = [o for o in occupied if o["category"] != "Window"]
    for item in sorted(
        (o for o in reference if o["objectType"] == "Window"), key=lambda o: o["objectId"]
    ):
        existing = mapped.get(item["objectId"])
        size = SIZES["Window"]
        z = max(0.65, min(2.5 - size[2] / 2 - 0.08, item["position"]["y"]))
        for side, pos, world_size, yaw in wall_candidates(transform(xy(item)), size, bounds, z):
            if overlaps(pos, world_size, occupied):
                continue
            # The window's local width remains along Y and yaw handles the wall orientation.
            if existing:
                existing.update(position=list(pos), size=list(size), yaw=yaw, approach_yaw=yaw)
                updates[existing["object_id"]] = dict(
                    position=list(pos), size=list(size), yaw=yaw, approach_yaw=yaw
                )
                occupied.append({**existing, "size": world_size})
                old_windows = [w for w in old_windows if w["object_id"] != existing["object_id"]]
                obj = existing
            else:
                obj = add(item, "Window", pos, size, yaw=yaw, approach_yaw=yaw)
                occupied[-1] = {**obj, "size": world_size}
            along = pos[1] if side in {"front", "back"} else pos[0]
            openings.append(
                dict(
                    side=side,
                    along=round(along, 4),
                    center_z=z,
                    width=size[1] * 0.91,
                    height=size[2] * 0.91,
                    object_id=obj["object_id"],
                    source_id=item["objectId"],
                )
            )
            break
        else:
            skipped["Window:wall_fit"] += 1
    occupied.extend(old_windows)
    for item in reference:
        if item["objectType"] not in {"Blinds", "Curtains"}:
            continue
        obj = mapped.get(item["objectId"])
        if not obj or not openings:
            continue
        opening = min(openings, key=lambda o: distance(xy(item), xy(refs[o["source_id"]])))
        if distance(xy(item), xy(refs[opening["source_id"]])) > 1.0:
            continue
        window = mapped[opening["source_id"]]
        wx, wy, wz = window["position"]
        yaw = window.get("yaw", 0)
        theta = radians(yaw)
        pos = (wx - 0.09 * cos(theta), wy - 0.09 * sin(theta), wz)
        size = (obj["size"][0], window["size"][1] * 1.03, obj["size"][2])
        obj.update(position=list(pos), size=list(size), yaw=yaw, approach_yaw=yaw)
        updates[obj["object_id"]] = dict(
            position=list(pos), size=list(size), yaw=yaw, approach_yaw=yaw
        )
    # A four-hotplate range provides all four official burners and controls
    # when the authored scene has no existing stove.
    source_burners = [o for o in reference if o["objectType"] == "StoveBurner"]
    source_knobs = [o for o in reference if o["objectType"] == "StoveKnob"]
    if len(source_burners) >= 4 and not before["StoveBurner"]:
        size = (0.59, 0.59, 1.07)
        origin = transform(xy(source_burners[0]))
        for side, pos, world_size, yaw in wall_candidates(origin, size, bounds, size[2] / 2):
            if overlaps(pos, world_size, occupied):
                continue
            first = source_burners[0]
            body = add(
                first,
                "StoveBurner",
                pos,
                size,
                yaw=yaw,
                approach_yaw=yaw,
                asset="props/reference_inventory/FourBurnerRange.usda",
                placement_z_offset=0.392,
            )
            occupied[-1] = {**body, "size": world_size}
            theta = radians(yaw)

            def offset(dx, dy, z):
                return (
                    pos[0] + dx * cos(theta) - dy * sin(theta),
                    pos[1] + dx * sin(theta) + dy * cos(theta),
                    z,
                )

            for item, (dx, dy) in zip(
                source_burners[1:], ((-0.105, 0.14), (0.105, -0.14), (0.105, 0.14))
            ):
                add(
                    item,
                    "StoveBurner",
                    offset(dx, dy, 0.915),
                    (0.18, 0.18, 0.024),
                    component_of=body["object_id"],
                    placement_z_offset=0.012,
                )
            for item, dy in zip(source_knobs, (-0.20, -0.13, 0.13, 0.20)):
                add(
                    item,
                    "StoveKnob",
                    offset(0.21, dy, 0.985),
                    (0.035, 0.04, 0.04),
                    component_of=body["object_id"],
                )
            break
    # Fit upper and lower cabinets before placing contents. Existing cabinets are retained.
    for item in sorted(
        (o for o in reference if o["objectType"] == "Cabinet"),
        key=lambda o: o["position"]["y"],
        reverse=True,
    ):
        if item["objectId"] in mapped or after["Cabinet"] >= source_counts["Cabinet"]:
            continue
        source_z = item["position"]["y"]
        size = SIZES["Cabinet"] if source_z > 1.15 else (0.36, 0.42, 0.78)
        height = max(size[2] / 2, min(2.46 - size[2] / 2, source_z))
        for side, pos, world_size, yaw in wall_candidates(
            transform(xy(item)), size, bounds, height
        ):
            if overlaps(pos, world_size, occupied):
                continue
            obj = add(
                item,
                "Cabinet",
                pos,
                size,
                yaw=yaw,
                approach_yaw=yaw,
                placement_z_offset=0.0,
                placement_inner_size=(0.29, 0.33),
            )
            occupied[-1] = {**obj, "size": world_size}
            break
        else:
            skipped["Cabinet:wall_fit"] += 1
    # Group detached reference drawers into genuine cabinet bodies with movable trays.
    drawers = [o for o in reference if o["objectType"] == "Drawer" and o["objectId"] not in mapped]
    while drawers and after["Drawer"] < source_counts["Drawer"]:
        seed = drawers.pop(0)
        group = [seed]
        nearby = sorted(drawers, key=lambda o: distance(xy(o), xy(seed)))
        for item in nearby:
            if len(group) == 3 or distance(xy(item), xy(seed)) > 0.30:
                break
            if abs(item["position"]["y"] - seed["position"]["y"]) > 0.12:
                group.append(item)
                drawers.remove(item)
        size = SIZES["DrawerUnit"]
        for side, pos, world_size, yaw in wall_candidates(
            transform(xy(seed)), size, bounds, size[2] / 2
        ):
            if overlaps(pos, world_size, occupied):
                continue
            unit = add({}, "DrawerUnit", pos, size, yaw=yaw, asset=ASSETS["DrawerUnit"])
            occupied[-1] = {**unit, "size": world_size}
            for index, item in enumerate(sorted(group, key=lambda o: o["position"]["y"])):
                if after["Drawer"] >= source_counts["Drawer"]:
                    break
                tray_size = SIZES["Drawer"]
                position = (pos[0], pos[1], (0.15, 0.324, 0.542)[index])
                obj = add(
                    item,
                    "Drawer",
                    position,
                    tray_size,
                    parent=unit,
                    yaw=yaw,
                    approach_yaw=yaw,
                    slide_on_open=0.24,
                    placement_z_offset=-0.257 * tray_size[2],
                    placement_inner_size=(0.28, 0.30),
                )
                if side in {"right", "left"}:
                    occupied[-1] = {**obj, "size": (tray_size[1], tray_size[0], tray_size[2])}
            break
        else:
            skipped["Drawer:unit_fit"] += len(group)
    # Missing countertop surfaces can share the new lower cabinet bodies.
    for item in (o for o in reference if o["objectType"] == "CounterTop"):
        if item["objectId"] in mapped or after["CounterTop"] >= source_counts["CounterTop"]:
            continue
        cabinets = [o for o in occupied if o["category"] == "Cabinet" and o["position"][2] < 0.65]
        for cabinet in sorted(cabinets, key=lambda o: distance(transform(xy(item)), o["position"])):
            x, y, z = cabinet["position"]
            cap = (cabinet["size"][0] + 0.05, cabinet["size"][1] + 0.05, 0.09)
            position = (x, y, z + cabinet["size"][2] / 2 + cap[2] / 2)
            if overlaps(position, cap, occupied, {cabinet["object_id"]}):
                continue
            add(
                item,
                "CounterTop",
                position,
                cap,
                yaw=cabinet.get("yaw", 0),
                approach_yaw=cabinet.get("approach_yaw", 0),
            )
            break
        else:
            skipped["CounterTop:fit"] += 1
    # A two-burner source stove includes two physical burner surfaces and knobs.
    # Add at most two source burner IDs per physical cooktop, keeping authored
    # burner identities and assigning each new component to the actual stove.
    burners = [o for o in reference if o["objectType"] == "StoveBurner"]
    knobs = [o for o in reference if o["objectType"] == "StoveKnob"]
    stoves = [
        o
        for o in occupied
        if o["category"] == "StoveBurner"
        and not o.get("component_of")
        and o.get("visual_asset") != "props/reference_inventory/FourBurnerRange.usda"
    ]

    def allocate_stove_components(stove):
        pending = [o for o in burners if o["objectId"] not in mapped]
        if pending and after["StoveBurner"] < source_counts["StoveBurner"]:
            item = min(pending, key=lambda o: distance(transform(xy(o)), stove["position"]))
            x, y, z = stove["position"]
            sx, sy, sz = stove["size"]
            add(
                item,
                "StoveBurner",
                (x, y + sy * 0.24, z + sz * 0.40),
                (sx * 0.68, sy * 0.44, 0.025),
                component_of=stove["object_id"],
                placement_z_offset=0.0125,
            )
        for sign in (-1, 1):
            pending = [o for o in knobs if o["objectId"] not in mapped]
            if not pending:
                break
            item = min(pending, key=lambda o: distance(transform(xy(o)), stove["position"]))
            x, y, z = stove["position"]
            sx, sy, sz = stove["size"]
            add(
                item,
                "StoveKnob",
                (x - sx * 0.47, y + sy * 0.25 * sign, z),
                (0.035, 0.042, 0.042),
                component_of=stove["object_id"],
            )

    for stove in stoves:
        allocate_stove_components(stove)
    while after["StoveBurner"] < source_counts["StoveBurner"]:
        pending = [o for o in burners if o["objectId"] not in mapped]
        if not pending:
            break
        item = pending[0]
        size = (0.33, 0.43, 0.10)
        countertops = [o for o in occupied if o["category"] == "CounterTop"]
        for counter in sorted(
            countertops, key=lambda o: distance(transform(xy(item)), o["position"])
        ):
            source_parent = next(
                (refs[k] for k, v in mapped.items() if v["object_id"] == counter["object_id"]), item
            )
            position = surface_position(item, size, counter, source_parent, transform, occupied)
            if position:
                stove = add(
                    item, "StoveBurner", position, size, parent=counter, placement_z_offset=0.05
                )
                allocate_stove_components(stove)
                break
        else:
            skipped["StoveBurner:counter_fit"] += len(pending)
            break
    # Static appliances often have no parent in the legacy metadata despite
    # resting on a counter. Infer that support from the nearest official counter.
    for item in reference:
        cat = item["objectType"]
        if cat not in {"CoffeeMachine", "Toaster", "Microwave"} or item["objectId"] in mapped:
            continue
        if after[cat] >= source_counts[cat]:
            continue
        size = sizes.get(cat)
        if size is None:
            continue
        candidates = [
            o for o in reference if o["objectType"] == "CounterTop" and o["objectId"] in mapped
        ]
        for source_parent in sorted(candidates, key=lambda o: distance(xy(o), xy(item))):
            parent = mapped[source_parent["objectId"]]
            position = surface_position(item, size, parent, source_parent, transform, occupied)
            if position:
                add(item, cat, position, size, parent=parent)
                break
        else:
            skipped[cat + ":counter_fit"] += 1
    # Match additional shelf levels to the actual tiers of the existing shelf mesh.
    for item in sorted(
        (o for o in reference if o["objectType"] == "Shelf"), key=lambda o: o["position"]["y"]
    ):
        if item["objectId"] in mapped or after["Shelf"] >= source_counts["Shelf"]:
            continue
        shelves = [o for o in occupied if o["category"] == "Shelf" and not o.get("component_of")]
        shelf = (
            min(shelves, key=lambda o: distance(transform(xy(item)), o["position"]))
            if shelves
            else None
        )
        if shelf is None or distance(transform(xy(item)), shelf["position"]) > 1.1:
            size = (0.38, 0.50, 1.35)
            for _, pos, world_size, yaw in wall_candidates(
                transform(xy(item)), size, bounds, size[2] / 2
            ):
                if overlaps(pos, world_size, occupied):
                    continue
                level = min(
                    (0.0221, 0.2705, 0.4972, 0.7392, 0.9585),
                    key=lambda f: abs(size[2] * f - item["position"]["y"]),
                )
                shelf = add(
                    item,
                    "Shelf",
                    pos,
                    size,
                    yaw=yaw,
                    approach_yaw=yaw,
                    placement_z_offset=(level - 0.5) * size[2],
                )
                occupied[-1] = {**shelf, "size": world_size}
                break
            else:
                skipped["Shelf:wall_fit"] += 1
            continue
        height = shelf["size"][2]
        bottom = shelf["position"][2] - height / 2
        factors = (
            (0.063, 0.326, 0.590, 0.853)
            if shelf.get("visual_asset", "") and "BathroomShelf" in shelf["visual_asset"]
            else (0.0221, 0.2705, 0.4972, 0.7392)
        )
        levels = [bottom + height * f for f in factors]
        used_levels = [
            o["position"][2] for o in occupied if o.get("component_of") == shelf["object_id"]
        ]
        options = [z for z in levels if not any(abs(z - h) < 0.07 for h in used_levels)]
        if not options:
            continue
        z = min(options, key=lambda z: abs(z - item["position"]["y"]))
        add(
            item,
            "Shelf",
            (*shelf["position"][:2], z - 0.012),
            (shelf["size"][0] * 0.92, shelf["size"][1] * 0.92, 0.024),
            component_of=shelf["object_id"],
            placement_z_offset=0.012,
        )
    # Sink and basin (and bath and basin) are two official labels on the same fixture.
    for item in reference:
        cat = item["objectType"]
        if cat not in COMPOSITE or item["objectId"] in mapped or after[cat] >= source_counts[cat]:
            continue
        options = [
            o for o in occupied if o["category"] == COMPOSITE[cat] and not o.get("component_of")
        ]
        if not options and cat == "Lamp":
            options = [o for o in occupied if o["category"] == "FloorLamp"]
        if not options:
            continue
        parent = min(options, key=lambda o: distance(transform(xy(item)), o["position"]))
        add(item, cat, parent["position"], parent["size"], component_of=parent["object_id"])
    # A separate shower enclosure is indicated by the glass/door metadata, even
    # in bathrooms which also contain a bathtub.
    shower = [
        o
        for o in reference
        if o["objectType"] in {"ShowerDoor", "ShowerGlass"} and o["objectId"] not in mapped
    ]
    if shower:
        position = floor_position(transform(xy(shower[0])), (0.80, 0.80, 1.92), bounds, occupied)
        if position:
            body = add(
                {},
                "ShowerCabin",
                position,
                (0.80, 0.80, 1.92),
                asset="props/reference_inventory/ShowerCabinBody.usda",
            )
            x, y, _ = position
            for item in shower:
                cat = item["objectType"]
                if cat == "ShowerDoor":
                    add(
                        item,
                        cat,
                        (x - 0.37, y, 1.02),
                        (0.075, 0.70, 1.78),
                        asset=ASSETS[cat],
                        approach_yaw=0,
                    )
                else:
                    add(
                        item,
                        cat,
                        (x, y - 0.38, 1.02),
                        (0.025, 0.70, 1.78),
                        yaw=-90,
                        asset=ASSETS[cat],
                        approach_yaw=-90,
                    )
        else:
            skipped["ShowerCabin:floor_fit"] += len(shower)
    # Recover small objects with official individual IDs, also for existing categories.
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
        if (
            ref_id in mapped
            or after[cat] >= source_counts[cat]
            or cat
            in {
                "Window",
                "Cabinet",
                "Drawer",
                "Shelf",
                "Sink",
                "Bathtub",
                "Lamp",
                "StoveKnob",
                "StoveBurner",
                "LaundryHamperLid",
            }
        ):
            continue
        size = sizes.get(cat)
        if not size:
            skipped[cat + ":asset_or_size"] += 1
            continue
        parents = item["parentReceptacles"] or []
        # Prefer the direct, smaller receptacle to its enclosing countertop.
        direct = sorted(
            (p for p in parents if p in refs),
            key=lambda p: refs[p]["objectType"]
            in {"CounterTop", "DiningTable", "Desk", "Dresser", "SideTable"},
        )
        parent_id = direct[0] if direct and direct[0] in mapped else None
        parent = mapped.get(parent_id)
        asset = ASSETS.get(cat)
        if parent:
            if cat in {"Towel", "HandTowel"} and parent["category"] in {
                "TowelHolder",
                "HandTowelHolder",
            }:
                x, y, z = parent["position"]
                towel_size = (0.065, min(0.32, parent["size"][1]), 0.30)
                add(
                    item,
                    cat,
                    (x - 0.055, y, z - 0.12),
                    towel_size,
                    parent=parent,
                    asset="props/fallback/folded_towel.usdc",
                )
                continue
            pos = surface_position(item, size, parent, refs[parent_id], transform, occupied)
            if pos:
                add(item, cat, pos, size, parent=parent, asset=asset, sliceable=cat in FOODS)
            else:
                skipped[cat + ":surface_fit"] += 1
        elif parents:
            skipped[cat + ":parent"] += 1
        elif cat in WALL_FIXTURES:
            z = max(size[2] / 2, min(2.46 - size[2] / 2, item["position"]["y"]))
            for side, pos, world_size, yaw in wall_candidates(transform(xy(item)), size, bounds, z):
                if overlaps(pos, world_size, occupied):
                    continue
                obj = add(item, cat, pos, size, yaw=yaw, approach_yaw=yaw, asset=asset)
                occupied[-1] = {**obj, "size": world_size}
                break
            else:
                skipped[cat + ":wall_fit"] += 1
        elif cat in {"ShowerDoor", "ShowerGlass"}:
            skipped[cat + ":enclosure_fit"] += 1
        elif item["position"]["y"] <= size[2] + 0.40:
            pos = floor_position(transform(xy(item)), size, bounds, occupied)
            if pos:
                add(item, cat, pos, size, asset=asset, sliceable=cat in FOODS)
            else:
                skipped[cat + ":floor_fit"] += 1
        else:
            skipped[cat + ":unsupported_height"] += 1
    eye, look, gap, yaw = camera_pose(snapshot, transform, bounds, occupied)
    return dict(
        additions=additions, updates=updates, openings=openings, eye=eye, look=look, fov=snapshot.get("fov") or 60
    ), dict(
        floor_plan=task.floor_plan,
        reference=dict(source_counts),
        before=dict(before),
        after=dict(after),
        added=len(additions),
        skipped=dict(skipped),
        source_mapping=source_mapping,
        window_openings=len(openings),
        camera_horizontal_gap_m=gap,
        camera_yaw=yaw,
        reference_horizon=snapshot["agent"]["cameraHorizon"],
        eye=eye,
        look=look,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--splits-file", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--snapshots", type=Path, required=True)
    parser.add_argument("--prior-audit", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument(
        "--output", type=Path, default=SCENE_DIRECTORY / "reference_refinements.json"
    )
    args = parser.parse_args()
    tasks, _ = load_compatibility_suite(args.splits_file, args.data_root)
    unique = {t.trajectory_id: t for t in tasks}
    states = {
        key: load_scene(task, include_reference_refinements=False) for key, task in unique.items()
    }
    sizes = defaultdict(list)
    for state in states.values():
        for obj in state.objects.values():
            sizes[obj.category].append(obj.size)
    dimensions = {
        cat: tuple(median(v[i] for v in values) for i in range(3)) for cat, values in sizes.items()
    }
    dimensions.update(SIZES)
    backend = IsaacBackend.__new__(IsaacBackend)
    backend.central_root = backend.props_root = backend.residential_root = None
    dimensions = {k: v for k, v in dimensions.items() if k in ASSETS or backend.visual_reference(k)}
    prior = json.loads(args.prior_audit.read_text())
    refinements = {}
    audit = {}
    for key, task in sorted(unique.items()):
        snapshot = json.loads((args.snapshots / f"{key}.json").read_text())
        base = load_scene(
            task, include_reference_additions=False, include_reference_refinements=False
        )
        refinements[key], audit[key] = refine(
            task, snapshot, states[key], base, prior[key], dimensions
        )
    args.output.write_text(json.dumps(refinements, indent=2) + "\n")
    args.audit.parent.mkdir(parents=True, exist_ok=True)
    args.audit.write_text(json.dumps(audit, indent=2) + "\n")
    print(
        f"{len(refinements)} trajectories, {sum(r['added'] for r in audit.values())} additional objects, "
        f"{sum(r['window_openings'] for r in audit.values())} openings"
    )


if __name__ == "__main__":
    main()
