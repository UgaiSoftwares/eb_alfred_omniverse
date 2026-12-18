"""Read entrance positions from the locally installed legacy AI2-THOR Unity build.

Only geometry metadata is exported. Unity meshes and materials remain in their
original installation. This offline tool requires UnityPy and NumPy.
"""

import argparse
import json
from functools import lru_cache
from pathlib import Path
import re

import numpy as np
import UnityPy
from UnityPy.helpers.MeshHelper import MeshHandler


def vector(value):
    return np.array([value.x, value.y, value.z], dtype=float)


def local_transform(transform):
    q = transform.m_LocalRotation
    x, y, z, w = q.x, q.y, q.z, q.w
    matrix = np.eye(4)
    matrix[:3, :3] = np.array(
        [
            [1 - 2 * y * y - 2 * z * z, 2 * x * y - 2 * z * w, 2 * x * z + 2 * y * w],
            [2 * x * y + 2 * z * w, 1 - 2 * x * x - 2 * z * z, 2 * y * z - 2 * x * w],
            [2 * x * z - 2 * y * w, 2 * y * z + 2 * x * w, 1 - 2 * x * x - 2 * y * y],
        ]
    ) @ np.diag(vector(transform.m_LocalScale))
    matrix[:3, 3] = vector(transform.m_LocalPosition)
    return matrix


def merged_intervals(intervals, tolerance=0.06):
    merged = []
    for low, high in sorted(intervals):
        if merged and low <= merged[-1][1] + tolerance:
            merged[-1][1] = max(merged[-1][1], high)
        else:
            merged.append([low, high])
    return merged


def section_segments(triangles, height):
    """Axis-aligned wall sections at an exact reference-scene height."""
    segments = []
    for triangle in triangles:
        if triangle[:, 1].min() >= height or triangle[:, 1].max() <= height:
            continue
        points = []
        for a, b in zip(triangle, np.roll(triangle, 1, axis=0)):
            if (a[1] - height) * (b[1] - height) < 0:
                points.append(a + (b - a) * (height - a[1]) / (b[1] - a[1]))
        if len(points) != 2:
            continue
        a, b = points
        for normal, along in ((0, 2), (2, 0)):
            if abs(a[normal] - b[normal]) < 0.018 and abs(a[along] - b[along]) > 0.035:
                segments.append(
                    (
                        normal,
                        float((a[normal] + b[normal]) / 2),
                        float(min(a[along], b[along])),
                        float(max(a[along], b[along])),
                    )
                )
    return segments


def lintel_openings(triangles):
    """Find floor-level gaps that have a wall above them, excluding windows."""
    lower = section_segments(triangles, 0.25) + section_segments(triangles, 1.05)
    upper = section_segments(triangles, 2.20)
    groups = {}
    for axis, plane, low, high in upper:
        key = next(
            (key for key in groups if key[0] == axis and abs(key[1] - plane) < 0.045), (axis, plane)
        )
        groups.setdefault(key, []).append((low, high))
    result = []
    for (axis, plane), intervals in groups.items():
        below = merged_intervals(
            [(a, b) for i, p, a, b in lower if i == axis and abs(p - plane) < 0.065]
        )
        if not below:
            continue
        for low, high in merged_intervals(intervals):
            for left, right in zip(below, below[1:]):
                a, b = max(low, left[1]), min(high, right[0])
                if a > left[1] + 0.08 or b < right[0] - 0.08 or not 0.60 <= b - a <= 2.2:
                    continue
                # Verify the lintel covers this entire interval.
                if low <= a + 0.04 and high >= b - 0.04:
                    center = [plane, 1.05, (a + b) / 2] if axis == 0 else [(a + b) / 2, 1.05, plane]
                    result.append(
                        {
                            "name": "wall-lintel gap",
                            "center": center,
                            "normal_axis": axis,
                            "width": b - a,
                            "height": 2.1,
                            "bottom": 0.0,
                            "evidence": "wall cross-section (height estimated)",
                            "closed_leaf": False,
                        }
                    )
    return result


def extract(level):
    env = UnityPy.load(str(level))
    transforms = {o.path_id: o.read() for o in env.objects if o.type.name == "Transform"}
    objects = {o.path_id: o.read() for o in env.objects if o.type.name == "GameObject"}

    @lru_cache(None)
    def world(tid):
        t = transforms[tid]
        local = local_transform(t)
        parent = t.m_Father.path_id
        return world(parent) @ local if parent in transforms else local

    def hierarchy(t):
        names = []
        while t.m_Father.path_id in transforms:
            t = transforms[t.m_Father.path_id]
            o = objects.get(t.m_GameObject.path_id)
            if o:
                names.append(o.m_Name)
        return names

    frames, leaves, wall_bounds, floor_bounds, wall_triangles, generic_triangles = (
        [],
        [],
        [],
        [],
        [],
        [],
    )
    errors = []
    for oid, obj in objects.items():
        name = obj.m_Name
        if not obj.m_IsActive or not re.search(
            r"door|entrance|archway|wall|floor|room\.|polysurface", name, re.I
        ):
            continue
        tf = next(
            (c.component.path_id for c in obj.m_Component if c.component.type.name == "Transform"),
            None,
        )
        if tf not in transforms:
            continue
        parents = hierarchy(transforms[tf])
        if not any("structure" in p.lower() for p in parents):
            continue
        meshptr = next(
            (c.component for c in obj.m_Component if c.component.type.name == "MeshFilter"), None
        )
        if meshptr is None:
            continue
        try:
            m = meshptr.read().m_Mesh.read()
            box = m.m_LocalAABB
            center = vector(box.m_Center)
            extent = vector(box.m_Extent)
            matrix = world(tf)
            points = np.array(
                [
                    matrix @ np.r_[center + extent * np.array([a, b, c]), 1]
                    for a in (-1, 1)
                    for b in (-1, 1)
                    for c in (-1, 1)
                ]
            )[:, :3]
            lo, hi = points.min(axis=0), points.max(axis=0)
            span = hi - lo
            if (
                re.search(r"door|entrance|archway", name, re.I)
                and span[1] > 1.45
                and max(span[0], span[2]) > 0.45
                and min(span[0], span[2]) < 0.5
            ):
                axis = 0 if span[0] < span[2] else 2
                row = dict(
                    name=name,
                    game_object_id=oid,
                    transform_id=tf,
                    mesh=m.m_Name,
                    center=((lo + hi) / 2).tolist(),
                    bounds=[lo.tolist(), hi.tolist()],
                    normal_axis=axis,
                    width=float(span[2 if axis == 0 else 0]),
                    height=float(span[1]),
                    bottom=float(lo[1]),
                    parents=parents,
                    evidence="Unity scene mesh bounds",
                )
                (frames if "frame" in name.lower() else leaves).append(row)
            if re.search(r"floor", name, re.I) and span[0] > 1 and span[2] > 1 and span[1] < 0.6:
                floor_bounds.append([lo.tolist(), hi.tolist()])
            if (
                re.search(r"wall|room\.", name, re.I)
                or (re.search("polysurface", name, re.I) and min(span[0], span[2]) < 0.30)
            ) and span[1] > 1.5:
                wall_bounds.append([lo.tolist(), hi.tolist()])
                handler = MeshHandler(m)
                handler.process()
                vertices = np.array(handler.m_Vertices)
                vertices = (vertices @ matrix[:3, :3].T) + matrix[:3, 3]
                indices = np.array(handler.m_IndexBuffer)
                if len(indices) % 3 == 0 and indices.max() < len(vertices):
                    (wall_triangles if "wall" in name.lower() else generic_triangles).extend(
                        vertices[indices.reshape(-1, 3)]
                    )
        except Exception as exc:
            errors.append({"name": name, "error": str(exc)[:180]})
    # The frame and its leaf are a single entrance.
    doors = []
    for frame in frames:
        matching = [
            leaf
            for leaf in leaves
            if np.linalg.norm(np.array(leaf["center"]) - frame["center"]) < 0.35
        ]
        if matching:
            leaf = min(
                matching, key=lambda l: np.linalg.norm(np.array(l["center"]) - frame["center"])
            )
            frame["leaf"] = leaf
            frame["closed_leaf"] = True
            # Leaf size is a better aperture estimate than the outer jamb size.
            frame["width"] = min(frame["width"], leaf["width"] + 0.06)
            frame["height"] = min(frame["height"], leaf["height"] + 0.04)
        else:
            frame["closed_leaf"] = False
        if not any(np.linalg.norm(np.array(frame["center"]) - d["center"]) < 0.20 for d in doors):
            doors.append(frame)
    for leaf in leaves:
        if not any(np.linalg.norm(np.array(leaf["center"]) - d["center"]) < 0.35 for d in doors):
            leaf["closed_leaf"] = True
            doors.append(leaf)
    triangles = np.asarray(wall_triangles or generic_triangles)
    for gap in lintel_openings(triangles) if len(triangles) else []:
        if not any(np.linalg.norm(np.array(gap["center"]) - d["center"]) < 0.35 for d in doors):
            doors.append(gap)
    if len(triangles):
        sections = section_segments(triangles, 1.05)
        for door in doors:
            axis = door["normal_axis"]
            along_axis = 2 if axis == 0 else 0
            plane = door["center"][axis]
            along = door["center"][along_axis]
            lo = along - door["width"] / 2
            hi = along + door["width"] / 2
            adjacent = merged_intervals(
                [(a, b) for i, p, a, b in sections if i == axis and abs(p - plane) < 0.20]
            )
            left = [(a, b) for a, b in adjacent if a < lo and b >= lo - 0.22]
            right = [(a, b) for a, b in adjacent if b > hi and a <= hi + 0.22]
            if left and right:
                door["source_wall_span"] = [min(a for a, b in left), max(b for a, b in right)]
    room = floor_bounds or wall_bounds
    bounds = None
    if room:
        bounds = [
            [min(b[0][i] for b in room) for i in range(3)],
            [max(b[1][i] for b in room) for i in range(3)],
        ]
    return {"doors": doors, "source_room_bounds": bounds, "mesh_read_errors": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unity-data", type=Path, required=True)
    parser.add_argument("--floor-plans", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    env = UnityPy.load(str(args.unity_data / "globalgamemanagers"))
    scenes = next(
        o.read_typetree()["scenes"] for o in env.objects if o.type.name == "BuildSettings"
    )
    floors = json.loads(args.floor_plans.read_text())
    result = {}
    for floor in sorted(floors, key=lambda f: int(f.removeprefix("FloorPlan"))):
        index = scenes.index(f"Assets/Scenes/{floor}_physics.unity")
        result[floor] = {"level": index, **extract(args.unity_data / f"level{index}")}
        print(f"{floor}: {len(result[floor]['doors'])} entrances", flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
