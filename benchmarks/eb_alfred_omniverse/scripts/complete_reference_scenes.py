"""Complete additional reference objects and derive entrances from Unity metadata."""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import json
from math import cos, hypot, radians, sin
from pathlib import Path
from statistics import median

from ..isaac_sim.backend import IsaacBackend
from ..isaac_sim.scene import SCENE_DIRECTORY, load_scene, sink_fixture
from .augment_reference_scenes import mapping, xy
from .evaluate import load_compatibility_suite
from .refine_reference_scenes import ASSETS, SIZES, WALL_FIXTURES, wall_candidates

ART = {
    **ASSETS,
    "Door": "props/reference_inventory/Door.usda",
    "DoorFrame": "props/reference_inventory/DoorFrame.usda",
    "LaundryHamperLid": "props/reference_inventory/LaundryLid.usda",
    "Lamp": "props/fallback/desk_lamp.usda",
    "ShowerCabin": "props/reference_inventory/ShowerCabinBody.usda",
}
LARGE = {
    "Chair",
    "ArmChair",
    "SideTable",
    "CoffeeTable",
    "DiningTable",
    "Desk",
    "Dresser",
    "Bed",
    "Sofa",
    "TVStand",
    "LaundryHamper",
    "GarbageCan",
    "Shelf",
    "DrawerUnit",
}
SUPPORTS = {
    "CounterTop",
    "DiningTable",
    "SideTable",
    "CoffeeTable",
    "Desk",
    "Dresser",
    "Shelf",
    "Cabinet",
    "Drawer",
    "Bed",
    "Sofa",
    "SinkBasin",
    "StoveBurner",
    "TVStand",
}
APPLIANCES = {"CoffeeMachine", "Toaster", "Kettle", "Laptop", "Faucet", "SinkBasin"}
FOOD = {"Apple", "Bread", "Potato", "Tomato", "Lettuce"}


def distance(a, b):
    return hypot(a[0] - b[0], a[1] - b[1])


def extent(obj):
    sx, sy, sz = obj["size"]
    yaw = radians(obj.get("yaw", 0))
    return (abs(cos(yaw)) * sx + abs(sin(yaw)) * sy, abs(sin(yaw)) * sx + abs(cos(yaw)) * sy, sz)


def collides(pos, size, objects, excluded=()):
    for obj in objects:
        if obj["object_id"] in excluded or obj.get("component_of"):
            continue
        e = obj.get("_occupancy_size", extent(obj))
        p = obj.get("_occupancy_position", obj["position"])
        if all(abs(pos[i] - p[i]) < (size[i] + e[i]) * 0.48 for i in range(3)):
            return True
    return False


def floor_slot(preferred, size, bounds, objects, excluded=()):
    xmin, xmax, ymin, ymax = bounds
    lo = [xmin + size[0] / 2 + 0.035, ymin + size[1] / 2 + 0.035]
    hi = [xmax - size[0] / 2 - 0.035, ymax - size[1] / 2 - 0.035]
    if any(a > b for a, b in zip(lo, hi)):
        return None
    axes = []
    for i in range(2):
        coords = [max(lo[i], min(hi[i], preferred[i])), lo[i], hi[i]]
        coords.extend(lo[i] + a * 0.18 for a in range(int((hi[i] - lo[i]) / 0.18) + 1))
        for o in objects:
            p = o.get("_occupancy_position", o["position"])
            e = o.get("_occupancy_size", extent(o))
            if abs(p[2] - size[2] / 2) > (e[2] + size[2]) / 2:
                continue
            coords.extend(
                [p[i] - (e[i] + size[i]) / 2 - 0.025, p[i] + (e[i] + size[i]) / 2 + 0.025]
            )
        axes.append(sorted({round(max(lo[i], min(hi[i], v)), 4) for v in coords}))
    for pos in sorted(
        ((x, y, size[2] / 2) for x in axes[0] for y in axes[1]),
        key=lambda p: distance(p, preferred),
    ):
        if not collides(pos, size, objects, excluded):
            return pos
    return None


def measured_size(item, sizes, measured):
    template = sizes.get(item["objectType"])
    if item["objectType"] == "CoffeeMachine":
        return (0.245, 0.402, 0.339)  # measured complete Grab3D source model
    source = measured.get(item["name"].split("(Clone)")[0])
    if template is None:
        return None
    if not source:
        return template
    # Preserve the source dimensions when compatible with the existing model
    # family. Some legacy prefabs carry unrelated decorative meshes.
    a, b = sorted(source[:2])
    horizontal = (a, b) if template[0] <= template[1] else (b, a)
    values = (*horizontal, source[2])
    return tuple(round(v if 0.45 * t <= v <= 1.7 * t else t, 4) for v, t in zip(values, template))


def entrance_positions(doors, transform, bounds):
    """Project source entrances to the corresponding wall of the authored room."""
    xmin, xmax, ymin, ymax = bounds
    result = []
    for source in doors:
        x, y, z = source["center"]
        projected = transform((x, z))
        # Transform the measured wall normal, which determines the wall axis.
        test = transform((x + int(source["normal_axis"] == 0), z + int(source["normal_axis"] == 2)))
        normal_x = abs(test[0] - projected[0]) > abs(test[1] - projected[1])
        if normal_x:
            side = "back" if abs(projected[0] - xmax) < abs(projected[0] - xmin) else "front"
            fixed = xmax if side == "back" else xmin
            along = projected[1]
            low, high = ymin, ymax
        else:
            side = "right" if abs(projected[1] - ymax) < abs(projected[1] - ymin) else "left"
            fixed = ymax if side == "right" else ymin
            along = projected[0]
            low, high = xmin, xmax
        width = min(source["width"], high - low - 0.12)
        height = min(source["height"], 2.48)
        if width < 0.5 or height < 1.5:
            continue
        low += width / 2 + 0.06
        high -= width / 2 + 0.06
        if low > high:
            continue
        candidates = {max(low, min(high, along))}
        for o in result:
            if o["side"] == side:
                gap = (width + o["width"]) / 2 + 0.06
                candidates.update(max(low, min(high, o["along"] + d * gap)) for d in (-1, 1))
        for value in sorted(candidates, key=lambda v: abs(v - along)):
            if any(
                o["side"] == side and abs(value - o["along"]) < (width + o["width"]) / 2 + 0.035
                for o in result
            ):
                continue
            mapped = (fixed, value) if normal_x else (value, fixed)
            result.append(
                dict(
                    side=side,
                    along=round(value, 4),
                    center_z=height / 2,
                    width=round(width, 4),
                    height=round(height, 4),
                    source=source,
                    source_mapped_xy=list(projected),
                    projection_gap_m=distance(mapped, projected),
                    is_entrance=True,
                )
            )
            break
    return result


def complete(task, snapshot, state, base, prior, refinement, doors, measured, sizes):
    refs = {o["objectId"]: o for o in snapshot["objects"]}
    reference = list(refs.values())
    transform, _, _ = mapping(reference, base.objects, snapshot["reachable"])
    bounds = state.room_bounds
    objects = [asdict(o) for o in state.objects.values()]
    lookup = {o["object_id"]: o for o in objects}
    mapped = {}
    for source in [*prior["source_mapping"], *refinement["source_mapping"]]:
        if source["source_id"] in refs and source["port_id"] in lookup:
            mapped[source["source_id"]] = lookup[source["port_id"]]
    taken = {o["object_id"] for o in mapped.values()}
    aliases = {v: k for k, v in snapshot["name_to_id"].items()}
    used = defaultdict(set)
    for name, obj in state.aliases().items():
        used[obj.category].add(int(name.rsplit("_", 1)[-1]))
    for obj in objects:
        if obj["object_id"] in taken:
            continue
        candidates = [
            o
            for o in reference
            if o["objectType"] == obj["category"] and o["objectId"] not in mapped
        ]
        if not candidates:
            continue

        def rank(item):
            index = obj.get("reference_index")
            alias = aliases.get(item["objectId"], "")
            parent = lookup.get(obj.get("parent"), {}).get("category")
            parents = {refs[p]["objectType"] for p in item["parentReceptacles"] or [] if p in refs}
            return (
                not (alias == f'{obj["category"]}_{index}') if index and index > 1 else False,
                bool(parent) and parent not in parents,
                distance(transform(xy(item)), obj["position"]),
            )

        mapped[min(candidates, key=rank)["objectId"]] = obj
    before = Counter(o.category for o in state.objects.values())
    counts = before.copy()
    expected = Counter(o["objectType"] for o in reference)
    additions = []
    updates = {}
    new_mapping = []
    skipped = Counter()
    backend = IsaacBackend.__new__(IsaacBackend)
    for obj in state.objects.values():
        if (
            obj.category == "CounterTop" and not backend.countertop_has_support(obj, state.objects)
        ) or sink_fixture(obj, state.scene_asset.removesuffix(".usda"), state.objects):
            top = obj.position[2] + obj.size[2] / 2
            lookup[obj.object_id]["_occupancy_size"] = (obj.size[0], obj.size[1], top)
            lookup[obj.object_id]["_occupancy_position"] = (
                obj.position[0],
                obj.position[1],
                top / 2,
            )

    def add(item, cat, pos, size, parent=None, yaw=0, asset=None, **extra):
        obj = dict(
            object_id=f"complete_{len(additions)+1:03d}_{cat.lower()}",
            category=cat,
            position=[round(v, 4) for v in pos],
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
        if cat == "CoffeeMachine":
            obj["placement_z_offset"] = -0.422 * size[2]
        if asset:
            obj["visual_asset"] = asset
        alias = aliases.get(item.get("objectId"), "")
        if alias and (obj["pickupable"] or obj["receptacle"]):
            suffix = alias.rsplit("_", 1)[-1]
            index = int(suffix) if suffix.isdigit() else 1
            if index <= 1 or index in used[cat]:
                index = max(used[cat], default=1) + 1
            obj["reference_index"] = index
            used[cat].add(index)
        additions.append(obj)
        objects.append(obj)
        lookup[obj["object_id"]] = obj
        counts[cat] += 1
        if item.get("objectId"):
            mapped[item["objectId"]] = obj
            new_mapping.append({"source_id": item["objectId"], "port_id": obj["object_id"]})
        return obj

    # Entrance widths and measured source coordinates are retained in the data.
    openings = [dict(o) for o in state.openings]
    entrances = entrance_positions(doors, transform, bounds)
    xmin, xmax, ymin, ymax = bounds
    for door in entrances:
        side = door["side"]
        along = door["along"]
        width = door["width"]
        height = door["height"]
        fixed = {"back": xmax, "front": xmin, "right": ymax, "left": ymin}[side]
        yaw = {"back": 0, "front": 180, "right": 90, "left": -90}[side]
        pos = (
            (fixed, along, height / 2) if side in {"back", "front"} else (along, fixed, height / 2)
        )
        if door["source"]["closed_leaf"] or "frame" in door["source"]["name"].lower():
            asset = ART["Door"] if door["source"]["closed_leaf"] else ART["DoorFrame"]
            door["object_id"] = add(
                {},
                "Doorway",
                pos,
                (0.15, width + 0.12, height + 0.06),
                yaw=yaw,
                approach_yaw=yaw,
                asset=asset,
            )["object_id"]
        # Move conflicting windows along their own wall to leave the measured entrance open.
        for window in openings:
            if (
                window["side"] != side
                or abs(window["along"] - along) >= (window["width"] + width) / 2 + 0.035
            ):
                continue
            if window["center_z"] - window["height"] / 2 >= height:
                continue
            low, high = (ymin, ymax) if side in {"back", "front"} else (xmin, xmax)
            half = window["width"] / 2
            gap = width / 2 + half + 0.07
            choices = [along - gap, along + gap]
            choices = [
                v
                for v in choices
                if low + half + 0.04 <= v <= high - half - 0.04
                and not any(
                    w is not window
                    and w["side"] == side
                    and abs(v - w["along"]) < (window["width"] + w["width"]) / 2 + 0.04
                    for w in openings
                )
            ]
            if choices:
                move = min(choices, key=lambda v: abs(v - window["along"]))
                offset = move - window["along"]
                window["along"] = move
                obj = lookup.get(window["object_id"])
                if obj:
                    p = list(obj["position"])
                    p[1 if side in {"back", "front"} else 0] += offset
                    obj["position"] = p
                    updates[obj["object_id"]] = dict(position=p)
            else:
                # Fit the same window on the nearest compatible wall segment.
                obj = lookup.get(window["object_id"])
                for other_side in ("back", "front", "right", "left"):
                    if other_side == side:
                        continue
                    a, b = (ymin, ymax) if other_side in {"back", "front"} else (xmin, xmax)
                    choices = [
                        a + half + 0.06 + i * 0.10
                        for i in range(max(0, int((b - a - 2 * half - 0.12) / 0.10) + 1))
                    ]
                    choices = [
                        v
                        for v in choices
                        if not any(
                            w is not window
                            and w["side"] == other_side
                            and abs(v - w["along"]) < (window["width"] + w["width"]) / 2 + 0.04
                            for w in openings + entrances
                        )
                    ]
                    if not choices or not obj:
                        continue
                    value = min(choices, key=lambda v: abs(v - window["along"]))
                    fixed_other = {"back": xmax, "front": xmin, "right": ymax, "left": ymin}[
                        other_side
                    ]
                    orientation = {"back": 0, "front": 180, "right": 90, "left": -90}[other_side]
                    inward = -1 if other_side in {"back", "right"} else 1
                    pos = (
                        (fixed_other + inward * obj["size"][0] / 2, value, obj["position"][2])
                        if other_side in {"back", "front"}
                        else (value, fixed_other + inward * obj["size"][0] / 2, obj["position"][2])
                    )
                    obj.update(position=pos, yaw=orientation, approach_yaw=orientation)
                    updates.setdefault(obj["object_id"], {}).update(
                        position=pos, yaw=orientation, approach_yaw=orientation
                    )
                    window.update(side=other_side, along=value)
                    break
        # Reserve an actual unobstructed approach region for new floor furniture.
        theta = radians(yaw)
        access = (pos[0] - 0.32 * cos(theta), pos[1] - 0.32 * sin(theta), 0.85)
        reservation = {
            "object_id": "entrance_access_" + str(len(objects)),
            "category": "EntranceAccess",
            "position": access,
            "size": (0.64, width, 1.7),
            "yaw": yaw,
        }
        objects.append(reservation)
        openings.append(door)
    openings = [o for o in openings if not o.get("skip_aperture")]

    # Reposition obstructing supplemental floor furniture away from the entrance.
    for obj in tuple(objects):
        if not obj["object_id"].startswith(("reference_", "refined_")) or obj[
            "category"
        ] not in LARGE | {"Cabinet", "CounterTop"}:
            continue
        if obj.get("parent") or obj.get("component_of"):
            continue
        if obj["position"][2] - obj["size"][2] / 2 > 0.20:
            continue
        reservations = [o for o in objects if o["category"] == "EntranceAccess"]
        if not collides(obj["position"], extent(obj), reservations):
            continue
        children = [
            o
            for o in objects
            if o.get("parent") == obj["object_id"] or o.get("component_of") == obj["object_id"]
        ]
        excluded = {obj["object_id"], *(o["object_id"] for o in children)}
        move = floor_slot(obj["position"], extent(obj), bounds, objects, excluded)
        if move:
            delta = [move[i] - obj["position"][i] for i in range(3)]
            for child in [obj, *children]:
                pos = [round(child["position"][i] + delta[i], 4) for i in range(3)]
                child["position"] = pos
                updates.setdefault(child["object_id"], {})["position"] = pos

    def parent_for(item):
        ids = item["parentReceptacles"] or []
        ordered = sorted(
            (p for p in ids if p in refs),
            key=lambda p: refs[p]["objectType"]
            in {"CounterTop", "DiningTable", "Desk", "Dresser", "SideTable"},
        )
        for pid in ordered[:1]:
            if pid in mapped:
                return mapped[pid], refs[pid]
            src = refs[pid]
            same = [(k, v) for k, v in mapped.items() if refs[k]["objectType"] == src["objectType"]]
            if same:
                k, parent = min(same, key=lambda kv: distance(xy(refs[kv[0]]), xy(src)))
                if distance(xy(refs[k]), xy(src)) < 1.0:
                    return parent, src
        return None, None

    def surface_slot(item, size, parent, src):
        center = parent["position"]
        pe = extent(parent)
        preferred = transform(xy(item))
        source = transform(xy(src))
        preferred = (center[0] + preferred[0] - source[0], center[1] + preferred[1] - source[1])
        support = parent.get("placement_z_offset")
        if support is None:
            support = 0 if parent.get("openable") else parent["size"][2] / 2
        levels = parent.get("placement_surfaces") or [support]
        # Cookware sits on a burner ring; handles may extend onto the cooktop.
        if parent["category"] == "StoveBurner" and item["objectType"] in {"Pot", "Pan"}:
            body = lookup.get(parent.get("component_of"), parent)
            excluded = {body["object_id"], parent["object_id"]}
            for o in objects:
                if o.get("component_of") == body["object_id"]:
                    excluded.add(o["object_id"])
            xyz = (center[0], center[1], center[2] + support + size[2] / 2)
            for yaw in (0, 90):
                e = size if yaw == 0 else (size[1], size[0], size[2])
                if not collides(xyz, e, objects, excluded):
                    return xyz, yaw
            return None
        excluded = {parent["object_id"]}
        ancestor = parent.get("parent") or parent.get("component_of")
        while ancestor in lookup and ancestor not in excluded:
            excluded.add(ancestor)
            a = lookup[ancestor]
            ancestor = a.get("parent") or a.get("component_of")
        for yaw in (0, 90):
            e = size if yaw == 0 else (size[1], size[0], size[2])
            footprint = list(e)
            if item["objectType"] in {
                "Pan",
                "Ladle",
                "Spatula",
                "Fork",
                "Knife",
                "ButterKnife",
                "Spoon",
            }:
                axis = 0 if e[0] >= e[1] else 1
                footprint[axis] *= 0.65
            if item["objectType"] == "HousePlant":
                footprint[0] *= 0.65
                footprint[1] *= 0.65
            limits = [(pe[i] - footprint[i]) / 2 for i in range(2)]
            if min(limits) < -0.005:
                continue
            limits = [max(0, l) for l in limits]
            axes = []
            for i in range(2):
                low, high = center[i] - limits[i], center[i] + limits[i]
                pts = [preferred[i], center[i], low, high]
                for other in objects:
                    if other.get("parent") == parent["object_id"]:
                        margin = (extent(other)[i] + e[i]) / 2 + 0.002
                        pts.extend([other["position"][i] - margin, other["position"][i] + margin])
                axes.append({max(low, min(high, v)) for v in pts})
            for level in sorted(levels, key=lambda h: abs(h - support)):
                if parent.get("openable"):
                    ceiling = min(
                        (h for h in levels if h > level + 0.001), default=parent["size"][2] / 2
                    )
                    if e[2] > ceiling - level + 0.01:
                        continue
                for p in sorted(
                    ((x, y, center[2] + level + size[2] / 2) for x in axes[0] for y in axes[1]),
                    key=lambda p: distance(p, preferred),
                ):
                    if not collides(p, e, objects, excluded):
                        return p, yaw
        return None

    def packed_slot(item, size, parent, src):
        result = surface_slot(item, size, parent, src)
        if result:
            return result
        if parent["category"] not in {
            "CounterTop",
            "Desk",
            "DiningTable",
            "SideTable",
            "Dresser",
            "Shelf",
            "CoffeeTable",
        }:
            return None
        movable = [
            o
            for o in objects
            if o.get("parent") == parent["object_id"]
            and o["pickupable"]
            and o["object_id"].startswith(("reference_", "refined_", "complete_"))
            and not any(ch.get("parent") == o["object_id"] for ch in objects)
        ]
        if not movable:
            return None
        original = list(objects)
        old_positions = {o["object_id"]: (o["position"], o.get("yaw", 0)) for o in movable}
        ids = {o["object_id"] for o in movable}
        objects[:] = [o for o in objects if o["object_id"] not in ids]
        result = surface_slot(item, size, parent, src)
        if result:
            position, yaw = result
            objects.append(
                dict(
                    object_id="pending",
                    category=item["objectType"],
                    position=position,
                    size=size,
                    yaw=yaw,
                    parent=parent["object_id"],
                )
            )
            moved = []
            for obj in sorted(movable, key=lambda o: o["size"][0] * o["size"][1], reverse=True):
                original_ref = next(
                    (refs[k] for k, v in mapped.items() if v["object_id"] == obj["object_id"]), src
                )
                slot = surface_slot(original_ref, obj["size"], parent, src)
                if slot is None:
                    break
                obj["position"], obj["yaw"] = slot
                moved.append(obj)
                objects.append(obj)
            else:
                objects[:] = original
                for obj in moved:
                    updates.setdefault(obj["object_id"], {}).update(
                        position=obj["position"], yaw=obj["yaw"]
                    )
                return result
        objects[:] = original
        for obj in movable:
            obj["position"], obj["yaw"] = old_positions[obj["object_id"]]
        return None

    def nearby_support(item, size, cats):
        candidates = [(refs[k], v) for k, v in mapped.items() if v["category"] in cats]
        candidates.sort(key=lambda kv: distance(xy(kv[0]), xy(item)))
        for src, parent in candidates:
            if distance(xy(src), xy(item)) > 1.8:
                break
            result = packed_slot(item, size, parent, src)
            if result:
                return parent, result
        return None, None

    remaining = [o for o in reference if o["objectId"] not in mapped]
    remaining.sort(
        key=lambda o: (
            o["pickupable"],
            bool(o["parentReceptacles"]),
            not o["receptacle"],
            o["objectId"],
        )
    )
    # Two passes allow a newly restored parent to receive its own contents.
    for pass_no in range(2):
        for item in remaining:
            cat = item["objectType"]
            ref_id = item["objectId"]
            if ref_id in mapped or counts[cat] >= expected[cat]:
                continue
            size = measured_size(item, sizes, measured)
            if cat == "LaundryHamperLid":
                hampers = [
                    o
                    for o in objects
                    if o["category"] == "LaundryHamper"
                    and not any(
                        l["category"] == "LaundryHamperLid" and l.get("parent") == o["object_id"]
                        for l in objects
                    )
                ]
                if hampers:
                    hamper = min(
                        hampers, key=lambda o: distance(transform(xy(item)), o["position"])
                    )
                    x, y, z = hamper["position"]
                    a, b, c = hamper["size"]
                    add(
                        item,
                        cat,
                        (x, y, z + c / 2 + 0.02),
                        (a * 0.96, b * 0.96, 0.04),
                        parent=hamper,
                        asset=ART[cat],
                    )
                continue
            if cat == "Lamp":
                possible = [
                    o
                    for o in objects
                    if o["category"] in {"DeskLamp", "FloorLamp"}
                    and not any(
                        l["category"] == "Lamp" and l.get("component_of") == o["object_id"]
                        for l in objects
                    )
                ]
                if possible:
                    lamp = min(possible, key=lambda o: distance(transform(xy(item)), o["position"]))
                    if distance(transform(xy(item)), lamp["position"]) < 1.1:
                        add(
                            item,
                            cat,
                            lamp["position"],
                            lamp["size"],
                            component_of=lamp["object_id"],
                        )
                        continue
                size = (0.18, 0.18, 0.38) if item["position"]["y"] > 0.5 else (0.24, 0.24, 1.35)
            if cat in {"Sink", "Bathtub"}:
                options = [
                    o
                    for o in objects
                    if o["category"] == cat + "Basin"
                    and not any(
                        b["category"] == cat and b.get("component_of") == o["object_id"]
                        for b in objects
                    )
                ]
                if options:
                    body = min(options, key=lambda o: distance(transform(xy(item)), o["position"]))
                    add(item, cat, body["position"], body["size"], component_of=body["object_id"])
                continue
            if size is None:
                continue
            if cat == "Faucet":
                sinks = [o for o in objects if o["category"] in {"SinkBasin", "BathtubBasin"}]
                for sink in sorted(
                    sinks, key=lambda o: distance(transform(xy(item)), o["position"])
                ):
                    x, y, z = sink["position"]
                    sx, sy, sz = sink["size"]
                    pos = (x + sx * 0.34, y, z + sz / 2 + size[2] / 2)
                    if not collides(pos, size, objects, {sink["object_id"]}):
                        add(item, cat, pos, size)
                        break
                continue
            if cat == "Drawer":
                units = [o for o in objects if o["category"] == "DrawerUnit"]
                for unit in sorted(
                    units, key=lambda o: distance(transform(xy(item)), o["position"])
                ):
                    levels = [0.15, 0.324, 0.542]
                    occupied = [
                        o["position"][2]
                        for o in objects
                        if o.get("parent") == unit["object_id"] and o["category"] == "Drawer"
                    ]
                    available = [z for z in levels if all(abs(z - h) > 0.08 for h in occupied)]
                    if available:
                        x, y, _ = unit["position"]
                        yaw = unit.get("yaw", 0)
                        add(
                            item,
                            cat,
                            (x, y, available[0]),
                            (0.34, 0.36, 0.17),
                            parent=unit,
                            yaw=yaw,
                            approach_yaw=yaw,
                            slide_on_open=0.24,
                            placement_z_offset=-0.0437,
                            placement_inner_size=(0.28, 0.30),
                        )
                        break
                continue
            if cat in {"StoveBurner", "StoveKnob"}:
                bodies = [
                    o
                    for o in objects
                    if o["category"] == "StoveBurner" and not o.get("component_of")
                ]
                for stove in sorted(
                    bodies, key=lambda o: distance(transform(xy(item)), o["position"])
                ):
                    components = [
                        o
                        for o in objects
                        if o.get("component_of") == stove["object_id"] and o["category"] == cat
                    ]
                    capacity = 3 if cat == "StoveBurner" else 4
                    if len(components) >= capacity:
                        continue
                    z = stove["position"][2] + (
                        stove.get("placement_z_offset") or stove["size"][2] / 2
                    )
                    x, y, _ = stove["position"]
                    dx = (-1 if len(components) % 2 else 1) * stove["size"][0] * 0.20
                    dy = (-1 if len(components) // 2 else 1) * stove["size"][1] * 0.25
                    add(
                        item,
                        cat,
                        (x + dx, y + dy, z - 0.015),
                        (0.15, 0.15, 0.03) if cat == "StoveBurner" else (0.04, 0.04, 0.04),
                        component_of=stove["object_id"],
                        placement_z_offset=0.015 if cat == "StoveBurner" else None,
                    )
                    break
                continue
            if cat in {"ShowerDoor", "ShowerGlass"}:
                bodies = [
                    o
                    for o in objects
                    if o["category"] == "ShowerCabin"
                    and not any(
                        d["category"] == cat and distance(d["position"], o["position"]) < 0.65
                        for d in objects
                    )
                ]
                if not bodies:
                    pos = floor_slot(transform(xy(item)), (0.74, 0.74, 1.92), bounds, objects)
                    if pos:
                        bodies = [
                            add(
                                {}, "ShowerCabin", pos, (0.74, 0.74, 1.92), asset=ART["ShowerCabin"]
                            )
                        ]
                if bodies:
                    x, y, z = min(
                        bodies, key=lambda o: distance(transform(xy(item)), o["position"])
                    )["position"]
                    pos = (x - 0.35, y, 1.02) if cat == "ShowerDoor" else (x, y - 0.35, 1.02)
                    add(
                        item,
                        cat,
                        pos,
                        (0.06, 0.64, 1.78) if cat == "ShowerDoor" else (0.025, 0.64, 1.78),
                        yaw=0 if cat == "ShowerDoor" else -90,
                        asset=ART[cat],
                    )
                continue
            parent, src = parent_for(item)
            if parent:
                result = packed_slot(item, size, parent, src)
                if result:
                    p, yaw = result
                    add(
                        item,
                        cat,
                        p,
                        size,
                        parent=parent,
                        yaw=yaw,
                        asset=ART.get(cat),
                        sliceable=cat in FOOD,
                    )
                    continue
            elif cat in WALL_FIXTURES:
                z = max(size[2] / 2, min(2.45 - size[2] / 2, item["position"]["y"]))
                for _, p, e, yaw in wall_candidates(transform(xy(item)), size, bounds, z):
                    if not collides(p, e, objects):
                        add(item, cat, p, size, yaw=yaw, approach_yaw=yaw, asset=ART.get(cat))
                        break
                continue
            # A missing source parent sometimes corresponds to grouped furniture.
            # Use an equivalent official support if its position is close.
            if item["parentReceptacles"]:
                types = {refs[p]["objectType"] for p in item["parentReceptacles"] if p in refs}
                specific = types - {"CounterTop", "DiningTable", "Desk", "Dresser", "SideTable"}
                if specific:
                    types = specific
                equivalent = {
                    "SinkBasin" if k == "Sink" else "BathtubBasin" if k == "Bathtub" else k
                    for k in types
                }
                parent, result = nearby_support(item, size, equivalent)
                if result:
                    p, yaw = result
                    add(
                        item,
                        cat,
                        p,
                        size,
                        parent=parent,
                        yaw=yaw,
                        asset=ART.get(cat),
                        sliceable=cat in FOOD,
                    )
                continue
            if cat in APPLIANCES or (item["position"]["y"] > size[2] + 0.4 and item["pickupable"]):
                parent, result = nearby_support(item, size, SUPPORTS)
                if result:
                    p, yaw = result
                    add(
                        item,
                        cat,
                        p,
                        size,
                        parent=parent,
                        yaw=yaw,
                        asset=ART.get(cat),
                        sliceable=cat in FOOD,
                    )
                    if cat == "SinkBasin" and counts["Sink"] < expected["Sink"]:
                        add(
                            {},
                            "Sink",
                            p,
                            size,
                            component_of=lookup[additions[-1]["object_id"]]["object_id"],
                        )
                    continue
                if cat == "SinkBasin":
                    pos = floor_slot(transform(xy(item)), (size[0], size[1], 0.82), bounds, objects)
                    if pos:
                        add(
                            item,
                            cat,
                            (pos[0], pos[1], 0.82 - size[2] / 2),
                            size,
                            placement_z_offset=-size[2] * 0.18,
                        )
                continue
            if cat in {"BaseballBat", "TennisRacket"} and item["position"]["y"] > 0.45:
                upright = (size[2], size[1], size[0])
                pos = floor_slot(transform(xy(item)), upright, bounds, objects)
                if pos:
                    add(item, cat, pos, size, pitch=-90)
                continue
            if cat in {"CounterTop", "Shelf"}:
                size = (
                    max(0.42, size[0]),
                    max(0.42, size[1]),
                    0.82 if cat == "CounterTop" else 1.25,
                )
            pos = floor_slot(transform(xy(item)), size, bounds, objects)
            if pos:
                add(item, cat, pos, size, asset=ART.get(cat), sliceable=cat in FOOD)
    for item in remaining:
        if (
            item["objectId"] not in mapped
            and counts[item["objectType"]] < expected[item["objectType"]]
        ):
            skipped[item["objectType"]] += 1
    # Record the remaining category deficit directly, including count-only aliases.
    deficit = expected - counts
    return dict(additions=additions, updates=updates, openings=openings), dict(
        floor_plan=task.floor_plan,
        reference=dict(expected),
        before=dict(before),
        after=dict(counts),
        added=len(additions),
        source_mapping=new_mapping,
        entrances=entrances,
        remaining=dict(deficit),
        unmatched_source_ids=dict(skipped),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in (
        "splits-file",
        "data-root",
        "snapshots",
        "prior-audit",
        "refinement-audit",
        "entrances",
        "object-sizes",
        "audit",
    ):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument(
        "--output", type=Path, default=SCENE_DIRECTORY / "reference_completion.json"
    )
    args = parser.parse_args()
    tasks, _ = load_compatibility_suite(args.splits_file, args.data_root)
    unique = {t.trajectory_id: t for t in tasks}
    states = {k: load_scene(t, include_reference_completion=False) for k, t in unique.items()}
    dims = defaultdict(list)
    for state in states.values():
        for obj in state.objects.values():
            dims[obj.category].append(obj.size)
    sizes = {k: tuple(median(v[i] for v in vals) for i in range(3)) for k, vals in dims.items()}
    sizes.update(SIZES)
    prior = json.loads(args.prior_audit.read_text())
    refined = json.loads(args.refinement_audit.read_text())
    doors = json.loads(args.entrances.read_text())
    measured = json.loads(args.object_sizes.read_text())
    output = {}
    audit = {}
    for key, task in sorted(unique.items()):
        snapshot = json.loads((args.snapshots / f"{key}.json").read_text())
        base = load_scene(
            task,
            include_reference_additions=False,
            include_reference_refinements=False,
            include_reference_completion=False,
        )
        output[key], audit[key] = complete(
            task,
            snapshot,
            states[key],
            base,
            prior[key],
            refined[key],
            doors[task.floor_plan]["doors"],
            measured.get(task.floor_plan, {}),
            sizes,
        )
    args.output.write_text(json.dumps(output, indent=2) + "\n")
    args.audit.parent.mkdir(parents=True, exist_ok=True)
    args.audit.write_text(json.dumps(audit, indent=2) + "\n")
    print(
        "Trajectories",
        len(output),
        "added",
        sum(x["added"] for x in audit.values()),
        "remaining",
        sum(sum(x["remaining"].values()) for x in audit.values()),
        "entrances",
        sum(len(x["entrances"]) for x in audit.values()),
    )


if __name__ == "__main__":
    main()
