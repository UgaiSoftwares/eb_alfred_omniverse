"""Deterministic state transitions for high-level household skills."""

from copy import deepcopy
from dataclasses import dataclass, field, replace
from math import atan2, cos, dist, hypot, pi, radians, sin

from .actions import CATEGORIES, GLOBAL_ACTIONS
from .reference_navigation import ReferenceNavigation


SLICE_COUNTS = {"Apple": 3, "Bread": 6, "Lettuce": 8, "Tomato": 7, "Potato": 7}


@dataclass
class ObjectState:
    object_id: str
    category: str
    position: tuple[float, float, float]
    size: tuple[float, float, float]
    color: tuple[float, float, float]
    pickupable: bool = False
    receptacle: bool = False
    openable: bool = False
    toggleable: bool = False
    sliceable: bool = False
    parent: str | None = None
    opened: bool = False
    toggled: bool = False
    sliced: bool = False
    processes: set[str] = field(default_factory=set)
    linked_receptacle: str | None = None
    blocked_placement_categories: tuple[str, ...] = ()
    placement_z_offset: float | None = None
    slide_on_open: float = 0.0
    reference_index: int | None = None
    placement_xy_offset: tuple[float, float] = (0.0, 0.0)

    visual_asset: str | None = None
    opened_visual_asset: str | None = None
    visual_color: tuple[float, float, float] | None = None
    visual_texture: str | None = None
    visual_metallic: float = 0.0
    visual_material_names: tuple[str, ...] = ()
    yaw: float = 0.0
    pitch: float = 0.0
    placement_capacity: int | None = None
    placement_inner_size: tuple[float, float] | None = None
    component_of: str | None = None
    approach_yaw: float | None = None
    approach_distance: float | None = None
    placement_surfaces: tuple[float, ...] = ()
    placement_regions: tuple[tuple[float, float, float, float, float], ...] = ()
    placement_requires_clearance: bool = False
    pickup_parent_penalty: bool = False
    pickup_clearance: float | None = None
    pickup_height: float | None = None
    opening_blocked_by_open: tuple[str, ...] = ()
    closing_blocked_while_holding: tuple[str, ...] = ()
    slice_origin: str | None = None
    failed_approach_yaw: float | None = None
    failed_approach_distance: float | None = None
    failed_approach_target: str | None = None
    search_occluded: bool = False
    occluded_from: tuple[str, ...] = ()
    drop_receptacle: str | None = None
    approach_cut_origin: bool = False
    slice_portion_count: int | None = None
    turn_on_reports_failure: bool = False
    placement_feedback_name: str | None = None
    occlusion_parent: str | None = None
    search_hidden: bool = False
    drop_into_open_fridge: bool = True
    blocked_placement_pickup_parents: tuple[str, ...] = ()
    picked_from: str | None = None
    pickup_detaches_on_failure: bool = False
    cut_search_hidden_from: tuple[str, ...] = ()
    cut_search_occludes_slices: bool = False
    cut_search_hidden_tool: str | None = None
    slice_tool: str | None = None
    approach_yaw_on_parent: dict[str, float] = field(default_factory=dict)
    slice_approach_yaw: float | None = None
    reuse_previous_placement: bool = False

    @property
    def render_asset(self):
        return self.opened_visual_asset if self.opened and self.opened_visual_asset else self.visual_asset

    @property
    def proxy_extent(self):
        """Axis-aligned extent of the rotated collision proxy."""
        x, y, z = self.size
        pitch = radians(self.pitch)
        x, z = (abs(cos(pitch)) * x + abs(sin(pitch)) * z,
                abs(sin(pitch)) * x + abs(cos(pitch)) * z)
        yaw = radians(self.yaw)
        return (abs(cos(yaw)) * x + abs(sin(yaw)) * y,
                abs(sin(yaw)) * x + abs(cos(yaw)) * y, z)

    @property
    def score_category(self):
        return f"{self.category}Sliced" if self.sliced else self.category


@dataclass
class SceneState:
    objects: dict[str, ObjectState]
    eye: tuple[float, float, float]
    look: tuple[float, float, float]
    holding: str | None = None
    destination: str | None = None
    put_attempts: dict[str, int] = field(default_factory=dict)
    scene_asset: str = "kitchen.usda"
    scene_version: str = "kitchen-1"
    room_bounds: tuple[float, float, float, float] | None = None
    openings: tuple[dict, ...] = ()
    camera_fov: float = 90.0
    reference_aliases: dict[str, str] | None = None
    unresolved_destination: str | None = None
    supplemental_lights: tuple[tuple[float, float, float, float], ...] = ()
    reference_navigation: ReferenceNavigation | None = None
    cut_origins: dict[str, ObjectState] = field(default_factory=dict)
    view_target: str | None = None
    hidden_cut_origin: str | None = None

    def ancestors(self, obj):
        parent = obj.parent
        while parent is not None:
            container = self.objects[parent]
            yield container
            parent = container.parent

    def visible(self, obj):
        if obj.object_id == self.holding:
            return True
        if self.hidden_cut_origin and obj.slice_origin == self.hidden_cut_origin:
            return False
        if any(parent.openable and not parent.opened for parent in self.ancestors(obj)):
            return False
        if (self.view_target in obj.occluded_from
                and (obj.occlusion_parent is None or obj.parent == obj.occlusion_parent)):
            return False
        dx, dy = obj.position[0] - self.eye[0], obj.position[1] - self.eye[1]
        forward = atan2(self.look[1] - self.eye[1], self.look[0] - self.eye[0])
        bearing = (atan2(dy, dx) - forward + pi) % (2 * pi) - pi
        return hypot(dx, dy) <= 1.5 and abs(bearing) <= pi / 4

    def aliases(self):
        if self.reference_aliases is not None:
            return {name: self.objects[object_id]
                    for name, object_id in self.reference_aliases.items()
                    if name.rsplit("_", 1)[-1].isdigit()}
        groups = {}
        for obj in self.objects.values():
            if obj.receptacle or obj.pickupable:
                groups.setdefault((obj.category, obj.receptacle), []).append(obj)
        aliases = {}
        for group in groups.values():
            for local_index, obj in enumerate(group, 1):
                index = obj.reference_index or local_index
                if index > 1:
                    aliases[f"{obj.category}_{index}".lower()] = obj
        return aliases

    def vocabulary(self):
        aliases = self.aliases()
        receptacles = sorted(name for name, obj in aliases.items() if obj.receptacle)
        pickups = sorted(name for name, obj in aliases.items() if not obj.receptacle)
        display = {name: f"{obj.category}_{name.rsplit('_', 1)[1]}"
                   for name, obj in aliases.items()}
        actions = []
        for name in sorted(receptacles, key=display.get):
            actions.append(f"find a {display[name]}")
            if aliases[name].category in CATEGORIES["alfred_open_obj"]:
                actions.extend((f"open the {display[name]}", f"close the {display[name]}"))
        actions.extend(f"find a {display[name]}" for name in sorted(pickups, key=display.get)
                       if aliases[name].category in CATEGORIES["alfred_pick_obj"])
        return GLOBAL_ACTIONS + tuple(actions)

    def targets(self, name):
        alias = self.aliases().get(name)
        if alias:
            return [alias]
        if name in ("sink", "bathtub"):
            name += "basin"
        return [obj for obj in self.objects.values() if obj.category.lower() == name]

    def move_object(self, obj, position):
        offset = tuple(new - old for new, old in zip(position, obj.position))
        for child in self.objects.values():
            if any(parent is obj for parent in self.ancestors(child)):
                child.position = tuple(value + delta for value, delta in zip(child.position, offset))
        obj.position = position

    @staticmethod
    def upright_in(obj, receptacle):
        return receptacle.category in {"Cup", "Mug"} and obj.category in {
            "ButterKnife", "Knife", "Fork", "Spoon", "Pen", "Pencil"
        }

    def clear_placement(self, obj, receptacle, preferred, region=None):
        """Find the closest available point on the authored support surface."""
        extent = obj.proxy_extent
        center = receptacle.position
        offsets = receptacle.placement_xy_offset
        # A measured offset identifies a limited support area (e.g. a toilet tank).
        support_extent = receptacle.proxy_extent
        if region is not None:
            dx,dy,width,depth,level = region
            center = (center[0]+dx,center[1]+dy,center[2]+level)
            support_extent = (width,depth,support_extent[2])
            offsets = (0,0)
        limits = [(support_extent[i] - extent[i]) / 2 for i in range(2)]
        if any(limit < 0 for limit in limits):
            return preferred
        bounds = [(center[i] - limits[i], center[i] + limits[i]) for i in range(2)]
        for i, offset in enumerate(offsets):
            if offset:
                midpoint = center[i] + offset
                half = support_extent[i] * .12
                bounds[i] = (max(bounds[i][0], midpoint-half), min(bounds[i][1], midpoint+half))
        if any(low > high for low, high in bounds):
            return preferred

        siblings = [(other.position, other.proxy_extent) for other in self.objects.values()
                    if other.parent == receptacle.object_id and other is not obj
                    and abs(other.position[2]-preferred[2]) < (other.proxy_extent[2]+extent[2])/2]
        candidates = []
        for i, (low, high) in enumerate(bounds):
            coordinates = [preferred[i], center[i]+offsets[i], low, high]
            for position, size in siblings:
                margin = (size[i]+extent[i])/2+.002
                coordinates.extend((position[i]-margin,position[i]+margin))
            candidates.append({max(low,min(high,value)) for value in coordinates})
        for x, y in sorted(((x,y) for x in candidates[0] for y in candidates[1]),
                           key=lambda p: (round(hypot(p[0]-preferred[0],p[1]-preferred[1]),6),
                                          (-p[1],p[0]) if region is not None else p)):
            if all(abs(x-position[0]) >= (extent[0]+size[0])/2-.000001 or
                   abs(y-position[1]) >= (extent[1]+size[1])/2-.000001
                   for position,size in siblings):
                return x,y,preferred[2]
        # Keep the established successful response for underspecified geometry.
        return preferred

    def placement_is_free(self, obj, receptacle, position):
        extent=obj.proxy_extent
        return not any(
            other.parent==receptacle.object_id and other is not obj
            and all(abs(position[i]-other.position[i]) <
                    (extent[i]+other.proxy_extent[i])/2-1e-6 for i in range(3))
            for other in self.objects.values()
        )

    def supported_position(self, obj, receptacle, preferred):
        """Choose a measured support region or a clear surface position."""
        if receptacle.placement_regions:
            extent=obj.proxy_extent
            for region in receptacle.placement_regions:
                dx,dy,width,depth,level=region
                if extent[0]>width or extent[1]>depth:
                    continue
                candidate=(preferred[0],preferred[1],
                           receptacle.position[2]+level+extent[2]/2)
                position=self.clear_placement(obj,receptacle,candidate,region)
                if self.placement_is_free(obj,receptacle,position):
                    return position
        position=self.clear_placement(obj,receptacle,preferred)
        if self.placement_is_free(obj,receptacle,position):
            return position
        # Flat objects can be supported by another flat object in a drawer.
        stackable={"Newspaper","Book","CD","CreditCard","Cloth","HandTowel","Towel","Plate"}
        if obj.category in stackable:
            extent=obj.proxy_extent
            for other in self.objects.values():
                if other.parent!=receptacle.object_id or other is obj or other.category not in stackable:
                    continue
                support=other.proxy_extent
                if extent[0]>support[0]+.025 or extent[1]>support[1]+.025:
                    continue
                candidate=(other.position[0],other.position[1],
                           other.position[2]+(support[2]+extent[2])/2)
                if (receptacle.openable and candidate[2]+extent[2]/2>
                        receptacle.position[2]+receptacle.size[2]/2):
                    continue
                if self.placement_is_free(obj,receptacle,candidate):
                    return candidate
        return position

    def release(self, receptacle=None):
        obj = self.objects[self.holding]
        obj.pitch = 0.0
        if receptacle is None:
            viewed = self.objects.get(self.view_target)
            if viewed and viewed.drop_receptacle:
                receptacle = self.objects[viewed.drop_receptacle]
        if receptacle is None:
            x, y, _ = self.look
            height = 0.0
            # A loose object can land on the seat without acquiring a
            # receptacle parent in the reference simulator.
            support = self.objects.get(self.view_target)
            if support and support.parent:
                support = self.objects[support.parent]
            if (support and support.category == "Sofa"
                    and support.placement_z_offset is not None
                    and all(abs(self.look[i] - support.position[i]) <= support.proxy_extent[i]/2
                            for i in range(2))):
                height = support.position[2] + support.placement_z_offset
            position = (x, y, height + obj.size[2] / 2)
        else:
            x, y, z = receptacle.position
            count = sum(other.parent == receptacle.object_id and other.category == obj.category
                        for other in self.objects.values())
            offset = min(count * obj.size[1], receptacle.proxy_extent[1] / 3)
            surface = receptacle.placement_z_offset
            if surface is None:
                surface = 0 if receptacle.openable else receptacle.size[2] / 2
            height = z + surface
            dx, dy = receptacle.placement_xy_offset
            if self.upright_in(obj, receptacle):
                # Stand narrow utensils on the measured interior floor.
                obj.pitch = -90.0
                position = (x + dx, y + dy + offset, height + obj.size[0] / 2)
            else:
                position = (x + dx, y + dy + offset, height + obj.size[2] / 2)
            position = self.supported_position(obj, receptacle, position)
            # An item returned to a measured support can reuse the vacated slot.
            if (receptacle.reuse_previous_placement and obj.picked_from == receptacle.object_id
                    and all(abs(obj.position[i] - receptacle.position[i]) + obj.proxy_extent[i] / 2
                            <= receptacle.proxy_extent[i] / 2 + 1e-6 for i in range(2))
                    and self.placement_is_free(obj, receptacle, obj.position)):
                position = obj.position
            # Select a measured shelf with space above it and no sibling overlap.
            if receptacle.placement_surfaces:
                extent = obj.proxy_extent
                siblings = [other for other in self.objects.values()
                            if other.parent == receptacle.object_id and other is not obj]
                levels = sorted(set(receptacle.placement_surfaces))
                for level in sorted(levels, key=lambda h: abs(h-surface)):
                    ceiling = min((h for h in levels if h>level+1e-6),
                                  default=receptacle.size[2]/2)
                    if extent[2]>ceiling-level+1e-6:
                        continue
                    candidate = self.clear_placement(obj,receptacle,
                        (x+dx,y+dy+offset,z+level+extent[2]/2))
                    if not any(all(abs(candidate[i]-other.position[i]) <
                                   (extent[i]+other.proxy_extent[i])/2-1e-6
                                   for i in range(3)) for other in siblings):
                        position = candidate
                        break
        self.move_object(obj, position)
        obj.parent = receptacle.object_id if receptacle else None
        if self.reference_navigation:
            self.reference_navigation.move_object(obj.object_id, obj.parent)
        self.holding = None

    def find(self, obj):
        self.hidden_cut_origin = None
        self.view_target = obj.object_id
        navigation = self.reference_navigation
        hidden_parent = next((parent for parent in self.ancestors(obj)
                              if parent.openable and not parent.opened), None)
        if hidden_parent:
            # Failed navigation still approaches the enclosing furniture.
            # Keep the view calibrated for the measured multi-fixture bath.
            if obj.failed_approach_target:
                # The last attempted reachable pose can face a different
                # nearby support when the requested object is occluded.
                self.approach(self.objects[obj.failed_approach_target])
            elif hidden_parent.category in {"Fridge", "Microwave"}:
                # A measured failed approach may need more clearance to show
                # the closed door together with nearby furniture.
                self.approach(replace(
                    hidden_parent, approach_distance=(hidden_parent.failed_approach_distance
                                                      or hidden_parent.approach_distance),
                ))
            elif navigation is None:
                self.approach(hidden_parent)
            if navigation:
                navigation.advance(obj.object_id, success=False)
            self.destination = obj.object_id
            return self.hidden_search_message(obj)
        occupied_burner = (obj.category == "StoveBurner" and obj.placement_capacity == 1
                           and any(item.parent == obj.object_id for item in self.objects.values()))
        hidden = (obj.search_hidden
                  and (obj.occlusion_parent is None or obj.parent == obj.occlusion_parent))
        occluded = (hidden or obj.search_occluded or occupied_burner
                    or (navigation is not None and obj.object_id in navigation.occluded))
        if obj.object_id != self.holding:
            approach_target = (self.objects[obj.failed_approach_target]
                               if hidden and obj.failed_approach_target else obj)
            if not self.approach(approach_target):
                occluded = True
            if navigation:
                navigation.advance(obj.object_id, success=not occluded)
        # The source's put action tries the actual basin of a sink or bath.
        basin = self.objects.get(obj.component_of)
        self.destination = (basin.object_id if basin and basin.category in {"SinkBasin", "BathtubBasin"}
                            else obj.object_id)
        if occluded:
            if hidden:
                return self.hidden_search_message(obj)
            return f"Cannot move to a visible view of {obj.category}"
        return ""

    @staticmethod
    def hidden_search_message(obj):
        return (f"{obj.category} may not be visible because it is inside a receptacle "
                "in sight or otherwise occluded. Find or open the receptacle first.")

    def approach(self, obj):
        x, y, z = obj.position
        approach = max(obj.approach_distance or 0.55, obj.size[0] / 2 + 0.25)
        heading = radians(obj.approach_yaw_on_parent.get(obj.parent, obj.approach_yaw) or 0)
        preferred = (x - approach * cos(heading), y - approach * sin(heading), 1.45)
        view = self.reachable_view(obj, preferred, approach, heading)
        if view is None:
            return False
        self.eye = view
        self.look = (x, y, z)
        return True

    def find_alias(self, object_id):
        self.hidden_cut_origin = None
        origin = self.cut_origins.get(object_id)
        if origin is None:
            return self.find(self.objects[object_id])
        hidden_from_view = (self.view_target in origin.cut_search_hidden_from
                            and (origin.cut_search_hidden_tool is None
                                 or origin.slice_tool == origin.cut_search_hidden_tool)
                            and not any(obj.slice_origin == object_id and obj.parent == self.view_target
                                        for obj in self.objects.values()))
        if origin.approach_cut_origin:
            self.approach(origin)
        # The source keeps the original reference ID after slicing. Redirect
        # only when its globally preferred visible piece belongs to that ID.
        candidates = self.targets(origin.category.lower())
        preferred = min(candidates, key=lambda obj: (
            any(p.openable and not p.opened for p in self.ancestors(obj)),
            not self.visible(obj), not obj.sliced, dist(obj.position, self.eye),
        ))
        if preferred.slice_origin == object_id and not hidden_from_view:
            return self.find(preferred)
        # The source reaches a different final viewpoint when the original
        # ID cannot be detected. Use measured approach offsets when available.
        yaw = origin.failed_approach_yaw
        view_target = replace(
            origin, approach_yaw=origin.approach_yaw if yaw is None else yaw,
            approach_distance=origin.failed_approach_distance or origin.approach_distance,
        )
        self.approach(self.objects[origin.failed_approach_target]
                      if origin.failed_approach_target else view_target)
        self.view_target = object_id
        self.destination = object_id
        if hidden_from_view and origin.cut_search_occludes_slices:
            self.hidden_cut_origin = object_id
        if origin.parent:
            return self.hidden_search_message(origin)
        return f"Cannot move to a visible view of {origin.category}"

    def reachable_view(self, obj, preferred, approach, heading):
        """Recover a camera position outside the room or inside an obstacle."""
        if self.room_bounds is None:
            return preferred
        xmin, xmax, ymin, ymax = self.room_bounds

        def valid(point):
            if not (xmin + .04 <= point[0] <= xmax - .04
                    and ymin + .04 <= point[1] <= ymax - .04):
                return False
            return not any(
                other.component_of is None and other.object_id != self.holding
                and all(abs(point[i] - other.position[i]) < other.proxy_extent[i] / 2 + .04
                        for i in range(3))
                for other in self.objects.values()
            )

        if valid(preferred):
            return preferred
        headings = []
        for parent in self.ancestors(obj):
            support = self.objects.get(parent.component_of, parent)
            if support.approach_yaw is not None:
                headings.append(radians(support.approach_yaw))
        headings.extend((heading + pi, heading + pi / 2, heading - pi / 2, heading))
        x, y, _ = obj.position
        for angle in headings:
            for distance in (approach, approach + .2, approach + .4):
                candidate = (x - distance * cos(angle), y - distance * sin(angle), 1.45)
                if valid(candidate):
                    return candidate
        return None

    def slice(self, obj):
        """Keep individually movable portions in the source receptacle."""
        obj.slice_tool = self.objects[self.holding].category if self.holding else None
        self.cut_origins[obj.object_id] = deepcopy(obj)
        # AI2-THOR tracks processing by the original object ID. Each newly
        # created slice must be processed independently.
        obj.processes.clear()
        obj.sliced = True
        obj.slice_origin = obj.object_id
        if obj.slice_approach_yaw is not None:
            obj.approach_yaw = obj.slice_approach_yaw
        x, y, z = obj.position
        portion_count = obj.slice_portion_count or SLICE_COUNTS[obj.category]
        spacing = obj.size[1] / portion_count
        obj.size = (obj.size[0], spacing, obj.size[2])
        for index in range(1, portion_count):
            object_id = f"{obj.object_id}_slice_{index}"
            lateral = ((index + 1) // 2) * spacing * (-1 if index % 2 else 1)
            self.objects[object_id] = replace(
                obj, object_id=object_id, position=(x, y + lateral, z),
                processes=set(obj.processes),
            )

    def process(self, receptacle_id, operation):
        for obj in self.objects.values():
            if obj.parent == receptacle_id:
                obj.processes.add(operation)

    def apply(self, verb, name):
        """Return a new state and a failure message, empty on success."""
        state = deepcopy(self)
        if verb not in {"open", "put"}:
            state.destination = None
            state.unresolved_destination = None
        if verb in {"put", "drop"}:
            return state, state.place(verb)

        reference_id = (state.reference_aliases or {}).get(name)
        if verb == "find" and state.reference_navigation:
            reference_id = state.reference_navigation.select_fixture(name) or reference_id
        if reference_id and verb == "find":
            return state, state.find_alias(reference_id)
        if reference_id and verb in {"open", "close"}:
            candidates = [state.objects[reference_id]]
        else:
            candidates = state.targets(name)
            # A room with separately linked taps can expose either basin.
            # Resolve the generic tap from the current view and distance.
            if name == "faucet" and verb in {"find", "turn on", "turn off"}:
                if sum(obj.linked_receptacle is not None for obj in candidates) > 1:
                    candidates.sort(key=lambda obj: (not state.visible(obj), dist(obj.position, state.eye)))
        capabilities = {
            "pick up": "pickupable",
            "open": "openable",
            "close": "openable",
            "turn on": "toggleable",
            "turn off": "toggleable",
            "slice": "sliceable",
        }
        if verb in capabilities:
            candidates = [obj for obj in candidates if getattr(obj, capabilities[verb])]
            if verb == "pick up":
                candidates.sort(key=lambda obj: (
                    any((parent.openable and not parent.opened) or parent.pickup_parent_penalty
                        for parent in state.ancestors(obj)),
                    not state.visible(obj), not obj.sliced, dist(obj.position, state.eye),
                ))
            elif verb == "slice":
                candidates.sort(key=lambda obj: (
                    any(p.openable and not p.opened for p in state.ancestors(obj)),
                    dist(obj.position, state.eye),
                ))
            else:
                candidates.sort(key=lambda obj: (not state.visible(obj), not obj.sliced))
        if not candidates:
            if verb == "find":
                category, separator, index = name.partition("_")
                display = next((item for item in CATEGORIES["alfred_objs"]
                                if item.lower() == category), category)
                if not separator and display != "CD":
                    display = display.capitalize()
                state.unresolved_destination = display + separator + index
                return state, (f"Cannot find {state.unresolved_destination}. This object may "
                               "not exist in this scene. Try to explore other instances instead.")
            if verb in {"open", "close"}:
                category, separator, index = name.partition("_")
                display = next((item for item in CATEGORIES["alfred_objs"] if item.lower() == category),
                               category.capitalize()) + separator + index
                if not state.targets(name):
                    if verb == "open":
                        return state, f"Cannot find {display} to open. Find the object before opening it"
                    return state, f"Cannot find {display} to close"
            return state, f"Cannot find {name}. This object may not exist in this scene."
        obj = candidates[0]
        if verb == "find":
            return state, state.find(obj)
        if not state.visible(obj):
            if verb == "slice":
                return state, "Slice action failed"
            if verb == "close" and obj.opened:
                return state, "Close action failed"
            parent = state.objects.get(obj.parent)
            # An opened drawer can lose contact with a loose utensil during
            # an unsuccessful pickup without adding it to the inventory.
            if (verb == "pick up" and obj.pickup_detaches_on_failure
                    and parent and parent.openable and parent.opened):
                obj.parent = None
                return state, "Robot is not holding any object"
            for parent in state.ancestors(obj):
                if parent.openable and not parent.opened:
                    name = state.parent_feedback_name(parent)
                    return state, f"{obj.category} is not visible because it is in {name}. Go there to pick the object instead."
            if verb == "pick up" and obj.parent:
                parent_category = state.parent_feedback_name(state.objects[obj.parent])
                return state, (f"{obj.category.capitalize()} is not visible because it is in {parent_category}. "
                               "Go there to pick the object instead.")
            if verb == "pick up":
                return state, "Robot is not holding any object"
            return state, f"Cannot find {obj.category} to {verb}. Find the object first."
        if verb == "pick up":
            if state.holding:
                return state, f"Robot is currently holding {state.objects[state.holding].score_category}"
            parent = state.objects.get(obj.parent)
            if (parent and parent.pickup_clearance is not None
                    and (obj.pickup_height or obj.proxy_extent[2]) > parent.pickup_clearance):
                return state, "Robot is not holding any object"
            obj.picked_from = obj.parent
            obj.parent = None
            obj.pitch = 0.0
            state.holding = obj.object_id
        elif verb in {"open", "close"}:
            opening = verb == "open"
            if obj.opened == opening:
                condition = "open" if opening else "closed"
                return state, f"{verb.capitalize()} action failed. The {obj.category} is already {condition}"
            if obj.category == "Microwave" and obj.toggled:
                return state, f"Cannot {verb} {obj.category} in its current state."
            held = state.objects.get(state.holding)
            if opening and any(state.objects[key].opened for key in obj.opening_blocked_by_open):
                return state, "Open action failed."
            if (not opening and held and held.score_category in obj.closing_blocked_while_holding
                    and state.view_target != obj.object_id):
                return state, "Close action failed"
            obj.opened = opening
            if obj.slide_on_open:
                x, y, z = obj.position
                offset = -obj.slide_on_open if opening else obj.slide_on_open
                heading = radians(obj.approach_yaw or 0)
                state.move_object(obj, (x + offset*cos(heading), y + offset*sin(heading), z))
            if obj.category == "Fridge" and not opening:
                state.process(obj.object_id, "cooled")
        elif verb in {"turn on", "turn off"}:
            turning_on = verb == "turn on"
            if obj.toggled == turning_on:
                return state, "Turn on action failed" if turning_on else "Turn off action failed"
            if obj.category == "Microwave" and obj.opened:
                return state, f"Cannot {verb} {obj.category} in its current state."
            obj.toggled = turning_on
            if turning_on and obj.category == "Microwave":
                state.process(obj.object_id, "heated")
            if turning_on and obj.linked_receptacle:
                state.process(obj.linked_receptacle, "cleaned")
            if turning_on and obj.turn_on_reports_failure:
                return state, "Turn on action failed"
        elif verb == "slice":
            if obj.sliced or obj.category not in SLICE_COUNTS or obj.object_id == state.holding:
                return state, "Slice action failed"
            state.slice(obj)
        return state, ""

    def parent_feedback_name(self, parent):
        category = parent.category
        alias = next((key for key, value in (self.reference_aliases or {}).items()
                      if value == parent.object_id and key.startswith(category.lower() + "_")), None)
        if alias:
            return category + "_" + alias.rsplit("_", 1)[-1]
        return category.removesuffix("Basin")

    def place(self, verb):
        if self.holding is None:
            return "Robot is not holding any object"
        target = self.objects.get(self.destination) if verb == "put" else None
        if target is None:
            if verb == "put" and self.unresolved_destination:
                name = self.unresolved_destination
                self.put_attempts[name] = self.put_attempts.get(name, 0) + 1
                return self.reject_placement(name, name)
            # A dropped object can land on a shelf when facing an open fridge.
            # This does not use the explicit PutObject placement constraints.
            fridge = next((obj for obj in self.objects.values()
                           if obj.category == "Fridge" and obj.opened and obj.drop_into_open_fridge
                           and self.look == tuple(obj.position)
                           and self.visible(obj)), None)
            self.release(fridge)
            return ""
        self.put_attempts[target.object_id] = self.put_attempts.get(target.object_id, 0) + 1
        held = self.objects[self.holding]
        footprint = held.size[1:] if self.upright_in(held, target) else held.size[:2]
        fits = (target.placement_inner_size is None or all(
            width <= available for width, available in
            zip(sorted(footprint), sorted(target.placement_inner_size))
        ))
        if (target.receptacle and target.object_id != self.holding and fits
                and (target.category != "TowelHolder" or held.category == "Cloth")
                and held.score_category not in target.blocked_placement_categories
                and held.picked_from not in target.blocked_placement_pickup_parents
                and (target.placement_capacity is None or sum(
                    item.parent == target.object_id for item in self.objects.values()
                ) < target.placement_capacity)
                and self.visible(target) and (not target.openable or target.opened)
                and all(parent.object_id != self.holding for parent in self.ancestors(target))):
            if not target.placement_requires_clearance:
                self.release(target)
                return ""
            trial = deepcopy(self)
            trial.release(trial.objects[target.object_id])
            placed = trial.objects[held.object_id]
            within_surface = all(
                abs(placed.position[i] - target.position[i]) + placed.proxy_extent[i] / 2
                <= target.proxy_extent[i] / 2 + 1e-6 for i in range(2)
            )
            if (within_surface and
                    trial.placement_is_free(placed, trial.objects[target.object_id], placed.position)):
                self.release(target)
                return ""
        return self.reject_placement(target.object_id, target.placement_feedback_name or target.category)

    def reject_placement(self, key, name):
        message = (f"Putting the object on {name} failed. First check whether the "
                   "receptacle is open or not. Also try other instances of the receptacle")
        if self.put_attempts[key] >= 3:
            self.release()
            return f"{message}. The robot dropped the object instead."
        return message
