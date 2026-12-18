"""Run the Omniverse evaluator with a planner in a separate Python process."""

import argparse
import json
from pathlib import Path
import random
import socket

from ..data_adapters.embodiedbench import EVAL_SETS
from ..env.environment import EBAlfredEnv
from ..evaluator.runner import evaluate
from ..integrations.protocol import send_message, receive_message
from ..isaac_sim.backend import IsaacBackend
from ..scripts.evaluate import load_compatibility_suite


def select_tasks(manifest, tasks, subsets, indexes, ratio, seed):
    selected = []
    for subset in subsets:
        eligible = [(entry["index"], task) for entry, task in zip(manifest, tasks) if task.split == subset]
        eligible.sort(key=lambda item: item[0])
        if indexes:
            by_index = dict(eligible)
            eligible = [(index, by_index[index]) for index in indexes]
        if ratio < 1:
            rng = random.Random(seed)
            count = max(1, int(len(eligible) * ratio))
            eligible = [eligible[i] for i in sorted(rng.sample(range(len(eligible)), count))]
        selected.extend(task for _, task in eligible)
    return selected


def run(config, stream):
    splits = config["eval_sets"] or list(EVAL_SETS)
    tasks, _ = load_compatibility_suite(config["splits_file"], config["data_root"])
    manifest_path = Path(__file__).parents[1] / "configs/compatibility_suite.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    tasks = select_tasks(manifest, tasks, splits, config["selected_indexes"],
                         config["down_sample_ratio"], config["seed"])
    root = Path(config["output"])
    root.mkdir(parents=True, exist_ok=True)
    backend = IsaacBackend(
        config["resolution"], config["gpu"], config.get("simready_root"),
        config.get("simready_central_root"), config.get("residential_root"),
    )
    env = EBAlfredEnv(tasks, backend)
    task_by_id = {task.task_id: (index, task) for index, task in enumerate(tasks)}

    def make_agent(task_id):
        index, task = task_by_id[task_id]
        folder = root / "observations" / task.split / str(index)
        folder.mkdir(parents=True, exist_ok=True)
        step = 0
        send_message(stream, {"type": "episode", "task_id": task_id, "split": task.split})
        receive_message(stream)

        def agent(observation, vocabulary):
            nonlocal step
            path = None
            if not config["language_only"]:
                from PIL import Image

                path = folder / f"step_{step}.png"
                Image.fromarray(observation["head_rgb"]).save(path)
            send_message(stream, {
                "type": "observation",
                "instruction": observation["instruction"],
                "env_feedback": observation["env_feedback"],
                "image_path": str(path) if path else None,
                "actions": list(vocabulary),
                "step": step,
            })
            reply = receive_message(stream)
            if "error" in reply:
                raise RuntimeError(reply["error"])
            step += 1
            return reply["action"]

        return agent

    try:
        summary = evaluate(
            env, make_agent, root, config["seed"],
            {key: config[key] for key in ("model_name", "model_type", "n_shots", "chat_history",
                                         "multistep", "language_only", "env_feedback")},
            splits, resolution=config["resolution"],
        )
        episodes = [json.loads(line) for line in (root / "episodes.jsonl").read_text().splitlines()]
        send_message(stream, {"type": "summary", "summary": summary,
                              "exceptions": sum(row["exception"] is not None for row in episodes)})
    finally:
        env.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fd", type=int, required=True)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    with socket.socket(fileno=args.fd) as connection, connection.makefile("rw", encoding="utf-8") as stream:
        run(config, stream)


if __name__ == "__main__":
    main()
