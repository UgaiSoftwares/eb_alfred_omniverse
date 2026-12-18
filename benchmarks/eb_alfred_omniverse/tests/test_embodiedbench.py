"""Regression tests for the separate-process EmbodiedBench adapter."""

import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from benchmarks.eb_alfred_omniverse.integrations.embodiedbench import EB_AlfredOmniverseEvaluator
from benchmarks.eb_alfred_omniverse.scripts.embodiedbench_worker import select_tasks
from benchmarks.eb_alfred_omniverse.integrations.protocol import send_message


class DuplexStream:
    def __init__(self, messages):
        self.incoming = io.StringIO()
        for message in messages:
            send_message(self.incoming, message)
        self.incoming.seek(0)
        self.outgoing = io.StringIO()

    def readline(self):
        return self.incoming.readline()

    def write(self, value):
        self.outgoing.write(value)

    def flush(self):
        pass


class EmbodiedBenchTests(unittest.TestCase):
    def test_selection_preserves_requested_subset_and_index_order(self):
        manifest = [{"index": 2}, {"index": 0}, {"index": 0}]
        tasks = [SimpleNamespace(split="base"), SimpleNamespace(split="base"),
                 SimpleNamespace(split="spatial")]
        self.assertEqual(select_tasks(manifest, tasks, ["base"], [0, 2], 1, 0),
                         [tasks[1], tasks[0]])

    def test_replan_after_failed_action(self):
        evaluator = EB_AlfredOmniverseEvaluator.__new__(EB_AlfredOmniverseEvaluator)
        planner = Mock()
        planner.act.side_effect = [([0, 1], "first"), ([2], "second"), (-2, "stop")]
        planner.model.last_usage = None
        evaluator._make_planner = Mock(return_value=planner)
        def observation(step, feedback):
            return {"type": "observation", "actions": ["a", "b", "c"],
                    "instruction": "task", "image_path": "step.png", "step": step,
                    "env_feedback": feedback}
        summary = {"type": "summary", "summary": {}, "exceptions": 0}
        stream = DuplexStream([
            {"type": "episode", "task_id": "task", "split": "base"},
            observation(0, ""), observation(1, "Last action is invalid. blocked"),
            observation(2, "Last action executed successfully."), summary,
        ])
        log = io.StringIO()
        self.assertEqual(evaluator._exchange(stream, log), summary)
        responses = [json.loads(line) for line in stream.outgoing.getvalue().splitlines()]
        self.assertEqual(responses, [{"ready": True}, {"action": 0}, {"action": 2}, {"action": None}])
        self.assertEqual(planner.update_info.call_count, 2)
        self.assertEqual(len(log.getvalue().splitlines()), 3)
