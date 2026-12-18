"""Generate initial exploration aliases from official scene inventories."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from ..isaac_sim.scene import load_scene
from .evaluate import load_compatibility_suite


def generate(tasks, snapshots, audits):
    by_trajectory = {task.trajectory_id: task for task in tasks}
    result = {}
    for trajectory, task in sorted(by_trajectory.items()):
        snapshot = json.loads((snapshots / f"{trajectory}.json").read_text())
        state = load_scene(task)
        mapped = {}
        for audit in audits:
            entry = audit[trajectory]
            for row in entry.get("source_mapping", []) + entry.get("placed", []):
                if row["source_id"] and row.get("port_id", row.get("object_id")) in state.objects:
                    mapped[row["source_id"]] = row.get("port_id", row.get("object_id"))
        groups = defaultdict(list)
        for obj in state.objects.values():
            if obj.receptacle or obj.pickupable:
                groups[obj.category].append(obj)
        refs = {obj["objectId"]: obj for obj in snapshot["objects"]}
        names = snapshot["name_to_id"]
        aliases = {}
        used = set()
        # The original authored instances carry the calibrated local numbering.
        # Preserve those identities while reconciling supplementary objects.
        source_names_lower = {name.lower() for name in names}
        for category, objects in groups.items():
            for local, obj in enumerate(objects, 1):
                if obj.object_id.startswith(("reference_", "refined_", "complete_", "finished_")):
                    continue
                index = obj.reference_index or local
                name = category.lower() + (f"_{index}" if index > 1 else "")
                if name in source_names_lower and name not in aliases:
                    aliases[name] = obj.object_id
                    used.add(obj.object_id)
        # Source mappings identify the added instances.
        for name, source in names.items():
            port = mapped.get(source)
            obj = state.objects.get(port)
            if (name.lower() not in aliases and obj is not None
                    and obj.category == refs[source]["objectType"] and port not in used):
                aliases[name.lower()] = port
                used.add(port)
        for name, source in names.items():
            if name.lower() in aliases:
                continue
            category = refs[source]["objectType"]
            suffix = name.rsplit("_", 1)[-1]
            index = int(suffix) if suffix.isdigit() else 1
            candidates = [(local, obj) for local, obj in enumerate(groups[category], 1)
                          if obj.object_id not in used]
            if not candidates:
                continue
            _, obj = min(candidates, key=lambda pair: (
                abs((pair[1].reference_index or pair[0]) - index),
                pair[0],
            ))
            aliases[name.lower()] = obj.object_id
            used.add(obj.object_id)
        # The original room objects were authored together with their contents.
        # Prefer the parent supported by those identities over the independently
        # matched furniture geometry, which can confuse adjacent cabinets.
        by_source = {source: aliases[name.lower()] for name, source in names.items()
                     if name.lower() in aliases}
        source_groups = defaultdict(list)
        for source, obj in refs.items():
            source_groups[obj["objectType"]].append(source)
        for category, sources in source_groups.items():
            if len(sources) == len(groups[category]) == 1:
                by_source[sources[0]] = groups[category][0].object_id
        votes = defaultdict(Counter)
        for source, port in by_source.items():
            obj = state.objects[port]
            if not obj.pickupable or not obj.parent or port.startswith(
                    ("reference_", "refined_", "complete_", "finished_")):
                continue
            for source_parent in refs[source]["parentReceptacles"] or ():
                for parent in state.ancestors(obj):
                    if refs[source_parent]["objectType"] == parent.category:
                        votes[source_parent][parent.object_id] += 1
        source_names = {source: name.lower() for name, source in names.items()}
        assigned_parents = set()
        for source, counts in sorted(votes.items(), key=lambda item: -max(item[1].values())):
            name = source_names.get(source)
            if name not in aliases or len(counts) != 1:
                continue
            port = next(iter(counts))
            if port in assigned_parents:
                continue
            assigned_parents.add(port)
            previous = aliases[name]
            if port == previous:
                continue
            displaced = next((key for key, value in aliases.items() if value == port), None)
            if displaced:
                aliases[displaced] = previous
            aliases[name] = port
        result[trajectory] = aliases
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--splits-file", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--snapshots", type=Path, required=True)
    parser.add_argument("--audit", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    tasks, _ = load_compatibility_suite(args.splits_file, args.data_root)
    data = generate(tasks, args.snapshots, [json.loads(p.read_text()) for p in args.audit])
    args.output.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
