"""Restore the source receptacle categories of the remaining supplemental objects."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from ..isaac_sim.scene import SCENE_DIRECTORY, load_scene
from ..tasks.state import ObjectState
from .augment_reference_scenes import mapping, xy
from .evaluate import load_compatibility_suite
from .finish_reference_layouts import (
    clear,
    distance,
    floor_position,
    follow_wall,
    proxy,
    support_slot,
)
from .repair_entrance_positions import geometry as door_geometry

COOKWARE = {"Pan", "Pot", "Kettle"}
SUPPORTED = {
    "CounterTop",
    "DiningTable",
    "SideTable",
    "CoffeeTable",
    "Dresser",
    "TVStand",
    "Shelf",
    "Desk",
}


def descendants(state, obj):
    return {
        o.object_id for o in state.objects.values() if any(p is obj for p in state.ancestors(o))
    }


def occupied(state, reserved, excluded=()):
    return [
        proxy(o)
        for o in state.objects.values()
        if o.object_id not in excluded and not o.component_of and o.category != "Doorway"
    ] + reserved


def place_on(state, obj, parent, reserved, preferred=None):
    if parent is obj or parent.object_id in descendants(state, obj):
        return False
    before = (obj.yaw, obj.pitch)
    obstacles = occupied(state, reserved, {obj.object_id, *descendants(state, obj)})
    if preferred is None:
        preferred = obj.position
    for pitch in (obj.pitch, 90) if parent.category == "Drawer" else (obj.pitch,):
        obj.pitch = pitch
        slot = support_slot(obj, parent, preferred, obstacles, state.objects)
        if slot:
            pos, yaw = slot
            state.move_object(obj, pos)
            obj.parent = parent.object_id
            obj.yaw = yaw
            return True
    obj.yaw, obj.pitch = before
    return False


def repack_support(state, obj, parent, reserved):
    """Repack the parent's supplemental children without changing receptacle identity."""
    movable = [
        o
        for o in state.objects.values()
        if o is not obj
        and o.parent == parent.object_id
        and o.pickupable
        and o.object_id.startswith(("reference_", "refined_", "complete_", "finished_"))
        and not descendants(state, o)
    ]
    if not movable:
        return False
    original = {o.object_id: (o.position, o.parent, o.yaw, o.pitch) for o in [obj, *movable]}
    removed = {o.object_id: state.objects[o.object_id] for o in movable}
    # Keep dictionary order stable for action aliases, while trying temporary packing.
    all_objects = state.objects.copy()
    for key in removed:
        del state.objects[key]
    if place_on(state, obj, parent, reserved):
        for o in sorted(movable, key=lambda o: (-o.size[0] * o.size[1], o.object_id)):
            state.objects[o.object_id] = o
            if not place_on(state, o, parent, reserved, original[o.object_id][0]):
                break
        else:
            state.objects = all_objects
            return True
    state.objects = all_objects
    for o in [obj, *movable]:
        position, old_parent, yaw, pitch = original[o.object_id]
        state.move_object(o, position)
        o.parent = old_parent
        o.yaw = yaw
        o.pitch = pitch
    return False


def burner_sites(state):
    """The first logical burner shares the range body. Recover its fourth ring center."""
    sites = []
    for root in state.objects.values():
        if root.category != "StoveBurner" or root.component_of:
            continue
        parts = [
            o
            for o in state.objects.values()
            if o.category == "StoveBurner" and o.component_of == root.object_id
        ]
        z = root.position[2] + (
            root.placement_z_offset if root.placement_z_offset is not None else root.size[2] / 2
        )
        if len(parts) == 3:
            center = tuple(4 * root.position[i] - sum(o.position[i] for o in parts) for i in (0, 1))
        else:
            center = root.position[:2]
        sites.append((root, root, (*center, z)))
        sites.extend(
            (
                part,
                root,
                (
                    part.position[0],
                    part.position[1],
                    part.position[2] + (part.placement_z_offset or part.size[2] / 2),
                ),
            )
            for part in parts
        )
    return sites


def burner_slot(state, obj, sites, reserved, preferred, exact=()):
    original = (obj.yaw, obj.pitch)
    obj.pitch = 0
    choices = []
    for burner, body, center in sites:
        if any(
            o is not obj and o.parent == burner.object_id and o.category in COOKWARE
            for o in state.objects.values()
        ):
            continue
        excluded = {obj.object_id, body.object_id, burner.object_id, *descendants(state, obj)}
        excluded.update(o.object_id for o in state.ancestors(body))
        obstacles = occupied(state, reserved, excluded)
        for yaw in (0, 90, 180, -90):
            obj.yaw = yaw
            e = obj.proxy_extent
            for dx, dy in ((0, 0), (0.025, 0), (-0.025, 0), (0, 0.025), (0, -0.025)):
                position = (center[0] + dx, center[1] + dy, center[2] + e[2] / 2)
                if clear(position, e, obstacles):
                    choices.append(
                        (
                            burner.object_id not in exact,
                            distance(position, preferred),
                            abs(dx) + abs(dy),
                            position,
                            yaw,
                            burner.object_id,
                        )
                    )
                    break
    if not choices:
        obj.yaw, obj.pitch = original
        return False
    _, _, _, position, yaw, parent = min(choices)
    state.move_object(obj, position)
    obj.parent = parent
    obj.yaw = yaw
    return True


def repack_burners(state, obj, sites, reserved, preferred, exact):
    """Use the actual four ring positions rather than the center of the range body."""
    for body in {body.object_id: body for _, body, _ in sites}.values():
        these = [site for site in sites if site[1] is body]
        ids = {site[0].object_id for site in these}
        cookware = [
            o
            for o in state.objects.values()
            if o is not obj and o.parent in ids and o.category in COOKWARE
        ]
        if len(cookware) >= len(these):
            continue
        all_objects = state.objects.copy()
        original = {o.object_id: (o.position, o.parent, o.yaw, o.pitch) for o in [obj, *cookware]}
        for o in cookware:
            del state.objects[o.object_id]
        # The larger cookware takes priority; retain the old burner when possible.
        order = sorted([obj, *cookware], key=lambda o: (-o.size[0] * o.size[1], o.object_id))
        for o in order:
            if o.object_id not in state.objects:
                state.objects[o.object_id] = o
            target = exact if o is obj else {original[o.object_id][1]}
            if not burner_slot(
                state,
                o,
                these,
                reserved,
                preferred if o is obj else original[o.object_id][0],
                target,
            ):
                break
        else:
            state.objects = all_objects
            return True
        state.objects = all_objects
        for o in [obj, *cookware]:
            position, parent, yaw, pitch = original[o.object_id]
            state.move_object(o, position)
            o.parent = parent
            o.yaw = yaw
            o.pitch = pitch
    return False


def add_object(state, obj):
    n = sum(k.startswith("storage_") for k in state.objects) + 1
    obj.object_id = f"storage_{n:03d}_{obj.category.lower()}"
    existing = [o for o in state.objects.values() if o.category == obj.category]
    obj.reference_index = max([len(existing), *(o.reference_index or 0 for o in existing)]) + 1
    state.objects[obj.object_id] = obj
    return obj


def helper_surface(state, category, required, preferred, reserved, bounds, protected):
    """Provide a source-compatible support using an existing furniture asset."""
    height = {
        "SideTable": 0.58,
        "CoffeeTable": 0.48,
        "DiningTable": 0.77,
        "Dresser": 0.78,
        "TVStand": 0.64,
        "CounterTop": 0.82,
        "Desk": 0.75,
        "Shelf": 1.0,
    }.get(category, 0.7)
    width = max(required[0] + 0.12, 0.48)
    depth = max(required[1] + 0.12, 0.55)
    if category == "DiningTable":
        width = max(width, 0.70)
        depth = max(depth, 0.85)
    if category == "Drawer":
        body = ObjectState(
            "",
            "DrawerUnit",
            (0, 0, 0),
            (0.40, 0.44, 0.64),
            (0.5, 0.5, 0.5),
            visual_asset="props/reference_inventory/DrawerUnitClean.usdc",
        )
        slot = floor_position(body, preferred, bounds, occupied(state, reserved), protected)
        if not slot:
            return None
        body.position, body.yaw = slot
        add_object(state, body)
        drawer = ObjectState(
            "",
            "Drawer",
            (body.position[0], body.position[1], 0.542),
            (0.34, 0.36, 0.17),
            (0.5, 0.5, 0.5),
            receptacle=True,
            openable=True,
            parent=body.object_id,
            yaw=body.yaw,
            approach_yaw=body.yaw,
            slide_on_open=0.24,
            placement_z_offset=-0.0437,
            placement_inner_size=(0.28, 0.30),
        )
        return add_object(state, drawer)
    helper = ObjectState(
        "", category, (0, 0, 0), (width, depth, height), (0.5, 0.5, 0.5), receptacle=True
    )
    slot = floor_position(helper, preferred, bounds, occupied(state, reserved), protected)
    if not slot:
        return None
    helper.position, helper.yaw = slot
    return add_object(state, helper)


def portable_burner(state, obj, reserved, bounds, protected):
    """Use an existing one-ring camping stove if the measured range has no free ring."""
    old = state.objects.get(obj.parent)
    preferred = obj.position
    burner = ObjectState(
        "",
        "StoveBurner",
        (0, 0, 0),
        (max(0.24, obj.size[0] * 0.8), max(0.24, obj.size[1] * 0.8), 0.085),
        (0.5, 0.5, 0.5),
        receptacle=True,
        visual_asset="props/fallback/camping_stove.usda",
        placement_z_offset=0.0425,
    )
    supports = [
        o
        for o in state.objects.values()
        if o.category in {"CounterTop", "DiningTable", "SideTable"}
    ]
    supports.sort(
        key=lambda o: (o is not old, o.category != "CounterTop", distance(o.position, preferred))
    )
    obj_id = obj.object_id
    for parent in supports:
        obstacles = occupied(state, reserved, {obj_id, *descendants(state, obj)})
        slot = support_slot(burner, parent, preferred, obstacles, state.objects)
        if not slot:
            continue
        burner.position, burner.yaw = slot
        burner.parent = parent.object_id
        # Test cookware at ring height before adding a new stove record.
        e = obj.proxy_extent
        position = (
            burner.position[0],
            burner.position[1],
            burner.position[2] + burner.placement_z_offset + e[2] / 2,
        )
        if not clear(position, e, [o for o in obstacles if o[2] != parent.object_id]):
            continue
        add_object(state, burner)
        state.move_object(obj, position)
        obj.parent = burner.object_id
        return True
    helper = helper_surface(
        state,
        "CounterTop",
        tuple(max(a, b) for a, b in zip(obj.size, burner.size)),
        preferred,
        reserved,
        bounds,
        protected,
    )
    if helper:
        burner.position = (
            helper.position[0],
            helper.position[1],
            helper.position[2] + helper.size[2] / 2 + burner.size[2] / 2,
        )
        burner.parent = helper.object_id
        add_object(state, burner)
        state.move_object(
            obj,
            (
                burner.position[0],
                burner.position[1],
                burner.position[2] + burner.placement_z_offset + obj.proxy_extent[2] / 2,
            ),
        )
        obj.parent = burner.object_id
        return True
    return False


def match_sources(state, refs, mapped, transform):
    assigned = set(mapped.values())
    for obj in state.objects.values():
        if obj.object_id in assigned:
            continue
        options = [
            o
            for o in refs.values()
            if o["objectType"] == obj.category and o["objectId"] not in mapped
        ]
        if options:
            source = min(options, key=lambda o: distance(transform(xy(o)), obj.position))
            mapped[source["objectId"]] = obj.object_id
            assigned.add(obj.object_id)


def repair(state, rows, snapshot, mapped, transform, measured):
    refs = {o["objectId"]: o for o in snapshot["objects"]}
    match_sources(state, refs, mapped, transform)
    bounds = list(state.room_bounds)
    old_bounds = bounds.copy()
    doors = [o for o in state.openings if o.get("is_entrance")]
    windows = [dict(o) for o in state.openings if not o.get("is_entrance")]
    reserved = [r for d in doors for r in door_geometry(d, bounds)]
    protected = {o["side"] for o in doors if not o.get("partition")}
    report = []
    used_sinks = set()
    for row in rows:
        obj = state.objects[row["object_id"]]
        source = refs[row["source_id"]]
        cats = set(row["source_parents"])
        previous = obj.parent
        exact = {
            mapped[p]
            for p in source["parentReceptacles"] or []
            if p in mapped and mapped[p] in state.objects
        }
        preferred = transform(xy(source))
        parents = sorted(
            (
                o
                for o in state.objects.values()
                if o.category in cats
                and o is not obj
                and o.object_id not in descendants(state, obj)
            ),
            key=lambda o: (o.object_id not in exact, distance(o.position, preferred), o.object_id),
        )
        method = None
        if obj.category == "ShowerCurtain" and parents:
            obj.parent = parents[0].object_id
            method = "attached to source bathtub assembly"
        elif obj.category == "Curtains" and parents:
            obj.parent = parents[0].object_id
            method = "source receptacle relation; curtain stays mounted at window"
        elif obj.category == "TVStand" and cats == {"Shelf"} and parents:
            # Unity reports shelves within the TV console as parent receptacles.
            # Use an existing shelf record as a shared mesh component of the console.
            shelf = next(
                (o for o in parents if o.component_of and not descendants(state, o)), None
            ) or next((o for o in parents if not descendants(state, o)), None)
            if shelf:
                shelf.component_of = obj.object_id
                shelf.parent = None
                shelf.position = (obj.position[0], obj.position[1], 0.12)
                shelf.size = (obj.size[0] * 0.85, obj.size[1] * 0.85, 0.024)
                shelf.placement_z_offset = 0.012
                obj.parent = shelf.object_id
                method = "source shelf component within TV console"
        elif obj.category == "FloorLamp" and cats == {"SinkBasin"}:
            # These original FloorLamp records are horizontal basin lights, not full-height floor lamps.
            dimensions = measured.get(source["name"].split("(Clone)")[0], (0.42, 0.28, 0.16))
            obj.size = (min(dimensions[:2]), max(dimensions[:2]), dimensions[2])
            obj.visual_asset = "props/reference_inventory/SinkLight.usda"
            for parent in parents:
                if parent.object_id in used_sinks:
                    continue
                sx, sy, sz = parent.proxy_extent
                z = parent.position[2] + sz / 2 + obj.size[2] / 2 + 0.015
                # Source lights sit at the rear of the basin at the measured height.
                for dx in (0.30, -0.30, 0.12):
                    pos = (parent.position[0] + sx * dx, parent.position[1], z)
                    if clear(
                        pos,
                        obj.proxy_extent,
                        occupied(
                            state,
                            reserved,
                            {obj.object_id, parent.object_id, *descendants(state, parent)},
                        ),
                    ):
                        state.move_object(obj, pos)
                        obj.parent = parent.object_id
                        used_sinks.add(parent.object_id)
                        method = "measured sink light"
                        break
                if method:
                    break
        elif "StoveBurner" in cats:
            # Try exact cookware nesting first when it is geometrically possible.
            for parent in parents:
                if parent.category not in {"Pan", "Pot"}:
                    continue
                if obj.size[0] <= parent.size[0] * 0.8 and obj.size[1] <= parent.size[1] * 0.8:
                    pos = (
                        parent.position[0],
                        parent.position[1],
                        parent.position[2] - parent.size[2] * 0.35 + obj.size[2] / 2,
                    )
                    if clear(
                        pos,
                        obj.proxy_extent,
                        occupied(
                            state,
                            reserved,
                            {
                                obj.object_id,
                                parent.object_id,
                                *[a.object_id for a in state.ancestors(parent)],
                            },
                        ),
                    ):
                        state.move_object(obj, pos)
                        obj.parent = parent.object_id
                        method = "source cookware nesting"
                        break
            sites = burner_sites(state)
            if not method and burner_slot(state, obj, sites, reserved, preferred, exact):
                method = "existing burner"
            if not method and repack_burners(state, obj, sites, reserved, preferred, exact):
                method = "repacked existing range"
            if not method and portable_burner(state, obj, reserved, bounds, protected):
                method = "existing portable burner asset"
        if not method:
            for parent in parents:
                if place_on(state, obj, parent, reserved, preferred):
                    method = "existing source receptacle"
                    break
            if not method:
                for parent in parents:
                    if repack_support(state, obj, parent, reserved):
                        method = "repacked source receptacle"
                        break
            if not method:
                category = sorted(cats)[0]
                if category in SUPPORTED | {"Drawer"}:
                    helper = helper_surface(
                        state, category, obj.size, preferred, reserved, bounds, protected
                    )
                    if helper and place_on(state, obj, helper, reserved):
                        method = "additional existing source receptacle asset"
        actual = state.objects.get(obj.parent)
        report.append(
            {
                "object_id": obj.object_id,
                "source_id": row["source_id"],
                "category": obj.category,
                "source_parents": sorted(cats),
                "previous_parent": previous,
                "port_parent": obj.parent,
                "port_parent_category": actual.category if actual else None,
                "method": method,
                "matches": bool(actual and actual.category in cats),
            }
        )
    follow_wall(state, bounds, old_bounds, windows)
    state.room_bounds = tuple(bounds)
    state.openings = tuple(windows + doors)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "splits-file",
        "data-root",
        "snapshots",
        "prior-audit",
        "refinement-audit",
        "completion-audit",
        "finished-audit",
        "object-sizes",
        "audit",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument(
        "--output", type=Path, default=SCENE_DIRECTORY / "reference_storage_refinement.json"
    )
    args = parser.parse_args()
    tasks, _ = load_compatibility_suite(args.splits_file, args.data_root)
    unique = {t.trajectory_id: t for t in tasks}
    audits = [
        json.loads(p.read_text())
        for p in (args.prior_audit, args.refinement_audit, args.completion_audit)
    ]
    finished = json.loads(args.finished_audit.read_text())
    measured = json.loads(args.object_sizes.read_text())
    output = {}
    report = {}
    for key, task in sorted(unique.items()):
        rows = [
            o
            for o in finished[key]["placed"]
            if o["source_parents"] and o["port_parent"] not in o["source_parents"]
        ]
        if not rows:
            continue
        state = load_scene(task, include_reference_storage_refinement=False)
        before = {k: asdict(o) for k, o in state.objects.items()}
        snapshot = json.loads((args.snapshots / f"{key}.json").read_text())
        base = load_scene(
            task,
            include_reference_additions=False,
            include_reference_refinements=False,
            include_reference_completion=False,
            include_reference_finished=False,
            include_reference_entrance_refinement=False,
            include_reference_storage_refinement=False,
        )
        transform, _, _ = mapping(snapshot["objects"], base.objects, snapshot["reachable"])
        mapped = {
            o["source_id"]: o["port_id"]
            for audit in audits
            for o in audit[key]["source_mapping"]
            if o["port_id"] in state.objects
        }
        mapped.update({o["source_id"]: o["object_id"] for o in finished[key]["placed"]})
        results = repair(
            state, rows, snapshot, mapped, transform, measured.get(task.floor_plan, {})
        )
        additions = []
        updates = {}
        for oid, obj in state.objects.items():
            row = asdict(obj)
            row.pop("processes", None)
            if oid not in before:
                additions.append(row)
            else:
                changed = {k: v for k, v in row.items() if v != before[oid][k]}
                if changed:
                    updates[oid] = changed
        output[key] = {
            "floor_plan": task.floor_plan,
            "additions": additions,
            "updates": updates,
            "room_bounds": state.room_bounds,
            "openings": state.openings,
            "source_receptacles": results,
        }
        report[key] = {
            "floor_plan": task.floor_plan,
            "objects": results,
            "additional_supports": [o["object_id"] for o in additions],
        }
        print(
            task.floor_plan,
            key,
            sum(o["matches"] for o in results),
            "/",
            len(results),
            [o["category"] for o in results if not o["matches"]],
            flush=True,
        )
    args.output.write_text(json.dumps(output, indent=2) + "\n")
    args.audit.parent.mkdir(parents=True, exist_ok=True)
    args.audit.write_text(json.dumps(report, indent=2) + "\n")
    rows = [o for v in report.values() for o in v["objects"]]
    print(
        "matches",
        sum(o["matches"] for o in rows),
        "/",
        len(rows),
        "additional supports",
        sum(len(v["additional_supports"]) for v in report.values()),
        flush=True,
    )


if __name__ == "__main__":
    main()
