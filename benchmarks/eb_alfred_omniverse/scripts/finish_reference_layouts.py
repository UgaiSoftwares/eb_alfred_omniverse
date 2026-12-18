"""Fit measured entrance planes and restore remaining official initial objects.

Uses the existing authored placement as the anchor coordinate system. Source
wall spans and object dimensions are measured metadata from the local Unity
installation; all rendering uses the project's existing USD assets.
"""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import json
from math import hypot
from pathlib import Path
from statistics import median

from ..isaac_sim.backend import IsaacBackend
from ..isaac_sim.scene import SCENE_DIRECTORY, load_scene
from ..tasks.state import ObjectState
from .augment_reference_scenes import mapping, xy
from .complete_reference_scenes import ART, FOOD, SUPPORTS, SIZES, measured_size
from .evaluate import load_compatibility_suite
from .refine_reference_scenes import wall_candidates

# Bounds are xmin, xmax, ymin, ymax; wall orientation is measured in port axes.
WALLS = {"front": (0, 1, 180), "back": (1, -1, 0), "left": (2, 1, -90), "right": (3, -1, 90)}
WALL_OBJECTS = {
    "Window",
    "Blinds",
    "Curtains",
    "Painting",
    "Poster",
    "LightSwitch",
    "Mirror",
    "TowelHolder",
    "HandTowelHolder",
    "ToiletPaperHanger",
    "ShowerHead",
}
SURFACES = SUPPORTS | {"TVStand", "ArmChair", "BathtubBasin", "Pot", "Pan", "GarbageCan"}
FURNITURE = {"Sofa", "ArmChair", "Bed", "TVStand", "FloorLamp", "BaseballBat"}


def distance(a, b):
    return hypot(a[0] - b[0], a[1] - b[1])


def proxy(obj):
    return (obj.position, obj.proxy_extent, obj.object_id)


def intersects(position, size, other):
    center, extent, _ = other
    return all(abs(position[i] - center[i]) < (size[i] + extent[i]) / 2 - 0.002 for i in range(3))


def clear(position, size, occupied):
    return not any(intersects(position, size, o) for o in occupied)


def axis_position(axis, fixed, along, z):
    return (fixed, along, z) if axis == 0 else (along, fixed, z)


def axis_extent(axis, normal, along, height):
    return (normal, along, height) if axis == 0 else (along, normal, height)


def wall_axis(side):
    return WALLS[side][0] // 2


def interior_approach(axis, fixed, along, width, sign=0):
    """Keep both sides of a partition, or the interior side of a perimeter door, free."""
    depth = 0.50 if sign else 1.0
    return (
        axis_position(axis, fixed + sign * depth / 2, along, 0.85),
        axis_extent(axis, depth, width * 0.85, 1.70),
        "entrance approach",
    )


def grid(low, high, preferred, step=0.10):
    if low > high:
        return []
    values = {low, high, max(low, min(high, preferred))}
    values.update(low + i * step for i in range(int((high - low) / step) + 1))
    return sorted(values, key=lambda v: (abs(v - preferred), v))


def follow_wall(state, bounds, old_bounds, openings):
    """Preserve window aperture registration when an exterior plane moves."""
    for opening in openings:
        side = opening["side"]
        i, _, _ = WALLS[side]
        delta = bounds[i] - old_bounds[i]
        if not delta:
            continue
        obj = state.objects.get(opening.get("object_id"))
        if obj:
            axis = i // 2
            pos = list(obj.position)
            pos[axis] += delta
            obj.position = tuple(pos)
    # Only wall-mounted fixtures actually on the moved plane follow it.
    window_ids = {o.get("object_id") for o in openings}
    for obj in state.objects.values():
        if obj.category not in WALL_OBJECTS or obj.object_id in window_ids or obj.parent:
            continue
        axis = 0 if obj.proxy_extent[0] <= obj.proxy_extent[1] else 1
        i = min((axis * 2, axis * 2 + 1), key=lambda i: abs(obj.position[axis] - old_bounds[i]))
        if abs(obj.position[axis] - old_bounds[i]) <= obj.proxy_extent[axis] / 2 + 0.12:
            delta = bounds[i] - old_bounds[i]
            if delta:
                position = list(obj.position)
                position[axis] += delta
                state.move_object(obj, tuple(position))


def entrance_geometry(openings, bounds):
    for entrance in openings:
        if not entrance.get("is_entrance"):
            continue
        if partition := entrance.get("partition"):
            axis = partition["axis"]
            fixed = partition["fixed"]
            sign = 0
        else:
            i, sign, _ = WALLS[entrance["side"]]
            axis = i // 2
            fixed = bounds[i]
        along = entrance["along"]
        width = entrance["width"]
        height = entrance["height"]
        yield interior_approach(axis, fixed, along, width, sign)
        yield (
            axis_position(axis, fixed, along, height / 2),
            axis_extent(axis, 0.20, width + 0.10, height),
            "door aperture",
        )


def relocate_wall_fixtures(state, bounds, openings):
    """Keep wall-mounted accessories out of the new door and approach volumes."""
    reserved = list(entrance_geometry(openings, bounds))
    for obj in state.objects.values():
        if obj.category not in WALL_OBJECTS - {"Window"}:
            continue
        if not any(intersects(obj.position, obj.proxy_extent, r) for r in reserved):
            continue
        children = {
            o.object_id for o in state.objects.values() if any(p is obj for p in state.ancestors(o))
        }
        obstacles = [
            proxy(o)
            for o in state.objects.values()
            if o is not obj
            and o.object_id not in children
            and not o.component_of
            and o.category != "Doorway"
        ] + reserved
        axis = 0 if obj.proxy_extent[0] <= obj.proxy_extent[1] else 1
        side = min(
            (s for s, (i, _, _) in WALLS.items() if i // 2 == axis),
            key=lambda s: abs(obj.position[axis] - bounds[WALLS[s][0]]),
        )
        for _, position, size, yaw in wall_candidates(
            obj.position[:2], obj.size, bounds, obj.position[2], preferred=side
        ):
            if clear(position, size, obstacles):
                state.move_object(obj, position)
                obj.yaw = yaw
                obj.approach_yaw = yaw
                break


def repair_apertures(state, bounds, openings):
    """Resolve remaining trim overlaps without changing the main entrance fit."""
    doors = [e for e in openings if e.get("is_entrance")]
    windows = [e for e in openings if not e.get("is_entrance")]
    for window in windows:
        obj = state.objects.get(window.get("object_id"))
        if not obj:
            continue
        reserved = list(entrance_geometry(doors, bounds))
        if clear(obj.position, obj.proxy_extent, reserved):
            continue
        axis = wall_axis(window["side"])
        j = 2 * (1 - axis)
        half = window["width"] / 2
        limits = (bounds[j] + half + 0.05, bounds[j + 1] - half - 0.05)
        positions = grid(*limits, window["along"], 0.035)
        # Include exact neighbor boundaries, which can leave a slot smaller
        # than the regular sampling interval.
        for other in windows:
            if other is window or other["side"] != window["side"]:
                continue
            margin = half + other["width"] / 2 + 0.025001
            positions.extend(
                v
                for v in (other["along"] - margin, other["along"] + margin)
                if limits[0] <= v <= limits[1]
            )
        for along in positions:
            if any(
                other is not window
                and other["side"] == window["side"]
                and abs(other["along"] - along) < half + other["width"] / 2 + 0.025
                for other in windows
            ):
                continue
            position = list(obj.position)
            position[1 - axis] += along - window["along"]
            if not clear(position, obj.proxy_extent, reserved):
                continue
            state.move_object(obj, tuple(position))
            window["along"] = along
            break
    for door in doors:
        region, aperture = entrance_geometry([door], bounds)
        occupied = [
            proxy(o)
            for o in state.objects.values()
            if o.category != "Doorway" and not o.component_of
        ]
        if clear(*aperture[:2], occupied):
            continue
        others = list(entrance_geometry([e for e in doors if e is not door], bounds))
        partition = door.get("partition")
        if partition:
            axis = partition["axis"]
            fixed = partition["fixed"]
        else:
            i, _, _ = WALLS[door["side"]]
            axis = i // 2
            fixed = bounds[i]
        j = (1 - axis) * 2
        half = door["width"] / 2
        choices = []
        normals = (
            [fixed]
            if not partition
            else grid(
                max(bounds[axis * 2] + 0.52, fixed - 0.25),
                min(bounds[axis * 2 + 1] - 0.52, fixed + 0.25),
                fixed,
                0.04,
            )
        )
        alongs = grid(
            max(bounds[j] + half + 0.06, door["along"] - 0.35),
            min(bounds[j + 1] - half - 0.06, door["along"] + 0.35),
            door["along"],
            0.04,
        )
        for normal in normals:
            for along in alongs:
                candidate = dict(door, along=along)
                if partition:
                    low = max(bounds[j], min(partition["low"], along - half - 0.14))
                    high = min(bounds[j + 1], max(partition["high"], along + half + 0.14))
                    for center, size, _ in occupied + others:
                        if abs(center[axis] - normal) > size[axis] / 2 + 0.055:
                            continue
                        lo = center[1 - axis] - size[1 - axis] / 2 - 0.04
                        hi = center[1 - axis] + size[1 - axis] / 2 + 0.04
                        if hi <= along - half:
                            low = max(low, hi)
                        elif lo >= along + half:
                            high = min(high, lo)
                        else:
                            low = along
                            high = along
                            break
                    if low > along - half - 0.10 or high < along + half + 0.10:
                        continue
                    candidate["partition"] = dict(partition, fixed=normal, low=low, high=high)
                geometry = list(entrance_geometry([candidate], bounds))
                if not all(clear(*r[:2], occupied + others) for r in geometry):
                    continue
                mapped = axis_position(axis, normal, along, 0)[:2]
                gap = distance(mapped, door["source_mapped_xy"])
                choices.append(
                    (gap + 0.15 * distance(mapped, door["mapped_xy"]), gap, mapped, candidate)
                )
        if choices:
            _, gap, mapped, candidate = min(choices, key=lambda c: c[0])
            door.update(candidate, projection_gap_m=gap, mapped_xy=list(mapped))
            if obj := state.objects.get(door.get("object_id")):
                obj.position = (*mapped, door["center_z"])
            continue
        # A small slide of freestanding clutter can retain the measured door
        # plane. Do not detach a fixture or a shared mesh component.
        reserved = list(entrance_geometry(doors, bounds))
        for obj in state.objects.values():
            if (
                obj.category in {"Window", "Doorway", "ShowerCabin"}
                or obj.component_of
                or obj.parent
            ):
                continue
            if not intersects(obj.position, obj.proxy_extent, aperture):
                continue
            family = [
                o
                for o in state.objects.values()
                if o is obj or any(p is obj for p in state.ancestors(o))
            ]
            if any(o.component_of in {p.object_id for p in family} for o in state.objects.values()):
                continue
            obstacles = [
                proxy(o)
                for o in state.objects.values()
                if all(o is not p for p in family)
                and not o.component_of
                and o.category != "Doorway"
            ] + reserved
            offsets = sorted(
                ((dx * 0.025, dy * 0.025) for dx in range(-14, 15) for dy in range(-14, 15)),
                key=lambda p: (hypot(*p), p),
            )
            for dx, dy in offsets:
                position = (obj.position[0] + dx, obj.position[1] + dy, obj.position[2])
                e = obj.proxy_extent
                if not (
                    bounds[0] + e[0] / 2 <= position[0] <= bounds[1] - e[0] / 2
                    and bounds[2] + e[1] / 2 <= position[1] <= bounds[3] - e[1] / 2
                ):
                    continue
                if all(
                    clear(
                        (o.position[0] + dx, o.position[1] + dy, o.position[2]),
                        o.proxy_extent,
                        obstacles,
                    )
                    for o in family
                ):
                    state.move_object(obj, position)
                    break
            else:
                # A high cabinet or shelf must remain attached to a wall.
                if obj.position[2] - obj.proxy_extent[2] / 2 > 0.85 and obj.category in {
                    "Cabinet",
                    "Shelf",
                }:
                    side = min(
                        WALLS,
                        key=lambda s: abs(obj.position[WALLS[s][0] // 2] - bounds[WALLS[s][0]]),
                    )
                    for _, position, size, yaw in wall_candidates(
                        obj.position[:2], obj.size, bounds, obj.position[2], preferred=side
                    ):
                        if clear(position, size, obstacles):
                            state.move_object(obj, position)
                            obj.yaw = yaw
                            obj.approach_yaw = yaw
                            break


def fit_entrances(state, transform):
    original = list(state.room_bounds)
    bounds = original.copy()
    windows = [dict(o) for o in state.openings if not o.get("is_entrance")]
    doors = [dict(o) for o in state.openings if o.get("is_entrance")]
    occupied = [
        proxy(o)
        for o in state.objects.values()
        if not o.component_of and o.category not in {"Doorway", *WALL_OBJECTS}
    ]
    # Reserve the actual source-projected planes outside the existing room.
    for door in doors:
        side = door["side"]
        i, sign, _ = WALLS[side]
        axis = i // 2
        p = door["source_mapped_xy"]
        width = door["width"]
        if sign * (p[axis] - bounds[i]) < 0:
            bounds[i] = p[axis]
        j = (1 - axis) * 2
        bounds[j] = min(bounds[j], p[1 - axis] - width / 2 - 0.12)
        bounds[j + 1] = max(bounds[j + 1], p[1 - axis] + width / 2 + 0.12)
    # Initial proxy extents may touch or extend beyond the old rectangular shell.
    for center, size, _ in occupied:
        for axis in (0, 1):
            bounds[axis * 2] = min(bounds[axis * 2], center[axis] - size[axis] / 2 - 0.025)
            bounds[axis * 2 + 1] = max(bounds[axis * 2 + 1], center[axis] + size[axis] / 2 + 0.025)
    reserved = []
    fitted = []
    # Evaluate measured wall spans first. Keep exactly the source plane where
    # it fits, including an internal partition when the source wall has a span.
    for door in doors:
        axis = wall_axis(door["side"])
        p = door["source_mapped_xy"]
        w = door["width"]
        i = axis * 2
        j = (1 - axis) * 2
        source = door["source"]
        span = source.get("source_wall_span")
        candidates = []
        attached = occupied + reserved
        for side, (index, sign, yaw) in WALLS.items():
            if index // 2 != axis:
                continue
            # Evaluate the measured side as well as a modest outward shift.
            # This avoids choosing a remote opposite wall just because the
            # near wall is occupied by furniture.
            edge = (
                min(c[0][axis] - c[1][axis] / 2 for c in occupied)
                if sign == 1
                else max(c[0][axis] + c[1][axis] / 2 for c in occupied)
            )
            exterior = (
                min(bounds[index], edge - 0.55) if sign == 1 else max(bounds[index], edge + 0.55)
            )
            committed = [o for o in fitted if o["side"] == side]
            old_regions = [
                interior_approach(axis, bounds[index], o["along"], o["width"], sign)
                for o in committed
            ]
            other_obstacles = occupied + [r for r in reserved if r not in old_regions]
            planes = grid(min(bounds[index], exterior), max(bounds[index], exterior), p[axis], 0.10)
            for fixed in planes:
                growth = abs(fixed - bounds[index])
                moved_regions = [
                    interior_approach(axis, fixed, o["along"], o["width"], sign) for o in committed
                ]
                if any(not clear(*r[:2], other_obstacles) for r in moved_regions):
                    continue
                moved_cost = sum(
                    max(
                        0,
                        distance(axis_position(axis, fixed, o["along"], 0), o["source_mapped_xy"])
                        - o["projection_gap_m"],
                    )
                    for o in committed
                )
                for along in grid(
                    bounds[j] + w / 2 + 0.06, bounds[j + 1] - w / 2 - 0.06, p[1 - axis]
                ):
                    if any(
                        o["side"] == side
                        and abs(along - o["along"]) < (w + o["width"]) / 2 + 0.04
                        and o["center_z"] - o["height"] / 2 < door["height"]
                        for o in windows + fitted
                    ):
                        continue
                    region = interior_approach(axis, fixed, along, w, sign)
                    if clear(*region[:2], other_obstacles + moved_regions):
                        gap = distance(axis_position(axis, fixed, along, 0), p)
                        candidates.append(
                            (
                                gap + 0.10 * growth + 0.30 * moved_cost,
                                gap,
                                side,
                                fixed,
                                along,
                                yaw,
                                None,
                                region,
                                [],
                            )
                        )
                        break
        if span:
            x, _, z = source["center"]
            source_axis = source["normal_axis"]
            a = transform((x, span[0]) if source_axis == 0 else (span[0], z))
            b = transform((x, span[1]) if source_axis == 0 else (span[1], z))
            span_min, span_max = sorted((a[1 - axis], b[1 - axis]))
            # Retain measured adjacent wall lengths, clipped at real obstructions.
            left = max(0.15, p[1 - axis] - span_min - w / 2)
            right = max(0.15, span_max - p[1 - axis] - w / 2)
            normals = grid(bounds[i] + 0.52, bounds[i + 1] - 0.52, p[axis], 0.15)
            alongs = grid(bounds[j] + w / 2 + 0.16, bounds[j + 1] - w / 2 - 0.16, p[1 - axis], 0.15)
            for fixed in normals:
                if abs(fixed - p[axis]) > 1.30:
                    break
                for along in alongs:
                    gap = distance(axis_position(axis, fixed, along, 0), p)
                    if gap > 1.60 or (candidates and gap + 0.05 >= min(c[0] for c in candidates)):
                        continue
                    region = interior_approach(axis, fixed, along, w)
                    if not clear(*region[:2], attached):
                        continue
                    low = max(bounds[j], along - w / 2 - left)
                    high = min(bounds[j + 1], along + w / 2 + right)
                    # Clip adjacent wall panels against existing geometry. The
                    # opening and both jambs must remain continuous.
                    for center, size, _ in attached:
                        if abs(center[axis] - fixed) > size[axis] / 2 + 0.055:
                            continue
                        lo = center[1 - axis] - size[1 - axis] / 2 - 0.04
                        hi = center[1 - axis] + size[1 - axis] / 2 + 0.04
                        if hi <= along - w / 2:
                            low = max(low, hi)
                        elif lo >= along + w / 2:
                            high = min(high, lo)
                        else:
                            low = along
                            high = along
                            break
                    if low > along - w / 2 - 0.10 or high < along + w / 2 + 0.10:
                        continue
                    panels = []
                    for lo, hi in ((low, along - w / 2), (along + w / 2, high)):
                        panels.append(
                            (
                                axis_position(axis, fixed, (lo + hi) / 2, 1.25),
                                axis_extent(axis, 0.08, hi - lo, 2.5),
                                "partition wall",
                            )
                        )
                    # Avoid placing a wall over the existing initial viewpoint.
                    if any(intersects(state.eye, (0.18, 0.18, 0.18), panel) for panel in panels):
                        continue
                    partition = {"axis": axis, "fixed": fixed, "low": low, "high": high}
                    yaw = 0 if axis == 0 else 90
                    candidates.append(
                        (gap + 0.05, gap, "partition", fixed, along, yaw, partition, region, panels)
                    )
        if not candidates:
            # A narrow entrance vestibule is an extension of the original room
            # footprint. Grow only the side facing the source opening.
            side = door["side"]
            index, sign, yaw = WALLS[side]
            edge = (
                min(c[0][axis] - c[1][axis] / 2 for c in attached)
                if sign == 1
                else max(c[0][axis] + c[1][axis] / 2 for c in attached)
            )
            fixed = (
                min(bounds[index], edge - 0.55) if sign == 1 else max(bounds[index], edge + 0.55)
            )
            # Earlier doors on the same wall cannot be invalidated by extension.
            # Use a free perpendicular wall if one is already committed.
            if any(o["side"] == side for o in fitted):
                fixed = bounds[index]
                for side2, (index2, sign2, yaw2) in WALLS.items():
                    if any(o["side"] == side2 for o in fitted):
                        continue
                    ax = index2 // 2
                    jj = (1 - ax) * 2
                    f = bounds[index2]
                    for a in grid(
                        bounds[jj] + w / 2 + 0.07, bounds[jj + 1] - w / 2 - 0.07, p[1 - ax]
                    ):
                        reg = interior_approach(ax, f, a, w, sign2)
                        if clear(*reg[:2], attached) and not any(
                            o["side"] == side2 and abs(a - o["along"]) < (w + o["width"]) / 2 + 0.04
                            for o in windows
                        ):
                            gap = distance(axis_position(ax, f, a, 0), p)
                            candidates.append((gap + 1, gap, side2, f, a, yaw2, None, reg, []))
                            break
            else:
                for along in grid(
                    bounds[j] + w / 2 + 0.06, bounds[j + 1] - w / 2 - 0.06, p[1 - axis]
                ):
                    if any(
                        o["side"] == side and abs(along - o["along"]) < (w + o["width"]) / 2 + 0.04
                        for o in windows
                    ):
                        continue
                    region = interior_approach(axis, fixed, along, w, sign)
                    if clear(*region[:2], attached):
                        gap = distance(axis_position(axis, fixed, along, 0), p)
                        candidates.append((gap, gap, side, fixed, along, yaw, None, region, []))
                        break
            if not candidates:
                # Preserve the original known opening if the geometry is too dense.
                side = door["side"]
                index, sign, yaw = WALLS[side]
                fixed = bounds[index]
                along = door["along"]
                region = interior_approach(axis, fixed, along, w, sign)
                gap = distance(axis_position(axis, fixed, along, 0), p)
                candidates.append((gap + 10, gap, side, fixed, along, yaw, None, region, []))
        _, gap, side, fixed, along, yaw, partition, region, panels = min(
            candidates, key=lambda c: c[0]
        )
        if side != "partition":
            axis = wall_axis(side)
            index, sign, _ = WALLS[side]
            if fixed != bounds[index]:
                for prior in fitted:
                    if prior["side"] != side:
                        continue
                    old_region = interior_approach(
                        axis, bounds[index], prior["along"], prior["width"], sign
                    )
                    if old_region in reserved:
                        reserved.remove(old_region)
                    reserved.append(
                        interior_approach(axis, fixed, prior["along"], prior["width"], sign)
                    )
                    prior["mapped_xy"] = list(axis_position(axis, fixed, prior["along"], 0)[:2])
                    prior["projection_gap_m"] = distance(
                        prior["mapped_xy"], prior["source_mapped_xy"]
                    )
                    if obj := state.objects.get(prior.get("object_id")):
                        obj.position = axis_position(axis, fixed, prior["along"], prior["center_z"])
            bounds[index] = fixed
        door.update(
            side=side,
            along=along,
            projection_gap_m=gap,
            mapped_xy=list(axis_position(axis, fixed, along, 0)[:2]),
        )
        if partition:
            door["partition"] = partition
        obj = state.objects.get(door.get("object_id"))
        if obj:
            obj.position = axis_position(axis, fixed, along, door["center_z"])
            obj.yaw = yaw
            obj.approach_yaw = yaw
        fitted.append(door)
        reserved.extend([region, *panels])
    follow_wall(state, bounds, original, windows)
    return bounds, windows + fitted, reserved


def support_slot(obj, parent, preferred, occupied, objects):
    """Search empty, physically supported positions on all measured shelf levels."""
    excluded = {parent.object_id}
    ancestor = parent.parent or parent.component_of
    while ancestor in objects and ancestor not in excluded:
        excluded.add(ancestor)
        item = objects[ancestor]
        ancestor = item.parent or item.component_of
    obstacles = [o for o in occupied if o[2] not in excluded]
    size = parent.proxy_extent
    center = parent.position
    support = parent.placement_z_offset
    if support is None:
        support = 0 if parent.openable else size[2] / 2
    levels = sorted(set(parent.placement_surfaces or (support,)))
    regions = parent.placement_regions or tuple((0, 0, size[0], size[1], level) for level in levels)
    result = []
    for yaw in (0, 90):
        obj.yaw = yaw
        e = obj.proxy_extent
        for dx, dy, sx, sy, level in regions:
            if parent.placement_inner_size:
                sx, sy = parent.placement_inner_size
            if parent.category == "StoveBurner":
                sx = max(sx, e[0])
                sy = max(sy, e[1])
            if parent.category in {"Bed", "Sofa", "ArmChair"}:
                level = size[2] * 0.15
            if e[0] > sx + 0.001 or e[1] > sy + 0.001:
                continue
            if parent.openable:
                ceiling = min((h for h in levels if h > level + 0.001), default=size[2] / 2)
                if level + e[2] > ceiling + 0.002:
                    continue
            z = center[2] + level + e[2] / 2
            axes = []
            for axis, (offset, width) in enumerate(((dx, sx), (dy, sy))):
                lo = center[axis] + offset - (width - e[axis]) / 2
                hi = center[axis] + offset + (width - e[axis]) / 2
                coords = grid(lo, hi, preferred[axis], 0.06)
                for c, s, _ in obstacles:
                    if abs(c[2] - z) < (s[2] + e[2]) / 2:
                        for v in (
                            c[axis] - (s[axis] + e[axis]) / 2 - 0.005,
                            c[axis] + (s[axis] + e[axis]) / 2 + 0.005,
                        ):
                            if lo <= v <= hi:
                                coords.append(v)
                axes.append(sorted(set(coords), key=lambda v: abs(v - preferred[axis])))
            for x, y in sorted(
                ((x, y) for x in axes[0] for y in axes[1]), key=lambda p: distance(p, preferred)
            ):
                if clear((x, y, z), e, obstacles):
                    result.append((distance((x, y), preferred), (x, y, z), yaw))
                    break
    if result:
        _, pos, yaw = min(result)
        return pos, yaw
    return None


def floor_position(obj, preferred, bounds, occupied, protected_sides=()):
    """Find clear floor space, extending the room only when all existing slots fail."""
    for grow in (0, 0.35, 0.70, 1.05, 1.40, 1.85, 2.40):
        candidates = []
        for side, (i, sign, _) in WALLS.items():
            if grow and side in protected_sides and len(protected_sides) < 4:
                continue
            trial = bounds.copy()
            trial[i] -= sign * grow
            for yaw in (0, 90):
                obj.yaw = yaw
                e = obj.proxy_extent
                xs = grid(
                    trial[0] + e[0] / 2 + 0.05, trial[1] - e[0] / 2 - 0.05, preferred[0], 0.14
                )
                ys = grid(
                    trial[2] + e[1] / 2 + 0.05, trial[3] - e[1] / 2 - 0.05, preferred[1], 0.14
                )
                for x, y in sorted(
                    ((x, y) for x in xs for y in ys), key=lambda p: distance(p, preferred)
                ):
                    p = (x, y, e[2] / 2)
                    if clear(p, e, occupied):
                        candidates.append((distance(p, preferred), p, yaw, trial))
                        break
        if candidates:
            _, position, yaw, trial = min(candidates)
            bounds[:] = trial
            return position, yaw
    return None


def complete_objects(
    state,
    snapshot,
    mapped,
    sizes,
    measured,
    transform,
    bounds,
    reserved,
    target_counts,
    protected_sides,
):
    refs = {o["objectId"]: o for o in snapshot["objects"]}
    by_id = state.objects
    assigned = {v for v in mapped.values() if v in by_id}
    counts = Counter(o.category for o in by_id.values())
    # Match authored records omitted by an earlier audit before choosing deficits.
    for obj in by_id.values():
        if obj.object_id in assigned:
            continue
        options = [
            o
            for o in refs.values()
            if o["objectId"] not in mapped and o["objectType"] == obj.category
        ]
        if options:
            source = min(options, key=lambda o: distance(transform(xy(o)), obj.position))
            mapped[source["objectId"]] = obj.object_id
            assigned.add(obj.object_id)
    aliases = defaultdict(int)
    for obj in by_id.values():
        aliases[obj.category] = max(aliases[obj.category], obj.reference_index or 0)
    for cat, num in counts.items():
        aliases[cat] = max(aliases[cat], num)
    original_ids = set(by_id)
    occupied = [
        proxy(o) for o in by_id.values() if not o.component_of and o.category != "Doorway"
    ] + reserved
    backend = IsaacBackend.__new__(IsaacBackend)
    backend.central_root = backend.props_root = backend.residential_root = None
    supplementary = []
    placed = []
    skipped = []

    def commit(obj):
        obj.object_id = f"finished_{len(by_id)-len(original_ids)+1:03d}_{obj.category.lower()}"
        aliases[obj.category] += 1
        obj.reference_index = aliases[obj.category]
        by_id[obj.object_id] = obj
        counts[obj.category] += 1
        occupied.append(proxy(obj))
        return obj

    def make_support(preferred, category, required):
        # Prefer a freestanding existing cabinet/counter or side table, depending
        # on the source support. Its actual top is used for the new contents.
        category = "CounterTop" if category in {"CounterTop", "StoveBurner"} else "SideTable"
        size = (
            max(0.55 if category == "CounterTop" else 0.48, required[0] + 0.12),
            max(0.75 if category == "CounterTop" else 0.58, required[1] + 0.14),
            0.79 if category == "CounterTop" else 0.58,
        )
        helper = ObjectState("", category, (0, 0, 0), size, (0.5, 0.5, 0.5), receptacle=True)
        slot = floor_position(helper, preferred, bounds, occupied, protected_sides)
        if not slot:
            return None
        helper.position, helper.yaw = slot
        commit(helper)
        supplementary.append(helper.object_id)
        return helper

    missing = [
        o
        for o in refs.values()
        if o["objectId"] not in mapped and counts[o["objectType"]] < target_counts[o["objectType"]]
    ]
    missing.sort(
        key=lambda o: (
            o["objectType"] not in FURNITURE,
            not o["receptacle"],
            not o["pickupable"],
            o["objectId"],
        )
    )
    for item in missing:
        cat = item["objectType"]
        source_id = item["objectId"]
        if counts[cat] >= target_counts[cat]:
            continue
        size = measured_size(item, sizes, measured)
        asset = ART.get(cat)
        if size is None or backend.visual_reference(cat, visual_asset=asset) is None:
            skipped.append((cat, source_id))
            continue
        obj = ObjectState(
            "",
            cat,
            (0, 0, 0),
            size,
            (0.5, 0.5, 0.5),
            pickupable=item["pickupable"],
            receptacle=item["receptacle"],
            openable=item["openable"],
            toggleable=item["toggleable"],
            opened=item["isOpen"],
            toggled=item["isToggled"],
            sliceable=cat in FOOD,
            visual_asset=asset,
        )
        if cat == "CoffeeMachine":
            obj.placement_z_offset = -0.422 * size[2]
        if cat in {"Mug", "Cup"}:
            obj.placement_z_offset = -0.48 * size[2]
        preferred = transform(xy(item))
        source_parents = [refs[p] for p in item["parentReceptacles"] or [] if p in refs]
        parent_cats = {o["objectType"] for o in source_parents}
        parent_ids = {mapped.get(o["objectId"]) for o in source_parents}
        slot = None
        parent = None
        if cat == "Faucet":
            sinks = sorted(
                (o for o in by_id.values() if o.category in {"SinkBasin", "BathtubBasin"}),
                key=lambda o: distance(o.position, preferred),
            )
            for sink in sinks:
                x, y, z = sink.position
                sx, sy, sz = sink.proxy_extent
                for dy in (0, sy * 0.32, -sy * 0.32, sy * 0.50, -sy * 0.50):
                    p = (x + sx * 0.35, y + dy, z + sz / 2 + size[2] / 2)
                    if clear(p, obj.proxy_extent, [o for o in occupied if o[2] != sink.object_id]):
                        slot = (p, 0)
                        break
                if slot:
                    break
        elif cat in {"Curtains", "ShowerCurtain"}:
            candidates = [
                o
                for o in by_id.values()
                if o.category in ({"Window"} if cat == "Curtains" else {"BathtubBasin"})
            ]
            for wall in sorted(candidates, key=lambda o: distance(o.position, preferred)):
                x, y, z = wall.position
                e = wall.proxy_extent
                if cat == "ShowerCurtain":
                    # Hang across the large side of the bathtub, with the bottom
                    # above its rim. Test both long edges against nearby furniture.
                    long_axis = 0 if e[0] <= e[1] else 1
                    for axis in (long_axis, 1 - long_axis):
                        obj.size = (size[0], min(size[1], e[1 - axis] + 0.12), size[2])
                        obj.yaw = 0 if axis == 0 else 90
                        center_z = z + e[2] / 2 + obj.size[2] / 2 + 0.025
                        for sign in (-1, 1):
                            p = axis_position(
                                axis,
                                wall.position[axis] + sign * (e[axis] / 2 + obj.size[0] / 2 + 0.02),
                                wall.position[1 - axis],
                                center_z,
                            )
                            excluded = {
                                wall.object_id,
                                *[
                                    o.object_id
                                    for o in by_id.values()
                                    if o.component_of == wall.object_id
                                ],
                            }
                            if clear(
                                p, obj.proxy_extent, [o for o in occupied if o[2] not in excluded]
                            ):
                                slot = (p, obj.yaw)
                                break
                        if slot:
                            break
                    if slot:
                        break
                else:
                    axis = 0 if e[0] <= e[1] else 1
                    obj.yaw = wall.yaw
                    sign = 1 if wall.yaw in (180, -90) else -1
                    p = axis_position(
                        axis,
                        wall.position[axis] + sign * (e[axis] / 2 + size[0] / 2 + 0.02),
                        wall.position[1 - axis],
                        z,
                    )
                    if clear(p, obj.proxy_extent, [o for o in occupied if o[2] != wall.object_id]):
                        slot = (p, obj.yaw)
                        break
        elif cat == "BaseballBat":
            obj.pitch = -90
            slot = floor_position(obj, preferred, bounds, occupied, protected_sides)
        if slot is None and cat not in FURNITURE:
            supports = [
                o
                for o in by_id.values()
                if o.category in SURFACES and o.object_id not in parent_ids
            ]
            exact = sorted(
                (by_id[k] for k in parent_ids if k in by_id),
                key=lambda o: (
                    o.category not in parent_cats,
                    distance(o.position, preferred),
                    o.object_id,
                ),
            )
            supports.sort(
                key=lambda o: (
                    o.category not in parent_cats,
                    not (
                        o.category
                        in {
                            "CounterTop",
                            "SideTable",
                            "DiningTable",
                            "Desk",
                            "Dresser",
                            "Shelf",
                            "TVStand",
                        }
                    ),
                    distance(o.position, preferred),
                )
            )
            # Prefer the original type of support. Cookware from a crowded
            # burner can use the adjacent counter rather than a dining table.
            kitchen_support = bool(parent_cats & {"CounterTop", "StoveBurner"})
            tried_counter = False
            for candidate in exact + supports:
                if (
                    kitchen_support
                    and candidate.category not in parent_cats | {"CounterTop"}
                    and not tried_counter
                ):
                    tried_counter = True
                    helper = make_support(preferred, "CounterTop", size)
                    if helper:
                        attempt = support_slot(obj, helper, preferred, occupied, by_id)
                        if attempt:
                            slot = attempt
                            parent = helper
                            break
                # Do not store ordinary counter clutter inside a closed fixture.
                if candidate.openable and candidate.category not in parent_cats:
                    continue
                if (
                    candidate.category
                    in {"StoveBurner", "SinkBasin", "BathtubBasin", "GarbageCan", "Pot", "Pan"}
                    and candidate.category not in parent_cats
                ):
                    continue
                if (
                    candidate.category in {"Bed", "Sofa", "ArmChair"}
                    and candidate.category not in parent_cats
                ):
                    continue
                attempt = support_slot(obj, candidate, preferred, occupied, by_id)
                if attempt:
                    slot = attempt
                    parent = candidate
                    break
            if (
                slot is None
                and (source_parents or item["position"]["y"] > 0.45)
                and cat not in {"Faucet", "Curtains", "ShowerCurtain"}
            ):
                helper = make_support(preferred, min(parent_cats, default="CounterTop"), size)
                if helper:
                    slot = support_slot(obj, helper, preferred, occupied, by_id)
                    parent = helper if slot else None
        if slot is None:
            slot = floor_position(obj, preferred, bounds, occupied, protected_sides)
        if slot is None:
            skipped.append((cat, source_id))
            continue
        obj.position, obj.yaw = slot
        if parent:
            obj.parent = parent.object_id
        commit(obj)
        mapped[source_id] = obj.object_id
        placed.append(
            {
                "object_id": obj.object_id,
                "source_id": source_id,
                "category": cat,
                "source_parents": sorted(parent_cats),
                "port_parent": parent.category if parent else None,
            }
        )
    return placed, supplementary, skipped, dict(target_counts - counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "splits-file",
        "data-root",
        "snapshots",
        "prior-audit",
        "refinement-audit",
        "completion-audit",
        "object-sizes",
        "entrances",
        "audit",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--output", type=Path, default=SCENE_DIRECTORY / "reference_finished.json")
    args = parser.parse_args()
    tasks, _ = load_compatibility_suite(args.splits_file, args.data_root)
    unique = {t.trajectory_id: t for t in tasks}
    states = {k: load_scene(t, include_reference_finished=False) for k, t in unique.items()}
    dimensions = defaultdict(list)
    for s in states.values():
        for o in s.objects.values():
            dimensions[o.category].append(o.size)
    sizes = {
        k: tuple(median(v[i] for v in vals) for i in range(3)) for k, vals in dimensions.items()
    }
    sizes.update(SIZES)
    audits = [
        json.loads(p.read_text())
        for p in (args.prior_audit, args.refinement_audit, args.completion_audit)
    ]
    measured = json.loads(args.object_sizes.read_text())
    source_rooms = json.loads(args.entrances.read_text())
    output = {}
    report = {}
    for key, task in sorted(unique.items()):
        state = states[key]
        before = {k: asdict(o) for k, o in state.objects.items()}
        old_bounds = list(state.room_bounds)
        snapshot = json.loads((args.snapshots / f"{key}.json").read_text())
        reference = snapshot["objects"]
        base = load_scene(
            task,
            include_reference_additions=False,
            include_reference_refinements=False,
            include_reference_completion=False,
            include_reference_finished=False,
        )
        transform, _, _ = mapping(reference, base.objects, snapshot["reachable"])
        bounds, openings, reserved = fit_entrances(state, transform)
        fit_bounds = bounds.copy()
        mapped = {
            o["source_id"]: o["port_id"]
            for audit in audits
            for o in audit[key]["source_mapping"]
            if o["port_id"] in state.objects
        }
        target = Counter(o["objectType"] for o in reference)
        placed, helpers, skipped, remaining = complete_objects(
            state,
            snapshot,
            mapped,
            sizes,
            measured.get(task.floor_plan, {}),
            transform,
            bounds,
            reserved,
            target,
            {e["side"] for e in openings if e.get("is_entrance") and not e.get("partition")},
        )
        # Growth during object placement must not displace already fitted doors.
        # Shift perimeter openings together with the wall; partition planes stay fixed.
        windows = [o for o in openings if not o.get("is_entrance")]
        follow_wall(state, bounds, fit_bounds, windows)
        for e in openings:
            if not e.get("is_entrance") or e.get("partition"):
                continue
            i, sign, yaw = WALLS[e["side"]]
            axis = i // 2
            fixed = bounds[i]
            e["mapped_xy"] = list(axis_position(axis, fixed, e["along"], 0)[:2])
            e["projection_gap_m"] = distance(e["mapped_xy"], e["source_mapped_xy"])
            if obj := state.objects.get(e.get("object_id")):
                obj.position = axis_position(axis, fixed, e["along"], e["center_z"])
        relocate_wall_fixtures(state, bounds, openings)
        repair_apertures(state, bounds, openings)
        # Verify entrance approaches against all final object proxies.
        clearance = []
        for e in openings:
            if not e.get("is_entrance"):
                continue
            if e.get("partition"):
                axis = e["partition"]["axis"]
                fixed = e["partition"]["fixed"]
                sign = 0
            else:
                i, sign, _ = WALLS[e["side"]]
                axis = i // 2
                fixed = bounds[i]
            region = interior_approach(axis, fixed, e["along"], e["width"], sign)
            blockers = [
                o.object_id
                for o in state.objects.values()
                if o.category != "Doorway"
                and not o.component_of
                and intersects(*region[:2], proxy(o))
            ]
            clearance.append(
                {
                    "side": e["side"],
                    "along": e["along"],
                    "projection_gap_m": e["projection_gap_m"],
                    "blockers": blockers,
                    "aperture_blockers": [
                        o.object_id
                        for o in state.objects.values()
                        if o.category != "Doorway"
                        and not o.component_of
                        and intersects(*list(entrance_geometry([e], bounds))[1][:2], proxy(o))
                    ],
                    "partition": bool(e.get("partition")),
                }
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
            "additions": additions,
            "updates": updates,
            "room_bounds": bounds,
            "openings": openings,
        }
        report[key] = {
            "floor_plan": task.floor_plan,
            "source_room_bounds": source_rooms[task.floor_plan]["source_room_bounds"],
            "placed": placed,
            "helpers": helpers,
            "skipped": skipped,
            "remaining": remaining,
            "old_bounds": old_bounds,
            "room_bounds": bounds,
            "entrances": clearance,
        }
    args.output.write_text(json.dumps(output, indent=2) + "\n")
    args.audit.parent.mkdir(parents=True, exist_ok=True)
    args.audit.write_text(json.dumps(report, indent=2) + "\n")
    entrances = [e for v in report.values() for e in v["entrances"]]
    print(
        "placed",
        sum(len(v["placed"]) for v in report.values()),
        "helpers",
        sum(len(v["helpers"]) for v in report.values()),
        "remaining",
        sum(sum(v["remaining"].values()) for v in report.values()),
        "entrances",
        len(entrances),
        "blocked",
        sum(bool(e["blockers"]) for e in entrances),
        "median gap",
        median(e["projection_gap_m"] for e in entrances),
        "partitions",
        sum(e["partition"] for e in entrances),
    )


if __name__ == "__main__":
    main()
