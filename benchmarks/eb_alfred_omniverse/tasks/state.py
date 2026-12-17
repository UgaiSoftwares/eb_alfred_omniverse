"""Deterministic state transitions for high-level household skills."""

from copy import deepcopy
from dataclasses import dataclass, field, replace
from math import atan2, dist, hypot, pi

from .actions import CATEGORIES, GLOBAL_ACTIONS


SLICE_COUNTS = {"Apple": 3, "Bread": 6, "Lettuce": 7, "Tomato": 7, "Potato": 7}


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

    def ancestors(self, obj):
        parent = obj.parent
        while parent is not None:
            container = self.objects[parent]
            yield container
            parent = container.parent

    def visible(self, obj):
        if obj.object_id == self.holding:
            return True
        if any(parent.openable and not parent.opened for parent in self.ancestors(obj)):
            return False
        dx, dy = obj.position[0] - self.eye[0], obj.position[1] - self.eye[1]
        forward = atan2(self.look[1] - self.eye[1], self.look[0] - self.eye[0])
        bearing = (atan2(dy, dx) - forward + pi) % (2 * pi) - pi
        return hypot(dx, dy) <= 1.5 and abs(bearing) <= pi / 4

    def aliases(self):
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
        return GLOBAL_ACTIONS + (
            *(f"find a {display[name]}" for name in receptacles),
            *(f"{verb} the {display[name]}" for name in receptacles
              if aliases[name].category in CATEGORIES["alfred_open_obj"]
              for verb in ("open", "close")),
            *(f"find a {display[name]}" for name in pickups
              if aliases[name].category in CATEGORIES["alfred_pick_obj"]),
        )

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

    def release(self, receptacle=None):
        obj = self.objects[self.holding]
        if receptacle is None:
            x, y, _ = self.look
            position = (x, y, obj.size[2] / 2)
        else:
            x, y, z = receptacle.position
            count = sum(other.parent == receptacle.object_id for other in self.objects.values())
            offset = min(count * obj.size[1], receptacle.size[1] / 3)
            surface = receptacle.placement_z_offset
            if surface is None:
                surface = 0 if receptacle.openable else receptacle.size[2] / 2
            height = z + surface
            dx, dy = receptacle.placement_xy_offset
            position = (x + dx, y + dy + offset, height + obj.size[2] / 2)
        self.move_object(obj, position)
        obj.parent = receptacle.object_id if receptacle else None
        self.holding = None

    def find(self, obj):
        for parent in self.ancestors(obj):
            if parent.openable and not parent.opened:
                return f"{obj.category} is not visible because it is in {parent.category}. Go there to pick the object instead."
        if obj.object_id != self.holding:
            x, y, z = obj.position
            approach = max(0.55, obj.size[0] / 2 + 0.25)
            self.eye = (x - approach, y, 1.45)
            self.look = (x, y, z)
        self.destination = obj.object_id
        return ""

    def slice(self, obj):
        """Keep individually movable portions in the source receptacle."""
        obj.sliced = True
        x, y, z = obj.position
        portion_count = SLICE_COUNTS[obj.category]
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
        if verb in {"put", "drop"}:
            return state, state.place(verb)

        candidates = state.targets(name)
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
                    not state.visible(obj), not obj.sliced, dist(obj.position, state.eye),
                ))
            else:
                candidates.sort(key=lambda obj: (not state.visible(obj), not obj.sliced))
        if not candidates:
            return state, f"Cannot find {name}. This object may not exist in this scene."
        obj = candidates[0]
        if verb == "find":
            return state, state.find(obj)
        if not state.visible(obj):
            for parent in state.ancestors(obj):
                if parent.openable and not parent.opened:
                    return state, f"{obj.category} is not visible because it is in {parent.category}. Go there to pick the object instead."
            return state, f"Cannot find {obj.category} to {verb}. Find the object first."
        if verb == "pick up":
            if state.holding:
                return state, f"Robot is currently holding {state.objects[state.holding].score_category}"
            obj.parent = None
            state.holding = obj.object_id
        elif verb in {"open", "close"}:
            opening = verb == "open"
            if obj.opened == opening or (obj.category == "Microwave" and obj.toggled):
                return state, f"Cannot {verb} {obj.category} in its current state."
            obj.opened = opening
            if obj.slide_on_open:
                x, y, z = obj.position
                offset = -obj.slide_on_open if opening else obj.slide_on_open
                state.move_object(obj, (x + offset, y, z))
            if obj.category == "Fridge" and not opening:
                state.process(obj.object_id, "cooled")
        elif verb in {"turn on", "turn off"}:
            turning_on = verb == "turn on"
            if obj.toggled == turning_on or (obj.category == "Microwave" and obj.opened):
                return state, f"Cannot {verb} {obj.category} in its current state."
            obj.toggled = turning_on
            if turning_on and obj.category == "Microwave":
                state.process(obj.object_id, "heated")
            if turning_on and obj.linked_receptacle:
                state.process(obj.linked_receptacle, "cleaned")
        elif verb == "slice":
            if obj.sliced or obj.category not in SLICE_COUNTS or obj.object_id == state.holding:
                return state, "Slice action failed"
            state.slice(obj)
        return state, ""

    def place(self, verb):
        if self.holding is None:
            return "Robot is not holding any object"
        target = self.objects.get(self.destination) if verb == "put" else None
        if target is None:
            self.release()
            return ""
        self.put_attempts[target.object_id] = self.put_attempts.get(target.object_id, 0) + 1
        held = self.objects[self.holding]
        if (target.receptacle and target.object_id != self.holding
                and held.score_category not in target.blocked_placement_categories
                and self.visible(target) and (not target.openable or target.opened)
                and all(parent.object_id != self.holding for parent in self.ancestors(target))):
            self.release(target)
            return ""
        message = (f"Putting the object on {target.category} failed. First check whether the "
                   "receptacle is open or not. Also try other instances of the receptacle")
        if self.put_attempts[target.object_id] >= 3:
            self.release()
            return f"{message}. The robot dropped the object instead."
        return message
