"""Fixed-base Franka manipulation track, separate from EB-ALFRED compatibility."""

from dataclasses import dataclass
from time import perf_counter


@dataclass(frozen=True)
class Case:
    start_xy: tuple[float, float]
    goal_xy: tuple[float, float]
    expected_failure: str | None = None


CASES = {
    "soap_to_counter": Case((0.42, -0.2), (0.43, 0.2)),
    "soap_to_counter_reverse": Case((0.44, 0.19), (0.44, -0.21)),
    "obstructed_counter": Case((0.42, -0.2), (0.59, 0.0), "blocked_destination"),
}

PLAN = ("find a SoapBar", "pick up the SoapBar", "find a CounterTop", "put down the object in hand")
PART_SIZE = (0.052, 0.052, 0.052)
OBSTACLE_CENTER = (0.59, 0.0, 0.055)
OBSTACLE_SIZE = (0.10, 0.13, 0.11)
TARGET_SIZE = 0.18


def blocked_destination(goal_xy, center=OBSTACLE_CENTER, size=OBSTACLE_SIZE):
    # Include an extra finger-width clearance when lowering into the workstation.
    return all(abs(goal_xy[i] - center[i]) < (size[i] + PART_SIZE[i]) / 2 + 0.02 for i in range(2))


def contact_body(collider_path):
    parts = collider_path.split("/")
    depth = 4 if collider_path.startswith("/World/Franka/") else 3
    return "/".join(parts[:depth])


class FrankaWorkcell:
    """Execute high-level actions using drives, grasp contact and rigid-body settling."""

    def __init__(self, robot_usd, *, render=False):
        import numpy as np
        from isaacsim.core.api import World
        from isaacsim.core.api.materials import PhysicsMaterial
        from isaacsim.core.api.objects import DynamicCuboid, FixedCuboid, VisualCuboid
        from isaacsim.core.utils.stage import get_current_stage
        from isaacsim.core.utils.viewports import set_camera_view
        from isaacsim.robot.manipulators.examples.franka import Franka
        from isaacsim.robot.manipulators.controllers import PickPlaceController
        from isaacsim.robot.manipulators.examples.franka.controllers.rmpflow_controller import RMPFlowController
        from omni.physx import get_physx_simulation_interface
        from pxr import PhysicsSchemaTools, PhysxSchema, Usd, UsdLux, UsdPhysics, UsdShade

        self.np = np
        self.render = render
        self.world = World(stage_units_in_meters=1.0, physics_dt=1.0 / 60.0, rendering_dt=1.0 / 60.0)
        stage = get_current_stage()
        material = PhysicsMaterial("/World/GraspMaterial", static_friction=2.0, dynamic_friction=1.5)
        self.world.scene.add(FixedCuboid(
            "/World/Bench", "bench", position=np.array([0.34, 0., -0.031]),
            scale=np.array([1.24, 1.05, 0.06]), size=1.0, color=np.array([0.42, 0.45, 0.50]),
            physics_material=material,
        ))
        self.obstacle = self.world.scene.add(FixedCuboid(
            "/World/Obstacle", "obstacle", position=np.array(OBSTACLE_CENTER),
            scale=np.array(OBSTACLE_SIZE), size=1.0, color=np.array([0.58, 0.24, 0.10]),
        ))
        self.part = self.world.scene.add(DynamicCuboid(
            "/World/SoapBar", "soap_bar", position=np.array([*CASES["soap_to_counter"].start_xy, PART_SIZE[2] / 2]),
            scale=np.array(PART_SIZE), size=1.0, mass=0.04,
            color=np.array([0.27, 0.72, 0.53]), physics_material=material,
        ))
        self.goal_marker = self.world.scene.add(VisualCuboid(
            "/World/Target", "target", position=np.array([0.43, 0.2, 0.0]),
            scale=np.array([TARGET_SIZE, TARGET_SIZE, 0.001]), size=1.0, color=np.array([0.16, 0.39, 0.61]),
        ))
        self.robot = self.world.scene.add(Franka("/World/Franka", usd_path=robot_usd))
        self.robot.gripper.set_default_state(self.robot.gripper.joint_opened_positions)
        for prim in stage.GetPrimAtPath("/World/Franka").GetChildren():
            if prim.HasAPI(UsdPhysics.RigidBodyAPI) and prim.GetName() != "panda_link0":
                PhysxSchema.PhysxContactReportAPI.Apply(prim).CreateThresholdAttr().Set(0.0)
            if prim.GetName() in {"panda_leftfinger", "panda_rightfinger"}:
                for collider in Usd.PrimRange(prim):
                    if collider.HasAPI(UsdPhysics.CollisionAPI) and not collider.IsInstanceProxy():
                        UsdShade.MaterialBindingAPI.Apply(collider).Bind(
                            UsdShade.Material(stage.GetPrimAtPath("/World/GraspMaterial")),
                            materialPurpose="physics",
                        )
        PhysxSchema.PhysxContactReportAPI.Apply(stage.GetPrimAtPath("/World/SoapBar")).CreateThresholdAttr().Set(0.0)
        self.contact_pairs = set()
        self.gripper_contacts = set()

        def contacts(headers, data):
            for header in headers:
                start = header.contact_data_offset
                end = start + header.num_contact_data
                if not any(
                    data[i].separation <= 0.002
                    and sum(component ** 2 for component in data[i].impulse) > 1e-10
                    for i in range(start, end)
                ):
                    continue
                paths = sorted(contact_body(str(PhysicsSchemaTools.intToSdfPath(collider)))
                               for collider in (header.collider0, header.collider1))
                robot = next((path for path in paths if path.startswith("/World/Franka/")), None)
                if not robot:
                    if "/World/SoapBar" in paths and "/World/Obstacle" in paths:
                        self.contact_pairs.add(tuple(paths))
                    continue
                other = paths[1] if paths[0] == robot else paths[0]
                if other == "/World/SoapBar" and "finger" in robot:
                    self.gripper_contacts.add(robot.rsplit("/", 1)[-1])
                elif (other in {"/World/Bench", "/World/Obstacle", "/World/SoapBar"}
                      and not robot.endswith("/panda_link0")):
                    self.contact_pairs.add(tuple(paths))

        self.contact_subscription = get_physx_simulation_interface().subscribe_contact_report_events(contacts)
        self.world.reset()
        self.motion = RMPFlowController(name="household_motion", robot_articulation=self.robot)
        self.controller = PickPlaceController(
            name="household_pick_place", gripper=self.robot.gripper, cspace_controller=self.motion,
            end_effector_initial_height=0.30,
            events_dt=[0.009, 0.008, 0.02, 0.04, 0.008, 0.009, 0.008, 0.08, 0.014, 0.08],
        )
        self.camera = None
        if render:
            from isaacsim.sensors.camera import Camera

            UsdLux.DomeLight.Define(stage, "/World/Dome").CreateIntensityAttr(550)
            self.camera = Camera("/World/AuditCamera", resolution=(640, 480))
            set_camera_view(eye=[1.38, -1.08, 1.0], target=[0.30, 0.0, 0.12], camera_prim_path=self.camera.prim_path)
            self.camera.initialize()

    def reset(self, case):
        self.case = case
        self.world.reset()
        self.controller.reset()
        self.motion.add_obstacle(self.obstacle, static=True)
        self.part.set_world_pose(position=self.np.array([*case.start_xy, PART_SIZE[2] / 2]))
        self.part.set_linear_velocity(self.np.zeros(3))
        self.part.set_angular_velocity(self.np.zeros(3))
        self.goal_marker.set_world_pose(position=self.np.array([*case.goal_xy, 0.0]))
        self.physics_steps = 0
        self.peak_height = 0.0
        self.focus = None
        self.holding = False
        self.completed = False
        self.phase_samples = []
        self.contact_pairs.clear()
        self.gripper_contacts.clear()
        for _ in range(24):
            self.tick()
        self.contact_pairs.clear()
        self.gripper_contacts.clear()
        self.source = self.part.get_world_pose()[0].copy()

    def tick(self):
        self.world.step(render=False)
        self.physics_steps += 1

    def advance(self, until_event, destination):
        art = self.robot.get_articulation_controller()
        for _ in range(720):
            if self.contact_pairs:
                return "forbidden_contact"
            event = self.controller.get_current_event()
            if event >= until_event:
                return None
            command = self.controller.forward(
                picking_position=self.source,
                placing_position=destination,
                current_joint_positions=self.robot.get_joint_positions(),
                end_effector_offset=self.np.array([0., 0., -0.015]),
            )
            art.apply_action(command)
            self.tick()
            position = self.part.get_world_pose()[0]
            if not self.np.all(self.np.isfinite(position)):
                return "invalid_simulation_state"
            self.peak_height = max(self.peak_height, float(position[2]))
            if self.controller.get_current_event() != event:
                self.phase_samples.append({
                    "completed_phase": event,
                    "part_position_m": position.tolist(),
                    "right_finger_origin_m": self.robot.end_effector.get_world_pose()[0].tolist(),
                    "finger_positions_m": self.robot.gripper.get_joint_positions().tolist(),
                })
        return "controller_timeout"

    def step(self, action):
        if action == "find a SoapBar":
            self.focus = "soap"
        elif action == "find a CounterTop":
            self.focus = "counter"
        elif action == "pick up the SoapBar":
            if self.holding or self.focus != "soap":
                return "invalid_grasp_request"
            failure = self.advance(5, self.source)
            if failure:
                return failure
            if self.part.get_world_pose()[0][2] < self.source[2] + 0.08:
                return "grasp_not_retained"
            if len(self.gripper_contacts) < 2:
                return "bilateral_grasp_not_verified"
            self.holding = True
        elif action == "put down the object in hand":
            if not self.holding or self.focus != "counter":
                return "invalid_placement_request"
            if blocked_destination(self.case.goal_xy):
                return "blocked_destination"
            # Open above the work surface, then let the part settle under gravity.
            destination = self.np.array([*self.case.goal_xy, PART_SIZE[2] / 2 + 0.008])
            failure = self.advance(10, destination)
            self.holding = False
            if failure:
                return failure
            for _ in range(48):
                self.tick()
            if self.contact_pairs:
                return "forbidden_contact"
            position = self.part.get_world_pose()[0]
            inside = all(abs(position[i] - self.case.goal_xy[i]) <= (TARGET_SIZE - PART_SIZE[i]) / 2 for i in range(2))
            settled = (abs(position[2] - PART_SIZE[2] / 2) <= 0.014
                       and self.np.linalg.norm(self.part.get_linear_velocity()) < 0.02)
            if not inside or not settled:
                return "placement_not_settled_in_target"
            self.completed = True
        elif action == "drop the object in hand":
            if not self.holding:
                return "invalid_drop_request"
            self.robot.gripper.open()
            self.holding = False
            for _ in range(72):
                self.tick()
            if self.contact_pairs:
                return "forbidden_contact"
            if self.part.get_world_pose()[0][2] > PART_SIZE[2] / 2 + 0.04:
                return "release_not_verified"
        else:
            return "unsupported_robot_action"
        return None

    def run(self, case):
        start = perf_counter()
        self.reset(case)
        trace = []
        failure = None
        for action in PLAN:
            baseline_tick = self.physics_steps
            contact_before = set(self.gripper_contacts)
            failure = self.step(action)
            trace.append({
                "action": action,
                "failure": failure,
                "physics_steps": self.physics_steps - baseline_tick,
                "part_position_m": self.part.get_world_pose()[0].tolist(),
                "new_gripper_contacts": sorted(self.gripper_contacts - contact_before),
            })
            if failure:
                break
        position = self.part.get_world_pose()[0]
        return {
            "track": "physical_robot",
            "robot_task_success": self.completed and not failure,
            "failure": failure,
            "expected_failure": case.expected_failure,
            "actions": trace,
            "forbidden_contacts": sorted(self.contact_pairs),
            "gripper_contacts": sorted(self.gripper_contacts),
            "phase_samples": self.phase_samples,
            "peak_part_height_m": self.peak_height,
            "final_xy_error_m": float(self.np.linalg.norm(position[:2] - case.goal_xy)),
            "physics_steps": self.physics_steps,
            "elapsed_seconds": perf_counter() - start,
        }

    def rgb(self):
        for _ in range(8):
            self.world.render()
        return self.camera.get_rgb()
