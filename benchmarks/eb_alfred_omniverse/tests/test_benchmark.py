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
from ..isaac_sim.scene import (LAYOUTS, REFERENCE_ADDITIONS, REFERENCE_COMPLETION, REFERENCE_FINISHED, REFERENCE_REFINEMENTS,
                              REFERENCE_ENTRANCE_REFINEMENT, REFERENCE_STORAGE_REFINEMENT,
                              REFERENCE_ENTRANCE_ALIGNMENT,
                              ROOM_BOUNDS, load_scene, sink_fixture)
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
        island, _ = backend.visual_reference("DiningTable", visual_asset="central:fixture_island_a01")
        self.assertTrue(island.is_file(), island)
        shelf, _ = backend.visual_reference("SideTable", visual_asset="central:storage_shelf_basic_a01")
        self.assertTrue(shelf.is_file(), shelf)

    def test_reference_inventory_assets_and_room_bounds_are_available(self):
        backend = IsaacBackend.__new__(IsaacBackend)
        backend.central_root = backend.props_root = backend.residential_root = None
        self.assertEqual(len(REFERENCE_ADDITIONS), 130)
        self.assertEqual(len(ROOM_BOUNDS), 73)
        for additions in REFERENCE_ADDITIONS.values():
            for entry in additions:
                with self.subTest(category=entry["category"]):
                    reference = backend.visual_reference(
                        entry["category"], visual_asset=entry.get("visual_asset"))
                    self.assertIsNotNone(reference)
                    self.assertTrue(reference[0].is_file(), reference[0])

    def test_reference_refinement_camera_openings_and_assets(self):
        backend = IsaacBackend.__new__(IsaacBackend)
        backend.central_root = backend.props_root = backend.residential_root = None
        self.assertEqual(len(REFERENCE_REFINEMENTS), 130)
        self.assertEqual(sum(len(row["openings"]) for row in REFERENCE_REFINEMENTS.values()), 193)
        for row in REFERENCE_REFINEMENTS.values():
            self.assertEqual(row["fov"], 60)
            self.assertGreater(row["eye"][2], 1.4)
            additions = {obj["object_id"]: obj for obj in row["additions"]}
            for obj in row["additions"]:
                if obj.get("component_of"):
                    self.assertNotEqual(obj["object_id"], obj["component_of"])
                    continue
                ref = backend.visual_reference(obj["category"], visual_asset=obj.get("visual_asset"))
                self.assertIsNotNone(ref, obj["category"])
                self.assertTrue(ref[0].is_file(), ref[0])
            for opening in row["openings"]:
                obj = additions.get(opening["object_id"], row["updates"].get(opening["object_id"]))
                self.assertIsNotNone(obj)
                self.assertAlmostEqual(obj["position"][2], opening["center_z"], places=3)
                self.assertGreater(opening["width"], 0)
                self.assertGreater(opening["height"], 0)

    def test_reference_completion_preserves_windows_and_measured_entrances(self):
        backend = IsaacBackend.__new__(IsaacBackend)
        backend.central_root = backend.props_root = backend.residential_root = None
        self.assertEqual(set(REFERENCE_COMPLETION), set(REFERENCE_REFINEMENTS))
        entrances = windows = 0
        for row in REFERENCE_COMPLETION.values():
            additions = {obj["object_id"]: obj for obj in row["additions"]}
            for obj in additions.values():
                if obj.get("component_of"):
                    self.assertNotEqual(obj["object_id"], obj["component_of"])
                    continue
                ref = backend.visual_reference(obj["category"], visual_asset=obj.get("visual_asset"))
                self.assertIsNotNone(ref, obj["category"])
                self.assertTrue(ref[0].is_file(), ref[0])
            for opening in row["openings"]:
                if not opening.get("is_entrance"):
                    windows += 1
                    continue
                entrances += 1
                self.assertAlmostEqual(opening["center_z"], opening["height"] / 2, places=4)
                self.assertEqual(len(opening["source"]["center"]), 3)
                self.assertEqual(len(opening["source_mapped_xy"]), 2)
                self.assertGreaterEqual(opening["projection_gap_m"], 0)
                if "object_id" in opening:
                    self.assertEqual(additions[opening["object_id"]]["category"], "Doorway")
        self.assertEqual(windows, 193)
        self.assertEqual(entrances, 174)

    def test_finished_layouts_have_assets_and_registered_entrances(self):
        backend = IsaacBackend.__new__(IsaacBackend)
        backend.central_root = backend.props_root = backend.residential_root = None
        self.assertEqual(set(REFERENCE_FINISHED), set(REFERENCE_COMPLETION))
        windows = entrances = partitions = additions = 0
        for row in REFERENCE_FINISHED.values():
            bounds = row["room_bounds"]
            self.assertLess(bounds[0], bounds[1])
            self.assertLess(bounds[2], bounds[3])
            for obj in row["additions"]:
                additions += 1
                ref = backend.visual_reference(obj["category"], visual_asset=obj.get("visual_asset"))
                self.assertIsNotNone(ref, obj["category"])
                self.assertTrue(ref[0].is_file(), ref[0])
            for opening in row["openings"]:
                if not opening.get("is_entrance"):
                    windows += 1
                    continue
                entrances += 1
                x, y = opening["mapped_xy"]
                self.assertTrue(bounds[0] - 1e-6 <= x <= bounds[1] + 1e-6)
                self.assertTrue(bounds[2] - 1e-6 <= y <= bounds[3] + 1e-6)
                if partition := opening.get("partition"):
                    partitions += 1
                    self.assertIn(partition["axis"], (0, 1))
                    self.assertLess(partition["low"], opening["along"] - opening["width"] / 2)
                    self.assertGreater(partition["high"], opening["along"] + opening["width"] / 2)
                    self.assertAlmostEqual(opening["mapped_xy"][partition["axis"]], partition["fixed"])
                else:
                    index = {"front": 0, "back": 1, "left": 2, "right": 3}[opening["side"]]
                    self.assertAlmostEqual(opening["mapped_xy"][index // 2], bounds[index])
        self.assertEqual(additions, 274)
        self.assertEqual(windows, 193)
        self.assertEqual(entrances, 174)
        self.assertEqual(partitions, 48)

    def test_final_entrance_positions_are_within_limit(self):
        self.assertEqual(len(REFERENCE_ENTRANCE_REFINEMENT), 23)
        self.assertEqual(len(REFERENCE_ENTRANCE_ALIGNMENT), 61)
        entrances = windows = 0
        for key, original in REFERENCE_FINISHED.items():
            row = REFERENCE_STORAGE_REFINEMENT.get(key, REFERENCE_ENTRANCE_REFINEMENT.get(key, original))
            previous = row
            row = REFERENCE_ENTRANCE_ALIGNMENT.get(key, previous)
            if key in REFERENCE_ENTRANCE_ALIGNMENT:
                self.assertEqual([o["source_mapped_xy"] for o in previous["openings"] if o.get("is_entrance")],
                                 [o["source_mapped_xy"] for o in row["openings"] if o.get("is_entrance")])
                for placement in row["updates"].values():
                    self.assertTrue(set(placement) <= {"position", "yaw", "approach_yaw"})
            for opening in row["openings"]:
                if not opening.get("is_entrance"):
                    windows += 1
                    continue
                entrances += 1
                self.assertLessEqual(opening["projection_gap_m"], 0.8)
                x, y = opening["mapped_xy"]
                sx, sy = opening["source_mapped_xy"]
                self.assertAlmostEqual(((x - sx) ** 2 + (y - sy) ** 2) ** 0.5,
                                       opening["projection_gap_m"])
        self.assertEqual(entrances, 174)
        self.assertEqual(windows, 193)

    def test_final_storage_matches_source_receptacles(self):
        backend = IsaacBackend.__new__(IsaacBackend)
        backend.central_root = backend.props_root = backend.residential_root = None
        corrected = 0
        for key, row in REFERENCE_STORAGE_REFINEMENT.items():
            first = row["source_receptacles"][0]
            task = replace(smoke_task(), trajectory_id=key, floor_plan=row["floor_plan"],
                           task_type="pick_and_place_simple", object_target=first["category"],
                           parent_target=first["source_parents"][0], movable_target="", toggle_target="")
            state = load_scene(task)
            for source in row["source_receptacles"]:
                corrected += 1
                obj = state.objects[source["object_id"]]
                self.assertIsNotNone(obj.parent)
                self.assertIn(state.objects[obj.parent].category, source["source_parents"])
                if not obj.component_of:
                    ref = backend.visual_reference(obj.category, visual_asset=obj.visual_asset)
                    self.assertIsNotNone(ref)
                    self.assertTrue(ref[0].is_file(), ref[0])
            for entry in row["additions"]:
                obj = state.objects[entry["object_id"]]
                ref = backend.visual_reference(obj.category, visual_asset=obj.visual_asset)
                self.assertIsNotNone(ref)
                self.assertTrue(ref[0].is_file(), ref[0])
        self.assertEqual(corrected, 54)

    def test_floorplan23_cup_rejects_repeated_insertion(self):
        scene = load_scene(replace(smoke_task(), floor_plan="FloorPlan23",
                                   object_target="ButterKnife", parent_target="DiningTable"))
        cup = scene.objects["cup"]
        first = scene.objects["butter_knife"]
        second = scene.objects["butter_knife_second"]
        scene.holding = first.object_id
        first.parent = None
        scene.find(cup)
        placed, error = scene.apply("put", "")
        self.assertEqual(error, "")
        self.assertEqual(placed.objects[first.object_id].parent, cup.object_id)
        self.assertEqual(placed.objects[first.object_id].pitch, -90)
        placed.holding = second.object_id
        placed.objects[second.object_id].parent = None
        placed.find(placed.objects[cup.object_id])
        rejected, error = placed.apply("put", "")
        self.assertIn("Putting the object on Cup failed", error)
        self.assertEqual(rejected.holding, second.object_id)
        rejected.find(rejected.objects[cup.object_id])
        dropped, error = rejected.apply("put", "")
        self.assertIn("The robot dropped the object instead", error)
        self.assertIsNone(dropped.holding)
        self.assertEqual(dropped.objects[first.object_id].parent, cup.object_id)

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
        self.assertEqual((whole.name, sliced.name), ("lettuce.usda", "lettuce_slice.usdc"))
        self.assertTrue(sliced.is_file())

    def test_sliced_food_has_a_distinct_bundled_model(self):
        backend = IsaacBackend.__new__(IsaacBackend)
        backend.central_root = backend.props_root = backend.residential_root = None
        for category in ("Apple", "Bread", "Lettuce", "Tomato", "Potato"):
            with self.subTest(category=category):
                whole, _ = backend.visual_reference(category)
                sliced, _ = backend.visual_reference(category, sliced=True)
                self.assertNotEqual(whole, sliced)
                self.assertEqual(sliced.parent.name, "derived_food_slices")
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

        with patch("benchmarks.eb_alfred_omniverse.isaac_sim.backend.monotonic", side_effect=[0, 121]):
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
        self.assertEqual(sum(obj.parent == "counter" for obj in portions), 6)
        self.assertEqual(env.termination_reason, "success")

    def test_floorplan1_cut_selection_tracks_distinct_lettuce_heads(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan1", trajectory_id="trial_T20190906_181501_970690",
            task_type="pick_two_obj_and_place", object_target="Lettuce", sliced=True,
            parent_target="Fridge",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = ("find a Knife", "pick up the Knife", "find a Lettuce",
                   "slice the Lettuce", "find a Lettuce_2", "slice the Lettuce")
        for action in actions:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(set(env._state.cut_origins), {"lettuce", "lettuce_fourth"})
        self.assertEqual(sum(obj.slice_origin == "lettuce" for obj in env._state.objects.values()), 8)
        for action in ("find a Knife", "pick up the Knife", "find a Lettuce"):
            _, _, _, info = env.step(action)
        self.assertFalse(info["last_action_success"])
        _, _, _, info = env.step("slice the Lettuce")
        self.assertTrue(info["last_action_success"], info)
        self.assertIn("lettuce_third", env._state.cut_origins)

    def test_floorplan13_hidden_potato_approaches_microwave_and_open_fixtures_block_drawers(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan13", trajectory_id="trial_T20190907_073447_193556",
            task_type="pick_cool_then_place_in_recep", object_target="Potato", sliced=True,
            parent_target="SinkBasin",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        env.step("find a Knife")
        prior = env._state.eye
        _, _, _, info = env.step("find a Potato")
        self.assertFalse(info["last_action_success"])
        self.assertNotEqual(env._state.eye, prior)
        self.assertEqual(env._state.look, tuple(env._state.objects["microwave"].position))
        for blocker, drawer in (("Cabinet_2", "Drawer_3"), ("Fridge", "Drawer_4")):
            env.reset(task.task_id)
            for action in (f"find a {blocker}", f"open the {blocker}", f"find a {drawer}"):
                _, _, _, info = env.step(action)
                self.assertTrue(info["last_action_success"], info)
            _, _, _, info = env.step(f"open the {drawer}")
            self.assertEqual(info["env_feedback"], "Last action is invalid. Open action failed.")
            env.reset(task.task_id)
            for action in (f"find a {drawer}", f"open the {drawer}"):
                _, _, _, info = env.step(action)
                self.assertTrue(info["last_action_success"], info)

    def test_floorplan2_fridge_close_after_lettuce_pickup_requires_reapproach(self):
        task = replace(
            smoke_task(), floor_plan="FloorPlan2", trajectory_id="trial_T20190908_015957_501112",
            task_type="pick_cool_then_place_in_recep", object_target="Lettuce", sliced=True,
            parent_target="SinkBasin",
        )
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        for action in ("find a Lettuce", "pick up the Lettuce", "find a Fridge",
                       "open the Fridge", "put down the object in hand", "close the Fridge",
                       "open the Fridge", "find a Lettuce", "pick up the Lettuce"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        _, _, _, info = env.step("close the Fridge")
        self.assertEqual(info["env_feedback"], "Last action is invalid. Close action failed")
        self.assertTrue(env._state.objects["fridge"].opened)
        env.step("find a Fridge")
        _, _, _, info = env.step("close the Fridge")
        self.assertTrue(info["last_action_success"], info)
        self.assertFalse(env._state.objects["fridge"].opened)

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
        heated = [obj for obj in env._state.objects.values()
                  if obj.category == "Tomato" and obj.sliced and "heated" in obj.processes]
        self.assertEqual(len(heated), 1)
        self.assertTrue(heated[0].sliced)
        # The first official countertop is distinct from the one holding Tomato_2.
        self.assertEqual(heated[0].parent, env._state.reference_aliases["countertop"])
        self.assertNotEqual(heated[0].parent, env._state.reference_aliases["countertop_2"])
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
        self.assertEqual(env._state.targets("cabinet_20")[0].object_id, "plate_cabinet")
        self.assertIn("open the Cabinet_2", env.language_skill_set)
        self.assertNotEqual(env._state.targets("cabinet_2")[0].object_id, "plate_cabinet")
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
                if category == "HandTowel":
                    scene = load_scene(task)
                    rack = scene.objects["towel_rack"]
                    towel = scene.objects["hand_towel"]
                    self.assertAlmostEqual(rack.position[0] + rack.size[0] / 2, 1.278)
                    self.assertEqual(towel.parent, rack.object_id)
                    backend = IsaacBackend.__new__(IsaacBackend)
                    backend.props_root = backend.central_root = backend.residential_root = None
                    asset, _ = backend.visual_reference("HandTowelHolder")
                    self.assertEqual(asset.name, "hand_towel_holder_katorlegaz.usda")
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

    def test_bathroom_sponge_remains_selectable_after_basin_placement(self):
        task = replace(smoke_task(), floor_plan="FloorPlan427", object_target="DishSponge",
                       parent_target="BathtubBasin", trajectory_id="trial_T20190906_234735_610018")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = [
            "find a DishSponge", "pick up the DishSponge", "find a Bathtub",
            "put down the object in hand", "find a Faucet", "turn on the Faucet",
            "turn off the Faucet", "find a DishSponge", "pick up the DishSponge",
            "find a Sink", "put down the object in hand", "find a Faucet",
            "turn on the Faucet", "turn off the Faucet", "find a DishSponge",
            "pick up the DishSponge", "find a Bathtub", "put down the object in hand",
        ]
        for action in actions:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.score()["sr"], 1)
        self.assertEqual(env._state.objects["sponge"].parent, "bathtub")
        self.assertIn("cleaned", env._state.objects["sponge"].processes)

    def test_unknown_reference_alias_does_not_drop_held_object(self):
        task = replace(smoke_task(), floor_plan="FloorPlan3", task_type="pick_and_place_simple",
                       object_target="Knife", parent_target="SideTable",
                       trajectory_id="trial_T20190918_184236_557252")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        self.assertNotIn("find a CounterTop_2", env.language_skill_set)
        env.step("find a Knife")
        env.step("pick up the Knife")
        held = env._state.holding
        for action in ("find a CounterTop_2", "put down the object in hand"):
            _, _, _, info = env.step(action)
            self.assertFalse(info["last_action_success"])
        self.assertEqual(env._state.holding, held)
        env.step("find a SideTable")
        env.step("put down the object in hand")
        self.assertEqual(env.score()["sr"], 1)

    def test_floorplan24_rejects_pan_on_occupied_counter(self):
        task = replace(smoke_task(), floor_plan="FloorPlan24",
                       trajectory_id="trial_T20190909_064046_163660",
                       object_target="Apple", parent_target="Fridge",
                       movable_target="Pot", sliced=True,
                       task_type="pick_and_place_with_movable_recep")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        for action in ("find a Pan", "pick up the Pan", "find a CounterTop"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"])
        held = env._state.holding
        _, _, _, info = env.step("put down the object in hand")
        self.assertFalse(info["last_action_success"])
        self.assertEqual(env._state.holding, held)
        self.assertIsNone(env._state.objects[held].parent)

    def test_floorplan24_drop_after_reopening_fridge_lands_inside(self):
        task = replace(smoke_task(), floor_plan="FloorPlan24",
                       trajectory_id="trial_T20190909_064046_163660",
                       object_target="Apple", parent_target="Fridge",
                       movable_target="Pot", sliced=True,
                       task_type="pick_and_place_with_movable_recep")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        for action in ("find a Apple_2", "pick up the Apple", "find a Pan",
                       "put down the object in hand", "find a Pan", "pick up the Pan",
                       "find a Fridge", "open the Fridge"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        held = env._state.holding
        _, _, _, info = env.step("put down the object in hand")
        self.assertFalse(info["last_action_success"])
        for action in ("find a Fridge", "close the Fridge", "open the Fridge",
                       "put down the object in hand"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env._state.objects[held].parent, "fridge")
        self.assertEqual(env._state.objects["apple_table"].parent, held)

    def test_floorplan28_pan_rejection_preserves_held_object_and_slice_alias(self):
        task = replace(smoke_task(), floor_plan="FloorPlan28",
                       trajectory_id="trial_T20190908_133804_285739",
                       task_type="pick_and_place_with_movable_recep",
                       object_target="Tomato", movable_target="Pan",
                       parent_target="DiningTable", sliced=True)
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        for action in ("find a Pan", "pick up the Pan", "find a CounterTop"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        _, _, _, info = env.step("put down the object in hand")
        self.assertFalse(info["last_action_success"])
        self.assertEqual(env._state.holding, "pan")
        _, _, _, info = env.step("find a Knife")
        self.assertFalse(info["last_action_success"])
        for action in ("find a Tomato", "slice the Tomato", "find a CounterTop",
                       "find a Tomato"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env._state.objects[env._state.destination].slice_origin, "tomato")

    def test_floorplan16_plate_is_hidden_in_upper_cabinet(self):
        task = replace(smoke_task(), floor_plan="FloorPlan16",
                       trajectory_id="trial_T20190909_183724_205399",
                       task_type="pick_clean_then_place_in_recep",
                       object_target="Ladle", parent_target="DiningTable")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        plate = env._state.objects["plate"]
        self.assertEqual(plate.parent, "cabinet")
        self.assertGreater(env._state.objects[plate.parent].position[2], 2)
        _, _, _, info = env.step("find a Plate")
        self.assertFalse(info["last_action_success"])
        env.step("find a Cabinet")
        env.step("open the Cabinet")
        _, _, _, info = env.step("find a Plate")
        self.assertTrue(info["last_action_success"], info)

    def test_floorplan21_cut_potato_has_six_portions_and_reachable_alias(self):
        task = replace(smoke_task(), floor_plan="FloorPlan21",
                       trajectory_id="trial_T20190907_113142_479158",
                       task_type="pick_and_place_with_movable_recep",
                       object_target="Potato", movable_target="Pot",
                       parent_target="DiningTable", sliced=True)
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        _, _, _, info = env.step("find a Knife")
        self.assertFalse(info["last_action_success"])
        for action in ("find a Potato_3", "slice the Potato", "find a DiningTable",
                       "find a Potato_3"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        portions = [obj for obj in env._state.objects.values()
                    if obj.slice_origin == "potato_counter"]
        self.assertEqual(len(portions), 6)

    def test_floorplan405_bath_faucet_reports_failure_after_toggling(self):
        task = replace(smoke_task(), floor_plan="FloorPlan405",
                       trajectory_id="trial_T20190907_080903_889497",
                       task_type="pick_clean_then_place_in_recep",
                       object_target="Cloth", parent_target="Cabinet")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        env.step("find a Bathtub")
        env.step("find a Faucet")
        self.assertEqual(env._state.destination, "refined_010_faucet")
        _, _, _, info = env.step("turn on the Faucet")
        self.assertFalse(info["last_action_success"])
        self.assertTrue(env._state.objects["refined_010_faucet"].toggled)
        self.assertFalse(env._state.objects["faucet"].toggled)
        _, _, _, info = env.step("turn off the Faucet")
        self.assertTrue(info["last_action_success"], info)
        self.assertFalse(env._state.objects["refined_010_faucet"].toggled)

    def test_floorplan410_washes_and_places_the_same_indexed_soap(self):
        task = replace(smoke_task(), floor_plan="FloorPlan410",
                       trajectory_id="trial_T20190906_201106_979461",
                       task_type="pick_clean_then_place_in_recep",
                       object_target="SoapBar", parent_target="Toilet")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = ("find a Drawer", "open the Drawer", "find a SoapBar_2",
                   "pick up the SoapBar", "find a Sink", "put down the object in hand",
                   "find a Faucet", "turn on the Faucet", "turn off the Faucet",
                   "find a SoapBar_2", "pick up the SoapBar", "find a Toilet",
                   "put down the object in hand")
        for action in actions:
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
            if action == "pick up the SoapBar":
                self.assertEqual(env._state.holding, "soap_bin")
        self.assertEqual(env.score()["sr"], 1)

    def test_floorplan214_box_starts_open_and_changes_visual_on_close(self):
        task = replace(smoke_task(), floor_plan="FloorPlan214",
                       trajectory_id="trial_T20190907_120634_187855",
                       task_type="pick_and_place_with_movable_recep",
                       object_target="RemoteControl", movable_target="Box",
                       parent_target="ArmChair")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        env.step("find a Box")
        box = env._state.objects[env._state.destination]
        self.assertTrue(box.openable)
        self.assertTrue(box.opened)
        self.assertIn("cardboardBoxOpen", box.render_asset)
        _, _, _, info = env.step("open the Box")
        self.assertFalse(info["last_action_success"])
        _, _, _, info = env.step("close the Box")
        self.assertTrue(info["last_action_success"], info)
        box = env._state.objects[box.object_id]
        self.assertFalse(box.opened)
        self.assertIn("cardboardBoxClosed", box.render_asset)

    def test_floorplan16_upper_cabinet_rejects_plate_and_close_from_plate_view(self):
        task = replace(smoke_task(), floor_plan="FloorPlan16",
                       trajectory_id="trial_T20190907_070152_814652",
                       task_type="pick_and_place_with_movable_recep",
                       object_target="Ladle", movable_target="Plate",
                       parent_target="Cabinet")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        for action in ("find a Plate", "pick up the Plate", "find a Cabinet", "open the Cabinet"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        cabinet = env._state.objects[env._state.destination]
        self.assertGreater(cabinet.position[2], 2)
        _, _, _, info = env.step("put down the object in hand")
        self.assertFalse(info["last_action_success"])
        env.step("find a Plate")
        _, _, _, info = env.step("close the Cabinet")
        self.assertFalse(info["last_action_success"])
        self.assertTrue(env._state.objects[cabinet.object_id].opened)
        env.step("find a Cabinet")
        _, _, _, info = env.step("close the Cabinet")
        self.assertTrue(info["last_action_success"], info)

    def test_floorplan401_towel_holder_rejects_soap(self):
        task = replace(smoke_task(), floor_plan="FloorPlan401",
                       trajectory_id="trial_T20190907_054906_608944",
                       object_target="SoapBar", parent_target="Cart")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        for action in ("find a SoapBar", "pick up the SoapBar", "find a TowelHolder_2"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        _, _, _, info = env.step("put down the object in hand")
        self.assertFalse(info["last_action_success"])
        self.assertEqual(env._state.holding, "soap")

    def test_floorplan304_indexed_disc_exploration_keeps_other_disc_accessible(self):
        task = replace(smoke_task(), floor_plan="FloorPlan304",
                       trajectory_id="trial_T20190907_230232_832893",
                       task_type="pick_two_obj_and_place", object_target="CD",
                       parent_target="Drawer")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        env.step("find a CD_2")
        env.step("pick up the CD")
        self.assertEqual(env._state.holding, "cd_second")
        for action in ("find a Drawer_3", "open the Drawer_3", "put down the object in hand",
                       "close the Drawer_3", "find a CD_3", "pick up the CD"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env._state.holding, "cd_third")

    def test_floorplan326_uses_the_bowl_that_contains_the_watch(self):
        task = replace(smoke_task(), floor_plan="FloorPlan326",
                       trajectory_id="trial_T20190907_183137_838565",
                       object_target="Watch", movable_target="Bowl",
                       parent_target="SideTable", task_type="pick_and_place_with_movable_recep")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        self.assertNotIn("desk", env._state.objects)
        for action in ("find a Bowl_2", "pick up the Bowl", "find a DiningTable",
                       "put down the object in hand", "find a Watch", "pick up the Watch",
                       "find a Bowl_2", "put down the object in hand", "find a Bowl_2",
                       "pick up the Bowl"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env._state.holding, "bowl_second")
        self.assertEqual(env._state.objects["watch"].parent, "bowl_second")

    def test_floorplan4_spatula_view_avoids_fridge_interior(self):
        task = replace(smoke_task(), floor_plan="FloorPlan4",
                       trajectory_id="trial_T20190909_002804_564168",
                       object_target="Spatula", parent_target="DiningTable",
                       task_type="pick_clean_then_place_in_recep")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        _, _, _, info = env.step("find a Spatula")
        self.assertTrue(info["last_action_success"], info)
        state = env._state
        fridge = state.objects["fridge"]
        self.assertFalse(all(abs(point-center) < size/2
                             for point, center, size in zip(state.eye, fridge.position,
                                                            fridge.proxy_extent)))
        self.assertEqual(sum(obj.category == "DiningTable" for obj in state.objects.values()), 1)

    def test_floorplan405_sink_visibility_depends_on_reference_view(self):
        task = replace(smoke_task(), floor_plan="FloorPlan405",
                       trajectory_id="trial_T20190907_080903_889497",
                       object_target="Cloth", parent_target="Cabinet")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        for action in ("find a Cloth", "find a Cabinet", "open the Cabinet",
                       "find a Cloth", "pick up the Cloth"):
            env.step(action)
        self.assertEqual(env._state.reference_navigation.agent, (-1.5, 0.9048511, -0.5))
        self.assertEqual(env._state.reference_navigation.select_fixture("sink"), "refined_006_sink")
        _, _, _, info = env.step("find a Sink")
        self.assertFalse(info["last_action_success"])
        self.assertEqual(info["env_feedback"],
                         "Last action is invalid. Cannot move to a visible view of Sink")
        self.assertEqual(env._state.destination, "sink")

        env.reset(task.task_id)
        for action in ("find a Bathtub", "pick up the Cloth"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"])
        self.assertEqual(env._state.reference_navigation.agent, (-1.5, 0.9048511, 0.75))
        self.assertEqual(env._state.reference_navigation.select_fixture("sink"), "sink")
        _, _, _, info = env.step("find a Sink")
        self.assertTrue(info["last_action_success"])
        self.assertEqual(env._state.destination, "sink")

    def test_floorplan4_and_15_restore_bowl_receptacles(self):
        for floor, trajectory, expected in (
            ("FloorPlan4", "trial_T20190909_164840_568811",
             {"bowl": "fridge", "refined_020_bowl": "table"}),
            ("FloorPlan15", "trial_T20190907_112652_334388",
             {"bowl": "refined_026_countertop"}),
        ):
            task = replace(smoke_task(), floor_plan=floor, trajectory_id=trajectory,
                           object_target="Bowl", parent_target="DiningTable")
            scene = load_scene(task)
            for object_id, parent in expected.items():
                obj = scene.objects[object_id]
                self.assertEqual(obj.parent, parent)
                self.assertTrue(scene.placement_is_free(obj, scene.objects[parent], obj.position))

    def test_floorplan428_generic_sink_uses_the_corresponding_basin(self):
        task = replace(smoke_task(), floor_plan="FloorPlan428",
                       trajectory_id="trial_T20190907_041436_588106",
                       object_target="SoapBar", parent_target="Toilet")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        state = env._state
        self.assertEqual(state.objects["refined_004_sink"].component_of, "sink_second")
        self.assertEqual(state.objects["refined_005_sink"].component_of, "sink")
        self.assertEqual(state.objects["refined_010_faucet"].linked_receptacle, "sink")
        env.step("find a SoapBar")
        _, _, _, info = env.step("pick up the SoapBar")
        self.assertFalse(info["last_action_success"])
        self.assertIsNone(env._state.holding)
        for action in ("find a SoapBar_2", "pick up the SoapBar", "find a Sink",
                       "put down the object in hand", "find a Faucet", "turn on the Faucet"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env._state.objects["soap_counter"].parent, "sink_second")
        self.assertIn("cleaned", env._state.objects["soap_counter"].processes)
        for action in ("find a Sink", "pick up the SoapBar", "find a Toilet",
                       "put down the object in hand"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertEqual(env.score()["sr"], 1)

        env.reset(task.task_id)
        for action in ("find a SoapBar_2", "pick up the SoapBar", "find a Sink_2",
                       "put down the object in hand", "find a Faucet", "turn on the Faucet"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertTrue(env._state.objects["refined_010_faucet"].toggled)
        self.assertEqual(env._state.objects["soap_counter"].parent, "sink")
        self.assertIn("cleaned", env._state.objects["soap_counter"].processes)

    def test_floorplan326_shelf_approach_and_clock_clearance(self):
        task = replace(smoke_task(), floor_plan="FloorPlan326",
                       trajectory_id="trial_T20190909_031836_927615",
                       object_target="Watch", parent_target="Shelf", movable_target="Bowl",
                       task_type="pick_and_place_with_movable_recep")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        env.step("find a AlarmClock")
        _, _, _, info = env.step("pick up the AlarmClock")
        self.assertFalse(info["last_action_success"])
        self.assertIsNone(env._state.holding)
        for action in ("find a Bowl", "pick up the Bowl", "find a Shelf",
                       "put down the object in hand", "find a Bowl"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        state = env._state
        xmin, xmax, ymin, ymax = state.room_bounds
        self.assertTrue(xmin <= state.eye[0] <= xmax and ymin <= state.eye[1] <= ymax)
        self.assertGreater(state.eye[0], state.objects["bowl"].position[0])

    def test_floorplan24_occupied_burner_rejects_another_pan(self):
        task = replace(smoke_task(), floor_plan="FloorPlan24",
                       trajectory_id="trial_T20190909_064046_163660",
                       object_target="Apple", parent_target="Fridge", movable_target="Pot",
                       sliced=True, task_type="pick_and_place_with_movable_recep")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        for action in ("find a Pan", "pick up the Pan"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"])
        held = env._state.holding
        for action in ("find a StoveBurner", "put down the object in hand"):
            _, _, _, info = env.step(action)
            self.assertFalse(info["last_action_success"])
        self.assertEqual(env._state.holding, held)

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
        self.assertEqual(len(pieces), 8)
        self.assertEqual(len({piece.object_id for piece in pieces}), 8)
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

    def test_slicing_does_not_transfer_processing_to_new_object_ids(self):
        task = replace(smoke_task(), floor_plan="FloorPlan19", object_target="Lettuce",
                       parent_target="CounterTop", sliced=True)
        state = load_scene(task)
        lettuce = state.objects["lettuce"]
        lettuce.processes.update(("cleaned", "heated", "cooled"))
        state.slice(lettuce)
        portions = [obj for obj in state.objects.values()
                    if obj.slice_origin == lettuce.object_id]
        self.assertEqual(len(portions), 8)
        self.assertTrue(all(not obj.processes for obj in portions))

    def test_floorplan27_failed_apple_search_returns_to_the_table(self):
        task = replace(smoke_task(), floor_plan="FloorPlan27",
                       trajectory_id="trial_T20190907_151802_277016",
                       object_target="Apple", parent_target="DiningTable", sliced=True)
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        actions = (
            "find a Knife", "pick up the Knife", "find a Apple", "slice the Tomato",
            "find a Apple", "slice the Apple", "find a Sink", "put down the object in hand",
            "find a Apple", "pick up the Apple", "find a Sink", "put down the object in hand",
            "find a Faucet", "turn on the Faucet", "turn off the Faucet", "find a Apple",
            "pick up the Apple", "find a CoffeeTable", "find a DiningTable",
            "put down the object in hand",
        )
        for index, action in enumerate(actions, 1):
            _, _, _, info = env.step(action)
            self.assertEqual(info["last_action_success"], index not in {3, 5, 9, 16, 18})
        self.assertEqual(env.score()["gc"], 0.75)
        self.assertFalse(env.score()["sr"])
        self.assertTrue(any(obj.parent == "sink" and "cleaned" in obj.processes
                            for obj in env._state.objects.values() if obj.sliced))

    def test_floorplan224_first_drawer_rejects_newspaper(self):
        task = replace(smoke_task(), floor_plan="FloorPlan224",
                       trajectory_id="trial_T20190911_101248_326533",
                       task_type="pick_two_obj_and_place",
                       object_target="Newspaper", parent_target="Drawer")
        env = EBAlfredEnv([task])
        self.addCleanup(env.close)
        env.reset(task.task_id)
        for action in ("find a Newspaper", "pick up the Newspaper",
                       "find a Drawer", "open the Drawer"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"])
        _, _, _, info = env.step("put down the object in hand")
        self.assertFalse(info["last_action_success"])
        self.assertEqual(env._state.holding, "newspaper")
        self.assertEqual(env.score()["gc"], 0.0)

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

    def test_floorplan4_failed_fridge_placement_drops_outside(self):
        task = replace(smoke_task(), trajectory_id="trial_T20190907_071506_149865",
                       task_type="pick_cool_then_place_in_recep", object_target="Tomato",
                       parent_target="SinkBasin", sliced=True)
        env = self.run_episode(task, [
            "find a DishSponge", "pick up the DishSponge", "find a Sink",
            "put down the object in hand", "find a Knife", "pick up the Knife",
            "find a Tomato", "slice the Tomato", "drop the object in hand",
            "find a Tomato", "pick up the Tomato", "find a Fridge", "open the Fridge",
        ])
        self.addCleanup(env.close)
        held = env._state.holding
        _, _, _, info = env.step("put down the object in hand")
        self.assertFalse(info["last_action_success"])
        for action in ("find a Fridge", "close the Fridge", "open the Fridge",
                       "put down the object in hand", "close the Fridge"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertIsNone(env._state.objects[held].parent)
        self.assertNotIn("cooled", env._state.objects[held].processes)

    def test_floorplan3_knife_placement_depends_on_pickup_support(self):
        task = replace(smoke_task(), floor_plan="FloorPlan3",
                       trajectory_id="trial_T20190918_184236_557252",
                       task_type="pick_and_place_simple", object_target="Knife",
                       parent_target="SideTable")
        env = self.run_episode(task, ["find a Knife", "pick up the Knife",
                                      "find a SideTable", "put down the object in hand"])
        self.addCleanup(env.close)
        self.assertEqual(env.score()["sr"], 1)
        env.reset(task.task_id)
        for action in ("find a Knife", "pick up the Knife", "find a CounterTop",
                       "put down the object in hand", "find a Knife", "pick up the Knife",
                       "find a Microwave", "put down the object in hand", "open the Microwave",
                       "put down the object in hand", "find a Knife", "pick up the Knife",
                       "find a SideTable", "put down the object in hand"):
            _, _, _, info = env.step(action)
        self.assertFalse(info["last_action_success"])
        self.assertIn("Putting the object on Sidetable failed", info["env_feedback"])
        self.assertIsNotNone(env._state.holding)

    def test_floorplan429_reuses_soap_bottle_support_and_rejects_spray(self):
        task = replace(smoke_task(), floor_plan="FloorPlan429",
                       trajectory_id="trial_T20190907_033843_707544",
                       task_type="pick_two_obj_and_place", object_target="SprayBottle",
                       parent_target="Toilet")
        env = self.run_episode(task, [
            "find a SoapBottle", "pick up the SoapBottle", "find a Toilet",
            "put down the object in hand", "find a SoapBottle_2", "pick up the SoapBottle",
            "find a Toilet", "put down the object in hand",
        ])
        self.addCleanup(env.close)
        bottle = "reference_018_soapbottle"
        initial_position = env._state.objects[bottle].position
        for _ in range(2):
            env.step("find a SoapBottle_2")
            env.step("pick up the SoapBottle")
            self.assertEqual(env._state.holding, bottle)
            env.step("find a Toilet")
            env.step("put down the object in hand")
            self.assertEqual(env._state.objects[bottle].position, initial_position)
        env.step("find a SprayBottle_2")
        env.step("pick up the SprayBottle")
        self.assertEqual(env._state.holding, "spray_bottle_fourth")
        env.step("find a Toilet")
        _, _, _, info = env.step("put down the object in hand")
        self.assertFalse(info["last_action_success"])
        self.assertEqual(env.score()["gc"], 0)

    def test_floorplan2_heating_a_different_tomato_does_not_heat_the_slices(self):
        task = replace(smoke_task(), floor_plan="FloorPlan2",
                       trajectory_id="trial_T20190910_180358_375701",
                       task_type="pick_heat_then_place_in_recep", object_target="Tomato",
                       parent_target="CounterTop", sliced=True)
        env = self.run_episode(task, [
            "find a Knife", "pick up the Knife", "find a Tomato", "slice the Tomato",
            "find a CounterTop_2", "put down the object in hand", "find a Tomato",
            "pick up the Tomato",
        ])
        self.addCleanup(env.close)
        self.assertEqual(env._state.holding, "tomato_counter")
        for action in ("find a Microwave", "open the Microwave", "put down the object in hand",
                       "close the Microwave", "turn on the Microwave"):
            _, _, _, info = env.step(action)
            self.assertTrue(info["last_action_success"], info)
        self.assertIn("heated", env._state.objects["tomato_counter"].processes)
        self.assertFalse(any("heated" in obj.processes for obj in env._state.objects.values()
                             if obj.slice_origin == "tomato"))
        self.assertEqual(env.score()["gc"], .25)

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
