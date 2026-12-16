"""Run an authored smoke episode or replay a local upstream split."""

import argparse
from dataclasses import asdict
from importlib import import_module
import json
import os
from pathlib import Path

from ..data_adapters.embodiedbench import EVAL_SETS, load_split, normalize
from ..env.environment import CONFIG, EBAlfredEnv
from ..evaluator.runner import evaluate
from ..isaac_sim.scene import StubBackend


CONFIGS = Path(__file__).parents[1] / "configs"
SMOKE_ACTIONS = tuple(json.loads((CONFIGS / "ladle_replay.json").read_text(encoding="utf-8")))


def load_compatibility_suite(splits_file, data_root):
    manifest = json.loads((CONFIGS / "compatibility_suite.json").read_text(encoding="utf-8"))
    tasks, actions = [], {}
    for entry in manifest:
        split, index = entry["split"], entry["index"]
        task, = load_split(splits_file, data_root, split, [index])
        if (task.source_task_id, task.repeat_idx) != (entry["task"], entry["repeat_idx"]):
            raise ValueError(f"Unexpected task at {split}[{index}]. Use the pinned upstream splits.")
        if task.task_id in actions:
            raise ValueError(f"Duplicate task in compatibility suite: {task.task_id}")
        actions[task.task_id] = json.loads((CONFIGS / entry["replay"]).read_text(encoding="utf-8"))
        tasks.append(task)
    return tasks, actions


def smoke_task():
    return normalize(
        "base",
        {"task": "synthetic-clean-ladle", "repeat_idx": 0,
         "instruction": "Wash the ladle and put it on the dining table."},
        {"split": "synthetic", "task_type": "pick_clean_then_place_in_recep",
         "scene": {"scene_num": 4},
         "pddl_params": {"object_target": "Ladle", "parent_target": "DiningTable",
                         "mrecep_target": None, "toggle_target": None},
         "plan": {"high_pddl": [], "low_actions": []}},
    )


def replay(actions):
    iterator = iter(actions)
    return lambda _observation, _vocabulary: next(iterator, None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("stub", "isaac"), default="stub")
    parser.add_argument("--split", action="append", choices=EVAL_SETS)
    parser.add_argument("--splits-file", type=Path)
    parser.add_argument("--data-root", type=Path)
    parser.add_argument("--index", type=int, action="append")
    parser.add_argument("--actions", type=Path, help="JSON action list or task ID to action list mapping")
    parser.add_argument("--agent", help="Import path MODULE:FACTORY taking no arguments")
    parser.add_argument("--compatibility-suite", action="store_true",
                        help="Run the fixed set of official tasks with their bundled replay sequences")
    parser.add_argument("--agent-settings", type=json.loads, default={})
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--resolution", type=int, default=CONFIG["resolution"])
    parser.add_argument("--gpu", type=int, default=2)
    parser.add_argument("--simready-root", type=Path, default=os.environ.get("EB_ALFRED_SIMREADY_ROOT"),
                        help="Extracted NVIDIA SimReady Furniture & Misc pack root")
    parser.add_argument("--simready-central-root", type=Path,
                        default=os.environ.get("EB_ALFRED_SIMREADY_CENTRAL_ROOT"),
                        help="Local root populated by download_central_assets")
    parser.add_argument("--residential-root", type=Path,
                        default=os.environ.get("EB_ALFRED_RESIDENTIAL_ROOT"),
                        help="Extracted NVIDIA Residential asset pack root")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--convert-only", action="store_true", help="Write normalized TaskSpecs to --output")
    parser.add_argument("--save-rgb", action="store_true")
    args = parser.parse_args()
    if args.resolution < 1 or args.gpu < 0:
        parser.error("resolution must be positive and GPU index must be nonnegative")
    if not isinstance(args.agent_settings, dict) or (args.agent and args.actions):
        parser.error("provide an agent settings object and at most one agent or action file")
    if bool(args.splits_file) != bool(args.data_root):
        parser.error("--splits-file and --data-root are required together")
    if not args.splits_file and (args.index is not None or args.split is not None):
        parser.error("split and index selection require a local dataset")
    if args.save_rgb and args.backend != "isaac":
        parser.error("--save-rgb requires --backend isaac")

    actions = SMOKE_ACTIONS
    if args.compatibility_suite:
        if not args.splits_file or any((args.split, args.index, args.actions, args.agent)):
            parser.error("--compatibility-suite requires a local dataset and supplies task selection and actions")
        try:
            tasks, actions = load_compatibility_suite(args.splits_file, args.data_root)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        splits = list(dict.fromkeys(task.split for task in tasks))
    else:
        splits = args.split or ["base"]
        tasks = ([task for split in splits
                  for task in load_split(args.splits_file, args.data_root, split, args.index)]
                 if args.splits_file else [smoke_task()])
    if args.convert_only:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps([asdict(task) for task in tasks], ensure_ascii=False, indent=2),
                               encoding="utf-8")
        return 0

    if args.agent:
        module, name = args.agent.split(":", 1)
        factory = getattr(import_module(module), name)

        def make_agent(_task_id):
            return factory()
    else:
        if args.actions:
            actions = json.loads(args.actions.read_text(encoding="utf-8"))

        def make_agent(task_id):
            return replay(actions[task_id] if isinstance(actions, dict) else actions)

    if args.backend == "isaac":
        from ..isaac_sim.backend import IsaacBackend

        backend = IsaacBackend(args.resolution, args.gpu, args.simready_root,
                               args.simready_central_root, args.residential_root)
    else:
        backend = StubBackend()
    env = EBAlfredEnv(tasks, backend)
    try:
        summary = evaluate(
            env, make_agent, args.output, args.seed,
            {"name": args.agent or "replay", **args.agent_settings}, splits,
            resolution=args.resolution if args.backend == "isaac" else None,
        )
        if args.save_rgb and env._state is not None:
            from PIL import Image

            Image.fromarray(env.observe()["head_rgb"]).save(args.output / "last_rgb.png")
    finally:
        env.close()
    print(json.dumps(summary, indent=2))
    return int(any(json.loads(line)["exception"]
                   for line in (args.output / "episodes.jsonl").read_text().splitlines()))


if __name__ == "__main__":
    raise SystemExit(main())
