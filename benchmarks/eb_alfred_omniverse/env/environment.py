"""Gym-style EB-ALFRED environment with an allowlisted observation."""

import json
from pathlib import Path

from ..evaluator.metrics import goal_conditions
from ..isaac_sim.scene import StubBackend, load_scene
from ..tasks.actions import parse


CONFIG = json.loads((Path(__file__).parents[1] / "configs/benchmark.json").read_text())


class EBAlfredEnv:
    def __init__(self, tasks, backend=None, scene_factory=load_scene):
        self.tasks = {}
        for task in tasks:
            if task.task_id in self.tasks:
                raise ValueError(f"Duplicate episode ID: {task.task_id}")
            self.tasks[task.task_id] = task
        self.backend = StubBackend() if backend is None else backend
        self.scene_factory = scene_factory
        self._state = None
        self._closed = False

    def reset(self, task_id, seed=0):
        if self._closed:
            raise RuntimeError("Environment is closed")
        task = self.tasks[task_id]
        self._state = None
        state = self.scene_factory(task)
        frame = self.backend.sync(state)
        self._task, self._state, self._frame = task, state, frame
        self.seed = seed
        self.action_count = self.invalid_count = 0
        self.termination_reason = None
        self.feedback = ""
        self.language_skill_set = state.vocabulary()
        return self.observe()

    def observe(self):
        if self._closed or self._state is None:
            raise RuntimeError("Reset the environment before observing")
        return {
            "head_rgb": None if self._frame is None else self._frame.copy(),
            "instruction": self._task.instruction,
            "env_feedback": self.feedback,
        }

    @property
    def scene_version(self):
        return self._state.scene_version if self._state is not None else None

    def score(self):
        """Evaluator-only state. The runner passes observe() to agents."""
        goals = goal_conditions(self._task, self._state)
        return {"goal_conditions": goals, "sr": int(all(goals.values())),
                "gc": sum(goals.values()) / len(goals)}

    def step(self, action):
        if self._closed or self._state is None or self.termination_reason:
            raise RuntimeError("Reset before stepping an inactive episode")
        description = str(action)
        previous_gc = self.score()["gc"]
        try:
            description, verb, target = parse(action, self.language_skill_set)
        except ValueError as exc:
            error = str(exc)
            self._state, _ = self._state.apply("invalid", "")
        else:
            state, error = self._state.apply(verb, target)
            try:
                frame = self.backend.sync(state)
            except Exception:
                self.termination_reason = "simulator_error"
                raise
            self._state, self._frame = state, frame
        self.action_count += 1
        self.invalid_count += bool(error)
        self.feedback = (f"Last action is invalid. {error}" if error
                         else "Last action executed successfully.")
        score = self.score()
        if score["sr"]:
            self.termination_reason = "success"
        elif self.action_count >= CONFIG["max_steps"]:
            self.termination_reason = "step_limit"
        elif self.invalid_count >= CONFIG["max_invalid_actions"]:
            self.termination_reason = "invalid_action_limit"
        return self.observe(), score["gc"] - previous_gc, self.termination_reason is not None, {
            "action_description": description,
            "last_action_success": not error,
            "env_feedback": self.feedback,
            "env_step": self.action_count,
        }

    def close(self):
        if not self._closed:
            self._closed = True
            self.backend.close()
