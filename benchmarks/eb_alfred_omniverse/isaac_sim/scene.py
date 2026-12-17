"""Authored scene metadata shared by the logical and rendering backends."""

from dataclasses import replace
import json
from pathlib import Path

from ..tasks.state import ObjectState, SceneState


SCENE_DIRECTORY = Path(__file__).parent
LAYOUTS = {
    name: json.loads((SCENE_DIRECTORY / f"{name}.json").read_text(encoding="utf-8"))
    for name in ("kitchen", "bathroom", "living_room", "bedroom")
}
FLOOR_PLANS = {
    floor: name for name, layout in LAYOUTS.items() for floor in layout["floor_plans"]
}

SINK_FLOOR_HEIGHT = {"kitchen": 0.709, "bathroom": 0.84}


def sink_fixture(obj, room, objects):
    if obj.category != "SinkBasin" or room not in SINK_FLOOR_HEIGHT:
        return None
    x, y, z = obj.position
    rim = z + obj.size[2] / 2
    supported = any(
        item.category in {"CounterTop", "Cabinet", "Dresser"}
        and abs(item.position[0] - x) <= item.size[0] / 2
        and abs(item.position[1] - y) <= item.size[1] / 2
        and abs(item.position[2] + item.size[2] / 2 - rim) <= 0.13
        for item in objects.values()
    )
    return None if supported else room


def load_scene(task):
    name = FLOOR_PLANS.get(task.floor_plan)
    if name is None:
        raise ValueError(f"No authored scene mapping for {task.floor_plan}")
    layout = LAYOUTS[name]
    objects = {entry["object_id"]: ObjectState(**entry) for entry in layout["objects"]}
    floor = layout.get("floor_overrides", {}).get(task.floor_plan, {})
    for entry in floor.get("objects", []):
        objects[entry["object_id"]] = ObjectState(**entry)
    for object_id, placement in floor.get("placements", {}).items():
        objects[object_id] = replace(objects[object_id], **placement)
    variant = layout["variants"].get(task.trajectory_id, {})
    for entry in variant.get("objects", []):
        objects[entry["object_id"]] = ObjectState(**entry)
    for instance in variant.get("additional_instances", []):
        settings = {key: value for key, value in instance.items() if key != "source"}
        objects[instance["object_id"]] = replace(
            objects[instance["source"]], **settings, processes=set(),
        )
    for object_id, placement in variant.get("placements", {}).items():
        objects[object_id] = replace(objects[object_id], **placement)
    for object_id in variant.get("removed_instances", []):
        del objects[object_id]
    for obj in objects.values():
        if obj.category == "Toilet":
            # Align placements to the back of the bundled tank-lid mesh.
            obj.placement_z_offset = 0.488 * obj.size[2]
            obj.placement_xy_offset = (0.36 * obj.size[0], 0.02 * obj.size[1])
            children = [item for item in objects.values() if item.parent == obj.object_id]
            x, y, z = obj.position
            dx, dy = obj.placement_xy_offset
            for index, item in enumerate(children):
                item.position = (
                    x + dx,
                    y + dy + min(index * item.size[1], obj.size[1] / 3),
                    z + obj.placement_z_offset + item.size[2] / 2,
                )
        fixture = sink_fixture(obj, name, objects)
        if fixture and obj.placement_z_offset is None:
            # Match the fitted fixture's basin floor instead of the top rim.
            rim = obj.position[2] + obj.size[2] / 2
            obj.placement_z_offset = rim * SINK_FLOOR_HEIGHT[fixture] - obj.position[2]
        for reference in (obj.parent, obj.linked_receptacle):
            if reference is not None and reference not in objects:
                raise ValueError(f"{task.floor_plan}: {obj.object_id} references missing object {reference}")
    available = {obj.category for obj in objects.values()}
    for category in (task.object_target, task.parent_target, task.movable_target, task.toggle_target):
        if category and category not in available:
            raise ValueError(f"{task.floor_plan} scene does not contain {category}")
    if task.task_type == "pick_two_obj_and_place":
        if sum(obj.pickupable and obj.category == task.object_target for obj in objects.values()) < 2:
            raise ValueError(f"{task.floor_plan} scene has fewer than two {task.object_target} objects")
    return SceneState(
        objects, tuple(floor.get("eye", layout["eye"])), tuple(floor.get("look", layout["look"])),
        scene_asset=f"{name}.usda", scene_version=layout["version"],
    )


class StubBackend:
    version = None

    def sync(self, state):
        return None

    def close(self):
        pass
