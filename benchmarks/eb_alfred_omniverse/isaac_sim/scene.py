"""Authored scene metadata shared by the logical and rendering backends."""

from dataclasses import replace
import json
from pathlib import Path

from ..tasks.state import ObjectState, SceneState
from ..tasks.reference_navigation import ReferenceNavigation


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
        item.category in {"CounterTop", "Cabinet", "Dresser", "DrawerUnit"}
        and abs(item.position[0] - x) <= item.size[0] / 2
        and abs(item.position[1] - y) <= item.size[1] / 2
        and abs(item.position[2] + item.size[2] / 2 - rim) <= 0.13
        for item in objects.values()
    )
    return None if supported else room


REFERENCE_ADDITIONS_PATH = SCENE_DIRECTORY / "reference_additions.json"
REFERENCE_ADDITIONS = (json.loads(REFERENCE_ADDITIONS_PATH.read_text())
                       if REFERENCE_ADDITIONS_PATH.is_file() else {})


ROOM_BOUNDS_PATH = SCENE_DIRECTORY / "reference_room_bounds.json"
ROOM_BOUNDS = (json.loads(ROOM_BOUNDS_PATH.read_text()) if ROOM_BOUNDS_PATH.is_file() else {})


REFINEMENTS_PATH = SCENE_DIRECTORY / "reference_refinements.json"
REFERENCE_REFINEMENTS = (json.loads(REFINEMENTS_PATH.read_text()) if REFINEMENTS_PATH.is_file() else {})


COMPLETION_PATH = SCENE_DIRECTORY / "reference_completion.json"
REFERENCE_COMPLETION = json.loads(COMPLETION_PATH.read_text()) if COMPLETION_PATH.is_file() else {}

FINISHED_PATH = SCENE_DIRECTORY / "reference_finished.json"
REFERENCE_FINISHED = json.loads(FINISHED_PATH.read_text()) if FINISHED_PATH.is_file() else {}

ENTRANCE_REFINEMENT_PATH = SCENE_DIRECTORY / "reference_entrance_refinement.json"
REFERENCE_ENTRANCE_REFINEMENT = (json.loads(ENTRANCE_REFINEMENT_PATH.read_text())
                                 if ENTRANCE_REFINEMENT_PATH.is_file() else {})

STORAGE_REFINEMENT_PATH = SCENE_DIRECTORY / "reference_storage_refinement.json"
REFERENCE_STORAGE_REFINEMENT = (json.loads(STORAGE_REFINEMENT_PATH.read_text())
                                if STORAGE_REFINEMENT_PATH.is_file() else {})

ENTRANCE_ALIGNMENT_PATH = SCENE_DIRECTORY / "reference_entrance_alignment.json"
REFERENCE_ENTRANCE_ALIGNMENT = (json.loads(ENTRANCE_ALIGNMENT_PATH.read_text())
                                if ENTRANCE_ALIGNMENT_PATH.is_file() else {})

REFERENCE_ALIASES = json.loads((SCENE_DIRECTORY / "reference_aliases.json").read_text())
REFERENCE_INTERACTION_REFINEMENTS = json.loads(
    (SCENE_DIRECTORY / "reference_interaction_refinements.json").read_text())


def load_scene(task, *, include_reference_additions=True, include_reference_refinements=True,
               include_reference_completion=True, include_reference_finished=True,
               include_reference_entrance_refinement=True, include_reference_storage_refinement=True,
               include_reference_entrance_alignment=True):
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
    if include_reference_additions:
        for entry in REFERENCE_ADDITIONS.get(task.trajectory_id, []):
            objects[entry["object_id"]] = ObjectState(**entry)
    refinement = (REFERENCE_REFINEMENTS.get(task.trajectory_id, {})
                  if include_reference_additions and include_reference_refinements else {})
    for entry in refinement.get("additions", []):
        objects[entry["object_id"]] = ObjectState(**entry)
    for object_id, placement in refinement.get("updates", {}).items():
        objects[object_id] = replace(objects[object_id], **placement)
    completion = (REFERENCE_COMPLETION.get(task.trajectory_id,{}) if include_reference_additions
                  and include_reference_refinements and include_reference_completion else {})
    for entry in completion.get("additions", []):
        objects[entry["object_id"]] = ObjectState(**entry)
    for object_id,placement in completion.get("updates",{}).items():
        objects[object_id] = replace(objects[object_id], **placement)
    for obj in objects.values():
        if obj.category == "Toilet":
            # Align placements to the back of the bundled tank-lid mesh.
            obj.placement_z_offset = 0.488 * obj.size[2]
            obj.placement_xy_offset = (0.36 * obj.size[0], 0.02 * obj.size[1])
            if include_reference_completion:
                sx,sy,sz = obj.size
                obj.placement_regions = ((.36*sx,0,.28*sx,.90*sy,.488*sz),
                                         (-.20*sx,0,.46*sx,.65*sy,.059*sz))
            children = [item for item in objects.values() if item.parent == obj.object_id]
            x, y, z = obj.position
            dx, dy = obj.placement_xy_offset
            for index, item in enumerate(children):
                item.position = (
                    x + dx,
                    y + dy + min(index * item.size[1], obj.size[1] / 3),
                    z + obj.placement_z_offset + item.size[2] / 2,
                )
        if obj.category in {"Cup", "Mug"}:
            if obj.placement_z_offset is None:
                obj.placement_z_offset = -0.48 * obj.size[2]
            if obj.placement_inner_size is None:
                diameter = min(obj.size[:2]) * .7
                obj.placement_inner_size = (diameter, diameter)
        if obj.category == "Fridge":
            obj.placement_surfaces = tuple(obj.size[2]*fraction for fraction in
                                           (.0485,-.0828,.1528,-.1595,.2571,-.264))
            if obj.placement_z_offset is None:
                obj.placement_z_offset = obj.placement_surfaces[0]
        elif obj.category == "Microwave" and obj.placement_z_offset is None:
            obj.placement_z_offset = -.2853*obj.size[2]
        elif obj.category == "Cabinet" and obj.openable and (obj.placement_z_offset or 0)>-.4*obj.size[2]:
            obj.placement_surfaces = (0.0,-.433*obj.size[2])
        fixture = sink_fixture(obj, name, objects)
        if fixture and obj.placement_z_offset is None:
            # Match the fitted fixture's basin floor instead of the top rim.
            rim = obj.position[2] + obj.size[2] / 2
            obj.placement_z_offset = rim * SINK_FLOOR_HEIGHT[fixture] - obj.position[2]
        for reference in (obj.parent, obj.linked_receptacle, obj.component_of):
            if reference is not None and reference not in objects:
                raise ValueError(f"{task.floor_plan}: {obj.object_id} references missing object {reference}")
    state = SceneState(
        objects, tuple(completion.get("eye", refinement.get("eye", floor.get("eye", layout["eye"])))),
        tuple(completion.get("look", refinement.get("look", floor.get("look", layout["look"])))),
        scene_asset=f"{name}.usda", scene_version=layout["version"],
        room_bounds=tuple(ROOM_BOUNDS[task.floor_plan]) if task.floor_plan in ROOM_BOUNDS else None,
        openings=tuple(completion.get("openings", refinement.get("openings", []))), camera_fov=refinement.get("fov", 90.0),
    )
    if include_reference_completion:
        for parent in tuple(objects.values()):
            children=[obj for obj in objects.values() if obj.parent==parent.object_id]
            if parent.category=="Toilet":
                # Pack the tank and the measured closed seat lid separately.
                for child in children:
                    child.parent=None
                for child in children:
                    position=state.supported_position(child,parent,child.position)
                    state.move_object(child,position)
                    child.parent=parent.object_id
            elif parent.category in {"Dresser","TVStand"}:
                for child in children:
                    if child.category=="Television":
                        x,y,z=child.position
                        back=parent.position[0]+(parent.size[0]-child.size[0])/2-.01
                        state.move_object(child,(max(x,back),y,z))
            if parent.category in {"CounterTop","Dresser","SideTable","Shelf","Drawer"}:
                for child in children:
                    if (child.pickupable and child.object_id.startswith(("reference_","refined_","complete_"))
                            and not state.placement_is_free(child,parent,child.position)):
                        position=state.supported_position(child,parent,child.position)
                        state.move_object(child,position)
    finished = (REFERENCE_FINISHED.get(task.trajectory_id, {}) if include_reference_additions
                and include_reference_refinements and include_reference_completion
                and include_reference_finished else {})
    for entry in finished.get("additions", []):
        state.objects[entry["object_id"]] = ObjectState(**entry)
    for object_id, placement in finished.get("updates", {}).items():
        state.objects[object_id] = replace(state.objects[object_id], **placement)
    if finished:
        state.room_bounds = tuple(finished["room_bounds"])
        state.openings = tuple(finished["openings"])
        entrance_refinement = (REFERENCE_ENTRANCE_REFINEMENT.get(task.trajectory_id, {})
                               if include_reference_entrance_refinement else {})
        for object_id, placement in entrance_refinement.get("updates", {}).items():
            state.objects[object_id] = replace(state.objects[object_id], **placement)
        if entrance_refinement:
            state.openings = tuple(entrance_refinement["openings"])
            state.room_bounds = tuple(entrance_refinement.get("room_bounds", state.room_bounds))
        storage_refinement = (REFERENCE_STORAGE_REFINEMENT.get(task.trajectory_id, {})
                              if include_reference_entrance_refinement and include_reference_storage_refinement else {})
        for entry in storage_refinement.get("additions", []):
            state.objects[entry["object_id"]] = ObjectState(**entry)
        for object_id, placement in storage_refinement.get("updates", {}).items():
            state.objects[object_id] = replace(state.objects[object_id], **placement)
        if storage_refinement:
            state.openings = tuple(storage_refinement["openings"])
            state.room_bounds = tuple(storage_refinement["room_bounds"])
        entrance_alignment = (REFERENCE_ENTRANCE_ALIGNMENT.get(task.trajectory_id, {})
                              if include_reference_entrance_refinement and include_reference_storage_refinement
                              and include_reference_entrance_alignment else {})
        for object_id, placement in entrance_alignment.get("updates", {}).items():
            state.objects[object_id] = replace(state.objects[object_id], **placement)
        if entrance_alignment:
            state.openings = tuple(entrance_alignment["openings"])
            state.room_bounds = tuple(entrance_alignment.get("room_bounds", state.room_bounds))
        for obj in state.objects.values():
            for reference in (obj.parent, obj.linked_receptacle, obj.component_of):
                if reference is not None and reference not in state.objects:
                    raise ValueError(f"{task.floor_plan}: {obj.object_id} references missing object {reference}")
    if include_reference_entrance_alignment and include_reference_storage_refinement and finished:
        interaction = REFERENCE_INTERACTION_REFINEMENTS.get(task.trajectory_id, {})
        for object_id, updates in interaction.get("objects", {}).items():
            state.objects[object_id] = replace(state.objects[object_id], **updates)
        for object_id in interaction.get("removed_instances", []):
            del state.objects[object_id]
        for obj in state.objects.values():
            for reference in (obj.parent, obj.linked_receptacle, obj.component_of,
                              obj.failed_approach_target, obj.drop_receptacle,
                              obj.occlusion_parent, *obj.cut_search_hidden_from,
                              *obj.approach_yaw_on_parent,
                              *obj.blocked_placement_pickup_parents, *obj.occluded_from,
                              *obj.opening_blocked_by_open):
                if reference is not None and reference not in state.objects:
                    raise ValueError(f"{task.floor_plan}: {obj.object_id} references missing object {reference}")
        state.supplemental_lights = tuple(tuple(light) for light in interaction.get("supplemental_lights", []))
        state.reference_aliases = REFERENCE_ALIASES.get(task.trajectory_id)
        if interaction.get("initial_view"):
            state.eye = tuple(interaction["initial_view"]["eye"])
            state.look = tuple(interaction["initial_view"]["look"])
        if interaction.get("navigation"):
            state.reference_navigation = ReferenceNavigation.from_metadata(interaction["navigation"])
    available = {obj.category for obj in state.objects.values()}
    for category in (task.object_target, task.parent_target, task.movable_target, task.toggle_target):
        if category and category not in available:
            raise ValueError(f"{task.floor_plan} scene does not contain {category}")
    if task.task_type == "pick_two_obj_and_place":
        if sum(obj.pickupable and obj.category == task.object_target for obj in state.objects.values()) < 2:
            raise ValueError(f"{task.floor_plan} scene has fewer than two {task.object_target} objects")
    return state


class StubBackend:
    version = None

    def sync(self, state):
        return None

    def close(self):
        pass
