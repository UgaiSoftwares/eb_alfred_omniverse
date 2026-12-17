import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from ..env.environment import EBAlfredEnv
from ..evaluator.metrics import aggregate
from ..evaluator.runner import evaluate
from ..isaac_sim.backend import IsaacBackend
from ..isaac_sim.scene import LAYOUTS, load_scene, sink_fixture
from ..scripts.compare_replays import compare
from ..scripts.audit_placements import placement_bounds
from ..scripts.evaluate import SMOKE_ACTIONS, load_compatibility_suite, replay, smoke_task
from ..tasks.actions import GLOBAL_ACTIONS
from ..tasks.state import ObjectState


class BenchmarkTests(unittest.TestCase):
    def test_authored_object_categories_have_bundled_models_without_asset_packs(self):
        backend = IsaacBackend.__new__(IsaacBackend)
        backend.central_root = backend.props_root = backend.residential_root = None
        for layout in LAYOUTS.values():
            versions = [layout, *layout.get("floor_overrides", {}).values(), *layout["variants"].values()]
            for version in versions:
                for value in version.get("objects", []):
                    category = value["category"]
                    with self.subTest(category=category):
                        self.assertIsNotNone(backend.visual_reference(category))
                        asset, _ = backend.visual_reference(category)
                        self.assertTrue(asset.is_file(), asset)

    def test_bathroom_placement_centers_on_the_tank_lid(self):
        task = replace(smoke_task(), floor_plan="FloorPlan408", object_target="ToiletPaper",
                       parent_target="Toilet", task_type="pick_two_obj_and_place")
        scene = load_scene(task)
        paper = scene.objects["toilet_paper"]
        toilet = scene.objects["toilet"]
        scene.holding = paper.object_id
        paper.parent = None
        self.assertEqual(scene.find(toilet), "")
        placed, error = scene.apply("put", "")
        self.assertEqual(error, "")
        paper = placed.objects[paper.object_id]
        self.assertEqual(paper.parent, toilet.object_id)
        self.assertGreater(paper.position[0], toilet.position[0])
        contact_height = paper.position[2] - paper.size[2] / 2
        self.assertAlmostEqual(contact_height, toilet.position[2] + toilet.size[2] / 2, delta=0.01)

    def test_isaac_rgb_waits_for_streaming_after_object_changes(self):
        backend = IsaacBackend.__new__(IsaacBackend)
        backend.resolution = 500
        backend.capture = Mock()
        backend.context = Mock()
        backend.camera = Mock()
        backend.context.get_stage_streaming_status.side_effect = [False, True, False, False, False]
        frames = [Mock(shape=(500, 500, 3)) for _ in range(5)]
        backend.camera.get_rgb.side_effect = frames

        self.assertIs(backend.capture_rgb(settle=True), frames[-1].copy.return_value)
        self.assertEqual(backend.capture.step.call_count, 5)
        frames[0].copy.assert_not_called()

    def test_isaac_rgb_reuses_fast_path_for_pose_changes(self):
        backend = IsaacBackend.__new__(IsaacBackend)
        backend.resolution = 500
        backend.capture = Mock()
        backend.context = Mock()
        backend.camera = Mock()
        frame = Mock(shape=(500, 500, 3))
        backend.camera.get_rgb.side_effect = [None, frame]

        self.assertIs(backend.capture_rgb(settle=False), frame.copy.return_value)
        self.assertEqual(backend.capture.step.call_count, 2)
        backend.context.get_stage_streaming_status.assert_not_called()

    def test_countertop_uses_a_slab_only_above_a_support(self):
        backend = IsaacBackend.__new__(IsaacBackend)
        kitchen = load_scene(smoke_task()).objects
        self.assertFalse(backend.countertop_has_support(kitchen["counter"], kitchen))

        bathroom = load_scene(replace(
            smoke_task(), floor_plan="FloorPlan426", object_target="TissueBox",
            parent_target="Toilet", task_type="pick_two_obj_and_place",
            trajectory_id="trial_T20190909_044602_338962",
        )).objects
        self.assertTrue(backend.countertop_has_support(bathroom["counter"], bathroom))

    def test_plunger_fits_the_cabinet_lower_compartment(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan414", object_target="Plunger",
            parent_target="Cabinet", task_type="pick_and_place_simple",
            trajectory_id="trial_T20190909_031040_889814",
        )
        replay_file = Path(__file__).parents[1] / "configs/plunger_cabinet_replay.json"
        env = self.run_episode(task, json.loads(replay_file.read_text()))
        fit = placement_bounds(env._state, "plunger")
        self.assertEqual(env.termination_reason, "success")
        self.assertEqual(fit["parent"], "cabinet")
        self.assertGreaterEqual(fit["vertical_clearance_m"], 0)
        self.assertAlmostEqual(fit["support_gap_m"], 0)

    def test_floor_standing_sink_places_objects_below_the_rim(self):
        scene = load_scene(smoke_task())
        sink = scene.objects["sink"]
        self.assertEqual(sink_fixture(sink, "kitchen", scene.objects), "kitchen")
        self.assertEqual(scene.find(sink), "")
        scene.holding = "ladle"
        placed, error = scene.apply("put", "")
        self.assertEqual(error, "")
        ladle = placed.objects["ladle"]
        self.assertEqual(ladle.parent, sink.object_id)
        self.assertLess(ladle.position[2], sink.position[2] + sink.size[2] / 2)

    def test_sliced_lettuce_uses_the_leaf_asset(self):
        backend = IsaacBackend.__new__(IsaacBackend)
        backend.central_root = backend.props_root = backend.residential_root = None
        whole, _ = backend.visual_reference("Lettuce")
        sliced, _ = backend.visual_reference("Lettuce", sliced=True)
        self.assertEqual((whole.name, sliced.name), ("lettuce.usda", "lettuce_leaf.usda"))
        self.assertTrue(sliced.is_file())

    def test_isaac_rgb_reports_timeout_when_streaming_does_not_finish(self):
        backend = IsaacBackend.__new__(IsaacBackend)
        backend.resolution = 500
        backend.scene_asset = "kitchen.usda"
        backend.capture = Mock()
        backend.context = Mock()
        backend.context.get_stage_streaming_status.return_value = True
        frame = Mock(shape=(500, 500, 3))
        backend.camera = Mock()
        backend.camera.get_rgb.return_value = frame

        with patch("benchmarks.eb_alfred_omniverse.isaac_sim.backend.monotonic", side_effect=[0, 31]):
            with self.assertRaisesRegex(RuntimeError, r"kitchen\.usda.*0/3 settled frames"):
                backend.capture_rgb(settle=True)
        frame.copy.assert_not_called()

    def test_compatibility_suite_preserves_order_and_checks_task_identity(self):
        manifest = [
            {"split": "spatial", "index": 7, "task": "spray", "repeat_idx": 0,
             "replay": "spray.json"},
            {"split": "base", "index": 0, "task": "ladle", "repeat_idx": 1,
             "replay": "ladle.json"},
        ]
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "compatibility_suite.json").write_text(json.dumps(manifest))
            (root / "spray.json").write_text('["find a SprayBottle"]')
            (root / "ladle.json").write_text('["find a Ladle"]')
            spray = replace(smoke_task(), task_id="spray-episode", source_task_id="spray",
                            split="spatial")
            ladle = replace(smoke_task(), task_id="ladle-episode", source_task_id="ladle",
                            repeat_idx=1)
            with patch("benchmarks.eb_alfred_omniverse.scripts.evaluate.CONFIGS", root), patch(
                "benchmarks.eb_alfred_omniverse.scripts.evaluate.load_split",
                side_effect=[[spray], [ladle], [ladle]],
            ) as load:
                tasks, actions = load_compatibility_suite("splits.json", "data")
                self.assertEqual(tasks, [spray, ladle])
                self.assertEqual(actions["spray-episode"], ["find a SprayBottle"])
                self.assertEqual(actions["ladle-episode"], ["find a Ladle"])
                load.assert_any_call("splits.json", "data", "spatial", [7])
                with self.assertRaisesRegex(ValueError, r"Unexpected task at spatial\[7\]"):
                    load_compatibility_suite("splits.json", "data")

    def run_episode(self, task, actions):
        env = EBAlfredEnv([task])
        env.reset(task.task_id, 42)
        for action in actions:
            env.step(action)
        return env

    def test_ladle_observation_and_reset(self):
        task = smoke_task()
        env = self.run_episode(task, [GLOBAL_ACTIONS.index(action) for action in SMOKE_ACTIONS])
        self.assertEqual(env.termination_reason, "success")
        self.assertEqual(env.action_count, 10)
        self.assertEqual(env.score()["gc"], 1)
        self.assertEqual(set(env.observe()), {"head_rgb", "instruction", "env_feedback"})
        with self.assertRaises(RuntimeError):
            env.step(SMOKE_ACTIONS[0])
        env.reset(task.task_id, 42)
        self.assertEqual(env.score()["gc"], 0)
        self.assertEqual(env.action_count, 0)
        env.close()
        env.close()
        with self.assertRaises(RuntimeError):
            env.reset(task.task_id)

    def test_partial_and_invalid_limits(self):
        task = smoke_task()
        env = self.run_episode(task, SMOKE_ACTIONS[:6])
        self.assertAlmostEqual(env.score()["gc"], 1 / 3)
        self.assertEqual(env.score()["sr"], 0)
        for _ in range(10):
            _, _, _, info = env.step(-1)
            self.assertFalse(info["last_action_success"])
        self.assertEqual(env.termination_reason, "invalid_action_limit")
        env = self.run_episode(task, ["find a Ladle"] * 30)
        self.assertEqual(env.termination_reason, "step_limit")

    def test_sliced_and_cooled(self):
        task = replace(smoke_task(), task_type="pick_cool_then_place_in_recep",
                       object_target="Tomato", parent_target="SinkBasin", sliced=True)
        env = self.run_episode(task, [
            "find a Knife", "pick up the Knife", "find a Tomato", "slice the Tomato",
            "find a CounterTop", "put down the object in hand",
            "find a Tomato", "pick up the Tomato", "find a Fridge", "open the Fridge",
            "put down the object in hand", "close the Fridge", "open the Fridge",
            "find a Tomato", "pick up the Tomato", "find a Sink",
            "put down the object in hand",
        ])
        self.assertEqual(env.invalid_count, 0)
        self.assertEqual(env.score()["gc"], 1)

    def test_floorplan1_moves_two_slices_to_the_same_fridge(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan1", trajectory_id="trial_T20190906_181501_970690",
            task_type="pick_two_obj_and_place", object_target="Lettuce", sliced=True,
            parent_target="Fridge",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = json.loads((Path(__file__).parents[1] / "configs/lettuce_slices_fridge_replay.json")
                             .read_text(encoding="utf-8"))
        for action in actions[:7]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.score()["gc"], 0.75)
        for action in actions[7:]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        portions = [obj for obj in env._state.objects.values() if obj.category == "Lettuce" and obj.sliced]
        self.assertEqual(sum(obj.parent == "fridge" for obj in portions), 2)
        self.assertEqual(sum(obj.parent == "counter" for obj in portions), 5)
        self.assertEqual(env.termination_reason, "success")

    def test_floorplan18_stores_two_table_knives_in_one_drawer(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan18", trajectory_id="trial_T20190907_065232_689984",
            task_type="pick_two_obj_and_place", object_target="Knife", parent_target="Drawer",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = json.loads((Path(__file__).parents[1] / "configs/knives_drawer_replay.json")
                             .read_text(encoding="utf-8"))
        for action in actions[:6]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.score()["gc"], 0.5)
        self.assertFalse(env._state.visible(env._state.objects["knife"]))
        for action in actions[6:]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        objects = env._state.objects
        self.assertEqual(objects["knife"].parent, "drawer")
        self.assertEqual(objects["knife_table_second"].parent, "drawer")
        self.assertEqual(env.termination_reason, "success")

    def test_floorplan2_heats_the_counter_tomato_and_returns_a_slice(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan2", trajectory_id="trial_T20190910_180358_375701",
            task_type="pick_heat_then_place_in_recep", object_target="Tomato", sliced=True,
            parent_target="CounterTop",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = json.loads((Path(__file__).parents[1] / "configs/tomato_slice_heat_counter_2_replay.json")
                             .read_text(encoding="utf-8"))
        for action in actions[:2]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.score()["gc"], 0.5)
        self.assertFalse(env._state.objects["tomato"].sliced)
        for action in actions[2:]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        heated = [obj for obj in env._state.objects.values() if "heated" in obj.processes]
        self.assertEqual(len(heated), 1)
        self.assertTrue(heated[0].sliced)
        self.assertEqual(heated[0].parent, "counter")
        self.assertEqual(env.termination_reason, "success")

    def test_floorplan14_moves_both_pans_from_the_stove_to_the_same_counter(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan14", trajectory_id="trial_T20190907_012519_974044",
            task_type="pick_two_obj_and_place", object_target="Pan", parent_target="CounterTop",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = json.loads((Path(__file__).parents[1] / "configs/pans_counter_replay.json")
                             .read_text(encoding="utf-8"))
        self.assertEqual(env.score()["gc"], 0)
        for action in actions[:4]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.score()["gc"], 0.5)
        self.assertEqual(env._state.objects["pan_second"].parent, "stove")
        for action in actions[4:]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env._state.objects["pan"].parent, "counter")
        self.assertEqual(env._state.objects["pan_second"].parent, "counter")
        self.assertEqual(env.termination_reason, "success")

    def test_floorplan25_discards_a_chilled_slice_and_keeps_the_other_portions(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan25", trajectory_id="trial_T20190908_193525_796595",
            task_type="pick_cool_then_place_in_recep", object_target="Apple", sliced=True,
            parent_target="GarbageCan",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = json.loads((Path(__file__).parents[1] / "configs/apple_slice_cool_garbage_replay.json")
                             .read_text(encoding="utf-8"))
        for action in actions[:7]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.score()["gc"], 0.5)

        for action in actions[7:]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        objects = env._state.objects.values()
        self.assertEqual(sum(obj.sliced and obj.parent == "sink" for obj in objects), 2)
        self.assertEqual(sum(obj.sliced and obj.parent == "bin" and "cooled" in obj.processes
                             for obj in objects), 1)
        self.assertEqual(env.termination_reason, "success")

    def test_floorplan16_uses_the_reference_cabinet_number(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan16", trajectory_id="trial_T20190907_070152_814652",
            task_type="pick_and_place_with_movable_recep", object_target="Ladle",
            movable_target="Plate", parent_target="Cabinet",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        self.assertIn("open the Cabinet_20", env.language_skill_set)
        self.assertNotIn("open the Cabinet_2", env.language_skill_set)
        actions = json.loads((Path(__file__).parents[1] / "configs/ladle_plate_cabinet_replay.json")
                             .read_text(encoding="utf-8"))
        for action in actions:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env._state.objects["plate"].parent, "plate_cabinet")
        self.assertEqual(env._state.objects["ladle_table"].parent, "plate")
        self.assertEqual(env.termination_reason, "success")

    def test_floorplan8_scores_the_pan_on_the_counter_only_after_moving_it(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan8", trajectory_id="trial_T20190909_002950_338362",
            task_type="pick_and_place_with_movable_recep", object_target="Apple", sliced=True,
            movable_target="Pan", parent_target="CounterTop",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = json.loads((Path(__file__).parents[1] / "configs/apple_slice_pan_counter_replay.json")
                             .read_text(encoding="utf-8"))
        for action in actions[:5]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.score()["gc"], 0.5)
        self.assertEqual(env._state.objects["pan"].parent, "stove")

        for action in actions[5:]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env._state.objects["pan"].parent, "counter_target")
        self.assertTrue(any(obj.sliced and obj.parent == "pan" for obj in env._state.objects.values()))
        self.assertEqual(env.termination_reason, "success")

    def test_floorplan27_moves_only_the_selected_knife_inside_the_mug(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan27",
            trajectory_id="trial_T20190913_113749_095745",
            task_type="pick_and_place_with_movable_recep", object_target="Knife",
            movable_target="Mug", parent_target="DiningTable",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = json.loads((Path(__file__).parents[1] / "configs/knife_mug_table_replay.json")
                             .read_text(encoding="utf-8"))
        self.assertEqual(env.score()["gc"], 0)
        for action in actions[:4]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertAlmostEqual(env.score()["gc"], 1 / 3)
        self.assertEqual(env._state.objects["knife"].parent, "mug")

        for action in actions[4:]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        objects = env._state.objects
        self.assertEqual(objects["knife"].parent, "mug")
        self.assertEqual(objects["mug"].parent, "table")
        self.assertEqual(objects["knife_in_drawer"].parent, "counter_drawer")
        self.assertEqual(env.termination_reason, "success")

    def test_floorplan27_places_the_washed_slice_on_the_table(self):
        task = replace(smoke_task(), floor_plan="FloorPlan27", object_target="Apple",
                       parent_target="DiningTable", sliced=True)
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = json.loads((Path(__file__).parents[1] / "configs/apple_slice_clean_table_replay.json")
                             .read_text(encoding="utf-8"))
        for action in actions[:-1]:
            env.step(action)

        self.assertEqual(env.invalid_count, 0)
        self.assertEqual(env.score()["gc"], 0.75)
        held = env._state.objects[env._state.holding]
        self.assertTrue(held.sliced)
        self.assertIn("cleaned", held.processes)
        env.step(actions[-1])
        self.assertEqual(env._state.objects[held.object_id].parent, "table")
        self.assertEqual(env.score()["sr"], 1)

    def test_floorplan19_lettuce_variant_uses_only_its_reference_objects(self):
        task = replace(smoke_task(), floor_plan="FloorPlan19", object_target="Lettuce",
                       parent_target="Fridge", trajectory_id="trial_T20190908_100138_446072")
        self.assertEqual([obj.parent for obj in load_scene(task).targets("lettuce")], ["counter"])
        other_task = replace(task, trajectory_id="another-floorplan19-trial")
        self.assertEqual([obj.parent for obj in load_scene(other_task).targets("lettuce")],
                         ["counter", "fridge"])
        actions = json.loads((Path(__file__).parents[1] / "configs/lettuce_clean_fridge_replay.json")
                             .read_text(encoding="utf-8"))
        env = self.run_episode(task, actions)
        self.addCleanup(env.close)
        lettuce = env._state.objects["lettuce"]
        self.assertEqual(lettuce.parent, "fridge")
        self.assertEqual(lettuce.processes, {"cleaned"})
        self.assertEqual(env.score()["gc"], 1)

    def test_heated_and_placed(self):
        task = replace(smoke_task(), task_type="pick_heat_then_place_in_recep")
        env = self.run_episode(task, [
            "find a Ladle", "pick up the Ladle", "find a Microwave", "open the Microwave",
            "put down the object in hand", "close the Microwave", "turn on the Microwave",
            "turn off the Microwave", "open the Microwave", "find a Ladle",
            "pick up the Ladle", "find a DiningTable", "put down the object in hand",
        ])
        self.assertEqual(env.invalid_count, 0)
        self.assertEqual(env.termination_reason, "success")

    def test_light_and_movable_receptacle(self):
        light = replace(smoke_task(), task_type="look_at_obj_in_light", toggle_target="DeskLamp")
        env = self.run_episode(light, ["find a Ladle", "pick up the Ladle", "find a DeskLamp",
                                      "turn on the DeskLamp"])
        self.assertEqual(env.score()["gc"], 1)
        nested = replace(smoke_task(), task_type="pick_and_place_with_movable_recep",
                         object_target="Spoon", movable_target="Plate")
        env = self.run_episode(nested, ["find a Spoon", "pick up the Spoon", "find a Plate",
                                       "put down the object in hand"])
        self.assertEqual(env.score()["gc"], 1)

    def test_simple_placement_and_two_objects(self):
        simple = replace(smoke_task(), task_type="pick_and_place_simple")
        env = self.run_episode(simple, (*SMOKE_ACTIONS[:2], *SMOKE_ACTIONS[-2:]))
        self.assertEqual(env.score()["gc"], 1)
        double = replace(simple, task_type="pick_two_obj_and_place")

        def scene_factory(_task):
            state = load_scene(simple)
            state.objects["ladle_second"] = replace(
                state.objects["ladle"], object_id="ladle_second", position=(0.54, -0.9, 0.87)
            )
            state.objects["table_second"] = ObjectState(
                "table_second", "DiningTable", (0.5, -1.65, 0.72),
                (0.75, 0.85, 0.10), (0.55, 0.29, 0.13), receptacle=True,
            )
            return state

        env = EBAlfredEnv([double], scene_factory=scene_factory)
        env.reset(double.task_id)
        for action in [
            "find a Ladle", "pick up the Ladle", "find a DiningTable", "put down the object in hand",
            "find a Ladle_2", "pick up the Ladle", "find a DiningTable_2", "put down the object in hand",
        ]:
            env.step(action)
        self.assertEqual(env.score()["gc"], 0.5)
        for action in ["find a Ladle_2", "pick up the Ladle", "find a DiningTable",
                       "put down the object in hand"]:
            env.step(action)
        self.assertEqual(env.score()["gc"], 1)

    def test_reset_switches_room_and_rebuilds_instances(self):
        kitchen_task = smoke_task()
        bathroom_task = replace(
            kitchen_task, task_id="bathroom", floor_plan="FloorPlan408",
            task_type="pick_two_obj_and_place", object_target="ToiletPaper", parent_target="Toilet",
        )
        env = EBAlfredEnv([kitchen_task, bathroom_task])
        env.reset(bathroom_task.task_id)
        self.assertEqual(env.scene_version, "bathroom-4")
        self.assertIn("find a ToiletPaper_2", env.language_skill_set)
        for action in ("find a ToiletPaper", "pick up the ToiletPaper", "find a Toilet",
                       "put down the object in hand"):
            env.step(action)
        self.assertEqual(env.score()["gc"], 0.5)
        env.reset(kitchen_task.task_id)
        self.assertEqual(env.scene_version, "kitchen-4")
        self.assertNotIn("find a ToiletPaper_2", env.language_skill_set)
        env.reset(bathroom_task.task_id)
        self.assertEqual(env.score()["gc"], 0.5)

    def test_bathroom_simple_placements(self):
        cases = (
            ("FloorPlan408", "HandTowel", "BathtubBasin", "Bathtub", "hand_towel", "bathtub"),
            ("FloorPlan419", "HandTowel", "BathtubBasin", "Bathtub", "hand_towel", "bathtub"),
            ("FloorPlan422", "SprayBottle", "Toilet", "Toilet", "spray_bottle", "toilet"),
            ("FloorPlan401", "SoapBar", "Cart", "Cart", "soap", "cart"),
        )
        for floor, category, goal, nav_name, object_id, receptacle_id in cases:
            with self.subTest(floor=floor):
                task = replace(smoke_task(), floor_plan=floor, task_type="pick_and_place_simple",
                               object_target=category, parent_target=goal)
                env = self.run_episode(task, [
                    f"find a {category}", f"pick up the {category}",
                    f"find a {nav_name}", "put down the object in hand",
                ])
                self.assertEqual(env.invalid_count, 0)
                self.assertEqual(env.score()["sr"], 1)
                self.assertEqual(env._state.objects[object_id].parent, receptacle_id)
                if goal == "BathtubBasin":
                    basin = env._state.objects[receptacle_id]
                    self.assertLess(env._state.objects[object_id].position[2], basin.position[2])

    def test_floorplan415_stores_two_soap_bottles_in_the_same_drawer(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan415", trajectory_id="trial_T20190907_161729_798002",
            task_type="pick_two_obj_and_place", object_target="SoapBottle", parent_target="Drawer",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = json.loads((Path(__file__).parents[1] / "configs/soap_bottles_drawer_replay.json")
                             .read_text(encoding="utf-8"))
        for action in actions[:6]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.score()["gc"], 0.5)
        self.assertFalse(env._state.visible(env._state.objects["soap_bottle"]))
        for action in actions[6:]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        objects = env._state.objects
        self.assertEqual(objects["soap_bottle"].parent, "dresser_drawer")
        self.assertEqual(objects["soap_bottle_second"].parent, "dresser_drawer")
        self.assertEqual(objects["soap_bottle_counter"].parent, "counter")
        self.assertEqual(env.termination_reason, "success")

    def test_floorplan407_stores_two_spray_bottles_in_the_same_cabinet(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan407", trajectory_id="trial_T20190907_144556_144188",
            task_type="pick_two_obj_and_place", object_target="SprayBottle", parent_target="Cabinet",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = json.loads((Path(__file__).parents[1] / "configs/spray_bottles_cabinet_replay.json")
                             .read_text(encoding="utf-8"))
        for action in actions[:6]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.score()["gc"], 0.5)
        self.assertEqual(env._state.objects["spray_bottle"].parent, "cabinet")
        self.assertFalse(env._state.visible(env._state.objects["spray_bottle"]))

        for action in actions[6:]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env._state.objects["spray_bottle_second"].parent, "cabinet")
        self.assertEqual(env.termination_reason, "success")

    def test_floorplan428_washes_the_counter_soap_in_the_second_sink(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan428", trajectory_id="trial_T20190907_041436_588106",
            task_type="pick_clean_then_place_in_recep", object_target="SoapBar",
            parent_target="Toilet",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = json.loads((Path(__file__).parents[1] / "configs/soap_clean_second_sink_toilet_replay.json")
                             .read_text(encoding="utf-8"))
        self.assertAlmostEqual(env.score()["gc"], 1 / 3)
        for action in actions[:6]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env._state.objects["soap_counter"].parent, "sink_second")
        self.assertAlmostEqual(env.score()["gc"], 2 / 3)
        for action in actions[6:]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        objects = env._state.objects
        self.assertEqual(objects["soap_counter"].parent, "toilet")
        self.assertFalse(objects["soap_toilet"].processes)
        self.assertEqual(env.termination_reason, "success")

    def test_floorplan405_keeps_the_cloth_placement_scoped_to_its_trajectory(self):
        placement = replace(
            smoke_task(), task_id="cloth-placement", floor_plan="FloorPlan405",
            trajectory_id="trial_T20190906_162502_940304", task_type="pick_and_place_simple",
            object_target="Cloth", parent_target="BathtubBasin",
        )
        cleaning = replace(
            smoke_task(), task_id="cloth-cleaning", floor_plan="FloorPlan405",
            object_target="Cloth", parent_target="Cabinet",
        )
        env = EBAlfredEnv([placement, cleaning])
        self.addCleanup(env.close)
        env.reset(placement.task_id)
        self.assertEqual(env.score()["gc"], 0)
        self.assertEqual(env._state.objects["cloth"].parent, "cabinet_second")
        self.assertNotIn("cloth_in_basin", env._state.objects)
        actions = json.loads((Path(__file__).parents[1] / "configs/cloth_bathtub_replay.json")
                             .read_text(encoding="utf-8"))
        for action in actions:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.termination_reason, "success")
        self.assertEqual(env._state.objects["cloth"].parent, "bathtub")

        env.reset(cleaning.task_id)
        self.assertNotIn("cabinet_second", env._state.objects)
        self.assertEqual(env._state.objects["cloth"].parent, "cabinet")
        self.assertEqual(env._state.objects["cloth_in_basin"].parent, "bathtub")

    def test_bathroom_sponge_must_be_washed_and_returned_to_basin(self):
        task = replace(smoke_task(), floor_plan="FloorPlan427", object_target="DishSponge",
                       parent_target="BathtubBasin")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        self.assertAlmostEqual(env.score()["gc"], 1 / 3)
        actions = json.loads((Path(__file__).parents[1] / "configs/sponge_clean_bathtub_replay.json")
                             .read_text(encoding="utf-8"))
        for action in actions[:-1]:
            env.step(action)
        self.assertEqual(env.invalid_count, 0)
        self.assertAlmostEqual(env.score()["gc"], 2 / 3)
        self.assertEqual(env._state.holding, "sponge")
        self.assertIn("cleaned", env._state.objects["sponge"].processes)
        self.assertFalse(env._state.objects["sponge_in_basin"].processes)
        env.step(actions[-1])
        self.assertEqual(env._state.objects["sponge"].parent, "bathtub")
        self.assertEqual(env.score()["sr"], 1)

    def test_two_soap_bars_from_separate_sinks_score_individually(self):
        task = replace(smoke_task(), floor_plan="FloorPlan412", task_type="pick_two_obj_and_place",
                       object_target="SoapBar", parent_target="Toilet")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        self.assertEqual(env._state.objects["soap"].parent, "sink")
        self.assertEqual(env._state.objects["soap_second"].parent, "sink_second")
        for action in ("find a SoapBar", "pick up the SoapBar", "find a Toilet",
                       "put down the object in hand"):
            env.step(action)
        self.assertEqual(env.score()["gc"], 0.5)
        for action in ("find a SoapBar_2", "pick up the SoapBar", "find a Toilet",
                       "put down the object in hand"):
            env.step(action)
        self.assertEqual(env.invalid_count, 0)
        self.assertEqual(env.score()["sr"], 1)
        for object_id in ("soap", "soap_second"):
            self.assertEqual(env._state.objects[object_id].parent, "toilet")

    def test_floorplan24_carries_sliced_apple_in_the_pot_into_the_fridge(self):
        task = replace(smoke_task(), floor_plan="FloorPlan24",
                       task_type="pick_and_place_with_movable_recep", sliced=True,
                       object_target="Apple", movable_target="Pot", parent_target="Fridge")
        actions = json.loads((Path(__file__).parents[1] / "configs/apple_slice_pot_fridge_replay.json")
                             .read_text(encoding="utf-8"))
        env = self.run_episode(task, actions)
        self.addCleanup(env.close)
        objects = env._state.objects
        self.assertEqual(env.invalid_count, 0)
        self.assertEqual(objects["pot"].parent, "fridge")
        self.assertEqual(objects["pot_second"].parent, "stove")
        self.assertTrue(any(o.sliced and o.parent == "pot" for o in objects.values()))
        self.assertFalse(objects["apple"].sliced)
        self.assertEqual(env.score()["sr"], 1)

    def test_floorplan324_picks_the_phone_on_the_dresser(self):
        task = replace(smoke_task(), floor_plan="FloorPlan324", task_type="pick_and_place_simple",
                       object_target="CellPhone", parent_target="Bed")
        actions = json.loads((Path(__file__).parents[1] / "configs/phone_bed_replay.json")
                             .read_text(encoding="utf-8"))
        env = self.run_episode(task, actions)
        self.addCleanup(env.close)
        self.assertEqual(env.invalid_count, 0)
        self.assertEqual(env._state.objects["phone"].parent, "bed")
        self.assertEqual(env._state.objects["phone_drawer"].parent, "dresser_drawer")
        self.assertEqual(env.score()["sr"], 1)

    def test_floorplan311_moves_the_pen_with_its_mug_to_the_dresser(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan311", trajectory_id="trial_T20190909_154212_097094",
            task_type="pick_and_place_with_movable_recep", object_target="Pen",
            movable_target="Mug", parent_target="Dresser",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = json.loads((Path(__file__).parents[1] / "configs/pen_mug_dresser_replay.json")
                             .read_text(encoding="utf-8"))
        for action in actions[:4]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertAlmostEqual(env.score()["gc"], 1 / 3)
        for action in actions[4:]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        objects = env._state.objects
        self.assertEqual(objects["pen"].parent, "mug")
        self.assertEqual(objects["mug"].parent, "dresser")
        self.assertEqual(objects["mug_table"].parent, "dining_table")
        self.assertEqual(env.termination_reason, "success")

    def test_floorplan311_moves_pencil_inside_the_same_bowl(self):
        task = replace(smoke_task(), floor_plan="FloorPlan311",
                       trajectory_id="trial_T20190909_002301_857761",
                       task_type="pick_and_place_with_movable_recep",
                       object_target="Pencil", movable_target="Bowl", parent_target="Dresser")
        actions = json.loads((Path(__file__).parents[1] / "configs/pencil_bowl_dresser_replay.json")
                             .read_text(encoding="utf-8"))
        env = self.run_episode(task, actions)
        self.addCleanup(env.close)
        objects = env._state.objects
        bowl = objects["bowl"]
        pencils = [obj for obj in objects.values() if obj.category == "Pencil" and obj.parent == "bowl"]
        self.assertEqual(len(pencils), 1)
        self.assertEqual(bowl.parent, "dresser")
        self.assertLess(pencils[0].position[2], bowl.position[2])
        self.assertEqual(env.score()["sr"], 1)

    def test_living_room_light_goal_requires_current_visibility(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan218", task_type="look_at_obj_in_light",
            object_target="RemoteControl", parent_target="", toggle_target="FloorLamp",
        )
        env = EBAlfredEnv([task])
        env.reset(task.task_id)
        self.assertIn("find a RemoteControl_3", env.language_skill_set)
        for action in ("find a FloorLamp", "turn on the FloorLamp"):
            _, _, done, info = env.step(action)
            self.assertTrue(info["last_action_success"])
            self.assertFalse(done)
        self.assertTrue(env.score()["goal_conditions"]["visible_light_on"])
        for action in ("find a RemoteControl", "pick up the RemoteControl"):
            _, _, done, info = env.step(action)
            self.assertTrue(info["last_action_success"])
            self.assertFalse(done)
        self.assertEqual(env.score()["gc"], 0.5)
        self.assertFalse(env.score()["goal_conditions"]["visible_light_on"])
        env.step("find a FloorLamp")
        self.assertEqual(env.termination_reason, "success")
        env.reset(task.task_id)
        self.assertEqual(env.score()["gc"], 0)

    def test_bottom_drawer_moves_contents_and_keeps_two_distinct_discs(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan304", task_type="pick_two_obj_and_place",
            object_target="CD", parent_target="Drawer",
        )
        env = EBAlfredEnv([task])
        env.reset(task.task_id)
        closed_x = env._state.objects["drawer_bottom"].position[0]
        actions = json.loads(
            (Path(__file__).parents[1] / "configs/cd_bottom_drawer_replay.json").read_text()
        )
        for action in actions[:5]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        placed = next(obj for obj in env._state.objects.values() if obj.parent == "drawer_bottom")
        open_x = env._state.objects["drawer_bottom"].position[0]
        self.assertLess(open_x, closed_x)
        self.assertEqual(env.score()["gc"], 0.5)
        env.step(actions[5])
        closed_disc = env._state.objects[placed.object_id]
        self.assertAlmostEqual(env._state.objects["drawer_bottom"].position[0], closed_x)
        self.assertAlmostEqual(closed_disc.position[0] - placed.position[0], closed_x - open_x)
        self.assertFalse(env._state.visible(closed_disc))
        for action in actions[6:]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.termination_reason, "success")
        self.assertEqual(sum(obj.parent == "drawer_bottom" for obj in env._state.objects.values()), 2)

    def test_floorplan224_places_both_newspapers_in_the_second_drawer(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan224", task_type="pick_two_obj_and_place",
            trajectory_id="trial_T20190911_101248_326533",
            object_target="Newspaper", parent_target="Drawer",
        )
        env = EBAlfredEnv([task])
        env.reset(task.task_id)
        actions = json.loads(
            (Path(__file__).parents[1] / "configs/newspapers_drawer_replay.json").read_text()
        )
        for action in actions[:6]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.score()["gc"], 0.5)
        self.assertEqual(env._state.objects["newspaper"].parent, "drawer_lower")
        self.assertFalse(env._state.visible(env._state.objects["newspaper"]))
        self.assertEqual(env._state.objects["newspaper_second"].parent, "dresser")
        for action in actions[6:]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env._state.objects["newspaper_second"].parent, "drawer_lower")
        self.assertEqual(env.termination_reason, "success")

    def test_slicing_keeps_other_portions_in_source_receptacle(self):
        task = replace(smoke_task(), floor_plan="FloorPlan19", task_type="pick_clean_then_place_in_recep",
                       object_target="Lettuce", parent_target="CounterTop", sliced=True)
        env = EBAlfredEnv([task])
        env.reset(task.task_id)
        # AI2-THOR's high-level slicing action can run with an empty hand.
        for action in ("find a Lettuce", "slice the Lettuce"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"])
        pieces = [obj for obj in env._state.objects.values() if obj.score_category == "LettuceSliced"]
        self.assertEqual(len(pieces), 7)
        self.assertEqual(len({piece.object_id for piece in pieces}), 7)
        self.assertEqual(env.score()["gc"], 0.5)
        for action in ("pick up the Lettuce", "find a Sink", "put down the object in hand",
                       "find a Faucet", "turn on the Faucet"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"])
        self.assertEqual(env.score()["gc"], 0.75)
        self.assertFalse(env.score()["goal_conditions"]["placed_and_cleaned"])
        cleaned_pieces = [obj for obj in env._state.objects.values()
                          if obj.score_category == "LettuceSliced" and "cleaned" in obj.processes]
        self.assertEqual(len(cleaned_pieces), 1)

    def test_floorplan26_washes_mug_and_returns_it_to_coffee_machine(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan26", trajectory_id="trial_T20190907_233056_022802",
            task_type="pick_clean_then_place_in_recep", object_target="Mug",
            parent_target="CoffeeMachine",
        )
        actions = json.loads(
            (Path(__file__).parents[1] / "configs/mug_clean_coffee_machine_replay.json").read_text()
        )
        env = EBAlfredEnv([task])
        env.reset(task.task_id)
        self.assertAlmostEqual(env.score()["gc"], 1 / 3)
        for action in actions[:2]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.score()["gc"], 0)
        for action in actions[2:6]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertAlmostEqual(env.score()["gc"], 1 / 3)
        for action in actions[6:]:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.termination_reason, "success")
        self.assertEqual(env._state.objects["mug"].parent, "coffee_machine")
        self.assertEqual(env._state.objects["mug_fridge"].parent, "fridge")

    def test_floorplan4_tomato_placement_matches_reference_failure(self):
        task = replace(
            smoke_task(), trajectory_id="trial_T20190907_071506_149865",
            task_type="pick_cool_then_place_in_recep", object_target="Tomato",
            parent_target="SinkBasin", sliced=True,
        )
        actions = json.loads(
            (Path(__file__).parents[1] / "configs/tomato_replay.json").read_text()
        )
        env = self.run_episode(task, actions)
        self.assertEqual(env.invalid_count, 2)
        self.assertEqual(env.score()["gc"], 0.5)
        self.assertEqual(env.score()["sr"], 0)
        self.assertIsNone(env.termination_reason)

    def test_replay_comparison_reports_feedback_and_length_differences(self):
        step = {"action_description": "find a Ladle", "last_action_success": True,
                "env_feedback": "success", "sr": 0, "gc": 0}
        reference = {"initial_gc": 0, "termination_reason": "agent_stopped", "actions": [step]}
        episode = {**reference, "task_id": "trial", "sr": 0, "gc": 0, "exception": None}
        self.assertTrue(compare(reference, episode)["matches"])
        episode["actions"] = [{**step, "env_feedback": "different"}, step]
        result = compare(reference, episode)
        self.assertFalse(result["matches"])
        self.assertEqual([row["step"] for row in result["step_differences"]], [1, 2])

    def test_runner_and_episode_weighted_summary(self):
        tasks = [replace(smoke_task(), task_id=str(i), split=split)
                 for i, split in enumerate(("base", "base", "long_horizon"))]
        plans = [SMOKE_ACTIONS, SMOKE_ACTIONS[:6], ["unsupported"] * 10]
        with TemporaryDirectory() as directory:
            summary = evaluate(EBAlfredEnv(tasks), lambda key: replay(plans[int(key)]), directory)
            episodes = [json.loads(line) for line in
                        (Path(directory) / "episodes.jsonl").read_text().splitlines()]
        self.assertEqual(summary, aggregate(episodes))
        self.assertEqual(summary["base"]["sr"], 0.5)
        self.assertAlmostEqual(summary["all"]["gc"], 4 / 9)
        self.assertEqual(episodes[2]["termination_reason"], "invalid_action_limit")


if __name__ == "__main__":
    unittest.main()
