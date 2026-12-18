"""Reference navigation geometry for fixtures with distinct visibility targets."""

from dataclasses import dataclass
from math import atan2, cos, dist, hypot, radians, sin, tan


@dataclass
class ReferenceNavigation:
    positions: dict[str, tuple[float, float, float]]
    reachable: tuple[tuple[float, float, float], ...]
    agent: tuple[float, float, float]
    direction: tuple[float, float, float]
    fixture_candidates: dict[str, tuple[str, ...]]
    occluded: frozenset[str]

    @classmethod
    def from_metadata(cls, data):
        yaw = radians(data["initial_yaw"])
        horizon = radians(data["initial_horizon"])
        return cls(
            {key: tuple(value) for key, value in data["positions"].items()},
            tuple(tuple(point) for point in data["reachable"]),
            tuple(data["initial_position"]),
            (sin(yaw) * cos(horizon), -sin(horizon), cos(yaw) * cos(horizon)),
            {key: tuple(value) for key, value in data["fixture_candidates"].items()},
            frozenset(data["occluded"]),
        )

    def visible(self, object_id):
        if object_id in self.occluded:
            return False
        target = self.positions[object_id]
        if dist(self.agent, target) > 1.5:
            return False
        eye = (self.agent[0], self.agent[1] + 0.675, self.agent[2])
        delta = tuple(point - origin for point, origin in zip(target, eye))
        yaw = atan2(self.direction[0], self.direction[2])
        right = (cos(yaw), 0.0, -sin(yaw))
        up = (-sin(yaw) * self.direction[1],
              hypot(self.direction[0], self.direction[2]),
              -cos(yaw) * self.direction[1])
        forward = sum(value * axis for value, axis in zip(delta, self.direction))
        limit = forward * tan(radians(30))
        return (forward > 0 and abs(sum(value * axis for value, axis in zip(delta, right))) <= limit
                and abs(sum(value * axis for value, axis in zip(delta, up))) <= limit)

    def select_fixture(self, name):
        candidates = self.fixture_candidates.get(name)
        if not candidates:
            return None
        return min(candidates, key=lambda key: (
            not self.visible(key), dist(self.agent, self.positions[key]),
        ))

    def advance(self, object_id, success):
        """Track the reference body's nearest or last attempted reachable pose."""
        target = self.positions.get(object_id)
        if target is None or not self.reachable:
            return
        candidates = sorted(self.reachable, key=lambda point: dist(point, target))
        self.agent = candidates[0 if success else min(19, len(candidates) - 1)]
        dx = target[0] - self.agent[0]
        dz = target[2] - self.agent[2]
        height = self.agent[1] + 0.675 - target[1]
        horizon = 0.9 * atan2(height, hypot(dx, dz))
        if not success:
            horizon += radians(30)
        horizon = max(radians(-30), min(radians(60), horizon))
        yaw = atan2(dx, dz)
        self.direction = (sin(yaw) * cos(horizon), -sin(horizon), cos(yaw) * cos(horizon))

    def move_object(self, object_id, receptacle_id):
        if object_id in self.positions and receptacle_id in self.positions:
            self.positions[object_id] = self.positions[receptacle_id]
