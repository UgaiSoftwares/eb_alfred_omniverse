import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ..env.environment import EBAlfredEnv
from ..evaluator.metrics import aggregate
from ..evaluator.runner import evaluate
from ..isaac_sim.scene import load_scene
from ..scripts.compare_replays import compare
from ..scripts.evaluate import SMOKE_ACTIONS, load_compatibility_suite, replay, smoke_task
from ..tasks.actions import GLOBAL_ACTIONS
from ..tasks.state import ObjectState


class BenchmarkTests(unittest.TestCase):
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
            ("FloorPlan419", "HandTowel", "BathtubBasin", "Bathtub", "hand_towel", "bathtub"),
            ("FloorPlan422", "SprayBottle", "Toilet", "Toilet", "spray_bottle", "toilet"),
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
                if floor == "FloorPlan419":
                    basin = env._state.objects[receptacle_id]
                    self.assertLess(env._state.objects[object_id].position[2], basin.position[2])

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
