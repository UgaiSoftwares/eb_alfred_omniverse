"""Measure original prefab bounds from the installed reference Unity scenes.

No source mesh is exported. Dimensions are measured in each original object's
local orientation and can be reused for restored copies of the same prefab.
"""

import argparse
from functools import lru_cache
import json
from pathlib import Path
import re

import numpy as np
import UnityPy

from extract_reference_openings import local_transform, vector


def extract(level, names):
    env = UnityPy.load(str(level))
    transforms = {o.path_id: o.read() for o in env.objects if o.type.name == "Transform"}
    game_objects = {o.path_id: o.read() for o in env.objects if o.type.name == "GameObject"}
    by_name = {o.m_Name: o for o in game_objects.values()}

    @lru_cache(None)
    def world(tid):
        t = transforms[tid]
        local = local_transform(t)
        parent = t.m_Father.path_id
        return world(parent) @ local if parent in transforms else local

    result = {}
    for name in names:
        obj = by_name.get(name)
        if obj is None:
            continue
        tid = next(
            (c.component.path_id for c in obj.m_Component if c.component.type.name == "Transform"),
            None,
        )
        if tid not in transforms:
            continue
        root = world(tid)
        axes = root[:3, :3] / np.maximum(np.linalg.norm(root[:3, :3], axis=0), 1e-10)
        points = []
        pending = [tid]
        while pending:
            node = pending.pop()
            t = transforms[node]
            go = game_objects.get(t.m_GameObject.path_id)
            if go is None:
                continue
            if node != tid and re.match(r"[A-Za-z]+_[0-9a-f]{8}$", go.m_Name):
                # Separate interactive child prefab (e.g. a burner or sink basin).
                continue
            pending.extend(p.path_id for p in t.m_Children if p.path_id in transforms)
            for c in go.m_Component:
                if c.component.type.name != "MeshFilter":
                    continue
                try:
                    mesh = c.component.read().m_Mesh.read()
                    box = mesh.m_LocalAABB
                    center = vector(box.m_Center)
                    extent = vector(box.m_Extent)
                    matrix = world(node)
                    points.extend(
                        (matrix @ np.r_[center + extent * np.array([a, b, d]), 1])[:3]
                        for a in (-1, 1)
                        for b in (-1, 1)
                        for d in (-1, 1)
                    )
                except Exception:
                    continue
        if points:
            points = (np.array(points) - root[:3, 3]) @ axes
            extent = points.max(axis=0) - points.min(axis=0)
            if min(extent) > 0.001 and max(extent) < 5:
                result[name] = [float(extent[i]) for i in (0, 2, 1)]
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--unity-data", type=Path, required=True)
    p.add_argument("--snapshots", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    e = UnityPy.load(str(args.unity_data / "globalgamemanagers"))
    scenes = next(o.read_typetree()["scenes"] for o in e.objects if o.type.name == "BuildSettings")
    names = {}
    for path in args.snapshots.glob("*.json"):
        d = json.loads(path.read_text())
        floor = "FloorPlan" + d["task"]["task"].split("/")[0].rsplit("-", 1)[-1]
        names.setdefault(floor, set()).update(o["name"].split("(Clone)")[0] for o in d["objects"])
    result = {}
    for floor, objects in sorted(names.items()):
        index = scenes.index(f"Assets/Scenes/{floor}_physics.unity")
        result[floor] = extract(args.unity_data / f"level{index}", objects)
        print(floor, len(result[floor]), "/", len(objects), flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
